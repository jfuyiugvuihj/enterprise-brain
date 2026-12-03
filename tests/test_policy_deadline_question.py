from datetime import date

from langchain_core.messages import HumanMessage
import pytest

from app.agents.policy_deadlines import expense_date_question, expense_date_reply, expense_deadline_answer
from app.agents.task_review import turn_clarification


def test_reimbursement_week_is_not_substituted_with_today():
    question = "以2026年11月12日为今天。我上周出差，最晚哪天交报销材料？"
    intent, event = expense_date_question(question)
    assert intent and event is None
    assert "具体发生日期" in turn_clarification({"messages": [HumanMessage(content=question)]})


def test_event_date_uses_occurrence_not_reference_date():
    intent, event = expense_date_question(
        "今天是2026年11月12日，我的出差费用发生在2026年11月6日，最晚几天内提交？"
    )
    assert intent and event == date(2026, 11, 6)
    assert expense_date_question("按月汇总出差费用金额")[0] is False
    assert expense_date_question("费用发生后几个工作日内提交原始凭证？")[0] is False
    assert expense_date_reply("2026年11月6日。") == date(2026, 11, 6)
    assert expense_date_reply("截至2026年11月6日的费用都有哪些？") is None


def test_natural_day_deadline_cites_the_selected_clause_and_version():
    answer = expense_deadline_answer(date(2026, 11, 6), [{
        "source_name": "差旅制度.txt",
        "version_id": "1",
        "excerpt": "差旅报销材料须在费用发生后7个自然日内提交。",
    }])
    assert "2026年11月13日" in answer
    assert "第 1 版" in answer
    assert "差旅报销材料须在费用发生后7个自然日内提交" in answer


def test_reimbursement_follow_up_uses_a_date_without_model_rewriting(monkeypatch):
    from app.api.v1 import chat

    monkeypatch.setattr(chat, "_get_session_messages", lambda _: [{
        "role": "user", "content": "我上周出差，最晚哪天交报销材料？",
    }])
    reply = "仅依据以下文件《差旅制度.txt》回答：\n2026年11月6日"
    question = chat._rewrite_followup("test", reply)
    assert expense_date_question(question) == (True, date(2026, 11, 6))


def test_ambiguous_clause_or_working_day_calendar_does_not_supply_a_date():
    working_days = {
        "source_name": "差旅制度.txt",
        "version_id": "1",
        "excerpt": "差旅报销材料须在费用发生后7个工作日内提交。",
    }
    assert "工作日历" in expense_deadline_answer(date(2026, 11, 6), [working_days])
    assert "2026年11月13日" not in expense_deadline_answer(date(2026, 11, 6), [working_days])
    conflict = {**working_days, "version_id": "2"}
    assert "无法确认" in expense_deadline_answer(date(2026, 11, 6), [working_days, conflict])


@pytest.mark.parametrize("allowed", [True, False])
def test_opening_a_cited_version_rechecks_access_to_the_exact_version(monkeypatch, allowed):
    from types import SimpleNamespace

    from fastapi import HTTPException
    from app.api.v1 import chat

    current = {"version": 3}
    cited = {"version": 1}
    monkeypatch.setattr(chat, "_authorize_document_request", lambda *args: (current, None))
    monkeypatch.setattr(chat, "list_document_versions", lambda filename: [current, cited])
    monkeypatch.setattr(chat, "_document_principal_or_error", lambda request: SimpleNamespace(request_id=""))
    monkeypatch.setattr(chat, "_document_resource_scope", lambda filename, version: {})
    monkeypatch.setattr(chat, "record_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr(chat, "_document_authorization_decision",
                        lambda principal, name, version, action: SimpleNamespace(
                            allowed=allowed and version == cited, reason_code="scope", policy_version="1"))
    if allowed:
        assert chat._document_version_for_read(None, "制度.txt", "resource:view", "", 1) == cited
    else:
        with pytest.raises(HTTPException) as denied:
            chat._document_version_for_read(None, "制度.txt", "resource:view", "", 1)
        assert denied.value.status_code == 404
    with pytest.raises(HTTPException) as stale:
        chat._document_version_for_read(None, "制度.txt", "resource:view", "1", None)
    assert stale.value.status_code == 409


def test_history_only_restores_historical_sources_if_the_cited_version_is_visible(monkeypatch):
    from types import SimpleNamespace

    from app.api.v1 import chat

    steps = chat._steps_with_history_sources([], [{
        "source": "制度.txt", "source_id": "制度.txt#version=1", "document_version_id": 1,
    }])
    monkeypatch.setattr(chat, "list_document_versions", lambda name: [{"version": 1}, {"version": 3}])
    assert chat._history_version_sources(steps, SimpleNamespace(allows=lambda row: True)) == [{
        "source": "制度.txt", "source_id": "制度.txt#version=1", "document_version_id": 1,
    }]
    assert chat._history_version_sources(steps, SimpleNamespace(allows=lambda row: row["version"] == 3)) is None
