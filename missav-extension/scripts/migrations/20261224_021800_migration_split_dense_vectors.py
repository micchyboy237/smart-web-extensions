"""
Migration Script: Split Dense and Sparse Vectors for Weighted Search
Date: 2026-12-24
Goal: Create a new collection 'jav_videos_v2' with separate Title/Details vectors
using nomic-embed-text-v1.5 (LG) and IDF-enabled sparse vectors.
Supports continuation by skipping already migrated codes.
"""

import argparse
import logging
from typing import Any, List, Tuple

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

SOURCE_COLLECTION = "jav_videos"
TARGET_COLLECTION = "jav_videos_v2"

ctx_info = get_model_ctx_embd_size(EMBED_MODEL_LG)
DENSE_DIM = ctx_info["embd_dims"]
UPSERT_BATCH_SIZE = 100


def connect():
    return QdrantClient(url=QDRANT_URL)


def create_target_collection(client: QdrantClient):
    if client.collection_exists(TARGET_COLLECTION):
        logger.info(f"Target collection {TARGET_COLLECTION} already exists.")
        return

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
            "title_sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
            "details_sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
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


def get_source_codes(client: QdrantClient) -> List[Tuple[str, int]]:
    """Fetch all unique codes from the source collection and sort by count (ascending)."""
    logger.info(f"Fetching all unique codes from {SOURCE_COLLECTION}...")
    try:
        response = client.facet(
            collection_name=SOURCE_COLLECTION, key="code", limit=50000, exact=True
        )
        code_counts = [(hit.value, hit.count) for hit in response.hits]
        sorted_codes = sorted(code_counts, key=lambda x: x[1])
        logger.info(f"Found {len(sorted_codes)} unique codes in source.")
        return sorted_codes
    except Exception as e:
        logger.error(f"Failed to fetch source codes: {e}")
        return []


def get_target_code_counts(client: QdrantClient) -> dict:
    """Fetch counts per code from the target collection to determine progress."""
    if not client.collection_exists(TARGET_COLLECTION):
        return {}

    logger.info(f"Checking existing progress in {TARGET_COLLECTION}...")
    try:
        response = client.facet(
            collection_name=TARGET_COLLECTION, key="code", limit=50000, exact=True
        )
        return {hit.value: hit.count for hit in response.hits}
    except Exception as e:
        logger.error(f"Failed to fetch target codes: {e}")
        return {}


def migrate_by_code(
    client: QdrantClient, sorted_codes: List[Tuple[str, int]], target_counts: dict
):
    total_migrated = 0
    total_codes = len(sorted_codes)
    skipped_count = 0

    for idx, (code, source_count) in enumerate(sorted_codes, 1):
        target_count = target_counts.get(code, 0)

        # Check if code is already fully migrated
        if target_count >= source_count:
            skipped_count += 1
            if idx % 10 == 0:  # Log every 10 skips to avoid spam
                logger.info(
                    f"[{idx}/{total_codes}] Skipped code: {code} (Already migrated: {target_count})"
                )
            continue

        logger.info(
            f"[{idx}/{total_codes}] Processing code: {code} (Source: {source_count}, Target: {target_count})"
        )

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

    logger.info(
        f"🎉 Migration complete. Total new points migrated: {total_migrated}. Skipped codes: {skipped_count}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate JAV videos to split vectors")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Delete existing target collection and start from scratch",
    )
    args = parser.parse_args()

    client = connect()

    if args.overwrite:
        if client.collection_exists(TARGET_COLLECTION):
            logger.info(f"--overwrite flag detected. Deleting {TARGET_COLLECTION}...")
            client.delete_collection(TARGET_COLLECTION)

    create_target_collection(client)

    sorted_codes = get_source_codes(client)
    if not sorted_codes:
        logger.error("No codes found to migrate.")
    else:
        target_counts = get_target_code_counts(client)
        migrate_by_code(client, sorted_codes, target_counts)
