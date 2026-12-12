from typing import List, Optional

from pydantic import BaseModel


class MmrParams(BaseModel):
    """Parameters for Maximal Marginal Relevance (MMR) reranking."""

    enabled: bool = False
    diversity: float = 0.5
    candidates_limit: int = 100


class BaseSearchRequest(BaseModel):
    """Base request model for all search operations."""

    limit: int = 10
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None
    payload_fields: Optional[List[str]] = None
    mmr: Optional[MmrParams] = None
    offset: Optional[int] = None


class SearchRequest(BaseSearchRequest):
    """Text-based search request."""

    query: str
    mode: str = "hybrid"


class SimilaritySearchRequest(BaseSearchRequest):
    """Video ID-based similarity search request."""

    video_id: str  # Format: "<code>-<episode>" e.g., "siro-001"


class VideoResponse(BaseModel):
    id: str
    score: float = 0.0
    code: Optional[str] = None
    episode: Optional[str] = None
    title: Optional[str] = None
    genres: Optional[List[str]] = None
    release_date: Optional[str] = None
    thumbnail: Optional[str] = None
    url: Optional[str] = None

    class Config:
        extra = "allow"


class SearchResponse(BaseModel):
    results: List[VideoResponse]
    next_offset: Optional[int] = None
    total_results_in_page: int
