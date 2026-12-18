import pandas as pd
import pytest
from app.common.identity import Principal


def test_alert_calculation_filters_hidden_rows_and_records_unknown_unit():
    from app.insights.alert_evidence import calculate_finding, explain_finding
    frame = pd.DataFrame({'部门': ['财务', '财务', '销售'], '金额': [120, 80, 999],
                          '发生日期': ['2026-10-01', '2026-10-02', '2026-10-02']})
    principal = Principal.from_user({'username': 'fin', 'role': 'manager', 'department': '财务'})
    evidence = calculate_finding(frame, {'id': 7, 'metric': '金额', 'op': 'gt', 'threshold': 150},
        filename='合成验收.csv', dataset_id='dataset-1', version_id='v1', sha256='hash', principal=principal)
    assert evidence['current'] == 200 and evidence['rows'] == 2
    assert evidence['unit'] == '单位未标注'
    assert evidence['contributions'] == [{'label': '财务', 'value': 200.0}]
    assert '999' not in str(evidence)
    assert '阈值提醒' in explain_finding(evidence)
    assert '不判断异常增长或确定原因' in explain_finding(evidence)


def test_version_update_preserves_original_evidence_and_recovery_is_not_manual_close():
    from app.insights.alert_evidence import observation_update
    first = {'version_id': 'v1', 'current': 200, 'breached': True}
    prior = {'evidence': first, 'observations': [first], 'status': 'closed', 'recovered_at': ''}
    update = observation_update(prior, {**first, 'version_id': 'v2', 'current': 100, 'breached': False}, 'now')
    assert update['status'] == 'closed' and update['recovered_at'] == 'now'
    assert [item['version_id'] for item in update['observations']] == ['v1', 'v2']
    assert update['evidence']['current'] == 100


def test_non_additive_alert_metric_is_refused():
    from app.insights.alert_evidence import calculate_finding
    with pytest.raises(ValueError, match='不可直接求和'):
        calculate_finding(pd.DataFrame({'毛利率': [.2, .3]}), {'id': 1, 'metric': '毛利率', 'threshold': .4},
            filename='test.csv', dataset_id='d', version_id='v', sha256='h', principal=None)


def test_previous_period_reuses_filters_and_shows_largest_department_change():
    from app.insights.alert_evidence import calculate_finding, explain_finding
    frame = pd.DataFrame({
        '部门': ['销售部', '运营部', '销售部', '运营部', '销售部'],
        '金额（元）': [1000, 1000, 1450, 1150, 9999],
        '状态': ['已支付'] * 4 + ['待支付'],
        '发生日期': ['2026-11-04', '2026-11-04', '2026-11-11', '2026-11-11', '2026-11-11'],
    })
    rule = {'id': 1, 'metric': '金额（元）', 'threshold': 2500, 'op': 'gt', 'options': {
        'query': '2026-11-09至2026-11-15，仅统计状态为「已支付」', 'group_by': '部门', 'compare_previous': True,
    }}
    evidence = calculate_finding(frame, rule, filename='测试.csv', dataset_id='d', version_id='v1', sha256='h', principal=None)
    prior = evidence['comparison']
    assert evidence['current'] == 2600 and prior['current'] == 2000
    assert prior['period'] == '2026-11-02 至 2026-11-08（发生日期）'
    assert prior['status'] == 'available' and prior['delta'] == 600 and prior['percent_change'] == 30
    assert prior['contributions'][0] == {'label': '销售部', 'current': 1450, 'previous': 1000, 'delta': 450}
    assert [row['金额（元）'] for row in prior['records']] == [1000, 1000]
    explanation = explain_finding(evidence)
    assert '销售部 +450' in explanation
    assert explanation.splitlines()[1].endswith('筛选后 2 行。')


@pytest.mark.parametrize(('previous_dates', 'previous_amounts', 'status', 'delta'), [
    ([], [], 'no_prior_data', None),
    (['2026-01'], [0], 'zero_baseline', 10),
    (['2026-01'], [None], 'no_prior_value', None),
])
def test_previous_period_distinguishes_no_data_zero_and_missing_values(previous_dates, previous_amounts, status, delta):
    from app.insights.alert_evidence import calculate_finding
    frame = pd.DataFrame({'月份': ['2026-02', *previous_dates], '金额（元）': [10, *previous_amounts]})
    evidence = calculate_finding(frame, {'id': 1, 'metric': '金额（元）', 'threshold': 1, 'op': 'gt',
        'options': {'query': '2026-02', 'compare_previous': True}}, filename='test.csv',
        dataset_id='d', version_id='v', sha256='h', principal=None)
    previous = evidence['comparison']
    assert previous['period'] == '2026-01（月份）'
    assert previous['status'] == status and previous.get('delta') == delta
    assert previous.get('percent_change') is None


def test_history_filters_old_versions_before_returning_archived_details(monkeypatch):
    from app.api.v1.alerts import _with_linked_artifacts
    from app.insights import alert_evidence
    from app.storage.artifacts import artifact_registry

    monkeypatch.setattr(artifact_registry, 'list_active', lambda: [])
    monkeypatch.setattr(alert_evidence, 'source_allowed',
                        lambda _principal, row: row['evidence']['version_id'] != 'restricted')
    old = {'version_id': 'restricted', 'comparison': {'records': [{'金额': 999}]}}
    current = {'version_id': 'current', 'comparison': {'records': [{'金额': 10}]}}
    rows = _with_linked_artifacts([{'id': 1, 'evidence': current, 'observations': [old, current]}], object())
    assert rows[0]['observations'] == [current]


def test_reviewed_alert_metric_uses_shared_formula_scope_and_filters():
    from app.insights.alert_evidence import calculate_finding
    from app.semantics.execution import calculate_metric

    frame = pd.DataFrame({
        '部门': ['财务部', '财务部', '财务部', '销售部'],
        '金额（元）': [700, 1500, 900, 9999],
        '状态': ['已支付', '已支付', '待支付', '已支付'],
    })
    binding = {'definition_id': 'paid_v3', 'definition_version': '3',
               'formula': 'SUM(金额（元）)', 'unit': '元', 'filters': {'状态': '已支付'}}
    principal = Principal.from_user({'username': 'fin', 'role': 'manager', 'department': '财务部'})
    alert = calculate_finding(frame, {
        'id': 1, 'metric': '已付金额', 'threshold': 2000, 'op': 'gt',
        'options': {'metric_binding': binding},
    }, filename='test.csv', dataset_id='d', version_id='v1', sha256='hash', principal=principal)

    _, analysis = calculate_metric(frame.iloc[:3], binding, '')
    assert alert['breached'] and alert['current'] == analysis['value'] == 2200
    assert alert['rows'] == 2 and alert['unit'] == '元'
    assert alert['metric_definition'] == binding
    assert [row['金额（元）'] for row in alert['records']] == [700, 1500]


def test_reviewed_ratio_alert_distinguishes_zero_from_an_undefined_ratio():
    from app.insights.alert_evidence import calculate_finding

    binding = {'definition_id': 'ratio_v1', 'definition_version': '1',
               'formula': 'SUM(退款（元）)/SUM(收款（元）)', 'unit': '%', 'filters': {}}
    rule = {'id': 1, 'metric': '退款率', 'threshold': 1, 'op': 'lt',
            'options': {'metric_binding': binding}}
    inputs = dict(filename='test.csv', dataset_id='d', version_id='v1', sha256='hash', principal=None)
    frame = pd.DataFrame({'退款（元）': [0], '收款（元）': [100]})
    alert = calculate_finding(frame, rule, **inputs)
    assert alert['current'] == 0 and alert['breached']
    with pytest.raises(ValueError, match='分母合计为零'):
        calculate_finding(frame.assign(**{'收款（元）': [0]}), rule, **inputs)


@pytest.mark.parametrize(('op', 'threshold', 'expected'), [
    ('gt', 10, ['C']), ('gt', 11, []), ('gte', 11, ['C']), ('lt', 6, []), ('lte', 6, ['A', 'B']),
])
def test_row_inspection_compares_each_visible_order(op, threshold, expected):
    from app.insights.alert_evidence import calculate_finding
    frame = pd.DataFrame({'部门': ['财务', '销售', '财务', '财务'], '订单号': ['A', '隐藏', 'B', 'C'],
                          '逾期天数': [6, 30, 6, 11]})
    rule = {'id': 1, 'metric': '逾期天数', 'op': op, 'threshold': threshold, 'options': {'check_mode': 'row'}}
    owner = Principal.from_user({'username': 'fin', 'role': 'manager', 'department': '财务'})
    result = calculate_finding(frame, rule, filename='订单.csv', dataset_id='d', version_id='v', sha256='h', principal=owner)
    assert result['checked_count'] == 3
    assert result['hit_count'] == len(expected) and result['breached'] == bool(expected)
    assert [record['订单号'] for record in result['records']] == expected


def test_group_decline_is_visible_despite_total_growth_and_requires_matching_groups():
    from app.insights.alert_evidence import calculate_finding
    frame = pd.DataFrame({'日期': ['2026-11-01', '2026-11-02', '2026-12-01', '2026-12-02', '2026-12-03'],
                          '部门': ['华东', '华南', '华东', '华东', '华南'], '销售额': [100, 100, 30, 40, 180]})
    rule = {'id': 2, 'metric': '销售额', 'op': 'lt', 'threshold': 0,
            'options': {'check_mode': 'change', 'group_by': '部门', 'query': '2026年12月'}}
    args = dict(filename='订单.csv', dataset_id='d', version_id='v', sha256='h', principal=None)
    result = calculate_finding(frame, rule, **args)
    assert result['hit_groups'] == [{'label': '华东', 'previous': 100, 'current': 70, 'value': -30}]
    assert [row['销售额'] for row in result['records']] == [30, 40]
    with pytest.raises(ValueError, match='分组或数值不完整'):
        calculate_finding(frame.iloc[1:], rule, **args)
    frame.loc[2, '销售额'] = None
    with pytest.raises(ValueError, match='缺少检查数值'):
        calculate_finding(frame, rule, **args)


def test_yearly_inspection_uses_calendar_month_and_identical_filter():
    from app.insights.alert_evidence import calculate_finding, explain_finding
    frame = pd.DataFrame({'日期': ['2024-02-29', '2025-01-31', '2025-02-01', '2024-02-04'],
                          '金额': [35, 200, 70, 60], '状态': ['已支付'] * 3 + ['待支付']})
    rule = {'id': 1, 'metric': '金额', 'threshold': 50, 'options': {
        'query': '2025-02，仅统计状态为「已支付」', 'compare_previous': True, 'compare_year': True,
    }}
    evidence = calculate_finding(frame, rule, filename='表.csv', dataset_id='d', version_id='v1', sha256='h', principal=None)
    comparison = evidence['comparison']
    assert comparison['period'] == '2024-02（日期）' and comparison['current'] == 35
    assert comparison['percent_change'] == 100 and '去年同期' in explain_finding(evidence)
    rule['options']['query'] = '2024-02-29'
    evidence = calculate_finding(frame, rule, filename='表.csv', dataset_id='d', version_id='v1', sha256='h', principal=None)
    assert evidence['comparison']['status'] == 'unavailable'
