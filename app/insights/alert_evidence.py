"""Authorized, reproducible threshold observations over the existing alert ledger."""
import hashlib
import json
import math
import re
from datetime import datetime, timezone

import pandas as pd

from app.common.rbac import filter_dataframe_rows_with_scope
from app.tools.excel import filter_explicit_categories, require_unmerged_values


def additive_metric(name):
    if str(name).strip() in {'月份', '年月', '统计月份', '日期', '发生日期'}:
        return False
    return not re.search(r'率|比例|占比|百分|单价|均价|平均|编号|编码|序号|ID$|id$', str(name))


def metric_unit(name):
    for annotation in re.findall(r'[（(]([^()（）]+)[）)]', str(name)):
        if re.fullmatch(r'(?:人民币)?(?:元|万元|亿元|千元|美元|万元人民币|人|人次|个|件|台|套|吨|千克|公斤|克|升|米|平方米|小时|天|次|%|％|百分比)', annotation.strip()):
            return annotation.strip()
    return '单位未标注'


def alert_metric_binding(definition_id, owner_id, dataset, expected_digest=None):
    from app.semantics.execution import bind_metric, binding_digest

    definition = bind_metric(definition_id, owner_id, dataset)
    digest = binding_digest(definition)
    if expected_digest is not None and digest != expected_digest:
        raise ValueError('指标口径已经变化，请重新选择并核对后新增规则。')
    return {
        **{key: definition[key] for key in (
            'definition_id', 'definition_version', 'metric_name', 'formula', 'unit', 'filters',
        )},
        'binding_sha256': digest,
    }


def _comparison_contributions(selected, previous, metric, group):
    if group not in selected:
        return []
    current_groups = selected.groupby(group, dropna=False, sort=False, observed=True)[metric].sum(min_count=1)
    previous_groups = previous.groupby(group, dropna=False, sort=False, observed=True)[metric].sum(min_count=1)
    values = pd.concat([current_groups.rename('current'), previous_groups.rename('previous')],
                       axis=1, join='inner').dropna().astype(float)
    values['delta'] = values['current'] - values['previous']
    values = values.loc[values['delta'].map(math.isfinite)]
    return [{'label': '未填写' if pd.isna(label) else str(label), **totals}
            for label, totals in values.sort_values('delta', ascending=False, kind='stable').head(20).to_dict('index').items()]


def _comparison(visible, selected, query, filename, metric, group, current, binding):
    try:
        previous = filter_explicit_categories(visible, query, source_filename=filename, previous_period=True)
        if binding:
            from app.semantics.execution import calculate_metric

            previous, reading = calculate_metric(previous, binding, '')
            baseline, missing = reading['value'], reading['missing']
            if baseline is None and reading['notes']:
                return {'status': 'unavailable', 'reason': ' '.join(reading['notes'])}
        else:
            require_unmerged_values(previous, [metric])
            previous_values = previous[metric].dropna()
            baseline = float(previous_values.sum()) if not previous_values.empty else None
            missing = len(previous) - len(previous_values)
    except ValueError as exc:
        return {'status': 'unavailable', 'reason': str(exc)}
    result = {
        'period': previous.attrs['requested_period'],
        'rows': len(previous), 'missing': missing,
        'records': json.loads(previous.head(20).to_json(orient='records', date_format='iso')),
    }
    if baseline is None:
        return {**result, 'status': 'no_prior_data' if previous.empty else 'no_prior_value'}
    difference = current - baseline
    if not math.isfinite(baseline) or not math.isfinite(difference):
        return {**result, 'status': 'unavailable', 'reason': '上期金额合计超出可计算范围。'}
    status = 'zero_baseline' if baseline == 0 else 'negative_baseline' if baseline < 0 else 'available'
    rate = difference / baseline * 100 if baseline > 0 else None
    return {**result, 'status': status, 'current': baseline, 'delta': difference,
            'percent_change': rate if rate is not None and math.isfinite(rate) else None,
            'contributions': [] if binding else _comparison_contributions(selected, previous, metric, group)}


def calculate_finding(frame, rule, *, filename, dataset_id, version_id, sha256, principal, system_department='', dept_mapping=None):
    options = rule.get('options') or {}
    query = str(options.get('query') or '')
    role = principal.role if principal else 'admin'
    department = principal.department or '' if principal else ''
    visible, _scope = filter_dataframe_rows_with_scope(frame, role=role, department=department, dept_mapping=dept_mapping, department_ids=principal.department_ids if principal else ())
    selected = filter_explicit_categories(visible, query, source_filename=filename)
    if selected.empty:
        raise ValueError('筛选后无记录，无法作阈值判断或确认异常恢复。')
    metric = rule['metric']
    binding = options.get('metric_binding')
    dimensions = [c for c in selected if any(word in str(c) for word in ('部门', '产品', '项目', '类别'))]
    group = options.get('group_by') or ('' if binding else next(iter(dimensions), ''))
    contributions = []
    if binding:
        from app.semantics.execution import calculate_metric

        selected, reading = calculate_metric(selected, binding, '', dimension=group)
        current, non_null, unit = reading['value'], reading['non_null'], binding['unit']
        if selected.empty:
            raise ValueError('指标口径筛选后无记录，未进行阈值判断。')
        if current is None:
            raise ValueError(' '.join(reading['notes']) or '指标没有可用数值，未进行阈值判断。')
        if reading['operation'] in {'SUM', 'COUNT'}:
            groups = ((label, value) for label, value in reading['groups'] if value is not None)
            contributions = [{'label': label, 'value': value} for label, value in
                             sorted(groups, key=lambda pair: pair[1], reverse=True)[:20]]
    else:
        require_unmerged_values(selected, [metric])
        if not additive_metric(metric):
            raise ValueError('该指标不可直接求和，请改选可加指标或先准备正确聚合后的数据。')
        if metric not in selected or not pd.api.types.is_numeric_dtype(selected[metric]):
            raise ValueError('指标列不存在或不是数值列，未生成阈值结论。')
        values = selected[metric].dropna()
        if not values.map(math.isfinite).all():
            raise ValueError('指标含无穷值，未生成阈值结论。')
        if values.empty:
            raise ValueError('指标全部缺失，不能按零判断。')
        current, non_null, unit = float(values.sum()), len(values), metric_unit(metric)
        if group and group in selected:
            contributions = [{'label': str(label), 'value': float(value)} for label, value in
                selected.groupby(group, dropna=False, observed=True)[metric].sum(min_count=1).dropna()
                .sort_values(ascending=False).head(20).items()]
    threshold = float(rule['threshold'])
    if not math.isfinite(current):
        raise ValueError('指标合计超出可计算范围。')
    if not math.isfinite(threshold):
        raise ValueError('阈值必须是有限数值。')
    op = rule.get('op', 'gt')
    breached = bool(len(selected)) and {'gt': current > threshold, 'gte': current >= threshold,
        'lt': current < threshold, 'lte': current <= threshold}[op]
    period = selected.attrs.get('requested_period') or '全部授权可见记录（未限定期间）'
    scope = {'role': role, 'department': department or system_department,
             'department_ids': sorted(principal.department_ids) if principal else []}
    key = {'rule_id': rule['id'], 'dataset_id': dataset_id, 'scope': scope, 'query': query,
           'owner_id': principal.user_id if principal else ''}
    return {'filename': filename, 'dataset_id': dataset_id, 'version_id': version_id, 'sha256': sha256,
        'owner_id': principal.user_id if principal else '', 'scope': scope,
        **({'department_mapping_revision': dept_mapping['revision']} if dept_mapping and 'revision' in dept_mapping else {}),
        'finding_key': hashlib.sha256(json.dumps(key, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        'metric': metric, 'current': current, 'threshold': threshold, 'op': op, 'breached': breached,
        'rows': len(selected), 'non_null': non_null, 'missing': len(selected) - non_null,
        'unit': unit, 'period': period,
        'query': query, 'filter': selected.attrs.get('filter_note') or '未指定分类筛选',
        'dimension': group, 'contributions': contributions,
        'records': json.loads(selected.head(20).to_json(orient='records', date_format='iso')),
        **({'metric_definition': binding} if binding else {}),
        **({'comparison': _comparison(visible, selected, query, filename, metric, group, current, binding)}
           if options.get('compare_previous') else {}),
        'observed_at': datetime.now(timezone.utc).isoformat()}


def explain_finding(evidence):
    compare = {'gt': '大于', 'gte': '大于等于', 'lt': '小于', 'lte': '小于等于'}[evidence['op']]
    filter_summary = evidence['filter'].rstrip().rstrip('。.')
    result = [f"阈值提醒：{evidence['metric']}={evidence['current']:g}（{evidence['unit']}），"
              f"规则为{compare}{evidence['threshold']:g}；纳入{evidence['rows']}条记录。",
              f"期间：{evidence['period']}；筛选：{filter_summary}。"]
    if evidence.get('missing'):
        result.append(f"其中{evidence['missing']}条记录缺失指标数值，构成只列出有数值的分组。")
    if evidence['contributions']:
        result.append('主要构成：' + '；'.join(f"{item['label']} {item['value']:g}" for item in evidence['contributions'][:5]) + '。构成不代表确定原因。')
    previous = evidence.get('comparison')
    if not previous:
        result.append('未提供可比上期、预算及业务原因证据，不判断异常增长或确定原因；请核对明细及业务材料。')
    elif 'delta' in previous:
        label = '指标值' if evidence.get('metric_definition') else '合计'
        result.append(f"上期 {previous['period']}{label} {previous['current']:g}，本期比上期 {previous['delta']:+g} {evidence['unit']}。")
        leading = previous['contributions'][:1]
        if len(previous['contributions']) > 1 and leading[0]['delta'] > 0:
            result.append(f"增量最多：{leading[0]['label']} {leading[0]['delta']:+g} {evidence['unit']}。请结合明细核查变动原因。")
    else:
        result.append(previous.get('reason') or ('上期无符合筛选条件的记录，无法比较。' if previous['status'] == 'no_prior_data'
                                                  else '上期记录没有可用的指标值，无法比较。'))
    return '\n'.join(result)


def observation_update(prior, evidence, now):
    history = list(prior.get('observations') or [prior.get('evidence') or {}])
    previous = history[-1] if history else {}
    identity = ('version_id', 'sha256', 'current', 'threshold', 'rows', 'breached', 'comparison', 'metric_definition', 'department_mapping_revision')
    if any(previous.get(key) != evidence.get(key) for key in identity):
        history.append(evidence)
    recovered = now if not evidence['breached'] and not prior.get('recovered_at') else prior.get('recovered_at', '')
    return {**prior, 'evidence': evidence, 'observations': history,
            'recovered_at': recovered, 'last_observed_at': now}


def source_allowed(principal, row):
    evidence = row.get('evidence') or {}
    if not evidence:
        return True
    from app.common.policy import is_administrator, authorization_decision
    from app.common.permissions import ACTION_VIEW
    from app.storage.datasets import dataset_registry
    # Disposal already authorizes department peers. Evidence can be shared only
    # under the identical calculation scope and current source permission below.
    if not is_administrator(principal):
        from app.storage.department_mapping import observation_allowed

        if not observation_allowed(evidence.get('version_id'), evidence.get('department_mapping_revision')):
            return False
        snapshot = evidence.get('scope') or {}
        if (snapshot.get('role') != principal.role or snapshot.get('department') != (principal.department or '')
                or snapshot.get('department_ids', []) != sorted(principal.department_ids)):
            return False
    scope = dataset_registry.scope_for_version(evidence.get('version_id') or '')
    return bool(scope and authorization_decision(principal, scope, action=ACTION_VIEW, require_resource_scope=True).allowed)


def visible_observations(principal, row):
    """Recheck version permissions before exposing archived rows in an alert."""
    latest = row.get('evidence') or {}
    evaluations = {}
    result = []
    for observation in row.get('observations') or []:
        version = observation.get('version_id')
        observed_scope = observation.get('scope')
        revision = observation.get('department_mapping_revision')
        if (version == latest.get('version_id') and observed_scope == latest.get('scope')
                and revision == latest.get('department_mapping_revision')):
            result.append(observation)
            continue
        key = (version, json.dumps(observed_scope, sort_keys=True), revision)
        if key not in evaluations:
            evaluations[key] = source_allowed(principal, {'evidence': observation})
        if evaluations[key]:
            result.append(observation)
    return result
