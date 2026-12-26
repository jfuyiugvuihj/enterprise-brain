from app.common.model_route import needs_analysis


def test_tasks_choose_the_configured_analysis_route():
    assert not needs_analysis("你好")
    assert not needs_analysis("什么是销售额？")
    assert needs_analysis("请分析销售额下降的原因并比较两种方案")
    assert needs_analysis("按月份汇总", has_data=True)
    assert needs_analysis("这些呢", lane="report")
    assert needs_analysis("列出同比变化", lane="analysis")
    assert needs_analysis("比较两份合同并评估风险", documents=2)
    assert not needs_analysis("你好", lane="qa")


def test_rewrite_before_first_model_turn_is_not_a_completed_request():
    from app.trace.lifecycle import resolve_run_status

    state = ""
    for event, status, expected in (("stage.finished", "completed", "running"),
                                    ("request.started", "running", "running"),
                                    ("request.completed", "completed", "completed")):
        state, reason = resolve_run_status(run_id="ask", current_status=state, event_type=event, event_status=status)
        assert (state, reason) == (expected, "")


def test_reasoning_without_a_table_is_still_a_deep_task():
    assert not needs_analysis("什么是风险分析？")
    assert not needs_analysis("无需深入分析，简单介绍一下即可。")
    assert needs_analysis("请深入分析只保留一家供应商的风险，给出一条建议。")
    assert needs_analysis("根据以下前提逐步推理，判断方案是否可行。")
    assert needs_analysis("评估两种实施方案的利弊，推荐一种。")


def test_qualitative_risk_question_produces_only_one_answer():
    from app.agents.planner import build_task_plan

    def workers(question):
        return [task["worker"] for task in build_task_plan(question)]

    assert workers("请深入分析只保留一家供应商的风险，给出一条建议。限一句话，不要引用制度。") == ["doc"]
    assert workers("评估履约风险并深入分析供应商数据，按日期汇总订单金额并核对制度") == ["data", "doc"]
    assert workers("请深入分析表格中逾期金额的风险并核对制度") == ["data", "doc"]


def test_negated_policy_citation_does_not_force_lookup_after_reasoning():
    from langchain_core.messages import AIMessage, HumanMessage
    from app.agents.planner import build_task_plan
    from app.agents.orchestrator import route_main

    def route(q):
        return route_main({"messages": [HumanMessage(content=q), AIMessage(content="建议增加备选供应商以分散风险。")],
                           "plan": build_task_plan(q)})

    assert route("请深入分析单一供应商的风险，不要引用制度。") == "reflect"
    assert any(getattr(item, "node", None) == "doc" for item in route("请深入分析单一供应商的风险，参考采购制度。"))
