from typing import List, Optional

from app.db import get_qdrant_client
from app.models.codes import CodeInfo, CodeListItem
from app.services.code_search import CodeSearchService
from fastapi import APIRouter, Depends, HTTPException, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/codes", tags=["Codes"])


@router.get("/", response_model=List[CodeListItem])
def list_codes(
    limit: int = Query(50, description="Max codes to return"),
    offset: int = Query(0),
    query: Optional[str] = Query(None, description="Filter by exact code name"),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """List all available studio/series codes with video counts."""
    service = CodeSearchService(client)
    try:
        items, _ = service.list_codes(limit=limit, offset=offset, query=query)
        return [CodeListItem(**item) for item in items]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{code}", response_model=CodeInfo)
def get_code_details(
    code: str,
    client: QdrantClient = Depends(get_qdrant_client),
):
    """Get detailed information about a specific code, including its topics."""
    service = CodeSearchService(client)
    try:
        info = service.get_code_info(code)
        if not info:
            raise HTTPException(status_code=404, detail=f"Code '{code}' not found")
        return info
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
