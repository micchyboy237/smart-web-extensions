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
        self.embedding_service = EmbeddingService()

    def _get_point_id_by_video_id(self, video_id: str) -> Optional[str]:
        """Retrieve the Qdrant point ID using the video_id from payload."""
        try:
            normalized_video_id = video_id.lower()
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
        weights: Optional[Dict] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search videos using text query with split vector support and custom weights."""
        search_filter = FilterBuilder.build(
            include_codes=include_codes,
            exclude_codes=exclude_codes,
            genres=genres,
            genres_mode=genres_mode,
            date_from=date_from,
            date_to=date_to,
            completion_filter=completion_filter,
        )

        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        # Prepare Query Components
        dense_vector = self.embedding_service.embed_query(query)
        sparse_query = models.Document(text=query, model="Qdrant/bm25")

        prefetches = []
        final_query = None
        using_vector = None

        # Default weights if not provided
        default_weights = {
            "title_dense": 0.4,
            "details_dense": 0.2,
            "title_sparse": 0.2,
            "details_sparse": 0.2,
        }

        # Merge provided weights with defaults
        if weights:
            w = {**default_weights, **weights}
        else:
            w = default_weights

        # Calculate base limit for prefetches
        # We multiply by a factor to ensure enough candidates for fusion/MMR
        base_prefetch_limit = (limit + (offset or 0)) * 2

        # Logic for Split Vectors
        if mode == "dense":
            # In strict dense mode, we might just use Title Dense,
            # but let's respect weights for Title vs Details dense if desired.
            # For simplicity, we'll stick to Title Dense for 'dense' mode unless weights dictate otherwise.
            # If weights are present, we can fuse Title Dense and Details Dense.

            if w.get("title_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.TITLE_DENSE_VECTOR,
                        limit=int(
                            base_prefetch_limit * w["title_dense"] * 2
                        ),  # Scale by weight
                        filter=search_filter,
                    )
                )
            if w.get("details_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.DETAILS_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_dense"] * 2),
                        filter=search_filter,
                    )
                )

            # If only one prefetch, use it directly. If multiple, fuse.
            if len(prefetches) == 1:
                final_query = prefetches[0].query
                using_vector = prefetches[0].using
                prefetches = []
            else:
                final_query = models.FusionQuery(fusion=models.Fusion.RRF)
                using_vector = None

        elif mode == "sparse":
            if w.get("title_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.TITLE_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.DETAILS_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_sparse"] * 2),
                        filter=search_filter,
                    )
                )

            if len(prefetches) == 1:
                final_query = prefetches[0].query
                using_vector = prefetches[0].using
                prefetches = []
            else:
                final_query = models.FusionQuery(fusion=models.Fusion.RRF)
                using_vector = None

        elif mode == "hybrid":
            # Add all 4 vectors with weighted limits
            if w.get("title_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.TITLE_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_dense", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=dense_vector,
                        using=settings.DETAILS_DENSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_dense"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("title_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.TITLE_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["title_sparse"] * 2),
                        filter=search_filter,
                    )
                )
            if w.get("details_sparse", 0) > 0:
                prefetches.append(
                    models.Prefetch(
                        query=sparse_query,
                        using=settings.DETAILS_SPARSE_VECTOR,
                        limit=int(base_prefetch_limit * w["details_sparse"] * 2),
                        filter=search_filter,
                    )
                )

            final_query = models.FusionQuery(fusion=models.Fusion.RRF)
            using_vector = None

        # Handle MMR (Maximal Marginal Relevance)
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)

            # MMR requires a single dense vector space. We use Title Dense.
            mmr_query = models.NearestQuery(
                nearest=dense_vector,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )

            final_query = mmr_query
            using_vector = settings.TITLE_DENSE_VECTOR
            prefetches = []  # Clear prefetches for direct MMR query

        search_limit = limit + 1

        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=using_vector,
            query_filter=search_filter,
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
        weights: Optional[Dict] = None,  # Unused for similarity search currently
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
    ) -> Tuple[List[Dict], Optional[int]]:
        """Search for similar items using a video_id."""
        point_id = self._get_point_id_by_video_id(video_id)
        if not point_id:
            raise ValueError(f"Video ID '{video_id}' not found in collection")

        search_filter = FilterBuilder.build(
            include_codes=include_codes,
            exclude_codes=exclude_codes,
            genres=genres,
            genres_mode=genres_mode,
            date_from=date_from,
            date_to=date_to,
            completion_filter=completion_filter,
        )

        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)
            final_query = models.NearestQuery(
                nearest=point_id,
                mmr=models.Mmr(diversity=diversity, candidates_limit=candidates_limit),
            )
        else:
            final_query = models.NearestQuery(nearest=point_id)

        # Use Title Dense for similarity search
        search_limit = limit + 1
        results = self.client.query_points(
            collection_name=self.collection_name,
            query=final_query,
            using=settings.TITLE_DENSE_VECTOR,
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
