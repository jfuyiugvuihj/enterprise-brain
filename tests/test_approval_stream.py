import json
import threading

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.common.auth import create_token
from app.main import app


def _event_payloads(body: str, event_name: str) -> list[dict]:
    payloads = []
    for block in body.split("\n\n"):
        lines = block.splitlines()
        if not lines or lines[0] != f"event: {event_name}":
            continue
        payloads.append(json.loads(lines[1].removeprefix("data: ")))
    return payloads


def _bind_session(chat_module, monkeypatch, tmp_path, session_id: str, username: str):
    """Register the fixture session for the caller the way POST /ask would."""
    from app.common import auth
    from app.common.identity import Principal
    from app.storage import sessions as sessions_module

    user = auth.get_user(username)
    assert user, f"the test subject {username} must resolve to a user"
    registry = sessions_module.SessionRegistry(tmp_path / "session-registry.json")
    registry.bind(session_id, Principal.from_user(user))
    monkeypatch.setattr(chat_module, "session_registry", registry)
    return registry

def test_approve_stream_emits_worker_result_when_no_plain_ai_message(monkeypatch, tmp_path, caplog):
    from app.api.v1 import chat as chat_module
    from app.storage import pending_approvals
    from tests.test_r250_run_terminal_status_honesty import _store
    from tests.test_r551_resumed_lane_seeds_before_executor import EagerExecutor

    store, _ = _store(tmp_path)
    monkeypatch.setattr("app.trace.store.default_trace_store", lambda: store)
    monkeypatch.setattr(chat_module, "_executor", EagerExecutor())
    _bind_session(
        chat_module, monkeypatch, tmp_path, "approval-worker-result-test", "admin"
    )
    from app.common.auth import get_user
    from app.common.identity import Principal
    pending_approvals.record_awaiting("approval-worker-result-test", Principal.from_user(get_user("admin")).user_id,
                                     ["chart"], approval_id="worker-result-approval")
    parked = {"approval_id": "worker-result-approval", "pending": ["chart"]}
    monkeypatch.setattr("app.agents.orchestrator.check_interrupt", lambda _: parked or None)

    seen = {}
    answer = "图表已生成：/api/v1/artifacts/approval-chart/content"

    def fake_run_interrupt_stream(
        thread_id: str, approved: bool, user=None, cancel_event=None, stream_piece_sink=None,
        *, request_id=None, trace_id=None, task_id=None, approval_id=None, on_refused=None,
    ):
        seen["thread_id"] = thread_id
        seen["user"] = user
        seen["turn_ids"] = (request_id, trace_id, task_id)
        seen["approval_id"] = approval_id
        parked.clear()
        # /approve 必须把取消标记交给编排，否则工作线程永远停不下来（R12）。
        seen["cancel_event"] = cancel_event
        # R524 差格 a：/approve 现在把续跑道的流式片段出口一并交下来。本假件一轮都不产片，
        # 但出口必须按真签名收下——不收就是 TypeError，整条腿会被 _run 的 except 报成 error。
        seen["stream_piece_sink"] = stream_piece_sink
        yield {"messages": [AIMessage(content="需要确认后生成图表")]}
        yield {
            "messages": [AIMessage(content=f"【chart Agent 返回】\n{answer}")],
            "worker_results": {"chart": answer},
        }

    monkeypatch.setattr(
        "app.agents.orchestrator.run_interrupt_stream",
        fake_run_interrupt_stream,
    )
    monkeypatch.setattr("app.api.v1.chat._save_message", lambda *args, **kwargs: None)

    client = TestClient(app)
    response = client.post(
        "/api/v1/approve",
        headers={"Authorization": f"Bearer {create_token('admin')}"},
        json={"session_id": "approval-worker-result-test", "approved": True,
              "approval_id": "worker-result-approval"},
    )

    assert response.status_code == 200
    text_events = _event_payloads(response.text, "text")
    assert [event["content"] for event in text_events] == [answer]
    events = store.replay(seen["turn_ids"][1])
    assert [event["event_type"] for event in events] == [
        "request.started", "request.completed", "wire.first_text",
    ]
    assert events[-1]["payload"]["visible_chars"] == len(answer)
    assert "not a permitted transition" not in caplog.text

    # Resuming without the caller principal runs the approved action as nobody, and
    # every tool then refuses with authorization_required.
    assert seen["thread_id"] == "approval-worker-result-test"
    assert all(seen["turn_ids"])
    assert seen["approval_id"] == "worker-result-approval"
    assert isinstance(seen["cancel_event"], threading.Event)
    principal = seen["user"]["principal"]
    assert principal.username == "admin"
    assert principal.user_id
    # R524 差格 a 的账：出口确实从 /approve 交到了续跑道那一层（本轮无片，所以它一次都没被叫）。
    assert callable(seen["stream_piece_sink"]), "/approve 没把续跑道的 sink 交下来"


def test_run_interrupt_stream_config_carries_the_caller_principal(monkeypatch):
    from app.agents import orchestrator
    from app.common.identity import Principal

    captured = {}

    class FakeGraph:
        def stream(self, payload, config, **kwargs):
            captured["config"] = config
            yield {"messages": []}

    monkeypatch.setattr(orchestrator, "multi_agent_graph", FakeGraph())
    principal = Principal(
        user_id="7", username="tester", roles=["staff"], department="finance"
    )
    list(
        orchestrator.run_interrupt_stream(
            "thread-1", True, {"username": "tester", "principal": principal}
        )
    )

    configurable = captured["config"]["configurable"]
    assert configurable["thread_id"] == "thread-1"
    assert configurable["principal"] is principal
    assert configurable["request_id"].startswith("req-")
    assert configurable["trace_id"].startswith("trace-")


def test_export_worker_fallback_replaces_static_url_with_controlled_artifact(monkeypatch):
    from app.agents import orchestrator

    observed = {}

    def fake_export_report(report_title, sections_json, config, include_charts=""):
        observed["config"] = config
        return "报告已生成: [下载报告](/api/v1/artifacts/artifact-1/download)"

    monkeypatch.setattr(
        orchestrator,
        "export_report",
        fake_export_report,
    )

    result = orchestrator._fallback_export_result(
        "把当前分析整理成PDF，给管理层看的那种",
        "报告已生成: [下载报告](/static/exports/report_test.pdf)",
        config={
            "configurable": {
                "id": "finance-manager",
                "username": "finance-manager",
                "role": "manager",
                "department": "finance",
            }
        },
    )

    assert "/api/v1/artifacts/artifact-1/download" in result
    assert observed["config"]["configurable"]["username"] == "finance-manager"
def test_a_declined_action_is_recorded_so_it_cannot_run_again(monkeypatch, tmp_path):
    """Rejecting a parked action must not let supervisor dispatch that node again.

    Skipping the node alone left it in the plan, so the action the user declined ran
    anyway and the session parked a second time.
    """
    from app.agents import orchestrator

    from test_quality_approval_lifecycle import approval_graph
    graph, sid = approval_graph(tmp_path)
    monkeypatch.setattr(orchestrator, "multi_agent_graph", graph)
    list(orchestrator.run_interrupt_stream(sid, False, {"username": "tester"}))
    update = graph.get_state({"configurable": {"thread_id": sid}}).values
    assert update["worker_results"]["chart"] == "已拒绝，未执行：📈 生成图表"
    assert any(str(message.content) == "已拒绝，未执行：📈 生成图表" for message in update["messages"])
    assert not (tmp_path / "chart").exists() and not (tmp_path / "export").exists()
    assert orchestrator.check_interrupt(sid)["pending"] == ["export"]


def test_an_approved_action_is_not_marked_cancelled(monkeypatch):
    from app.agents import orchestrator

    captured = {}

    class FakeGraph:
        def update_state(self, config, values):
            captured["update"] = values

        def stream(self, payload, config, **kwargs):
            captured["payload"] = payload
            yield {"messages": []}

    monkeypatch.setattr(orchestrator, "multi_agent_graph", FakeGraph())
    monkeypatch.setattr(
        orchestrator, "check_interrupt", lambda thread_id: {"pending": ["chart"], "labels": ["📈 生成图表"]}
    )

    list(orchestrator.run_interrupt_stream("thread-3", True, {"username": "tester"}))

    assert "update" not in captured
    assert captured["payload"].resume == {"approved": True}
