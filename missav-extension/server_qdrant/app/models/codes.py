from typing import List

from pydantic import BaseModel


class CodeTopicSummary(BaseModel):
    """A lightweight summary of a topic within a code."""

    topic_id: str
    label: str
    size: int
    keywords: List[str]


class CodeInfo(BaseModel):
    """Detailed information about a specific code/studio."""

    code: str
    video_count: int
    topics: List[CodeTopicSummary] = []
    # Optional: Add other facets like genre distribution if needed later


class CodeListItem(BaseModel):
    """Lightweight item for listing codes."""

    code: str
    count: int
