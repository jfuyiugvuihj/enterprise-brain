"""Reconstruct only the two authorized inputs of a reconciliation or margin."""
from datetime import date
from decimal import Decimal

from app.agents.number_sources import _cell, _require, visible_sheet
from app.agents.tools import _dataset_version_caption
from app.semantics.receivables import reconcile
from app.tools.gross_margin import (COST_COLUMN, DATE_COLUMN, PRODUCT_COLUMN, REFUND_DATE_COLUMN,
                                    SALES_COLUMN, _calendar_day, calculate_gross_margin)


def paired_details(inputs, principal, selection, saved=None):
    mirror = []
    order = selection.orders is not None
    for index, (record, mapping) in enumerate(inputs):
        if order:
            ref = [selection.orders, selection.receipts][index]
            field, key = ref.amount, ref.key
            text = (key, field)
        else:
            field, key = [SALES_COLUMN, COST_COLUMN][index], PRODUCT_COLUMN
            text = (DATE_COLUMN, key, field, REFUND_DATE_COLUMN)
        _, frame, lines, restricted = visible_sheet(record, mapping, principal, text_columns=text)
        mirror.append((frame, lines, restricted, field, key))
    left, right = (item[0] for item in mirror)
    code = selection.code
    if order:
        import hashlib
        import json
        a, b = selection.orders, selection.receipts
        result = reconcile(left, right, a.key, a.amount, b.key, b.amount)
        revision = hashlib.sha256(json.dumps([[a.model_dump(), b.model_dump()], result],
                                             sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        _require(revision == selection.revision)
        items = [r for r in result["rows"] if not r["issue"] and (not code or r["id"] == code)]
        _require(items)
        values = items[0]["amounts"] if code else result["totals"]
        included = [{row["n"] for item in items for row in item[k]} for k in ("orders", "receipts")]
        names, titles = ["订单表", "回款表"], ["订单金额", "已回款", "未回款"]
        period = "按订单号匹配，不限日期"
        filters = "订单号 " + code if code else "仅已匹配的订单，待核对项不计入"
    else:
        start, end = (date.fromisoformat(saved["period"][k]) for k in ("start_date", "end_date"))
        result = calculate_gross_margin(left, right, start, end)
        _require(result == {k: v for k, v in saved.items() if k != "sources"})
        items = [r for r in result["products"] if not code or r["product"] == code]
        _require(items and all(not r["issues"] for r in items))
        values = [format(sum(Decimal(r[k]) for r in items), ".2f") for k in ("sales", "cost", "gross_profit")]
        included = [{n for n, (when, product) in enumerate(zip(frame[DATE_COLUMN], frame[PRODUCT_COLUMN]), 1)
                     if start <= _calendar_day(when) <= end and (not code or str(product).strip() == code)}
                    for frame in (left, right)]
        names, titles = ["销售表", "成本表"], ["净销售额", "销售成本", "毛利"]
        period = f"{start} 至 {end}"
        filters = "商品编码 " + code if code else "期间内全部已核算商品"
    _require(values[selection.index] == selection.shown)
    method = f"{titles[0]} {values[0]} − {titles[1]} {values[1]} = {titles[2]} {values[2]}"
    tabs = []
    for index, (frame, lines, restricted, field, key) in enumerate(mirror):
        source = inputs[index][0]
        rows = [dict(line=int(lines.at[i]), matched=n in included[index], base=False,
                     values=[_cell(v) for v in row])
                for n, (i, row) in enumerate(zip(frame.index, frame.itertuples(index=False, name=None)), 1)]
        dates = [k for k in (DATE_COLUMN, "日期", "到账日期", "订单日期") if k in frame]
        tabs.append(dict(tab=names[index], title=titles[selection.index], value=selection.shown, method=method,
                         unit="元", restricted=restricted, share=False, filename=source.filename,
                         version=_dataset_version_caption(source.version_id), period=period,
                         sheet=frame.attrs.get("sheet_name", "单表"), filters=filters, group="", field=field,
                         columns=list(map(str, frame.columns)), compact=[*dates[:1], key, field], rows=rows))
    return {"tabs": tabs}

