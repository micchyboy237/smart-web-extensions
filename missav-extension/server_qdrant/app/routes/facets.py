from typing import List, Optional

from app.db import get_qdrant_client
from app.models.facets import FacetResponse
from app.services.facets import FacetService
from fastapi import APIRouter, Depends, HTTPException, Query
from qdrant_client import QdrantClient

router = APIRouter(prefix="/facets", tags=["Facets"])


@router.get("/code", response_model=FacetResponse, summary="Get Studio/Series Codes")
async def get_code_facets(
    limit: int = Query(50000, description="Maximum number of codes to return"),
    exact: bool = Query(True, description="If true, provide exact count"),
    include_codes: Optional[List[str]] = Query(
        None, description="Filter by these codes"
    ),
    exclude_codes: Optional[List[str]] = Query(None, description="Exclude these codes"),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """
    Retrieve faceted counts for video studio/series codes.
    """
    service = FacetService(client)
    try:
        hits = service.get_code_facets(
            limit=limit,
            exact=exact,
            include_codes=include_codes,
            exclude_codes=exclude_codes,
        )
        return FacetResponse(key="code", hits=hits)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/genres", response_model=FacetResponse, summary="Get Video Genres")
async def get_genre_facets(
    limit: int = Query(1000, description="Maximum number of genres to return"),
    exact: bool = Query(False, description="If true, provide exact count"),
    include_codes: Optional[List[str]] = Query(
        None, description="Filter by these codes"
    ),
    exclude_codes: Optional[List[str]] = Query(None, description="Exclude these codes"),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """
    Retrieve faceted counts for video genres/tags.
    """
    service = FacetService(client)
    try:
        hits = service.get_genre_facets(
            limit=limit,
            exact=exact,
            include_codes=include_codes,
            exclude_codes=exclude_codes,
        )
        return FacetResponse(key="genres", hits=hits)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/release_year", response_model=FacetResponse, summary="Get Release Years")
async def get_year_facets(
    limit: int = Query(50, description="Maximum number of years to return"),
    start_year: Optional[int] = Query(None, description="Start year for filtering"),
    end_year: Optional[int] = Query(None, description="End year for filtering"),
    include_codes: Optional[List[str]] = Query(
        None, description="Filter by these codes"
    ),
    exclude_codes: Optional[List[str]] = Query(None, description="Exclude these codes"),
    client: QdrantClient = Depends(get_qdrant_client),
):
    """
    Retrieve faceted counts for release years.
    Note: This aggregates datetime facets into year buckets on the server side.
    """
    service = FacetService(client)
    try:
        hits = service.get_year_facets(
            limit=limit,
            start_year=start_year,
            end_year=end_year,
            include_codes=include_codes,
            exclude_codes=exclude_codes,
        )
        return FacetResponse(key="release_year", hits=hits)
    except Exception as e:
        print(f"Error fetching year facets: {e}")
        return FacetResponse(key="release_year", hits=[])
