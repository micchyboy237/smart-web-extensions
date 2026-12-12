from typing import Any, List, Optional

from pydantic import BaseModel


class FacetRequest(BaseModel):
    key: str
    limit: int = 10
    exact: bool = False
    include_codes: Optional[List[str]] = None
    exclude_codes: Optional[List[str]] = None


class FacetHit(BaseModel):
    value: Any
    count: int


class FacetResponse(BaseModel):
    key: str
    hits: List[FacetHit]
