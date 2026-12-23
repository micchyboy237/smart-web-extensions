import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: str | None = os.getenv("QDRANT_API_KEY", None)

    # Updated to V2 Collection
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "jav_videos_v2")

    # V2 Vector Names
    TITLE_DENSE_VECTOR: str = "title_vector"
    DETAILS_DENSE_VECTOR: str = "details_vector"
    TITLE_SPARSE_VECTOR: str = "title_sparse"
    DETAILS_SPARSE_VECTOR: str = "details_sparse"

    # Embedding Model Config (LG)
    EMBED_MODEL: str = os.getenv("EMBED_MODEL", "nomic-embed-text-v1.5")
    EMBED_DIMS: int = 768

    DEFAULT_SEARCH_LIMIT: int = 10


settings = Settings()
