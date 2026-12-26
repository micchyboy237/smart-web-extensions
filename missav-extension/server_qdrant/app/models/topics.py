from typing import List, Optional

from pydantic import BaseModel


class Topic(BaseModel):
    topic_id: str
    code: str
    label: str
    keywords: List[str]
    size: int
    score: float = 0.0


class TopicSearchRequest(BaseModel):
    query: str
    codes: Optional[List[str]] = None
    limit: int = 10
