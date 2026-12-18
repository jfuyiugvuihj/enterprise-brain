"""A selected document cannot silently switch versions during a follow-up."""

from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.task_review import (
    document_selection_context, legacy_document_selection_unpinned, requested_documents_valid,
)


def test_document_only_followup_preserves_first_selected_version(monkeypatch):
    versions = {'policy.md': 1}
    monkeypatch.setattr('app.documents.catalog.latest_document_version',
                        lambda name: {'filename': name, 'version': versions[name], 'department': 'finance',
                                      'classification': 1})
    first = document_selection_context(['policy.md'], {})
    assert first['requested_documents'] == [{'filename': 'policy.md', 'version_id': '1'}]

    versions['policy.md'] = 2
    followup = document_selection_context(['policy.md'], first)
    assert followup == first


def test_document_only_new_selection_can_use_new_version(monkeypatch):
    monkeypatch.setattr('app.documents.catalog.latest_document_version',
                        lambda name: {'filename': name, 'version': 2})
    assert document_selection_context(['policy.md'], {})['requested_documents'][0]['version_id'] == '2'
    assert document_selection_context([], {'requested_documents': [{'filename': 'policy.md', 'version_id': '1'}]}) == {}


def test_changed_version_is_rejected_before_old_task_reads_it(monkeypatch):
    monkeypatch.setattr('app.documents.catalog.latest_document_version',
                        lambda name: {'filename': name, 'version': 2, 'department': 'finance',
                                      'classification': 1})
    monkeypatch.setattr('app.rag.filters.resolve_document_retrieval_scope',
                        lambda principal: type('Scope', (), {'allows': lambda self, version: True})())
    pinned = {'requested_documents': [{'filename': 'policy.md', 'version_id': '1'}]}
    assert not requested_documents_valid(pinned, object())


def test_selected_document_requires_a_doc_read_even_if_supervisor_answers():
    from app.agents.orchestrator import route_main

    state = {'messages': [HumanMessage(content='仅依据以下文件《policy.md》回答：\n唯一标识是什么？'),
                          AIMessage(content='旧版本标识是 V1')],
             'document_selection': {'requested_documents': [{'filename': 'policy.md', 'version_id': '2'}]},
             'worker_results': {}, 'agent_results': {}, 'plan': []}
    routed = route_main(state, {'configurable': {'document_filenames': ['policy.md']}})
    assert any(getattr(item, 'node', None) == 'doc' for item in routed)


def test_legacy_document_question_without_a_version_must_start_new_task():
    previous = {'messages': [HumanMessage(content='仅依据以下文件《policy.md》回答：\n旧问题')]}
    assert legacy_document_selection_unpinned(previous)
    assert not legacy_document_selection_unpinned({'messages': [HumanMessage(content='普通问题')]})


@pytest.mark.parametrize("variant", [
    "xlsx-browser", "pdf-browser", "pdf-export", "chinese-lookup", "other-lane", "auto-lane", "past-turn",
    "dispatch-in-progress", "worker-already-done", "invalid-version", "revoked",
    "different-selection", "missing-pin", "report-context", "data-context", "xlsx-formula",
    "reported-count", "computed-count", "upload-count",
    "another-action", "unknown-question", "inactive-identity",
])
def test_supervisor_shortcuts_only_a_first_authorized_selected_document_lookup(monkeypatch, variant):
    from app.agents import orchestrator
    from app.agents.contracts import Principal

    name = "v5-xlsx-source-test.xlsx"
    question = "What is the exact Travel reimbursement verification code in worksheet V5 Citation, row 3? Cite the source."
    if variant in {"pdf-browser", "pdf-export"}:
        name = "v5-citation-evidence-test.pdf"
        question = ("What is the travel reimbursement verification number in the uploaded PDF, reference EBTEST?"
                    if variant == "pdf-browser" else "What is the verification number and can you export it as a PDF?")
    elif variant in {"reported-count", "computed-count", "upload-count"}:
        name = "验收记录.pdf"
        question = ("第三批试运行记录中，去掉重复上传后合格工单有多少次？"
                    if variant == "reported-count" else "请统计记录中去重后合格工单有多少次？")
        if variant == "upload-count":
            question = "请上传文件，确认合格工单有多少次？"
    elif variant == "chinese-lookup":
        question = "请问，差旅报销的核验编号是什么？请引用原文。"
    elif variant == "xlsx-formula":
        question = "What is the total if you sum the three cells in row 3?"
    elif variant == "another-action":
        question = "What is the verification code? Then email the answer."
    elif variant == "unknown-question":
        question = "Imagine a different company policy."
    human = HumanMessage(content=f"仅依据以下文件《{name}》回答：\n{question}")
    pinned = {"filename": name, "version_id": "" if variant == "missing-pin" else "2"}
    state = {"messages": [human], "document_selection": {"requested_documents": [pinned]},
             "plan": [{"worker": "doc"}]}
    principal = Principal.from_user({"username": "reader", "role": "staff", "department": "finance"})
    config = {"configurable": {"principal": principal, "document_filenames": [name], "declared_lane": "qa"}}
    if variant == "other-lane":
        config["configurable"]["declared_lane"] = "report"
    elif variant in {"auto-lane", "reported-count", "computed-count", "upload-count"}:
        config["configurable"]["declared_lane"] = ""
    elif variant == "past-turn":
        state["messages"][:0] = [HumanMessage(content="上一轮问题"), AIMessage(content="上一轮答复")]
    elif variant == "dispatch-in-progress":
        state["messages"].append(AIMessage(content="", tool_calls=[
            {"name": "dispatch", "args": {"workers": ["doc"]}, "id": "already-scheduled"},
        ]))
    elif variant == "worker-already-done":
        state["worker_results"] = {"doc": "当前轮次已经检索"}
    elif variant == "different-selection":
        config["configurable"]["document_filenames"] = ["other.xlsx"]
    elif variant == "report-context":
        config["configurable"]["report_body"] = "previous report"
    elif variant == "data-context":
        state["data_context"] = {"filename": "selected-table.csv"}

    looked_up = []
    monkeypatch.setattr("app.common.auth.principal_current_reason",
                        lambda current: "permission_denied" if variant == "inactive-identity" else "")
    monkeypatch.setattr("app.documents.catalog.latest_document_version", lambda filename: (
        looked_up.append(filename) or {"version": 3 if variant == "invalid-version" else 2}
    ))
    monkeypatch.setattr("app.rag.filters.resolve_document_retrieval_scope",
                        lambda current: SimpleNamespace(allows=lambda version: variant != "revoked"))
    calls = []
    fallback = AIMessage(content="supervisor fallback")
    monkeypatch.setattr(orchestrator, "main_model", SimpleNamespace(
        invoke=lambda *args, **kwargs: calls.append(1) or fallback,
    ))

    update = orchestrator.main_agent_node(state, config)
    response, = update["messages"]
    if variant in {"xlsx-browser", "pdf-browser", "chinese-lookup", "reported-count"}:
        assert not calls
        assert looked_up == [name]
        assert response.tool_calls[0]["args"]["workers"] == ["doc"]
        dispatched = {**state, "messages": [human, response]}
        assert [item.node for item in orchestrator.route_main(dispatched, config) if hasattr(item, "node")] == ["doc"]
        assert orchestrator.route_main({**dispatched, "worker_results": {"doc": "结果"}}, config) == "reflect"
    elif variant == "dispatch-in-progress":
        assert not calls and not looked_up
        assert response.tool_calls == state["messages"][-1].tool_calls
        assert not response.tool_calls[0]["id"].startswith("document-lookup-")
    else:
        assert calls == [1]
        assert response == fallback
