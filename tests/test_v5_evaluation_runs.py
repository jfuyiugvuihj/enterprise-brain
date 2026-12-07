from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.agents.contracts import Principal
from app.api.v1 import observability


def test_evaluation_run_endpoints_reject_an_employee(monkeypatch):
    employee = Principal(user_id="eval-employee", username="eval-employee", role="employee")
    monkeypatch.setattr(observability, "principal_from_request", lambda request: employee)
    monkeypatch.setattr(observability.audit_log, "record_audit", lambda *args, **kwargs: None)
    app = FastAPI()
    app.include_router(observability.router)
    client = TestClient(app)
    base = "/evaluations/runs"
    assert client.post(base, json={"suite_id": "business-evaluation-30"}).status_code == 403
    assert client.get(base).status_code == 403
    assert client.get(f"{base}/ee000000000000000000000000000001").status_code == 403


def test_evaluation_rows_keep_real_failures_and_absent_evidence_in_total():
    from app.quality.evaluation_runs import evaluate_results, suite_version

    rows = {
        "doc-01": {"id": "doc-01", "answer": "住宿费限额500元/晚", "evidence": []},
        "doc-02": {"id": "doc-02", "error": "model_unavailable"},
    }
    report = evaluate_results(rows)
    assert len(suite_version()) == 64
    assert report["metrics"]["total"] == 30
    assert report["answered"] == 1
    assert report["failed"] == 1
    assert report["not_run"] == 28
    assert report["questions"][0]["evidence_status"] == "missing"
    assert report["questions"][1]["error"] == "model_unavailable"
    assert report["questions"][2]["status"] == "not_run"


def test_comparison_exposes_scope_or_version_changes_without_a_score_delta():
    from app.quality.evaluation_runs import compare_runs

    snapshot = {
        "suite_version": "sha256:one",
        "model": "ollama-test",
        "scope_version": "sha256:synthetic-one",
        "config": {"revision": 2, "value": 50},
        "code_revision": "code-one",
    }
    current = {"conditions": snapshot, "report": {"metrics": {"answer_correctness": 0.5}}}
    previous = {"conditions": {**snapshot, "config": {"revision": 1, "value": 40}},
                "report": {"metrics": {"answer_correctness": 0.4}}}
    difference = compare_runs(current, previous)
    assert difference == {"comparable": False, "different": ["config"], "deltas": {}}
    previous["conditions"] = snapshot
    assert compare_runs(current, previous)["deltas"] == {"answer_correctness": 0.1}


def test_collect_question_returns_answer_and_named_evidence():
    from app.quality.evaluation_runs import collect_question

    class LocalModel:
        def chat(self, messages, *, stream):
            assert stream is False
            assert "合成评测" in messages[0]["content"]
            return "住宿限额500元 [差旅制度]"

    result = collect_question({"id": "doc-test", "question": "住宿限额是多少？"}, {}, LocalModel())
    assert result["answer"] == "住宿限额500元 [差旅制度]"
    assert result["evidence"][0]["source_name"] == "差旅制度"
