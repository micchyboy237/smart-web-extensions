from typing import Any, List, Optional

from pydantic import BaseModel


class MmrParams(BaseModel):
    """Parameters for Maximal Marginal Relevance (MMR) reranking."""

    enabled: bool = False
    diversity: float = 0.5  # 0.0 = pure relevance, 1.0 = pure diversity
    candidates_limit: int = 100  # Number of candidates to pre-select for reranking


class SearchRequest(BaseModel):
    query: str
    limit: int = 10
    mode: str = "hybrid"
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None
    payload_fields: Optional[List[str]] = None
    mmr: Optional[MmrParams] = None  # New field for MMR configuration


class FacetRequest(BaseModel):
    key: str
    limit: int = 10
    exact: bool = False
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None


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


class FacetHit(BaseModel):
    value: Any
    count: int


class FacetResponse(BaseModel):
    key: str
    hits: List[FacetHit]
