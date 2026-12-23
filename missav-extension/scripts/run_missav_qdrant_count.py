"""
Qdrant Count Examples for JAV Videos Collection

This script demonstrates various ways to count points in the 'jav_videos_v2' collection
using the Qdrant client. It covers basic counts, filtered counts by code, date ranges,
genres, and complex combinations.

Usage:
    python run_missav_qdrant_count.py
"""

from datetime import datetime

from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    DatetimeRange,
    FieldCondition,
    Filter,
    MatchValue,
    Range,
)

COLLECTION_NAME = "jav_videos_v2"


def connect_to_qdrant() -> QdrantClient:
    """Initialize and return the Qdrant client."""
    return QdrantClient(url=QDRANT_URL)


def example_1_total_collection_size(client: QdrantClient) -> None:
    """Example 1: Get the total number of points in the collection."""
    print("\n--- Example 1: Total Collection Size ---")
    result = client.count(collection_name=COLLECTION_NAME, exact=True)
    print(f"Total points in '{COLLECTION_NAME}': {result.count}")


def example_2_count_by_specific_code(client: QdrantClient) -> None:
    """Example 2: Count points matching a specific video code."""
    print("\n--- Example 2: Count by Specific Code ---")
    target_code = "jukd"
    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[FieldCondition(key="code", match=MatchValue(value=target_code))]
        ),
    )
    print(f"Points with code '{target_code}': {result.count}")


def example_3_count_recent_releases(client: QdrantClient) -> None:
    """Example 3: Count points released after a specific date."""
    print("\n--- Example 3: Count Recent Releases ---")
    # Using ISO format string converted to datetime object
    since_date = datetime.fromisoformat("2023-01-01T00:00:00+00:00")

    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[
                FieldCondition(key="release_date", range=DatetimeRange(gte=since_date))
            ]
        ),
    )
    print(f"Points released after 2023-01-01: {result.count}")


def example_4_count_by_genre(client: QdrantClient) -> None:
    """Example 4: Count points containing a specific genre."""
    print("\n--- Example 4: Count by Genre ---")
    target_genre = "Wife"

    # Note: 'genres' is a keyword array, so MatchValue checks if the array contains the value
    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[FieldCondition(key="genres", match=MatchValue(value=target_genre))]
        ),
    )
    print(f"Points with genre '{target_genre}': {result.count}")


def example_5_count_high_episode_numbers(client: QdrantClient) -> None:
    """Example 5: Count points with high episode numbers."""
    print("\n--- Example 5: Count High Episode Numbers ---")
    # Assuming 'episode' is stored as an integer or keyword that can be ranged/filtered
    # If 'episode' is keyword, we might need MatchValue. If it's integer, we use Range.
    # Based on info, 'episode' is keyword. Let's assume we want to count specific episode values
    # or if it was integer, we would use Range.
    # For this example, let's count points where video_count > 1 (assuming video_count is integer)

    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[FieldCondition(key="video_count", range=Range(gt=1))]
        ),
    )
    print(f"Points with video_count > 1: {result.count}")


def example_6_complex_filter_combination(client: QdrantClient) -> None:
    """Example 6: Count points matching multiple criteria (Code AND Genre)."""
    print("\n--- Example 6: Complex Filter Combination ---")
    target_code = "jukd"
    target_genre = "Mature Woman"

    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[
                FieldCondition(key="code", match=MatchValue(value=target_code)),
                FieldCondition(key="genres", match=MatchValue(value=target_genre)),
            ]
        ),
    )
    print(
        f"Points with code '{target_code}' AND genre '{target_genre}': {result.count}"
    )


def example_7_approximate_count_for_performance(client: QdrantClient) -> None:
    """Example 7: Use approximate counting for faster results during indexing."""
    print("\n--- Example 7: Approximate Count (Fast) ---")
    # Setting exact=False allows Qdrant to return an estimated count faster,
    # which is useful for large collections or during heavy indexing.
    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=Filter(
            must=[FieldCondition(key="genres", match=MatchValue(value="Wife"))]
        ),
        exact=False,
    )
    print(f"Approximate points with genre 'Wife': {result.count}")


def main() -> None:
    """Run all count examples."""
    print(f"=== Running Qdrant Count Examples for '{COLLECTION_NAME}' ===")

    client = connect_to_qdrant()

    try:
        example_1_total_collection_size(client)
        example_2_count_by_specific_code(client)
        example_3_count_recent_releases(client)
        example_4_count_by_genre(client)
        example_5_count_high_episode_numbers(client)
        example_6_complex_filter_combination(client)
        example_7_approximate_count_for_performance(client)

    except Exception as e:
        print(f"\nAn error occurred: {e}")
    finally:
        client.close()
        print("\nConnection closed.")


if __name__ == "__main__":
    main()
