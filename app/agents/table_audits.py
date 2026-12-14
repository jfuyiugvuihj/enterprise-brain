"""Calculations offered by the analysis templates over already authorized rows."""
from __future__ import annotations

import re

import pandas as pd


def table_audit_intent(question: str) -> str:
    if re.search(r"同比|环比|预测|SQL|相关性|排名|排序|中位", question, re.I):
        return ""
    if "按周一至周日" in question and re.search(r"汇总销售额|销售额合计", question):
        return "weekly_sales"
    if "预算" in question and re.search(r"支出|费用", question) and re.search(r"比较|对比|核对|超支|结余", question):
        return "budget"
    if re.search(r"逐笔|逐行", question) and re.search(r"领用量|领用数量", question) and "单次限额" in question:
        return "issue_limits"
    if re.search(r"逐笔|逐行", question) and re.search(r"缺项|缺失", question) and re.search(r"重复|零金额", question):
        return "quality"
    return ""


def _column(frame, *names):
    return next((name for name in names if name in frame.columns), None)


def _number_column(frame, name):
    if name is None:
        return None
    return pd.to_numeric(frame[name], errors="coerce").replace([float("inf"), float("-inf")], float("nan"))


def _table(headings, rows):
    def cell(value):
        return str(value).replace("|", "｜").replace("\n", " ").replace("\r", " ")

    def line(values):
        return "| " + " | ".join(map(cell, values)) + " |"

    return "\n".join((line(headings), line(["---"] * len(headings)), *(line(row) for row in rows)))


def _amount(value):
    return "缺数据" if pd.isna(value) else f"{value:.2f}"


def _weekly_sales(frame):
    from app.tools.excel import calendar_columns, calendar_dates

    date_columns = calendar_columns(frame)
    amount = _number_column(frame, _column(frame, "销售额", "销售金额", "销售额（元）"))
    if len(date_columns) != 1 or amount is None:
        return "按周计算需要一列明确的日期和一列销售额，请检查所选表格。"
    dates = calendar_dates(frame[date_columns[0]])
    if dates.isna().any() or amount.isna().any():
        return "部分日期或销售额无法读取，无法比较完整的周销售额，请核对原表。"
    weeks = dates.dt.normalize() - pd.to_timedelta(dates.dt.dayofweek, unit="D")
    totals = amount.groupby(weeks).sum().sort_index()
    if len(totals) > 104:
        return "当前范围超过 104 个有记录的周，请缩小日期范围后再比较。"
    rows, changes = [], []
    prev_date = prev_amount = None
    for date, total in totals.items():
        adjacent = prev_date is not None and (date - prev_date).days == 7
        delta = total - prev_amount if adjacent else None
        rows.append((date.date(), (date + pd.Timedelta(days=6)).date(), _amount(total),
                     f"{delta:+.2f}" if adjacent else "—"))
        if adjacent:
            changes.append((prev_date.date(), date.date(), delta))
        prev_date, prev_amount = date, total
    table = _table(("周开始", "周结束", "销售额（按原表单位）", "较上周变化"), rows)
    if not changes:
        return table + "\n\n没有连续两周的记录，无法比较。"
    maximum = max(abs(delta) for _, _, delta in changes)
    biggest = "、".join(f"{left} 周至 {right} 周，变化 {delta:+.2f}"
                       for left, right, delta in changes if abs(delta) == maximum)
    return table + f"\n\n相邻周变化最大：{biggest}。"


def _budget(frame, currency):
    project = _column(frame, "项目", "项目名称")
    budget = _number_column(frame, _column(frame, "预算", "预算金额"))
    spending = _number_column(frame, _column(frame, "实际支出", "支出", "支出金额"))
    if project is None or spending is None:
        return "费用与预算需要项目列和支出列，请检查所选表格。"
    if "币种" in frame and not currency:
        return "存在多个币种或未填写币种，不能直接合计金额。请先按币种筛选。"
    projects = frame[project].fillna("").astype(str).str.strip().replace("", "未登记项目")
    actual = spending.sum(min_count=1)
    total = f"合计支出：{_amount(actual)}（{currency or '单位未标注'}）。"
    if spending.isna().any():
        total += "部分支出缺失，合计只包含已填写的金额。"
    if budget is None:
        return total + "原表没有预算列，无法判断是否超支，也无法计算占预算比例。"
    values = pd.DataFrame({"预算": budget, "支出": spending, "项目": projects})
    if values["项目"].nunique() > 100:
        return total + "项目超过 100 个，请缩小范围后再逐项核对预算。"

    def comparison(rows):
        if rows[["预算", "支出"]].isna().any().any():
            return "缺少金额", "—"
        planned, spent = rows["预算"].sum(), rows["支出"].sum()
        gap = spent - planned
        state = "超支" if gap > 0 else "结余" if gap < 0 else "与预算一致"
        ratio = f"{abs(gap) / planned:.2%}" if planned > 0 else "原预算不大于零"
        return f"{state} {abs(gap):.2f}", ratio

    rows = []
    for name, group in values.groupby("项目", sort=True):
        rows.append((name, _amount(group["预算"].sum(min_count=1)),
                     _amount(group["支出"].sum(min_count=1)), *comparison(group)))
    rows.append(("合计", _amount(budget.sum(min_count=1)), _amount(actual), *comparison(values)))
    return total + "\n\n" + _table(("项目", "预算", "实际支出", "与预算相差", "差额占预算"), rows)


def _issue_limits(frame):
    qty = _number_column(frame, _column(frame, "领用数量", "领用量"))
    limit = _number_column(frame, _column(frame, "单次限额", "领用限额"))
    if qty is None or limit is None:
        return "需要领用数量与单次限额两列，才能逐笔检查。"
    identifiers = _row_labels(frame)
    flagged = []
    for index, (number, cap) in enumerate(zip(qty, limit)):
        if pd.isna(number) or pd.isna(cap):
            flagged.append((identifiers[index], _amount(number), _amount(cap), "缺数据"))
        elif number >= cap:
            flagged.append((identifiers[index], _amount(number), _amount(cap),
                            f"超出 {_amount(number-cap)}" if number > cap else "恰好达到限额"))
    count = min(len(flagged), 100)
    reason = ("请查看原表中的原因列，数据本身无法说明因果。"
              if any("原因" in str(column) for column in frame.columns) else "原表没有提供原因。")
    if not flagged:
        return f"检查 {len(frame)} 笔，均未达到限额。{reason}"
    return (f"检查 {len(frame)} 笔，列出 {count}/{len(flagged)} 笔达到限额或需核对的记录。{reason}\n\n"
            + _table(("单号", "领用数量", "单次限额", "核对结果"), flagged[:count]))


def _row_labels(frame):
    field = _column(frame, "单号", "单据编号", "订单号", "编号")
    if field is None:
        return [f"所选范围第 {i} 行" for i in range(1, len(frame) + 1)]
    return [value if pd.notna(value) else f"所选范围第 {i} 行"
            for i, value in enumerate(frame[field], 1)]


def _quality(frame):
    identifiers = _row_labels(frame)
    missing = frame.isna() | frame.map(lambda value: isinstance(value, str) and not value.strip())
    extra = frame.duplicated()
    currency = _number_column(frame, _column(frame, "金额", "销售额", "实际支出", "报销金额"))
    rows = []
    for i, empty in enumerate(missing.itertuples(index=False, name=None)):
        notes = ["缺少 " + "、".join(str(column) for column, flag in zip(frame.columns, empty) if flag)] if any(empty) else []
        if currency is not None and currency.iloc[i] == 0:
            notes.append("金额为零")
        if extra.iloc[i]:
            notes.append("与前面一行完全相同")
        if notes:
            rows.append((identifiers[i], "、".join(notes)))
    summary = (f"检查 {len(frame)} 行、{len(frame.columns)} 列。"
               f"{int(missing.any(axis=1).sum())} 行缺数据，多出 {int(extra.sum())} 条完全重复记录。原表保留。")
    if not rows:
        return summary
    return summary + f"显示 {min(100, len(rows))}/{len(rows)} 条待核对记录。\n\n" + _table(("单号", "核对结果"), rows[:100])


def table_audit_answer(kind, frame, currency=""):
    from app.tools.excel import merged_value_ranges

    if frame.empty:
        return "筛选后没有符合条件的记录。"
    if merged_value_ranges(frame):
        return "原表含合并单元格，请先核对并拆分数据，再进行这项计算。"
    if kind == "budget":
        return _budget(frame, currency)
    return {"weekly_sales": _weekly_sales, "issue_limits": _issue_limits, "quality": _quality}[kind](frame)
