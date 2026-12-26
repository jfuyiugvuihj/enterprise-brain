from io import BytesIO
from types import SimpleNamespace

import pandas as pd
import pytest
from openpyxl import load_workbook

from app.semantics.receivables import reconcile, workbook


def run(orders, receipts, units="金额（元）"):
    return reconcile(pd.DataFrame(orders, columns=["订单号", "销售（元）"]),
                     pd.DataFrame(receipts, columns=["单号", units]),
                     "订单号", "销售（元）", "单号", units)


def test_three_receipts_do_not_triple_the_order_and_export_is_traceable():
    result = run([["=304", 1000]], [["=304", 200], ["=304", 300], ["=304", 100]])
    assert result['totals'] == ['1000.00', '600.00', '400.00']
    assert result['receipt_count'] == 3 and result['matched'] == 1
    src = SimpleNamespace(filename='明细.csv', version_id='id:v2', key='订单号', amount='销售（元）')
    book = load_workbook(BytesIO(workbook(result, [src, src])))
    assert list(book.worksheets[0].values)[1] == ('=304', 1000, 600, 400, 3, '已匹配')
    assert book.worksheets[0]['A2'].data_type == 's'
    assert [r[3] for r in list(book.worksheets[1].values)[1:]] == [1000, 200, 300, 100]


def test_repeated_missing_unmatched_and_overpaid_do_not_distort_totals():
    result = run([['01', 2], ['1', 3], ['1', 3], ['2', None], ['3', 1], ['4', 2]],
                 [['01', '0.01'], ['1', 2], ['2', 1], ['4', 3], ['5', 1]])
    assert result['totals'] == ['2.00', '0.01', '1.99']
    assert result['unresolved'] == 5
    assert all('amounts' not in row for row in result['rows'] if row['issue'])
    assert run([['2', 6]], [['2', None]])['totals'] is None


def test_unclear_units_and_empty_keys_prevent_matching():
    with pytest.raises(ValueError, match='元'):
        run([['1', 3]], [['1', 2]], '金额（万元）')
    with pytest.raises(ValueError, match='编号'):
        run([['', 3]], [['1', 2]])
