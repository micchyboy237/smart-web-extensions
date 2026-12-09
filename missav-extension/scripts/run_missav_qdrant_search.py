"""
Qdrant Configuration and Search Engine for JAV Video Metadata.

This module demonstrates how to index, store, and search JAV video metadata
using Qdrant's hybrid search capabilities (Dense + Sparse vectors) and
payload filtering, integrated with custom llama.cpp adapters.
"""

import uuid
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

# Third-party imports
try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")

# Local imports from jet project
from jet.adapters.llama_cpp.config import EMBED_DIMS
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL

# ---------------------------------------------------------------------------
# Data Model
# ---------------------------------------------------------------------------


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
    release_date: Optional[str] = None  # ISO 8601 string
    genres: Optional[List[str]] = None
    url: Optional[str] = None
    url_uncnsrd: Optional[str] = None
    url_engsub: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Embedding Service (Custom llama.cpp Integration)
# ---------------------------------------------------------------------------


class EmbeddingService:
    """Handles generation of dense vectors using jet adapters."""

    def embed_dense_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate dense vectors for a batch of texts using jet_embed."""
        if not texts:
            return []
        # jet_embed handles batching, threading, and progress bars internally
        return jet_embed(text=texts, return_format="list", show_progress=True)

    def embed_dense_single(self, text: str) -> List[float]:
        """Generate a dense vector for a single text."""
        return jet_embed(text=text, return_format="list")

    def get_search_text(self, video: JavVideo) -> str:
        """Combine relevant fields for embedding."""
        parts = [video.title]
        if video.details:
            parts.append(video.details)
        if video.genres:
            parts.append(" ".join(video.genres))
        return " ".join(parts)


# ---------------------------------------------------------------------------
# Qdrant Manager
# ---------------------------------------------------------------------------


class JAVVideoStore:
    """Manages Qdrant collection creation, indexing, and searching."""

    COLLECTION_NAME = "jav_videos"
    DENSE_VECTOR_NAME = "semantic"
    SPARSE_VECTOR_NAME = "keyword_sparse"

    # Use dimension from your config
    DENSE_DIM = EMBED_DIMS

    def __init__(self, url: str = QDRANT_URL, api_key: Optional[str] = None):
        self.client = QdrantClient(url=url, api_key=api_key)
        self.embedding_service = EmbeddingService()

    def create_collection(self, recreate: bool = False):
        """Create the collection with appropriate vector and payload configurations."""
        if recreate:
            if self.client.collection_exists(self.COLLECTION_NAME):
                self.client.delete_collection(self.COLLECTION_NAME)
                print(f"Deleted existing collection '{self.COLLECTION_NAME}'")

        if not self.client.collection_exists(self.COLLECTION_NAME):
            print(f"Creating collection '{self.COLLECTION_NAME}'...")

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
            print("Collection created.")

            self._create_payload_indexes()
        else:
            print(f"Collection '{self.COLLECTION_NAME}' already exists.")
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
                    print(f"Warning: Could not create index for {field_name}: {e}")

        print("Payload indexes configured.")

    def upsert_batch(self, videos: List[JavVideo], batch_size: int = 100):
        """Insert or update a batch of videos using optimized jet_embed batching."""
        if not videos:
            return

        print(f"Preparing to upsert {len(videos)} videos...")

        # 1. Prepare all search texts
        search_texts = [self.embedding_service.get_search_text(v) for v in videos]

        # 2. Generate ALL dense embeddings in one go (highly efficient with jet_embed)
        dense_vectors = self.embedding_service.embed_dense_batch(search_texts)

        # 3. Construct Points
        points = []
        for i, video in enumerate(videos):
            # FIX: Use a UUID for the Point ID instead of the string video_id
            # You can also use hash(uuid.UUID(video.video_id)) if you want deterministic IDs
            point_id = str(uuid.uuid4())

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        self.DENSE_VECTOR_NAME: dense_vectors[i],
                        # Use models.Document to let Qdrant handle sparse/BM25 generation
                        self.SPARSE_VECTOR_NAME: models.Document(
                            text=search_texts[i], model="Qdrant/bm25"
                        ),
                    },
                    payload=video.to_dict(),
                )
            )

            # Upsert in chunks to manage memory/network load
            if len(points) >= batch_size:
                self.client.upsert(
                    collection_name=self.COLLECTION_NAME, points=points, wait=True
                )
                print(f"Upserted batch of {len(points)} videos.")
                points = []

        if points:
            self.client.upsert(
                collection_name=self.COLLECTION_NAME, points=points, wait=True
            )
            print(f"Upserted final batch of {len(points)} videos.")

    # -----------------------------------------------------------------------
    # Search Methods
    # -----------------------------------------------------------------------

    def search_hybrid(self, query: str, limit: int = 10) -> List[Dict]:
        """
        Perform hybrid search combining semantic (dense) and keyword (sparse) results.
        """
        # 1. Embed query using jet adapter for dense part
        dense_query = self.embedding_service.embed_dense_single(query)

        # 2. Execute Hybrid Query
        results = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_query,
                    using=self.DENSE_VECTOR_NAME,
                    limit=limit * 2,
                ),
                models.Prefetch(
                    # Use models.Document for sparse/BM25
                    query=models.Document(text=query, model="Qdrant/bm25"),
                    using=self.SPARSE_VECTOR_NAME,
                    limit=limit * 2,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )

        return [point.payload for point in results.points]

    def search_by_code(self, code: str, limit: int = 10) -> List[Dict]:
        """Search for videos by exact studio/series code."""
        results = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=code.lower())
                    )
                ]
            ),
            limit=limit,
            with_payload=True,
        )
        return [point.payload for point in results.points]

    def search_by_genre(self, genres: List[str], limit: int = 10) -> List[Dict]:
        """Search for videos containing specific genres."""
        results = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="genres", match=models.MatchAny(any=genres)
                    )
                ]
            ),
            limit=limit,
            with_payload=True,
        )
        return [point.payload for point in results.points]

    def search_recent(self, days: int = 30, limit: int = 10) -> List[Dict]:
        """Search for videos released in the last N days."""
        from datetime import datetime, timedelta

        cutoff_date = (datetime.utcnow() - timedelta(days=days)).isoformat() + "Z"

        results = self.client.query_points(
            collection_name=self.COLLECTION_NAME,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="release_date", range=models.Range(gte=cutoff_date)
                    )
                ]
            ),
            limit=limit,
            with_payload=True,
        )
        return [point.payload for point in results.points]


# ---------------------------------------------------------------------------
# Main Execution Example
# ---------------------------------------------------------------------------


def main(videos: List[JavVideo]):
    """Example usage of the JAVVideoStore."""

    # Initialize store
    store = JAVVideoStore()

    # Create collection and indexes
    store.create_collection(recreate=False)

    # Upsert data
    print("\n--- Upserting Data ---")
    store.upsert_batch(videos)

    # Perform searches
    print("\n--- Hybrid Search: 'action adventure' ---")
    results = store.search_hybrid("action adventure")
    for r in results:
        print(f"- {r['video_id']}: {r['title']}")

    print("\n--- Search by Code: 'ssis' ---")
    results = store.search_by_code("ssis")
    for r in results:
        print(f"- {r['video_id']}: {r['title']}")

    print("\n--- Search by Genre: ['Drama'] ---")
    results = store.search_by_genre(["Drama"])
    for r in results:
        print(f"- {r['video_id']}: {r['title']}")


if __name__ == "__main__":
    # Example: Replace with your actual data source
    # from db_postgres_helpers import get_videos_by_code
    # code = "ssis"
    # videos = get_videos_by_code(code)

    # Dummy data for testing
    dummy_videos = [
        JavVideo(
            code="ssis",
            episode="999",
            id="jav-ssis999-cens",
            video_id="ssis-999",
            video_count=2,
            title="SSIS-999: Amazing Storyline Example",
            details="A compelling narrative about...",
            release_date="2023-10-15T00:00:00Z",
            genres=["Drama", "Romance"],
            url="https://example.com/ssis-999-censored",
            url_uncnsrd="https://example.com/ssis-999-uncensored",
        ),
        JavVideo(
            code="pred",
            episode="012",
            id="jav-pred012-cens",
            video_id="pred-012",
            video_count=1,
            title="PRED-012: Action Packed Adventure",
            details="High energy action sequence...",
            release_date="2023-11-01T00:00:00Z",
            genres=["Action", "Adventure"],
            url="https://example.com/pred-012",
        ),
    ]
    main(dummy_videos)
