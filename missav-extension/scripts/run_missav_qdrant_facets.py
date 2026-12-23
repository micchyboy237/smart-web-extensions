"""
Qdrant Facets Demo: JAV Videos Collection
==========================================

This script demonstrates facet capabilities using the 'jav_videos_v2' collection.
It leverages the existing payload schema:
- code: Studio/Series code (e.g., 'siro', 'heyzo')
- genres: Video categories/tags
- episode: Episode number
- release_date: Date of release

Prerequisites:
    pip install qdrant-client

Usage:
    python demo_qdrant_jav_videos.py
"""

import datetime

from qdrant_client import QdrantClient
from qdrant_client.models import (
    DatetimeRange,
    FieldCondition,
    Filter,
    MatchValue,
)


def connect_to_qdrant():
    """Connect to the local Qdrant instance."""
    # Using the IP from the curl command provided
    client = QdrantClient(url="http://192.168.68.150:6333")

    # Verify connection and collection existence
    collections = client.get_collections()
    collection_names = [c.name for c in collections.collections]

    if "jav_videos_v2" not in collection_names:
        raise Exception(
            "Collection 'jav_videos_v2' not found. Please ensure it exists."
        )

    print("✓ Connected to Qdrant and verified 'jav_videos_v2' collection")
    return client


def example_1_top_studios(client):
    """
    Example 1: Group and Count by Studio Code

    Capability: Group and count vector records by the 'code' payload attribute.
    This shows which studios have the most videos in the database.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 1: Top Studios by Video Count")
    print("=" * 60)

    response = client.facet(
        collection_name="jav_videos_v2",
        key="code",
        limit=10,  # Top 10 studios
        exact=True,  # Ensure accurate counts for reporting
    )

    print("\nTop 10 Studios:")
    print("-" * 40)
    for hit in response.hits:
        print(f"  {hit.value:15} → {hit.count} videos")

    return response.hits


def example_2_genre_discovery(client):
    """
    Example 2: Unique Values Discovery (Genres)

    Capability: Discover which unique genres exist and their frequency.
    Useful for building tag clouds or category filters.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Most Popular Genres")
    print("=" * 60)

    response = client.facet(
        collection_name="jav_videos_v2",
        key="genres",
        limit=15,  # Top 15 genres
        exact=False,  # Approximate is usually fine for tag discovery
    )

    print("\nTop 15 Genres:")
    print("-" * 40)
    for hit in response.hits:
        print(f"  #{hit.value:20} ({hit.count} videos)")

    return response.hits


def example_3_faceted_navigation(client):
    """
    Example 3: Faceted Navigation Sidebar

    Use Case: Create a sidebar that shows available filters.
    Imagine a user is browsing. We show them the top studios and top genres.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Faceted Navigation Sidebar")
    print("=" * 60)

    # Get top studios
    studios = client.facet(collection_name="jav_videos_v2", key="code", limit=5)

    # Get top genres
    genres = client.facet(collection_name="jav_videos_v2", key="genres", limit=5)

    print("\n🎥 BROWSE VIDEOS")
    print("=" * 40)

    print("\n🏢 Filter by Studio:")
    for hit in studios.hits:
        print(f"  ☐ {hit.value:15} ({hit.count})")

    print("\n🏷️  Filter by Genre:")
    for hit in genres.hits:
        print(f"  ☐ {hit.value:15} ({hit.count})")


def example_4_dynamic_filtering(client):
    """
    Example 4: Dynamic Filtering with Context

    Use Case: User selects a specific studio (e.g., 'siro').
    Now we dynamically update the facet counts to show ONLY genres
    available within that studio.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Dynamic Filtering (Studio Context)")
    print("=" * 60)

    target_studio = "siro"
    print(f"\n🔍 User selected Studio: '{target_studio}'")
    print("-" * 40)

    # Create filter for the specific studio
    studio_filter = Filter(
        must=[FieldCondition(key="code", match=MatchValue(value=target_studio))]
    )

    # Get genres ONLY for this studio
    response = client.facet(
        collection_name="jav_videos_v2",
        key="genres",
        limit=10,
        facet_filter=studio_filter,  # Apply the context filter
        exact=True,
    )

    print(f"\nTop Genres in '{target_studio}':")
    for hit in response.hits:
        print(f"  • {hit.value:20} ({hit.count} videos)")

    # Also show episode distribution for this studio
    response_episodes = client.facet(
        collection_name="jav_videos_v2",
        key="episode",
        limit=5,
        facet_filter=studio_filter,
        exact=True,
    )

    print(f"\nRecent Episodes in '{target_studio}':")
    for hit in response_episodes.hits:
        print(f"  • Ep {hit.value:10} ({hit.count} videos)")


def example_5_time_based_filtering(client):
    """
    Example 5: Filter Options with Time Context

    Use Case: Show facet counts for videos released in the last year.
    """
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Recent Releases (Last Year)")
    print("=" * 60)

    # Calculate date one year ago
    one_year_ago = datetime.datetime.now() - datetime.timedelta(days=365)

    # Create filter for recent releases using DatetimeRange
    # Note: We use DatetimeRange explicitly for datetime fields
    recent_filter = Filter(
        must=[FieldCondition(key="release_date", range=DatetimeRange(gte=one_year_ago))]
    )

    print(f"\n💰 Filter: Videos released after {one_year_ago.strftime('%Y-%m-%d')}")
    print("-" * 40)

    # Which studios are active recently?
    recent_studios = client.facet(
        collection_name="jav_videos_v2",
        key="code",
        limit=10,
        facet_filter=recent_filter,
        exact=True,
    )

    print("\nActive Studios (Last Year):")
    for hit in recent_studios.hits:
        print(f"  ✓ {hit.value:15} ({hit.count} new videos)")

    # Which genres are trending recently?
    recent_genres = client.facet(
        collection_name="jav_videos_v2",
        key="genres",
        limit=10,
        facet_filter=recent_filter,
        exact=True,
    )

    print("\nTrending Genres (Last Year):")
    for hit in recent_genres.hits:
        print(f"  ✓ {hit.value:20} ({hit.count} videos)")


def main():
    """Run all facet examples for JAV Videos"""
    print("🚀 QDRANT FACETS - JAV VIDEOS DEMO")
    print("=" * 60)

    try:
        client = connect_to_qdrant()

        # Run examples
        example_1_top_studios(client)
        example_2_genre_discovery(client)
        example_3_faceted_navigation(client)
        example_4_dynamic_filtering(client)
        example_5_time_based_filtering(client)

        print("\n" + "=" * 60)
        print("✅ All examples completed successfully!")
        print("=" * 60)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
