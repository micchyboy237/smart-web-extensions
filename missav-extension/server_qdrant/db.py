from config import settings
from qdrant_client import QdrantClient


def get_qdrant_client() -> QdrantClient:
    """
    Creates and returns a Qdrant client instance.
    In a production app, you might want to cache this or use a dependency injection framework.
    """
    client = QdrantClient(
        url=settings.QDRANT_URL,
        api_key=settings.QDRANT_API_KEY,
        timeout=30,
        prefer_grpc=False,  # Using HTTP for easier debugging/integration with FastAPI
    )
    return client
