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

        if genres:
            normalized_genres = [g.strip() for g in genres if g.strip()]
            if normalized_genres:
                if genres_mode == "all":
                    for genre in normalized_genres:
                        must_conditions.append(
                            models.FieldCondition(
                                key="genres", match=models.MatchValue(value=genre)
                            )
                        )
                else:
                    must_conditions.append(
                        models.FieldCondition(
                            key="genres", match=models.MatchAny(any=normalized_genres)
                        )
                    )

        if date_from:
            try:
                dt_from = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(gte=dt_from)
                    )
                )
            except ValueError:
                pass

        if date_to:
            try:
                dt_to = datetime.fromisoformat(date_to.replace("Z", "+00:00"))
                if "T" not in date_to:
                    dt_to = dt_to.replace(hour=23, minute=59, second=59)
                must_conditions.append(
                    models.FieldCondition(
                        key="release_date", range=models.DatetimeRange(lte=dt_to)
                    )
                )
            except ValueError:
                pass

        # Handle completion_filter logic
        if completion_filter == "complete":
            # Complete means release_date is NOT empty
            must_not_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        elif completion_filter == "incomplete":
            # Incomplete usually implies missing metadata, here we treat it as missing release_date
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )
        elif completion_filter == "no_release_date":
            # Specifically check for empty/missing release_date
            must_conditions.append(
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key="release_date")
                )
            )

        if not must_conditions and not must_not_conditions:
            return None

        return models.Filter(
            must=must_conditions if must_conditions else None,
            must_not=must_not_conditions if must_not_conditions else None,
        )
