"""
Remaining Codes Migration.
Fetches codes from an endpoint, checks against existing codes in Qdrant
(jav_videos_v2), and migrates the remaining codes from Postgres using
get_videos_by_code, writing split dense + IDF sparse vectors.
"""

import argparse
import logging
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Ensure the scripts directory (parent of this migrations/ folder) is importable
# so `db_postgres_helpers` can be resolved when running this file directly.
_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import requests
from db_postgres_helpers import get_videos_by_code
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import (
    EMBED_MODEL_LG,
)
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL
from rich.console import Console

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)
console = Console()

COLLECTION_NAME = "jav_videos_v2"
UPSERT_BATCH_SIZE = 100
MAX_DETAIL_TOKENS = 500


def safe_join_genres(genres: Any) -> str:
    if isinstance(genres, list):
        return ", ".join(g for g in genres if isinstance(g, str))
    if isinstance(genres, str):
        return genres
    if genres is None:
        return ""
    return str(genres)


def build_title_text(payload: Dict[str, Any]) -> str:
    """Short-form text: title + genres, matching the split-vector migration."""
    title = payload.get("title", "") or ""
    genres = safe_join_genres(payload.get("genres"))
    return f"{title} {genres}".strip()


class JAVVideoStore:
    """Manages Qdrant collection access for checking and writing codes."""

    COLLECTION_NAME = COLLECTION_NAME

    def __init__(self, url: str = QDRANT_URL, api_key: Optional[str] = None):
        self.client = QdrantClient(
            url=url, api_key=api_key, timeout=300, prefer_grpc=True
        )

    def get_existing_codes(self) -> Set[str]:
        """Retrieve all unique 'code' values currently stored in the collection."""
        if not self.client.collection_exists(self.COLLECTION_NAME):
            return set()
        console.print(
            "[cyan]Fetching existing codes from Qdrant to skip duplicates...[/cyan]"
        )
        existing_codes: Set[str] = set()
        try:
            response = self.client.facet(
                collection_name=self.COLLECTION_NAME,
                key="code",
                limit=50000,
                exact=True,
            )
            existing_codes = {hit.value for hit in response.hits}
            console.print(
                f"[green]Found {len(existing_codes)} existing codes in Qdrant.[/green]"
            )
        except Exception as e:
            console.print(f"[bold red]Error fetching existing codes: {e}[/bold red]")
        return existing_codes

    def migrate_code(self, code: str) -> int:
        """
        Migrate all videos for a single code into jav_videos_v2.
        Returns the number of points upserted.
        """
        db_rows = get_videos_by_code(code=code, complete_only=False)
        if not db_rows:
            logger.info(f"No DB rows for code {code}; skipping.")
            return 0

        titles: List[str] = []
        details_raw: List[str] = []
        payloads: List[Dict[str, Any]] = []
        ids: List[str] = []

        for row in db_rows:
            payload = dict(row)
            title_text = build_title_text(payload)
            detail_text = payload.get("details", "") or ""
            titles.append(title_text)
            details_raw.append(detail_text)
            payloads.append(payload)
            ids.append(payload["id"])

        details_truncated = truncate_texts(
            texts=details_raw,
            model=EMBED_MODEL_LG,
            max_tokens=MAX_DETAIL_TOKENS,
            strict_sentences=True,
            show_progress=False,
        )

        title_vecs = jet_embed(
            titles,
            model=EMBED_MODEL_LG,
            return_format="list",
            show_progress=True,
        )
        detail_vecs = jet_embed(
            details_truncated,
            model=EMBED_MODEL_LG,
            return_format="list",
            show_progress=True,
        )

        points = []
        for i, pid in enumerate(ids):
            # Dont use old pid cause id needs to be a UUID
            point_id = str(uuid.uuid4())
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        "title_vector": title_vecs[i],
                        "details_vector": detail_vecs[i],
                        "title_sparse": models.Document(
                            text=titles[i], model="Qdrant/bm25"
                        ),
                        "details_sparse": models.Document(
                            text=details_raw[i], model="Qdrant/bm25"
                        ),
                    },
                    payload=payloads[i],
                )
            )

        for i in range(0, len(points), UPSERT_BATCH_SIZE):
            self.client.upsert(self.COLLECTION_NAME, points[i : i + UPSERT_BATCH_SIZE])

        logger.info(f"✅ Migrated {len(points)} points for code {code}")
        return len(points)


def fetch_codes_from_endpoint() -> List[str]:
    """Fetch codes from the local facets endpoint."""
    url = "http://localhost:9001/facets/codes?completion_filter=all&min_count=20"
    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        codes = [item["code"] for item in data.get("codes", [])]
        console.print(f"[green]Fetched {len(codes)} codes from endpoint.[/green]")
        return codes
    except Exception as e:
        console.print(f"[bold red]Failed to fetch codes from {url}[/bold red]")
        console.print(f"Error: {e}")
        raise


def normalize_code(code: str) -> str:
    """Normalize a code for case-insensitive, whitespace-insensitive comparison."""
    return code.strip().upper()


def filter_codes(
    codes: List[str],
    existing_codes: Set[str],
    include_codes: Optional[List[str]] = None,
    exclude_codes: Optional[List[str]] = None,
) -> Tuple[List[str], List[str], List[str], List[str], List[str]]:
    """
    Apply include (whitelist), exclude (blacklist), and existing (skip) filters.
    Returns:
        (final_working, include_matched, excluded_matched,
         include_unmatched, skipped_existing)
    """
    include_matched: List[str] = []
    include_unmatched: List[str] = []
    if include_codes:
        include_set = {normalize_code(c) for c in include_codes if c.strip()}
        if include_set:
            working = []
            for code in codes:
                if normalize_code(code) in include_set:
                    working.append(code)
                    include_matched.append(code)
            matched_norm = {normalize_code(c) for c in include_matched}
            include_unmatched = [
                c for c in include_codes if normalize_code(c) not in matched_norm
            ]
        else:
            working = list(codes)
    else:
        working = list(codes)

    excluded_matched: List[str] = []
    if exclude_codes:
        exclude_set = {normalize_code(c) for c in exclude_codes if c.strip()}
        if exclude_set:
            kept = []
            for code in working:
                if normalize_code(code) in exclude_set:
                    excluded_matched.append(code)
                else:
                    kept.append(code)
            working = kept

    skipped_existing: List[str] = []
    final_working: List[str] = []
    existing_norm = {normalize_code(c) for c in existing_codes}
    for code in working:
        if normalize_code(code) in existing_norm:
            skipped_existing.append(code)
        else:
            final_working.append(code)

    return (
        final_working,
        include_matched,
        excluded_matched,
        include_unmatched,
        skipped_existing,
    )


def migrate_codes(store: JAVVideoStore, codes: List[str]) -> int:
    """Migrate the given codes, returning total points upserted."""
    total = 0
    total_codes = len(codes)
    for idx, code in enumerate(codes, 1):
        console.print(f"\n[cyan][{idx}/{total_codes}] Migrating code: {code}[/cyan]")
        try:
            total += store.migrate_code(code)
        except Exception as e:
            console.print(f"[bold red]Error migrating code {code}: {e}[/bold red]")
            logger.exception("Failed to migrate code %s", code)
            continue
    console.print(
        f"\n[bold green]Migration complete. Total points upserted: {total}[/bold green]"
    )
    return total


def main(
    include_codes: Optional[List[str]] = None,
    exclude_codes: Optional[List[str]] = None,
    dry_run: bool = False,
):
    """Main remaining-codes migration logic."""
    store = JAVVideoStore()
    codes = fetch_codes_from_endpoint()
    original_count = len(codes)

    existing_codes = store.get_existing_codes()
    if include_codes or exclude_codes or existing_codes:
        result = filter_codes(
            codes,
            existing_codes=existing_codes,
            include_codes=include_codes,
            exclude_codes=exclude_codes,
        )
        (
            codes,
            included_matched,
            excluded_matched,
            include_unmatched,
            skipped_existing,
        ) = result
        if include_codes:
            console.print(
                f"[cyan]Include filter: {len(included_matched)} code(s) matched.[/cyan]"
            )
            if include_unmatched:
                console.print(
                    f"[yellow]Warning: {len(include_unmatched)} requested include "
                    f"code(s) not found in source.[/yellow]"
                )
        if exclude_codes:
            console.print(
                f"[cyan]Exclude filter: {len(excluded_matched)} code(s) removed.[/cyan]"
            )
        if existing_codes:
            console.print(
                f"[dim]Duplicate filter: {len(skipped_existing)} existing "
                f"code(s) skipped.[/dim]"
            )
        console.print(
            f"[bold]Filtered: {original_count} -> {len(codes)} remaining "
            f"codes to migrate.[/bold]"
        )

    if not codes:
        console.print("\n[bold green]No remaining codes to migrate.[/bold green]")
        return []

    console.print("\n[bold green]Codes to migrate:[/bold green]")
    for code in codes:
        console.print(code)

    if dry_run:
        console.print("\n[yellow]Dry run: skipping migration.[/yellow]")
        return codes

    migrate_codes(store, codes)
    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Migrate remaining codes to jav_videos_v2"
    )
    parser.add_argument(
        "--include-codes",
        nargs="+",
        metavar="CODE",
        default=None,
        help="Whitelist codes",
    )
    parser.add_argument(
        "--exclude-codes",
        nargs="+",
        metavar="CODE",
        default=None,
        help="Blacklist codes",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only report remaining codes, do not migrate",
    )
    args = parser.parse_args()
    main(
        include_codes=args.include_codes,
        exclude_codes=args.exclude_codes,
        dry_run=args.dry_run,
    )
