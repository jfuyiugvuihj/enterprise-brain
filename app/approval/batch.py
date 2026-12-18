"""Row-by-row expense review, using only the policy applicable on the expense date."""
from decimal import Decimal
from io import BytesIO

import xlsxwriter


MATERIALS = {'receipt': '原始凭证', 'business_purpose': '业务用途说明', 'approval': '批准材料'}


def reviewed_expense(number, result):
    confirmed = (result.get('policy_date_status') == 'matched' and result.get('policy_documents')
                 and result.get('policy_reference_complete') and result.get('standard') is not None
                 and result.get('excess_amount') is not None and result.get('status') != '无法确认')
    status = '标准待确认'
    if confirmed:
        status = '超出标准' if Decimal(result['excess_amount']) > 0 else '未超标准'
    notice = result.get('lodging_notice')
    if not confirmed and not notice:
        notice = ('同一天有多份制度可能适用，请向财务核对。' if result.get('policy_date_status') == 'overlapping'
                  else '未找到当天明确适用的标准，请向财务核对。')
    return {
        'number': number, 'date': result['expense_date'], 'type': result['expense_type'],
        'department': result.get('department_name') or result['department'],
        'city': result.get('lodging_city', ''), 'amount': result['amount'],
        'standard': result['standard'] if confirmed else None,
        'excess': result['excess_amount'] if confirmed else None,
        'status': status, 'notice': notice or '',
        'missing': [MATERIALS[key] for key in result['missing_materials']],
        'sources': result.get('policy_documents') or [],
    }


def expense_workbook(rows):
    buffer = BytesIO()
    with xlsxwriter.Workbook(buffer, {'in_memory': True, 'strings_to_formulas': False,
                                     'strings_to_urls': False}) as book:
        header = book.add_format({'bold': True, 'bg_color': '#2458C6', 'font_color': 'white'})
        amount = book.add_format({'num_format': '#,##0.00'})
        for name, entries in [('逐笔核对', rows), ('标准待确认', [r for r in rows if r['standard'] is None])]:
            sheet = book.add_worksheet(name)
            sheet.freeze_panes(1, 2)
            sheet.set_column(0, 8, 18)
            sheet.set_column(9, 11, 60)
            sheet.write_row(0, 0, ['序号', '发生日期', '部门', '类型', '住宿城市', '金额（元）',
                                    '标准（元）', '超出（元）', '核对结果', '按勾选还缺', '参考文件及版本', '说明'], header)
            for i, row in enumerate(entries, 1):
                sheet.write_row(i, 0, [row[key] for key in ('number', 'date', 'department', 'type', 'city')])
                for col, key in enumerate(('amount', 'standard', 'excess'), 5):
                    if row[key] is not None:
                        sheet.write_number(i, col, float(row[key]), amount)
                sources = '、'.join(f"{s['filename']} 第 {s['version']} 版" for s in row['sources'])
                sheet.write_row(i, 8, [row['status'], '、'.join(row['missing']), sources, row['notice']])
        book.worksheets()[0].write(len(rows) + 2, 0, '住宿金额均按每人每晚核对。标准待确认项已在第二张表单列，未按零元处理。')
    return buffer.getvalue()
