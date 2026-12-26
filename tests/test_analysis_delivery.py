from langchain_core.messages import HumanMessage
import pytest

from app.agents.contracts import AgentResult, Evidence
from app.agents.nodes import reflect_node, synthesize


def case(question, answer):
    result = AgentResult(worker="data", status="success", answer=answer,
                         evidence=[Evidence(source_type="dataset", source_name="费用.csv", excerpt="金额 100,300")])
    return {"messages": [HumanMessage(content=question)], "agent_results": {"data": result},
            "final_answer": answer, "worker_results": {"data": answer}}


@pytest.mark.parametrize("question,wrong", [
    ("金额平均值是多少？", "金额合计为400元。"),
    ("按部门统计金额合计", "金额合计为400元。"),
    ("金额合计是多少？", "金额均值为200元。"),
    ("金额中位数是多少？", "金额平均值为200元。"),
])
def test_not_delivered_as_success(question, wrong):
    state = case(question, wrong)
    assert not reflect_node(state)["review_result"]["passed"]
    assert wrong not in synthesize(state)["final_answer"]


def test_mean_with_total_as_support():
    assert reflect_node(case("金额平均值是多少？", "金额平均值为200元，合计400元。"))["review_result"]["passed"]


def test_unfounded_threshold_must_be_clarified():
    from app.agents.task_review import turn_clarification
    state = {"data_filename": "费用.csv", "messages": [HumanMessage(content="找出金额异常的记录，算出异常占比")]}
    assert "异常" in turn_clarification(state)


def test_generated_expression_cannot_change_scope_or_formula():
    import pandas as pd
    from app.agents.analysis_checks import expression_matches
    frame = pd.DataFrame({"金额": [100,300], "成本": [50,100]})
    question = "金额中位数是多少？"
    assert expression_matches(frame, question, "df['金额'].median()")
    for code in ("df['金额'].max()", "df['金额'].median() * 2", "df['成本'].median()",
                 "df[df['金额']>100]['金额'].median()", "df['金额'].median() + 0.01"):
        assert not expression_matches(frame, question, code)


def test_explanation_does_not_dispatch_or_invent_prior_result():
    from app.agents.orchestrator import route_main, main_agent_node
    question = "它是怎么算出来的？"
    state = {"data_filename": "费用.csv", "messages": [HumanMessage(content=question)],
             "data_context": {"execution_question": question, "explain_request": ""}}
    config = {"configurable": {"declared_lane": "analysis"}}
    assert route_main(state, config) == "synthesize"
    assert "没有重新计算" in main_agent_node(state, config)["final_answer"]


def test_right_word_wrong_value_is_not_evidence():
    from app.agents.analysis_checks import missing_result
    facts = [{"metrics": [{"mean": 200, "sum": 400}]}]
    assert missing_result("金额平均值", "金额平均值：400 元", facts)
    assert not missing_result("金额平均值", "金额平均值：200 元", facts)

def test_reject_swapped_labels_and_group_substitution():
    from app.agents.analysis_checks import missing_result
    facts = [{"metrics": [{"column": "金额", "mean": 200, "sum": 400, "dimension": "类别",
                           "group_means": [["采购",100],["差旅",300]]}]}]
    assert missing_result("金额平均值", "成本平均值：200。", facts)
    assert missing_result("按类别计算金额平均值", "金额平均值：200。\n类别 金额平均值\n采购 300\n差旅 100", facts)
    assert missing_result("按类别汇总金额", "类别\n金额平均值：200。", facts)
    assert missing_result("金额平均值", "无法说明原因，金额合计为400元。", facts)


def test_scoped_edit_consumes_the_real_preview_pin():
    from app.agents.task_review import review_context
    pin = {"filename": "费用.csv", "version_id": "v1", "sha256": "ref",
           "analysis_question": "2026-10，仅统计已支付，按类别汇总金额（元）"}
    next_turn = review_context("那平均值呢？", "费用.csv", pin, pin)
    assert next_turn["analysis_question"] == "2026-10，仅统计已支付，按类别计算金额（元）平均值"
    after_explanation = review_context("只统计待审批", "费用.csv",
                                       dict(next_turn, explain_request="previous"), pin)
    assert "explain_request" not in after_explanation
    assert "仅统计待审批" in after_explanation["analysis_question"] or "只统计待审批" in after_explanation["analysis_question"]
