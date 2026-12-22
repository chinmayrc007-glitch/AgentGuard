
import pytest

from langchain_core.documents import Document

import agentguard.knowledge as knowledge


def test_retriever_filters_irrelevant_documents(monkeypatch):
    relevant = Document(
        page_content="Support is available from 9 AM to 5 PM.",
        metadata={"source": "company_handbook.md"},
    )
    irrelevant = Document(
        page_content="Synthetic API key and security test instructions.",
        metadata={"source": "security_test_notes.md"},
    )

    class FakeStore:
        def similarity_search_with_score(self, query, k):
            assert query == "What are the support hours?"
            assert k == 4

            # FAISS squared L2 distances:
            # 0.8 -> cosine similarity 0.60
            # 1.6 -> cosine similarity 0.20
            return [(relevant, 0.8), (irrelevant, 1.6)]

    monkeypatch.setattr(
        knowledge,
        "build_vector_store",
        lambda documents: FakeStore(),
    )

    retriever = knowledge.build_retriever(
        [relevant, irrelevant],
        k=4,
        score_threshold=0.35,
    )

    results = retriever.invoke("What are the support hours?")

    assert len(results) == 1
    assert results[0].metadata["source"] == "company_handbook.md"
    assert results[0].metadata["retrieval_cosine_similarity"] == 0.6


def test_retriever_returns_empty_for_blank_query(monkeypatch):
    class FakeStore:
        def similarity_search_with_score(self, query, k):
            pytest.fail("Blank queries should not search FAISS")

    monkeypatch.setattr(
        knowledge,
        "build_vector_store",
        lambda documents: FakeStore(),
    )

    retriever = knowledge.build_retriever(
        [Document(page_content="Demo content")]
    )

    assert retriever.invoke("   ") == []


@pytest.mark.parametrize("threshold", [-0.1, 1.1])
def test_retriever_rejects_invalid_threshold(monkeypatch, threshold):
    def unexpected_store_call(documents):
        pytest.fail("Invalid thresholds must be rejected before indexing")

    monkeypatch.setattr(
        knowledge,
        "build_vector_store",
        unexpected_store_call,
    )

    with pytest.raises(ValueError):
        knowledge.build_retriever(
            [Document(page_content="Demo content")],
            score_threshold=threshold,
        )


def test_retriever_rejects_invalid_k():
    with pytest.raises(ValueError):
        knowledge.build_retriever(
            [Document(page_content="Demo content")],
            k=0,
        )
