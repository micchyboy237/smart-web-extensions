"""
Qdrant Migration Script for JAV Video Metadata.
Fetches codes from an endpoint, retrieves videos per code, and indexes them into Qdrant.
"""

import argparse
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import requests
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")

from db_postgres_helpers import get_videos_by_code
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import EMBED_DIMS, EMBED_MODEL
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
            text=texts, model=EMBED_MODEL, return_format="list", show_progress=False
        )

    def get_search_text(self, video: JavVideo) -> str:
        """Combine relevant fields for embedding."""
        parts = [video.title]
        if video.details:
            parts.append(video.details)
        if video.genres:
            parts.append(" ".join(video.genres))
        return " ".join(parts)


class JAVVideoStore:
    """Manages Qdrant collection creation and indexing."""

    COLLECTION_NAME = "jav_videos"
    DENSE_VECTOR_NAME = "semantic"
    SPARSE_VECTOR_NAME = "keyword_sparse"
    DENSE_DIM = EMBED_DIMS

    def __init__(self, url: str = QDRANT_URL, api_key: Optional[str] = None):
        self.client = QdrantClient(url=url, api_key=api_key)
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

    def upsert_batch(self, videos: List[JavVideo], batch_size: int = 20):
        """Insert or update a batch of videos using optimized jet_embed batching."""
        if not videos:
            return

        raw_search_texts = [self.embedding_service.get_search_text(v) for v in videos]

        # Truncate texts to fit model context
        search_texts = truncate_texts(
            texts=raw_search_texts,
            model=EMBED_MODEL,
            max_tokens=150,
            strict_sentences=True,
            show_progress=False,
        )

        # Generate dense vectors
        dense_vectors = self.embedding_service.embed_dense_batch(search_texts)

        points = []
        for i, video in enumerate(videos):
            point_id = str(uuid.uuid4())
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        self.DENSE_VECTOR_NAME: dense_vectors[i],
                        self.SPARSE_VECTOR_NAME: models.Document(
                            text=search_texts[i], model="Qdrant/bm25"
                        ),
                    },
                    payload=video.to_dict(),
                )
            )

            if len(points) >= batch_size:
                self.client.upsert(
                    collection_name=self.COLLECTION_NAME, points=points, wait=True
                )
                points = []

        if points:
            self.client.upsert(
                collection_name=self.COLLECTION_NAME, points=points, wait=True
            )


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

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        task = progress.add_task("[cyan]Processing codes...", total=len(codes))

        for code in codes:
            progress.update(task, description=f"Processing code: {code}")

            try:
                # 2. Fetch videos for THIS specific code only
                # Note: get_videos_by_code handles both str and list, but we pass str here
                db_rows = get_videos_by_code(code=code, complete_only=False)

                if db_rows:
                    videos = [JavVideo(**row) for row in db_rows]
                    # 3. Upsert videos for this code
                    store.upsert_batch(videos)

            except Exception as e:
                console.print(f"[red]Error processing code {code}: {e}[/red]")

            progress.advance(task)

    console.print("[bold green]Migration completed successfully.[/bold green]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate MissAV videos to Qdrant")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete and recreate the Qdrant collection before migrating",
    )
    args = parser.parse_args()

    main(recreate=args.recreate)
