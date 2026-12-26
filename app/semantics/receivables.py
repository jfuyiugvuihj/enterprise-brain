"""Reconcile one visible order with any number of visible receipts, in integer fen."""
import io
import re
from collections import defaultdict

import pandas as pd
import xlsxwriter

from app.tools.excel import merged_value_ranges


def _text(value):
    return '' if pd.isna(value) else str(value).strip()


def _fen(value):
    text = _text(value)
    if not re.fullmatch(r'(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?', text):
        return None
    whole, _, decimal = text.replace(',', '').partition('.')
    return int(whole) * 100 + int(decimal.ljust(2, '0'))


def _money(fen):
    return f'{fen // 100}.{fen % 100:02d}'


def _group(frame, key, amount, label):
    if key == amount or not {key, amount}.issubset(frame.columns):
        raise ValueError(f'{label}缺少对应的编号列或金额列，请重新选择。')
    if not re.search(r'(?:（元）|\(元\)|人民币元|CNY)$', amount.strip(), re.I):
        raise ValueError(f'{label}金额列需要明确标注单位为元，例如“金额（元）”。')
    if merged_value_ranges(frame, [key, amount]):
        raise ValueError(f'{label}编号或金额有合并单元格，请先拆分并确认每行金额。')
    groups = defaultdict(list)
    for i, (identifier, value) in enumerate(frame[[key, amount]].itertuples(index=False, name=None), 1):
        identifier = _text(identifier)
        if not identifier or len(identifier) > 128:
            raise ValueError(f'{label}第 {i} 条可见记录的编号为空或过长，请核对。')
        groups[identifier].append((i, _fen(value)))
    if not groups:
        raise ValueError(f'{label}没有可核对的记录，请检查文件及可见范围。')
    return groups


def reconcile(orders, receipts, order_key, order_amount, receipt_key, receipt_amount):
    sales = _group(orders, order_key, order_amount, '订单表')
    paid = _group(receipts, receipt_key, receipt_amount, '回款表')
    rows = []
    totals = [0, 0, 0]
    matched = count = 0
    for identifier in dict.fromkeys([*sales, *paid]):
        left, right = sales.get(identifier, []), paid.get(identifier, [])
        issue = ''
        if not left:
            issue = '找不到对应订单'
        elif len(left) > 1:
            issue = '订单号重复，请确认每个订单只有一笔总额'
        elif not right:
            issue = '没有匹配的回款，不能确定已收金额'
        elif any(value is None for _, value in (*left, *right)):
            issue = '金额为空或格式不符合要求，请使用非负金额并最多保留两位小数'
        elif sum(value for _, value in right) > left[0][1]:
            issue = '回款超过订单金额，请核对是否重复'
        row = {'id': identifier, 'issue': issue,
               'orders': [{'n': n, 'amount': _money(value) if value is not None else None} for n, value in left],
               'receipts': [{'n': n, 'amount': _money(value) if value is not None else None} for n, value in right]}
        if not issue:
            amount = left[0][1]
            received = sum(value for _, value in right)
            amounts = [amount, received, amount - received]
            totals = [a + b for a, b in zip(totals, amounts)]
            row['amounts'] = list(map(_money, amounts))
            matched += 1
            count += len(right)
        rows.append(row)
    return {'rows': rows, 'matched': matched, 'receipt_count': count,
            'unresolved': len(rows) - matched, 'totals': list(map(_money, totals)) if matched else None}


def workbook(result, sources):
    stream = io.BytesIO()
    with xlsxwriter.Workbook(stream, {'in_memory': True, 'strings_to_formulas': False,
                                       'strings_to_urls': False}) as book:
        header = book.add_format({'bg_color': '#2058CE', 'font_color': '#FFFFFF', 'bold': True})
        money = book.add_format({'num_format': '#,##0.00'})
        summary = book.add_worksheet('按订单核对')
        details = book.add_worksheet('逐笔来源')
        origin = book.add_worksheet('核对范围')
        for sheet, titles in (
            (summary, ['订单号', '订单金额（元）', '已回款（元）', '未回款（元）', '回款笔数', '核对结果']),
            (details, ['订单号', '来源', '可见记录序号', '原表金额（元）', '核对结果']),
            (origin, ['来源', '文件', '版本', '编号列', '金额列']),
        ):
            sheet.freeze_panes(1, 1)
            sheet.set_column(0, len(titles) - 1, 22)
            sheet.set_column(len(titles) - 1, len(titles) - 1, 64)
            sheet.write_row(0, 0, titles, header)
        origin.set_column(1, 1, 56)
        for i, (name, source) in enumerate(zip(['订单表', '回款表'], sources), 1):
            origin.write_row(i, 0, [name, source.filename, source.version_id.rsplit(':v', 1)[-1],
                                     source.key, source.amount])
        origin.write(4, 0, '仅核对当前账号可见的记录。未能核对的订单与回款不计入合计。')
        pos = 1
        for i, row in enumerate(result['rows'], 1):
            note = row['issue'] or '已匹配'
            summary.write_string(i, 0, row['id'])
            if not row['issue']:
                summary.write_row(i, 1, list(map(float, row['amounts'])), money)
            summary.write_row(i, 4, [len(row['receipts']), note])
            for field, label in [('orders', '订单表'), ('receipts', '回款表')]:
                for entry in row[field]:
                    details.write_row(pos, 0, [row['id'], label, entry['n']])
                    if entry['amount'] is not None:
                        details.write_number(pos, 3, float(entry['amount']), money)
                    details.write(pos, 4, note)
                    pos += 1
        if result['totals']:
            end = len(result['rows']) + 1
            summary.write(end, 0, '已匹配合计', header)
            summary.write_row(end, 1, list(map(float, result['totals'])), money)
            summary.write(end, 4, result['receipt_count'])
    return stream.getvalue()
