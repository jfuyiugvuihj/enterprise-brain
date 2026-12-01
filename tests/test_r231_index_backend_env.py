"""The deployed index accepts PGVector and rejects stale engine settings."""

import pytest

from app.rag import indexing


def test_the_environment_spelling_is_the_switch_itself():
    assert indexing.INDEX_BACKEND_ENV == "INDEX_BACKEND"


def test_pgvector_is_the_only_shipped_engine(monkeypatch):
    monkeypatch.delenv("INDEX_BACKEND", raising=False)

    assert indexing.INDEX_BACKENDS == {"pgvector"}
    assert indexing.INDEX_BACKEND_DEFAULT == "pgvector"
    assert indexing.read_backend() == "pgvector"
    assert indexing.pgvector_reads_enabled()
    assert indexing.pgvector_writes_are_primary()


@pytest.mark.parametrize("raw", ["pgvector", "PGVECTOR", " pgvector ", "\tPgVector\n", "", " ", "\t"])
def test_supported_and_blank_values_keep_the_shipped_engine(monkeypatch, raw):
    monkeypatch.setenv("INDEX_BACKEND", raw)

    assert indexing.read_backend() == "pgvector"
    assert indexing.pgvector_reads_enabled()
    assert indexing.pgvector_writes_are_primary()


@pytest.mark.parametrize("raw", [
    "chroma", "CHROMA", " Chroma ", "pg_vetcor", "postgres", "pgvector2", "vector",
    "1", "true", "bogus", "0", "pgvector,chroma", "pgvector;chroma",
])
def test_an_unregistered_backend_is_refused_with_migration_guidance(monkeypatch, raw):
    monkeypatch.setenv("INDEX_BACKEND", raw)

    for resolve in (indexing.read_backend, indexing.pgvector_reads_enabled, indexing.pgvector_writes_are_primary):
        with pytest.raises(ValueError) as exc:
            resolve()
        assert f"INDEX_BACKEND={raw.strip().lower()!r}" in str(exc.value)
        assert "请配置 pgvector" in str(exc.value)


def test_a_stale_value_is_rejected_and_correcting_it_takes_effect_at_call_time(monkeypatch):
    monkeypatch.setenv("INDEX_BACKEND", "pgvector")
    assert indexing.read_backend() == "pgvector"

    monkeypatch.setenv("INDEX_BACKEND", "chroma")
    with pytest.raises(ValueError, match="请配置 pgvector"):
        indexing.read_backend()

    monkeypatch.setenv("INDEX_BACKEND", "pgvector")
    assert indexing.read_backend() == "pgvector"
