"""
Qdrant Search Engine for JAV Video Metadata.
Performs hybrid searches and saves results/charts to OUTPUT_DIR.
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
from jet.adapters.llama_cpp.config import EMBED_MODEL, EMBED_QUERY_PREFIX
from jet.adapters.llama_cpp.embed_utils import embed as jet_embed
from jet.db.qdrant.config import QDRANT_URL

console = Console()
OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

COLLECTION_NAME = "jav_videos"
DENSE_VECTOR_NAME = "semantic"
SPARSE_VECTOR_NAME = "keyword_sparse"


class JAVSearchEngine:
    """Reusable search logic for JAV videos in Qdrant."""

    def __init__(self, url: str = QDRANT_URL, api_key: str = None):
        self.client = QdrantClient(
            url=url, api_key=api_key, timeout=30, prefer_grpc=False
        )

    def _embed_query(self, query: str) -> List[float]:
        """Embed a single query string."""
        console.print(f"[dim]Embedding query: '{query}'[/dim]")
        if EMBED_QUERY_PREFIX:
            query = f"{EMBED_QUERY_PREFIX}{query}"

        # Call jet_embed with a list containing the single query to ensure batch format
        result_batch = jet_embed(text=[query], model=EMBED_MODEL, return_format="list")

        if not result_batch:
            raise ValueError("Embedding function returned empty result")

        result = result_batch[0]

        # Ensure it is a standard Python list of floats
        if hasattr(result, "tolist"):
            result = result.tolist()
        elif isinstance(result, list):
            result = [float(x) for x in result]
        else:
            console.print(
                f"[red]Unexpected embedding result type: {type(result)}. Value: {result}[/red]"
            )
            raise TypeError(f"Expected list or array, got {type(result)}")

        if not result:
            raise ValueError("Embedding vector is empty")

        return result

    def search_hybrid(
        self, query: str, limit: int = 10, codes: Optional[List[str]] = None
    ) -> List[Dict]:
        """
        Perform hybrid search combining semantic (dense) and keyword (sparse) results.
        If codes are provided, they are used as a filter.
        """
        dense_vector = self._embed_query(query)

        # Build filter if codes are provided
        search_filter = None
        if codes:
            # Normalize codes to lowercase for matching payload
            normalized_codes = [c.lower() for c in codes]
            console.print(f"[dim]Filtering by codes: {normalized_codes}[/dim]")
            search_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchAny(any=normalized_codes)
                    )
                ]
            )

        dense_prefetch = models.Prefetch(
            query=dense_vector,
            using=DENSE_VECTOR_NAME,
            limit=limit * 2,
            filter=search_filter,  # Apply filter to dense prefetch
        )

        sparse_prefetch = models.Prefetch(
            query=models.Document(text=query, model="Qdrant/bm25"),
            using=SPARSE_VECTOR_NAME,
            limit=limit * 2,
            filter=search_filter,  # Apply filter to sparse prefetch
        )

        console.print(
            f"[dim]Executing hybrid search on collection: {COLLECTION_NAME}[/dim]"
        )

        results = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[dense_prefetch, sparse_prefetch],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )

        processed_results = []
        for point in results.points:
            payload = point.payload.copy() if point.payload else {}
            payload["_score"] = point.score
            payload["_id"] = str(point.id)
            processed_results.append(payload)

        return processed_results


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


def main():
    parser = argparse.ArgumentParser(description="Search JAV videos in Qdrant")
    parser.add_argument(
        "-q",
        "--queries",
        nargs="+",
        default=[],
        help="List of text search queries",
    )
    parser.add_argument(
        "-c",
        "--codes",
        nargs="+",
        default=[],
        help="List of codes to filter the search results",
    )
    parser.add_argument(
        "-l",
        "--limit",
        type=int,
        default=10,
        help="Number of results per query",
    )
    args = parser.parse_args()

    # If no queries or codes provided, use defaults for queries
    if not args.queries and not args.codes:
        args.queries = ["wife cuckold", "mother son"]

    engine = JAVSearchEngine()
    all_results = {}

    total_tasks = len(args.queries)
    console.print(
        f"[bold blue]Starting search for {total_tasks} queries...[/bold blue]"
    )
    if args.codes:
        console.print(
            f"[bold cyan]Filtering results by codes: {args.codes}[/bold cyan]"
        )

    # Process Text Queries with optional Code Filter
    for query in args.queries:
        task_name = f"query:{query}"
        if args.codes:
            task_name += f"_filtered_by_{len(args.codes)}_codes"

        console.print(f"\n[bold]Searching for query: '{query}'[/bold]")
        try:
            results = engine.search_hybrid(
                query, limit=args.limit, codes=args.codes if args.codes else None
            )
            all_results[task_name] = results

            if results:
                display_results_table(query, results)
            else:
                console.print("[yellow]No results found.[/yellow]")

            save_results_to_json(
                f"results_{task_name.replace(':', '_').replace(' ', '_')}.json", results
            )

        except Exception as e:
            console.print(f"[red]Error searching for query '{query}': {e}[/red]")
            import traceback

            traceback.print_exc()
            all_results[task_name] = []

    input_config = {
        "queries": args.queries,
        "filter_codes": args.codes,
        "limit": args.limit,
        "collection": COLLECTION_NAME,
    }
    save_results_to_json("input_config.json", input_config)

    # Summary counts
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
