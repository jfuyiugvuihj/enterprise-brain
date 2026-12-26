import pandas as pd
import pytest

from app.tools.excel import filter_explicit_categories


def test_full_table_total_includes_reversals_and_preserves_missing_entries():
    frame = pd.DataFrame({'事项': ['领用', '赠送', '冲销', '待补票'], '费用金额': [125, 0, -25, None]})
    rows = filter_explicit_categories(frame, '合计这张表全部记录的费用金额，空白不当成零。')
    assert rows.index.tolist() == [0, 1, 2, 3]
    assert rows['费用金额'].sum() == 100 and rows['费用金额'].isna().sum() == 1
    assert filter_explicit_categories(frame, '合计冲销的费用金额').index.tolist() == [2]


def test_expense_budget_and_compound_metric_names():
    from app.agents.table_audits import table_audit_answer
    from app.agents.tools import _require_requested_metric

    frame = pd.DataFrame({'项目': ['甲'], '费用预算': [100], '实际支出': [120]})
    assert '超支 20.00' in table_audit_answer('budget', frame)
    assert '多个预算' in table_audit_answer('budget', frame.assign(预算=[150]))
    for word in ('各', '分别'):
        assert _require_requested_metric(frame, f'费用预算与实际支出{word}合计多少') == ['费用预算', '实际支出']
    with pytest.raises(ValueError, match='税额'):
        _require_requested_metric(frame, '费用预算和税额各合计多少')


def test_whole_month_span_includes_last_day_without_crossing_boundaries():
    df = pd.DataFrame({'日期': ['2026-08-31', '2026-09-01', '2026-11-30 23:59', '2026-12-01']})
    selected = filter_explicit_categories(df, '请汇总2026年9月到11月的交付工时，直接导出一份PDF报告。')
    assert selected.index.tolist() == [1, 2]
    assert selected.attrs['requested_period'] == '2026-09-01 至 2026-11-30（日期）'
    leap = pd.DataFrame({'日期': ['2023-12-01', '2024-02-29', '2024-03-01']})
    assert filter_explicit_categories(leap, '2023年12月至2024年2月').index.tolist() == [0, 1]
    for invalid in ['2026年11月到9月', '2026年9月至13月', '2026年9月到11月8日', '2026年9月到']:
        with pytest.raises(ValueError):
            filter_explicit_categories(df, invalid)


def test_exact_duplicate_request_preserves_source_and_respects_visible_dates():
    from app.agents.task_review import table_summary_intent
    from app.agents.tools import _report_data_facts, _verified_data_answer

    data = pd.DataFrame({
        '日期': pd.to_datetime(['2026-11-05'] * 3 + ['2026-11-06', '2026-12-01']),
        '单据编号': ['A', 'A', 'B', 'C', 'D'], '销售额': [37.25, 37.25, 37.25, 41.5, 700],
        '币种': ['人民币元'] * 5,
    })
    q = '请将完全相同的行去重后，计算2026年11月的销售额合计。'
    assert table_summary_intent(q)
    result = filter_explicit_categories(data, q)
    assert list(result['单据编号']) == ['A', 'B', 'C']
    answer = _verified_data_answer([_report_data_facts('表.xlsx', result, q)], question=q)
    assert '116.00（人民币元）' in answer and '00:00:00' not in answer and '去除 1 条' in answer
    for prefix in ('', '不去重，', '请不要将完全相同的行去重后，', '按单据编号去重后，'):
        assert len(filter_explicit_categories(data, prefix + '计算2026年11月的销售额合计。')) == 4
    assert len(data) == 5


@pytest.mark.parametrize('currency', ['美元', None, '未知'])
def test_mixed_or_unmarked_currency_and_missing_values(currency):
    from app.agents.tools import _report_data_facts, _verified_data_answer, _verified_report_sections

    data = pd.DataFrame({'币种': ['人民币元', currency], '销售额': [125.25, None], '销售数量': [0, 1]})
    facts = _report_data_facts('表.csv', data, '')
    assert all(m['unit'] == '单位未标注' for m in facts['metrics'])
    answer = _verified_data_answer([facts])
    assert '另有 1 条缺失' in answer
    assert '合计仅由' not in answer and '纳入计算的明细' not in answer
    notes = [s['content'] for s in _verified_report_sections([facts], '') if s['type'] == 'callout']
    assert any('销售额' in note and '币种' in note and '另有 1 条缺失' in note for note in notes)
    assert not any('销售数量' in note and '缺失' in note for note in notes)


@pytest.fixture
def expenses():
    return pd.DataFrame({
        "部门": ["财务", "销售", "研发", "人事", "销售", "研发"],
        "状态": ["已批准", "已支付", "已批准", "已支付", "待审批", "已驳回"],
        "金额": [200, 480, 420, 210, 200, 200],
    })


@pytest.mark.parametrize("question", [
    "仅统计已批准或已支付，排除待审批和已驳回，按部门汇总金额与合计",
    "只汇总状态为已批准或已支付。",
    "仅统计“已批准”或“已支付”",
    "排除待审批和已驳回",
])
def test_explicit_status_filter_has_same_total_with_or_without_quotes(expenses, question):
    actual = filter_explicit_categories(expenses, question)
    assert actual["金额"].sum() == 1310
    assert set(actual["状态"]) == {"已批准", "已支付"}


def test_unknown_status_does_not_silently_widen_to_all_rows(expenses):
    with pytest.raises(ValueError):
        filter_explicit_categories(expenses, "仅统计状态为已批准或不存在")


def test_ambiguous_column_requires_name(expenses):
    expenses["复核状态"] = expenses["状态"]
    with pytest.raises(ValueError):
        filter_explicit_categories(expenses, "仅统计已批准或已支付")


def test_no_category_instruction_preserves_amounts(expenses):
    assert filter_explicit_categories(expenses, "按部门汇总金额")["金额"].sum() == 1710


def test_monthly_sum_of_named_sales_metric_is_not_a_category():
    frame = pd.DataFrame({
        "发生日期": ["2026-11-30", "2026-11-20", "2026-11-21", "2026-10-20"],
        "商品编码": ["CC-301", "CC-301", "CC-302", "CC-303"],
        "净销售额（元）": [160000, 1500, 133800, 500],
    })
    question = "请只统计2026年11月的净销售额（元）合计，按商品编码分别汇总净销售额，并绘制柱状图。"
    selected = filter_explicit_categories(frame, question)
    assert selected.attrs["requested_period"] == "2026-11（发生日期）"
    assert selected.groupby("商品编码")["净销售额（元）"].sum().to_dict() == {"CC-301": 161500, "CC-302": 133800}
    for bad in ["净销售额（万元）", "已撤销的净销售额（元）", "商品编码为CC-999的净销售额（元）"]:
        with pytest.raises(ValueError):
            filter_explicit_categories(frame, question.replace("净销售额（元）", bad))
    conditional = "请统计2026年11月商品编码为 CC-999 的净销售额（元）合计，并绘制柱状图。"
    with pytest.raises(ValueError, match="CC-999"):
        filter_explicit_categories(frame, conditional)
    assert filter_explicit_categories(frame, conditional.replace("CC-999", "CC-301"))["净销售额（元）"].sum() == 161500


@pytest.mark.parametrize("status", ["failed", "rejected", "timeout"])
def test_unsuccessful_calculation_cannot_request_chart_confirmation(status):
    from langchain_core.messages import AIMessage, HumanMessage
    from app.agents.orchestrator import route_main

    state = {
        "messages": [HumanMessage(content="请将2026年11月的净销售额按商品编码绘制柱状图"), AIMessage(content="")],
        "worker_results": {"data": "筛选条件无法执行"},
        "agent_results": {"data": {"status": status}},
        "data_filename": "销售.csv",
    }
    assert route_main(state) == "synthesize"


def test_named_file_and_chinese_month_do_not_become_a_category_filter(expenses):
    expenses["发生日期"] = ["2026-06-03", "2026-06-10", "2026-06-21",
                           "2026-07-01", "2026-05-18", "2026-07-02"]
    expenses = expenses.rename(columns={"金额": "金额（元）"})
    filename = "费用明细-2026-05.csv"
    result = filter_explicit_categories(
        expenses, f"仅计算《{filename}》中 2026 年 6 月的全部金额（元）；给我合计和记录数。",
        source_filename=filename,
    )
    assert result["金额（元）"].sum() == 1100 and len(result) == 3
    assert result.attrs["requested_period"] == "2026-06（发生日期）"
    with pytest.raises(ValueError):
        filter_explicit_categories(expenses, f"仅计算 {filename} 中已撤销的金额", source_filename=filename)


def test_date_inside_report_title_does_not_change_the_calculation_period(expenses):
    expenses['发生日期'] = ['2026-06-03', '2026-06-10', '2026-06-21', '2026-07-01', '2026-05-18', '2026-07-02']
    question = '2026-06 按部门汇总金额（元）；导出一份 PDF 简报，标题为「2025-11 年度费用复核」，不生成图表。'

    result = filter_explicit_categories(expenses, question)

    assert result['金额'].sum() == 1100
    assert result.attrs['requested_period'] == '2026-06（发生日期）'


def test_valid_status_absent_from_own_rows_is_still_a_valid_filter(expenses):
    own = expenses.loc[expenses["部门"] == "财务"]
    actual = filter_explicit_categories(own, "仅统计已批准或已支付，排除待审批和已驳回", category_frame=expenses)
    assert actual["金额"].sum() == 200 and len(actual) == 1


def test_unknown_unquoted_category_is_not_ignored(expenses):
    with pytest.raises(ValueError):
        filter_explicit_categories(expenses, "仅统计已撤销")


def test_status_filter_keeps_the_statistical_suffix_out_of_the_status(expenses):
    renamed = expenses.rename(columns={"金额": "金额（元）"})
    paid = filter_explicit_categories(renamed, "只统计状态为已支付的金额（元）合计。")
    assert paid["金额（元）"].sum() == 690 and set(paid["状态"]) == {"已支付"}


def test_grouped_pdf_wording_keeps_the_month_and_explicit_category_filters(expenses):
    expenses = expenses.rename(columns={"部门": "类型"})
    expenses["发生日期"] = ["2026-10-01", "2026-10-02", "2026-10-03",
                           "2026-11-01", "2026-09-01", "2026-11-02"]
    report = "，生成一份含图PDF报告"
    # Use the two wordings from the browser flow; both describe the same groups.
    original = filter_explicit_categories(expenses, "2026年10月按类型统计金额合计" + report)
    alternate = filter_explicit_categories(expenses, "请统计2026年10月按类型的金额合计" + report)
    pd.testing.assert_frame_equal(alternate, original)
    assert alternate.attrs["requested_period"] == "2026-10（发生日期）"
    assert alternate.groupby("类型")["金额"].sum().to_dict() == {"研发": 420, "财务": 200, "销售": 480}
    paid = filter_explicit_categories(expenses, "仅统计状态为已支付，按类型的金额合计" + report)
    assert paid["金额"].sum() == 690 and set(paid["状态"]) == {"已支付"}
    with pytest.raises(ValueError, match="没有取值"):
        filter_explicit_categories(expenses, "请统计类型为不存在的金额合计" + report)
