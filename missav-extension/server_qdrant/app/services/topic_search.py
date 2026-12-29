"""Read side: list and search the topic catalog. Does not import Turftopic."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.services.embedding import EmbeddingService
from app.services.topic_encoder import LlamaCppEncoder
from app.services.topics import TopicExtractor
from qdrant_client import QdrantClient
from qdrant_client.http import models

logger = logging.getLogger(__name__)


class TopicSearchService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.TOPICS_COLLECTION
        self.videos_collection = settings.COLLECTION_NAME
        self.extractor = TopicExtractor(client, LlamaCppEncoder())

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
        self,
        query: str,
        codes: Optional[List[str]] = None,
        limit: int = 10,
        weight_dense: float = 0.5,
        weight_sparse: float = 0.5,
        min_size: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        mmr_params: Optional[Dict] = None,
    ) -> List[dict]:
        """Hybrid search with filters, weighted RRF, and optional MMR."""
        code_filter = self._code_filter(codes)
        must_conditions = []
        if code_filter and code_filter.must:
            must_conditions.extend(code_filter.must)
        if min_size is not None:
            must_conditions.append(
                models.FieldCondition(key="size", range=models.Range(gte=min_size))
            )
        if date_from:
            try:
                dt_from = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at", range=models.DatetimeRange(gte=dt_from)
                    )
                )
            except ValueError:
                pass
        if date_to:
            try:
                dt_to = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at", range=models.DatetimeRange(lte=dt_to)
                    )
                )
            except ValueError:
                pass
        search_filter = models.Filter(must=must_conditions) if must_conditions else None
        dense = EmbeddingService().embed_query(query)
        sparse = models.Document(text=query, model="Qdrant/bm25")
        base_limit = limit * 4
        if mmr_params and mmr_params.get("enabled"):
            base_limit = mmr_params.get("candidates_limit", 100)
        prefetches = [
            models.Prefetch(
                query=dense, using="label_dense", filter=search_filter, limit=base_limit
            ),
            models.Prefetch(
                query=sparse,
                using="keywords_sparse",
                filter=search_filter,
                limit=base_limit,
            ),
        ]
        final_query = None
        using_vector = None
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            final_query = models.NearestQuery(
                nearest=dense,
                mmr=models.Mmr(diversity=diversity, candidates_limit=base_limit),
            )
            using_vector = "label_dense"
            prefetches = []
        else:
            final_query = models.RrfQuery(
                rrf=models.Rrf(weights=[weight_dense, weight_sparse])
            )
        result = self.client.query_points(
            self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=using_vector,
            limit=limit,
            with_payload=True,
        )
        logger.info(
            "search_topics query=%r codes=%s -> %d", query, codes, len(result.points)
        )
        return [{**p.payload, "score": p.score} for p in result.points]

    def get_videos_by_topic(
        self,
        topic_id: str,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "topic_score",
        completion_filter: str = "all",
    ) -> Tuple[List[Dict], int]:
        """Retrieve videos associated with a specific topic."""
        must_conditions = [
            models.FieldCondition(
                key="topic_ids", match=models.MatchValue(value=topic_id)
            )
        ]
        if completion_filter == "complete":
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                ).__invert__()
            )
        elif completion_filter == "incomplete":
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        search_filter = models.Filter(must=must_conditions)
        points, next_offset = self.client.scroll(
            self.videos_collection,
            scroll_filter=search_filter,
            limit=limit,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        results = []
        for point in points:
            payload = point.payload or {}
            topic_scores = payload.get("topic_scores", {})
            score = topic_scores.get(topic_id, 0.0)
            result_item = {"id": str(point.id), "score": score, **payload}
            results.append(result_item)
        if sort_by == "topic_score":
            results.sort(key=lambda x: x.get("score", 0), reverse=True)
        elif sort_by == "release_date":
            results.sort(key=lambda x: x.get("release_date", ""), reverse=True)
        count_result = self.client.count(
            self.videos_collection, count_filter=search_filter, exact=False
        )
        return results, count_result.count

    def get_topic_words(self, topic_id: str, top_n: int = 50) -> Dict[str, Any]:
        """Get full word distribution for a topic from the saved model."""
        try:
            code, idx_str = topic_id.split(":")
            topic_idx = int(idx_str)
        except ValueError:
            raise ValueError(
                f"Invalid topic_id format: {topic_id}. Expected 'code:index'"
            )

        return self.extractor.get_topic_word_distribution(code, topic_idx, top_n)
