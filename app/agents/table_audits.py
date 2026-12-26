"""Calculations offered by the analysis templates over already authorized rows."""
from __future__ import annotations

import re

import pandas as pd


def receipt_lookup(question: str) -> re.Match | None:
    """Only accept a single explicit identifier and field, never a partial filter."""
    from app.tools.excel import RECEIPT_KEYS

    question = re.sub(r'^请仅使用数据分析工具分析数据文件《[^》]+》。用户问题：', '', question.strip())
    return re.fullmatch(
        r'(?:请)?(?:帮我)?(?:查询|查一下|查看|查|核对|找出)?\s*'
        rf'(?P<key>{"|".join(RECEIPT_KEYS)})\s*(?:为|是|[:：=])?\s*'
        r'(?P<code>[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)\s*的?\s*'
        r'(?P<amount>销售额|销售金额|费用金额|报销金额|订单金额|金额|实收金额|应收金额|付款金额)'
        r'(?:\s*(?:和|及|与|、)\s*币种)?\s*(?:分别)?(?:是|为)?(?:多少钱|多少|什么)?[。？?]?',
        question,
    )


def receipt_rows(frame, lookup):
    from app.tools.excel import merged_value_ranges

    key, code, amount = lookup.group('key', 'code', 'amount')
    if merged_value_ranges(frame):
        raise ValueError("单据中有合并的单元格，请先拆分后再按编号查找。")
    if key not in frame:
        aliases = ('单据编号', '单据号', '单号') if key in ('单据编号', '单据号', '单号') else (
            ('订单编号', '订单号') if key in ('订单编号', '订单号') else (key,))
        keys = [name for name in aliases if name in frame]
        if len(keys) != 1:
            raise ValueError(f"无法确定“{key}”对应哪一列，请按表头填写。")
        key = keys[0]
    if amount not in frame:
        raise ValueError(f"表中没有“{amount}”这一列，请按表头填写金额名称。")
    selected = frame.loc[frame[key].astype('string').str.strip().eq(code)].copy()
    selected.attrs['filter_note'] = f'实际筛选：{key}＝{code}，找到 {len(selected)} 条记录。'
    selected.attrs['receipt_fields'] = (key, code, amount)
    return selected


def _receipt_answer(frame):
    key, code, amount = frame.attrs['receipt_fields']
    if frame.empty:
        return f"在可查看的记录中，没有找到{key} {code}。请核对单号和所选表格。"
    if len(frame) != 1:
        return f"{key} {code} 对应 {len(frame)} 条记录，无法确定是哪一笔。请核对单号和明细，未合计金额。"
    row = frame.iloc[0]
    value = row[amount]
    unit = row.get('币种')
    shown = '未填写' if pd.isna(value) or not str(value).strip() else (
        f"{value:,.2f}" if pd.api.types.is_number(value) else str(value).strip())
    currency = '未标注' if pd.isna(unit) or not str(unit).strip() else str(unit).strip()
    return f"{key} {code} 的{amount}：{shown}，币种：{currency}。"


def table_audit_intent(question: str) -> str:
    if receipt_lookup(question):
        return "receipt"
    if re.fullmatch(r"(?:请仅使用数据分析工具分析数据文件.*?。用户问题：)?"
                    r"(?:请)?列出明显异常的记录、判断依据和核查建议，区分事实和推测。"
                    r"(?:请注明文件版本、时间和单位，缺少信息时请说明，不编造数值。)?", question.strip()):
        return "anomaly_review"
    if re.search(r"同比|环比|预测|SQL|相关性|排名|排序|中位", question, re.I):
        return ""
    if ("金额" in question and re.search(r"异常|核对|检查", question)
            and re.search(r"零元|零金额|缺失|空值|负数|冲销", question)
            and not re.search(r"合计|均值|平均|大于|小于|超过|标准差|分位|离群|重复", question)):
        return "amount_exceptions"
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
    budget_columns = [name for name in ("预算", "预算金额", "费用预算") if name in frame.columns]
    if len(budget_columns) > 1:
        return "表里有多个预算字段，请先保留要核对的预算列，再比较实际支出。"
    budget = _number_column(frame, budget_columns[0] if budget_columns else None)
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
    field = _column(frame, "单号", "单据编号", "单据号", "订单号", "编号")
    if field is None:
        return [f"所选范围第 {i} 行" for i in range(1, len(frame) + 1)]
    return [value if pd.notna(value) else f"所选范围第 {i} 行"
            for i, value in enumerate(frame[field], 1)]


def _quality(frame, *, review=False):
    identifiers = _row_labels(frame)
    missing = frame.isna() | frame.map(lambda value: isinstance(value, str) and not value.strip())
    if review and {"事项", "原事项编号"}.issubset(frame.columns):
        missing.loc[~frame["事项"].astype(str).str.contains("冲销|冲回|退回|更正"), "原事项编号"] = False
    extra = frame.duplicated()
    currency = _number_column(frame, _column(frame, "金额", "销售额", "实际支出", "报销金额", "费用金额"))
    rows = []
    for i, empty in enumerate(missing.itertuples(index=False, name=None)):
        notes = ["缺少 " + "、".join(str(column) for column, flag in zip(frame.columns, empty) if flag)] if any(empty) else []
        if currency is not None and currency.iloc[i] == 0 and not (review and len(_amount_columns(frame)) == 1):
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


def _amount_columns(frame):
    return [col for col in frame.columns if re.search(r"金额(?:[（(](?:元|万元|人民币)[）)])?$", str(col))]


def _amount_exceptions(frame):
    columns = _amount_columns(frame)
    if len(columns) != 1:
        return "无法确定要核对的金额列，请选择只有一列金额的表格。"
    field = columns[0]
    rows = [row[1:] for row in amount_review_rows(frame, field)]
    summary = (f"核对 {len(frame)} 条记录的{field}，找到 {len(rows)} 条需核对的记录。"
               "检查范围为零金额、缺失、格式异常、负金额和已标注的冲销。零元和冲销不一定是错误。")
    if not rows:
        return summary
    return summary + ("仅列出前 100 条。" if len(rows) > 100 else "") + "\n\n" + _table(
        ("单号或行号", field, "核对原因"), rows[:100])


def amount_review_rows(frame, field):
    """Return positions in the exact frame that supplied the report."""
    amounts = _number_column(frame, field)
    for i, identifier in enumerate(_row_labels(frame)):
        record = frame.iloc[i]
        amount = amounts.iloc[i]
        raw = record[field]
        reversal = str(record.get("事项", "")).strip() == "冲销"
        if pd.isna(amount):
            reason = "未填写" if pd.isna(raw) or not str(raw).strip() else "格式无法识别"
            shown = reason
        else:
            if amount > 0 and not reversal:
                continue
            shown = _amount(amount)
            reason = "零金额" if amount == 0 else "负金额" if amount < 0 else "正金额"
        if reversal:
            reason += "，原表标为冲销"
            original = record.get("原事项编号")
            if pd.notna(original) and str(original).strip():
                reason += f"，对应 {original}"
        yield i, identifier, shown, reason


def table_audit_answer(kind, frame, currency=""):
    from app.tools.excel import merged_value_ranges

    if kind == "receipt":
        return _receipt_answer(frame)
    if frame.empty:
        return "筛选后没有符合条件的记录。"
    if merged_value_ranges(frame):
        return "原表含合并单元格，请先核对并拆分数据，再进行这项计算。"
    if kind == "budget":
        return _budget(frame, currency)
    if kind == "amount_exceptions":
        return _amount_exceptions(frame)
    if kind == "anomaly_review":
        parts = ["**先核对缺项和重复记录**", _quality(frame, review=True)]
        if len(_amount_columns(frame)) == 1:
            parts.extend(["**再核对金额**", _amount_exceptions(frame),
                          "请对照原始凭证补查漏填项，逐笔核对零金额和负金额。冲销还要与原单据核对，避免把正常冲销当成错误。"])
        elif _amount_columns(frame):
            parts.append("表里有多列金额，未判断金额是否异常。请先明确要核对的列。")
        parts.append("同一条记录可能有多处需要核对。请先确认重复行是否对应同一笔业务，再决定是否更正。本次未判断数值是否偏离历史水平。")
        return "\n\n".join(parts)
    return {"weekly_sales": _weekly_sales, "issue_limits": _issue_limits, "quality": _quality}[kind](frame)
