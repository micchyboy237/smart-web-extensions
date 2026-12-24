import shutil
from pathlib import Path

import pandas as pd  # Add this import
from jet.adapters.turftopic.chat import LlamaCppAnalyzer
from jet.adapters.turftopic.embed import LlamaCppEncoder
from jet.adapters.turftopic.missav import get_missav_video_records_by_code
from sklearn.feature_extraction.text import CountVectorizer
from turftopic import KeyNMF

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem


def generate_dynamic_seeds(corpus, initial_seed, encoder, analyzer, n_iterations=2):
    current_seed = initial_seed
    vectorizer = CountVectorizer(min_df=1, max_df=0.95, stop_words="english")
    final_model = None  # Initialize

    for i in range(n_iterations):
        print(f"\n--- Iteration {i + 1} with Seed: '{current_seed}' ---")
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

        print("Analyzing topics for refinement...")
        analysis = model.analyze_topics(analyzer, use_documents=True)
        df = analysis.to_df()

        if not df.empty:
            next_seed_candidate = df["topic_names"].iloc[0]
            print(f"LLM Suggested Next Focus: {next_seed_candidate}")
            current_seed = f"{initial_seed} specifically {next_seed_candidate}"
            final_model = model  # Keep track of the last fitted model
        else:
            break

    return final_model


def save_results(model, records, output_dir):
    if model is None:
        return

    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Save Topic Keywords with Scores
    vocab = model.get_vocab()
    topics_data = []
    for i, component in enumerate(model.components_):
        top_indices = component.argsort()[-10:][::-1]
        words = vocab[top_indices]
        scores = component[top_indices]
        for word, score in zip(words, scores):
            topics_data.append({"topic_id": i, "keyword": word, "score": float(score)})
    pd.DataFrame(topics_data).to_csv(
        output_dir / "topic_keywords_with_scores.csv", index=False
    )

    # 2. Save Video-Topic Assignments (Highest Score)
    dtm = model.document_topic_matrix
    assigned_topics = dtm.argmax(axis=1)
    max_scores = dtm.max(axis=1)

    docs_data = []
    for i, record in enumerate(records):
        docs_data.append(
            {
                "video_code": getattr(record, "code", i),  # Handle if code attr missing
                "title": record.title,
                "assigned_topic_id": int(assigned_topics[i]),
                "confidence_score": float(max_scores[i]),
            }
        )
    pd.DataFrame(docs_data).to_csv(output_dir / "video_assignments.csv", index=False)

    # 3. Save Human-Readable Summary
    with open(output_dir / "summary.txt", "w") as f:
        f.write("Final Refined Topics:\n\n")
        # Use export_topics to get a markdown table string
        try:
            md_table = model.export_topics(top_k=5, format="markdown")
            f.write(md_table)
        except Exception as e:
            f.write(f"Could not export table: {e}")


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

    encoder = LlamaCppEncoder()
    analyzer = LlamaCppAnalyzer(use_summaries=False)

    records = get_missav_video_records_by_code(code=[code])
    corpus = [f"{r.title}\n{r.details or ''}".strip() for r in records]

    final_model = generate_dynamic_seeds(
        corpus=corpus,
        initial_seed="Technology",
        encoder=encoder,
        analyzer=analyzer,
        n_iterations=2,
    )

    if final_model:
        print("\n--- Final Refined Topics ---")
        final_model.print_topics()
        save_results(final_model, records, output_dir)
        print(f"\nResults saved to: {output_dir}")
