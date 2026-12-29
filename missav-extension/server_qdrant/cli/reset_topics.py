import shutil
from pathlib import Path

from app.config import settings
from app.db import get_qdrant_client


def reset_topics():
    client = get_qdrant_client()

    # 1. Delete Qdrant Collection
    if client.collection_exists(settings.TOPICS_COLLECTION):
        client.delete_collection(settings.TOPICS_COLLECTION)
        print(f"✅ Collection '{settings.TOPICS_COLLECTION}' deleted from Qdrant.")
    else:
        print(f"ℹ️ Collection '{settings.TOPICS_COLLECTION}' does not exist in Qdrant.")

    # 2. Delete Local Model Directory
    model_dir = Path(settings.TOPIC_MODEL_DIR)
    if model_dir.exists():
        shutil.rmtree(model_dir)
        print(f"✅ Local model directory '{model_dir}' deleted.")
    else:
        print(f"ℹ️ Local model directory '{model_dir}' does not exist.")


if __name__ == "__main__":
    reset_topics()
