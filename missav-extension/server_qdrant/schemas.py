from typing import Any, List, Optional

from pydantic import BaseModel


class SearchRequest(BaseModel):
    query: str
    limit: int = 10
    mode: str = "hybrid"  # dense, sparse, hybrid
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None
    payload_fields: Optional[List[str]] = None


class FacetRequest(BaseModel):
    key: str
    limit: int = 10
    exact: bool = False
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None


class MigrationRequest(BaseModel):
    recreate: bool = False
    codes: Optional[List[str]] = None  # If empty, fetches from endpoint as per script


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

    # Allow other fields dynamically if needed
    class Config:
        extra = "allow"


class FacetHit(BaseModel):
    value: Any
    count: int


class FacetResponse(BaseModel):
    key: str
    hits: List[FacetHit]
