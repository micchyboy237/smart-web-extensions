import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: str | None = os.getenv("QDRANT_API_KEY", None)
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "jav_videos_v2")
    TITLE_DENSE_VECTOR: str = "title_vector"
    DETAILS_DENSE_VECTOR: str = "details_vector"
    TITLE_SPARSE_VECTOR: str = "title_sparse"
    DETAILS_SPARSE_VECTOR: str = "details_sparse"
    EMBED_MODEL: str = os.getenv("EMBED_MODEL", "nomic-embed-text-v1.5")
    EMBED_DIMS: int = 768
    DEFAULT_SEARCH_LIMIT: int = 10
    TOPICS_COLLECTION: str = os.getenv("TOPICS_COLLECTION", "jav_topics_v1")
    TOPIC_MODEL_DIR: str = os.getenv("TOPIC_MODEL_DIR", "data/topic_models")


settings = Settings()
