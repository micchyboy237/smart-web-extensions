import logging
from typing import Dict, List, Optional, Tuple

from app.config import settings
from app.models.codes import CodeInfo, CodeTopicSummary
from qdrant_client import QdrantClient
from qdrant_client.http import models

logger = logging.getLogger(__name__)


class CodeSearchService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.videos_collection = settings.COLLECTION_NAME
        self.topics_collection = settings.TOPICS_COLLECTION

    def list_codes(
        self, limit: int = 50, offset: int = 0, query: Optional[str] = None
    ) -> Tuple[List[Dict], int]:
        """List codes with optional filtering. If query is present, it filters by code name."""
        must_conditions = []
        if query:
            # Qdrant doesn't support partial text search on keyword fields easily without sparse vectors
            # For now, we'll use a simple match if it's exact, or scroll all if partial is needed.
            # A more robust way would be to add a sparse vector for codes if needed.
            # For this implementation, we'll assume exact match or prefix if we had a text field.
            # Since 'code' is keyword, we'll use MatchValue for exact or skip filter for 'contains' logic via client side if needed.
            # Let's stick to exact match for performance or return all if query is too vague.
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchValue(value=query.lower())
                )
            )

        search_filter = models.Filter(must=must_conditions) if must_conditions else None

        # Use facet to get counts efficiently
        response = self.client.facet(
            collection_name=self.videos_collection,
            key="code",
            limit=limit + 1,  # +1 to check for next page
            facet_filter=search_filter,
            exact=False,
        )

        hits = response.hits[offset : offset + limit]
        total = len(response.hits)

        return [{"code": h.value, "count": h.count} for h in hits], total

    def get_code_info(self, code: str) -> Optional[CodeInfo]:
        """Get detailed info for a specific code, including its topics."""
        # 1. Get video count
        count_result = self.client.count(
            self.videos_collection,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=code.lower())
                    )
                ]
            ),
            exact=False,
        )

        # 2. Get topics for this code
        topics_points, _ = self.client.scroll(
            self.topics_collection,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=code.lower())
                    )
                ]
            ),
            limit=100,
            with_payload=True,
            with_vectors=False,
        )

        topic_summaries = []
        for point in topics_points:
            payload = point.payload
            if payload:
                # Extract top 3 keywords for the summary
                keywords = [k["term"] for k in payload.get("keywords", [])[:3]]
                topic_summaries.append(
                    CodeTopicSummary(
                        topic_id=payload["topic_id"],
                        label=payload.get("label", ""),
                        size=payload.get("size", 0),
                        keywords=keywords,
                    )
                )

        # Sort topics by size
        topic_summaries.sort(key=lambda t: t.size, reverse=True)

        return CodeInfo(
            code=code, video_count=count_result.count, topics=topic_summaries
        )
