from datetime import datetime
from typing import List, Optional

from qdrant_client.http import models


class FilterBuilder:
    @staticmethod
    def build(
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        genres: Optional[List[str]] = None,
        genres_mode: str = "any",
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        completion_filter: str = "all",
    ) -> Optional[models.Filter]:
        must_conditions = []
        must_not_conditions = []

        # 1. Code Filters
        if include_codes:
            normalized_include = [c.lower() for c in include_codes]
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_include)
                )
            )
        if exclude_codes:
            normalized_exclude = [c.lower() for c in exclude_codes]
            must_not_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_exclude)
                )
            )

        # 2. Genre Filters
        if genres:
            normalized_genres = [g.strip() for g in genres if g.strip()]
            if normalized_genres:
                if genres_mode == "all":
                    # Must contain ALL specified genres
                    for genre in normalized_genres:
                        must_conditions.append(
                            models.FieldCondition(
                                key="genres", match=models.MatchValue(value=genre)
                            )
                        )
                else:  # "any"
                    # Must contain AT LEAST ONE of the specified genres
                    must_conditions.append(
                        models.FieldCondition(
                            key="genres", match=models.MatchAny(any=normalized_genres)
                        )
                    )

        # 3. Date Range Filters
        if date_from:
            try:
                # Ensure ISO format compatibility
                dt_from = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(gte=dt_from)
                    )
                )
            except ValueError:
                pass  # Ignore invalid dates

        if date_to:
            try:
                dt_to = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
                # Add one day to include the entire end date if it's just a date string
                if "T" not in date_to:
                    dt_to = dt_to.replace(hour=23, minute=59, second=59)
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(lte=dt_to)
                    )
                )
            except ValueError:
                pass

        # 4. Completion Filter
        # Note: Efficient filtering on computed boolean fields like 'complete'
        # usually requires an index or storing the flag explicitly in payload.
        # Assuming 'complete' is NOT stored, we might need to skip this in high-performance paths
        # or rely on post-filtering if the dataset is small.
        # However, if 'title', 'details', etc. existence implies completeness,
        # we can use IsEmpty conditions, but that's complex for "Complete".
        # For now, we will assume the client handles simple cases or we ignore this
        # in the core vector search filter for performance, unless a 'is_complete' payload field exists.
        # If you have a payload field 'is_complete':
        # if completion_filter == "complete":
        #     must_conditions.append(models.FieldCondition(key="is_complete", match=models.MatchValue(value=True)))
        # elif completion_filter == "incomplete":
        #     must_conditions.append(models.FieldCondition(key="is_complete", match=models.MatchValue(value=False)))

        if not must_conditions and not must_not_conditions:
            return None

        return models.Filter(
            must=must_conditions if must_conditions else None,
            must_not=must_not_conditions if must_not_conditions else None,
        )
