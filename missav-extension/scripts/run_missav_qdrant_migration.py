"""
Qdrant Migration Script for JAV Video Metadata (Optimized).
Fetches codes from an endpoint, retrieves videos per code, and indexes them into Qdrant.
Skips codes that already exist in the target collection.
"""

import argparse
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, Generator, List, Optional, Set, Tuple

import requests
from rich.console import Console

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models
    from qdrant_client.http.exceptions import UnexpectedResponse
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")

from db_postgres_helpers import get_videos_by_code
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import (
    EMBED_DIMS,
    EMBED_DOC_PREFIX,
    EMBED_MODEL,
)
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL

console = Console()


@dataclass
class JavVideo:
    """
    A grouped JAV (Japanese Adult Video) entry.
    Maps directly to the user-provided TypedDict structure.
    """

    code: str
    episode: str
    id: str
    video_id: str
    video_count: int
    title: str
    thumbnail: Optional[str] = None
    preview: Optional[str] = None
    details: Optional[str] = None
    release_date: Optional[str] = None
    genres: Optional[List[str]] = None
    url: Optional[str] = None
    url_uncnsrd: Optional[str] = None
    url_engsub: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EmbeddingService:
    """Handles generation of dense vectors using jet adapters."""

    def embed_dense_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate dense vectors for a batch of texts using jet_embed."""
        if not texts:
            return []
        return jet_embed(
            text=texts, model=EMBED_MODEL, return_format="list", show_progress=True
        )

    def prepare_search_components(self, video: JavVideo) -> Tuple[str, str]:
        """
        Separate long-form text (details) from short-form text (title/genres).
        Returns: (short_text, long_text)
        """
        parts = [f"Title: {video.title}"]
        if video.genres:
            parts.append(f"Genres: {', '.join(video.genres)}")
        short_text = " ".join(parts)
        long_text = video.details if video.details else ""
        return short_text, long_text

    def combine_for_embedding(self, short_text: str, truncated_long_text: str) -> str:
        """Combine short and long text with prefixes for embedding."""
        combined = f"{short_text} {truncated_long_text}"
        if EMBED_DOC_PREFIX:
            return f"{EMBED_DOC_PREFIX}{combined}"
        return combined


class JAVVideoStore:
    """Manages Qdrant collection creation and indexing."""

    COLLECTION_NAME = "jav_videos"
    DENSE_VECTOR_NAME = "semantic"
    SPARSE_VECTOR_NAME = "keyword_sparse"
    DENSE_DIM = EMBED_DIMS

    def __init__(self, url: str = QDRANT_URL, api_key: Optional[str] = None):
        # Use gRPC for faster bulk uploads
        self.client = QdrantClient(
            url=url, api_key=api_key, timeout=300, prefer_grpc=True
        )
        self.embedding_service = EmbeddingService()

    def create_collection(self, recreate: bool = False):
        """Create the collection with performance-optimized configurations."""
        if recreate:
            if self.client.collection_exists(self.COLLECTION_NAME):
                self.client.delete_collection(self.COLLECTION_NAME)
                console.print(
                    f"[yellow]Deleted existing collection '{self.COLLECTION_NAME}'[/yellow]"
                )

        if not self.client.collection_exists(self.COLLECTION_NAME):
            console.print(
                f"[blue]Creating collection '{self.COLLECTION_NAME}'...[/blue]"
            )

            self.client.create_collection(
                collection_name=self.COLLECTION_NAME,
                vectors_config={
                    self.DENSE_VECTOR_NAME: models.VectorParams(
                        size=self.DENSE_DIM,
                        distance=models.Distance.COSINE,
                        memory=models.Memory.COLD,  # Store vectors on SSD to save RAM
                    ),
                },
                sparse_vectors_config={
                    self.SPARSE_VECTOR_NAME: models.SparseVectorParams(),
                },
                shard_number=2,  # Parallelize writes across shards
                optimizers_config=models.OptimizersConfigDiff(
                    default_segment_number=6,  # Match CPU cores for parallel indexing
                    max_segment_size=200000,  # Keep segments manageable
                    indexing_threshold=10000,  # Trigger indexing earlier
                ),
                hnsw_config=models.HnswConfigDiff(
                    m=16,
                    ef_construct=100,
                    memory=models.Memory.COLD,  # HNSW index on SSD too
                ),
            )
            console.print("[green]Collection created.[/green]")
            self._create_payload_indexes()
        else:
            console.print(
                f"[dim]Collection '{self.COLLECTION_NAME}' already exists.[/dim]"
            )
            self._create_payload_indexes()

    def _create_payload_indexes(self):
        """Create payload indexes for efficient filtering."""
        indexes_to_create = [
            ("code", models.PayloadSchemaType.KEYWORD),
            ("episode", models.PayloadSchemaType.KEYWORD),
            ("video_id", models.PayloadSchemaType.KEYWORD),
            ("genres", models.PayloadSchemaType.KEYWORD),
            ("release_date", models.PayloadSchemaType.DATETIME),
            ("video_count", models.PayloadSchemaType.INTEGER),
        ]
        for field_name, schema_type in indexes_to_create:
            try:
                self.client.create_payload_index(
                    collection_name=self.COLLECTION_NAME,
                    field_name=field_name,
                    field_schema=schema_type,
                )
            except Exception as e:
                if "already exists" not in str(e).lower():
                    console.print(
                        f"[yellow]Warning: Could not create index for {field_name}: {e}[/yellow]"
                    )
        console.print("[dim]Payload indexes configured.[/dim]")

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
        limit = 10000  # Fetch in batches if necessary, but facet limit usually handles top N

        # We use a very high limit to try and get all codes.
        # Note: If you have >10k unique codes, you might need to implement pagination
        # or use scroll, but facet is much faster for simple keyword lists.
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

    def generate_points(
        self, codes: List[str]
    ) -> Generator[models.PointStruct, None, None]:
        """
        Generator that fetches, embeds, and yields PointStructs.
        This allows streaming data to Qdrant without loading everything into memory.
        """
        total_codes = len(codes)

        for idx, code in enumerate(codes, 1):
            console.print(
                f"\n[cyan][{idx}/{total_codes}] Fetching & Embedding code: {code}[/cyan]"
            )

            try:
                db_rows = get_videos_by_code(code=code, complete_only=False)
                if not db_rows:
                    continue

                videos = [JavVideo(**row) for row in db_rows]

                # 1. Prepare texts
                short_texts = []
                long_texts = []
                for v in videos:
                    s, l = self.embedding_service.prepare_search_components(v)
                    short_texts.append(s)
                    long_texts.append(l)

                # 2. Truncate long texts
                truncated_long_texts = truncate_texts(
                    texts=long_texts,
                    model=EMBED_MODEL,
                    max_tokens=150,
                    strict_sentences=True,
                    show_progress=False,
                )

                # 3. Combine and embed
                final_search_texts = [
                    self.embedding_service.combine_for_embedding(s, t)
                    for s, t in zip(short_texts, truncated_long_texts)
                ]

                # Embed the whole batch for this code at once
                dense_vectors = self.embedding_service.embed_dense_batch(
                    final_search_texts
                )

                # 4. Yield Points
                for i, video in enumerate(videos):
                    point_id = str(uuid.uuid4())
                    yield models.PointStruct(
                        id=point_id,
                        vector={
                            self.DENSE_VECTOR_NAME: dense_vectors[i],
                            self.SPARSE_VECTOR_NAME: models.Document(
                                text=final_search_texts[i], model="Qdrant/bm25"
                            ),
                        },
                        payload=video.to_dict(),
                    )

            except Exception as e:
                console.print(f"[bold red]Error processing code {code}: {e}[/bold red]")
                continue

    def upsert_all(self, codes: List[str]):
        """
        Uses Qdrant's built-in parallel upload helper.
        """
        if not codes:
            console.print("[yellow]No codes to process.[/yellow]")
            return

        console.print(
            f"[bold]Starting parallel upload for {len(codes)} codes...[/bold]"
        )

        # Create a generator for the points
        points_generator = self.generate_points(codes)

        # upload_points handles batching, parallelism, and retries internally
        # parallel=4 uses 4 threads to send batches concurrently
        # batch_size=256 is optimal for network/CPU balance
        self.client.upload_points(
            collection_name=self.COLLECTION_NAME,
            points=points_generator,
            batch_size=256,
            parallel=4,
            max_retries=3,
        )

        console.print("\n[bold green]Migration completed successfully.[/bold green]")


def fetch_codes_from_endpoint() -> List[str]:
    """Fetch codes from the local facets endpoint."""
    url = "http://localhost:9001/facets/codes?completion_filter=all&min_count=20&min_complete=10"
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
) -> Tuple[List[str], List[str], List[str], List[str]]:
    """
    Apply include (whitelist), exclude (blacklist), and existing (skip) filters.
    """
    fetched_norm: Dict[str, str] = {normalize_code(c): c for c in codes}
    include_matched: List[str] = []
    include_unmatched: List[str] = []

    # 1. Apply Include Filter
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

    # 2. Apply Exclude Filter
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

    # 3. Apply Existing Codes Filter (Skip Duplicates)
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
    recreate: bool = False,
    include_codes: Optional[List[str]] = None,
    exclude_codes: Optional[List[str]] = None,
):
    """Main migration logic."""
    store = JAVVideoStore()
    store.create_collection(recreate=recreate)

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
            f"[bold]Filtered: {original_count} -> {len(codes)} new codes to process.[/bold]"
        )

    store.upsert_all(codes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate MissAV videos to Qdrant")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the Qdrant collection",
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
        recreate=args.recreate,
        include_codes=args.include_codes,
        exclude_codes=args.exclude_codes,
    )
