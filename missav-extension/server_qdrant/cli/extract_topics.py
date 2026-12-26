"""Extract topics per video code.

What it does:
    A "topic" is a group of keywords that often appear together in the videos
    of one code. For each code, this script reads the videos from Qdrant,
    fits a KeyNMF topic model on their titles and genres, then saves:
      - topic_ids and topic_scores on each video
      - a topic catalog in the TOPICS_COLLECTION collection
      - the fitted model under TOPIC_MODEL_DIR

Requirements:
    Qdrant and the llama.cpp embedding server must be running.

Usage (run from the server_qdrant folder):
    # Preview the topics of one code, writes nothing (start here)
    python -m app.cli.extract_topics --codes hodv --dry-run

    # Extract and save topics for one or more codes
    python -m app.cli.extract_topics --codes hodv abc

    # Force 8 topics instead of picking the number by size
    python -m app.cli.extract_topics --codes hodv --topics 8

    # Also include small codes (at least 15 videos)
    python -m app.cli.extract_topics --codes abc --min-docs 15

    # Label newly ingested videos with the saved model (no refit)
    python -m app.cli.extract_topics --codes hodv --assign-only

    # Process every code
    python -m app.cli.extract_topics --all

Notes:
    - Running a full extract again replaces that code's topics and may
      renumber the topic_ids.
    - A failed code is logged and skipped; the others still run.
"""

import argparse
import logging

from app.db import get_qdrant_client
from app.services.facets import FacetService
from app.services.topic_encoder import LlamaCppEncoder
from app.services.topics import TopicExtractor

logger = logging.getLogger("extract_topics")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--codes",
        nargs="+",
        metavar="CODE",
        help="one or more video codes, separated by spaces (e.g. hodv abc)",
    )
    target.add_argument(
        "--all", action="store_true", help="process every code in the video collection"
    )
    parser.add_argument(
        "--topics",
        type=int,
        metavar="N",
        help="number of topics per code (default: based on video count, 3 to 25); "
        "ignored with --assign-only",
    )
    parser.add_argument(
        "--min-docs",
        type=int,
        default=30,
        metavar="N",
        help="skip codes with fewer than N usable videos (default: %(default)s); "
        "ignored with --assign-only",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="fit and log the topics but write nothing",
    )
    mode.add_argument(
        "--assign-only",
        action="store_true",
        help="label videos that have no topics yet, using the saved model",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )

    logger.info("Arguments: %s", vars(args))

    client = get_qdrant_client()
    extractor = TopicExtractor(client, LlamaCppEncoder())
    codes = args.codes or [h["value"] for h in FacetService(client).get_code_facets()]
    if not args.dry_run:
        extractor.ensure_schema()
    failed = []
    for n, code in enumerate(codes, 1):
        logger.info("(%d/%d) code=%s", n, len(codes), code)
        try:
            if args.assign_only:
                extractor.assign_new(code)
            else:
                extractor.extract(code, args.topics, args.min_docs, args.dry_run)
        except Exception:
            logger.exception("[%s] failed", code)
            failed.append(code)
    logger.info("Done. failed=%d %s", len(failed), failed[:20])


if __name__ == "__main__":
    main()
