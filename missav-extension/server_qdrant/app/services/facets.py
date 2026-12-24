from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.filters import FilterBuilder
from qdrant_client import QdrantClient
from qdrant_client.http import models


class FacetService:
    def __init__(self, client: QdrantClient):
        self.client = client
        self.collection_name = settings.COLLECTION_NAME

    def get_code_facets(
        self,
        limit: int = 50000,
        exact: bool = True,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Get facets for video codes (studios/series)."""
        facet_filter = FilterBuilder.build(include_codes, exclude_codes)

        response = self.client.facet(
            collection_name=self.collection_name,
            key="code",
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )

        return [{"value": hit.value, "count": hit.count} for hit in response.hits]

    def get_genre_facets(
        self,
        limit: int = 1000,
        exact: bool = False,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Get facets for video genres."""
        facet_filter = FilterBuilder.build(include_codes, exclude_codes)

        response = self.client.facet(
            collection_name=self.collection_name,
            key="genres",
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )

        return [{"value": hit.value, "count": hit.count} for hit in response.hits]

    def get_year_facets(
        self,
        limit: int = 50,
        start_year: Optional[int] = None,
        end_year: Optional[int] = None,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get facets for release years using DatetimeRange counts.
        """
        base_filter = FilterBuilder.build(include_codes, exclude_codes)

        # Determine range of years to check
        # If not specified, we'll check a reasonable recent range, e.g., 2000-2030
        # In a production app, you might want to fetch min/max dates first or make this configurable.
        current_year = datetime.now().year
        check_start = start_year if start_year else 2000
        check_end = end_year if end_year else current_year + 1

        year_counts = []

        for year in range(check_start, check_end + 1):
            # Define the range for this specific year
            # gte: Start of the year (Jan 1, 00:00:00)
            # lt: Start of the next year (Jan 1, 00:00:00)
            date_range = models.DatetimeRange(
                gte=f"{year}-01-01T00:00:00Z", lt=f"{year + 1}-01-01T00:00:00Z"
            )

            # Build the filter for this year
            year_conditions = [
                models.FieldCondition(key="release_date", range=date_range)
            ]

            # Combine with base filters (codes)
            must_conditions = []
            must_not_conditions = []

            if base_filter:
                if base_filter.must:
                    must_conditions.extend(base_filter.must)
                if base_filter.must_not:
                    must_not_conditions.extend(base_filter.must_not)

            must_conditions.extend(year_conditions)

            final_filter = models.Filter(
                must=must_conditions if must_conditions else None,
                must_not=must_not_conditions if must_not_conditions else None,
            )

            # Count points in this range
            try:
                result = self.client.count(
                    collection_name=self.collection_name,
                    count_filter=final_filter,
                    exact=False,  # Approximate is faster for facets
                )
                if result.count > 0:
                    year_counts.append({"value": year, "count": result.count})
            except Exception as e:
                print(f"Error counting year {year}: {e}")
                continue

        # Sort by count descending
        year_counts.sort(key=lambda x: x["count"], reverse=True)

        return year_counts[:limit]
