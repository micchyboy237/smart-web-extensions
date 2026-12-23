"""
Generate Qdrant Collection Context for RAG

This script connects to the Qdrant instance, inspects the 'jav_videos_v2' collection,
and generates a comprehensive markdown context file including schema, configuration,
and optionally sample data. This file can be used to provide context to LLMs for generating
accurate Qdrant queries.

Usage:
    python run_db_qdrant_context_generate.py
"""

import argparse
from pathlib import Path

from jet.db.metadata.qdrant_context_generator import (
    QdrantContextGenerator,
    QdrantContextSettings,
)
from jet.db.qdrant.config import QDRANT_URL
from qdrant_client import QdrantClient

COLLECTION_NAME = "jav_videos_v2"
OUTPUT_DIR = Path(__file__).parent / "generated" / "qdrant_context"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Qdrant collection context")
    parser.add_argument(
        "-c",
        "--collection",
        type=str,
        default=COLLECTION_NAME,
        help=f"Name of the collection to inspect (default: {COLLECTION_NAME})",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=str,
        default=str(OUTPUT_DIR),
        help="Directory to save the generated context file",
    )
    parser.add_argument(
        "-s",
        "--samples",
        type=int,
        default=3,
        help="Number of sample records to include (if --include-samples is set)",
    )
    parser.add_argument(
        "-i",
        "--include-samples",
        action="store_true",
        default=False,
        help="Include sample data in the generated context",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # Setup Output Directory
    output_path = Path(args.output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print(f"Connecting to Qdrant at {QDRANT_URL}...")
    client = QdrantClient(url=QDRANT_URL)

    try:
        print(f"Inspecting collection: {args.collection}")

        # Configure settings
        settings = QdrantContextSettings(
            sample_rows=args.samples,
            include_samples=args.include_samples,
            include_vector_stats=True,
            include_payload_schema=True,
            include_hnsw_config=True,
            include_optimizer_config=False,  # Keep it concise for RAG
            include_cluster_info=False,
        )

        generator = QdrantContextGenerator(
            client=client,
            collection_name=args.collection,
            settings=settings,
        )

        context_content = generator.generate_context()

        # Save to file
        output_file = output_path / f"{args.collection}_context.md"
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(context_content)

        print(f"\n✅ Context generated successfully!")
        print(f"📄 Saved to: {output_file}")
        print(f"📊 Size: {len(context_content)} characters")

    except Exception as e:
        print(f"\n❌ Error generating context: {e}")
        raise
    finally:
        client.close()


if __name__ == "__main__":
    main()
