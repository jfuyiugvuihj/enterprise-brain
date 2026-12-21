"""Model policies must survive a process change and never expose a disallowed model."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.common import model_policy as mp


@pytest.fixture
def installed(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return {"small:1b": 900_000_000, "large:8b": 5_000_000_000, "off:2b": 1_500_000_000}


def edit(**changes):
    fields = dict(revision="", enabled=["small:1b", "large:8b"], default="large:8b",
                  fast="small:1b", deep="large:8b", max_gb=5)
    return mp.Policy(**(fields | changes))


def test_catalog_preserves_current_deployment_and_excludes_unapproved(installed, monkeypatch):
    monkeypatch.setenv("LOCAL_MODEL_NAME", "large:8b")
    assert mp.resolve_model("", False) == "large:8b"
    assert mp.configured_default() == ""
    visible = mp.catalog(installed, admin=False)
    assert [m["name"] for m in visible["models"]] == ["large:8b"]
    assert len(mp.catalog(installed, admin=True)["models"]) == 3


def test_saved_routes_survive_reload_and_model_removal(installed):
    saved = mp.save(edit(), installed)
    assert mp.configured_default() == "large:8b"
    assert mp.choose(saved, "auto", False, installed) == "small:1b"
    assert mp.choose(saved, "auto", True, installed) == "large:8b"
    assert mp.choose(saved, "small:1b", True, installed) == "small:1b"
    assert mp.choose(saved, "", False, installed) == "large:8b"
    with pytest.raises(ValueError):
        mp.choose(saved, "off:2b", True, installed)
    installed.pop("large:8b")
    with pytest.raises(ValueError):
        mp.choose(saved, "", False, installed)
    view = mp.catalog(installed, admin=False)
    assert view["policy"]["default"] == ""
    assert "large:8b" not in str(view) and "off:2b" not in str(view)
    mp.save(edit(revision=saved.revision, enabled=["small:1b"], deep="small:1b",
                 default="small:1b"), installed)
    with pytest.raises(ValueError):
        mp.validate_model("large:8b")


@pytest.mark.parametrize("invalid", [
    {"enabled": []}, {"default": "off:2b"}, {"enabled": ["small:1b", "large:8b", "http://not-local"]},
    {"max_gb": 4}, {"enabled": ["small:1b", "large:8b", "small:1b"]},
])
def test_reject_invalid_policy_without_changing_live_settings(installed, invalid):
    with pytest.raises(ValueError):
        mp.save(edit(**invalid), installed)
    assert mp.configured_default() == ""


def test_growth_over_limit_blocks_existing_route(installed):
    current = mp.save(edit(), installed)
    installed["large:8b"] += 1
    with pytest.raises(ValueError):
        mp.choose(current, "auto", True, installed)
    assert mp.catalog(installed, admin=False)["policy"]["enabled"] == ["small:1b"]


def test_two_editors_one_revision(installed):
    def save(default):
        try:
            return mp.save(edit(default=default), installed).default
        except mp.PolicyConflict:
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(save, ["small:1b", "large:8b"]))
    assert sorted(results) == sorted(["conflict", mp.configured_default()])


def test_preload_and_health_follow_the_saved_default(installed, monkeypatch):
    from app.common.model_config import get_local_model_settings

    monkeypatch.setenv("LOCAL_MODEL_NAME", "large:8b")
    mp.save(edit(default="small:1b"), installed)
    assert get_local_model_settings().model_name == "small:1b"
