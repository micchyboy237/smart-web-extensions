from typing import List, Optional

from app.db import get_qdrant_client
from app.models.topics import (
    Topic,
    TopicListRequest,
    TopicSearchRequest,
    TopicVideosRequest,
)
from app.services.topic_search import TopicSearchService
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/topics", tags=["Topics"])


@router.post("/", response_model=List[Topic])
def list_topics(
    request: TopicListRequest = Body(...),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """List topics with optional semantic search and filtering."""
    service = TopicSearchService(client)
    mmr_dict = request.mmr.dict() if request.mmr else None
    if request.query:
        return service.search_topics(
            query=request.query,
            codes=request.codes,
            limit=request.limit,
            weight_dense=request.weight_dense,
            weight_sparse=request.weight_sparse,
            min_size=request.min_size,
            mmr_params=mmr_dict,
        )
    else:
        return service.list_topics(
            codes=request.codes,
            limit=request.limit,
            offset=request.offset,
            min_size=request.min_size,
        )


@router.get("/by_code", response_model=List[Topic])
def list_topics_by_code(
    code: List[str] = Query(...),
    limit: int = Query(100),
    offset: int = Query(0),
    min_size: Optional[int] = Query(None),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """Legacy endpoint for backward compatibility."""
    service = TopicSearchService(client)
    return service.list_topics(code, limit=limit, offset=offset, min_size=min_size)


@router.post("/search", response_model=List[Topic])
def search_topics(
    request: TopicSearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    mmr_dict = request.mmr.dict() if request.mmr else None
    return TopicSearchService(client).search_topics(
        query=request.query,
        codes=request.codes,
        limit=request.limit,
        weight_dense=request.weight_dense,
        weight_sparse=request.weight_sparse,
        min_size=request.min_size,
        date_from=request.date_from,
        date_to=request.date_to,
        mmr_params=mmr_dict,
    )


@router.post("/videos", response_model=dict)
def get_topic_videos(
    request: TopicVideosRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    """Get videos associated with a specific topic with search and filtering."""
    service = TopicSearchService(client)
    weights_dict = request.weights.dict() if request.weights else None
    mmr_dict = request.mmr.dict() if request.mmr else None
    videos, total_count = service.get_videos_by_topic(
        topic_id=request.topic_id,
        limit=request.limit,
        offset=request.offset,
        sort_by=request.sort_by,
        completion_filter=request.completion_filter,
        query=request.query,
        weights=weights_dict,
        mmr_params=mmr_dict,
        genres=request.genres,
        genres_mode=request.genres_mode,
        date_from=request.date_from,
        date_to=request.date_to,
    )
    return {
        "items": videos,
        "total": total_count,
        "limit": request.limit,
        "offset": request.offset,
    }


@router.get("/{topic_id}/words", response_model=dict)
def get_topic_words(
    topic_id: str,
    top_n: int = Query(50, description="Number of top words to return"),
    queries: Optional[List[str]] = Query(
        None, description="Filter words by multiple substrings (OR logic)"
    ),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """Get full word distribution for a topic for advanced visualizations."""
    service = TopicSearchService(client)
    try:
        return service.get_topic_words(topic_id, top_n, queries=queries)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/words", response_model=dict)
def get_global_topic_words(
    codes: Optional[List[str]] = Query(None, description="Filter by specific codes"),
    topic_ids: Optional[List[str]] = Query(
        None, description="Filter by specific topic IDs"
    ),
    top_n: int = Query(100, description="Number of top words to return"),
    queries: Optional[List[str]] = Query(
        None, description="Filter words by multiple substrings (OR logic)"
    ),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """Get aggregated top keywords across selected topics."""
    service = TopicSearchService(client)
    try:
        words = service.get_global_topic_words(
            codes=codes, topic_ids=topic_ids, top_n=top_n, queries=queries
        )
        return {"words": words, "total_unique_terms": len(words)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
