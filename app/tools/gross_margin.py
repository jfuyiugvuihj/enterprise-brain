"""Reconcile CNY net sales and recognized product costs for the same dates."""

import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal


DATE_COLUMN = '发生日期'
PRODUCT_COLUMN = '商品编码'
SALES_COLUMN = '净销售额（元）'
COST_COLUMN = '销售成本（元）'
REFUND_DATE_COLUMN = '原销售日期'
FORMULA = '期间净销售额 − 同期间已结转销售成本'


class GrossMarginInputError(ValueError):
    """Explain a data problem without returning underlying parser errors."""


def _calendar_day(value):
    if isinstance(value, datetime):
        if not value.hour and not value.minute and not value.second and not value.microsecond and value.tzinfo is None:
            return value.date()
    elif isinstance(value, date):
        return value
    elif isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value.strip()):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    return None


def _period_rows(frame, amount_column, start_date, end_date):
    from app.tools.excel import AmbiguousExcelMerge, require_unmerged_values

    required = [DATE_COLUMN, PRODUCT_COLUMN, amount_column]
    if missing := [name for name in required if name not in frame]:
        raise GrossMarginInputError(f'请补齐资料中的列「{"、".join(missing)}」。')
    if any(sum(frame.columns == name) != 1 or any(
            re.fullmatch(re.escape(name) + r'\.[0-9]+', str(column)) for column in frame.columns)
            for name in required + ([REFUND_DATE_COLUMN] if REFUND_DATE_COLUMN in frame else [])):
        raise GrossMarginInputError('资料存在重复列名，请保留唯一的日期列、商品编码和金额列。')
    sales = amount_column == SALES_COLUMN
    occurred_dates = frame[DATE_COLUMN].map(_calendar_day)
    if occurred_dates.isna().any():
        raise GrossMarginInputError('发生日期须为完整日期（例如 2026-11-02），请补齐后核算。')
    selected = frame.loc[occurred_dates.between(start_date, end_date)]
    try:
        require_unmerged_values(selected, [PRODUCT_COLUMN, amount_column, REFUND_DATE_COLUMN])
    except AmbiguousExcelMerge as exc:
        raise GrossMarginInputError(str(exc)) from exc
    rows = defaultdict(list)
    for row in selected.to_dict('records'):
        occurred = _calendar_day(row[DATE_COLUMN])
        code = row[PRODUCT_COLUMN]
        if not isinstance(code, str) or not code.strip():
            raise GrossMarginInputError('请把商品编码保存为非空文本，保留开头的零。')
        raw_amount = str(row[amount_column]).strip()
        amount = Decimal(raw_amount) if re.fullmatch(r'[+-]?[0-9]{1,18}(?:\.[0-9]{1,2})?', raw_amount) else None
        original_date = _calendar_day(row.get(REFUND_DATE_COLUMN)) if sales and amount is not None and amount < 0 else None
        refund_unknown = (sales and amount is not None and amount < 0
                          and (original_date is None or not start_date <= original_date <= occurred))
        rows[code.strip()].append((amount, refund_unknown))
    return rows


def _amount(values):
    return None if not values or any(amount is None for amount, _ in values) else sum(amount for amount, _ in values)


def _money(amount):
    return None if amount is None else format(amount, '.2f')


def calculate_gross_margin(sales, costs, start_date, end_date):
    if start_date > end_date:
        raise GrossMarginInputError('结束日期须在开始日期之后或同一天。')
    sold = _period_rows(sales, SALES_COLUMN, start_date, end_date)
    recognized = _period_rows(costs, COST_COLUMN, start_date, end_date)
    products = []
    total = Decimal(0)
    for code in sorted(sold.keys() | recognized.keys()):
        sales_rows, cost_rows = sold.get(code, []), recognized.get(code, [])
        net_sales = _amount(sales_rows)
        cost = _amount(cost_rows) if len(cost_rows) == 1 else None
        issues = []
        if not sales_rows:
            issues.append('missing_sales')
        elif net_sales is None:
            issues.append('invalid_sales')
        if len(cost_rows) > 1:
            issues.append('duplicate_cost')
        elif not cost_rows:
            issues.append('missing_cost')
        elif cost is None:
            issues.append('invalid_cost')
        if any(refund_unknown for _, refund_unknown in sales_rows):
            issues.append('refund_period_unknown')
        profit = None
        if not issues:
            profit = net_sales - cost
            total += profit
        products.append({'product': code, 'sales': _money(net_sales), 'cost': _money(cost),
                         'gross_profit': _money(profit), 'issues': issues})
    return {
        'currency': 'CNY', 'formula': FORMULA,
        'period': {'start_date': start_date.isoformat(), 'end_date': end_date.isoformat()},
        'gross_profit': _money(total) if products and all(not row['issues'] for row in products) else None,
        'products': products,
    }
