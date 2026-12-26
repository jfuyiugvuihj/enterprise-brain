"""A change of calculation must preserve the selected scope, but never guess a target."""
import pytest

from app.agents import task_review as review


def follow(question, previous=None, filename="费用.xlsx"):
    return review.review_context(question, filename, previous or {}, {
        "version_id": "v2" if previous else "v1", "sha256": "new" if previous else "old"})


def test_change_then_explain_then_correct_uses_exact_same_input():
    first = follow("2026-10，仅统计已批准或已支付，按部门汇总金额")
    mean = follow("那平均值呢？", first)
    assert mean["analysis_question"] == "2026-10，仅统计已批准或已支付，按部门计算金额平均值"
    why = follow("它是怎么算出来的？", mean)
    assert why["analysis_question"] == mean["analysis_question"]
    assert why["execution_question"] == "它是怎么算出来的？"
    paid = follow("状态改为已支付", why)
    assert paid["analysis_question"] == "2026-10，仅统计已支付，按部门计算金额平均值"
    total = follow("换成合计", paid)
    assert total["analysis_question"] == "2026-10，仅统计已支付，按部门计算金额合计"
    assert (total["version_id"], total["sha256"]) == ("v1", "old")
    assert first["analysis_question"].endswith("汇总金额")
    for question in ("新问题，计算成本平均值", "按月份统计成本平均值"):
        fresh = follow(question, total)
        assert fresh["analysis_question"] == question and fresh["version_id"] == "v2"


def test_correction_only_replaces_the_named_condition():
    first = follow("仅统计部门为「销售」，仅统计已批准，按月份计算费用金额合计")
    new = follow("改为仅统计部门为「研发」，其他条件不变", first)
    assert new["analysis_question"] == "仅统计部门为「研发」，仅统计已批准，按月份计算费用金额合计"
    assert follow("改成平均值", new)["analysis_question"].endswith("按月份计算费用金额平均值")


def test_short_edits_clarify_when_target_is_not_unique():
    first = follow("1. 2026-01金额合计？\n2. 2026-02金额合计？")
    for text in ("那平均值呢？", "改为仅统计已批准"):
        choice = follow(text, first)
        assert choice.get("clarification")
        assert choice["analysis_question"] == first["analysis_question"]
    assert follow("换成平均值", first, "其他表.xlsx").get("clarification")


@pytest.mark.parametrize("question", [
    "它是怎么算出来的？", "解释一下刚才的结果，不要重新计算", "计算公式是什么？",
    "为什么是这个数？", "这个平均值的依据是什么？", "这个数怎么来的？", "为什么这么高？",
])
def test_explanation_without_new_calculation(question):
    assert review.is_result_explanation(question)


@pytest.mark.parametrize("question", [
    "解释一下并重新计算", "新问题，解释费用扣除规则。", "为什么是这个数？生成核查PDF",
    "为什么涨了？请按月份统计金额", "请列出异常记录和判断依据", "这个数换成平均值呢？",
    "计算今年销售额并解释原因", "重新算一下它是怎么算出来的", "仅依据这张表计算金额",
])
def test_new_request_not_misclassified_as_explanation(question):
    assert not review.is_result_explanation(question)


def test_combined_edit_applies_all_changes_and_never_returns_old_answer():
    first = follow("按部门汇总金额合计，仅统计已支付")
    new = follow("换成平均值，只统计已批准", first)
    assert new["analysis_question"] == "按部门计算金额平均值，只统计已批准"
    changed = follow("改成按月份统计", new)
    assert changed["analysis_question"] == "按月份计算金额平均值，只统计已批准"
    assert follow("那销售部呢？", changed).get("clarification")
    assert follow("改成另一个字段", changed).get("clarification")
    assert follow("那利润率呢？", changed).get("clarification")
    assert follow("那已批准的金额呢？", changed).get("clarification")


def test_status_correction_replaces_inline_scope():
    first = follow("按部门统计已支付的金额合计")
    changed = follow("只统计已批准", first)
    assert "已支付" not in changed["analysis_question"]
    assert "已批准" in changed["analysis_question"]
    assert "金额合计" in changed["analysis_question"]


def test_previous_filter_can_be_questioned_without_applying_a_filter_edit():
    first = follow("按部门计算金额合计，仅统计已支付")
    for q in ("为什么只统计已支付的？", "请给出计算过程。", "解释一下，不需要重新计算。", "请说明计算方式"):
        assert review.is_result_explanation(q)
        assert follow(q, first)["analysis_question"] == first["analysis_question"]
    assert not review.is_result_explanation("怎么计算这张表的销售额？")
    assert follow("新问题，计算平均值", first)["version_id"] == "v2"
    assert "金额平均值" in follow("那平均数呢？", first)["analysis_question"]


def test_short_recalculation_verb_respects_negation():
    assert not review.is_result_explanation("重算并解释一下刚才的结果")
    assert review.is_result_explanation("请解释一下刚才的结果，不要重算")
