from typing import Dict, List, Optional, Tuple

from app.config import settings
from app.services.embedding import EmbeddingService
from app.services.filters import FilterBuilder
from qdrant_client import QdrantClient
from qdrant_client.http import models
from rich.console import Console

console = Console()


class QueryService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME
        self.dense_vector_name = settings.DENSE_VECTOR_NAME
        self.sparse_vector_name = settings.SPARSE_VECTOR_NAME
        self.embedding_service = EmbeddingService()

    def _get_point_id_by_video_id(self, video_id: str) -> Optional[str]:
        """Retrieve the Qdrant point ID using the video_id from payload."""
        try:
            # Normalize to lowercase to ensure consistent matching
            normalized_video_id = video_id.lower()

            # Search for the point with matching video_id in payload
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="video_id",
                            match=models.MatchValue(value=normalized_video_id),
                        )
                    ]
                ),
                limit=1,
                with_payload=False,
                with_vectors=False,
            )

            if results and results[0]:
                point = results[0][0] if isinstance(results[0], list) else results[0]
                return str(point.id)
            return None
        except Exception as e:
            console.print(
                f"[red]Error fetching point ID for video_id {video_id}: {e}[/red]"
            )
            return None

    def search_videos(
        self,
        query: str,
        limit: int = 10,
        mode: str = "hybrid",
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        payload_fields: Optional[List[str]] = None,
        mmr_params: Optional[Dict] = None,
        offset: Optional[int] = None,
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search videos using text query with dense/sparse/hybrid modes."""
        search_filter = FilterBuilder.build(include_codes, exclude_codes)
        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        prefetches = []
        final_query = None
        using_vector = None

        if mode == "dense":
            dense_vector = self.embedding_service.embed_query(query)
            final_query = dense_vector
            using_vector = self.dense_vector_name
        elif mode == "sparse":
            final_query = models.Document(text=query, model="Qdrant/bm25")
            using_vector = self.sparse_vector_name
        elif mode == "hybrid":
            dense_vector = self.embedding_service.embed_query(query)
            prefetches.append(
                models.Prefetch(
                    query=dense_vector,
                    using=self.dense_vector_name,
                    limit=(limit + (offset or 0)) * 2,
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=models.Document(text=query, model="Qdrant/bm25"),
                    using=self.sparse_vector_name,
                    limit=(limit + (offset or 0)) * 2,
                    filter=search_filter,
                )
            )
            final_query = models.FusionQuery(fusion=models.Fusion.RRF)
            using_vector = None
        else:
            raise ValueError(f"Unknown search mode: {mode}")

        # ✅ Apply MMR on top of the base search
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)

            # For MMR, we need to use dense vectors
            if mode != "dense":
                dense_vector = self.embedding_service.embed_query(query)

            mmr_query = models.NearestQuery(
                nearest=dense_vector if mode != "dense" else final_query,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )
            final_query = mmr_query
            using_vector = self.dense_vector_name

            # Clear prefetches since MMR uses a different query structure
            prefetches = []

        search_limit = limit + 1

        # ✅ FIXED: Always apply the filter, regardless of MMR status
        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=using_vector,
            query_filter=search_filter,  # ✅ Always apply filter
            limit=search_limit,
            offset=offset,
            with_payload=with_payload,
            with_vectors=False,
        )

        return self._process_results(results, limit, offset)

    def search_by_video_id(
        self,
        video_id: str,
        limit: int = 10,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        payload_fields: Optional[List[str]] = None,
        mmr_params: Optional[Dict] = None,
        offset: Optional[int] = None,
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search for similar items using a video_id (maps to point ID internally)."""
        # First, get the actual Qdrant point ID from the video_id
        # Normalization happens inside _get_point_id_by_video_id
        point_id = self._get_point_id_by_video_id(video_id)

        if not point_id:
            raise ValueError(f"Video ID '{video_id}' not found in collection")

        search_filter = FilterBuilder.build(include_codes, exclude_codes)
        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        # Build the query using the point ID
        if mmr_params and mmr_params.get("enabled"):
            # Use MMR with point ID
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)
            final_query = models.NearestQuery(
                nearest=point_id,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )
        else:
            # Simple nearest neighbor search using point ID
            final_query = models.NearestQuery(nearest=point_id)

        search_limit = limit + 1
        results = self.client.query_points(
            collection_name=self.collection_name,
            query=final_query,
            using=self.dense_vector_name,
            query_filter=search_filter,
            limit=search_limit,
            offset=offset,
            with_payload=with_payload,
            with_vectors=False,
        )
        return self._process_results(results, limit, offset)

    def _process_results(
        self, results, limit: int, offset: Optional[int]
    ) -> Tuple[List[Dict], Optional[int]]:
        """Process Qdrant results into standardized format."""
        processed_results = []
        next_offset = None
        points = results.points

        if len(points) > limit:
            next_offset = (offset or 0) + limit
            points = points[:limit]

        for point in points:
            payload = point.payload.copy() if point.payload else {}
            payload["score"] = point.score
            payload["id"] = str(point.id)
            processed_results.append(payload)

        return processed_results, next_offset

    def get_facets(
        self,
        key: str,
        limit: int = 10,
        exact: bool = False,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
    ) -> List[Dict]:
        facet_filter = FilterBuilder.build(include_codes, exclude_codes)
        response = self.client.facet(
            collection_name=self.collection_name,
            key=key,
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )
        return [{"value": hit.value, "count": hit.count} for hit in response.hits]
