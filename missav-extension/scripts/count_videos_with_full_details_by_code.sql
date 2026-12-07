CREATE OR REPLACE FUNCTION get_video_stats(p_codes text[])
RETURNS TABLE (
    code text,
    with_full_details bigint,
    total_videos bigint,
    pct_with_full_details numeric
) AS $$
SELECT
    v.code,
    COUNT(*) FILTER (
        WHERE v.details IS NOT NULL
        AND v.release_date IS NOT NULL
        AND v.genres IS NOT NULL
        AND CARDINALITY(v.genres) > 0
    ) AS with_full_details,
    COUNT(*) AS total_videos,
    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE v.details IS NOT NULL
            AND v.release_date IS NOT NULL
            AND v.genres IS NOT NULL
            AND CARDINALITY(v.genres) > 0
        )
        / NULLIF(COUNT(*), 0),
        2
    ) AS pct_with_full_details
FROM public.videos AS v
WHERE v.code = ANY(p_codes)
GROUP BY v.code
ORDER BY ARRAY_POSITION(p_codes, v.code);
$$ LANGUAGE sql;

-- Usage - codes as the last "line" in the call
SELECT * FROM get_video_stats(ARRAY['sprd', 'juq']);