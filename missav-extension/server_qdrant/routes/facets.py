from db import get_qdrant_client
from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient
from schemas import FacetRequest, FacetResponse
from services.jav_video_service import JavVideoService

router = APIRouter(prefix="/facets", tags=["Facets"])


@router.post("/", response_model=FacetResponse)
async def get_facets(
    request: FacetRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = JavVideoService(client)
    try:
        hits = service.get_facets(
            key=request.key,
            limit=request.limit,
            exact=request.exact,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
        )
        return FacetResponse(key=request.key, hits=hits)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
