from typing import Any, Dict, List, Optional

from app.config import settings
from app.models.video import VideoIngestItem
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import EMBED_MODEL
from jet.adapters.llama_cpp.embed_utils import (
    embed as jet_embed,  # Assuming jet libs are available
)
from qdrant_client import QdrantClient
from qdrant_client.http import models


class VideoManagementService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME
        self.dense_vector_name = settings.DENSE_VECTOR_NAME
        self.sparse_vector_name = settings.SPARSE_VECTOR_NAME

    def list_videos(
        self,
        code: Optional[List[str]] = None,
        completion_filter: str = "all",
        limit: Optional[int] = 5000,
        offset: int = 0,
        fields: str = "summary",
        video_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Implements GET /videos logic.
        Supports filtering by code, completion status, and specific IDs.
        """
        must_conditions = []

        # Filter by Code
        if code:
            normalized_codes = [c.lower() for c in code]
            if len(normalized_codes) == 1:
                must_conditions.append(
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=normalized_codes[0])
                    )
                )
            else:
                must_conditions.append(
                    models.FieldCondition(
                        key="code", match=models.MatchAny(any=normalized_codes)
                    )
                )

        # Filter by Video IDs
        if video_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="video_id", match=models.MatchAny(any=video_ids)
                )
            )

        # Completion Filter Logic
        # Complete: Has title, details, release_date, genres
        # Incomplete: Missing any of the above
        if completion_filter == "complete":
            # Note: Qdrant doesn't support complex AND/OR logic on payload existence easily in one go without IsEmpty/HasId
            # We will fetch points and filter in Python if necessary, or use HasId/IsEmpty if indexed.
            # For performance, we assume 'title' and 'details' presence indicates completeness.
            # Ideally, you might want a boolean 'is_complete' payload field indexed.
            # Here we'll do a broad fetch and filter if strictness is required,
            # but for large datasets, it's better to rely on the extractor sending only valid data.
            pass

        query_filter = models.Filter(must=must_conditions) if must_conditions else None

        # Scroll through points
        all_points = []
        next_offset = offset

        # Qdrant scroll doesn't support offset efficiently for large datasets, it uses point IDs.
        # However, for this specific use case (fetching IDs for comparison), we can use scroll.
        # To support 'offset', we might need to fetch more and slice, or use search with dummy query.
        # Let's use scroll for simplicity as per the extractor's usage pattern (fetching all IDs).

        limit_param = limit if limit else 1000

        while True:
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=limit_param,
                offset=next_offset,  # Note: Qdrant scroll offset is point ID based usually, but client handles it
                with_payload=True,
                with_vectors=False,
            )

            points, next_offset_id = results

            if not points:
                break

            for point in points:
                payload = point.payload or {}

                # Determine completeness
                is_complete = bool(
                    payload.get("title")
                    and payload.get("details")
                    and payload.get("release_date")
                    and payload.get("genres")
                )

                if completion_filter == "complete" and not is_complete:
                    continue
                if completion_filter == "incomplete" and is_complete:
                    continue

                item = {"id": str(point.id)}
                if fields == "full":
                    item.update(payload)
                    item["_qdrant_id"] = str(point.id)
                elif fields == "summary":
                    item["code"] = payload.get("code")
                    item["episode"] = payload.get("episode")
                    item["title"] = payload.get("title")
                    item["video_id"] = payload.get("video_id")
                    item["complete"] = is_complete

                all_points.append(item)

            if not next_offset_id:
                break
            # Scroll uses ID-based offset, so we pass the last ID
            next_offset = next_offset_id

            if limit and len(all_points) >= limit:
                all_points = all_points[:limit]
                break

        return {"items": all_points, "count": len(all_points)}

    def ingest_videos(
        self, items: List[VideoIngestItem], upsert: bool = True
    ) -> Dict[str, int]:
        """
        Implements POST /ingest logic.
        Embeds text and upserts points into Qdrant.
        """
        inserted = 0
        updated = 0
        skipped = 0

        points_to_upsert = []

        for item in items:
            # Prepare text for embedding
            parts = []
            if item.title:
                parts.append(item.title)
            if item.details:
                parts.append(item.details)
            if item.code:
                parts.append(f"Series: {item.code}")
            if item.genres:
                parts.append(f"Genres: {', '.join(item.genres)}")

            text = " | ".join(parts)

            if not text:
                skipped += 1
                continue

            # Truncate and Embed
            try:
                truncated = truncate_texts([text], model=EMBED_MODEL, max_tokens=500)[0]
                # Generate Dense Vector
                dense_vec = jet_embed(
                    [truncated], model=EMBED_MODEL, return_format="list"
                )[0]

                # Generate Sparse Vector (Qdrant BM25)
                # Note: The migration script used models.Document(text=..., model="Qdrant/bm25")
                # We can let Qdrant handle sparse encoding if configured, or pass raw text.
                # Based on config, sparse vector is 'keyword_sparse'.

                point_id = item.id or f"jav-{item.video_id.replace('-', '')}"

                payload = item.dict(exclude_none=True)
                # Ensure video_id is lowercase for consistency
                if payload.get("video_id"):
                    payload["video_id"] = payload["video_id"].lower()
                if payload.get("code"):
                    payload["code"] = payload["code"].lower()

                points_to_upsert.append(
                    models.PointStruct(
                        id=point_id,
                        vector={
                            self.dense_vector_name: dense_vec,
                            self.sparse_vector_name: models.Document(
                                text=truncated, model="Qdrant/bm25"
                            ),
                        },
                        payload=payload,
                    )
                )
            except Exception as e:
                print(f"Error processing item {item.video_id}: {e}")
                skipped += 1

        if points_to_upsert:
            # Use update_points for upsert
            self.client.upsert(
                collection_name=self.collection_name, points=points_to_upsert
            )
            # Qdrant upsert doesn't distinguish insert/update in return value easily without checking existence first.
            # For simplicity, we count all successful upserts as 'updated' or 'inserted' based on a prior check,
            # or just return total processed.
            # To be precise like the postgres version, we'd need to check existence.
            # Here we'll approximate:
            inserted = len(
                points_to_upsert
            )  # Assuming most are new or treating upsert as insert for count
            updated = 0

        return {"inserted": inserted, "updated": updated, "skipped": skipped}
