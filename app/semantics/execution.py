"""Execute explicitly selected, scoped catalog definitions without generated code."""
from __future__ import annotations

import hashlib
import json
import math
import re

from app.semantics import registry


_COLUMN_NAME = r"(?:[^()\r\n]|\([^()\r\n]*\))+"
_PERCENT_UNITS = {"%", "％", "百分比"}


def _formula_columns(formula: str) -> tuple[str, tuple[str, ...]] | None:
    difference = re.fullmatch(rf"\s*SUM\s*\(({_COLUMN_NAME})\)\s*-\s*SUM\s*\(({_COLUMN_NAME})\)\s*", formula, re.I)
    if difference:
        columns = tuple(field.strip() for field in difference.groups())
        return ("DIFFERENCE", columns) if len(set(columns)) == 2 and all(field and field != "*" for field in columns) else None
    ratio = re.fullmatch(rf"\s*SUM\s*\(({_COLUMN_NAME})\)\s*/\s*SUM\s*\(({_COLUMN_NAME})\)\s*", formula, re.I)
    if ratio:
        columns = tuple(column.strip() for column in ratio.groups())
        return ("RATIO", columns) if all(column and column != "*" for column in columns) else None
    match = re.fullmatch(rf"\s*(SUM|MEAN|AVG|COUNT)\s*\(({_COLUMN_NAME})\)\s*", formula, re.I)
    if not match:
        return None
    operation, column = match[1].upper().replace("AVG", "MEAN"), match[2].strip()
    return (operation, (column,)) if column and (column != "*" or operation == "COUNT") else None


def execution_support(definition) -> dict:
    if definition.status not in registry.ACTIVE_STATUSES or not definition.verified_against_documents:
        return {"supported": False, "reason": "口径尚未核对或已停用"}
    if not definition.source_scope:
        return {"supported": False, "reason": "口径未指定适用数据文件"}
    parsed = _formula_columns(definition.formula)
    if not parsed or not definition.unit:
        return {"supported": False, "reason": "需要明确的 SUM(列名)、MEAN(列名) 或 COUNT(列名/*) 公式及单位，也支持两列合计相减或相除"}
    operation, columns = parsed
    if operation == "RATIO" and definition.unit not in (_PERCENT_UNITS | {"比例"}):
        return {"supported": False, "reason": "汇总比率的结果单位须登记为百分比或比例"}
    if any(not isinstance(key, str) or not isinstance(value, (str, int, float, bool))
           or (isinstance(value, float) and not math.isfinite(value))
           for key, value in definition.filters.items()):
        return {"supported": False, "reason": "当前仅支持明确的字段等值筛选"}
    return {"supported": True, "operation": operation, "column": columns[0],
            **({"denominator": columns[1]} if operation == "RATIO" else
               {"subtrahend": columns[1]} if operation == "DIFFERENCE" else {})}


def _snapshot(definition) -> dict:
    return {**definition.to_public(), "definition_id": definition.definition_id}


def bind_metric(definition_id: str, owner_id: str, dataset, *, principal=None) -> dict:
    # An exact revision can be used only while it is visible to the caller.
    definitions = registry.visible_table_definitions(
        owner_id, principal=principal, dataset=dataset, definition_id=definition_id,
    )
    definition = next((item for item in definitions if item.definition_id == definition_id), None)
    if definition is None:
        raise ValueError("所选指标口径不可用，请重新选择。")
    support = execution_support(definition)
    if not support["supported"]:
        raise ValueError(support["reason"])
    if not {dataset.filename, dataset.dataset_id}.intersection(definition.source_scope):
        raise ValueError("所选指标口径不适用于这份数据文件。")
    return _snapshot(definition)


def binding_from_config(config) -> dict | None:
    conf = (config or {}).get("configurable") or {}
    context = conf.get("data_context") or {}
    if "metric_binding" not in context:
        context = conf.get("task_context") or {}
    return context.get("metric_binding")


def validate_binding(binding: dict, owner_id: str, dataset, *, principal=None) -> None:
    current = bind_metric(str(binding.get("definition_id") or ""), owner_id, dataset, principal=principal)
    if current != binding:
        raise ValueError("指标口径已发生变化，请重新选择并核对后再计算；未沿用旧确认执行。")


def binding_digest(binding: dict) -> str:
    return hashlib.sha256(json.dumps(binding, ensure_ascii=False, sort_keys=True,
                                    allow_nan=False).encode()).hexdigest()


def calculate_metric(df, binding: dict, question: str, *, dimension: str | None = None):
    import pandas as pd
    from app.agents.task_review import requires_query_calculation, output_constraints
    from app.insights.alert_evidence import metric_unit
    from app.tools.excel import require_unmerged_values

    parsed = _formula_columns(binding["formula"])
    if not parsed:
        raise ValueError("当前无法执行所选指标公式。")
    operation, columns = parsed
    column = columns[0]
    difference = operation == "DIFFERENCE"
    ratio = operation == "RATIO"
    if ratio and binding["unit"] not in (_PERCENT_UNITS | {"比例"}):
        raise ValueError("汇总比率的结果单位须登记为百分比或比例。")
    intent, _ = output_constraints(question)
    requested = {kind for kind, pattern in (("SUM", r"合计|总计|总额|求和"),
                 ("MEAN", r"平均|均值"), ("COUNT", r"记录数|总数|多少条"),
                 ("RATIO", r"占比|百分比|比例|比率")) if re.search(pattern, intent)}
    unsupported = re.search(r'最大|最小|最高|最低|极值|差额|差值|增长|增幅|差多少', intent)
    if requires_query_calculation(intent) or unsupported or requested - {operation}:
        raise ValueError("问题中的运算与所选指标公式不一致或超出当前支持范围，请调整问题或取消该口径。")
    named = [str(field) for field in df.select_dtypes(include=['number']).columns
             if str(field) in intent or (len(re.sub(r'[（(][^）)]+[）)]', '', str(field))) >= 2
                and re.sub(r'[（(][^）)]+[）)]', '', str(field)) in intent)]
    if any(field not in columns and field != dimension and field not in binding.get('filters', {}) for field in named):
        raise ValueError("问题指定的数值字段与指标公式不一致，请调整问题或取消该口径。")
    frame = df.copy()
    notes = []
    for field, value in binding.get("filters", {}).items():
        if field not in frame.columns:
            raise ValueError(f"指标筛选字段不存在：{field}")
        require_unmerged_values(frame, [field])
        frame = frame.loc[frame[field].eq(value)].copy()
        notes.append(f"{field}={value}")
    require_unmerged_values(frame, [*columns, dimension])
    for field in columns:
        if field != "*" and field not in frame.columns:
            raise ValueError(f"指标公式字段不存在：{field}")
    if operation != "COUNT":
        source_units = [metric_unit(field) for field in columns]
        for field in columns:
            values = frame[field]
            if not pd.api.types.is_numeric_dtype(values) or pd.api.types.is_bool_dtype(values):
                raise ValueError(f"指标公式字段不是数值列：{field}")
            if not values.dropna().map(lambda value: math.isfinite(float(value))).all():
                raise ValueError("指标数据含非有限数值，未生成结果。")
        if ratio:
            if "单位未标注" in source_units:
                raise ValueError("比率分子与分母须标注源字段单位，无法判断单位是否一致。")
            if source_units[0] != source_units[1]:
                raise ValueError("比率分子与分母的源字段单位不一致，未自动换算。")
            notes.append("比率只纳入分子和分母均非空的记录。")
        elif difference:
            if any(unit != binding["unit"] for unit in source_units):
                raise ValueError("相减的两列须标注相同单位，并与规则中的单位一致。")
            if frame[list(columns)].isna().any().any():
                raise ValueError("相减的两列有空值，请核实金额后再计算。没有退款时请明确填写 0。")
        elif source_units[0] == "单位未标注":
            notes.append("源字段未标注单位；结果单位采用已核对口径中的登记值")
        elif source_units[0] != binding["unit"]:
            raise ValueError("指标单位与源字段单位不一致，未自动换算。")

    def aggregate(part):
        if operation == "COUNT":
            return int(len(part) if column == "*" else part[column].count())
        if difference:
            if part.empty:
                return None
            from decimal import Decimal
            value = float(sum((Decimal(str(a)) - Decimal(str(b))
                               for a, b in zip(part[column], part[columns[1]])), Decimal(0)))
        elif ratio:
            pairs = part.loc[part[list(columns)].notna().all(axis=1)]
            if pairs.empty:
                return None
            try:
                numerator, denominator = (math.fsum(pairs[field]) for field in columns)
            except OverflowError as exc:
                raise ValueError("计算结果超出有限数值范围，未生成结果。") from exc
            if denominator == 0:
                note = "分母合计为零的整体或分组无法计算比率。"
                if note not in notes:
                    notes.append(note)
                return None
            value = numerator / denominator * (100 if binding["unit"] in _PERCENT_UNITS else 1)
        else:
            series = part[column].dropna()
            value = float(series.sum() if operation == "SUM" else series.mean()) if len(series) else None
        if value is not None and not math.isfinite(value):
            raise ValueError("计算结果超出有限数值范围，未生成结果。")
        return value

    groups = []
    if dimension and dimension in frame.columns:
        groups = [(str(label) if pd.notna(label) else "未标注", aggregate(part))
                  for label, part in frame.groupby(dimension, dropna=False, sort=True)]
        if len(groups) > 50:
            raise ValueError("分组超过50项，请缩小筛选范围后再计算。")
    present = (int(frame[list(columns)].notna().all(axis=1).sum()) if ratio else
               len(frame) if column == "*" else int(frame[column].count()))
    result = {"binding": binding, "binding_sha256": binding_digest(binding),
              "operation": operation, "column": column, "value": aggregate(frame),
              "rows": len(frame), "non_null": present, "missing": len(frame) - present,
              "dimension": dimension or "", "groups": groups, "notes": notes}
    frame.attrs["filter_note"] = "；".join(filter(None, [df.attrs.get("filter_note", ""),
                                    *(f"口径筛选：{note}" for note in notes if "=" in note)]))
    frame.attrs["metric_result"] = result
    return frame, result


def readable_metric_summary(text: str) -> str:
    """Make generated version labels readable in reports made from stored answers."""
    text = re.sub(
        r"^(计算公式：.+?；口径版本：[^\n；]+)；口径ID：md:[a-f0-9]{32}。$",
        r"\1。",
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"^(登记的核对依据：[^\n]+?)#version=(\d+) · ",
        r"\1（第 \2 版） · ",
        text,
        flags=re.MULTILINE,
    )
    return re.sub(
        r"^(来源：.+；工作表：.+)；版本：[a-f0-9]{32}:v(\d+)。$",
        r"\1；第 \2 版。",
        text,
        flags=re.MULTILINE,
    )


def metric_answer(result: dict, *, include_groups: bool = True) -> str:
    binding = result["binding"]
    missing_value = "无法计算比率" if result["operation"] == "RATIO" else "无可计算的非空数据"
    missing_group = "无法计算比率" if result["operation"] == "RATIO" else "无非空数据"
    value = f"{result['value']:,.2f}（{binding['unit']}）" if result["value"] is not None else missing_value
    provenance = binding["provenance"]
    parts = [f"**{binding['metric_name']}：{value}**",
             f"计算公式：{binding['formula']}；口径版本：{binding['definition_version']}；口径ID：{binding['definition_id']}。",
             f"定义：{binding['definition']}",
             f"登记的核对依据：{provenance['verified_document']} · {provenance['verified_section']}。",
             f"筛选后 {result['rows']} 条记录，其中 {result['non_null']} 条非空；缺失 {result['missing']} 条，未按零值填充。"]
    if include_groups and result["groups"]:
        cell = lambda value: str(value).replace("|", "\\|").replace("\n", " ")
        parts.append(f"| {cell(result['dimension'])} | {cell(binding['metric_name'])}（{cell(binding['unit'])}） |\n| --- | ---: |\n"
                     + "\n".join(f"| {cell(label)} | {value:,.2f} |" if value is not None else
                                 f"| {cell(label)} | {missing_group} |" for label, value in result["groups"]))
    parts.extend(result["notes"])
    return "\n\n".join(parts)
