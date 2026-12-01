WITH params AS (
    SELECT ARRAY['sprd', 'juq']::text[] AS codes
)
SELECT
    v.code,
    COUNT(*) FILTER (
        WHERE v.details IS NOT NULL
          AND v.release_date IS NOT NULL
          AND v.genres IS NOT NULL
          AND cardinality(v.genres) > 0
    ) AS with_full_details,
    COUNT(*) AS total_videos,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE v.details IS NOT NULL
              AND v.release_date IS NOT NULL
              AND v.genres IS NOT NULL
              AND cardinality(v.genres) > 0
        )
        / NULLIF(COUNT(*), 0),
        2
    ) AS pct_with_full_details
FROM public.videos v
CROSS JOIN params p
WHERE v.code = ANY(p.codes)
GROUP BY v.code, p.codes
ORDER BY array_position(p.codes, v.code);