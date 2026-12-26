"""Bounded, versioned report sections. Only the owner can reuse a saved calculation."""
import hashlib
import math
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock

import pandas as pd
from fastapi import HTTPException

from app.agents.weekly_change import weekly_change
from app.common.auth import principal_current_reason
from app.common.permissions import ACTION_ANALYZE, ACTION_EXPORT, ACTION_VIEW
from app.common.policy import authorization_decision
from app.common.rbac import filter_dataframe_rows_with_scope
from app.insights.alert_evidence import additive_metric, metric_unit
from app.storage import department_mapping
from app.storage.artifacts import owner_department_scope, register_artifact
from app.storage.calculations import calculation_storage
from app.storage.datasets import dataset_registry
from app.tools.excel import calendar_columns, calendar_dates, require_unmerged_values

_render_lock = Lock()


def allowed(actor, data):
    return data and data.version_id and all(authorization_decision(
        actor, data.resource_scope, action=action, require_resource_scope=True
    ).allowed for action in (ACTION_VIEW, ACTION_ANALYZE, ACTION_EXPORT))


def source(actor, name, dataset_id, version=None):
    data = (dataset_registry.resolve_version(name, version) if version
            else dataset_registry.get_active_by_filename(name))
    if not allowed(actor, data) or data.dataset_id != dataset_id:
        raise HTTPException(403, "source_unavailable")
    return data


def _digest(data):
    with open(data.storage_path, 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != data.content_sha256:
            raise HTTPException(409, "source_changed")


def visible_table(actor, data):
    _digest(data)
    mapping = department_mapping.mapping_for_path(data.storage_path, version_id=data.version_id,
                                                  enforce_dataset_grant=True)
    if mapping == {}:
        raise HTTPException(403, "source_unavailable")
    try:
        raw = department_mapping.load_rows(data.storage_path, mapping=mapping)
        frame, _ = filter_dataframe_rows_with_scope(raw, role=actor.role, department=actor.department,
            department_ids=actor.department_ids, dept_mapping=mapping)
    except (ValueError, KeyError, PermissionError) as exc:
        raise HTTPException(422, "unreadable") from exc
    _digest(data)
    if frame.empty:
        raise HTTPException(422, "no_rows")
    return frame, (mapping or {}).get('revision', 0)


def fields(frame):
    dates = [c for c in calendar_columns(frame) if "月份" not in str(c) and str(c) != "年月"]
    calendar = calendar_columns(frame)
    metrics = [c for c in frame if c not in calendar and additive_metric(c)
               and not str(c).endswith(('单号', '手机号', '电话', '账号', '年份', '邮编'))
               and pd.api.types.is_numeric_dtype(frame[c]) and not pd.api.types.is_bool_dtype(frame[c])]
    return dict(dates=dates, metrics=metrics)


def _unit(frame, metric):
    unit = metric_unit(metric)
    if unit == '单位未标注' and metric.endswith('天数'):
        unit = '天'
    for col in ("单位", metric + "单位", "货币", "币种"):
        if col not in frame:
            continue
        labels = frame[col].astype("string").str.strip()
        if labels.isna().any() or labels.nunique() != 1 or not labels.iloc[0]:
            raise HTTPException(422, "mixed_units")
        label = labels.iloc[0]
        if unit == "单位未标注":
            unit = label
        elif label != unit and not {unit, label} <= {"元", "人民币", "CNY", "人民币元"}:
            raise HTTPException(422, "mixed_units")
    return unit


def read_part(actor, data, spec, start, end):
    frame, revision = visible_table(actor, data)
    options = fields(frame)
    column, metric = spec.date_column, spec.metric
    if column not in options['dates'] or metric not in options['metrics']:
        raise HTTPException(422, "invalid_fields")
    try:
        require_unmerged_values(frame, [column, metric])
        dates = calendar_dates(frame[column]).dt.date
    except (ValueError, AttributeError) as exc:
        raise HTTPException(422, "check_cells") from exc
    if dates.isna().any():
        raise HTTPException(422, "check_cells")
    selected = frame.loc[dates.between(start, end)].copy()
    if selected.empty:
        raise HTTPException(422, "no_rows")
    if len(selected) > 1500:
        raise HTTPException(422, "narrow_period")
    if selected[metric].isna().any() or not selected[metric].map(math.isfinite).all() or selected.duplicated().any():
        raise HTTPException(422, "check_cells")
    unit = _unit(selected, metric)
    totals = {}
    for day, value in zip(dates.loc[selected.index], selected[metric]):
        totals[day] = totals.get(day, Decimal(0)) + Decimal(str(value))
    amount = sum(totals.values())
    weekly = weekly_change(selected, metric, '按周汇总', date_column=column)
    points = weekly['groups'] or [(day.isoformat(), float(value)) for day, value in sorted(totals.items())]
    dimension = '周起始日' if weekly['groups'] else '有记录的日期'
    if len(points) > 36:
        # Keep every observation while making long ranges legible.
        months = {}
        for day, value in sorted(totals.items()):
            key = day.strftime('%Y-%m')
            months[key] = months.get(key, Decimal(0)) + value
        points = [(key, float(value)) for key, value in months.items()]
        dimension = '月份'
    version = dataset_registry.version_row(data.version_id)
    period = f'{start} 至 {end}'
    return dict(frame=selected, version=data.version_id, revision=revision, unit=unit,
                label=f'{period} · 《{data.filename}》第 {version.version_number} 版',
                period=period, total=str(amount), summary=weekly['summary'], points=points,
                dimension=dimension, data=data)


def _sections(spec, summary, detail):
    metric = spec.metric
    parts = []
    chart = None
    if summary:
        cards = [dict(label='合计', value=summary['total'], hint=summary['unit']),
                 dict(label='记录数', value=str(len(summary['frame'])), hint='条'),
                 dict(label='统计项目', value=metric[:12], hint=spec.date_column[:18])]
        period = summary['period']
        if detail and summary['label'] != detail['label']:
            period += '（汇总） · 明细另见附录，期间或版本不同'
        parts.extend([dict(type='summary', period=period, cards=cards),
                      dict(type='text', content='汇总依据 · ' + summary['label'], font_size=10),
                      dict(type='text', content=summary['summary'])])
        points = summary['points']
        if len(points) > 1:
            from app.tools.chart import bar_chart, line_chart
            days, values = map(list, zip(*points))
            axes = dict(title=metric + '合计', xlabel=summary['dimension'], ylabel=summary['unit'])
            sparse = (summary['dimension'] == '有记录的日期' and any(
                date.fromisoformat(b) - date.fromisoformat(a) != timedelta(days=1)
                for a, b in zip(days, days[1:])))
            if sparse or summary['dimension'] == '月份':
                chart = bar_chart(days, values, **axes)
            else:
                chart = line_chart(days, {metric: values}, **axes)
            caption = '只列有记录的期间，缺少记录的日期不计为零。' if sparse else '按' + summary['dimension'] + '汇总，仅显示有记录的期间。'
            parts.append(dict(type='chart', path=chart, caption=caption))
        else:
            parts.append(dict(type='text', content='只有一个时间点，暂不绘制趋势图。'))
    else:
        parts.append(dict(type='summary', period=detail['period']))
    if summary and detail:
        parts.append(dict(type='page_break'))
    if spec.note:
        parts.extend([dict(type='heading', content='我的说明', keep_with_next=1), dict(type='text', content=spec.note)])
    if detail:
        frame = detail['frame']
        fields = [spec.date_column] + [c for c in ('订单号','项目编号','项目名称','项目','业务组','部门','客户','城市','类别','产品')
                                         if c in frame and c != metric][:3] + [metric]
        label = '明细附录'
        if summary and summary['label'] != detail['label']:
            label += '（与汇总范围不同，请分开核对）'
        parts.extend([dict(type='heading', content=label, keep_with_next=2 if len(frame) <= 8 else 1),
                      dict(type='text', content=detail['label'] + ' · ' + detail['unit']
                           + f" · {len(frame)} 条，合计 {detail['total']}", font_size=10),
                      dict(type='table', headers=fields, rows=frame[fields].astype(object).fillna('—').values.tolist(),
                           align=['LEFT'] * (len(fields)-1) + ['RIGHT'])])
    return parts, chart


def _record(actor, spec, part, section):
    data = part['data']
    params = dict(operation='template_report', filename=data.filename, query=part['period'] + ' ' + spec.metric,
                  role=actor.role, department=actor.department, clearance=actor.clearance,
                  authorization_department_ids=sorted(actor.department_ids),
                  department_mapping_revision=part['revision'],
                  scope=dict(department_ids=owner_department_scope(actor), classification=data.classification))
    run = calculation_storage.start_run(actor.user_id, data.version_id, None, params,
                                        formula=f'合计（{spec.metric}）')['calculation_run_id']
    calculation_storage.complete_run(run, dict(analysis_scope=dict(period_kind='requested',
        period=part['period'], rows_after=len(part['frame'])), total=part['total'], unit=part['unit'],
        metric=spec.metric, summary=part['summary'], report_section=section, source=part['label']))
    return run


def generate(actor, data, spec, previous):
    from app.tools.export import generate_pdf_report

    current = read_part(actor, data, spec, spec.start, spec.end)
    saved, inputs = {}, {}
    for name in ('summary', 'detail'):
        if name in spec.update_parts:
            inputs[name] = current
        elif name in previous:
            ref = previous[name]
            run = calculation_storage.get(ref['run'])
            if not run or not calculation_storage.can_view(run, actor):
                raise HTTPException(403, 'source_unavailable')
            prior = source(actor, data.filename, data.dataset_id, ref['version'])
            inputs[name] = read_part(actor, prior, spec, date.fromisoformat(ref['start']), date.fromisoformat(ref['end']))
            if inputs[name]['revision'] != ref['revision']:
                raise HTTPException(409, 'source_changed')
            saved[name] = ref
    with _render_lock:
        sections, chart = _sections(spec, inputs.get('summary'), inputs.get('detail'))
        try:
            path = generate_pdf_report(spec.name, sections)
        finally:
            if chart:
                Path(chart).unlink(missing_ok=True)
    try:
        if principal_current_reason(actor) or source(actor, data.filename, data.dataset_id).version_id != data.version_id:
            raise HTTPException(409, 'source_changed')
        for part in inputs.values():
            source(actor, data.filename, data.dataset_id, part['version'])
            if not department_mapping.observation_allowed(part['version'], part['revision']):
                raise HTTPException(409, 'source_changed')
        for name in dict.fromkeys(spec.update_parts):
            run_id = _record(actor, spec, current, name)
            saved[name] = dict(version=data.version_id, start=str(spec.start), end=str(spec.end),
                               revision=current['revision'], run=run_id, label=current['label'])
        artifact = register_artifact(path, artifact_type='report', principal=actor,
            classification=data.classification, source_version_id=data.version_id,
            calculation_run_ids=[p['run'] for p in saved.values()],
            source_version_ids=[p['version'] for p in saved.values()])
    except Exception:
        Path(path).unlink(missing_ok=True)
        raise
    return artifact.artifact_id, saved
