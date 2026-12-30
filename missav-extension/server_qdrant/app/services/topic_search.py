"""Read side: list and search the topic catalog. Does not import Turftopic."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.services.embedding import EmbeddingService
from app.services.filters import FilterBuilder
from app.services.topic_encoder import LlamaCppEncoder
from app.services.topics import TopicExtractor
from qdrant_client import QdrantClient
from qdrant_client.http import models

logger = logging.getLogger(__name__)

WEIGHT_TO_VECTOR_MAP = {
    "title_dense": settings.TITLE_DENSE_VECTOR,
    "details_dense": settings.DETAILS_DENSE_VECTOR,
    "title_sparse": settings.TITLE_SPARSE_VECTOR,
    "details_sparse": settings.DETAILS_SPARSE_VECTOR,
}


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

    def list_topics(
        self,
        codes: List[str],
        limit: int = 200,
        offset: int = 0,
        min_size: Optional[int] = None,
    ) -> List[dict]:
        must_conditions = []
        if codes:
            match = models.MatchAny(any=[c.lower() for c in codes])
            must_conditions.append(models.FieldCondition(key="code", match=match))
        if min_size is not None:
            must_conditions.append(
                models.FieldCondition(key="size", range=models.Range(gte=min_size))
            )
        scroll_filter = models.Filter(must=must_conditions) if must_conditions else None
        points, _ = self.client.scroll(
            self.collection_name,
            scroll_filter=scroll_filter,
            limit=limit,
            offset=offset if offset > 0 else None,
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
        query: Optional[str] = None,
        weights: Optional[Dict] = None,
        mmr_params: Optional[Dict] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Tuple[List[Dict], int]:
        """Retrieve videos associated with a specific topic with optional semantic search."""
        must_conditions = [
            models.FieldCondition(
                key="topic_ids", match=models.MatchValue(value=topic_id)
            )
        ]
        extra_filter = FilterBuilder.build(
            genres=genres,
            genres_mode=genres_mode,
            date_from=date_from,
            date_to=date_to,
            completion_filter=completion_filter,
        )
        if extra_filter and extra_filter.must:
            must_conditions.extend(extra_filter.must)
        search_filter = models.Filter(must=must_conditions)

        if query:
            embedding_service = EmbeddingService()
            dense = embedding_service.embed_query(query)
            sparse = models.Document(text=query, model="Qdrant/bm25")
            default_weights = {
                "title_dense": 0.4,
                "details_dense": 0.2,
                "title_sparse": 0.2,
                "details_sparse": 0.2,
            }
            w = {**default_weights, **(weights or {})}
            base_prefetch_limit = (limit + offset) * 2
            prefetches = []
            active_weights = []
            for logical_key, vector_name in WEIGHT_TO_VECTOR_MAP.items():
                weight_val = w.get(logical_key, 0)
                if weight_val > 0:
                    if "sparse" in logical_key:
                        prefetches.append(
                            models.Prefetch(
                                query=sparse,
                                using=vector_name,
                                limit=int(base_prefetch_limit * weight_val),
                                filter=search_filter,
                            )
                        )
                    else:
                        prefetches.append(
                            models.Prefetch(
                                query=dense,
                                using=vector_name,
                                limit=int(base_prefetch_limit * weight_val),
                                filter=search_filter,
                            )
                        )
                    active_weights.append(weight_val)
            final_query = None
            using_vector = None
            if mmr_params and mmr_params.get("enabled"):
                diversity = mmr_params.get("diversity", 0.5)
                candidates_limit = mmr_params.get("candidates_limit", 100)
                final_query = models.NearestQuery(
                    nearest=dense,
                    mmr=models.Mmr(
                        diversity=diversity, candidates_limit=candidates_limit
                    ),
                )
                using_vector = settings.TITLE_DENSE_VECTOR
                prefetches = []
            else:
                if active_weights:
                    final_query = models.RrfQuery(
                        rrf=models.Rrf(weights=active_weights)
                    )
                else:
                    final_query = models.NearestQuery(nearest=dense)
                    using_vector = settings.TITLE_DENSE_VECTOR

            results = self.client.query_points(
                self.videos_collection,
                prefetch=prefetches if prefetches else None,
                query=final_query,
                using=using_vector,
                limit=limit,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            processed_results = []
            for point in results.points:
                payload = point.payload.copy() if point.payload else {}
                payload["score"] = point.score
                payload["id"] = str(point.id)
                processed_results.append(payload)
            count_result = self.client.count(
                self.videos_collection, count_filter=search_filter, exact=False
            )
            return processed_results, count_result.count
        else:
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

    def get_topic_words(
        self, topic_id: str, top_n: int = 50, queries: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Get full word distribution for a topic with optional multi-query filtering."""
        try:
            code, idx_str = topic_id.split(":")
            topic_idx = int(idx_str)
        except ValueError:
            raise ValueError(
                f"Invalid topic_id format: {topic_id}. Expected 'code:index'"
            )

        # Get raw data from extractor (fetch more to account for filtering)
        raw_data = self.extractor.get_topic_word_distribution(
            code, topic_idx, top_n * 3
        )

        words = raw_data.get("words", [])

        # Apply Query Filter
        if queries:
            filtered_words = []
            for w in words:
                term = w["word"]
                # Check if term matches ANY of the queries (OR logic)
                if any(q and q.lower() in term.lower() for q in queries):
                    # Add priority flag: starts with ANY query
                    starts_with_any = any(
                        term.lower().startswith(q.lower()) for q in queries if q
                    )
                    w["_starts_with"] = starts_with_any
                    filtered_words.append(w)
            words = filtered_words

            # Sort: Starts-with first, then by importance
            words.sort(
                key=lambda x: (not x.get("_starts_with", False), -x["importance"])
            )

            # Clean up temp field
            for w in words:
                w.pop("_starts_with", None)

        else:
            words.sort(key=lambda x: x["importance"], reverse=True)

        final_words = words[:top_n]

        return {
            "topic_id": topic_id,
            "words": final_words,
            "vocab_size": len(final_words),
            "filtered_from": raw_data.get("vocab_size", 0),
        }

    def get_global_topic_words(
        self,
        codes: Optional[List[str]] = None,
        topic_ids: Optional[List[str]] = None,
        top_n: int = 100,
        queries: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Aggregate top keywords across selected topics with optional multi-query filtering."""
        # 1. Build filter
        must_conditions = []

        if codes:
            match = models.MatchAny(any=[c.lower() for c in codes])
            must_conditions.append(models.FieldCondition(key="code", match=match))

        if topic_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="topic_id", match=models.MatchAny(any=topic_ids)
                )
            )

        search_filter = models.Filter(must=must_conditions) if must_conditions else None

        # 2. Scroll through selected topics
        offset = None
        all_keywords = {}

        while True:
            points, offset = self.client.scroll(
                self.collection_name,
                scroll_filter=search_filter,
                limit=500,
                offset=offset,
                with_payload=["keywords", "code", "topic_id"],
                with_vectors=False,
            )

            for point in points:
                payload = point.payload or {}
                keywords = payload.get("keywords", [])

                for kw in keywords:
                    term = kw["term"]

                    # Apply Multi-Query Filter (OR Logic)
                    if queries:
                        if not any(q and q.lower() in term.lower() for q in queries):
                            continue

                    score = kw.get("score", 0)  # This is the 'importance' in this topic
                    doc_count = kw.get("doc_count", 0)

                    if term not in all_keywords:
                        all_keywords[term] = {
                            "term": term,
                            "total_doc_count": 0,
                            "occurrences": 0,
                            "scores_sum": 0,  # Sum of importance scores
                            "_starts_with": False,
                        }

                    # Update starts_with flag if it matches start of ANY query
                    if queries and any(
                        term.lower().startswith(q.lower()) for q in queries if q
                    ):
                        all_keywords[term]["_starts_with"] = True

                    all_keywords[term]["total_doc_count"] += doc_count
                    all_keywords[term]["scores_sum"] += (
                        score  # Accumulate global weight
                    )
                    all_keywords[term]["occurrences"] += 1

            if offset is None:
                break

        # 3. Process and Sort
        result_list = []
        for term, data in all_keywords.items():
            avg_relevance = (
                data["scores_sum"] / data["occurrences"]
                if data["occurrences"] > 0
                else 0
            )
            result_list.append(
                {
                    "term": term,
                    "total_doc_count": data["total_doc_count"],
                    "avg_relevance": round(avg_relevance, 4),
                    "total_weight": round(data["scores_sum"], 4),
                    "topic_occurrences": data["occurrences"],
                    "_starts_with": data["_starts_with"],
                }
            )

        # SORTING:
        # 1. Prioritize words starting with the query (True > False)
        # 2. Then sort by total_weight (Global Impact)
        result_list.sort(key=lambda x: (not x["_starts_with"], -x["total_weight"]))

        # Clean up temporary field and limit
        final_results = []
        for item in result_list[:top_n]:
            item.pop("_starts_with", None)
            final_results.append(item)

        return final_results
