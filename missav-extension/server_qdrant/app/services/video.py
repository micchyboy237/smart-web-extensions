import uuid
from typing import Any, Dict, List, Optional

from app.config import settings
from app.models.video import VideoIngestItem
from jet.adapters.llama_cpp.chunking_utils import truncate_texts
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from qdrant_client import QdrantClient
from qdrant_client.http import models


class VideoManagementService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME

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
        """
        must_conditions = []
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

        if video_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="video_id", match=models.MatchAny(any=video_ids)
                )
            )

        query_filter = models.Filter(must=must_conditions) if must_conditions else None

        all_points = []
        next_offset = offset
        limit_param = limit if limit else 1000

        while True:
            results = self.client.scroll(
                collection_name=self.collection_name,
                scroll_filter=query_filter,
                limit=limit_param,
                offset=next_offset,
                with_payload=True,
                with_vectors=False,
            )
            points, next_offset_id = results
            if not points:
                break

            for point in points:
                payload = point.payload or {}

                # Check if release_date exists and is truthy
                has_release_date = bool(payload.get("release_date"))

                # Apply completion_filter logic
                if completion_filter == "complete" and not has_release_date:
                    continue
                if completion_filter == "incomplete" and has_release_date:
                    continue
                if completion_filter == "no_release_date" and has_release_date:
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
                    item["complete"] = (
                        has_release_date  # Simplified complete check for list view
                    )

                all_points.append(item)

            if not next_offset_id:
                break
            next_offset = next_offset_id

            if limit and len(all_points) >= limit:
                all_points = all_points[:limit]
                break

        return {"items": all_points, "count": len(all_points)}

    def _get_existing_point_by_video_id(
        self, video_id: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieve existing point payload by video_id."""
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
                with_payload=True,
                with_vectors=False,
            )
            if results and results[0]:
                points = results[0] if isinstance(results[0], list) else results[0]
                if points:
                    point = points[0] if isinstance(points, list) else points
                    return {"id": str(point.id), "payload": point.payload or {}}
            return None
        except Exception as e:
            print(f"Error fetching existing point for video_id {video_id}: {e}")
            return None

    def _merge_payloads(
        self, existing_payload: Dict[str, Any], new_item: VideoIngestItem
    ) -> Dict[str, Any]:
        """Merge new item data with existing payload."""
        merged = existing_payload.copy()
        field_mapping = {
            "url": "url",
            "code": "code",
            "episode": "episode",
            "video_id": "video_id",
            "title": "title",
            "thumbnail": "thumbnail",
            "preview": "preview",
            "details": "details",
            "release_date": "release_date",
            "genres": "genres",
            "url_engsub": "url_engsub",
            "url_uncnsrd": "url_uncnsrd",
        }
        for item_field, payload_key in field_mapping.items():
            value = getattr(new_item, item_field, None)
            if value is not None:
                if payload_key in ["video_id", "code"]:
                    merged[payload_key] = value.lower()
                else:
                    merged[payload_key] = value
        return merged

    def ingest_videos(
        self, items: List[VideoIngestItem], upsert: bool = True
    ) -> Dict[str, int]:
        """
        Implements POST /ingest logic.
        Embeds title and details separately into V2 vectors.
        """
        inserted = 0
        updated = 0
        skipped = 0
        points_to_upsert = []

        for item in items:
            title_part = item.title or ""
            genres_part = ", ".join(item.genres) if item.genres else ""
            title_text = f"{title_part} {genres_part}".strip()
            details_text = item.details or ""

            if not title_text and not details_text:
                skipped += 1
                continue

            try:
                truncated_details = (
                    truncate_texts(
                        [details_text],
                        model=EMBED_MODEL_LG,
                        max_tokens=500,
                        strict_sentences=True,
                    )[0]
                    if details_text
                    else ""
                )

                title_vec = (
                    jet_embed(
                        [title_text],
                        model=EMBED_MODEL_LG,
                        return_format="list",
                        show_progress=False,
                    )[0]
                    if title_text
                    else [0.0] * settings.EMBED_DIMS
                )

                details_vec = (
                    jet_embed(
                        [truncated_details],
                        model=EMBED_MODEL_LG,
                        return_format="list",
                        show_progress=False,
                    )[0]
                    if truncated_details
                    else [0.0] * settings.EMBED_DIMS
                )

                existing_point = None
                if upsert:
                    existing_point = self._get_existing_point_by_video_id(item.video_id)

                if existing_point:
                    merged_payload = self._merge_payloads(
                        existing_point["payload"], item
                    )
                    point_id = existing_point["id"]
                    updated += 1
                else:
                    point_id = item.id if item.id else str(uuid.uuid4())
                    merged_payload = item.dict(exclude_none=True)
                    if merged_payload.get("video_id"):
                        merged_payload["video_id"] = merged_payload["video_id"].lower()
                    if merged_payload.get("code"):
                        merged_payload["code"] = merged_payload["code"].lower()
                    inserted += 1

                points_to_upsert.append(
                    models.PointStruct(
                        id=point_id,
                        vector={
                            settings.TITLE_DENSE_VECTOR: title_vec,
                            settings.DETAILS_DENSE_VECTOR: details_vec,
                            settings.TITLE_SPARSE_VECTOR: models.Document(
                                text=title_text, model="Qdrant/bm25"
                            )
                            if title_text
                            else None,
                            settings.DETAILS_SPARSE_VECTOR: models.Document(
                                text=details_text, model="Qdrant/bm25"
                            )
                            if details_text
                            else None,
                        },
                        payload=merged_payload,
                    )
                )

            except Exception as e:
                print(f"Error processing item {item.video_id}: {e}")
                skipped += 1

        if points_to_upsert:
            self.client.upsert(
                collection_name=self.collection_name, points=points_to_upsert
            )

        return {"inserted": inserted, "updated": updated, "skipped": skipped}
