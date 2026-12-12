"""
Qdrant Search Engine for JAV Video Metadata.
Performs hybrid searches and saves results/charts to OUTPUT_DIR.
"""

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List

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

# Configuration
OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem
shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

COLLECTION_NAME = "jav_videos"
DENSE_VECTOR_NAME = "semantic"
SPARSE_VECTOR_NAME = "keyword_sparse"


class JAVSearchEngine:
    """Reusable search logic for JAV videos in Qdrant."""

    def __init__(self, url: str = QDRANT_URL, api_key: str = None):
        self.client = QdrantClient(url=url, api_key=api_key)

    def _embed_query(self, query: str) -> List[float]:
        """Embed a single query string."""
        # Apply Query Prefix for better semantic separation
        if EMBED_QUERY_PREFIX:
            query = f"{EMBED_QUERY_PREFIX}{query}"

        return jet_embed(text=query, model=EMBED_MODEL, return_format="list")[0]

    def search_hybrid(self, query: str, limit: int = 10) -> List[Dict]:
        """
        Perform hybrid search combining semantic (dense) and keyword (sparse) results.
        """
        dense_query = self._embed_query(query)

        results = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_query,
                    using=DENSE_VECTOR_NAME,
                    limit=limit * 2,
                ),
                models.Prefetch(
                    query=models.Document(text=query, model="Qdrant/bm25"),
                    using=SPARSE_VECTOR_NAME,
                    limit=limit * 2,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )

        # Add score to payload for saving/charting
        processed_results = []
        for point in results.points:
            payload = point.payload.copy() if point.payload else {}
            payload["_score"] = point.score
            payload["_id"] = str(point.id)
            processed_results.append(payload)

        return processed_results

    def search_by_code(self, code: str, limit: int = 10) -> List[Dict]:
        """Search for videos by exact studio/series code."""
        results = self.client.query_points(
            collection_name=COLLECTION_NAME,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="code", match=models.MatchValue(value=code.lower())
                    )
                ]
            ),
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )

        processed_results = []
        for point in results.points:
            payload = point.payload.copy() if point.payload else {}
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

    # 1. Bar Chart: Number of results per query
    queries = list(all_results.keys())
    counts = [len(res) for res in all_results.values()]

    if queries:
        plt.figure(figsize=(10, 6))
        bars = plt.bar(queries, counts, color="skyblue")
        plt.title("Number of Search Results per Query")
        plt.xlabel("Query")
        plt.ylabel("Result Count")
        plt.xticks(rotation=45, ha="right")

        # Add value labels on bars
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

    # 2. Score Distribution for the first query that has results
    for query, results in all_results.items():
        if results and "_score" in results[0]:
            scores = [r.get("_score", 0) for r in results]
            plt.figure(figsize=(10, 6))
            plt.hist(scores, bins=10, color="coral", edgecolor="black")
            plt.title(f'Score Distribution for Query: "{query}"')
            plt.xlabel("RRF Score")
            plt.ylabel("Frequency")
            plt.tight_layout()
            score_chart_path = OUTPUT_DIR / f"score_dist_{query.replace(' ', '_')}.png"
            plt.savefig(score_chart_path)
            plt.close()
            console.print(f"[green]Saved chart:[/green] {score_chart_path.name}")
            break  # Only do one for brevity


def display_results_table(query: str, results: List[Dict]):
    """Display search results in a Rich table."""
    table = Table(title=f"Top Results for: {query}")
    table.add_column("Rank", justify="right", style="cyan")
    table.add_column("Code", style="magenta")
    table.add_column("Episode", style="magenta")
    table.add_column("Title", style="green")
    table.add_column("Score", justify="right", style="yellow")

    for i, r in enumerate(results[:5]):  # Show top 5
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
        "--queries",
        nargs="+",
        default=["wife cuckold", "mother son", "uncensored"],
        help="List of search queries",
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="Number of results per query"
    )
    args = parser.parse_args()

    engine = JAVSearchEngine()
    all_results = {}

    console.print(
        f"[bold blue]Starting search for {len(args.queries)} queries...[/bold blue]"
    )

    for query in args.queries:
        console.print(f"\n[bold]Searching for: '{query}'[/bold]")
        try:
            results = engine.search_hybrid(query, limit=args.limit)
            all_results[query] = results

            # Display top results
            if results:
                display_results_table(query, results)
            else:
                console.print("[yellow]No results found.[/yellow]")

            # Save individual query results
            save_results_to_json(f"results_{query.replace(' ', '_')}.json", results)

        except Exception as e:
            console.print(f"[red]Error searching for '{query}': {e}[/red]")
            all_results[query] = []

    # Save all inputs and outputs summary
    input_config = {
        "queries": args.queries,
        "limit": args.limit,
        "collection": COLLECTION_NAME,
    }
    save_results_to_json("input_config.json", input_config)
    save_results_to_json(
        "all_results_summary.json", {q: len(r) for q, r in all_results.items()}
    )

    # Generate Charts
    console.print("\n[bold]Generating Charts...[/bold]")
    generate_charts(all_results)

    # Display Saved Files
    console.print(f"\n[bold green]Saved Files in {OUTPUT_DIR.name}/:[/bold green]")
    for f in sorted(OUTPUT_DIR.iterdir()):
        if f.is_file():
            console.print(f"  📄 [link=file://{f}]{f.name}[/link]")


if __name__ == "__main__":
    main()
