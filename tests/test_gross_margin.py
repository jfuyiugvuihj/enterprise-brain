from datetime import date

import pandas as pd
import pytest
from openpyxl import Workbook

from app.agents.contracts import Principal, ResourceScope
from app.storage.calculations import CalculationStorage, dataset_registry
from app.tools.excel import load_excel
from app.tools.gross_margin import PRODUCT_COLUMN, calculate_gross_margin


DATES = (date(2026, 11, 2), date(2026, 11, 8))


def sale(*rows):
    return pd.DataFrame(rows, columns=['发生日期', '商品编码', '净销售额（元）', '原销售日期'])


def cost(*rows):
    return pd.DataFrame(rows, columns=['发生日期', '商品编码', '销售成本（元）'])


def test_sales_costs_join_by_product_after_filtering_both_tables():
    result = calculate_gross_margin(sale(
        ('2026-11-02', '001', '100.30', ''),
        ('2026-11-03', '001', '-20.13', '2026-11-02'),
        ('2026-11-08', 'A2', '80.12', ''),
        ('2026-11-09', 'A2', '300', ''),
    ), cost(
        ('2026-11-02', '001', '55.17'),
        ('2026-11-08', 'A2', '30.12'),
        ('2026-11-09', 'A2', '500'),
    ), *DATES)

    assert result['gross_profit'] == '75.00'
    assert result['period'] == {'start_date': '2026-11-02', 'end_date': '2026-11-08'}
    assert result['products'][0] == {
        'product': '001', 'sales': '80.17', 'cost': '55.17', 'gross_profit': '25.00', 'issues': [],
    }


def test_unclear_refund_duplicate_cost_and_missing_cost_do_not_hide_confirmed_product():
    result = calculate_gross_margin(sale(
        ('2026-11-02', 'A', '100', ''),
        ('2026-11-03', 'B', '-10', ''),
        ('2026-11-03', 'C', '120', ''),
        ('2026-11-03', 'D', '40', ''),
    ), cost(
        ('2026-11-02', 'A', '60'),
        ('2026-11-03', 'B', '20'),
        ('2026-11-03', 'C', '50'),
        ('2026-11-05', 'C', '40'),
    ), *DATES)

    assert result['gross_profit'] is None
    rows = {row['product']: row for row in result['products']}
    assert rows['A']['gross_profit'] == '40.00'
    assert rows['B']['sales'] == '-10.00'
    assert rows['B']['gross_profit'] is None
    assert rows['B']['issues'] == ['refund_period_unknown']
    assert rows['C']['issues'] == ['duplicate_cost']
    assert rows['D']['issues'] == ['missing_cost']


def test_missing_required_currency_column_cannot_be_used():
    with pytest.raises(ValueError, match='销售成本（元）'):
        calculate_gross_margin(sale(), cost().rename(columns={'销售成本（元）': '销售成本（美元）'}), *DATES)


def test_merged_sales_amount_requires_review_only_in_its_period(tmp_path):
    path = tmp_path / 'sales.xlsx'
    book = Workbook()
    sheet = book.active
    sheet.append(['发生日期', '商品编码', '净销售额（元）'])
    sheet.append(['2026-11-02', '001', 100])
    sheet.append(['2026-10-31', '001', 250])
    sheet.append(['2026-11-01', '001', None])
    sheet.merge_cells('C3:C4')
    book.save(path)
    sales = load_excel(str(path))
    costs = cost(('2026-11-02', '001', '60'))
    assert calculate_gross_margin(sales, costs, *DATES)['gross_profit'] == '40.00'
    with pytest.raises(ValueError, match='C3:C4'):
        calculate_gross_margin(sales, costs, date(2026, 11, 1), DATES[1])


@pytest.mark.parametrize('extension', ['csv', 'xlsx'])
def test_literal_codes_preserve_zeros_without_changing_scope_columns(tmp_path, extension):
    path = tmp_path / f'sales.{extension}'
    if extension == 'csv':
        path.write_text('商品编码,密级\n001,\nNA,2\n', encoding='utf-8')
    else:
        book = Workbook()
        book.active.append(['商品编码', '密级'])
        book.active.append(['001', None])
        book.active.append(['NA', 2])
        book.save(path)
    frame = load_excel(str(path), text_columns=(PRODUCT_COLUMN,))
    assert frame[PRODUCT_COLUMN].tolist() == ['001', 'NA']
    assert pd.isna(frame['密级'].iloc[0])


def test_gross_margin_history_applies_the_current_scope_of_both_sources(monkeypatch):
    principal = Principal.from_user({'username': 'manager', 'role': 'manager', 'department': '销售'})
    departments = {'sales:v1': ['销售'], 'cost:v1': ['销售']}

    def scope(version_id):
        return ResourceScope(resource_type='dataset', resource_id=version_id, owner_id='manager',
                             classification='1', department_ids=departments[version_id])

    monkeypatch.setattr(dataset_registry, 'scope_for_version', scope)
    record = {'calculation_run_id': 'calc_test', 'owner_id': 'manager', 'status': 'completed',
              'dataset_version_id': 'sales:v1', 'parameters': {
                  'operation': 'gross_margin', 'source_version_ids': ['sales:v1', 'cost:v1'],
                  'scope': {'department_ids': ['销售'], 'classification': '1'},
              }}
    storage = CalculationStorage()
    assert storage.can_view(record, principal)
    departments['cost:v1'] = ['财务']
    assert not storage.can_view(record, principal)
    del record['parameters']['source_version_ids']
    assert not storage.can_view(record, principal)
