"""Reopen the version used by a verified table answer. Never evaluate stored code."""
from __future__ import annotations

import csv
import math
from io import BytesIO
from pathlib import Path

import pandas as pd

from app.agents.table_audits import receipt_lookup, receipt_rows
from app.common.rbac import filter_dataframe_rows
from app.tools.excel import (_detect_encoding, calendar_columns, filter_explicit_categories,
                             load_excel, merged_value_ranges, RECEIPT_KEYS)


def number_choices(run):
    params, result = run["parameters"], run["result"]
    scope = result.get("analysis_scope") or {}
    if (params.get("operation") != "analyze_data" or not scope.get("rows")
            or not params.get("filename") or params.get("metric_binding")):
        return None
    stats = {s["name"]: s for s in result.get("numeric_statistics") or []}
    columns = []
    for metric in scope.get("units", []):
        stat = stats.get(metric["column"])
        if stat and stat.get("sum") is not None and stat.get("mean") is not None:
            columns.append(dict(metric, total=f"{stat['sum']:,.2f}", mean=f"{stat['mean']:,.2f}"))
    receipt = receipt_lookup(params.get("query", ""))
    line = ""
    if receipt and scope["rows"] == 1 and len(result.get("answer") or []) == 1:
        line = result["answer"][0]
    return dict(id=run["calculation_run_id"], request=run["request_id"], filename=params["filename"],
                version=run["dataset_version_id"], sheet=scope["sheet"], count=scope["rows"],
                columns=columns, receipt=line)


def _csv_positions(path):
    # Track physical line starts even for quoted newlines and skipped empty lines.
    with path.open(encoding=_detect_encoding(str(path)), newline="") as stream:
        reader = csv.reader(stream, strict=True)
        start = 1
        positions = []
        for row in reader:
            if row:
                positions.append(start)
            start = reader.line_num + 1
    return positions[1:]


def _cell(value):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp) and value == value.normalize():
        return value.date().isoformat()
    return str(value)


def _require(condition):
    if not condition:
        raise ValueError("Unable to verify original calculation")


def visible_sheet(record, mapping, principal, question="", text_columns=()):
    path = Path(record.storage_path)
    if mapping:
        text_columns = (*text_columns, mapping["column"])
    raw = load_excel(str(path), query=question, text_columns=text_columns,
                     preserve_positions=True)
    _require(not merged_value_ranges(raw) and raw.columns.is_unique)
    if path.suffix.lower() == ".csv":
        positions = _csv_positions(path)
        _require(len(positions) == len(raw))
    else:
        positions = [int(i) + 2 for i in raw.index]
    raw = raw.reset_index(drop=True)
    # The scope filter resets its index. Carry positions only through that filter;
    # remove them before applying business rules, duplicate checks or aggregation.
    marker = object()
    marked = raw.copy()
    marked[marker] = positions
    visible = filter_dataframe_rows(marked, principal.role, principal.department,
                                    dept_mapping=mapping, department_ids=principal.department_ids)
    locations = visible.pop(marker)
    restricted = len(visible) != len(raw)
    if restricted:
        # Gaps in physical line numbers would disclose otherwise hidden records.
        locations = pd.Series(range(1, len(visible) + 1), index=visible.index)
    _require(len(visible) <= 20000 and visible.size <= 300000)
    return raw, visible, locations, restricted


def calculation_frames(record, mapping, principal, run):
    from app.agents.tools import _calculation_scope, _report_data_facts

    options = number_choices(run)
    _require(options and record.version_id == options["version"] and record.filename == options["filename"])
    question, result = run["parameters"]["query"], run["result"]
    raw, visible, locations, restricted = visible_sheet(record, mapping, principal, question)
    receipt = receipt_lookup(question)
    subset = receipt_rows(visible, receipt) if receipt else filter_explicit_categories(
        visible, question, category_frame=visible if mapping is not None else raw,
        source_filename=record.filename)
    scope = result["analysis_scope"]
    _require(scope == _calculation_scope(subset, question) and len(subset) == result["rows"])
    facts = _report_data_facts(record.filename, subset, question)
    if facts.get("audit_answer") and result.get("answer") == [facts["audit_answer"]]:
        facts["amount_checks"] = _verified_amount_checks(subset, question)
    return visible, locations, restricted, subset, facts


def _verified_amount_checks(subset, question):
    from collections import Counter
    from itertools import islice
    from app.agents.table_audits import _amount_columns, _row_labels, amount_review_rows, table_audit_intent

    fields = _amount_columns(subset)
    if len(fields) != 1 or table_audit_intent(question) not in {"anomaly_review", "amount_exceptions"}:
        return []
    # PDF text may collapse spaces. Reject ambiguous or multi-line identifiers.
    keys = Counter("".join(str(label).split()) for label in _row_labels(subset))
    checks = islice(amount_review_rows(subset, fields[0]), 100)
    return [(i, str(label), fields[0], shown, reason) for i, label, shown, reason in checks
            if str(label).strip() and keys["".join(str(label).split())] == 1
            and not any(c in str(label) + reason for c in ("|", "\r", "\n"))]


def _week_rows(subset, question, week):
    from app.tools.excel import calendar_dates
    dates = calendar_columns(subset)
    chosen = [name for name in dates if name in question] or dates
    _require(len(chosen) == 1)
    days = calendar_dates(subset[chosen[0]])
    return subset[(days - pd.to_timedelta(days.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d") == week]


def source_rows(record, mapping, principal, run, kind, field, shown, dimension="", label=""):
    from app.agents.tools import _dataset_version_caption
    options = number_choices(run)
    visible, locations, restricted, subset, facts = calculation_frames(record, mapping, principal, run)
    question, scope = run["parameters"]["query"], run["result"]["analysis_scope"]
    receipt = receipt_lookup(question)
    used = subset
    denominator = None
    unit = ""
    if kind == "count":
        _require(not receipt and str(len(subset)) == shown and not field)
        title, method = "记录数", "按筛选后的记录逐行计数，空白字段不影响计数。"
    elif kind == "amount_check":
        rows = [(i, reason) for i, key, col, value, reason in facts.get("amount_checks", [])
                if (key, col, value) == (label, field, shown)]
        _require(not dimension and len(rows) == 1)
        index, reason = rows[0]
        used = subset.iloc[[index]]
        title = field + "核对"
        method = f"{label} · {reason}。按原表记录核对，空白不计作零，冲销需与原单核实。"
    elif kind == "receipt":
        _require(receipt and len(subset) == 1 and field == receipt["amount"]
                 and facts["audit_answer"] == options["receipt"])
        value = subset[field].iloc[0]
        _require(pd.api.types.is_number(value) and math.isfinite(value) and f"{value:,.2f}" == shown)
        unit = _cell(subset.iloc[0].get("币种")) or "币种未标注"
        title, method = field, "按单据号找到 1 笔，直接读取原表。"
    else:
        metric = next((m for m in facts["metrics"] if m["column"] == field), None)
        stat = next((s for s in options["columns"] if s["column"] == field), None)
        _require(metric and stat and not metric.get("blocked") and metric["sum"] is not None
                 and f"{metric['sum']:,.2f}" == stat["total"] and f"{metric['mean']:,.2f}" == stat["mean"])
        unit = metric["unit"]
        weekly = metric.get("weekly")
        if kind == "record":
            _require(not dimension and label.isascii() and label.isdigit() and len(label) <= 3)
            index = int(label) - 1
            _require(0 <= index < len(facts["records"]) and field in facts["record_columns"])
            value = subset[field].iloc[index]
            _require(pd.api.types.is_number(value) and math.isfinite(value)
                     and facts["records"][index][facts["record_columns"].index(field)] == shown)
            used = subset.iloc[[index]]
            title, method = field, f"读取本次计算明细中第 {label} 条记录的原值。"
        elif weekly and kind in ("delta", "change", "first", "last"):
            weeks = weekly["groups"]
            _require(len(weeks) > 1)
            pair = [_week_rows(subset, question, name) for name, _ in (weeks[0], weeks[-1])]
            if label:
                _require(dimension and dimension == weekly["group"])
                pair = [s[s[dimension].astype(str).str.strip() == label] for s in pair]
            _require(all(len(frame) for frame in pair))
            from decimal import Decimal
            start, end = [sum(Decimal(str(v)) for v in frame[field]) for frame in pair]
            if kind == "change":
                _require(start > 0 and f"{abs(end-start)/start:.2%}" == shown)
                unit = ""
            else:
                number = {"delta": end-start, "first": start, "last": end}[kind]
                _require(f"{number:,.2f}" == shown)
            title = field + {"delta": "首末周变化", "change": "变化幅度", "first": "首周", "last": "末周"}[kind]
            method = f"末周 {end:,.2f} − 首周 {start:,.2f} = {end-start:,.2f}"
            if kind == "change":
                method += "，变化量的绝对值除以首周合计。"
            used = pair[0] if kind == "first" else pair[1] if kind == "last" else pd.concat(pair)
        elif dimension and weekly:
            _require(dimension == metric["dimension"] and label in dict(weekly["groups"]))
            used = _week_rows(subset, question, label)
        elif dimension:
            _require(dimension == metric["dimension"])
            groups = [(key, group) for key, group in subset.groupby(dimension, dropna=False, observed=True)
                      if (_cell(key) or "未标注") == label]
            _require(len(groups) == 1)
            used = groups[0][1]
        values = used[field].dropna()
        _require(len(values) > 0)
        total, count = float(values.sum()), len(values)
        if kind == "share":
            _require(dimension and not metric["negative"] and not metric["missing"] and metric["sum"] > 0)
            denominator = metric["sum"]
            _require(f"{100 * total / denominator:.2f}".rstrip("0").rstrip(".") + "%" == shown)
            title = field + "占比"
            method = f"本组 {total:,.2f} ÷ 全部筛选记录 {denominator:,.2f} × 100%。"
        elif kind in ("total", "mean"):
            value = total if kind == "total" else float(values.mean())
            _require(math.isfinite(value) and f"{value:,.2f}" == shown)
            title = field + ("合计" if kind == "total" else "平均值")
            method = f"{count} 笔相加" if kind == "total" else f"合计 {total:,.2f} ÷ {count} 笔"
            if len(used) > count:
                method += f"，另有 {len(used) - count} 笔未填写，未按零计算"
        else:
            _require(kind == "record" or (weekly and kind in ("delta", "change", "first", "last")))
    compact = [*calendar_columns(visible)[:1], *[k for k in RECEIPT_KEYS if k in visible][:1]]
    if dimension and dimension in visible and dimension not in compact:
        compact.append(dimension)
    elif (dimension == "周起始日（周一）" or kind == "record") and "项目编号" in visible and "项目编号" not in compact:
        compact.append("项目编号")
    if not compact:
        compact = [str(visible.columns[0])]
    compact = list(dict.fromkeys([*compact, field] if field else [*compact, *visible.columns[:2]]))
    included, basis = set(used.index), set(subset.index)
    rows = [dict(line=int(locations.at[i]), matched=i in included, base=i in basis,
                 values=[_cell(v) for v in row]) for i, row in zip(
                     visible.index, visible.itertuples(index=False, name=None))]
    filters = scope["filter"].removeprefix("实际筛选：")
    if filters == "未指定分类筛选":
        filters = "按单据号查询" if receipt else "不限类别"
    return dict(title=title, value=shown, method=method, unit="" if denominator else unit, restricted=restricted,
                filename=record.filename, version=_dataset_version_caption(record.version_id),
                period=facts["period"], sheet=scope["sheet"], filters=filters, share=kind == "share",
                group=f"{dimension}＝{label}" if dimension and label else "", field=field,
                columns=list(map(str, visible.columns)), compact=compact, rows=rows)


def detail_workbook(source):
    """Only the selected, reauthorized inputs. Write user text literally, including leading '='."""
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell

    book = Workbook(write_only=True)
    inputs = source.get("tabs") or [source]
    source = inputs[0]

    def literal(value):
        cell = WriteOnlyCell(sheet, value=value)
        if isinstance(value, str):
            cell.data_type = "s"
        return cell

    tabs = [(s.get("tab", "原始记录"), "matched", s) for s in inputs]
    if source["share"]:
        tabs.append(("分母明细", "base", source))
    for name, flag, item in tabs:
        columns = item["columns"]
        index = columns.index(item["field"]) if item["field"] else None
        sheet = book.create_sheet(name)
        sheet.freeze_panes = "B2"
        sheet.append([literal("可见序号" if item["restricted"] else "源表行号"), *map(literal, columns)])
        for row in item["rows"]:
            if not row[flag]:
                continue
            values = list(row["values"])
            if index is not None and values[index] is not None:
                try:
                    number = float(values[index])
                except ValueError:
                    number = None
                if number is not None and math.isfinite(number):
                    values[index] = number
            sheet.append([row["line"], *map(literal, values)])
    sheet = book.create_sheet("计算依据")
    for title, key in (("文件", "filename"), ("版本", "version"), ("工作表", "sheet"), ("日期", "period"),
                       ("筛选", "filters"), ("分组", "group"), ("指标", "title"), ("结果", "value"),
                       ("单位", "unit"), ("计算方法", "method")):
        sheet.append([title, literal(source[key])])
    for extra in inputs[1:]:
        sheet.append([extra["tab"], literal(extra["filename"]), literal(extra["version"]), literal(extra["sheet"])])
    output = BytesIO()
    book.save(output)
    return output.getvalue()

