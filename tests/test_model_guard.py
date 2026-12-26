"""Regression checks for model selection and a single shared inference device."""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.common.model_budget import LocalModelBudget, ModelBudgetExhausted


def test_nested_selection_restores_the_previous_turn_even_on_error():
    from app.common.model_guard import selected_model, using_model

    assert selected_model() == ""
    with using_model("small"):
        with pytest.raises(ValueError), using_model("large"):
            assert selected_model() == "large"
            raise ValueError("request rejected")
        assert selected_model() == "small"
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(selected_model).result() == ""
    assert selected_model() == ""


def test_process_contention_and_failure_leave_the_next_turn_a_slot(tmp_path, monkeypatch):
    from app.common.model_guard import acquire_slot

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    budget = LocalModelBudget(1, wait_seconds=0)
    other = LocalModelBudget(1, wait_seconds=0)
    with pytest.raises(ValueError), acquire_slot(budget):
        with pytest.raises(ModelBudgetExhausted):
            acquire_slot(other)
        subprocess.run([sys.executable, "-c", """
from app.common.model_guard import acquire_slot
from app.common.model_budget import LocalModelBudget, ModelBudgetExhausted
try:
    with acquire_slot(LocalModelBudget(1, wait_seconds=0.05)):
        raise AssertionError("another process was allowed to load a model")
except ModelBudgetExhausted:
    pass
"""], check=True, timeout=15)
        raise ValueError("cancel")
    with acquire_slot(other) as slot:
        assert slot.wait_ms >= 0
    with acquire_slot(budget):
        pass


def test_selected_model_controls_the_final_compatible_payload_even_with_bound_tools():
    from app.agents.nodes import _make_model, _with_boundary_fields
    from app.common.model_guard import using_model, selected_model

    def lookup(query: str):
        """Search local data."""

    graph = _make_model().bind_tools([lookup])
    original = graph.recorded_model_name
    for choice in ("small", "large"):
        with using_model(choice):
            fields = _with_boundary_fields({"extra_body": {"model": "other"}}, model=selected_model())
            for stream in (False, True):
                payload = graph.primary.bound._get_request_payload(
                    "hello", stream=stream, **graph.primary.kwargs, **fields
                )
                assert payload["model"] == choice
                assert "model" not in payload["extra_body"]
                assert payload["tools"][0]["function"]["name"] == "lookup"
        assert graph.recorded_model_name == original


def test_lazy_graph_construction_does_not_capture_first_account_selection():
    from app.agents.nodes import _make_model
    from app.common.model_guard import using_model
    from app.common.model_config import get_local_model_settings

    expected = get_local_model_settings().model_name
    with using_model("first-person-selection"):
        shared = _make_model()
    assert shared.recorded_model_name == expected
