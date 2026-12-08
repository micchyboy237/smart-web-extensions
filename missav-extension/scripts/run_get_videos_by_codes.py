import json
import shutil
from pathlib import Path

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


def get_videos_by_code(
    code: str | list[str],
    limit: int | None = None,
    include_embeddings: bool = False,
) -> list[dict]:
    """Run the grouped (code, episode) query and return raw DB rows."""
    if isinstance(code, str):
        codes = [code]
    else:
        codes = code

    embedding_select = (
        ",\n"
        "            (array_agg(v.embedding ORDER BY length(v.details) ASC NULLS LAST))[1] AS embedding"
        if include_embeddings
        else ""
    )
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
                FILTER (WHERE v.url LIKE '%%-english-subtitle'))[1]            AS url_engsub{embedding_select}
        FROM public.videos v
        LEFT JOIN LATERAL unnest(v.genres) AS g(genre) ON true
        WHERE
            v.code = ANY(%(codes)s)
            AND btrim(v.code)    <> ''
            AND btrim(v.episode) <> ''
            AND v.title          IS NOT NULL
            AND v.details        IS NOT NULL
            AND v.release_date   IS NOT NULL
            AND v.genres         IS NOT NULL
            AND cardinality(v.genres) > 0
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
            f"dbname={DBNAME} user={USER} host={HOST} port={PORT}", row_factory=dict_row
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
