from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.integrations import knowledge


def test_incomplete_local_model_has_stable_retry_code(monkeypatch):
    choice = SimpleNamespace(delta=SimpleNamespace(content=""), finish_reason="length")
    chunk = SimpleNamespace(choices=[choice])
    monkeypatch.setattr(knowledge, "_client", lambda: SimpleNamespace(chat=lambda *a, **k: iter([chunk])))

    with pytest.raises(HTTPException) as exc:
        knowledge._complete([{"role": "user", "content": "test"}])

    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "model_cold_start"
    assert "重新试运行" in exc.value.detail["message"]


def test_timeout_does_not_release_a_partial_answer(monkeypatch):
    def chat(*args, **kwargs):
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="不完整的答复"))])
        raise TimeoutError
    monkeypatch.setattr(knowledge, "_client", lambda: SimpleNamespace(chat=chat))
    with pytest.raises(HTTPException) as exc:
        knowledge._complete([])
    assert exc.value.status_code == 503 and exc.value.detail["code"] == "model_cold_start"
    assert "不完整的答复" not in str(exc.value.detail)
