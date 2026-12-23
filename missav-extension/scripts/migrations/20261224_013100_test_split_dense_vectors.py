"""
Test script for splitting dense AND sparse vectors into Title and Details.
Uses nomic-embed-text-v1.5 (LG) for higher accuracy and longer context.
Targets a temporary collection 'jav_videos_test' with codes 'juc' and 'ugug'.
"""

import logging
from typing import Any

# Switch to LG Model
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.adapters.llama_cpp.model_utils import get_model_ctx_embd_size
from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient
from qdrant_client.http import models

# Setup Logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

TEST_COLLECTION = "jav_videos_test"
SOURCE_COLLECTION = "jav_videos"
TARGET_CODES = ["juc", "ugug"]

ctx_info = get_model_ctx_embd_size(EMBED_MODEL_LG)
DENSE_DIM = ctx_info["embd_dims"]
UPSERT_BATCH_SIZE = 100


def connect():
    return QdrantClient(url=QDRANT_URL)


def create_test_collection(client: QdrantClient):
    if client.collection_exists(TEST_COLLECTION):
        logger.info(f"Deleting existing test collection: {TEST_COLLECTION}")
        client.delete_collection(TEST_COLLECTION)

    logger.info(f"Creating test collection: {TEST_COLLECTION} with IDF enabled")
    client.create_collection(
        collection_name=TEST_COLLECTION,
        vectors_config={
            "title_vector": models.VectorParams(
                size=DENSE_DIM, distance=models.Distance.COSINE
            ),
            "details_vector": models.VectorParams(
                size=DENSE_DIM, distance=models.Distance.COSINE
            ),
        },
        sparse_vectors_config={
            "title_sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
            "details_sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
        },
    )

    # Create payload indexes for filtering
    for field in ["code", "video_id", "genres"]:
        try:
            client.create_payload_index(
                TEST_COLLECTION, field, models.PayloadSchemaType.KEYWORD
            )
        except Exception as e:
            if "already exists" not in str(e).lower():
                logger.warning(f"Could not create index for {field}: {e}")


def safe_join_genres(genres: Any) -> str:
    """Safely join genres, handling None, strings, or lists."""
    if isinstance(genres, list):
        valid_genres = [g for g in genres if isinstance(g, str)]
        return ", ".join(valid_genres)
    elif isinstance(genres, str):
        return genres
    elif genres is None:
        return ""
    else:
        return str(genres)


def migrate_codes(client: QdrantClient):
    all_points_to_upsert = []

    for code in TARGET_CODES:
        logger.info(f"Fetching points for code: {code} from {SOURCE_COLLECTION}")

        query_filter = models.Filter(
            must=[
                models.FieldCondition(key="code", match=models.MatchValue(value=code))
            ]
        )

        offset = None
        while True:
            try:
                records, offset = client.scroll(
                    collection_name=SOURCE_COLLECTION,
                    scroll_filter=query_filter,
                    limit=100,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
            except Exception as e:
                logger.error(f"Failed to scroll collection: {e}")
                break

            if not records:
                break

            titles = []
            details = []

            for record in records:
                payload = record.payload
                if not payload:
                    continue

                title_part = payload.get("title", "")
                genres_part = safe_join_genres(payload.get("genres"))
                short_text = f"{title_part} {genres_part}".strip()
                long_text = payload.get("details", "") or ""

                titles.append(short_text)
                details.append(long_text)

            if titles:
                try:
                    # Use EMBED_MODEL_LG for both
                    title_vecs = jet_embed(
                        titles, model=EMBED_MODEL_LG, return_format="list"
                    )
                    detail_vecs = jet_embed(
                        details, model=EMBED_MODEL_LG, return_format="list"
                    )

                    for i, record in enumerate(records):
                        all_points_to_upsert.append(
                            models.PointStruct(
                                id=record.id,
                                vector={
                                    # Dense Vectors
                                    "title_vector": title_vecs[i],
                                    "details_vector": detail_vecs[i],
                                    # Sparse Vectors (Split)
                                    "title_sparse": models.Document(
                                        text=titles[i],
                                        model="Qdrant/bm25",
                                    ),
                                    "details_sparse": models.Document(
                                        text=details[i],
                                        model="Qdrant/bm25",
                                    ),
                                },
                                payload=record.payload,
                            )
                        )

                    logger.info(
                        f"Processed {len(records)} points for code {code}. Total in memory: {len(all_points_to_upsert)}"
                    )

                except Exception as e:
                    logger.error(f"Embedding failed for batch: {e}")
                    break

            if offset is None:
                break

    # Chunked Upsert to avoid 32MB limit
    if all_points_to_upsert:
        total = len(all_points_to_upsert)
        logger.info(f"Starting chunked upsert of {total} points...")

        for i in range(0, total, UPSERT_BATCH_SIZE):
            batch = all_points_to_upsert[i : i + UPSERT_BATCH_SIZE]
            try:
                client.upsert(TEST_COLLECTION, batch)
                logger.info(
                    f"Upserted batch {i // UPSERT_BATCH_SIZE + 1} ({len(batch)} points)"
                )
            except Exception as e:
                logger.error(f"❌ Upsert failed for batch starting at index {i}: {e}")
                break

        logger.info("✅ Test migration complete.")
    else:
        logger.warning("⚠️ No points found to migrate.")


if __name__ == "__main__":
    client = connect()
    create_test_collection(client)
    migrate_codes(client)
