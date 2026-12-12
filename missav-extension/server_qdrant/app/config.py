import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: str | None = os.getenv("QDRANT_API_KEY", None)
    COLLECTION_NAME: str = "jav_videos"
    DENSE_VECTOR_NAME: str = "semantic"
    SPARSE_VECTOR_NAME: str = "keyword_sparse"
    EMBED_DIMS: int = 768
    DEFAULT_SEARCH_LIMIT: int = 10


settings = Settings()
