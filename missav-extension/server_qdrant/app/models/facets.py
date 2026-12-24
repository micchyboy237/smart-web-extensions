from typing import Any, List

from pydantic import BaseModel


class FacetHit(BaseModel):
    value: Any
    count: int


class FacetResponse(BaseModel):
    key: str
    hits: List[FacetHit]
