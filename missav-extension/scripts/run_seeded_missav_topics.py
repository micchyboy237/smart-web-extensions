import shutil
from pathlib import Path

from jet.adapters.turftopic.chat import LlamaCppAnalyzer
from jet.adapters.turftopic.embed import LlamaCppEncoder
from jet.adapters.turftopic.missav import get_missav_video_records_by_code
from sklearn.feature_extraction.text import CountVectorizer
from turftopic import KeyNMF

OUTPUT_DIR = Path(__file__).parent / "generated" / Path(__file__).stem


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
    vectorizer = CountVectorizer(min_df=1, max_df=0.95, stop_words="english")

    records = get_missav_video_records_by_code(code=[code])
    corpus = [f"{r.title}\n{r.details or ''}".strip() for r in records]

    # Seed phrase for a specific research question
    seed_phrase = "mother son"

    model = KeyNMF(
        n_components=8,
        top_n=10,
        encoder=encoder,
        vectorizer=vectorizer,
        seed_phrase=seed_phrase,
        seed_exponent=2.5,  # Moderate exponent
        random_state=42,
    )

    print(f"Fitting Seeded KeyNMF for: '{seed_phrase}'...")
    document_topic_matrix = model.fit_transform(corpus)

    print("\nInitial Keyword-Based Topics:")
    model.print_topics(top_k=5)

    print("\nAnalyzing and Naming Topics with Local LLM...")
    analyzer = LlamaCppAnalyzer(use_summaries=False)
    analysis = model.analyze_topics(analyzer, use_documents=True)

    print("\nNamed Topics:")
    print(analysis.to_df())

    print("\nRepresentative Documents for Top Named Topic:")
    if analysis.topic_names:
        # Find the original topic ID corresponding to the first named topic
        # Note: analyze_topics updates model.topic_names_ in place
        model.print_representative_documents(0, corpus, document_topic_matrix, top_k=3)
