"""
Qdrant Search Engine for JAV Video Metadata (Weighted Split-Vector).
=============================================
Performs hybrid, dense, or sparse searches with granular weight control for
Title/Details (Dense) and Title/Details (Sparse).

Usage Examples:
---------------
1. Basic Weighted Hybrid Search (Default):
   python run_missav_qdrant_search.py -q "wife cuckold" "mother son" -l 5

2. Test on Test Collection:
   python run_missav_qdrant_search.py -col jav_videos_test -q "mature woman"

3. High Precision Title Search (Hybrid):
   python run_missav_qdrant_search.py -q "JUC-520" --title-weight 10 --details-weight 1 --title-sparse-weight 10 --details-sparse-weight 1

4. Broad Context Search (Hybrid):
   python run_missav_qdrant_search.py -q "hot spring story" --title-weight 1 --details-weight 5 --title-sparse-weight 1 --details-sparse-weight 5

5. Dense Vector Search Only (Uses Title Vector):
   python run_missav_qdrant_search.py -q "amateur" --mode dense

6. Sparse Keyword Search Only (Weighted Title/Details Keywords):
   python run_missav_qdrant_search.py -q "slim" --mode sparse --title-sparse-weight 5 --details-sparse-weight 1

7. Filter by Specific Studios (Include):
   python run_missav_qdrant_search.py -q "amateur" -ic siro heyzo

8. Facet Analysis:
   python run_missav_qdrant_search.py --facet-keys genres code --facet-limit 10

Arguments:
----------
-q, --queries               List of text search queries.
-l, --limit                 Number of results per query (default: 10).
-m, --mode                  Search mode: 'hybrid' (default), 'dense', or 'sparse'.
-col, --collection          Collection name (default: jav_videos_v2).
-ic, --include-codes        Only search within these studio codes.
-ec, --exclude-codes        Exclude these studio codes from search/facets.
--title-weight              Weight for title DENSE vector (default: 3.0).
--details-weight            Weight for details DENSE vector (default: 1.0).
--title-sparse-weight       Weight for title SPARSE vector (default: 3.0).
--details-sparse-weight     Weight for details SPARSE vector (default: 1.0).
--payload-fields            Specific payload fields to retrieve.
--facet-keys                Payload keys to analyze facets for.
--facet-limit               Max number of facet values to return (default: 10).
--facet-exact               Use exact counting for facets.
"""

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib.pyplot as plt
from rich.console import Console
from rich.table import Table

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models
except ImportError:
    raise ImportError("Please install required packages: pip install qdrant-client")
from jet.adapters.llama_cpp.config import EMBED_MODEL_LG, EMBED_QUERY_PREFIX
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL

console = Console()
OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Default Configuration
DEFAULT_COLLECTION = "jav_videos_v2"
TITLE_VECTOR_NAME = "title_vector"
DETAILS_VECTOR_NAME = "details_vector"
TITLE_SPARSE_NAME = "title_sparse"
DETAILS_SPARSE_NAME = "details_sparse"


class JAVSearchEngine:
    """Reusable search logic for JAV videos in Qdrant."""

    def __init__(
        self,
        url: str = QDRANT_URL,
        api_key: str = None,
        collection_name: str = DEFAULT_COLLECTION,
    ):
        self.client = QdrantClient(
            url=url, api_key=api_key, timeout=30, prefer_grpc=False
        )
        self.collection_name = collection_name

    def _embed_query(self, query: str) -> List[float]:
        """Embed a single query string."""
        console.print(f"[dim]Embedding query: '{query}'[/dim]")
        if EMBED_QUERY_PREFIX:
            query = f"{EMBED_QUERY_PREFIX}{query}"

        result_batch = jet_embed(
            text=[query], model=EMBED_MODEL_LG, return_format="list"
        )

        if not result_batch:
            raise ValueError("Embedding function returned empty result")

        result = result_batch[0]

        if hasattr(result, "tolist"):
            result = result.tolist()
        elif isinstance(result, list):
            result = [float(x) for x in result]
        else:
            raise TypeError(f"Expected list or array, got {type(result)}")

        if not result:
            raise ValueError("Embedding vector is empty")

        return result

    def search(
        self,
        query: str,
        limit: int = 10,
        mode: str = "hybrid",
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        payload_fields: Optional[List[str]] = None,
        title_weight: float = 3.0,
        details_weight: float = 1.0,
        title_sparse_weight: float = 3.0,
        details_sparse_weight: float = 1.0,
    ) -> List[Dict]:
        """
        Perform search based on the specified mode with granular weights.
        """
        # Build filter conditions
        must_conditions = []
        must_not_conditions = []

        if include_codes:
            normalized_include = [c.lower() for c in include_codes]
            console.print(f"[dim]Filtering INCLUDE codes: {normalized_include}[/dim]")
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_include)
                )
            )

        if exclude_codes:
            normalized_exclude = [c.lower() for c in exclude_codes]
            console.print(f"[dim]Filtering EXCLUDE codes: {normalized_exclude}[/dim]")
            must_not_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_exclude)
                )
            )

        search_filter = None
        if must_conditions or must_not_conditions:
            search_filter = models.Filter(
                must=must_conditions if must_conditions else None,
                must_not=must_not_conditions if must_not_conditions else None,
            )

        # Configure payload retrieval
        with_payload = True
        if payload_fields:
            with_payload = models.PayloadSelectorInclude(include=payload_fields)

        prefetches = []
        final_query = None

        # Embed query once
        dense_vec = self._embed_query(query)
        sparse_query = models.Document(text=query, model="Qdrant/bm25")

        if mode == "dense":
            # Use Title Vector for dense search
            prefetches.append(
                models.Prefetch(
                    query=dense_vec,
                    using=TITLE_VECTOR_NAME,
                    limit=limit,
                    filter=search_filter,
                )
            )
            final_query = dense_vec

        elif mode == "sparse":
            # Weighted Sparse Search (Title Keywords + Details Keywords)
            t_limit = max(10, int(limit * title_sparse_weight))
            d_limit = max(10, int(limit * details_sparse_weight))

            console.print(
                f"[dim]Sparse Weights -> Title: {title_sparse_weight} (Limit: {t_limit}), Details: {details_sparse_weight} (Limit: {d_limit})[/dim]"
            )

            prefetches.append(
                models.Prefetch(
                    query=sparse_query,
                    using=TITLE_SPARSE_NAME,
                    limit=t_limit,
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=sparse_query,
                    using=DETAILS_SPARSE_NAME,
                    limit=d_limit,
                    filter=search_filter,
                )
            )
            final_query = models.FusionQuery(fusion=models.Fusion.RRF)

        elif mode == "hybrid":
            # Full Weighted Hybrid Mode
            t_dense_limit = max(10, int(limit * title_weight))
            d_dense_limit = max(10, int(limit * details_weight))
            t_sparse_limit = max(10, int(limit * title_sparse_weight))
            d_sparse_limit = max(10, int(limit * details_sparse_weight))

            console.print(
                f"[dim]Weights -> Dense(T:{title_weight}/D:{details_weight}) | Sparse(T:{title_sparse_weight}/D:{details_sparse_weight})[/dim]"
            )

            # Dense Vectors
            prefetches.append(
                models.Prefetch(
                    query=dense_vec,
                    using=TITLE_VECTOR_NAME,
                    limit=t_dense_limit,
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=dense_vec,
                    using=DETAILS_VECTOR_NAME,
                    limit=d_dense_limit,
                    filter=search_filter,
                )
            )

            # Sparse Vectors
            prefetches.append(
                models.Prefetch(
                    query=sparse_query,
                    using=TITLE_SPARSE_NAME,
                    limit=t_sparse_limit,
                    filter=search_filter,
                )
            )
            prefetches.append(
                models.Prefetch(
                    query=sparse_query,
                    using=DETAILS_SPARSE_NAME,
                    limit=d_sparse_limit,
                    filter=search_filter,
                )
            )

            final_query = models.FusionQuery(fusion=models.Fusion.RRF)

        else:
            raise ValueError(
                f"Unknown search mode: {mode}. Use 'dense', 'sparse', or 'hybrid'."
            )

        console.print(
            f"[dim]Executing {mode.upper()} search on collection: {self.collection_name}[/dim]"
        )

        results = self.client.query_points(
            collection_name=self.collection_name,
            prefetch=prefetches if prefetches else None,
            query=final_query,
            using=None,
            query_filter=search_filter
            if mode not in ["hybrid", "dense", "sparse"]
            else None,
            limit=limit,
            with_payload=with_payload,
            with_vectors=False,
        )

        processed_results = []
        for point in results.points:
            payload = point.payload.copy() if point.payload else {}
            payload["_score"] = point.score
            payload["_id"] = str(point.id)
            processed_results.append(payload)

        return processed_results

    def get_facets(
        self,
        key: str,
        limit: int = 10,
        include_codes: Optional[List[str]] = None,
        exclude_codes: Optional[List[str]] = None,
        exact: bool = False,
    ) -> List[Dict]:
        """Retrieve facets for a specific payload key."""
        must_conditions = []
        must_not_conditions = []

        if include_codes:
            normalized_include = [c.lower() for c in include_codes]
            must_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_include)
                )
            )

        if exclude_codes:
            normalized_exclude = [c.lower() for c in exclude_codes]
            must_not_conditions.append(
                models.FieldCondition(
                    key="code", match=models.MatchAny(any=normalized_exclude)
                )
            )

        facet_filter = None
        if must_conditions or must_not_conditions:
            facet_filter = models.Filter(
                must=must_conditions if must_conditions else None,
                must_not=must_not_conditions if must_not_conditions else None,
            )

        response = self.client.facet(
            collection_name=self.collection_name,
            key=key,
            limit=limit,
            facet_filter=facet_filter,
            exact=exact,
        )

        return [{"value": hit.value, "count": hit.count} for hit in response.hits]


def save_results_to_json(filename: str, data: Any):
    """Save data to a JSON file in OUTPUT_DIR."""
    filepath = OUTPUT_DIR / filename
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    return filepath


def generate_charts(all_results: Dict[str, List[Dict]]):
    """Generate insightful charts from search results."""
    queries = list(all_results.keys())
    counts = [len(res) for res in all_results.values()]

    if queries:
        plt.figure(figsize=(10, 6))
        bars = plt.bar(queries, counts, color="skyblue")
        plt.title("Number of Search Results per Query")
        plt.xlabel("Query")
        plt.ylabel("Result Count")
        plt.xticks(rotation=45, ha="right")
        for bar in bars:
            height = bar.get_height()
            plt.text(
                bar.get_x() + bar.get_width() / 2.0,
                height,
                f"{int(height)}",
                ha="center",
                va="bottom",
            )
        plt.tight_layout()
        chart_path = OUTPUT_DIR / "result_counts.png"
        plt.savefig(chart_path)
        plt.close()
        console.print(f"[green]Saved chart:[/green] {chart_path.name}")

        for query, results in all_results.items():
            if results and "_score" in results[0]:
                scores = [r.get("_score", 0) for r in results]
                plt.figure(figsize=(10, 6))
                plt.hist(scores, bins=10, color="coral", edgecolor="black")
                plt.title(f'Score Distribution for Query: "{query}"')
                plt.xlabel("RRF Score")
                plt.ylabel("Frequency")
                plt.tight_layout()
                score_chart_path = (
                    OUTPUT_DIR
                    / f"score_dist_{query.replace(' ', '_').replace(':', '_')}.png"
                )
                plt.savefig(score_chart_path)
                plt.close()
                console.print(f"[green]Saved chart:[/green] {score_chart_path.name}")
                break


def display_results_table(query: str, results: List[Dict]):
    """Display search results in a Rich table."""
    table = Table(title=f"Top Results for: {query}")
    table.add_column("Rank", justify="right", style="cyan")
    table.add_column("Code", style="magenta")
    table.add_column("Episode", style="magenta")
    table.add_column("Title", style="green")
    table.add_column("Score", justify="right", style="yellow")

    for i, r in enumerate(results[:5]):
        table.add_row(
            str(i + 1),
            r.get("code", "N/A"),
            r.get("episode", "N/A"),
            r.get("title", "N/A")[:50] + "...",
            f"{r.get('_score', 0):.4f}",
        )
    console.print(table)


def display_facets_table(key: str, facets: List[Dict]):
    """Display facet results in a Rich table."""
    table = Table(title=f"Top Facets for '{key}'")
    table.add_column("Value", style="cyan")
    table.add_column("Count", justify="right", style="green")

    for item in facets:
        table.add_row(str(item["value"]), str(item["count"]))

    console.print(table)


def main():
    parser = argparse.ArgumentParser(description="Search JAV videos in Qdrant")

    # Search Arguments
    parser.add_argument(
        "-q", "--queries", nargs="+", default=[], help="List of text search queries"
    )
    parser.add_argument(
        "-l", "--limit", type=int, default=10, help="Number of results per query"
    )
    parser.add_argument(
        "-m",
        "--mode",
        type=str,
        default="hybrid",
        choices=["dense", "sparse", "hybrid"],
        help="Search mode",
    )
    parser.add_argument(
        "-col",
        "--collection",
        type=str,
        default=DEFAULT_COLLECTION,
        help="Collection name to search",
    )

    # Filtering Arguments
    parser.add_argument(
        "-ic",
        "--include-codes",
        nargs="+",
        default=[],
        help="Only search within these codes",
    )
    parser.add_argument(
        "-ec",
        "--exclude-codes",
        nargs="+",
        default=[],
        help="Exclude these codes from search",
    )

    # Weight Arguments
    parser.add_argument(
        "--title-weight",
        type=float,
        default=3.0,
        help="Weight for title DENSE vector",
    )
    parser.add_argument(
        "--details-weight",
        type=float,
        default=1.0,
        help="Weight for details DENSE vector",
    )
    parser.add_argument(
        "--title-sparse-weight",
        type=float,
        default=3.0,
        help="Weight for title SPARSE vector",
    )
    parser.add_argument(
        "--details-sparse-weight",
        type=float,
        default=1.0,
        help="Weight for details SPARSE vector",
    )

    # Payload Arguments
    parser.add_argument(
        "-pf",
        "--payload-fields",
        nargs="+",
        default=None,
        help="Specific payload fields to retrieve",
    )

    # Facet Analysis Arguments
    parser.add_argument(
        "-fk",
        "--facet-keys",
        nargs="+",
        default=[],
        help="Payload keys to analyze facets for",
    )
    parser.add_argument(
        "-fl",
        "--facet-limit",
        type=int,
        default=10,
        help="Max number of facet values to return",
    )
    parser.add_argument(
        "-fe",
        "--facet-exact",
        action="store_true",
        help="Use exact counting for facets",
    )

    args = parser.parse_args()

    # Default queries if none provided and no facet-only mode
    if not args.queries and not args.facet_keys:
        args.queries = ["wife cuckold", "mother son"]

    engine = JAVSearchEngine(collection_name=args.collection)
    all_results = {}

    # --- Facet Analysis Phase ---
    if args.facet_keys:
        console.print("[bold blue]Starting Facet Analysis...[/bold blue]")
        for key in args.facet_keys:
            console.print(f"\n[bold]Analyzing facets for key: '{key}'[/bold]")
            try:
                facets = engine.get_facets(
                    key=key,
                    limit=args.facet_limit,
                    include_codes=args.include_codes if args.include_codes else None,
                    exclude_codes=args.exclude_codes if args.exclude_codes else None,
                    exact=args.facet_exact,
                )

                if facets:
                    display_facets_table(key, facets)
                    save_results_to_json(f"facets_{key}.json", facets)
                else:
                    console.print("[yellow]No facets found.[/yellow]")

            except Exception as e:
                console.print(f"[red]Error analyzing facets for '{key}': {e}[/red]")

    # --- Search Phase ---
    if args.queries:
        total_tasks = len(args.queries)
        console.print(
            f"\n[bold blue]Starting {args.mode.upper()} search for {total_tasks} queries...[/bold blue]"
        )

        filter_desc = []
        if args.include_codes:
            filter_desc.append(f"Include: {len(args.include_codes)} codes")
        if args.exclude_codes:
            filter_desc.append(f"Exclude: {len(args.exclude_codes)} codes")
        if filter_desc:
            console.print(f"[dim]Filters: {', '.join(filter_desc)}[/dim]")

        for query in args.queries:
            task_name = f"query:{query}"

            console.print(f"\n[bold]Searching for query: '{query}'[/bold]")
            try:
                results = engine.search(
                    query,
                    limit=args.limit,
                    mode=args.mode,
                    include_codes=args.include_codes if args.include_codes else None,
                    exclude_codes=args.exclude_codes if args.exclude_codes else None,
                    payload_fields=args.payload_fields,
                    title_weight=args.title_weight,
                    details_weight=args.details_weight,
                    title_sparse_weight=args.title_sparse_weight,
                    details_sparse_weight=args.details_sparse_weight,
                )
                all_results[task_name] = results

                if results:
                    display_results_table(query, results)
                else:
                    console.print("[yellow]No results found.[/yellow]")

                save_results_to_json(
                    f"results_{task_name.replace(':', '_').replace(' ', '_')}.json",
                    results,
                )

            except Exception as e:
                console.print(f"[red]Error searching for query '{query}': {e}[/red]")
                import traceback

                traceback.print_exc()
                all_results[task_name] = []

    # --- Summary & Charts ---
    input_config = {
        "queries": args.queries,
        "facet_keys": args.facet_keys,
        "include_codes": args.include_codes,
        "exclude_codes": args.exclude_codes,
        "limit": args.limit,
        "mode": args.mode,
        "collection": args.collection,
        "weights": {
            "title_dense": args.title_weight,
            "details_dense": args.details_weight,
            "title_sparse": args.title_sparse_weight,
            "details_sparse": args.details_sparse_weight,
        },
    }
    save_results_to_json("input_config.json", input_config)

    if all_results:
        summary = {}
        for k, v in all_results.items():
            summary[k] = len(v)
        save_results_to_json("all_results_summary.json", summary)

        console.print("\n[bold]Generating Charts...[/bold]")
        generate_charts(all_results)

    console.print(f"\n[bold green]Saved Files in {OUTPUT_DIR.name}/:[/bold green]")
    for f in sorted(OUTPUT_DIR.iterdir()):
        if f.is_file():
            console.print(f"  📄 [link=file://{f}]{f.name}[/link]")


if __name__ == "__main__":
    main()
