# Jet_Apps/web-extensions/smart-web-extensions/missav-extension/server_qdrant/app/routes/topics.py
from typing import List

from app.db import get_qdrant_client
from app.models.topics import Topic, TopicSearchRequest, TopicVideosRequest
from app.services.topic_search import TopicSearchService
from fastapi import APIRouter, Depends, HTTPException, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/topics", tags=["Topics"])


@router.get("/", response_model=List[Topic])
def list_all_topics(
    limit: int = Query(100, description="Max topics to return"),
    offset: int = Query(0),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """List all topics across all codes."""
    service = TopicSearchService(client)
    # Note: scroll doesn't support offset easily, so we use a simple approach for now
    # For production, consider using search_points with a dummy vector or just pagination via IDs
    points, _ = service.client.scroll(
        service.collection_name,
        limit=limit,
        offset=offset if offset > 0 else None,
        with_payload=True,
    )
    return [p.payload for p in points]


@router.get("/by_code", response_model=List[Topic])
def list_topics_by_code(
    code: List[str] = Query(...), client: QdrantClient = Depends(get_qdrant_client)
):
    return TopicSearchService(client).list_topics(code)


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
    """Get videos associated with a specific topic."""
    service = TopicSearchService(client)
    videos, total_count = service.get_videos_by_topic(
        topic_id=request.topic_id,
        limit=request.limit,
        offset=request.offset,
        sort_by=request.sort_by,
        completion_filter=request.completion_filter,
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
    client: QdrantClient = Depends(get_qdrant_client),
):
    """Get full word distribution for a topic for advanced visualizations."""
    service = TopicSearchService(client)
    try:
        return service.get_topic_words(topic_id, top_n)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
