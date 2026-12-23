"""
Migration Script: Split Dense and Sparse Vectors for Weighted Search
Date: 2026-12-24
Goal: Create a new collection 'jav_videos_v2' with separate Title/Details vectors
using nomic-embed-text-v1.5 (LG) and IDF-enabled sparse vectors.
Supports continuation by skipping already migrated codes.
Includes a remediation phase to fix items exceeding token limits.
"""

import argparse
import logging
from typing import Any, List, Tuple

# Switch to LG Model and Utils
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.adapters.llama_cpp.model_utils import get_model_ctx_embd_size
from jet.adapters.llama_cpp.token_utils import count_tokens
from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient
from qdrant_client.http import models

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

SOURCE_COLLECTION = "jav_videos"
TARGET_COLLECTION = "jav_videos_v2"
UPSERT_BATCH_SIZE = 100
MAX_DETAIL_TOKENS = 500  # Safe limit to fit multiple texts in one server batch

# Dynamically get dimensions from the model metadata
try:
    ctx_info = get_model_ctx_embd_size(EMBED_MODEL_LG)
    DENSE_DIM = ctx_info["embd_dims"]
    logger.info(f"Detected Embedding Dimensions for {EMBED_MODEL_LG}: {DENSE_DIM}")
except Exception as e:
    logger.warning(
        f"Could not fetch model dims via API, falling back to config. Error: {e}"
    )
    from jet.adapters.llama_cpp.config import EMBED_DIMS_LG

    DENSE_DIM = EMBED_DIMS_LG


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
            "title_sparse": models.SparseVectorParams(
                index=models.SparseIndexParams(modifier=models.Modifier.IDF)
            ),
            "details_sparse": models.SparseVectorParams(
                index=models.SparseIndexParams(modifier=models.Modifier.IDF)
            ),
        },
    )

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
        if target_count >= source_count:
            skipped_count += 1
            continue

        logger.info(
            f"[{idx}/{total_codes}] Processing code: {code} (Source: {source_count}, Target: {target_count})"
        )

        query_filter = models.Filter(
            must=[
                models.FieldCondition(key="code", match=models.MatchValue(value=code))
            ]
        )

        all_records = []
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
                logger.error(f"Failed to scroll for code {code}: {e}")
                break
            if not records:
                break
            all_records.extend(records)
            if offset is None:
                break

        if not all_records:
            continue

        titles = []
        details_raw = []
        for record in all_records:
            payload = record.payload
            if not payload:
                continue
            title_part = payload.get("title", "")
            genres_part = safe_join_genres(payload.get("genres"))
            short_text = f"{title_part} {genres_part}".strip()
            long_text = payload.get("details", "") or ""
            titles.append(short_text)
            details_raw.append(long_text)

        logger.info(f"Truncating details for {code} to {MAX_DETAIL_TOKENS} tokens...")
        details_truncated = truncate_texts(
            texts=details_raw,
            model=EMBED_MODEL_LG,
            max_tokens=MAX_DETAIL_TOKENS,
            strict_sentences=True,
            show_progress=False,
        )

        try:
            logger.info(f"Embedding {len(titles)} titles and details for {code}...")
            title_vecs = jet_embed(
                titles,
                model=EMBED_MODEL_LG,
                return_format="list",
                show_progress=True,
                progress_description=f"Embedding Titles ({code})",
            )
            detail_vecs = jet_embed(
                details_truncated,
                model=EMBED_MODEL_LG,
                return_format="list",
                show_progress=True,
                progress_description=f"Embedding Details ({code})",
            )

            code_points = []
            for i, record in enumerate(all_records):
                raw_detail = details_raw[i]
                code_points.append(
                    models.PointStruct(
                        id=record.id,
                        vector={
                            "title_vector": title_vecs[i],
                            "details_vector": detail_vecs[i],
                            "title_sparse": models.Document(
                                text=titles[i], model="Qdrant/bm25"
                            ),
                            "details_sparse": models.Document(
                                text=raw_detail, model="Qdrant/bm25"
                            ),
                        },
                        payload=record.payload,
                    )
                )

            for i in range(0, len(code_points), UPSERT_BATCH_SIZE):
                chunk = code_points[i : i + UPSERT_BATCH_SIZE]
                client.upsert(TARGET_COLLECTION, chunk)

            total_migrated += len(code_points)
            logger.info(f"✅ Committed {len(code_points)} points for code {code}")

        except Exception as e:
            logger.error(f"❌ Failed to process code {code}: {e}")
            import traceback

            traceback.print_exc()

    logger.info(
        f"🎉 Main Migration complete. Total new points migrated: {total_migrated}. Skipped codes: {skipped_count}"
    )


def remediate_long_details(client: QdrantClient):
    """
    Scans the target collection for items where details exceed MAX_DETAIL_TOKENS
    and re-processes them with truncation.
    """
    if not client.collection_exists(TARGET_COLLECTION):
        return

    logger.info(
        f"🔍 Starting Remediation Phase: Checking for details > {MAX_DETAIL_TOKENS} tokens..."
    )

    offset = None
    points_to_fix = []

    # 1. Identify points needing fixes
    while True:
        records, offset = client.scroll(
            collection_name=TARGET_COLLECTION,
            limit=100,
            offset=offset,
            with_payload=["details"],
            with_vectors=False,
        )
        if not records:
            break

        for record in records:
            details = record.payload.get("details", "") if record.payload else ""
            if (
                details
                and count_tokens(details, model=EMBED_MODEL_LG) > MAX_DETAIL_TOKENS
            ):
                points_to_fix.append(record.id)

        if offset is None:
            break

    if not points_to_fix:
        logger.info("✅ No items found exceeding token limit in target collection.")
        return

    logger.info(
        f"⚠️ Found {len(points_to_fix)} items exceeding token limit. Re-processing..."
    )

    # 2. Process and Update in batches
    for i in range(0, len(points_to_fix), UPSERT_BATCH_SIZE):
        batch_ids = points_to_fix[i : i + UPSERT_BATCH_SIZE]

        # Fetch full data for these IDs from SOURCE to get original text
        # Note: We assume IDs are consistent between source and target
        filter_ids = models.Filter(must=[models.HasIdCondition(has_id=batch_ids)])
        source_records = client.scroll(
            collection_name=SOURCE_COLLECTION,
            scroll_filter=filter_ids,
            limit=len(batch_ids),
            with_payload=True,
            with_vectors=False,
        )[0]

        if not source_records:
            continue

        titles = []
        details_raw = []
        ids = []

        for rec in source_records:
            p = rec.payload
            if not p:
                continue
            ids.append(rec.id)
            titles.append(
                f"{p.get('title', '')} {safe_join_genres(p.get('genres'))}".strip()
            )
            details_raw.append(p.get("details", ""))

        if not ids:
            continue

        details_truncated = truncate_texts(
            texts=details_raw,
            model=EMBED_MODEL_LG,
            max_tokens=MAX_DETAIL_TOKENS,
            strict_sentences=True,
            show_progress=False,
        )

        title_vecs = jet_embed(
            titles, model=EMBED_MODEL_LG, return_format="list", show_progress=False
        )
        detail_vecs = jet_embed(
            details_truncated,
            model=EMBED_MODEL_LG,
            return_format="list",
            show_progress=False,
        )

        update_points = []
        for j, pid in enumerate(ids):
            update_points.append(
                models.PointStruct(
                    id=pid,
                    vector={
                        "title_vector": title_vecs[j],
                        "details_vector": detail_vecs[j],
                        "title_sparse": models.Document(
                            text=titles[j], model="Qdrant/bm25"
                        ),
                        "details_sparse": models.Document(
                            text=details_raw[j], model="Qdrant/bm25"
                        ),
                    },
                )
            )

        # Use upsert to update vectors.
        # In Qdrant, upserting with the same ID updates the point.
        client.upsert(TARGET_COLLECTION, update_points)
        logger.info(
            f"   Fixed batch {i // UPSERT_BATCH_SIZE + 1} ({len(update_points)} points)"
        )

    logger.info("✅ Remediation Phase Complete.")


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
    if sorted_codes:
        target_counts = get_target_code_counts(client)
        migrate_by_code(client, sorted_codes, target_counts)

    # Always run remediation to catch any remaining long details
    remediate_long_details(client)
