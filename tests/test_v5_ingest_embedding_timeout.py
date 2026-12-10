from types import SimpleNamespace

import pytest

from app.rag import pg_store, retriever as rag


def test_upload_embedding_timeout_preserves_the_old_index_without_opening_a_transaction(monkeypatch):
    index = rag.DocumentRetriever.__new__(rag.DocumentRetriever)
    index.embedding = rag.OllamaEmbeddings()
    index.splitter = SimpleNamespace(split_text=lambda text: text.splitlines())
    old = [{"vector_id": "policy.txt_0", "content": "Published policy", "hash": "old"}]
    attempts = []
    monkeypatch.setattr(pg_store, "document_vector_rows", lambda **_: old)

    def timeout(request, timeout=None):
        attempts.append(request)
        raise TimeoutError("embedding request exceeded its deadline")

    def no_transaction():
        pytest.fail("the existing version must remain in place after embedding fails")

    monkeypatch.setattr(rag.urllib.request, "urlopen", timeout)
    monkeypatch.setattr(index, "_open_vector_mirror", no_transaction)

    with pytest.raises(rag.EmbeddingUnavailableError) as exc:
        index.add_document("policy.txt", "New policy\nAnother passage")

    assert exc.value.reason == rag.REASON_TIMEOUT
    assert len(attempts) == 1
    assert old == [{"vector_id": "policy.txt_0", "content": "Published policy", "hash": "old"}]

    with pytest.raises(rag.EmbeddingUnavailableError) as exc:
        index.add_document("policy.txt", "New policy\nAnother passage")
    assert exc.value.reason == rag.REASON_COOLDOWN
    assert len(attempts) == 1
