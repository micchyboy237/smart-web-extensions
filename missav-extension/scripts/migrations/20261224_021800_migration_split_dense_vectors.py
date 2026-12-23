"""
Migration Script: Split Dense and Sparse Vectors for Weighted Search
Date: 2026-12-24
Goal: Create a new collection 'jav_videos_v2' with separate Title/Details vectors
using nomic-embed-text-v1.5 (LG) and IDF-enabled sparse vectors.
Processes data code-by-code, starting with the least populated codes.
"""

import logging
from typing import Any, List, Tuple

# Switch to LG Model
from jet.adapters.llama_cpp.config import EMBED_DIMS_LG, EMBED_MODEL_LG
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
DENSE_DIM = EMBED_DIMS_LG  # Use LG dims (768)
UPSERT_BATCH_SIZE = 100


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


def get_sorted_codes(client: QdrantClient) -> List[Tuple[str, int]]:
    """Fetch all unique codes from the source collection and sort by count (ascending)."""
    logger.info(f"Fetching all unique codes from {SOURCE_COLLECTION}...")
    try:
        response = client.facet(
            collection_name=SOURCE_COLLECTION,
            key="code",
            limit=50000,  # High limit to ensure we get all codes
            exact=True,
        )
        # Extract (code, count) pairs
        code_counts = [(hit.value, hit.count) for hit in response.hits]

        # Sort by count in ascending order (least count first)
        sorted_codes = sorted(code_counts, key=lambda x: x[1])

        logger.info(
            f"Found {len(sorted_codes)} unique codes. Sorted by count (ascending)."
        )
        if sorted_codes:
            logger.info(
                f"Smallest code: {sorted_codes[0][0]} ({sorted_codes[0][1]} points)"
            )
            logger.info(
                f"Largest code: {sorted_codes[-1][0]} ({sorted_codes[-1][1]} points)"
            )

        return sorted_codes
    except Exception as e:
        logger.error(f"Failed to fetch codes: {e}")
        return []


def migrate_by_code(client: QdrantClient, sorted_codes: List[Tuple[str, int]]):
    total_migrated = 0
    total_codes = len(sorted_codes)

    for idx, (code, count) in enumerate(sorted_codes, 1):
        logger.info(f"[{idx}/{total_codes}] Processing code: {code} (Count: {count})")

        query_filter = models.Filter(
            must=[
                models.FieldCondition(key="code", match=models.MatchValue(value=code))
            ]
        )

        offset = None
        code_points = []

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
                logger.error(f"Failed to scroll for code {code}: {e}")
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
                        code_points.append(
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
                    logger.error(f"Embedding failed for code {code}: {e}")
                    break

            if offset is None:
                break

        # Commit updates for this code
        if code_points:
            try:
                # Upsert in chunks to avoid payload limits
                for i in range(0, len(code_points), UPSERT_BATCH_SIZE):
                    chunk = code_points[i : i + UPSERT_BATCH_SIZE]
                    client.upsert(TARGET_COLLECTION, chunk)

                total_migrated += len(code_points)
                logger.info(f"✅ Committed {len(code_points)} points for code {code}")
            except Exception as e:
                logger.error(f"❌ Failed to upsert code {code}: {e}")
        else:
            logger.warning(f"⚠️ No points processed for code {code}")

    logger.info(f"🎉 Migration complete. Total points migrated: {total_migrated}")


if __name__ == "__main__":
    client = connect()
    create_target_collection(client)
    sorted_codes = get_sorted_codes(client)
    if sorted_codes:
        migrate_by_code(client, sorted_codes)
    else:
        logger.error("No codes found to migrate.")
