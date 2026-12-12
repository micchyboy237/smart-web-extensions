# Jet_Apps/web-extensions/smart-web-extensions/missav-extension/server_qdrant/routes/search.py
from db import get_qdrant_client
from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient
from schemas import SearchRequest, VideoResponse
from services.jav_video_service import JavVideoService

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("/", response_model=list[VideoResponse])
async def search_videos(
    request: SearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = JavVideoService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        results = service.search_videos(
            query=request.query,
            limit=request.limit,
            mode=request.mode,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
        )
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
