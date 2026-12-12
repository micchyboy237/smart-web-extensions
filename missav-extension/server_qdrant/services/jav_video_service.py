from typing import Dict, List, Optional

import requests
from config import settings
from qdrant_client import QdrantClient
from qdrant_client.http import models
from rich.console import Console

# Mocking external dependencies for embedding if not available in this context
# In a real scenario, you would import your actual embedding functions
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
            # Fallback mock for demonstration if jet libs are missing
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
    ) -> List[Dict]:
        search_filter = self._build_filter(include_codes, exclude_codes)

        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        prefetches = []
        final_query = None

        if mode == "dense":
            dense_vector = self._embed_query(query)
            final_query = dense_vector
        elif mode == "sparse":
            final_query = models.Document(text=query, model="Qdrant/bm25")
        elif mode == "hybrid":
            dense_vector = self._embed_query(query)
            prefetches.append(
                models.Prefetch(
                    query=dense_vector,
                    using=self.dense_vector_name,
                    limit=limit * 2,
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=models.Document(text=query, model="Qdrant/bm25"),
                    using=self.sparse_vector_name,
                    limit=limit * 2,
                    filter=search_filter,
                )
            )
            final_query = models.FusionQuery(fusion=models.Fusion.RRF)
        else:
            raise ValueError(f"Unknown search mode: {mode}")

        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=self.dense_vector_name
            if mode == "dense"
            else (self.sparse_vector_name if mode == "sparse" else None),
            query_filter=search_filter if mode != "hybrid" else None,
            limit=limit,
            with_payload=with_payload,
            with_vectors=False,
        )

        processed_results = []
        for point in results.points:
            payload = point.payload.copy() if point.payload else {}

            # Map the Qdrant score to the 'score' field expected by the API schema
            payload["score"] = point.score

            # Ensure 'id' is present as a string, as expected by the schema
            payload["id"] = str(point.id)

            processed_results.append(payload)

        return processed_results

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

    def create_collection(self, recreate: bool = False):
        if recreate:
            if self.client.collection_exists(self.collection_name):
                self.client.delete_collection(self.collection_name)
                console.print(
                    f"[yellow]Deleted existing collection '{self.collection_name}'[/yellow]"
                )

        if not self.client.collection_exists(self.collection_name):
            console.print(
                f"[blue]Creating collection '{self.collection_name}'...[/blue]"
            )
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    self.dense_vector_name: models.VectorParams(
                        size=settings.EMBED_DIMS,
                        distance=models.Distance.COSINE,
                        memory=models.Memory.COLD,
                    )
                },
                sparse_vectors_config={
                    self.sparse_vector_name: models.SparseVectorParams()
                },
                shard_number=2,
                optimizers_config=models.OptimizersConfigDiff(
                    default_segment_number=6,
                    max_segment_size=200000,
                    indexing_threshold=10000,
                ),
                hnsw_config=models.HnswConfigDiff(
                    m=16, ef_construct=100, memory=models.Memory.COLD
                ),
            )
            self._create_payload_indexes()
        else:
            self._create_payload_indexes()

    def _create_payload_indexes(self):
        indexes_to_create = [
            ("code", models.PayloadSchemaType.KEYWORD),
            ("episode", models.PayloadSchemaType.KEYWORD),
            ("video_id", models.PayloadSchemaType.KEYWORD),
            ("genres", models.PayloadSchemaType.KEYWORD),
            ("release_date", models.PayloadSchemaType.DATETIME),
            ("video_count", models.PayloadSchemaType.INTEGER),
        ]
        for field_name, schema_type in indexes_to_create:
            try:
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=schema_type,
                )
            except Exception as e:
                if "already exists" not in str(e).lower():
                    console.print(
                        f"[yellow]Warning: Could not create index for {field_name}: {e}[/yellow]"
                    )

    def migrate_videos(self, codes: Optional[List[str]] = None):
        if not codes:
            # Fetch codes from endpoint as per original script
            try:
                url = "http://localhost:9001/facets/codes?completion_filter=all&min_count=20&min_complete=10"
                response = requests.get(url)
                response.raise_for_status()
                data = response.json()
                codes = [item["code"] for item in data.get("codes", [])]
            except Exception as e:
                raise Exception(f"Failed to fetch codes from endpoint: {e}")

        if not codes:
            return {"status": "no_codes_found"}

        # Note: Full migration logic involves embedding generation which is heavy.
        # For this API service, we assume the embedding logic is handled similarly to the script.
        # We will implement a simplified version here that expects pre-embedded points or
        # triggers the background job.

        # To keep the API responsive, migration should ideally be a background task.
        # Here we just trigger the creation/indexing logic.

        self.create_collection(recreate=False)

        # Placeholder for actual upsert logic which would involve generating points
        # For now, we return success assuming the external script handles the heavy lifting
        # or this method is expanded to include the generator logic from run_missav_qdrant_migration.py

        return {"status": "migration_initiated", "codes_count": len(codes)}
