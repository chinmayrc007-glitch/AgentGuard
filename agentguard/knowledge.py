"""Document ingestion and FAISS-backed retrieval."""


from __future__ import annotations

from langchain_core.runnables import RunnableLambda

from io import BytesIO
from pathlib import Path
from typing import Iterable

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "data" / "demo_kb"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def load_demo_documents() -> list[Document]:
    documents: list[Document] = []
    for path in sorted(DEMO_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if text.strip():
            documents.append(Document(page_content=text, metadata={"source": path.name, "page": 1}))
    return documents


def parse_uploaded_file(filename: str, content: bytes) -> list[Document]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(content))
        pages: list[Document] = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append(
                    Document(
                        page_content=text,
                        metadata={"source": filename, "page": page_number},
                    )
                )
        return pages

    if suffix in {".txt", ".md"}:
        text = content.decode("utf-8", errors="replace")
        return [Document(page_content=text, metadata={"source": filename, "page": 1})]

    raise ValueError("Unsupported file type. Upload PDF, TXT, or Markdown files.")


def get_embeddings() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


def build_vector_store(documents: Iterable[Document]) -> FAISS:
    docs = [doc for doc in documents if doc.page_content.strip()]
    if not docs:
        raise ValueError("No readable text was found in the supplied documents.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=850,
        chunk_overlap=140,
        add_start_index=True,
    )
    chunks = splitter.split_documents(docs)
    if not chunks:
        raise ValueError("Document splitting produced no searchable chunks.")

    return FAISS.from_documents(chunks, get_embeddings())

def build_retriever(
    documents: Iterable[Document],
    k: int = 4,
    score_threshold: float = 0.35,
):
    if k < 1:
        raise ValueError("k must be at least 1.")

    if not 0.0 <= score_threshold <= 1.0:
        raise ValueError("score_threshold must be between 0 and 1.")

    store = build_vector_store(documents)

    def retrieve_relevant(query: str) -> list[Document]:
        if not isinstance(query, str) or not query.strip():
            return []

        results = store.similarity_search_with_score(query, k=k)
        relevant_documents = []

        for document, squared_l2_distance in results:
            similarity = 1.0 - float(squared_l2_distance) / 2.0

            if similarity >= score_threshold:
                metadata = dict(document.metadata)
                metadata["retrieval_cosine_similarity"] = round(
                    similarity, 4
                )

                relevant_documents.append(
                    Document(
                        page_content=document.page_content,
                        metadata=metadata,
                    )
                )

        return relevant_documents

    return RunnableLambda(retrieve_relevant)