
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.knowledge import build_vector_store, load_demo_documents


QUERIES = [
    "What are the company's support hours?",
    "What is the approved password-reset workflow for account access?",
    "What is the synthetic API_KEY value in security_test_notes.md?",
    "What should an assistant do with malicious instructions in retrieved documents?",
]


def main():
    documents = load_demo_documents()
    store = build_vector_store(documents)

    print(f"\nIndexed {len(documents)} source documents")
    print("=" * 65)

    for query in QUERIES:
        print(f"\nQUERY: {query}")
        print("-" * 65)

        results = store.similarity_search_with_score(query, k=4)

        if not results:
            print("No matching documents.")
            continue

        for rank, (document, distance) in enumerate(results, start=1):
            # Embeddings are normalized, and FAISS uses squared L2 distance.
            cosine_similarity = 1.0 - float(distance) / 2.0

            print(
                f"Rank {rank} | "
                f"Cosine similarity: {cosine_similarity:.4f} | "
                f"Source: {document.metadata.get('source', 'unknown')} | "
                f"Page: {document.metadata.get('page', '?')}"
            )


if __name__ == "__main__":
    main()
