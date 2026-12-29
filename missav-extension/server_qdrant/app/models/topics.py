from typing import List, Literal, Optional

from pydantic import BaseModel, field_validator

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
        return [{"term": v} if isinstance(v, str) else v for v in value]


class MmrParams(BaseModel):
    """Parameters for Maximal Marginal Relevance (MMR) reranking."""

    enabled: bool = False
    diversity: float = 0.5
    candidates_limit: int = 100


class VectorWeights(BaseModel):
    """Weights for different vector fields in hybrid search."""

    title_dense: float = 0.4
    details_dense: float = 0.2
    title_sparse: float = 0.2
    details_sparse: float = 0.2


class TopicSearchRequest(BaseModel):
    query: str
    codes: Optional[List[str]] = None
    limit: int = 10
    weight_dense: float = 0.5
    weight_sparse: float = 0.5
    min_size: Optional[int] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    mmr: Optional[MmrParams] = None


class TopicListRequest(BaseModel):
    """Request model for listing topics with optional filtering."""

    codes: Optional[List[str]] = None
    limit: int = 100
    offset: int = 0
    query: Optional[str] = None
    min_size: Optional[int] = None
    weight_dense: float = 0.5
    weight_sparse: float = 0.5
    mmr: Optional[MmrParams] = None


class TopicVideosRequest(BaseModel):
    """Request model for retrieving videos associated with a specific topic."""

    topic_id: str
    limit: int = 50
    offset: int = 0
    sort_by: Literal["topic_score", "release_date", "relevance"] = "topic_score"
    completion_filter: Literal["all", "complete", "incomplete", "no_release_date"] = (
        "all"
    )

    # New Search & Filter Params
    query: Optional[str] = None
    weights: Optional[VectorWeights] = None
    mmr: Optional[MmrParams] = None
    genres: Optional[List[str]] = None
    genres_mode: Literal["any", "all"] = "any"
    date_from: Optional[str] = None
    date_to: Optional[str] = None
