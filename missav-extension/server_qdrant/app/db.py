from app.config import settings
from qdrant_client import QdrantClient


def get_qdrant_client() -> QdrantClient:
    """
    Creates and returns a Qdrant client instance.
    """
    client = QdrantClient(
        url=settings.QDRANT_URL,
        api_key=settings.QDRANT_API_KEY,
        timeout=300,
        prefer_grpc=False,
    )
    return client
