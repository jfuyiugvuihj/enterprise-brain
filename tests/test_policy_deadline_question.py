from datetime import date

from langchain_core.messages import HumanMessage
import pytest

from app.agents.policy_deadlines import expense_date_question, expense_date_reply, expense_deadline_answer
from app.agents.task_review import policy_deadline_documents, policy_identity, policy_review_text, turn_clarification


def test_spaced_chinese_date_selects_the_exact_reimbursement_day():
    from app.agents.policy_deadlines import policy_occurrence_bounds

    day = date(2026, 10, 8)
    assert policy_occurrence_bounds("2026 年 10 月 8 日在上海出差，住宿费上限是多少？") == (day, day)
    assert policy_occurrence_bounds("2026 年 10 月 8 日至 2026年10月10日的标准") == (day, date(2026, 10, 10))
    assert policy_occurrence_bounds("发生日期：2026 年 10 月 8 日，提交日期：2026 年 10 月 13 日") == (day, day)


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


def test_selected_policy_date_question_checks_scope_before_answering(monkeypatch, tmp_path):
    from app.agents.contracts import Principal
    from app.agents.orchestrator import _initial_execution_state, _make_worker_wrapper, main_agent_node
    from app.api.v1.chat import _select_final_answer
    from app.documents import catalog

    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    name = "合成差旅制度六月版.txt"
    path = tmp_path / name
    path.write_text("差旅报销制度。生效日：2026-01-01；适用日期：2026-06-01至2026-10-31。"
                    "员工须在费用发生后47个自然日内提交原始凭证。", encoding="utf-8")
    catalog.record_local_document_version(name, 1, "finance", str(path), 1, parse_status="ready")
    principal = Principal.from_user({"id": "policy-reader", "username": "policy-reader",
                                     "role": "manager", "department": "finance"})
    selected = f"仅依据以下文件《{name}》回答：\n"
    assert expense_date_question(selected + "费用发生后几个工作日内提交原始凭证？") == (False, None)
    assert expense_date_question("这笔差旅费用发生于2026-05-31，请问几天后支付？") == (False, None)
    for occurrence, duration, expected in (("2026-05-31", "几天", None),
                                            ("2026年6月1日", "多少个自然日", "2026年7月18日")):
        question = selected + f"这笔差旅费用发生于{occurrence}，发生后{duration}内提交原始凭证？"
        assert expense_date_question(question)[1] is not None
        state = _initial_execution_state(question, thread_id="deadline-scope", user={},
                                         request_id="", trace_id="", task_id="")
        state["document_selection"] = {"requested_documents": [{"filename": name, "version_id": "1"}]}
        dispatch, = main_agent_node(state)["messages"]
        assert dispatch.tool_calls[0]["args"]["workers"] == ["doc"]
        result = _make_worker_wrapper(None, "doc")(state, {"configurable": {"principal": principal}})
        answer = _select_final_answer(worker_results=result["worker_results"])
        if expected:
            assert expected in answer and "47个自然日" in answer and name in answer
        else:
            assert "无法确认" in answer and "47个自然日" not in answer and name not in answer

    revision = tmp_path / 'revised' / name
    revision.parent.mkdir()
    revision.write_text('差旅报销制度。适用日期：2026-06-01至2026-08-31。'
                        '员工须在费用发生后10个自然日内提交原始凭证。', encoding='utf-8')
    catalog.record_local_document_version(name, 1, 'finance', str(revision), 2, parse_status='ready')
    question = selected + '差旅费用发生于2026-06-10。在几个自然日内提交原始凭证？没有实际提交日期，能证明已按时提交吗？'
    state = _initial_execution_state(question, thread_id='deadline-overlap', user={}, request_id='', trace_id='', task_id='')
    state['document_selection'] = {'requested_documents': [{'filename': name, 'version_id': '2'}]}
    result = _make_worker_wrapper(None, 'doc')(state, {'configurable': {'principal': principal}})
    answer = _select_final_answer(worker_results=result['worker_results'])
    assert '多个制度版本同时覆盖' in answer and '提交日期或提交记录' in answer
    assert '47个自然日' not in answer and '10个自然日' not in answer


def test_natural_day_deadline_cites_the_selected_clause_and_version():
    answer = expense_deadline_answer(date(2026, 11, 6), [{
        "source_name": "差旅制度.txt",
        "version_id": "1",
        "excerpt": "差旅报销材料须在费用发生后7个自然日内提交。",
    }])
    assert "2026年11月13日" in answer
    assert "第 1 版" in answer
    assert "差旅报销材料须在费用发生后7个自然日内提交" in answer


@pytest.mark.parametrize("initial_question", ["我上周出差，最晚哪天交报销材料？", "我上周出差，发生后几天内提交原始凭证？"])
def test_reimbursement_follow_up_uses_a_date_without_model_rewriting(monkeypatch, initial_question):
    from app.api.v1 import chat

    monkeypatch.setattr(chat, "_get_session_messages", lambda _: [{
        "role": "user", "content": initial_question,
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


@pytest.mark.parametrize("period,covered", [
    ("2026-05-30", False), ("2026-06-01", True), ("2026-12-31", True),
    ("2027-01-01", False), ("2026-07-16", False),
])
def test_effective_policy_respects_the_occurrence_window_and_exceptions(period, covered):
    policy = {
        "source_name": "差旅制度.txt", "version_id": "2",
        "excerpt": "差旅制度。生效日：2026-01-01。适用日期：2026-06-01至2026-12-31。"
                   "2026-07-15至2026-07-17发生的费用除外。\n"
                   "一、费用发生后47个自然日内提交材料。",
    }
    assert bool(policy_identity([policy], period=period)) is covered
    assert bool(policy_deadline_documents([policy], period)) is covered


def test_deadline_uses_actual_effectiveness_when_scope_is_declared_separately():
    policy = {
        "source_name": "差旅制度.txt", "version_id": "3",
        "excerpt": "差旅制度。自2026年6月15日起生效。\n适用日期：2026-06-01至2026-12-31。\n"
                   "一、费用发生后10个自然日内提交材料。",
    }
    assert not policy_deadline_documents([policy], "2026-06-14")
    assert policy_deadline_documents([policy], "2026-06-15")
    text = policy_review_text([policy], period="发生日期2026-06-14，提交日期2026-06-18")
    assert "无法判断" in text and "10个自然日" not in text
    text = policy_review_text([policy], period="发生日期2026-06-15，提交日期2026-06-18")
    assert "10个自然日" in text


def test_one_review_names_the_distinct_versions_on_each_side_of_the_boundary():
    policy = {"source_name": "差旅制度.txt"}
    documents = [
        {**policy, "version_id": "1", "excerpt": "差旅制度。生效日：2026-01-01。"
            "适用日期：2026-01-01至2026-05-31。\n一、期限为15个自然日。"},
        {**policy, "version_id": "2", "excerpt": "差旅制度。生效日：2026-01-01。"
            "适用日期：2026-06-01至2026-12-31。\n一、期限为47个自然日。"},
    ]
    text = policy_review_text(documents, period="2026-05-31至2026-06-01")
    assert text.index("知识库版本：1") < text.index("15个自然日") < text.index("2026-06-01")
    assert text.index("2026-06-01") < text.index("知识库版本：2") < text.index("47个自然日")
    assert {doc["version_id"] for doc in policy_identity(documents, period="2026-05-31至2026-06-01")} == {"1", "2"}


def test_policy_declarations_and_deadline_can_be_in_separate_source_fragments():
    version = {"source_name": "差旅制度.txt", "version_id": "2"}
    documents = [
        {**version, "excerpt": "差旅制度。生效日：2026-01-01。"},
        {**version, "excerpt": "适用日期：2026-06-01至2026-12-31。"},
        {**version, "excerpt": "一、费用发生后47个自然日内提交材料。"},
    ]
    assert not policy_identity(documents, period="2026-05-30")
    assert not policy_deadline_documents(documents, "2026-05-30")
    assert policy_identity(documents, period="2026-06")
    row, = policy_deadline_documents(documents, "2026-06-01")
    assert row["version_id"] == "2" and "47个自然日" in row["clause"]


def test_review_distinguishes_gaps_from_overlapping_versions():
    version = {"source_name": "差旅制度.txt"}
    documents = [
        {**version, "version_id": "1", "excerpt": "差旅制度。适用日期：2026-06-01至2026-06-10。"},
        {**version, "version_id": "2", "excerpt": "差旅制度。适用日期：2026-06-10至2026-06-20。"},
    ]
    for period, notice in [
        ("2026-06-10", "多个可见制度版本同时覆盖"), ("2026-06-21", "缺少覆盖该期间的有效制度版本"),
    ]:
        assert notice in policy_review_text(documents, period=period)
        assert not policy_identity(documents, period=period)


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


@pytest.mark.parametrize('source_id', ['制度.txt#version=1', 'ordinary-search-result'])
def test_history_only_restores_a_source_if_the_cited_version_is_visible(monkeypatch, source_id):
    from types import SimpleNamespace

    from app.api.v1 import chat

    steps = chat._steps_with_history_sources([], [{
        "source": "制度.txt", "source_id": source_id, "document_version_id": 1,
    }])
    monkeypatch.setattr(chat, "list_document_versions", lambda name: [{"version": 1}, {"version": 3}])
    assert chat._history_version_sources(steps, SimpleNamespace(allows=lambda row: True)) == [{
        "source": "制度.txt", "source_id": "制度.txt#version=1", "document_version_id": 1,
    }]
    assert chat._history_version_sources(steps, SimpleNamespace(allows=lambda row: row["version"] == 3)) is None
