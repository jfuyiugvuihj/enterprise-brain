import pandas as pd
from app.common.identity import Principal
from app.documents.preview import build_document_preview


def test_spreadsheet_document_preview_filters_every_sheet(tmp_path):
    filename = tmp_path / '混合表.xlsx'
    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        for name in ('明细', '第二张表'):
            pd.DataFrame({'编号': ['FIN-VISIBLE', 'SALES-HIDDEN'],
                          '部门': ['财务', '销售'], '金额': [42, 999]}).to_excel(writer, sheet_name=name, index=False)
    principal = Principal.from_user({'id': 'fin', 'username': 'fin', 'role': 'manager', 'department': '财务'})
    result = build_document_preview(str(filename), principal=principal)
    assert 'FIN-VISIBLE' in result['text'] and '第二张表' in result['text']
    assert 'SALES-HIDDEN' not in result['text'] and '999' not in result['text']
    assert result['row_scope']['rows_in'] is None and result['row_scope']['limited']
    assert result['row_scope']['rows_visible'] == 2


def test_csv_document_preview_keeps_admin_rows_but_hides_other_departments(tmp_path):
    filename = tmp_path / '混合表.csv'
    pd.DataFrame({'编号': ['FIN', 'HIDDEN'], '部门': ['财务', '销售'], '金额': [42, 999]}).to_csv(filename, index=False)
    finance = Principal.from_user({'id': 'fin', 'username': 'fin', 'role': 'manager', 'department': '财务'})
    administrator = Principal.from_user({'id': 'admin', 'username': 'admin', 'role': 'admin'})
    assert 'HIDDEN' not in build_document_preview(str(filename), principal=finance)['text']
    assert 'HIDDEN' in build_document_preview(str(filename), principal=administrator)['text']


def test_xlsx_preview_distinguishes_a_merged_label_from_an_unallocated_value(tmp_path):
    from openpyxl import Workbook

    filename = tmp_path / '合并费用.xlsx'
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(['部门', '费用类别', '附件', '金额'])
    sheet.append(['财务', '差旅', '附件甲', 100])
    sheet.append(['销售', None, '附件乙', None])
    sheet.merge_cells('B2:B3')
    sheet.merge_cells('D2:D3')
    workbook.save(filename)

    administrator = Principal.from_user({'username': 'admin', 'role': 'admin'})
    full = build_document_preview(str(filename), principal=administrator)['text']
    assert '销售,差旅,附件乙,' in full and 'D2:D3' in full and '合并续格' in full
    finance = Principal.from_user({'username': 'fin', 'role': 'manager', 'department': '财务'})
    scoped = build_document_preview(str(filename), principal=finance)['text']
    assert '财务,差旅,附件甲,' in scoped and '合并续格' in scoped
    assert 'D2:D3' not in scoped and '附件乙' not in scoped and '100' not in scoped


def test_spreadsheet_excerpt_uses_original_worksheet_coordinates(tmp_path):
    from openpyxl import Workbook
    from app.rag.row_scope import project_spreadsheet_hit
    from app.rag.spreadsheets import load_spreadsheet

    path = tmp_path / "coordinate.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Expense Rows"
    sheet.append(["部门", None, "金额"])
    sheet.append(["销售", None, 600])
    sheet.append([None, None, None])
    sheet.append(["财务", None, 2200])
    workbook.save(path)
    upload = load_spreadsheet(path)
    principal = Principal.from_user({"username": "fin", "role": "manager", "department": "财务"})
    reference = project_spreadsheet_hit({"content": upload.text}, upload, principal)
    assert reference["locator"] == {"sheet": "Expense Rows", "row": 4, "column_start": 1, "column_end": 3}
    located = build_document_preview(str(path), principal=principal, text_location=reference["locator"])
    assert located["locator"] == reference["locator"]
    assert "2200" in located["text"] and "600" not in located["text"]
    refused = build_document_preview(str(path), principal=principal, text_location={"sheet": "Expense Rows", "row": 2})
    assert not refused.get("locator") and "600" not in refused["text"]
