import shutil
from pathlib import Path

from jet.adapters.turftopic.chat import LlamaCppAnalyzer
from jet.adapters.turftopic.embed import LlamaCppEncoder
from jet.adapters.turftopic.examples.advanced.mock import CORPUS_LG
from jet.adapters.turftopic.missav import get_missav_video_records_by_code
from sklearn.feature_extraction.text import CountVectorizer
from turftopic import KeyNMF

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem


def generate_dynamic_seeds(corpus, initial_seed, encoder, analyzer, n_iterations=2):
    """
    Iteratively refines seeds using LLM analysis of topic ambiguity.
    """
    current_seed = initial_seed
    vectorizer = CountVectorizer(min_df=1, max_df=0.95, stop_words="english")

    for i in range(n_iterations):
        print(f"\n--- Iteration {i + 1} with Seed: '{current_seed}' ---")

        # 1. Fit Model with Current Seed
        model = KeyNMF(
            n_components=5,
            top_n=10,
            encoder=encoder,
            vectorizer=vectorizer,
            seed_phrase=current_seed,
            seed_exponent=2.0,
            random_state=42,
        )
        model.fit_transform(corpus)

        # 2. Analyze Topics with LLM to find ambiguities or sub-themes
        print("Analyzing topics for refinement...")
        analysis = model.analyze_topics(analyzer, use_documents=True)
        df = analysis.to_df()

        # 3. Generate New Seeds based on LLM descriptions
        # In a real scenario, you might prompt the LLM to suggest better seeds
        # Here we simulate by taking the most distinct topic name as the next seed
        if not df.empty:
            # Pick the topic with the most descriptive name as the next focus
            next_seed_candidate = df["topic_names"].iloc[0]
            print(f"LLM Suggested Next Focus: {next_seed_candidate}")

            # Refine seed to be more specific
            current_seed = f"{initial_seed} specifically {next_seed_candidate}"

            # Print current topics for comparison
            print("\nCurrent Topics:")
            model.print_topics(top_k=5)
        else:
            break

    return model


def parse_args():
    import argparse

    parser = argparse.ArgumentParser(
        description="Smart Hierarchical Topic Modeling Example"
    )
    parser.add_argument(
        "code",
        nargs="?",
        default="gigl",
        type=str,
        help="Code for fetching missav videos data",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    code = args.code

    output_dir = OUTPUT_DIR / code
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    encoder = LlamaCppEncoder()
    analyzer = LlamaCppAnalyzer(use_summaries=False)

    records = get_missav_video_records_by_code(code=[code])

    final_model = generate_dynamic_seeds(
        corpus=CORPUS_LG,
        initial_seed="Technology",
        encoder=encoder,
        analyzer=analyzer,
        n_iterations=2,
    )

    print("\n--- Final Refined Topics ---")
    final_model.print_topics()
