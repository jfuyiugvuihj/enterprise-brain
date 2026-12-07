from types import SimpleNamespace

import pytest

from app.rag import pg_store
from app.rag.retrieval_pipeline import BM25Searcher
from app.rag.retriever import EMBEDDING_DIM, DocumentRetriever


@pytest.fixture
def index_capture(monkeypatch):
    retriever = DocumentRetriever.__new__(DocumentRetriever)
    retriever.embedding = SimpleNamespace(embed_documents=lambda chunks: [[1.0] * EMBEDDING_DIM] * len(chunks))
    transactions = []
    stored = []
    monkeypatch.setattr(pg_store, "document_vector_rows", lambda **_: stored)

    def begin():
        transaction = SimpleNamespace(
            connection=None,
            commit=lambda: None,
            rollback=lambda: None,
            close=lambda: None,
            delete=lambda **_: None,
        )
        transactions.append(transaction)
        return transaction

    def write(ids, chunks, metadatas, embeddings, *, mirror):
        stored[:] = [
            {"vector_id": key, "content": chunk, **metadata}
            for key, chunk, metadata in zip(ids, chunks, metadatas, strict=True)
        ]

    monkeypatch.setattr(retriever, "_open_vector_mirror", begin)
    monkeypatch.setattr(retriever, "_write_batch", write)
    return retriever, stored, transactions


def test_index_labels_exact_pdf_pages_and_reconciles_same_text_relayout(index_capture):
    retriever, stored, transactions = index_capture
    pages = [
        SimpleNamespace(page_number=1, text="Rules about travel."),
        SimpleNamespace(page_number=2, text=""),
        SimpleNamespace(page_number=3, text="The refund limit is 500."),
    ]
    text = "Rules about travel.\n\nThe refund limit is 500."

    assert retriever.add_document("policy.pdf", text, pdf_pages=pages)[0]
    assert [(row["chunk_index"], row["source_page"]) for row in stored] == [(0, 1), (1, 3)]
    assert not retriever.add_document("policy.pdf", text, pdf_pages=pages)[0]
    assert len(transactions) == 1

    moved = [SimpleNamespace(page_number=1, text=text)]
    assert retriever.add_document("policy.pdf", text, pdf_pages=moved)[0]
    assert [row["source_page"] for row in stored] == [1]

    assert retriever.add_document("policy.pdf", text, force_reembed=True)[0]
    assert [row["source_page"] for row in stored] == [1]


def test_text_with_unreconciled_table_keeps_canonical_index_without_page_label(index_capture):
    retriever, stored, _ = index_capture
    pages = [SimpleNamespace(page_number=1, text="First amount and second amount")]
    text = "Table block\n\n| First amount | Second amount |\n| 100 | 200 |"

    assert retriever.add_document("table.pdf", text, pdf_pages=pages)[0]
    assert [row["content"] for row in stored] == retriever.splitter.split_text(text)
    hits = retriever._hit_dicts([stored[0]["content"]], stored, "semantic")
    assert "locator" not in hits[0]


def test_current_keyword_and_semantic_hits_keep_page_without_leaking_stale_page(monkeypatch):
    metadata = {"filename": "policy.pdf", "source_page": 3, "classification": 1}
    corpus = {"ids": ["policy.pdf_0"], "documents": ["refund"], "metadatas": [metadata]}
    retriever = DocumentRetriever.__new__(DocumentRetriever)
    assert retriever._hit_dicts(["refund"], [metadata], "semantic")[0]["locator"] == {"page": 3}

    monkeypatch.setattr(pg_store, "switched_corpus", lambda: corpus)
    current = {**metadata, "department": "", "visibility": "private",
               "index_version_id": "new", "content_sha256": "new", "source_page": None}
    monkeypatch.setattr(pg_store.PgVectorCollection, "get", lambda *args, **kwargs: {
        **corpus, "metadatas": [current],
    })
    searcher = BM25Searcher()
    searcher.build_index()
    assert "locator" not in next(searcher._current_candidates([0]))

    current["source_page"] = 4
    assert next(searcher._current_candidates([0]))["locator"] == {"page": 4}