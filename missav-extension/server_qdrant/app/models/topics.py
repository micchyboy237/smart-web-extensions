from typing import List, Optional

from pydantic import BaseModel, field_validator

# Fields written on each video. Ingest and extraction clear them when outdated.
TOPIC_PAYLOAD_FIELDS = ("topic_ids", "topic_scores", "topic_weights")


class Keyword(BaseModel):
    term: str
    score: Optional[float] = None
    doc_count: Optional[int] = None


class Representative(BaseModel):
    video_id: str
    title: str
    score: float


class Topic(BaseModel):
    topic_id: str
    code: str
    label: str
    keywords: List[Keyword]
    size: int
    representatives: List[Representative] = []
    created_at: Optional[str] = None
    n_docs: Optional[int] = None
    n_unassigned: Optional[int] = None
    n_topics: Optional[int] = None
    min_df: Optional[int] = None
    encoder_model: Optional[str] = None
    use_details: Optional[bool] = None
    score: float = 0.0

    @field_validator("keywords", mode="before")
    @classmethod
    def accept_old_format(cls, value: list) -> list:
        # Topics saved by the previous version stored plain strings
        return [{"term": v} if isinstance(v, str) else v for v in value]


class TopicSearchRequest(BaseModel):
    query: str
    codes: Optional[List[str]] = None
    limit: int = 10
