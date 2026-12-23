from app.db import get_qdrant_client
from app.models.search import SearchRequest, SearchResponse, SimilaritySearchRequest
from app.services.query import QueryService
from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("/", response_model=SearchResponse)
async def search_videos(
    request: SearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    """Text-based search using dense, sparse, or hybrid modes."""
    service = QueryService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        weights_dict = request.weights.dict() if request.weights else None

        results, next_offset = service.search_videos(
            query=request.query,
            limit=request.limit,
            mode=request.mode,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
            offset=request.offset,
            weights=weights_dict,
        )
        return SearchResponse(
            results=results, next_offset=next_offset, total_results_in_page=len(results)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/similarity", response_model=SearchResponse)
async def search_by_similarity(
    request: SimilaritySearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    """Find similar items based on a video_id (e.g., 'siro-001')."""
    service = QueryService(client)
    try:
        mmr_dict = request.mmr.dict() if request.mmr else None
        weights_dict = request.weights.dict() if request.weights else None

        results, next_offset = service.search_by_video_id(
            video_id=request.video_id,
            limit=request.limit,
            include_codes=request.include_codes,
            exclude_codes=request.exclude_codes,
            payload_fields=request.payload_fields,
            mmr_params=mmr_dict,
            offset=request.offset,
            weights=weights_dict,
        )
        return SearchResponse(
            results=results, next_offset=next_offset, total_results_in_page=len(results)
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
