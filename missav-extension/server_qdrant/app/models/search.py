from typing import List, Literal, Optional

from pydantic import BaseModel


class MmrParams(BaseModel):
    """Parameters for Maximal Marginal Relevance (MMR) reranking."""

    enabled: bool = False
    diversity: float = 0.5
    candidates_limit: int = 100


class VectorWeights(BaseModel):
    """Weights for different vector fields."""

    title_dense: float = 0.4
    details_dense: float = 0.2
    title_sparse: float = 0.2
    details_sparse: float = 0.2


class BaseSearchRequest(BaseModel):
    """Base request model for all search operations."""

    limit: int = 10
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None
    payload_fields: Optional[List[str]] = None
    mmr: Optional[MmrParams] = None
    offset: Optional[int] = None
    weights: Optional[VectorWeights] = None

    # --- NEW FILTERS ---
    genres: Optional[List[str]] = None
    genres_mode: Literal["any", "all"] = "any"  # "any" = OR, "all" = AND
    date_from: Optional[str] = None  # ISO Format Date String
    date_to: Optional[str] = None  # ISO Format Date String
    completion_filter: Literal["all", "complete", "incomplete"] = "all"


class SearchRequest(BaseSearchRequest):
    """Text-based search request."""

    query: str
    mode: Literal["hybrid", "dense", "sparse"] = "hybrid"


class SimilaritySearchRequest(BaseSearchRequest):
    """Video ID-based similarity search request."""

    video_id: str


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
