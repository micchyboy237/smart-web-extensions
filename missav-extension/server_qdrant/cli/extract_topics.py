"""Extract topics per video code.

What it does:
    A "topic" is a group of keywords that often appear together in the videos
    of one code. For each code, this script reads the videos from Qdrant,
    fits a KeyNMF topic model on their titles, genres and details (when a
    video has them), then saves:
      - topic_ids, topic_scores (shares) and topic_weights (raw) on each video
      - a topic catalog in the TOPICS_COLLECTION collection: keywords with
        scores and video counts, top 5 videos, size and run settings
      - the fitted model and its settings under TOPIC_MODEL_DIR

Requirements:
    Qdrant and the llama.cpp embedding server must be running.

Usage (run from the server_qdrant folder):
    # Preview the topics of one code, writes nothing (start here)
    python -m cli.extract_topics --codes hodv --dry-run

    # Extract and save topics for one or more codes
    python -m cli.extract_topics --codes hodv abc

    # Use titles and genres only, ignore details
    python -m cli.extract_topics --codes hodv --no-details --dry-run

    # Force 8 topics instead of picking the number by size
    python -m cli.extract_topics --codes hodv --topics 8

    # Also include small codes (at least 15 videos)
    python -m cli.extract_topics --codes abc --min-docs 15

    # Label videos without topics and recount topic sizes (no refit)
    python -m cli.extract_topics --codes hodv --assign-only

    # Process every code that is not finished yet (safe to stop and rerun)
    python -m cli.extract_topics --all

    # Redo codes that were already saved
    python -m cli.extract_topics --codes hodv --overwrite
    python -m cli.extract_topics --all --overwrite

Notes:
    - Finished codes are skipped unless --overwrite is given. A dry run
      writes nothing, so it never skips.
    - Overwriting replaces that code's topics and may renumber the topic_ids.
    - --assign-only uses the same details setting as the saved model, and
      does not change keywords, representatives or run settings.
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
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="use titles and genres only (default: also use details); "
        "ignored with --assign-only",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="redo codes that are already saved (default: skip them); "
        "not allowed with --assign-only",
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
        help="label videos that have no topics and recount sizes, using the saved model",
    )
    args = parser.parse_args()
    if args.overwrite and args.assign_only:
        parser.error("--overwrite cannot be used with --assign-only")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )

    logger.info("Arguments: %s", vars(args))

    client = get_qdrant_client()
    extractor = TopicExtractor(client, LlamaCppEncoder())
    codes = args.codes or [h["value"] for h in FacetService(client).get_code_facets()]
    # Dry runs write nothing and assign-only needs finished codes: never skip those
    if not (args.overwrite or args.dry_run or args.assign_only):
        total = len(codes)
        codes = [c for c in codes if not extractor.is_done(c)]
        logger.info(
            "Skipping %d finished codes (use --overwrite to redo), %d remaining",
            total - len(codes),
            len(codes),
        )
    if not args.dry_run:
        extractor.ensure_schema()
    failed = []
    for n, code in enumerate(codes, 1):
        logger.info("(%d/%d) code=%s", n, len(codes), code)
        try:
            if args.assign_only:
                extractor.assign_new(code)
            else:
                extractor.extract(
                    code,
                    args.topics,
                    args.min_docs,
                    args.dry_run,
                    use_details=not args.no_details,
                )
        except Exception:
            logger.exception("[%s] failed", code)
            failed.append(code)
    logger.info("Done. failed=%d %s", len(failed), failed[:20])


if __name__ == "__main__":
    main()
