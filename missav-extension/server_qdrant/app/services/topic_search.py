"""Read side: list and search the topic catalog. Does not import Turftopic."""

import logging
from typing import List, Optional

from app.config import settings
from app.services.embedding import EmbeddingService
from qdrant_client import QdrantClient
from qdrant_client.http import models

logger = logging.getLogger(__name__)


class TopicSearchService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.TOPICS_COLLECTION

    @staticmethod
    def _code_filter(codes: Optional[List[str]]) -> Optional[models.Filter]:
        if not codes:
            return None
        match = models.MatchAny(any=[c.lower() for c in codes])
        return models.Filter(must=[models.FieldCondition(key="code", match=match)])

    def list_topics(self, codes: List[str], limit: int = 200) -> List[dict]:
        points, _ = self.client.scroll(
            self.collection_name,
            scroll_filter=self._code_filter(codes),
            limit=limit,
            with_payload=True,
        )
        logger.info("list_topics codes=%s -> %d", codes, len(points))
        return sorted((p.payload for p in points), key=lambda t: -t["size"])

    def search_topics(
        self, query: str, codes: Optional[List[str]] = None, limit: int = 10
    ) -> List[dict]:
        """Hybrid (meaning + keyword) search over topics."""
        code_filter = self._code_filter(codes)
        dense = EmbeddingService().embed_query(query)
        sparse = models.Document(text=query, model="Qdrant/bm25")
        result = self.client.query_points(
            self.collection_name,
            prefetch=[
                models.Prefetch(
                    query=vector, using=name, filter=code_filter, limit=limit * 4
                )
                for vector, name in (
                    (dense, "label_dense"),
                    (sparse, "keywords_sparse"),
                )
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        logger.info(
            "search_topics query=%r codes=%s -> %d", query, codes, len(result.points)
        )
        return [{**p.payload, "score": p.score} for p in result.points]
