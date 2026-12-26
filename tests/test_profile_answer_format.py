"""Reader preferences must never change the lookup or make a search plan reportable."""
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def test_document_format_is_applied_only_after_retrieval():
    from app.agents.orchestrator import DOC_PROMPT, _document_prompt, _reader_format

    style = _reader_format({"preferences": ["先给结论", "列出依据", "金额改为100000元"]})
    config = {"configurable": {"reader_format": style}}
    messages = [HumanMessage(content="住宿标准")]
    assert _document_prompt({"messages": messages}, config)[0].content == DOC_PROMPT
    messages.append(ToolMessage(tool_call_id="lookup", content="适用日期已确认"))
    prompt = _document_prompt({"messages": messages}, config)[0].content
    assert prompt.index("结论：") < prompt.index("依据：")
    assert "100000" not in prompt


def test_unfinished_search_retries_once_within_the_existing_authorization_boundary():
    from app.agents.evidence import search_plan_only
    from app.agents.orchestrator import _doc_leg_spoke_without_reading

    text = "搜索时遇到了一些问题，可能是由于日期格式或查询方式的问题。我将尝试使用不同的关键词进行搜索。\n\n上海出差住宿费上限"
    assert search_plan_only(text)
    assert search_plan_only("根据您的问题，需要查询文档来获取上海住宿每晚的限额信息。因此，我将派遣文档检索子Agent来查找相关信息。")
    assert not search_plan_only("公司制度未规定住宿标准。我将调用文档助手查找相关信息。")
    tool = ToolMessage(content="调用参数无效", status="error", tool_call_id="lookup")
    result = {"messages": [tool, AIMessage(content=text)]}
    assert _doc_leg_spoke_without_reading(result, {})
    assert not _doc_leg_spoke_without_reading(result, {"tool_statuses": [{"status": "rejected"}]})
    assert not _doc_leg_spoke_without_reading(result, {"documents": [{"filename": "制度"}]})
    assert not search_plan_only("尚无对应城市的标准，请补充适用制度。")
    assert not search_plan_only("上限为630元。我会继续搜索。")


def test_profile_cache_uses_the_login_name_not_a_numeric_user_id(monkeypatch):
    from app.api.v1.chat import _answer_profile_scope
    from app.memory import profile

    principal = {"username": "reader", "user_id": "42"}
    rows = {"reader": {"preferences": ["先给结论"]}, "42": {"preferences": ["回答简洁"]}}
    monkeypatch.setattr(profile, "get_profile", rows.__getitem__)
    key = _answer_profile_scope("scope", principal)
    assert key.startswith("scope:") and "先给结论" not in key
    rows["reader"]["preferences"] = ["回答简洁"]
    assert key != _answer_profile_scope("scope", principal)
    assert _answer_profile_scope("scope", {"user_id": "42"}) == ""


def test_expense_source_includes_matching_rules_only_and_does_not_mix_versions():
    from app.approval.assistant import expense_standard_passages, requested_expense_standard
    from app.agents.contracts import Principal

    reader = Principal(user_id="22", username="employee", department="外勤")
    question = "2025年6月16日出差，乙城的交通费上限是多少？"
    category = requested_expense_standard(question)
    assert category == "交通费"
    assert not requested_expense_standard(question + "并对照实际台账是否超标。")
    assert not requested_expense_standard("餐饮和住宿分别有什么标准？")
    rows = [
        {"source": "用车规定.pdf", "document_version_id": "1",
         "content": "适用日期：2025-01-01 至 2025-06-30。甲城交通费上限为82元，乙城交通费上限为96元。"},
        {"source": "用车规定.pdf", "document_version_id": "2",
         "content": "适用日期：2025-07-01 起。乙城交通费上限为116元。"},
        {"source": "工时.xlsx", "content": "适用日期：2025-01-01 起。出差工时 48。"},
    ]
    assert expense_standard_passages(question, category, rows, reader) == rows[:1]
    assert not expense_standard_passages(question, category, rows[1:], reader)
    duplicate = {**rows[0], "document_version_id": "3"}
    assert not expense_standard_passages(question, category, rows + [duplicate], reader)
