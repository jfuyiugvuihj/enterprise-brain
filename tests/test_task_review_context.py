import pandas as pd
import pytest


def test_weekly_no_chart_sales_report_has_a_narrow_deterministic_path():
    from app.agents.orchestrator import _plain_selected_report

    question = ("2026-11-09至2026-11-15，按区域汇总净销售额（元），同时给出合计和记录数。\n"
                "导出一份 PDF，标题是「经营周报 2026-11-09」，不生成图表。")
    filename = "销售.csv"
    state = {"data_filename": filename, "data_context": {"filename": filename, "query": question, "version_id": "sales:v2"}}
    config = {"configurable": {"declared_lane": "report"}}
    assert _plain_selected_report(state, config, question)
    assert not _plain_selected_report(state, config, question.replace("不生成图表", "生成图表"))
    assert not _plain_selected_report(state, config, question + "同时核对销售制度。")


@pytest.mark.parametrize("excerpt, expected", [
    ("合成验收部应在费用发生后7个工作日内提交原始凭证。", "7个工作日"),
    ("审批通过后7个工作日内提交原始凭证。", None),
    ("费用发生后7个工作日内提交原始凭证。费用发生后10个工作日内提交原始凭证。", None),
])
def test_named_policy_deadline_reaches_answer_body_only_with_matching_evidence(monkeypatch, excerpt, expected):
    from types import SimpleNamespace

    from langchain_core.messages import AIMessage
    from app.agents import orchestrator
    from app.agents.evidence import new_evidence_bag

    name = "合成费用制度.txt"
    question = f"只依据《{name}》回答：费用发生后几个工作日内提交原始凭证？"

    def retrieved(_message, config):
        config["configurable"]["evidence_bag"]["documents"].append(
            {"source_name": name, "excerpt": excerpt}
        )
        return _message

    monkeypatch.setattr(orchestrator, "_doc_question_with_evidence", retrieved)
    graph = SimpleNamespace(invoke=lambda *args, **kwargs: {"messages": [AIMessage(content="需人工核对。")]})
    bag = new_evidence_bag()
    answer = orchestrator._answer_scoped_documents(graph, [("", question)], {"evidence_bag": bag}, mixed=False)
    assert bag["documents"][0]["source_name"] == name
    if expected:
        assert expected in answer and excerpt in answer
    else:
        assert answer == "需人工核对。"


def test_multiquestion_embedded_chart_report_does_not_dispatch_an_unscoped_chart():
    from app.agents.orchestrator import _initial_execution_state, route_main
    from langchain_core.messages import AIMessage
    question = '①2026-01按状态金额中位数？②2026-02按状态金额平均值？'
    state = _initial_execution_state(question, thread_id='embedded', user={'data_filename': '费用.csv'},
        request_id='embedded', trace_id='embedded', task_id='embedded')
    state['data_filename'] = '费用.csv'
    state['data_context'] = {'analysis_question': question, 'execution_question': '将以上两题合成一份含图PDF报告。'}
    state['worker_results'] = {'data': '已按题计算'}
    state['plan'] = [{'worker': 'data'}, {'worker': 'chart'}]
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'id': 'embedded', 'args': {'workers': ['chart']}}]))
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['export']
    state['data_context']['execution_question'] += '图上注明各题期间。'
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['export']
    state['data_context']['execution_question'] += '另外单独生成柱状图。'
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['chart']


@pytest.mark.parametrize("question", [
    "2026年10月按类型统计金额合计，生成一份含图PDF报告",
    "请统计2026年10月按类型的金额合计，生成一份含图PDF报告",
])
def test_single_table_pdf_embeds_its_chart_without_dispatching_a_separate_job(question):
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main

    def next_workers(text):
        state = _initial_execution_state(text, thread_id="pdf", user={"data_filename": "费用.csv"},
                                         request_id="pdf", trace_id="pdf", task_id="pdf")
        state["worker_results"] = {"data": "已核实金额合计"}
        state["messages"].append(AIMessage(content="", tool_calls=[
            {"name": "dispatch", "id": "pdf", "args": {"workers": ["chart", "export"]}},
        ]))
        return [step.node for step in route_main(state) if hasattr(step, "node")]

    assert next_workers(question) == ["export"]
    assert next_workers(question + "；另外单独生成柱状图") == ["chart"]


def test_policy_review_uses_each_questions_period_instead_of_the_combined_span():
    from app.agents.task_review import policy_question_reviews
    docs = [dict(source_name=f'{month}月制度.txt', version_id=str(month), index_version_id=f'idx{month}',
        excerpt=f'制度；生效日：2026-0{month}-01；适用日期：2026-0{month}-01至2026-0{month}-{end}。\n一、提交期限：{days}个工作日。')
        for month, end, days in [(1, 31, 5), (2, 28, 10)]]
    reviews = policy_question_reviews(docs, '①2026-01金额合计并核查制度？②2026-02金额合计并核查制度？')
    assert len(reviews) == 2
    assert reviews[0]['policy_sources'][0]['source_name'] == '1月制度.txt'
    assert reviews[1]['policy_sources'][0]['source_name'] == '2月制度.txt'
    assert '5个工作日' in reviews[0]['body'] and '10个工作日' not in reviews[0]['body']
    assert '10个工作日' in reviews[1]['body'] and '1月制度.txt' not in reviews[1]['body']


def test_unnumbered_statistics_accept_one_explicit_combined_report_without_dropping_a_question():
    from app.agents.task_review import independent_period_questions
    question = '2026-01金额合计是多少？2026-02金额合计是多少？'
    assert len(independent_period_questions(question + '不要生成图表，请把以上两项结果合并成一份PDF报告。')) == 2
    assert independent_period_questions(question + '为什么会增长？生成一份PDF报告。') == []
    assert len(independent_period_questions(question + '分别生成两份PDF报告。')) == 2
    assert len(independent_period_questions('2026-01金额合计是多少？2026-01金额平均值是多少？')) == 2
    from app.agents.task_review import report_delivery
    assert report_delivery('分别说明两项统计结果，生成一份PDF报告') == 'combined'


def test_numbered_report_tail_is_not_part_of_the_final_calculation_or_heading():
    from langchain_core.messages import AIMessage, HumanMessage
    from app.agents.orchestrator import route_main
    from app.agents.planner import build_task_plan
    from app.agents.task_review import REPORT_TITLE, independent_period_questions, question_items, report_delivery
    from app.tools.excel import filter_explicit_categories

    title = "双期费用报告"
    first = "2026-11-02至2026-11-08，按费用类别汇总已支付金额（元），给出合计和记录数"
    second = "2026-11-09至2026-11-15，按费用类别汇总金额（元），给出合计和记录数"
    final_filter = "仅统计状态为「已支付」，仅统计费用类别为「销售」"
    question = (f"① {first}。\n② {second}。{final_filter}。\n"
                f"请把以上结果合并成一份 PDF 报告，标题是「{title}」。不生成图表。")
    items = [("①", first), ("②", f"{second}。{final_filter}")]
    assert question_items(question) == independent_period_questions(question) == items
    assert independent_period_questions(REPORT_TITLE.sub("", question)) == items
    assert (report_delivery(question), REPORT_TITLE.search(question)[1]) == ("combined", title)
    rows = pd.DataFrame({"发生日期": ["2026-11-11"] * 3, "费用类别": ["销售", "销售", "运营"],
                         "状态": ["已支付", "待支付", "已支付"], "金额（元）": [1450, 9000, 1150]})
    assert filter_explicit_categories(rows, items[1][1])["金额（元）"].tolist() == [1450]
    state = {"messages": [HumanMessage(content=question), AIMessage(content="")],
             "plan": build_task_plan(question), "data_filename": "费用.csv", "worker_results": {"data": "已计算"}}
    routed = route_main(state, {"configurable": {"declared_lane": "report"}})
    assert [step.node for step in routed if hasattr(step, "node")] == ["export"]


def test_multi_report_clarifies_before_dispatching_an_export():
    from app.agents.orchestrator import _initial_execution_state, main_agent_node, route_main
    q = '①2026-01金额合计是多少？②2026-02金额合计是多少？生成PDF报告。'
    state = _initial_execution_state(q, thread_id='clarify', user={},
        request_id='clarify', trace_id='clarify', task_id='clarify')
    update = main_agent_node(state)
    state['messages'] += update.pop('messages')
    state.update(update)
    assert '一份' in state['final_answer'] and '分别' in state['final_answer']
    assert route_main(state) == 'synthesize'
    assert not state['messages'][-1].tool_calls
    state['messages'][0].content = '请分析数据文件《合成验收.csv》。用户问题：' + q
    assert route_main(state) == 'synthesize'
    state['messages'][0].content = q.replace('生成PDF报告', '分别生成三份PDF报告')
    assert '份数' in main_agent_node(state)['final_answer']


def test_named_question_followup_changes_only_that_question_and_keeps_version():
    from app.agents.task_review import review_context, independent_period_questions
    q = '①2026-01金额合计是多少？②2026-02金额合计是多少？③2026-03金额平均值是多少？'
    prior = review_context(q, '费用.csv', {}, {'version_id': 'v1', 'sha256': 'original'})
    revised = review_context('把第二题改为2026-04的金额平均值是多少，其他不变，不生成图或报告。',
        '费用.csv', prior, {'version_id': 'v2', 'sha256': 'new'})
    items = independent_period_questions(revised['analysis_question'])
    assert items[0] == independent_period_questions(q)[0]
    assert '2026-04' in items[1][1] and '平均值' in items[1][1]
    assert items[2] == independent_period_questions(q)[2]
    assert revised['version_id'] == 'v1' and revised['sha256'] == 'original'
    unclear = review_context('把第五题改为2026-04的金额合计', '费用.csv', prior, {})
    assert 'clarification' in unclear and unclear['analysis_question'] == q


def test_mixed_questions_keep_policy_and_calculation_tasks_separate():
    from app.agents.task_review import scoped_question_items
    q = '①制度要求几天内提交凭证？②2026-01金额合计是多少？③为什么金额增加？不要生成图或报告。'
    items = scoped_question_items(q)
    assert [(x[0], x[2]) for x in items] == [('①', 'doc'), ('②', 'data'), ('③', 'explanation')]
    assert '制度' not in items[1][1] and '2026-01' not in items[0][1]
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    state = _initial_execution_state(q, thread_id='mixed', user={'data_filename': '费用.csv'},
        request_id='mixed', trace_id='mixed', task_id='mixed')
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['data']}, 'id': 'mixed-dispatch'}]))
    assert {s.node for s in route_main(state) if hasattr(s, 'node')} == {'data', 'doc'}


@pytest.mark.parametrize('change, expected', [
    ('只把第二题的期间改为2026-04，其他不变', ('2026-04', '已支付', '中位数乘2')),
    ('把第二题改为2026-04金额中位数乘2，仅统计已批准，其他不变，不生成图或报告',
     ('2026-04', '已批准', '中位数乘2')),
    ('把第二题的状态改为仅统计已批准，其他不变', ('2026-02', '已批准', '中位数乘2')),
])
def test_targeted_followup_preserves_complete_complex_conditions(change, expected):
    from app.agents.task_review import review_context, question_items
    q = '①制度要求几天内提交凭证？②2026-02金额中位数乘2，仅统计已支付？③2026-03金额合计是多少？'
    prior = review_context(q, '费用.csv', {}, {'version_id': 'v1', 'sha256': 'original'})
    changed = review_context(change, '费用.csv', prior, {'version_id': 'v2', 'sha256': 'new'})
    before, after = question_items(q), question_items(changed['analysis_question'])
    assert 'clarification' not in changed
    assert before[0] == after[0] and before[2] == after[2]
    assert all(value in after[1][1] for value in expected)
    if '已批准' in expected:
        assert '已支付' not in after[1][1]
    assert changed['version_id'] == 'v1' and changed['sha256'] == 'original'


def test_rewriting_one_statistic_does_not_remove_its_department_or_threshold():
    from app.agents.task_review import review_context, question_items
    original = '①2026-01金额合计？②2026-02金额中位数乘2，部门为研发，金额超过100，仅统计已支付？'
    prior = review_context(original, '费用.csv', {}, {'version_id': 'v1'})
    revised = review_context('第二题改为2026-04金额平均值，其他条件不变', '费用.csv', prior, {})
    assert 'clarification' not in revised
    second = question_items(revised['analysis_question'])[1][1]
    assert all(part in second for part in ('2026-04', '平均值', '部门为研发', '金额超过100', '已支付'))


@pytest.mark.parametrize("refusal", ["", "别画图。", "别生成柱状图。", "别图表。"])
def test_chart_dispatch_distinguishes_category_from_an_explicit_refusal(refusal):
    from langchain_core.messages import AIMessage, HumanMessage
    from app.agents.orchestrator import route_main

    question = ("2026-11-09至2026-11-15，仅统计状态为已支付的记录，按费用类别汇总金额（元），"
                "给出合计和记录数，生成费用类别柱状图。不生成报告。" + refusal)
    state = {"messages": [HumanMessage(content=question), AIMessage(content="")],
             "data_filename": "费用.csv", "plan": [{"worker": "data"}, {"worker": "chart"}],
             "worker_results": {"data": "合计2600元"}}
    routed = route_main(state, {"configurable": {"declared_lane": "analysis"}})
    dispatched = [step.node for step in routed if hasattr(step, "node")]
    assert dispatched == ([] if refusal else ["chart"])


def test_explicit_mindmap_structure_without_lookup_does_not_run_a_speculative_analysis():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    question = ('生成思维导图：中心“企业工作”，分支“经营分析”和“成果交付”。'
                '仅按这些内容生成图片，不需要查询资料或生成PDF。')
    state = _initial_execution_state(question, thread_id='mindmap-only', user={},
        request_id='mindmap-only', trace_id='mindmap-only', task_id='mindmap-only')
    state['plan'] = [{'worker': 'data'}, {'worker': 'chart'}]
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['data', 'chart']}, 'id': 'mindmap-call'}]))
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['chart']
    state['worker_results'] = {'chart': '已生成真实图片'}
    assert route_main(state) == 'reflect'
    state['worker_results'] = {}
    state['data_filename'] = '已选经营表.csv'
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['data']


def test_alert_metadata_is_not_a_filter_or_a_policy_review_request():
    from app.agents.task_review import alert_task_question, is_review_question
    question = ('按月份汇总金额（元）与记录数，说明需核对资料，生成PDF报告。'
        '\n\n提醒编号：24；状态：还没人处理'
        '\n\n已有分析：主要构成2026-06 600；2026-05 500。'
        '\n\n触发规则：月度提醒；条件：大于 1000')
    intent = alert_task_question(question, {'alert_id': 24})
    assert intent == question.split('\n\n提醒编号：')[0]
    assert not is_review_question(intent)
    assert alert_task_question(question, {}) == question
    explicit = '仅统计金额（元）大于300的记录，核查制度并导出PDF。'
    assert alert_task_question(explicit + '\n\n提醒编号：24', {'alert_id': 24}) == explicit
    assert is_review_question(explicit)


def test_alert_report_does_not_retrieve_current_tables_as_historical_evidence():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    question = ('按月份汇总金额（元）与记录数，说明需核对资料，生成月度趋势图和PDF报告。'
        '\n\n提醒编号：24\n\n已有分析：未提供业务原因证据，请核对业务材料。\n\n触发规则：月度提醒；条件：大于 1000')
    state = _initial_execution_state(question, thread_id='alert-report',
        user={'data_filename': '费用.csv', 'data_context': {'alert_id': 24, 'version_id': 'v1'}},
        request_id='alert-report', trace_id='alert-report', task_id='alert-report')
    state['plan'] = [{'worker': 'doc'}, {'worker': 'data'}, {'worker': 'chart'}]
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['doc']}, 'id': 'alert-call'}]))
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['data']
    state['worker_results'] = {'data': '合计2100'}
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['chart']
    state['worker_results']['chart'] = '真实图表'
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['export']


def test_refusing_a_report_does_not_turn_a_query_into_a_full_table_summary():
    from app.agents.task_review import table_summary_intent
    assert not table_summary_intent('按金额降序取前2条数据，不生成图表，不生成报告。')
    assert not table_summary_intent('统计金额的中位数，不生成报告。')
    assert table_summary_intent('金额超过300的记录数，不生成图或报告。')
    assert table_summary_intent('按部门合计金额，生成PDF报告。')


def test_joint_review_keeps_document_versions_until_explicit_new_task():
    from app.agents.task_review import review_context
    first = review_context('2026-10-01至2026-10-10，仅统计已支付，核查制度', '费用.csv', {},
        {'version_id': 'data-v1'}, documents=[{'filename': '制度.pdf', 'version_id': '1'}])
    assert '仅依据以下文件' not in first['analysis_question']
    followup = review_context('解释这个数', '费用.csv', first, {'version_id': 'data-v1'},
        documents=[{'filename': '制度.pdf', 'version_id': '2'}])
    assert followup['requested_documents'] == first['requested_documents']
    first['policy_sources'] = [{'source_name': '制度.pdf', 'version_id': '1'}]
    cleared = review_context('解释这个数', '费用.csv', first, {'version_id': 'data-v1'}, documents=[])
    assert cleared['requested_documents'] == [] and 'policy_sources' not in cleared
    assert '仅统计已支付' in cleared['analysis_question']
    renewed = review_context('重新发起核查，2026-10-01至2026-10-10', '费用.csv', first,
        {'version_id': 'data-v2'}, documents=[{'filename': '制度.pdf', 'version_id': '2'}])
    assert renewed['requested_documents'][0]['version_id'] == '2'


def test_explicit_period_excludes_other_dates_before_totals():
    from app.tools.excel import filter_explicit_categories
    frame = pd.DataFrame({'发生日期': ['2026-10-01', '2026-10-02', '2026-10-03', '2026-10-05', '2026-10-06'],
                          '状态': ['已支付', '已支付', '已批准', '待审批', '已支付'],
                          '金额': [120, 80, 300, 200, 420]})
    result = filter_explicit_categories(frame, '2026-10-02至2026-10-05，仅统计已批准或已支付的金额')
    assert result['金额'].sum() == 380
    assert len(result) == 2
    assert '2026-10-02' in result.attrs['filter_note']
    assert result.attrs['filter_note'].count('状态仅包含已批准、已支付') == 1


def test_selected_file_total_is_an_operation_not_an_unknown_category():
    from app.tools.excel import filter_explicit_categories
    import pytest
    frame = pd.DataFrame({'部门': ['财务部', '财务部'], '金额（元）': [100, 200]})
    for question in ('仅计算所选文件的金额合计，导出PDF', '仅统计当前选中的数据的金额合计'):
        assert filter_explicit_categories(frame, question)['金额（元）'].sum() == 300
    with pytest.raises(ValueError):
        filter_explicit_categories(frame, '仅统计部门为不存在的部门')


def test_invalid_or_ambiguous_period_never_silently_sums_all_rows():
    from app.tools.excel import filter_explicit_categories
    frame = pd.DataFrame({'发生日期': ['2026-10-01', '无法识别'], '金额': [120, 80]})
    with pytest.raises(ValueError, match='日期'):
        filter_explicit_categories(frame, '2026-10-01至2026-10-05，按部门汇总金额')


def test_month_column_keeps_independent_question_totals():
    from app.agents.task_review import independent_period_questions
    from app.tools.excel import filter_explicit_categories
    frame = pd.DataFrame({'月份': ['2026-01', '2026-01', '2026-02', '2026-03'],
                          '报销金额': [1200, 800, 2450, 2900]})
    question = '不要生成图或报告：①2026-01报销金额合计多少？②2026-02报销金额合计多少？③2026-03报销金额合计多少？'
    totals = [filter_explicit_categories(frame, item)['报销金额'].sum()
              for _, item in independent_period_questions(question)]
    assert totals == [2000, 2450, 2900]
    with pytest.raises(ValueError, match='月度|精度'):
        filter_explicit_categories(frame, '2026-01-15至2026-02-10报销金额合计')


def test_question_marks_separate_explicit_period_statistics_without_numbering():
    from app.agents.task_review import independent_period_questions
    from app.tools.excel import filter_explicit_categories
    question = '2026-01的金额（元）合计是多少？2026-02的金额（元）合计是多少？不要生成图表或报告。'
    items = independent_period_questions(question)
    assert len(items) == 2
    frame = pd.DataFrame({'月份': ['2026-01', '2026-02'], '金额（元）': [100, 200]})
    assert [filter_explicit_categories(frame, item)['金额（元）'].sum() for _, item in items] == [100, 200]
    for ambiguous in ['2026-01和2026-02金额合计是多少？', '2026-01多少？2026-02多少？',
            '①2026-01金额合计多少？2026-02金额合计多少？',
            '仅统计已支付，2026-01金额合计多少？2026-02金额合计多少？',
            '2026-01金额合计多少？为什么？2026-02金额合计多少？']:
        assert independent_period_questions(ambiguous) == []


def test_numeric_months_are_calendar_months_and_mixed_precision_is_rejected():
    from app.tools.excel import filter_explicit_categories
    numeric = pd.DataFrame({'月份': [202601, 202602], '金额': [100, 200]})
    selected = filter_explicit_categories(numeric, '2026-01金额合计')
    assert selected['金额'].sum() == 100
    from app.agents.tools import _report_data_facts
    facts = _report_data_facts('月份.csv', selected, '汇总统计')
    assert facts['observed_period'].startswith('2026-01')
    assert [metric['column'] for metric in facts['metrics']] == ['金额']
    mixed = pd.DataFrame({'月份': ['2026-01', '2026-02-15'], '金额': [100, 200]})
    with pytest.raises(ValueError, match='月度|精度'):
        filter_explicit_categories(mixed, '2026-01-15至2026-02-20金额合计')


def test_missing_requested_metric_never_becomes_another_metric():
    from app.agents.tools import _report_data_facts
    frame = pd.DataFrame({'月份': ['2026-05'], '部门': ['财务'], '报销金额': [3350]})
    with pytest.raises(ValueError, match='预算金额'):
        _report_data_facts('报销.csv', frame, '2026-05预算金额合计多少？')
    assert _report_data_facts('报销.csv', frame, '按部门合计报销金额')['metrics'][0]['sum'] == 3350
    business = pd.DataFrame({'收入': [100], '利润': [30]})
    assert len(_report_data_facts('经营.csv', business, '收入和利润合计')['metrics']) == 2
    with pytest.raises(ValueError, match='预算'):
        _report_data_facts('经营.csv', business, '收入和预算合计')


@pytest.mark.parametrize('prefix', ['这份数据中', '所选表格里'])
def test_source_reference_is_not_part_of_the_requested_metric(prefix):
    from app.agents.tools import _report_data_facts
    frame = pd.DataFrame({'金额（元）': [10, 20, 5], '利润': [1, 2, 3]})
    facts = _report_data_facts('费用.csv', frame, f'请统计{prefix}金额合计')
    assert [(item['column'], item['sum']) for item in facts['metrics']] == [('金额（元）', 35)]
    with pytest.raises(ValueError, match='预算金额'):
        _report_data_facts('费用.csv', frame, f'请统计{prefix}预算金额合计')
    frame = pd.DataFrame({'收入': [10], '其他收入': [999]})
    assert [item['column'] for item in _report_data_facts('经营.csv', frame, '收入合计')['metrics']] == ['收入']


def test_calculation_scope_preserves_actual_period_unit_and_row_count():
    from app.agents.tools import _calculation_scope
    from app.tools.excel import filter_explicit_categories
    frame = pd.DataFrame({'月份': ['2026-01', '2026-02'], '收入（万元）': [20, 30]})
    selected = filter_explicit_categories(frame, '2026-01收入合计')
    scope = _calculation_scope(selected, '2026-01收入合计')
    assert scope['period'] == '2026-01（月份）'
    assert scope['period_kind'] == 'requested'
    assert scope['rows'] == 1 and scope['units'] == [{'column': '收入（万元）', 'unit': '万元'}]
    assert scope['filter'] == selected.attrs['filter_note']
    unrestricted = _calculation_scope(frame, '收入合计')
    assert unrestricted['period_kind'] == 'observed'
    assert unrestricted['period'].startswith('未限定期间；数据覆盖2026-01')
    annotated = pd.DataFrame({'年月': ['2026-01', '2026-02'], '收入（不含税）': [20, 30]})
    scope = _calculation_scope(annotated, '收入合计')
    assert scope['period'].startswith('未限定期间；数据覆盖2026-01')
    assert scope['units'][0]['unit'] == '单位未标注'


def test_current_graph_request_identity_is_not_guessed_for_unmatched_history():
    from app.api.v1.chat import _attach_current_request
    from app.agents.contracts import Principal
    principal = Principal.from_user({'username': 'scope-user', 'role': 'manager', 'department': 'finance'})
    messages = [{'role': 'assistant', 'content': '已完成2000'}]
    saved = {'principal': principal, 'request_id': 'req-known', 'final_answer': '已完成2000'}
    assert _attach_current_request(messages, saved, principal)[-1]['request_id'] == 'req-known'
    assert 'request_id' not in _attach_current_request(messages, {**saved, 'final_answer': '另一个结果'}, principal)[-1]
    assert 'request_id' not in _attach_current_request(messages, {**saved, 'principal': {'user_id': 'other'}}, principal)[-1]


def test_pending_report_restores_the_verified_calculation_request_only():
    from app.api.v1.chat import _attach_current_request
    from app.agents.contracts import Principal
    principal = Principal.from_user({'username': 'scope-user', 'role': 'manager', 'department': 'finance'})
    messages = [{'role': 'assistant', 'content': '合计2000'}]
    saved = {'principal': principal, 'request_id': 'req-pending', 'final_answer': '',
             'agent_results': {'data': {'request_id': 'req-pending', 'answer': '合计2000'}}}
    assert _attach_current_request(messages, saved, principal, pending_request_id='req-pending')[-1]['request_id'] == 'req-pending'
    assert 'request_id' not in _attach_current_request(messages, saved, principal, pending_request_id='req-other')[-1]
    assert 'request_id' not in _attach_current_request([{'role': 'assistant', 'content': '旧结果'}], saved, principal, pending_request_id='req-pending')[-1]


def test_unrelated_empty_condition_does_not_cancel_absolute_output_refusal():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    state = _initial_execution_state('分析经营变化，不要生成图或报告；如果费用为空请说明无数据。',
        thread_id='conditional', user={'data_filename': '费用.csv'},
        request_id='conditional', trace_id='conditional', task_id='conditional')
    state['worker_results'] = {'data': '已分析'}
    state['agent_results'] = {'data': {'evidence': [{'source_type': 'dataset', 'metadata': {'row_count': 5}}]}}
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['data', 'chart', 'export']}, 'id': 'conditional-call'}]))
    assert route_main(state) == 'reflect'


@pytest.mark.parametrize('prohibition', ['不要生成图或报告', '不生成图表或报告', '无需生成图表和PDF'])
def test_negated_outputs_do_not_route_to_report_or_dispatch_exports(prohibition):
    from langchain_core.messages import AIMessage
    from app.agents.nodes import classify_route
    from app.agents.orchestrator import _initial_execution_state, route_main
    question = f'请计算2026-01报销金额合计，{prohibition}。'
    assert classify_route(question).lane == 'analysis'
    state = _initial_execution_state(question, thread_id='negative-output',
        user={'data_filename': '费用.csv'}, request_id='negative', trace_id='negative', task_id='negative')
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['data', 'chart', 'export']}, 'id': 'negative-call'}]))
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['data']
    # A default/selected report lane must not re-add an explicitly refused action.
    config = {'configurable': {'declared_lane': 'report'}}
    assert [step.node for step in route_main(state, config) if hasattr(step, 'node')] == ['data']


def test_finished_calculation_is_not_retried_for_refused_outputs():
    from langchain_core.messages import HumanMessage
    from app.agents.nodes import reflect_node
    result = reflect_node({'messages': [HumanMessage(content='合计多少？不要生成图或报告。')],
                           'final_answer': '合计为2000，单位未标注。'})
    assert result['redo'] is False


def test_numbered_policy_followup_dispatches_without_model_and_keeps_its_limit(monkeypatch):
    from types import SimpleNamespace

    from langchain_core.messages import AIMessage, HumanMessage
    from app.agents import orchestrator
    from app.agents.nodes import reflect_node
    from app.agents.task_review import review_context

    question = ('1. 2026-11-02至2026-11-08 已支付的金额合计多少元？\n'
                '2. 2026-11-09至2026-11-15 已支付的金额合计多少元？\n'
                '3. 这两个区间的差旅分别适用哪一版提交时限？')
    followup = '只修改第2问，改为只统计销售类别的已支付记录，第1问和第3问条件都保持原样。'
    dataset = {'version_id': 'sheet:v1', 'sha256': 'sheet-original'}
    prior = review_context(question, '费用.csv', {}, dataset,
                           documents=[{'filename': '差旅制度.txt', 'version_id': '2'}])
    context = review_context(followup, '费用.csv', prior, dataset)
    state = {'data_filename': '费用.csv', 'task_context': context,
             'messages': [HumanMessage(content=followup)]}
    config = {'configurable': {'declared_lane': 'analysis'}}
    model_calls = []

    def invoke(*args, **kwargs):
        model_calls.append(args)
        return AIMessage(content='调用了自由回答模型。')

    monkeypatch.setattr(orchestrator, 'main_model', SimpleNamespace(invoke=invoke))
    state['messages'] += orchestrator.main_agent_node(state, config)['messages']
    assert not model_calls
    assert {step.node for step in orchestrator.route_main(state, config) if hasattr(step, 'node')} == {'data', 'doc'}
    state['agent_results'] = {
        'data': {'status': 'success', 'evidence': [{'source_type': 'calculation'}]},
        'doc': {'status': 'success', 'evidence': [{'source_type': 'document'}]},
    }
    state['worker_results'] = {
        'doc': '3. 两期分别适用 7 天和 10 天。台账无法证明提交时间。',
        'data': '1. 合计 2,000 元。\n\n2. 销售类别合计 1,450 元。',
    }
    state['messages'] += orchestrator.main_agent_node(state, config)['messages']
    assert not model_calls
    assert orchestrator.route_main(state, config) == 'reflect'
    assert reflect_node(state, config)['redo'] is False
    state['agent_results']['doc']['evidence'] = []
    assert reflect_node(state, config)['redo'] is True
    state['agent_results'].pop('doc')
    assert reflect_node(state, config)['redo'] is True

    state['task_context'] = {**context, 'execution_question': followup + '并导出PDF。'}
    clarification = orchestrator.main_agent_node(state, config)
    assert '合成一份PDF' in clarification['final_answer']
    assert not clarification['messages'][0].tool_calls


def test_chart_refusal_keeps_requested_pdf_export():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    state = _initial_execution_state('报销金额合计，导出PDF，不生成图表。', thread_id='pdf-only',
        user={'data_filename': '费用.csv'}, request_id='pdf', trace_id='pdf', task_id='pdf')
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['data', 'chart', 'export']}, 'id': 'pdf-call'}]))
    dispatched = [step.node for step in route_main(state) if hasattr(step, 'node')]
    assert 'chart' not in dispatched and 'export' in dispatched


def test_requested_pdf_brief_is_still_exported_after_calculation():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    state = _initial_execution_state('2026-01报销金额合计，生成一份PDF简报，不要生成图表。',
        thread_id='brief', user={'data_filename': '费用.csv'},
        request_id='brief', trace_id='brief', task_id='brief')
    state['worker_results'] = {'data': '已完成金额计算'}
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['export']}, 'id': 'brief-call'}]))
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['export']


def test_same_table_new_receipt_drops_previous_total_and_report():
    from app.agents.task_review import review_context
    first = review_context('请统计这张表的费用金额合计。', '费用.csv', {}, {'version_id': 'v1'})
    first['report_body'] = '合计 11183'
    for question in ('请查询单据号 060019 的费用金额。', '新问题，解释费用扣除规则。', '只看销售部的金额合计是多少？'):
        second = review_context(question, '费用.csv', first, {'version_id': 'v2'})
        assert second['analysis_question'] == question and second['version_id'] == 'v2'
        assert 'report_body' not in second


def test_anomaly_template_executes_even_if_the_model_only_describes_a_plan():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    from app.agents.task_review import table_summary_intent
    question = ('请列出明显异常的记录、判断依据和核查建议，区分事实和推测。'
                '请注明文件版本、时间和单位，缺少信息时请说明，不编造数值。')
    state = _initial_execution_state(question, thread_id='check', user={}, request_id='check',
                                     trace_id='check', task_id='check')
    state['data_filename'] = '费用.csv'
    state['messages'].append(AIMessage(content='我将进行分析。'))
    assert [x.node for x in route_main(state) if hasattr(x, 'node')] == ['data']
    assert table_summary_intent(question)


def test_amount_exception_distinguishes_blank_zero_and_reversal():
    import json
    from app.agents.tools import _query_values
    from app.agents.table_audits import table_audit_answer, table_audit_intent
    frame = pd.DataFrame({'单据号': ['007','012','019','020'], '费用金额': [0, None, -420, 189],
                          '事项': ['领用','领用','冲销','领用'], '原事项编号': [None, None, 'WL-009', None]})
    kind = table_audit_intent('请检查费用金额异常，说明零元、缺失和冲销。')
    assert kind == 'amount_exceptions'
    result = table_audit_answer(kind, frame)
    for tag, label in [('007','零金额'), ('012','未填写'), ('019','WL-009')]:
        assert any(tag in line and label in line for line in result.splitlines())
    assert '020' not in result and '-420' in result
    raw = {'rows': frame.to_dict('records'), 'missing': [pd.NA, pd.NaT]}
    saved = json.loads(json.dumps(_query_values(raw), allow_nan=False))
    assert saved['missing'] == [None, None]
    assert [r['费用金额'] for r in saved['rows']] == [0, None, -420, 189]


def test_review_followup_keeps_input_version_and_original_filters():
    from app.agents.task_review import review_context
    first = review_context('2026-10-02至2026-10-05，仅统计已批准或已支付，按部门汇总金额并核查制度',
                           '费用.csv', {}, {'version_id': 'fees:v1', 'sha256': 'abc'})
    following = review_context('为什么是这个数？生成核查PDF', '费用.csv', first,
                               {'version_id': 'fees:v2', 'sha256': 'def'})
    assert following['version_id'] == 'fees:v1'
    assert following['analysis_question'] == first['analysis_question']


@pytest.mark.parametrize('change', ['只统计已支付', '仅计算已支付', '只保留已支付', '改读工作表「费用明细」'])
def test_partial_scope_change_preserves_other_conditions(change):
    from app.agents.task_review import review_context
    original = '2026-10-02至2026-10-05，仅统计已批准或已支付，按部门汇总金额并核查制度'
    prior = review_context(original, '费用.xlsx', {}, {'version_id': 'v1'})
    revised = review_context(change, '费用.xlsx', prior, {'version_id': 'v2'})
    assert '2026-10-02至2026-10-05' in revised['analysis_question']
    assert '按部门汇总金额' in revised['analysis_question']
    if '工作表' in change:
        assert '已批准或已支付' in revised['analysis_question']
    else:
        assert '已批准' not in revised['analysis_question']
    assert revised['version_id'] == 'v1'


def test_date_followup_replaces_single_day_without_dropping_status_or_group():
    from app.agents.task_review import review_context
    from app.tools.excel import filter_explicit_categories

    fee_rows = pd.DataFrame({
        "发生日期": ["2026-12-01", "2026-12-02", "2026-12-02", "2026-12-03"],
        "费用类别": ["运营", "销售", "运营", "销售"], "状态": ["已支付", "未支付", "已支付", "已支付"],
        "金额（元）": [120, 9000, 180, 220],
    })
    version = {"version_id": "fees:v1"}
    context = review_context("2026-12-01，按费用类别汇总金额，仅统计状态为已支付的记录",
                             "费用.csv", {}, version)
    for period, expected in (("2026年12月1日", [120]), ("2026-12-01至2026-12-01", [120]),
                             ("2026-12-02至2026-12-02", [180])):
        context = review_context(period + "，重新统计", "费用.csv", context, version)
        question = context["analysis_question"]
        assert "按费用类别汇总金额" in question
        assert filter_explicit_categories(fee_rows, question)["金额（元）"].tolist() == expected
    repeated_scope = review_context('2026-12-03，仅统计状态为已支付的记录，按费用类别汇总金额',
                                    '费用.csv', context, version)['analysis_question']
    assert repeated_scope.count('仅统计') == 1
    assert filter_explicit_categories(fee_rows, repeated_scope)['金额（元）'].tolist() == [220]


def test_date_followup_preserves_dates_in_selected_filename_and_report_title():
    from app.agents.task_review import review_context
    from app.tools.excel import filter_explicit_categories

    filename = "2026年12月1日费用.csv"
    title = "标题是「2026年12月1日费用」"
    version = {"version_id": "fees:v1"}
    first = review_context(f"用《{filename}》统计2026-12-01的金额，{title}", filename, {}, version)
    context = review_context("改到2026-12-02", filename, first, version)
    question = context["analysis_question"]
    rows = pd.DataFrame({"发生日期": ["2026-12-01", "2026-12-02"], "金额（元）": [120, 180]})
    assert filename in question and title in question
    assert filter_explicit_categories(rows, question, source_filename=filename)["金额（元）"].tolist() == [180]


def test_complete_period_questions_keep_each_scope_in_a_followup():
    from app.agents.task_review import independent_period_questions, review_context

    version = {"version_id": "fees:v1"}
    context = review_context("2026-12-01，按费用类别汇总金额", "费用.csv", {}, version)
    followup = ("①2026-12-02至2026-12-02按费用类别合计金额。"
                "②2026-12-03至2026-12-03按费用类别合计金额。生成一份PDF报告。")
    context = review_context(followup, "费用.csv", context, version)
    assert len(independent_period_questions(context["analysis_question"])) == 2
    revised = review_context("把日期改成2026-12-04", "费用.csv", context, version)
    assert "哪一题" in revised["clarification"]
    assert revised["analysis_question"] == context["analysis_question"]


def test_policy_identity_does_not_depend_on_file_title():
    from app.agents.task_review import policy_identity
    assert policy_identity([{'source_name': '报销办法.pdf', 'version_id': '2',
                             'index_version_id': 'idx2'}])[0]['source_name'] == '报销办法.pdf'


def test_deleted_policy_quote_is_withheld_from_history(monkeypatch):
    from app.api.v1 import chat
    from app.storage.calculations import calculation_storage
    from app.agents.contracts import Principal
    monkeypatch.setattr(chat, '_history_catalog_rows', lambda: [])
    monkeypatch.setattr(calculation_storage, 'session_access_denied', lambda *a: False)
    rows, withheld = chat._history_scope_face([{'role': 'assistant',
        'content': '依据：《报销办法.pdf》；制度原文：秘密条款。'}],
        Principal.from_user({'id': 'f', 'role': 'manager', 'department': 'finance'}), 's')
    assert withheld == 1 and '秘密条款' not in rows[0]['content']


def test_review_does_not_append_unfiltered_table_quotes_as_calculation_basis():
    from app.agents.nodes import _cited_caliber_fragments
    state = {'task_context': {'filename': '费用.csv'}, 'agent_results': {'doc': {'evidence': [{
        'source_name': '费用.csv', 'provenance_status': 'verified', 'permission_checked': True,
        'excerpt': '筛选外原文记录120'}]}}}
    assert _cited_caliber_fragments(state) == []


def test_policy_review_quotes_original_and_never_calls_approval_tiers_a_limit():
    from app.agents.task_review import policy_review_text
    documents = [{'source_name': '现行制度.pdf', 'version_id': 'doc:2', 'source_id': '现行制度.pdf#chunk=0',
                  'excerpt': '版本：V2；生效日：2026-10-01。\n费用发生日期自2026-10-01起采用本版。\n一、材料：费用明细、原始凭证、业务用途说明和相关批准记录。\n二、提交期限：费用发生后10个工作日内提交。\n三、金额不超过500元（含500元）：部门经理审批。\n六、批准只表示审批完成，不表示已经付款。'}]
    text = policy_review_text(documents, period='2026-10-02 至 2026-10-05', unit_known=False)
    assert '10个工作日' in text and 'doc:2' in text and '现行制度.pdf' in text
    assert '原始凭证' in text and '提交日期' in text and '单位' in text
    assert '补齐单位' not in text
    assert '全面合规' in text and '无法判断' in text
    assert '符合标准' not in text and '报销上限500' not in text
    assert '已核验：本次授权数据' not in text
    assert '0条' in policy_review_text(documents, period='2026-10-02至2026-10-05', verified_rows=0)


def test_explicit_status_change_replaces_prior_status_equals_phrase():
    from app.agents.task_review import _revise_question_item, review_context
    prior = review_context('2026-10-02至2026-10-05，状态为已批准，按部门汇总', '费用.csv', {}, {'version_id': 'v1'})
    revised = review_context('改为仅计算已支付记录', '费用.csv', prior, {'version_id': 'v2'})
    assert '状态为已批准' not in revised['analysis_question']
    assert '仅计算已支付记录' in revised['analysis_question']
    assert '2026-10-02至2026-10-05' in revised['analysis_question']
    numbered = _revise_question_item('仅统计状态为已批准的记录，按部门汇总', '仅统计状态为已支付的记录')
    assert numbered == '仅统计状态为已支付的记录，按部门汇总'


def test_policy_evidence_keeps_actual_hit_version():
    from app.agents.evidence import new_evidence_bag, record_document_hits
    bag = new_evidence_bag()
    record_document_hits(bag, query='制度', hits=[{'source': '制度.pdf', 'content': '条款',
                         'chunk_index': 3, 'version': 2, 'index_version_id': 'idx-2'}])
    assert bag['documents'][0]['version_id'] == '2'
    assert bag['documents'][0]['index_version_id'] == 'idx-2'


def test_report_distinguishes_requested_period_from_observed_dates():
    from app.agents.tools import _report_data_facts
    frame = pd.DataFrame({'发生日期': ['2026-10-03'], '金额': [300]})
    frame.attrs['requested_period'] = '2026-10-02 至 2026-10-05（发生日期）'
    facts = _report_data_facts('费用.csv', frame, '按部门汇总金额')
    assert facts['period'] == frame.attrs['requested_period']
    assert '2026-10-03' in facts['observed_period']


def test_calculated_answer_explains_total_with_filtered_detail():
    from app.agents.tools import _report_data_facts, _verified_data_answer
    facts = _report_data_facts('费用.csv', pd.DataFrame({'申请编号': ['SYN-002'],
        '发生日期': ['2026-10-02'], '部门': ['试用-财务'], '金额': [80], '状态': ['已支付']}), '按部门汇总金额')
    answer = _verified_data_answer([facts])
    assert 'SYN-002' in answer and '2026-10-02' in answer and '已支付' in answer
    assert '80.00' in answer and '1 / 1' in answer


def test_report_preserves_analysis_explanation_limits_and_detail_table():
    from app.agents.tools import _analysis_body_sections
    sections = _analysis_body_sections('### 计算事实\n\n合计200，来自120和80；单位未注明。\n\n'
        '| 编号 | 金额 |\n| --- | --- |\n| F1 | 120 |\n| F2 | 80 |\n\n'
        '### 尚待核实\n\n> 无提交日期，无法判断期限。')
    assert any(s.get('content') == '合计200，来自120和80；单位未注明。' for s in sections)
    assert any(s.get('content') == '无提交日期，无法判断期限。' for s in sections)
    assert next(s for s in sections if s['type'] == 'table')['rows'] == [['F1', '120'], ['F2', '80']]


def test_original_analysis_chart_becomes_report_slot_not_internal_url_text():
    from app.agents.tools import _analysis_body_sections
    sections = _analysis_body_sections('销量合计30。\n\n图表已生成: ![销量（件）](/api/v1/artifacts/abc123/content)')
    assert any(s['type'] == 'chart_slot' for s in sections)
    assert '/api/v1/artifacts/' not in str(sections)
    two = _analysis_body_sections('甲说明\n![甲](/api/v1/artifacts/chartA/content)\n乙说明\n![乙](/api/v1/artifacts/chartB/content)')
    assert [s['artifact_id'] for s in two if s['type']=='chart_slot'] == ['chartA', 'chartB']
    assert [s['type'] for s in two] == ['text','chart_slot','text','chart_slot']


def test_non_expense_report_does_not_sum_identifiers_or_ratios_or_invent_missing_budget():
    from app.agents.tools import _report_data_facts, _verified_report_sections
    frame = pd.DataFrame({'产品': ['甲', '乙'], '销量（件）': [10, 20], '毛利率': [.2, .3],
                          '订单编号': [1001, 1002], '预算销量': [12, 25]})
    facts = _report_data_facts('合成验收-销量.csv', frame, '按产品汇总销量（件）')
    assert [item['column'] for item in facts['metrics']] == ['销量（件）']
    text = str(_verified_report_sections([facts], ''))
    assert '费用汇总' not in text and '费用复核' not in text
    assert '当前材料未提供预算' not in text


def test_report_original_question_does_not_request_a_new_chart_or_analysis():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    state = _initial_execution_state('请将以下已完成的分析原文排版导出为 PDF 报告。\n'
        '分析问题：不生成图表或报告。', thread_id='preserved-report',
        user={'data_filename': '费用.csv'}, request_id='report', trace_id='report', task_id='report')
    state['task_context'] = {'report_body': '已验证200，单位未标注。',
        'execution_question': '请将以下已完成的分析原文排版导出为 PDF 报告。分析问题：不生成图表或报告。'}
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['doc', 'data', 'chart', 'export']}, 'id': 'report-call'}]))
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['export']


def test_retrieved_policy_keeps_index_identity_through_hit_projection():
    from app.rag.retriever import DocumentRetriever
    hits = DocumentRetriever._hit_dicts(None, ['制度正文'], [{'filename': '制度.pdf',
        'index_version_id': 'index-v2', 'content_sha256': 'source-hash'}], 'semantic')
    assert hits[0]['index_version_id'] == 'index-v2'
    assert hits[0]['content_sha256'] == 'source-hash'


def test_review_routing_keeps_original_action_constraints_after_rewrite():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main
    from app.agents.task_review import review_context
    question = '改为仅计算已批准记录，其他条件沿用，导出核查PDF，不生成图表。'
    state = _initial_execution_state('计算已批准记录，生成图表和报告', thread_id='review-actions',
        user={'task_question': question, 'data_filename': '费用.csv'},
        request_id='req-actions', trace_id='trace-actions', task_id='task-actions')
    state['task_context'] = review_context(question, '费用.csv', {}, {'version_id': 'v1'})
    state['worker_results'] = {'doc': '制度依据', 'data': '0条记录'}
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['chart', 'export']}, 'id': 'call-actions'}]))
    dispatched = route_main(state)
    assert [step.node for step in dispatched if hasattr(step, 'node')] == ['export']


MIXED_EXPENSE_QUESTION = (
    '只使用已选择的合成台账和制度，分别回答三个问题。\n'
    '1. 2026-11-02至2026-11-08 已支付的金额合计多少元？\n'
    '2. 2026-11-09至2026-11-15 已支付的金额合计多少元？与上期变化多少，哪个费用类别贡献最大？这能证明实际原因吗？\n'
    '3. 发生在这两个区间的差旅分别适用哪一版提交时限？台账能证明已按时提交吗？'
)


BROWSER_EXPENSE_QUESTION = (
    '请分别编号回答：① 第1期（2026-11-02至2026-11-08），仅统计状态为「已支付」的记录，给出合计；'
    '② 第2期（2026-11-09至2026-11-15），同样仅统计状态为「已支付」的记录，'
    '给出合计、较第1期变化多少，并按费用类别列出各类别金额及变化；'
    '③ 这些数字能否证明业务原因？金额（元），不生成图表。'
)


@pytest.mark.parametrize('baseline, reference, extra, comparable', [
    ('', '与上期', '', True),
    ('第1期', '较第一期', '', True),
    ('第一期', '较第1期', '', True),
    ('', '较第一问', '', True),
    ('第9期', '较第1期', '', False),
    ('第1期', '较第1期', '4. 第一期（2026-10-26至2026-11-01）已支付的金额合计多少元？\n', False),
    ('', '较第4问', '4. 2026-10-26至2026-11-01 已支付的金额合计多少元？\n', False),
    ('第1期', '较第1期和第4期', '', False),
    ('第1期', '较第1期', '', True),
])
def test_mixed_expenses_calculate_both_periods_and_compare_the_same_scope(
    monkeypatch, tmp_path, baseline, reference, extra, comparable
):
    from app.agents.contracts import Principal
    from app.agents.orchestrator import _initial_execution_state, _make_worker_wrapper
    from app.agents.task_review import review_context
    from app.agents import tools
    from app.storage import datasets

    # The actual authorized CSV, filtering and aggregation run through analyze_data.
    # This worker regression does not exercise the SQL calculation-history sink.
    monkeypatch.setattr(tools, '_start_calculation', lambda *args, **kwargs: None)
    monkeypatch.setattr(tools, '_finish_calculation', lambda *args, **kwargs: None)
    filename = '费用.csv'
    path = tmp_path / filename
    path.write_text('发生日期,费用类别,状态,金额（元）\n'
        '2026-11-04,销售,已支付,1000\n2026-11-05,运营,已支付,1000\n'
        '2026-11-11,销售,已支付,1450\n2026-11-12,运营,已支付,1150\n'
        '2026-11-12,销售,待支付,9000\n2026-10-29,销售,已支付,500\n', encoding='utf-8')
    registry = datasets.DatasetRegistry(root=tmp_path, metadata_path=tmp_path / 'registry.json')
    monkeypatch.setattr(datasets, 'dataset_registry', registry)
    principal = Principal.from_user({'id': 'mixed-owner', 'username': 'mixed-owner',
        'role': 'manager', 'department': 'finance'})
    registry.register(path, principal=principal)
    record = registry.get_active_by_filename(filename)
    version = {'version_id': record.version_id, 'sha256': record.content_sha256}
    browser_prompt = baseline == '第1期' and reference == '较第1期' and not extra
    question = (BROWSER_EXPENSE_QUESTION if browser_prompt else
                MIXED_EXPENSE_QUESTION.replace('1. 2026', f'{extra}1. {baseline}2026', 1).replace('与上期', reference))
    state = _initial_execution_state(question, thread_id=tmp_path.name,
        user={'data_filename': filename}, request_id='', trace_id='', task_id='')
    worker = _make_worker_wrapper(None, 'data')
    state['data_context'] = review_context(question, filename, {}, version)
    config = {'configurable': {'principal': principal, 'request_id': f'{tmp_path.name}-first'}}
    answer = worker(state, config)['worker_results']['data']
    assert '2,000.00' in answer and '2,600.00' in answer and '9,000.00' not in answer
    assert ('+600.00' in answer and '+450.00' in answer) == comparable
    assert ('无法确认变化或分组贡献' in answer) != comparable
    assert answer.index('2,600.00') < answer.index('不能单凭金额确认业务原因' if browser_prompt else '无法单独证明业务原因')
    assert '3. 发生在' not in answer

    if extra:
        return
    followup = '只修改第2问，改为只统计销售类别的已支付记录，第1问和第3问条件都保持原样。请保留编号回答。'
    state['data_context'] = review_context(followup, filename, state['data_context'], version)
    assert not state['data_context'].get('clarification')
    config['configurable']['request_id'] = f'{tmp_path.name}-follow'
    first, second = worker(state, config)['worker_results']['data'].split('② ' if browser_prompt else '2. ', 1)
    assert '2,000.00' in first and '1,450.00' in second and '2,600.00' not in second
    assert '费用类别仅包含销售' in second and '运营' not in second
    assert ('+450.00' in second and '1,000.00' in second) == comparable
    assert '仅一个可见分组，无法进行分组比较' not in second


def test_mixed_expenses_cite_applicable_selected_policy_versions(monkeypatch, tmp_path):
    from app.agents.contracts import Principal
    from app.agents.orchestrator import _initial_execution_state, _make_worker_wrapper
    from app.documents import catalog

    monkeypatch.setattr(catalog, 'DOCUMENTS_DIR', str(tmp_path))
    filename = '费用提交制度.txt'
    for version, applies, days, department in (
        (1, '仅适用于2026年11月1日至8日发生的差旅', 7, 'finance'),
        (2, '仅适用于2026年11月9日至15日发生的差旅', 10, 'finance'),
        (3, '自2026年11月16日起生效', 14, 'finance'),
        (4, '仅适用于2026年11月9日至15日发生的差旅', 20, 'hr'),
        (5, '自2026年11月23日起生效', 21, 'finance'),
        (6, '不适用于2026年11月9日至15日发生的差旅', 22, 'finance'),
    ):
        path = tmp_path / f'费用提交制度__v{version}.txt'
        path.write_text(f'费用提交制度。{applies}。差旅报销材料须在费用发生后{days}个自然日内提交。'
                        f'退款发生后{days}个工作日内核对凭证。', encoding='utf-8')
        catalog.record_local_document_version(filename, 1, department, str(path), version, parse_status='ready')

    state = _initial_execution_state(MIXED_EXPENSE_QUESTION, thread_id='mixed-policies',
        user={'data_filename': '费用.csv'}, request_id='', trace_id='', task_id='')
    state['data_context'] = {'filename': '费用.csv', 'analysis_question': MIXED_EXPENSE_QUESTION}
    state['document_selection'] = {'requested_documents': [{'filename': filename, 'version_id': '6'}]}
    principal = Principal.from_user({'id': 'policy-reader', 'username': 'policy-reader',
        'role': 'manager', 'department': 'finance'})
    result = _make_worker_wrapper(None, 'doc')(state, {'configurable': {'principal': principal}})
    answer = result['worker_results']['doc']
    assert '3. 发生在' in answer and '2. 2026' not in answer
    assert all(text in answer for text in ('版本 1', '7个自然日', '版本 2', '10个自然日', '提交日期'))
    assert all(text not in answer for text in ('14个自然日', '20个自然日', '21个自然日', '22个自然日', '工作日', '金额数据'))
    evidence = result['agent_results']['doc']['evidence']
    assert {row['document_version_id'] for row in evidence} == {'1', '2'}
    assert len({row['source_id'] for row in evidence}) == 2
    assert result['data_context']['mixed_report_sources'] == [
        {'source_name': filename, 'version_id': str(version)} for version in (1, 2)]
    assert 'mixed_report_sources' not in state['data_context']

    state['document_selection']['requested_documents'][0]['version_id'] = '3'
    answer = _make_worker_wrapper(None, 'doc')(state, {'configurable': {'principal': principal}})['worker_results']['doc']
    assert '7个自然日' not in answer and '10个自然日' not in answer


def test_selected_policy_does_not_dispatch_for_a_calculation_only_question():
    from langchain_core.messages import AIMessage
    from app.agents.orchestrator import _initial_execution_state, route_main

    question = '2026-11-02至2026-11-08，仅统计状态为「已支付」，按费用类别汇总金额（元），同时给出合计和记录数。'
    state = _initial_execution_state(question, thread_id='selected-table',
        user={'data_filename': '费用.csv'}, request_id='', trace_id='', task_id='')
    state['document_selection'] = {'requested_documents': [{'filename': '制度.txt', 'version_id': '1'}]}
    state['messages'].append(AIMessage(content='', tool_calls=[
        {'name': 'dispatch', 'args': {'workers': ['doc', 'data']}, 'id': 'both'}]))
    assert [step.node for step in route_main(state) if hasattr(step, 'node')] == ['data']
def test_mixed_answer_keeps_question_order_when_policy_returns_first():
    from app.agents.nodes import synthesize
    from app.api.v1.chat import select_final_answer
    from langchain_core.messages import HumanMessage

    question = "1. 第一期金额合计多少元？\n2. 第二期金额合计多少元？\n3. 适用哪一版制度？"
    workers = {"doc": "3. 适用哪一版制度\n\n引用制度第2版。",
               "data": "1. 第一期金额\n\n2,000元。\n\n2. 第二期金额\n\n1,450元。"}
    result = synthesize({"messages": [HumanMessage(content="只调整第2问")],
                         "data_context": {"analysis_question": question}, "worker_results": workers})
    answer = result["final_answer"]
    assert answer.index("1. 第一期") < answer.index("2. 第二期") < answer.index("3. 适用")
    assert select_final_answer(final_answer=answer, worker_results=workers) == answer
