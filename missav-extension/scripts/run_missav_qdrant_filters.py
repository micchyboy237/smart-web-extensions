"""
Qdrant Filters Demo: JAV Videos Collection
==========================================
This script demonstrates various filtering capabilities using the 'jav_videos_v2' collection.
It covers exact matches, array containment, date ranges, exclusion logic, and null checks.

Prerequisites:
pip install qdrant-client

Usage:
python run_missav_qdrant_filters.py
"""

from datetime import datetime, timedelta

from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient
from qdrant_client.models import (
    DatetimeRange,
    FieldCondition,
    Filter,
    IsEmptyCondition,
    IsNullCondition,
    MatchAny,
    MatchValue,
    PayloadField,
)


def connect_to_qdrant():
    """Connect to the local Qdrant instance."""
    client = QdrantClient(url=QDRANT_URL)
    collections = client.get_collections()
    collection_names = [c.name for c in collections.collections]
    if "jav_videos_v2" not in collection_names:
        raise Exception(
            "Collection 'jav_videos_v2' not found. Please ensure it exists."
        )
    print("✓ Connected to Qdrant and verified 'jav_videos_v2' collection")
    return client


def example_1_single_video_id_filter(client):
    """
    Example 1: Filter by a Single Video ID
    Use Case: Retrieve a specific video using its unique identifier (<code>-<episode>).
    Input: venu-048
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 1: Filter by Single Video ID")
    print("=" * 60)

    target_video_id = "venu-048"

    video_id_filter = Filter(
        must=[FieldCondition(key="video_id", match=MatchValue(value=target_video_id))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=video_id_filter,
        limit=1,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for video_id: '{target_video_id}'")
    print("-" * 40)

    if results.points:
        point = results.points[0]
        payload = point.payload
        print(f"  ✅ Found:")
        print(f"     Title: {payload.get('title')}")
        print(f"     Code:  {payload.get('code')}")
        print(f"     Episode: {payload.get('episode')}")
    else:
        print(f"  ❌ No video found with video_id '{target_video_id}'")


def example_2_multiple_video_ids_filter(client):
    """
    Example 2: Filter by Multiple Video IDs
    Use Case: Retrieve a specific list of videos by their IDs.
    Input: venu-048, roe-336, juq-530
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Filter by Multiple Video IDs")
    print("=" * 60)

    target_video_ids = ["venu-048", "roe-336", "juq-530"]

    multi_id_filter = Filter(
        must=[FieldCondition(key="video_id", match=MatchAny(any=target_video_ids))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=multi_id_filter,
        limit=len(target_video_ids),
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for video_ids: {target_video_ids}")
    print("-" * 40)

    if results.points:
        print(f"  ✅ Found {len(results.points)} videos:")
        for point in results.points:
            payload = point.payload
            vid = payload.get("video_id")
            title = payload.get("title", "N/A")[:50]
            print(f"     - {vid}: {title}")
    else:
        print(f"  ❌ No videos found for the specified IDs")


def example_3_genre_contains_filter(client):
    """
    Example 3: Genre Contains Filter (Array Matching)
    Use Case: Find videos that contain specific tags in their genre list.
    Note: Uses MatchAny to check if the array field 'genres' contains the value.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Filter by Specific Genres")
    print("=" * 60)

    # Find videos that have BOTH "Mature Woman" AND "Big Breasts"
    genre_filter = Filter(
        must=[
            FieldCondition(key="genres", match=MatchAny(any=["Mature Woman"])),
            FieldCondition(key="genres", match=MatchAny(any=["Big Breasts"])),
        ]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=genre_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for videos with genres: ['Mature Woman', 'Big Breasts']")
    print("-" * 40)

    if results.points:
        for point in results.points:
            payload = point.payload
            print(f"     - [{payload.get('code')}] {payload.get('title', 'N/A')[:40]}")
            print(f"       Genres: {', '.join(payload.get('genres', [])[:5])}")
    else:
        print(f"  ❌ No videos found matching these genres")


def example_4_recent_releases_filter(client):
    """
    Example 4: Date Range Filter
    Use Case: Find videos released in the last 6 months.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Filter by Recent Release Date")
    print("=" * 60)

    six_months_ago = datetime.now() - timedelta(days=180)

    date_filter = Filter(
        must=[
            FieldCondition(key="release_date", range=DatetimeRange(gte=six_months_ago))
        ]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=date_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(
        f"\n🔍 Searching for videos released after {six_months_ago.strftime('%Y-%m-%d')}"
    )
    print("-" * 40)

    if results.points:
        for point in results.points:
            payload = point.payload
            print(
                f"     - {payload.get('release_date')}: [{payload.get('code')}] {payload.get('title', 'N/A')[:30]}"
            )
    else:
        print(f"  ❌ No recent videos found")


def example_5_high_episode_count_filter(client):
    """
    Example 5: String-based Episode Filter
    Use Case: Find videos with high episode numbers.
    Note: Since 'episode' is indexed as KEYWORD (string), we cannot use numeric Range.
    Instead, we can use MatchAny for specific high episodes or rely on the fact that
    string sorting might work for same-length numbers, but it's unreliable.
    Here we demonstrate fetching a specific high episode if known, or just listing recent ones.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Filter by Specific High Episode (String Match)")
    print("=" * 60)

    # Since episode is a string, let's look for a specific known high episode format
    # Or simply filter by a studio that has many episodes and pick one.
    # Let's try to find any video with episode "1000" or higher by using a prefix if possible,
    # but MatchAny is safer for exact string matches.

    # Let's try to find videos with episode "1000" exactly as a string
    episode_filter = Filter(
        must=[FieldCondition(key="episode", match=MatchValue(value="1000"))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=episode_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for videos with episode == '1000' (String)")
    print("-" * 40)

    if results.points:
        for point in results.points:
            payload = point.payload
            print(
                f"     - Ep {payload.get('episode')}: [{payload.get('code')}] {payload.get('title', 'N/A')[:30]}"
            )
    else:
        print(f"  ℹ️  No videos found with episode exactly '1000'.")
        print(
            f"  💡 Tip: Since 'episode' is a KEYWORD index, numeric ranges (>= 500) are not supported."
        )
        print(f"  💡 Try filtering by studio 'siro' which has episodes up to 1000+.")


def example_6_exclude_studios_filter(client):
    """
    Example 6: Exclusion Filter (NOT Logic)
    Use Case: Search for videos but exclude specific popular studios to find niche content.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 6: Exclude Specific Studios")
    print("=" * 60)

    excluded_studios = ["siro", "heyzo"]

    exclusion_filter = Filter(
        must_not=[FieldCondition(key="code", match=MatchAny(any=excluded_studios))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=exclusion_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for videos EXCLUDING studios: {excluded_studios}")
    print("-" * 40)

    if results.points:
        for point in results.points:
            payload = point.payload
            print(f"     - [{payload.get('code')}] {payload.get('title', 'N/A')[:40]}")
    else:
        print(f"  ❌ No results found")


def example_7_complex_combined_filter(client):
    """
    Example 7: Complex Combined Filter
    Use Case: Find recent videos from a specific studio that have a specific genre.
    Logic: (Studio == 'jukd') AND (Genre contains 'Mature Woman') AND (Released in 2010)
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 7: Complex Combined Filter")
    print("=" * 60)

    # Using ISO format string converted to datetime object
    since_date = datetime.fromisoformat("2010-01-01T00:00:00+00:00")

    complex_filter = Filter(
        must=[
            FieldCondition(key="code", match=MatchValue(value="jukd")),
            FieldCondition(key="genres", match=MatchAny(any=["Mature Woman"])),
            FieldCondition(key="release_date", range=DatetimeRange(lte=since_date)),
        ]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=complex_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for: Studio='jukd' + Genre='Amateur' + Recent")
    print("-" * 40)

    if results.points:
        for point in results.points:
            payload = point.payload
            print(
                f"     - {payload.get('release_date')}: [{payload.get('code')}] {payload.get('title', 'N/A')[:30]}"
            )
    else:
        print(f"  ❌ No videos matched this complex criteria")
        print(f"  💡 Trying a broader search: Studio='jukd' + Recent (ignoring genre)")

        broader_filter = Filter(
            must=[
                FieldCondition(key="code", match=MatchValue(value="jukd")),
                FieldCondition(key="release_date", range=DatetimeRange(gte=since_date)),
            ]
        )

        broader_results = client.query_points(
            collection_name="jav_videos_v2",
            query_filter=broader_filter,
            limit=3,
            with_payload=True,
            with_vectors=False,
        )

        if broader_results.points:
            print(f"  ℹ️  Found {len(broader_results.points)} recent 'jukd' videos:")
            for point in broader_results.points:
                payload = point.payload
                print(
                    f"     - {payload.get('release_date')}: [{payload.get('code')}] {payload.get('title', 'N/A')[:30]}"
                )
                print(f"       Genres: {', '.join(payload.get('genres', [])[:3])}")
        else:
            print(f"  ❌ No recent 'jukd' videos found at all.")


def example_8_null_genres_filter(client):
    """
    Example 8: Filter by Null Field (genres)
    Use Case: Find videos where the genres field is explicitly NULL.
    Note: This is different from IsEmpty. IsNull matches only if the key exists
    but has a null value. IsEmpty matches if the key is missing, null, or an empty array.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 8: Filter by Null Genres")
    print("=" * 60)

    # Create a filter that matches points where 'genres' is NULL
    null_genres_filter = Filter(
        must=[IsNullCondition(is_null=PayloadField(key="genres"))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=null_genres_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for videos where 'genres' is NULL")
    print("-" * 40)

    if results.points:
        print(f"  ✅ Found {len(results.points)} videos with NULL genres:")
        for point in results.points:
            payload = point.payload
            print(f"     - [{payload.get('code')}] {payload.get('title', 'N/A')[:40]}")
            print(f"       Genres: {payload.get('genres')}")
    else:
        print(f"  ℹ️  No videos found with NULL genres.")
        print(
            f"  💡 Note: If you want to find videos where the field is missing entirely,"
        )
        print(f"  use IsEmptyCondition instead of IsNullCondition.")


def example_9_empty_release_date_filter(client):
    """
    Example 9: Filter by Empty Field (release_date)
    Use Case: Find videos where the release_date field is missing, null, or empty.
    Note: IsEmptyCondition matches if the key is missing, null, or an empty array.
    This is broader than IsNullCondition which only matches explicit null values.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 9: Filter by Empty Release Date")
    print("=" * 60)

    # Create a filter that matches points where 'release_date' is empty/missing/null
    empty_date_filter = Filter(
        must=[IsEmptyCondition(is_empty=PayloadField(key="release_date"))]
    )

    results = client.query_points(
        collection_name="jav_videos_v2",
        query_filter=empty_date_filter,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )

    print(f"\n🔍 Searching for videos where 'release_date' is EMPTY or MISSING")
    print("-" * 40)

    if results.points:
        print(
            f"  ✅ Found {len(results.points)} videos with empty/missing release dates:"
        )
        for point in results.points:
            payload = point.payload
            print(f"     - [{payload.get('code')}] {payload.get('title', 'N/A')[:40]}")
            print(f"       Release Date: {payload.get('release_date')!r}")
    else:
        print(f"  ℹ️  No videos found with empty/missing release dates.")
        print(
            f"  💡 Note: IsEmptyCondition is broader than IsNullCondition — it matches"
        )
        print(f"  missing keys, null values, and empty arrays.")


def main():
    """Run all filter examples"""
    print("🚀 QDRANT FILTERS - JAV VIDEOS DEMO")
    print("=" * 60)
    try:
        client = connect_to_qdrant()

        example_1_single_video_id_filter(client)
        example_2_multiple_video_ids_filter(client)
        example_3_genre_contains_filter(client)
        example_4_recent_releases_filter(client)
        example_5_high_episode_count_filter(client)
        example_6_exclude_studios_filter(client)
        example_7_complex_combined_filter(client)
        example_8_null_genres_filter(client)
        example_9_empty_release_date_filter(client)

        print("\n" + "=" * 60)
        print("✅ All examples completed successfully!")
        print("=" * 60)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
