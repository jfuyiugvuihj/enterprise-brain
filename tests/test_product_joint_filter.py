import pandas as pd
import pytest

from app.tools.excel import filter_explicit_categories
from app.agents.task_review import independent_period_questions


def test_joint_question_keeps_one_department_and_date_range():
    frame = pd.DataFrame(
        {
            "发生日期": ["2026-01-10", "2026-03-02", "2026-07-01", "2026-04-09"],
            "部门": ["财务部", "财务部", "财务部", "销售部"],
            "报销金额": [100, 200, 400, 500],
        }
    )
    question = (
        "仅统计财务部发生日期 2026-01-01至2026-06-30 的报销金额合计与记录数，"
        "并核对所选制度对凭证、审批记录和付款证明的要求"
    )

    filtered = filter_explicit_categories(frame, question)

    assert len(filtered) == 2
    assert filtered["报销金额"].sum() == 300
    assert "部门仅包含财务部" in filtered.attrs["filter_note"]


@pytest.mark.parametrize("question", [
    "请回答：①仅财务部 2026-01-01 至 2026-06-30 的记录数？②金额合计？",
    "财务部 2026-01 的报销金额合计与记录数是多少？",
])
def test_short_department_scope_and_month_do_not_include_sales(question):
    frame = pd.DataFrame({"发生日期": ["2026-01-10", "2026-03-02", "2026-04-09"],
                          "部门": ["财务部", "财务部", "销售部"], "报销金额": [100, 200, 500]})
    filtered = filter_explicit_categories(frame, question)
    assert filtered["部门"].eq("财务部").all()
    assert "部门仅包含财务部" in filtered.attrs["filter_note"]
    if "2026-01 的" in question:
        assert filtered["报销金额"].tolist() == [100]


def test_distinct_months_and_range_must_not_be_combined_into_one_answer():
    frame = pd.DataFrame({"发生日期": ["2026-01-10", "2026-03-02"],
                          "部门": ["财务部", "财务部"], "报销金额": [100, 200]})
    with pytest.raises(ValueError, match="多段统计期间"):
        filter_explicit_categories(frame, "①财务部 2026-01 合计；②财务部 2026-03 合计；"
                                          "③2026-01-01 至 2026-06-30 总合计")


@pytest.mark.parametrize(("question", "amount"), [
    ("2026-10-01金额合计", 10),
    ("2026年10月1日金额合计", 10),
    ("2026-10-01至2026-10-01金额合计", 10),
    ("2026年10月1日至2日金额合计", 100),
    ("2026年10月1日至10月2日金额合计", 100),
    ("2026-10金额合计", 100),
])
def test_requested_calendar_day_includes_late_transactions(question, amount):
    frame = pd.DataFrame({"交易时间": ["2026-10-01 23:59:59", "2026-10-02 00:00:00"],
                          "金额": [10, 90]})
    assert filter_explicit_categories(frame, question)["金额"].sum() == amount


@pytest.mark.parametrize(("question", "match"), [
    ("2026-10-01金额合计", "明确字段"),
    ("按交易日期统计2026年2月30日金额合计", "有效起止日期"),
    ("交易日期2026年10月100日金额合计", "有效起止日期"),
    ("交易日期2026-10-01至10月金额合计", "完整的统计起止日期"),
    ("交易日期2026-10-01或2026-10-02金额合计", "多段统计期间"),
    ("月份2026-10-01金额合计", "月度精度"),
])
def test_invalid_or_ambiguous_requested_day_does_not_calculate_all_rows(question, match):
    frame = pd.DataFrame({"交易日期": ["2026-10-01"], "支付日期": ["2026-10-02"],
                          "月份": [202610], "金额": [10]})
    with pytest.raises(ValueError, match=match):
        filter_explicit_categories(frame, question)


def test_single_day_alert_compares_to_yesterday():
    from app.insights.alert_evidence import calculate_finding

    frame = pd.DataFrame({"交易日期": ["2026-10-01", "2026-10-02"], "金额": [10, 90]})
    rule = {"id": "daily", "metric": "金额", "threshold": 30,
            "options": {"query": "2026-10-02金额合计", "compare_previous": True}}
    finding = calculate_finding(frame, rule, filename="费用.csv", dataset_id="fees",
                                version_id="fees:v1", sha256="hash", principal=None)
    assert finding["current"] == 90
    assert finding["period"] == "2026-10-02（交易日期）"
    assert finding["comparison"]["current"] == 10


def test_alert_excludes_missing_amount_from_breakdown_but_keeps_recorded_zero():
    from app.insights.alert_evidence import calculate_finding

    frame = pd.DataFrame({"部门": ["甲组", "乙组", "丙组"], "金额": [None, 20, 0]})
    finding = calculate_finding(frame, {"id": "totals", "metric": "金额", "threshold": 10},
                                filename="费用.csv", dataset_id="fees", version_id="fees:v1",
                                sha256="hash", principal=None)
    assert finding["current"] == 20
    assert {part["label"]: part["value"] for part in finding["contributions"]} == {"乙组": 20, "丙组": 0}


def test_period_alert_comparison_does_not_assign_zero_to_unobserved_group():
    from app.insights.alert_evidence import calculate_finding, explain_finding

    frame = pd.DataFrame({"交易日期": ["2026-10-01", "2026-10-02", "2026-10-02"],
                          "部门": ["销售", "销售", "新增"], "金额": [0, 90, 999]})
    rule = {"id": "daily", "metric": "金额", "threshold": 30,
            "options": {"query": "2026-10-02金额合计", "compare_previous": True}}
    finding = calculate_finding(frame, rule, filename="费用.csv", dataset_id="fees",
                                version_id="fees:v1", sha256="hash", principal=None)
    previous = finding["comparison"]
    assert previous["status"] == "zero_baseline" and previous["percent_change"] is None
    assert [part["label"] for part in previous["contributions"]] == ["销售"]
    assert "增量最多" not in explain_finding(finding)


def test_chinese_day_uses_the_same_amount_in_report_and_bound_metric():
    from app.agents.tools import _report_data_facts, _verified_report_sections
    from app.semantics.execution import calculate_metric
    from app.tools.excel import compile_explicit_aggregate, safe_query
    from test_metric_execution import binding

    frame = pd.DataFrame({"发生日期": ["2026-10-01", "2026-10-02"], "金额（元）": [10, 90],
                          "状态": ["有效", "有效"]})
    question = "2026年10月1日金额（元）合计"
    selected = filter_explicit_categories(frame, question)
    facts = _report_data_facts("费用.csv", selected, question, version_id="v1")
    assert facts["period"] == "2026-10-01（发生日期）"
    assert facts["metrics"][0]["sum"] == 10
    assert "10.00" in str(_verified_report_sections([facts], ""))
    assert safe_query(selected, compile_explicit_aggregate(selected, question))["result"] == 10
    _, result = calculate_metric(selected, binding(formula="SUM(金额（元）)"), question)
    assert result["value"] == 10


def test_numbered_independent_periods_keep_each_question():
    question = ("分别回答：①财务部 2026-01 报销金额合计；"
                "②财务部 2026-03 报销金额合计；"
                "③财务部 2026-01-01 至 2026-06-30 报销金额总合计。")
    items = independent_period_questions(question)
    assert len(items) == 3
    assert [label for label, _ in items] == ["①", "②", "③"]
    assert "2026-01 报销" in items[0][1]
    assert "2026-03 报销" in items[1][1]
    assert "2026-01-01 至 2026-06-30" in items[2][1]


def test_arabic_numbered_questions_keep_shared_department_scope():
    question = ("仅财务部，请分别回答：1. 2026-01 报销金额合计；"
                "2. 2026-03 报销金额合计；"
                "3. 2026-01-01 至 2026-06-30 报销金额总合计。")
    items = independent_period_questions(question)
    assert [label for label, _ in items] == ["1.", "2.", "3."]
    frame = pd.DataFrame({"发生日期": ["2026-01-10", "2026-03-02", "2026-04-09"],
                          "部门": ["财务部", "财务部", "销售部"], "报销金额": [100, 200, 500]})
    prefix = question.split(items[0][0], 1)[0]
    totals = [filter_explicit_categories(frame, prefix + item)["报销金额"].sum()
              for _, item in items]
    assert totals == [100, 200, 300]


def test_separate_reports_omit_delivery_instructions_from_the_last_question():
    last_question = "2026-11-09至2026-11-15，只统计状态为已支付的金额（元）合计"
    prompt = ("1. 2026-11-02至2026-11-08，只统计状态为已支付的金额（元）合计。\n"
              f"2. {last_question}。\n"
              "按每题分别导出一份 PDF，每份只写该题的统计期间、合计和来源版本，不生成图表。")
    assert independent_period_questions(prompt)[-1] == ("2.", last_question)
