from decimal import Decimal as D

import pytest

from app.integrations.workflows.purchase_lines import allocate, shortage


@pytest.mark.parametrize(
    ("ordered", "available", "in_transit", "pending", "expected"),
    [
        ("12", "3", "2", "0", "7"),
        ("12", "4", "1", "0", "7"),
        ("12", "4", "1", "7", "0"),
        ("12", "4", "1", "9", "0"),
        ("1.5", "0.3", "0.2", "0.4", "0.6"),
        ("0", "0", "0", "0", "0"),
    ],
)
def test_shortage_accounts_for_existing_supply(
    ordered, available, in_transit, pending, expected
):
    assert shortage(D(ordered), D(available), D(in_transit), D(pending)) == D(expected)


@pytest.mark.parametrize("position", range(4))
@pytest.mark.parametrize("invalid", ["-1", "NaN", "sNaN", "Infinity", "-Infinity"])
def test_shortage_rejects_invalid_quantities(position, invalid):
    values = [D(12), D(3), D(2), D(0)]
    values[position] = D(invalid)
    with pytest.raises(ValueError, match="请核对订购数、可用库存、在途和待采购数量"):
        shortage(*values)


@pytest.mark.parametrize(
    "stock,transit,pending,expected",
    [
        (3, 2, 0, [3, 4]),
        (4, 1, 0, [3, 4]),
        (4, 1, 7, [0, 0]),
        (4, 1, 9, [0, 0]),
    ],
)
def test_warehouse_stock_is_used_once(stock, transit, pending, expected):
    row = {"code": "0018", "unit": "件", "warehouse": "A", "stock": stock}
    lines = [
        dict(row, line=2, qty=4),
        dict(row, line=1, qty=8),
        dict(row, line=3, qty=6, warehouse="B", stock=6),
        dict(row, line=4, qty=3, unit="箱", stock=1),
    ]
    assert allocate(lines, {("0018", "A", "件"): (transit, pending)}) == {
        1: expected[0],
        2: expected[1],
        3: 0,
        4: 2,
    }


def test_invalid_inputs_never_skip_an_order_line():
    row = {
        "code": "0018",
        "unit": "件",
        "warehouse": "A",
        "stock": 3,
        "line": 1,
        "qty": 8,
    }
    with pytest.raises(ValueError, match="行号"):
        allocate([row, row], {})
    with pytest.raises(ValueError, match="库存"):
        allocate([row, dict(row, line=2, stock=2)], {})
    with pytest.raises(ValueError, match="物料编码"):
        allocate([row], {("18", "A", "件"): (2, 0)})


def test_quote_grouping_never_reuses_stock_or_combines_suppliers():
    from app.integrations.workflows.purchase_lines import (
        map_allocations, quote_summary, validate_suppliers
    )
    from app.integrations.workflows.http_pipeline import split_receipt

    offers = [dict(config=dict(quote_codes=[code], quote_currency="CNY",
                               quote_until="2099-12-31", origin="https://buyer"))
              for code in ("0018", "0020")]
    validate_suppliers(offers)
    lines = [dict(code=code, unit="件", warehouse="默认仓", line=i+1, qty=qty, stock=stock)
             for i,(code,qty,stock) in enumerate([
                 ("0018",8,3),("0018",4,3),("0020",3,1),("0040",6,6)])]
    credits = {("0018","默认仓","件"):(2,0)}
    contexts = {r["line"]:dict(order=dict(qty=r["qty"]),stock=dict(code=r["code"])) for r in lines}

    def fixed(key, value):
        return {"op":"fixed","to":"body."+key,"type":"integer",
                "options":{"value":str(value)},"required":True}

    def quote(vendor, price):
        return dict(inputs=[fixed("socid",vendor),fixed("lines[0].subprice",price),
                            fixed("lines[0].tva_tx",13),
                            dict(op="subtract",to="body.lines[0].qty",args=["order.qty","stock.free"],
                                 type="integer",required=True)])
    outputs = map_allocations(lines,contexts,credits,allocate(lines,credits),
                              [quote(51,25),quote(52,60)],offers,True)
    a,b=outputs[0],outputs[1]
    assert [r["needed"] for r in lines]==[3,4,2,0]
    assert a[2]==[1,2] and b[2]==[3]
    assert a[0]["body"]["socid"]==51 and b[0]["body"]["socid"]==52
    assert quote_summary(offers[0]["config"],a[1],True)==dict(
        currency="CNY",until="2099-12-31",net="175.00",tax="22.75",gross="197.75")
    assert quote_summary(offers[1]["config"],b[1],True)["net"]=="120.00"
    writes=[dict(node=name,fields=[header,items],source_lines=tokens)
            for name,(header,items,tokens) in zip(["purchase","supplier_1"],[a,b])]
    parent,proof=split_receipt("base",writes,"purchase")
    second,second_proof=split_receipt("base",writes,"supplier_1")
    assert parent=="base" and second!=parent and proof==second_proof
    writes[1]["fields"][0]["body"]["socid"]=97
    assert split_receipt("base",writes,"purchase")[1]!=proof


def test_quote_validation_fails_closed_on_wrong_destination_missing_or_ambiguous_item():
    from app.integrations.workflows.purchase_lines import choose_quote,validate_suppliers
    a={"config":{"origin":"https://buyer","quote_codes":["0018"],"quote_currency":"CNY"}}
    line={"line":2,"code":"0018"}
    with pytest.raises(ValueError,match="多份有效报价"):
        validate_suppliers([a,a])
    with pytest.raises(ValueError,match="多份有效报价"):
        choose_quote(line,[a,a])
    with pytest.raises(ValueError,match="没有适用"):
        choose_quote(dict(line,code="18"),[a])
    with pytest.raises(ValueError,match="同一套"):
        validate_suppliers([a,dict(config={**a["config"],"origin":"https://other"})])
    validate_suppliers([a,dict(config={**a["config"],"quote_codes":["0020"],"quote_currency":"USD"})])
    with pytest.raises(ValueError,match="生效"):
        validate_suppliers([a,dict(config={**a["config"],"quote_from":"2099-01-01"})])


def test_odoo_order_read_rejects_unfinished_pagination(monkeypatch):
    from app.integrations.workflows import purchase_lines

    monkeypatch.setattr(purchase_lines, "map_fields", lambda *args: {})
    monkeypatch.setattr(
        "app.integrations.workflows.http_pipeline.request",
        lambda *args, **kwargs: {"items":[{"id":1,"order_id":[7,"SO-1"]}], "next_cursor":"page-2"},
    )
    source = {"config":{"directories":["odoo_order"]}}
    order = {"inputs":[], "outputs":[]}
    with pytest.raises(ValueError, match="分页"):
        purchase_lines.read_order(source, order, "1", 20, True)


def test_pool_and_reconciliation_ignore_vendor_tax_and_never_cancel():
    from app.integrations.workflows.purchase_lines import compare_requirements

    a = dict(line=3, code="001", unit="件", warehouse="一仓", qty=8, stock=3, tax=13, organization="甲")
    b = dict(a, line=5, qty=4, tax=6, organization="乙")
    assert allocate([b, a], {("001","一仓","件"):(2,0)}) == {3:3,5:4}
    changes = compare_requirements([dict(a,needed=3),dict(b,needed=4)], [dict(a,needed=1)])
    assert [(r["line"],r["difference"]) for r in changes] == [(3,-2),(5,-4)]


def test_only_approved_currency_company_and_receipt_route_reach_erp():
    from app.integrations.workflows.purchase_lines import apply_purchase_scope

    header = {}
    config = dict(odoo_company=3,odoo_currency=9,odoo_receipt_type=12)
    apply_purchase_scope(header,config,False,True)
    assert header == dict(company_id=3,currency_id=9,picking_type_id=12)
    with pytest.raises(ValueError,match="币种编号"):
        apply_purchase_scope({}, {}, False, True)
    with pytest.raises(ValueError,match="报价授权"):
        apply_purchase_scope(dict(currency_id=8), config, False, True)
    with pytest.raises(ValueError,match="多币种"):
        apply_purchase_scope({},config,True,True)


def test_currency_errors_identify_the_source_line_before_any_purchase():
    from app.integrations.workflows.purchase_lines import check_currencies

    groups = {0: ({}, [], [1, 2]), 1: ({}, [], [7])}
    offers = [dict(config=dict(quote_currency=c, odoo_currency=k))
              for c, k in [("CNY", 6), ("USD", 1)]]
    assert check_currencies(groups, offers, False)
    with pytest.raises(ValueError, match="第 7 行.*USD.*不支持外币"):
        check_currencies(groups, [dict(config=dict(o["config"], odoo_currency=None))
                                  for o in offers], True)
    offers[1]["config"]["odoo_currency"] = 6
    with pytest.raises(ValueError, match="第 7 行.*冲突"):
        check_currencies(groups, offers, False)
    offers[1]["config"]["quote_currency"] = "CNY"
    assert not check_currencies(groups, offers, False)
    offers[1]["config"]["odoo_currency"] = 1
    with pytest.raises(ValueError, match="第 7 行.*冲突"):
        check_currencies(groups, offers, False)


def test_odoo_two_pages_and_limit_probe(monkeypatch):
    from app.integrations.workflows import purchase_lines

    rows=[dict(id=i, order_id=[7,"SO-1"], product_id=[1,"支架"],product_uom_qty=i) for i in range(1,13)]
    pages=[]
    def reply(source, action, args):
        body=args["body"]
        if "offset" not in body:
            return {"items":[rows[body["id"]-1]]}
        start,size=body["offset"],body["limit"]
        pages.append((start,size))
        return {"items":rows[start:start+size]}

    monkeypatch.setattr("app.integrations.workflows.http_pipeline.request", reply)
    source = {"config":{"directories":["odoo_order"]}}
    order = dict(inputs=[{"to":"body.id","from":"input.number","type":"integer","op":"copy"}],
                 outputs=[{"as":"qty","from":"body.items.0.product_uom_qty","type":"integer","op":"copy"}])
    lines, parent=purchase_lines.read_order(source,order,"2",12,True)
    assert pages==[(0,10),(10,3)] and parent=="7"
    assert lines==[(i,{"qty":i}) for i in range(1,13)]
    with pytest.raises(ValueError, match="超过授权"):
        purchase_lines.read_order(source,order,"2",11,True)


def test_warehouse_quotes_are_disjoint_and_never_fall_back_to_combined_stock():
    from app.integrations.workflows.purchase_lines import (
        apply_purchase_scope, choose_quote, validate_suppliers, warehouse_stock,
    )
    offers=[dict(config=dict(quote_codes=["0018"],stock_warehouse=k,origin="https://buyer"))
            for k in ("11","22")]
    validate_suppliers(offers)
    stock={"outputs":[{"as":"bin_11"},{"as":"bin_22"}]}
    record={"free":500,"bin_11":3,"bin_22":0}
    for i,k in enumerate(["11","22"]):
        line={"line":1,"code":"0018","warehouse":k}
        assert choose_quote(line,offers)==i
        assert warehouse_stock(stock,record,k,1)["free"]==[3,0][i]
    assert record["free"]==500
    with pytest.raises(ValueError,match="未使用总库存"):
        warehouse_stock(stock,record,"33",2)
    with pytest.raises(ValueError,match="没有适用"):
        choose_quote(dict(line,warehouse="33"),offers)
    with pytest.raises(ValueError,match="币种编号"):
        apply_purchase_scope({},dict(quote_currency="USD"),False,False)

def test_stock_review_partial_receipt_and_existing_draft():
    from app.integrations.workflows.purchase_lines import review_credits

    lines = [dict(line=i, code="0018", warehouse="A", unit="件", qty=q, stock=3)
             for i, q in enumerate([8, 4], 1)]
    entry = dict(order="SO-1", code="0018", warehouse="A", transit=2, pending=0, confirmed=True)
    graph = dict(stock_includes_transit=False, stock_includes_received=True, supplies=[entry])

    def result():
        return allocate(lines, review_credits(graph, "SO-1", lines))

    assert result() == {1: 3, 2: 4}
    for line in lines:
        line["stock"] = 4
    entry["transit"] = 1
    assert result() == {1: 3, 2: 4}
    entry["pending"] = 7
    assert result() == {1: 0, 2: 0}


def test_stock_review_included_transit_and_cancelled_supply():
    from app.integrations.workflows.purchase_lines import compare_requirements, review_credits

    lines = [dict(line=1, code="0018", warehouse="A", unit="件", qty=12, stock=5)]
    entry = dict(order="SO-1", code="0018", warehouse="A", transit=2, pending=0, confirmed=True)
    graph = dict(stock_includes_transit=True, stock_includes_received=True, supplies=[entry])
    assert allocate(lines, review_credits(graph, "SO-1", lines)) == {1: 7}
    graph["stock_includes_transit"] = False
    lines[0]["stock"] = 3
    entry["transit"] = 0  # cancelled supply no longer covers demand
    assert allocate(lines, review_credits(graph, "SO-1", lines)) == {1: 9}
    lines[0]["qty"] = 6  # revised demand only produces a difference for review
    needed = allocate(lines, review_credits(graph, "SO-1", lines))[1]
    changes = compare_requirements([dict(lines[0], needed=9)], [dict(lines[0], needed=needed)])
    assert changes[0]["difference"] == -6


def test_stock_review_unknown_or_conflicting_stops():
    from app.integrations.workflows.purchase_lines import review_credits

    lines = [dict(line=1, code="0018", warehouse="A", unit="件", qty=12, stock=3)]
    entry = dict(order="SO-1", code="0018", warehouse="A", transit=0, pending=0, confirmed=True)
    graph = dict(stock_includes_transit=False, stock_includes_received=True, supplies=[entry])
    with pytest.raises(ValueError, match="确认库存"):
        review_credits({}, "SO-1", lines)
    with pytest.raises(ValueError, match="未包含已收货"):
        review_credits(dict(graph, stock_includes_received=False), "SO-1", lines)
    with pytest.raises(ValueError, match="尚未核定"):
        review_credits(dict(graph, supplies=[dict(entry, confirmed=False)]), "SO-1", lines)
    with pytest.raises(ValueError, match="尚未核定"):
        review_credits(graph, "SO-2", lines)
    with pytest.raises(ValueError, match="只需填写一次"):
        review_credits(dict(graph, supplies=[entry, entry]), "SO-1", lines)
    with pytest.raises(ValueError, match="非负整数"):
        review_credits(dict(graph, supplies=[dict(entry, transit=None)]), "SO-1", lines)

def test_stock_review_physical_template_rejects_in_transit_stock():
    from app.integrations.workflows.purchase_lines import validate

    with pytest.raises(ValueError, match="实存库存"):
        validate(dict(stock_includes_transit=True, stock_includes_received=True))
