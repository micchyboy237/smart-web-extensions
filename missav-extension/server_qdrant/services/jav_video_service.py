from typing import Dict, List, Optional, Tuple

from config import settings
from qdrant_client import QdrantClient
from qdrant_client.http import models
from rich.console import Console

try:
    from jet.adapters.llama_cpp.chunking_utils import truncate_texts
    from jet.adapters.llama_cpp.config import (
        EMBED_DOC_PREFIX,
        EMBED_MODEL,
        EMBED_QUERY_PREFIX,
    )
    from jet.adapters.llama_cpp.embed_utils import embed as jet_embed

    HAS_JET_LIBS = True
except ImportError:
    HAS_JET_LIBS = False
    print(
        "Warning: jet libraries not found. Embedding functionality will be mocked or disabled."
    )

console = Console()


class JavVideoService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME
        self.dense_vector_name = settings.DENSE_VECTOR_NAME
        self.sparse_vector_name = settings.SPARSE_VECTOR_NAME

    def _embed_query(self, query: str) -> List[float]:
        """Embeds a query string using the configured model."""
        if not HAS_JET_LIBS:
            import random

            return [random.uniform(-1, 1) for _ in range(settings.EMBED_DIMS)]

        if EMBED_QUERY_PREFIX:
            query = f"{EMBED_QUERY_PREFIX}{query}"

        result_batch = jet_embed(text=[query], model=EMBED_MODEL, return_format="list")
        if not result_batch:
            raise ValueError("Embedding function returned empty result")

        result = result_batch[0]
        if hasattr(result, "tolist"):
            result = result.tolist()
        return [float(x) for x in result]

    def _build_filter(
        self, include_codes: Optional[List[str]], exclude_codes: Optional[List[str]]
    ) -> Optional[models.Filter]:
        must_conditions = []
        must_not_conditions = []

        if include_codes:
            normalized_include = [c.lower() for c in include_codes]
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_include)
                )
            )

        if exclude_codes:
            normalized_exclude = [c.lower() for c in exclude_codes]
            must_not_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_exclude)
                )
            )

        if not must_conditions and not must_not_conditions:
            return None

        return models.Filter(
            must=must_conditions if must_conditions else None,
            must_not=must_not_conditions if must_not_conditions else None,
        )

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
        search_filter = self._build_filter(include_codes, exclude_codes)

        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        prefetches = []
        final_query = None
        using_vector = None

        # Determine base query vector/document based on mode
        if mode == "dense":
            dense_vector = self._embed_query(query)
            final_query = dense_vector
            using_vector = self.dense_vector_name
        elif mode == "sparse":
            final_query = models.Document(text=query, model="Qdrant/bm25")
            using_vector = self.sparse_vector_name
        elif mode == "hybrid":
            dense_vector = self._embed_query(query)
            prefetches.append(
                models.Prefetch(
                    query=dense_vector,
                    using=self.dense_vector_name,
                    limit=(limit + (offset or 0))
                    * 2,  # Adjust prefetch limit for offset
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=models.Document(text=query, model="Qdrant/bm25"),
                    using=self.sparse_vector_name,
                    limit=(limit + (offset or 0))
                    * 2,  # Adjust prefetch limit for offset
                    filter=search_filter,
                )
            )
            final_query = models.FusionQuery(fusion=models.Fusion.RRF)
            using_vector = self.dense_vector_name
        else:
            raise ValueError(f"Unknown search mode: {mode}")

        # Apply MMR if enabled
        if mmr_params and mmr_params.get("enabled"):
            diversity = mmr_params.get("diversity", 0.5)
            candidates_limit = mmr_params.get("candidates_limit", 100)

            if mode == "hybrid":
                dense_vector = self._embed_query(query)
                mmr_query = models.NearestQuery(
                    nearest=dense_vector,
                    mmr=models.Mmr(
                        diversity=diversity, candidates_limit=candidates_limit
                    ),
                )
                final_query = mmr_query
            else:
                if isinstance(final_query, list):
                    mmr_query = models.NearestQuery(
                        nearest=final_query,
                        mmr=models.Mmr(
                            diversity=diversity, candidates_limit=candidates_limit
                        ),
                    )
                else:
                    console.print(
                        "[yellow]MMR is primarily designed for dense vector diversity. Applying with dense embedding.[/yellow]"
                    )
                    dense_vector = self._embed_query(query)
                    mmr_query = models.NearestQuery(
                        nearest=dense_vector,
                        mmr=models.Mmr(
                            diversity=diversity, candidates_limit=candidates_limit
                        ),
                    )
                final_query = mmr_query

        # Request one extra item to determine if there is a next page
        search_limit = limit + 1

        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=using_vector if mode != "hybrid" else None,
            query_filter=search_filter if mode != "hybrid" else None,
            limit=search_limit,
            offset=offset,  # Integer offset
            with_payload=with_payload,
            with_vectors=False,
        )

        processed_results = []
        next_offset = None

        # Process results
        points = results.points
        if len(points) > limit:
            # We have more results than requested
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
        facet_filter = self._build_filter(include_codes, exclude_codes)

        response = self.client.facet(
            collection_name=self.collection_name,
            key=key,
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )

        return [{"value": hit.value, "count": hit.count} for hit in response.hits]
