"""Weekly totals and reconciled changes over one already authorized table."""
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal
import re


def weekly_question(question: str) -> bool:
    return bool(re.search(r"按周|每周|逐周|分周|各周|周趋势|首周|末周", question)
                and not re.search(r"平均|均值|同比|环比|中位|去重|预测|预算|占比|排名|排序|累计", question))


def _show(value):
    return format(value, ",f").rstrip("0").rstrip(".") if value.as_tuple().exponent < 0 else format(value, ",f")


def _change(value):
    if not value:
        return "没有变化"
    return ("增加" if value > 0 else "减少") + " " + _show(abs(value))


def incompatible_units(frame, column):
    """Only combine rows with one explicit scale, without guessing a conversion."""
    if frame.empty:
        return False
    from app.insights.alert_evidence import metric_unit

    unit = metric_unit(column)
    for name in (f"{column}单位", "单位", "币种", "货币"):
        if name not in frame:
            continue
        labels = frame[name].astype("string").str.strip()
        if labels.isna().any() or labels.nunique() != 1 or not labels.iloc[0]:
            return True
        label = labels.iloc[0]
        if unit != "单位未标注" and label != unit and not {unit, label} <= {"元", "人民币", "人民币元", "CNY"}:
            return True
        unit = label
    return False


def weekly_change(frame, column, question, date_column=None):
    """Compare observed weeks only when their row coverage matches."""
    from app.tools.excel import calendar_columns, calendar_dates
    from app.insights.alert_evidence import additive_metric

    if not weekly_question(question) or frame.empty or not additive_metric(column):
        return None

    def unavailable(reason):
        return {"summary": reason + "，暂不比较各周变化。", "groups": []}

    dates = calendar_columns(frame)
    if date_column is None:
        named = [c for c in dates if str(c) in question]
        if len(named or dates) != 1:
            return unavailable("请指定一列完整的日期")
        date_column = (named or dates)[0]
    if "月份" in str(date_column) or str(date_column) == "年月":
        return unavailable("只有月份，无法按周划分")
    parsed = calendar_dates(frame[date_column])
    if parsed.isna().any() or frame[column].isna().any():
        return unavailable("部分日期或数值缺失，请核对原始记录")
    if incompatible_units(frame, column):
        return unavailable("请先核对并统一单位或币种")
    if frame.duplicated().any():
        return unavailable("发现完全重复的记录，请先确认是否重复填报")

    fields = ("项目编号", "项目名称", "项目", "部门", "客户", "城市", "类别", "产品")
    group = next((key for key in fields if key in frame and key in question), None)
    if group in ("项目", "项目名称") and "项目编号" in frame:
        group = "项目编号"
    if not group:
        group = next((key for key in fields[:3] if key in frame), None)
    if group and (frame[group].isna().any() or frame[group].astype(str).str.strip().eq("").any()):
        return unavailable(f"部分记录没有{group}，请先补齐")
    keys = frame[group].astype(str).str.strip() if group else ["合计"] * len(frame)
    by_week = defaultdict(lambda: defaultdict(Decimal))
    coverage = defaultdict(Counter)
    for stamp, key, raw in zip(parsed, keys, frame[column]):
        day = stamp.date()
        week = day - timedelta(days=day.weekday())
        value = Decimal(str(raw))
        if not value.is_finite():
            return unavailable("部分数值无效，请先核对")
        by_week[week][key] += value
        coverage[week][key, day.weekday()] += 1
    weeks = sorted(by_week)
    if len(weeks) < 2:
        return unavailable("只有一周的记录，需要至少两周同范围数据")
    first, last = weeks[0], weeks[-1]
    if (last - first).days != 7 * (len(weeks) - 1):
        return unavailable("中间有整周缺少记录，未将缺少的周记为零")
    if any(coverage[w] != coverage[first] for w in weeks[1:]):
        return unavailable("各周覆盖的分组、星期或记录数不同，请先核对缺报和重复填报")
    totals = [sum(by_week[w].values()) for w in weeks]
    delta = totals[-1] - totals[0]
    changes = {key: by_week[last][key] - start for key, start in by_week[first].items()}
    if sum(changes.values()) != delta:
        return unavailable("分组变化之和与总变化不一致")
    ratio = (f"{abs(delta) / totals[0]:.2%}" if totals[0] > 0 else "首周不大于零，不计算增幅")
    text = [f"共 {len(weeks)} 周，首周（{first} 起）{_show(totals[0])}，"
            f"末周（{last} 起）{_show(totals[-1])}，{_change(delta)}（{ratio}）。"]
    diffs = [b - a for a, b in zip(totals, totals[1:])]
    regular = len(diffs) >= 3 and len(set(diffs)) == 1
    if regular:
        text.append(f"连续 {len(diffs)} 次周变化相同，每周{_change(diffs[0])}。")
    elif len(diffs) > 1:
        i = max(range(len(diffs)), key=lambda i: abs(diffs[i]))
        text.append(f"变化最大的一周从 {weeks[i+1]} 开始，比前一周{_change(diffs[i])}。")
    if group and len(changes) > 1:
        ranked = sorted(changes, key=lambda k: (-abs(changes[k]), k))
        if len(set(changes.values())) == 1:
            text.append(f"按{group}核对，{len(ranked)} 个分组各{_change(changes[ranked[0]])}。")
        else:
            labels = [f"{key} {_change(changes[key])}" for key in ranked[:6]]
            if len(ranked) > 6:
                labels.append(f"其余 {len(ranked)-6} 组合计{_change(sum(changes[k] for k in ranked[6:]))}")
            text.append(f"按{group}拆分首末周差额：" + "，".join(labels) + "。")
    text.append(("请核对原始填报记录是否按固定规律填写。" if regular else "建议核对变化周的原始明细。")
                + "判断业务量或效率是否变化，还需要其他依据。")
    return {"summary": "\n".join(text), "groups": [(w.isoformat(), float(t)) for w, t in zip(weeks, totals)],
            "dimension": "周起始日（周一）", "group": group,
            "changes": [[key, _show(by_week[first][key]), _show(by_week[last][key]), _show(changes[key])]
                        for key in sorted(changes)] if group else []}
