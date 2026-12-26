from typing import List

from app.db import get_qdrant_client
from app.models.topics import Topic, TopicSearchRequest
from app.services.topic_search import TopicSearchService
from fastapi import APIRouter, Depends, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/topics", tags=["Topics"])


@router.get("/", response_model=List[Topic])
def list_topics(
    code: List[str] = Query(...), client: QdrantClient = Depends(get_qdrant_client)
):
    return TopicSearchService(client).list_topics(code)


@router.post("/search", response_model=List[Topic])
def search_topics(
    request: TopicSearchRequest, client: QdrantClient = Depends(get_qdrant_client)
):
    return TopicSearchService(client).search_topics(
        request.query, request.codes, request.limit
    )
