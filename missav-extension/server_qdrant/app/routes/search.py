from app.db import get_qdrant_client
from app.models.search import SearchRequest, SearchResponse
from app.services.query import QueryService
from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("/", response_model=SearchResponse)
async def search_videos(
    request: SearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    service = QueryService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        results, next_offset = service.search_videos(
            query=request.query,
            limit=request.limit,
            mode=request.mode,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
            offset=request.offset,
        )
        return SearchResponse(
            results=results, next_offset=next_offset, total_results_in_page=len(results)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
