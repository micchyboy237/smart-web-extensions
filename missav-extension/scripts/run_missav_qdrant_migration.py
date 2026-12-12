"""
Qdrant Migration Script for JAV Video Metadata.
Fetches codes from an endpoint, retrieves videos per code, and indexes them into Qdrant.
"""

import argparse
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests
from rich.console import Console
from tqdm import tqdm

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
        # show_progress=True allows jet_embed to manage its own internal progress bar
        return jet_embed(
            text=texts, model=EMBED_MODEL, return_format="list", show_progress=True
        )

    def prepare_search_components(self, video: JavVideo) -> Tuple[str, str]:
        """
        Separate long-form text (details) from short-form text (title/genres).
        Returns: (short_text, long_text)
        """
        # Short text: Title and Genres (kept intact)
        parts = [f"Title: {video.title}"]
        if video.genres:
            parts.append(f"Genres: {', '.join(video.genres)}")
        short_text = " ".join(parts)

        # Long text: Details (subject to truncation)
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
        # Increase timeout to 300 seconds (5 minutes) to handle large payloads/batches
        self.client = QdrantClient(url=url, api_key=api_key, timeout=300)
        self.embedding_service = EmbeddingService()

    def create_collection(self, recreate: bool = False):
        """Create the collection with appropriate vector and payload configurations."""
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
                    ),
                },
                sparse_vectors_config={
                    self.SPARSE_VECTOR_NAME: models.SparseVectorParams(),
                },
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

    def upsert_with_retry(self, points: List[models.PointStruct], max_retries: int = 3):
        """Upsert points with exponential backoff retry logic."""
        for attempt in range(max_retries):
            try:
                self.client.upsert(
                    collection_name=self.COLLECTION_NAME, points=points, wait=True
                )
                return True
            except Exception as e:
                wait_time = 2 ** (attempt + 1)
                console.print(
                    f"[yellow]Attempt {attempt + 1}/{max_retries} failed: {e}. Retrying in {wait_time}s...[/yellow]"
                )
                time.sleep(wait_time)

        console.print(
            f"[bold red]Failed to upsert batch after {max_retries} attempts.[/bold red]"
        )
        return False

    def upsert_batch(self, videos: List[JavVideo], batch_size: int = 20):
        """Insert or update a batch of videos using optimized jet_embed batching."""
        if not videos:
            return

        console.print(f"  [dim]Processing {len(videos)} videos for embedding...[/dim]")

        # 1. Prepare components
        short_texts = []
        long_texts = []

        for v in videos:
            short, long = self.embedding_service.prepare_search_components(v)
            short_texts.append(short)
            long_texts.append(long)

        # 2. Truncate ONLY the long texts (details)
        # show_progress=True kept as requested
        truncated_long_texts = truncate_texts(
            texts=long_texts,
            model=EMBED_MODEL,
            max_tokens=150,
            strict_sentences=True,
            show_progress=False,
        )

        # 3. Combine and add prefix
        final_search_texts = [
            self.embedding_service.combine_for_embedding(s, t)
            for s, t in zip(short_texts, truncated_long_texts)
        ]

        # 4. Generate dense vectors
        # show_progress=True kept as requested
        dense_vectors = self.embedding_service.embed_dense_batch(final_search_texts)

        points = []
        # Use tqdm for the video iteration to track progress without conflicting with rich
        for i, video in enumerate(
            tqdm(videos, desc="  Preparing Points", unit="vid", ncols=80)
        ):
            point_id = str(uuid.uuid4())
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        self.DENSE_VECTOR_NAME: dense_vectors[i],
                        self.SPARSE_VECTOR_NAME: models.Document(
                            text=final_search_texts[i], model="Qdrant/bm25"
                        ),
                    },
                    payload=video.to_dict(),
                )
            )

            if len(points) >= batch_size:
                success = self.upsert_with_retry(points)
                if not success:
                    console.print(
                        f"[red]Skipping remaining points for this code due to persistent errors.[/red]"
                    )
                    return
                points = []

        if points:
            success = self.upsert_with_retry(points)
            if not success:
                console.print(
                    f"[red]Skipping final batch due to persistent errors.[/red]"
                )
                return

        console.print(f"  [green]Successfully upserted {len(videos)} videos.[/green]")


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


def main(recreate: bool = False):
    """Main migration logic."""
    store = JAVVideoStore()
    store.create_collection(recreate=recreate)

    # 1. Get all codes
    codes = fetch_codes_from_endpoint()

    if not codes:
        console.print("[yellow]No codes found to process.[/yellow]")
        return

    console.print(f"[bold]Starting migration for {len(codes)} codes...[/bold]")

    total_codes = len(codes)
    failed_codes = []

    for idx, code in enumerate(codes, 1):
        console.print(f"\n[cyan][{idx}/{total_codes}] Processing code: {code}[/cyan]")

        try:
            # 2. Fetch videos for THIS specific code only
            db_rows = get_videos_by_code(code=code, complete_only=False)

            if db_rows:
                videos = [JavVideo(**row) for row in db_rows]
                console.print(f"  Found {len(videos)} videos for code '{code}'.")

                # 3. Upsert videos for this code
                store.upsert_batch(videos)
            else:
                console.print(f"  [dim]No videos found for code '{code}'.[/dim]")

        except Exception as e:
            console.print(f"[bold red]Error processing code {code}: {e}[/bold red]")
            failed_codes.append(code)
            # Continue to next code instead of crashing

    console.print("\n[bold green]Migration completed.[/bold green]")
    if failed_codes:
        console.print(
            f"[yellow]Failed codes ({len(failed_codes)}): {failed_codes}[/yellow]"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate MissAV videos to Qdrant")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the Qdrant collection before migrating",
    )
    args = parser.parse_args()

    main(recreate=args.recreate)
