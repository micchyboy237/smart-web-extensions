"""
Remaining Codes Checker.
Fetches codes from an endpoint, checks against existing codes in Qdrant,
and reports which codes still need to be processed.
"""

import argparse
from typing import Dict, List, Optional, Set, Tuple

import requests
from jet.db.qdrant.config import QDRANT_URL
from rich.console import Console

try:
    from qdrant_client import QdrantClient
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")

console = Console()

COLLECTION_NAME = "jav_videos_v2"


class JAVVideoStore:
    """Manages Qdrant collection access for checking existing codes."""

    COLLECTION_NAME = COLLECTION_NAME

    def __init__(self, url: str = QDRANT_URL, api_key: Optional[str] = None):
        self.client = QdrantClient(
            url=url, api_key=api_key, timeout=300, prefer_grpc=True
        )

    def get_existing_codes(self) -> Set[str]:
        """
        Retrieve all unique 'code' values currently stored in the collection.
        Uses the Facet API with a high limit to get all distinct codes.
        """
        if not self.client.collection_exists(self.COLLECTION_NAME):
            return set()

        console.print(
            "[cyan]Fetching existing codes from Qdrant to skip duplicates...[/cyan]"
        )

        existing_codes = set()

        try:
            response = self.client.facet(
                collection_name=self.COLLECTION_NAME,
                key="code",
                limit=50000,  # Adjust based on expected number of unique codes
                exact=True,
            )

            for hit in response.hits:
                existing_codes.add(hit.value)

            console.print(
                f"[green]Found {len(existing_codes)} existing codes in Qdrant.[/green]"
            )

        except Exception as e:
            console.print(f"[bold red]Error fetching existing codes: {e}[/bold red]")

        return existing_codes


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

    Filter logic applied in order:
      1. Include filter (whitelist): if provided, only codes matching the
         include list are kept. Unmatched include codes are reported.
      2. Exclude filter (blacklist): codes matching the exclude list are removed.
      3. Existing filter (skip duplicates): codes already present in Qdrant
         (existing_codes) are removed.

    All comparisons are normalized via normalize_code() (trimmed, uppercased).

    Returns:
        (final_working, include_matched, excluded_matched,
         include_unmatched, skipped_existing)
    """
    fetched_norm: Dict[str, str] = {normalize_code(c): c for c in codes}
    include_matched: List[str] = []
    include_unmatched: List[str] = []

    # 1. Apply Include Filter (whitelist)
    if include_codes:
        include_set: Set[str] = {normalize_code(c) for c in include_codes if c.strip()}
        if include_set:
            working: List[str] = []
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

    # 2. Apply Exclude Filter (blacklist)
    excluded_matched: List[str] = []
    if exclude_codes:
        exclude_set: Set[str] = {normalize_code(c) for c in exclude_codes if c.strip()}
        if exclude_set:
            kept: List[str] = []
            for code in working:
                if normalize_code(code) in exclude_set:
                    excluded_matched.append(code)
                else:
                    kept.append(code)
            working = kept

    # 3. Apply Existing Codes Filter (skip duplicates already in Qdrant)
    skipped_existing: List[str] = []
    final_working: List[str] = []

    # Normalize existing codes for comparison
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


def main(
    include_codes: Optional[List[str]] = None,
    exclude_codes: Optional[List[str]] = None,
):
    """Main remaining-codes checker logic."""
    store = JAVVideoStore()

    # Fetch all candidate codes
    codes = fetch_codes_from_endpoint()
    original_count = len(codes)

    # Get codes already in Qdrant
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
                    f"[yellow]Warning: {len(include_unmatched)} requested include code(s) not found in source.[/yellow]"
                )

        if exclude_codes:
            console.print(
                f"[cyan]Exclude filter: {len(excluded_matched)} code(s) removed.[/cyan]"
            )

        if existing_codes:
            console.print(
                f"[dim]Duplicate filter: {len(skipped_existing)} existing code(s) skipped.[/dim]"
            )

        console.print(
            f"[bold]Filtered: {original_count} -> {len(codes)} remaining codes to process.[/bold]"
        )

    # Only display the filtered codes
    if codes:
        console.print("\n[bold green]Filtered codes:[/bold green]")
        for code in codes:
            console.print(code)
    else:
        console.print("\n[bold green]No remaining codes to process.[/bold green]")

    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Check remaining codes to migrate to Qdrant"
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
    args = parser.parse_args()

    main(
        include_codes=args.include_codes,
        exclude_codes=args.exclude_codes,
    )
