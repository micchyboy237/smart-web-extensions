"""
Migration Script: Split Dense and Sparse Vectors for Weighted Search
Date: 2026-12-24
Goal: Create a new collection 'jav_videos_v2' with separate Title/Details vectors
and IDF-enabled sparse vectors for granular weighted search.
"""

import logging
from typing import Any

from jet.adapters.llama_cpp.config import EMBED_MODEL
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient
from qdrant_client.http import models

# Setup Logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

SOURCE_COLLECTION = "jav_videos"
TARGET_COLLECTION = "jav_videos_v2"
DENSE_DIM = 768
UPSERT_BATCH_SIZE = 100  # Keep batches small to avoid 32MB payload limit


def connect():
    return QdrantClient(url=QDRANT_URL)


def create_target_collection(client: QdrantClient):
    if client.collection_exists(TARGET_COLLECTION):
        logger.info(f"Deleting existing target collection: {TARGET_COLLECTION}")
        client.delete_collection(TARGET_COLLECTION)

    logger.info(f"Creating target collection: {TARGET_COLLECTION} with IDF enabled")
    client.create_collection(
        collection_name=TARGET_COLLECTION,
        vectors_config={
            "title_vector": models.VectorParams(
                size=DENSE_DIM, distance=models.Distance.COSINE
            ),
            "details_vector": models.VectorParams(
                size=DENSE_DIM, distance=models.Distance.COSINE
            ),
        },
        sparse_vectors_config={
            "title_sparse": models.SparseVectorParams(
                index=models.SparseIndexParams(modifier=models.Modifier.IDF)
            ),
            "details_sparse": models.SparseVectorParams(
                index=models.SparseIndexParams(modifier=models.Modifier.IDF)
            ),
        },
    )

    # Create payload indexes for filtering
    for field in ["code", "video_id", "genres", "episode"]:
        try:
            client.create_payload_index(
                TARGET_COLLECTION, field, models.PayloadSchemaType.KEYWORD
            )
        except Exception as e:
            if "already exists" not in str(e).lower():
                logger.warning(f"Could not create index for {field}: {e}")

    try:
        client.create_payload_index(
            TARGET_COLLECTION, "release_date", models.PayloadSchemaType.DATETIME
        )
    except Exception as e:
        if "already exists" not in str(e).lower():
            logger.warning(f"Could not create index for release_date: {e}")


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


def migrate_collection(client: QdrantClient):
    logger.info(f"Starting migration from {SOURCE_COLLECTION} to {TARGET_COLLECTION}")

    offset = None
    total_migrated = 0

    while True:
        try:
            records, offset = client.scroll(
                collection_name=SOURCE_COLLECTION,
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as e:
            logger.error(f"Failed to scroll source collection: {e}")
            break

        if not records:
            break

        batch_points = []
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
                # Dense Embeddings
                title_vecs = jet_embed(titles, model=EMBED_MODEL, return_format="list")
                detail_vecs = jet_embed(
                    details, model=EMBED_MODEL, return_format="list"
                )

                for i, record in enumerate(records):
                    batch_points.append(
                        models.PointStruct(
                            id=record.id,
                            vector={
                                # Dense Vectors
                                "title_vector": title_vecs[i],
                                "details_vector": detail_vecs[i],
                                # Sparse Vectors (Split with IDF)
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

            except Exception as e:
                logger.error(f"Embedding failed for batch: {e}")
                break

        # Chunked Upsert to avoid 32MB limit
        if batch_points:
            for i in range(0, len(batch_points), UPSERT_BATCH_SIZE):
                chunk = batch_points[i : i + UPSERT_BATCH_SIZE]
                try:
                    client.upsert(TARGET_COLLECTION, chunk)
                    total_migrated += len(chunk)
                    logger.info(f"Migrated {total_migrated} points so far...")
                except Exception as e:
                    logger.error(f"❌ Upsert failed for chunk: {e}")
                    break

        if offset is None:
            break

    logger.info(f"✅ Migration complete. Total points migrated: {total_migrated}")


if __name__ == "__main__":
    client = connect()
    create_target_collection(client)
    migrate_collection(client)
