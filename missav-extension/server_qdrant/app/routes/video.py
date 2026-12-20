from typing import List, Optional

from app.db import get_qdrant_client
from app.models.video import IngestRequest, IngestResponse, VideoListResponse
from app.services.video import VideoManagementService
from fastapi import APIRouter, Depends, HTTPException, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/videos", tags=["Videos"])


@router.get("/", response_model=VideoListResponse)
def list_videos_endpoint(
    code: Optional[List[str]] = Query(None),
    completion_filter: str = Query("all"),
    limit: Optional[int] = Query(5000),
    offset: int = Query(0),
    fields: str = Query("summary"),
    video_ids: Optional[List[str]] = Query(None),
    client: QdrantClient = Depends(get_qdrant_client),
):
    service = VideoManagementService(client)
    try:
        result = service.list_videos(
            code=code,
            completion_filter=completion_filter,
            limit=limit,
            offset=offset,
            fields=fields,
            video_ids=video_ids,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ingest", response_model=IngestResponse)
def ingest_videos_endpoint(
    req: IngestRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = VideoManagementService(client)
    try:
        result = service.ingest_videos(items=req.items, upsert=req.upsert)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
