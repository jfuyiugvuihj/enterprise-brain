"""Compare the visible weekly numbers in answers, charts and PDF sections."""
import pandas as pd
import pytest

from app.agents.tools import _report_data_facts, _report_chart_metric, _verified_data_answer, _verified_report_sections
from app.agents.weekly_change import weekly_change

QUESTION = "按周汇总交付工时，解释首末周变化和各项目贡献，画折线图"


def test_weekly_report_numbers_match_chart_and_answer():
    df = pd.DataFrame([
        [pd.Timestamp('2026-09-14') + pd.Timedelta(days=week * 7 + i % 5), str(i), 26 + i*2 + week]
        for week in reversed(range(12)) for i in range(6)
    ], columns=['日期', '项目编号', '交付工时'])
    facts = [_report_data_facts("台账.csv", df, QUESTION, version_id="abc:v1")]
    answer = _verified_data_answer(facts, question=QUESTION)
    metric, pairs, _ = _report_chart_metric(facts, QUESTION)
    assert metric['time_dimension'] and [value for _, value in pairs] == list(range(186, 253, 6))
    pdf = str(_verified_report_sections(facts, ''))
    for label in ['2,628.00', '35.48%', '连续 11 次', '各增加 11', '单位未标注']:
        assert label in answer and label in pdf
    assert len(metric['weekly']['changes']) == 6
    from app.agents.tools import _report_sections
    saved = _report_sections(facts, "", answer + "\n\n![趋势](/api/v1/artifacts/chart1/content)")
    types = [item['type'] for item in saved]
    assert types.index("chart_slot") < types.index("table")
    assert not weekly_change(df, '交付工时', '交付工时合计多少')


@pytest.mark.parametrize("reason", ["日期", "缺值", "缺周", "重复", "换组", "币种"])
def test_no_misleading_weekly_change(reason):
    df = pd.DataFrame({'日期':['2026-12-07','2026-12-14'], '项目编号':['A','A'], '交付工时':[0.,2.]})
    assert '不计算增幅' in weekly_change(df, '交付工时', QUESTION)['summary']
    if reason == "日期":
        df.loc[1, '日期'] = '未知'
    if reason == "缺值":
        df.loc[0, '交付工时'] = None
    if reason == "缺周":
        df.loc[1, '日期'] = '2026-12-21'
    if reason == "重复":
        df = pd.concat([df, df])
    if reason == "换组":
        df.loc[1, '项目编号'] = 'B'
    if reason == "币种":
        df['币种'] = ['元', '美元']
    result = weekly_change(df, '交付工时', QUESTION)
    assert not result['groups'] and '暂不比较' in result['summary']


@pytest.mark.parametrize("duplicate", [False, True])
def test_unreconciled_weekly_numbers_are_absent_from_answer_and_pdf(duplicate):
    df = pd.DataFrame({'日期':['2026-12-07','2026-12-14'], '项目编号':['A','A'],
                       '交付工时':[8,2], '交付工时单位':['小时','天'], '发货数量':[0,12]})
    if duplicate:
        df['交付工时单位'] = '小时'
        df = pd.concat([df, df.tail(1)], ignore_index=True)
    question = "请按周汇总交付工时、发货数量，比较首周和末周的变化"
    facts = [_report_data_facts("交付.csv", df, question)]
    for output in [_verified_data_answer(facts, question=question), str(_verified_report_sections(facts, ''))]:
        assert ('重复填报' if duplicate else '统一单位') in output
        assert '交付工时合计' not in output and '10.00' not in output
        if not duplicate:
            assert '发货数量合计' in output and '不计算增幅' in output
    metric, _, _ = _report_chart_metric(facts, question)
    assert metric is None if duplicate else metric['column'] == '发货数量'


def test_saved_pdf_receipt_does_not_require_a_second_inline_chart():
    from langchain_core.messages import HumanMessage
    from app.agents.evidence import build_agent_result, new_evidence_bag, record_artifact, record_dataset
    from app.agents.nodes import reflect_node
    from app.agents.orchestrator import main_agent_node

    bag = new_evidence_bag()
    url = "/api/v1/artifacts/r1/download"
    link = f"报告已生成: [下载报告]({url})"
    record_dataset(bag, filename="台账.csv", version_id="abc:v1", rows=72)
    record_artifact(bag, artifact_type="report", artifact_id="r1", download_url=url)
    result = build_agent_result(worker="export", answer=link, bag=bag)
    state = {"messages": [HumanMessage(content="导出 PDF，原问题为" + QUESTION)],
             "task_context": {"report_body": QUESTION}, "worker_results": {"export": link},
             "agent_results": {"export": result.model_dump()}}
    review = reflect_node(state)
    assert review["review_result"]["passed"] and not review["redo"]
    assert main_agent_node({**state, "redo": True})["messages"][0].content == link
    assert reflect_node({**state, "task_context": {}})["redo"]
    assert reflect_node({**state, "final_answer": link.replace("r1/", "r2/")})["redo"]
    state["agent_results"]["export"]["artifacts"] = []
    assert reflect_node(state)["redo"]


def test_saved_appendix_is_not_used_for_personal_memory():
    from langchain_core.messages import HumanMessage
    from app.agents.nodes import load_memory, synthesize

    body = "日期 | 项目编号 | 交付工时\n" * 1000
    state = {"user_id": "staff", "intent": "task", "role": "staff",
             "messages": [HumanMessage(content=body)], "task_context": {"report_body": body},
             "worker_results": {"export": "等待确认"}}
    assert load_memory(state)["memory"]["long"] == []
    assert synthesize(state)["final_answer"] == "等待确认"
