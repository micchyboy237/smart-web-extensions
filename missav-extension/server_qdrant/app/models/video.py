from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class VideoListItem(BaseModel):
    id: str
    # Add other fields if needed for 'full' or 'summary' views
    url: Optional[str] = None
    title: Optional[str] = None
    code: Optional[str] = None
    episode: Optional[str] = None
    video_id: Optional[str] = None
    complete: Optional[bool] = None  # Derived field


class VideoListResponse(BaseModel):
    items: List[Dict[str, Any]]  # Using Dict for flexibility with 'fields' param
    count: int


class VideoIngestItem(BaseModel):
    id: Optional[str] = None
    url: str
    code: str
    episode: str
    video_id: str
    title: Optional[str] = None
    thumbnail: Optional[str] = None
    preview: Optional[str] = None
    details: Optional[str] = None
    release_date: Optional[str] = None  # Qdrant stores as string/datetime
    genres: Optional[List[str]] = None


class IngestRequest(BaseModel):
    items: List[VideoIngestItem]
    upsert: bool = True


class IngestResponse(BaseModel):
    inserted: int
    updated: int
    skipped: int
