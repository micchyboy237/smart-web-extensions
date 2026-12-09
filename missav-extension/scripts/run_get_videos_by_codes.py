import json
import shutil
from pathlib import Path
from typing import List, Optional, TypedDict, Union

import psycopg
from psycopg.rows import dict_row
from rich.console import Console

console = Console()

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DBNAME = "missav_db1"
USER = "jethroestrada"
HOST = "localhost"
PORT = 5432


class GroupedVideoTD(TypedDict):
    """A row from the grouped (code, episode) query on public.videos.

    Each row aggregates all video variants sharing the same (code, episode)
    pair, picking a "primary" variant and collecting alternate URLs.
    """

    # Series code (e.g. "pred", "mgdn"). Groups episodes together.
    code: str

    # Episode identifier within the series (e.g. "012", "150").
    episode: str

    # Primary video row id. Prefers non-uncensored, non-english-subtitle
    # variants first, then uncensored-leak, then english-subtitle, tie-broken
    # by id.
    id: str

    # Primary video_id (slug used for URL/filename, e.g. "pred-012").
    # Chosen with the same preference ordering as `id`.
    video_id: str

    # Number of distinct video variants (rows) that share this (code, episode).
    video_count: int

    # Title of the variant with the shortest non-null title. Always present
    # because title is a required column for inclusion.
    title: str

    # Thumbnail URL from the variant with the smallest id. NULL if none.
    thumbnail: Optional[str]

    # Preview URL from the variant with the smallest id. NULL if none.
    preview: Optional[str]

    # Details text from the variant with the shortest (non-null) details.
    # NULL if no variant has details.
    details: Optional[str]

    # Release date (timestamptz) from the primary variant (same preference
    # ordering as `id`), or NULL if missing.
    release_date: Optional[str]  # serialized ISO string in practice

    # Deduplicated list of genres across all variants, excluding the
    # noise genres "uncensored leak" and "english subtitle". NULL when no
    # qualifying genres remain.
    genres: Optional[List[str]]

    # Earliest created_at across all variants of this (code, episode).
    created_at: Optional[str]

    # Latest updated_at across all variants of this (code, episode).
    updated_at: Optional[str]

    # Primary URL (non-uncensored, non-english-subtitle variant), smallest id.
    # NULL if none available.
    url: Optional[str]

    # URL of the uncensored-leak variant if one exists, else NULL.
    url_uncnsrd: Optional[str]

    # URL of the english-subtitle variant if one exists, else NULL.
    url_engsub: Optional[str]


def get_videos_by_code(
    code: Union[str, List[str]],
    limit: Optional[int] = None,
    complete_only: bool = False,
) -> List[GroupedVideoTD]:
    """Run the grouped (code, episode) query and return raw DB rows.

    Args:
        code: A single series code or list of codes to fetch.
        limit: Optional cap on the number of grouped rows returned.
        complete_only: When True, additionally require non-empty details,
            a release_date, and at least one genre per variant. When False
            (default), groups with only title populated are still included.
    """
    if isinstance(code, str):
        codes = [code]
    else:
        codes = code

    complete_where = ""
    if complete_only:
        complete_where = """
            AND COALESCE(NULLIF(v.details, ''), NULL) IS NOT NULL
            AND v.release_date   IS NOT NULL
            AND v.genres         IS NOT NULL
            AND cardinality(v.genres) > 0
        """

    sql = f"""
        SELECT
            v.code,
            v.episode,
            (
                array_agg(v.id ORDER BY
                    CASE
                        WHEN v.url NOT LIKE '%%-uncensored-leak'
                         AND v.url NOT LIKE '%%-english-subtitle' THEN 0
                        WHEN v.url LIKE '%%-uncensored-leak'        THEN 1
                        ELSE 2
                    END,
                    v.id
                )
            )[1]                                                              AS id,
            (
                array_agg(v.video_id ORDER BY
                    CASE
                        WHEN v.url NOT LIKE '%%-uncensored-leak'
                         AND v.url NOT LIKE '%%-english-subtitle' THEN 0
                        WHEN v.url LIKE '%%-uncensored-leak'        THEN 1
                        ELSE 2
                    END,
                    v.id
                )
            )[1]                                                                 AS video_id,
            count(DISTINCT v.id)                                                 AS video_count,
            (array_agg(v.title ORDER BY length(v.title) ASC NULLS LAST))[1]      AS title,
            (array_agg(v.thumbnail ORDER BY v.id))[1]                            AS thumbnail,
            (array_agg(v.preview   ORDER BY v.id))[1]                            AS preview,
            (array_agg(v.details ORDER BY length(v.details) ASC NULLS LAST))[1]  AS details,
            (array_agg(v.release_date ORDER BY
                CASE
                    WHEN v.url NOT LIKE '%%-uncensored-leak'
                     AND v.url NOT LIKE '%%-english-subtitle' THEN 0
                    WHEN v.url LIKE '%%-uncensored-leak'        THEN 1
                    ELSE 2
                END,
                v.id
            ))[1]                                                             AS release_date,
            array_agg(DISTINCT g.genre)
                FILTER (WHERE g.genre IS NOT NULL
                          AND g.genre <> ''
                          AND lower(btrim(g.genre)) NOT IN ('uncensored leak', 'english subtitle')) AS genres,
            min(v.created_at)                                                 AS created_at,
            max(v.updated_at)                                                 AS updated_at,
            (array_agg(v.url ORDER BY v.id)
                FILTER (WHERE v.url NOT LIKE '%%-uncensored-leak'
                           AND v.url NOT LIKE '%%-english-subtitle'))[1]       AS url,
            (array_agg(v.url ORDER BY v.id)
                FILTER (WHERE v.url LIKE '%%-uncensored-leak'))[1]             AS url_uncnsrd,
            (array_agg(v.url ORDER BY v.id)
                FILTER (WHERE v.url LIKE '%%-english-subtitle'))[1]            AS url_engsub
        FROM public.videos v
        LEFT JOIN LATERAL unnest(v.genres) AS g(genre) ON true
        WHERE
            v.code = ANY(%(codes)s)
            AND btrim(v.code)    <> ''
            AND btrim(v.episode) <> ''
            AND v.title          IS NOT NULL
            AND btrim(v.title)   <> ''
            {complete_where}
        GROUP BY
            v.code,
            v.episode
        ORDER BY
            v.code,
            v.episode
    """

    params: dict = {"codes": codes}
    if limit is not None:
        sql += "\n        LIMIT %(limit)s"
        params["limit"] = limit

    try:
        with psycopg.connect(
            f"dbname={DBNAME} user={USER} host={HOST} port={PORT}",
            row_factory=dict_row,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
    except Exception as e:
        console.print("[bold red]Failed to load missav videos[/bold red]\nError: %s", e)
        raise

    console.print(
        "Loaded [bold green]%d[/bold green] grouped rows for codes=[bold cyan]%s[/bold cyan]",
        len(rows),
        codes,
    )
    return rows


if __name__ == "__main__":
    from jet.transformers.object import make_serializable

    code = "toen"
    videos = get_videos_by_code(code)
    videos_file = OUTPUT_DIR / "videos.json"
    videos_file.write_text(
        json.dumps(make_serializable(videos), indent=2, ensure_ascii=False)
    )

    console.print(f"\n[bold]Saved files:[/]")
    for f in sorted(OUTPUT_DIR.iterdir()):
        console.print(f"  📄 [link=file://{f}]{f.name}[/link]")
