"""
Diagnostic Script: Check for Details Exceeding Token Limit
Goal: Identify videos in 'jav_videos' where 'details' exceed MAX_DETAIL_TOKENS
and save the results to a JSON file.
"""

import json
import logging
import shutil
from pathlib import Path

from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.token_utils import count_tokens
from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

SOURCE_COLLECTION = "jav_videos"
MAX_DETAIL_TOKENS = 500

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "long_details_report.json"


def connect():
    return QdrantClient(url=QDRANT_URL)


def check_long_details(client: QdrantClient):
    logger.info(
        f"Scanning {SOURCE_COLLECTION} for details > {MAX_DETAIL_TOKENS} tokens..."
    )

    offset = None
    total_checked = 0
    exceeding_count = 0
    max_tokens_found = 0
    exceeding_items = []  # Store all items that exceed the limit

    while True:
        records, offset = client.scroll(
            collection_name=SOURCE_COLLECTION,
            limit=100,
            offset=offset,
            with_payload=["details", "video_id", "title", "code"],
            with_vectors=False,
        )

        if not records:
            break

        for record in records:
            payload = record.payload
            if not payload:
                continue

            details = payload.get("details", "")
            if not details:
                continue

            # Count tokens using the local tokenizer for speed
            token_count = count_tokens(details, model=EMBED_MODEL_LG)

            total_checked += 1
            if token_count > max_tokens_found:
                max_tokens_found = token_count

            if token_count > MAX_DETAIL_TOKENS:
                exceeding_count += 1
                exceeding_items.append(
                    {
                        "id": str(record.id),
                        "video_id": payload.get("video_id"),
                        "code": payload.get("code"),
                        "title": payload.get("title", ""),
                        "token_count": token_count,
                        "details_preview": details[:200] + "..."
                        if len(details) > 200
                        else details,
                    }
                )

        if offset is None:
            break

        if total_checked % 1000 == 0:
            logger.info(
                f"Checked {total_checked} records... Found {exceeding_count} exceeding limit."
            )

    logger.info(f"✅ Scan Complete.")
    logger.info(f"Total Checked: {total_checked}")
    logger.info(
        f"Exceeding {MAX_DETAIL_TOKENS} tokens: {exceeding_count} ({(exceeding_count / total_checked * 100):.2f}%)"
        if total_checked > 0
        else "0%"
    )
    logger.info(f"Max Tokens Found: {max_tokens_found}")

    # Save to JSON
    if exceeding_items:
        report = {
            "summary": {
                "total_checked": total_checked,
                "exceeding_count": exceeding_count,
                "max_tokens_found": max_tokens_found,
                "limit": MAX_DETAIL_TOKENS,
            },
            "items": exceeding_items,
        }

        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        logger.info(f"💾 Saved detailed report to: {OUTPUT_FILE}")
        logger.info(f"Top 5 Examples:")
        for ex in exceeding_items[:5]:
            logger.info(
                f"  - {ex['video_id']}: {ex['token_count']} tokens | Title: {ex['title'][:50]}..."
            )
    else:
        logger.info("No items found exceeding the token limit.")


if __name__ == "__main__":
    client = connect()
    check_long_details(client)
