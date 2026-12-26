import pytest

from app.common import model_policy
from app.common.model_import import import_name, check_name, check_size


@pytest.mark.parametrize("name", ["../file", "https://host/a", "auto", "My Model", "a:b", "a/b", "cloud-v1"])
def test_import_rejects_paths_remote_and_reserved_names(name):
    with pytest.raises(ValueError):
        import_name(name)


def test_import_does_not_replace_hidden_tags_or_a_retired_enabled_model():
    name = import_name("office-14b")
    assert name == "office-14b:latest"
    for existing in ["office-14b", "Office-14B:latest", "registry.ollama.ai/library/office-14b:latest"]:
        with pytest.raises(model_policy.PolicyConflict):
            check_name(name, [existing])
    check_name(name, ["office-14b:other"])


def test_import_rechecks_effective_limit():
    check_size(1_000_000_000, 1)
    with pytest.raises(ValueError):
        check_size(1_000_000_001, 1)


def test_first_import_requires_explicit_enable(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LOCAL_MODEL_NAME", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    model_policy.preserve_selection({})
    first = {"new:latest": 3_000_000_000}
    assert model_policy.catalog(first, admin=False)["models"] == []
    assert model_policy.catalog(first, admin=True)["models"][0]["name"] == "new:latest"


def test_import_preserves_implicit_default_even_when_listing_order_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("LOCAL_MODEL_NAME", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    model_policy.preserve_selection({"old:latest": 3_000_000_000})
    models = {"new:latest": 1_000_000_000, "old:latest": 3_000_000_000}
    assert model_policy.catalog(models, admin=False)["policy"]["enabled"] == ["old:latest"]
