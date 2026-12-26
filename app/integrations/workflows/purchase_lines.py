"""Bounded whole-order purchasing for the two approved ERP templates."""

import json
import re
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP

from app.integrations.connectors.http_mapping import extract_fields, map_fields

ODOO_READ = "/json/2/sale.order.line/read"
DOLI_READ = "/api/index.php/orders/{id}"
ODOO_CREATE = "/json/2/purchase.order/create"
DOLI_CREATE = "/api/index.php/supplierorders"


def shortage(ordered, available, in_transit, pending):
    values = (ordered, available, in_transit, pending)
    if not all(v.is_finite() and 0 <= v <= 10**15 for v in values):
        raise ValueError("请核对订购数、可用库存、在途和待采购数量")
    return max(Decimal(0), ordered - available - in_transit - pending)


def allocate(lines, commitments):
    """Consume a shared pool once per warehouse, unit and SKU, in stable line order."""
    pools, quantities = {}, {}
    for row in sorted(lines, key=lambda x: x["line"]):
        token = row["line"]
        if not token or token in quantities:
            raise ValueError("缺少唯一明细行号，无法确认是否重复，请核对订单。")
        # Quotes, taxes and purchasing organizations never create more physical stock.
        pool = row["code"], row["warehouse"], row["unit"]
        transit, pending = commitments.get(pool, (0, 0))
        qty, stock, transit, pending = (
            Decimal(str(n)) for n in (row["qty"], row["stock"], transit, pending)
        )
        shortage(qty, stock, transit, pending)
        if pool not in pools:
            pools[pool] = [stock, stock + transit + pending]
        previous, left = pools[pool]
        if stock != previous:
            raise ValueError(f"第 {token} 行库存发生变化，请重新预演。")
        quantities[token] = max(Decimal(0), qty - left)
        pools[pool][1] = max(Decimal(0), left - qty)
    if set(commitments) - pools.keys():
        raise ValueError("补货记录中有原单不存在的商品，请核对物料编码。")
    return quantities


def review_credits(graph, reference, lines):
    """Require an explicit, order-specific review of outstanding supply for every pool."""
    transit_in_stock = graph.get("stock_includes_transit")
    received_in_stock = graph.get("stock_includes_received")
    if type(transit_in_stock) is not bool or type(received_in_stock) is not bool:
        raise ValueError("请先确认库存是否包含在途和已收货数量，再预演。")
    if not received_in_stock:
        raise ValueError("库存未包含已收货数量，请先核对并更新库存来源，避免重复采购。")
    entries = {}
    for entry in graph.get("supplies", []):
        if entry["order"] != reference:
            continue
        key = (entry["code"], entry.get("warehouse") or "默认仓", "件")
        if key in entries:
            raise ValueError("同一订单、仓库和商品只需填写一次在途与待采购量。")
        if entry.get("confirmed") is not True:
            raise ValueError(f"物料 {key[0]} 在{key[1]}的补货量尚未核定，请核对到货、取消和有效草稿。")
        values = (entry.get("transit"), entry.get("pending"))
        if any(type(v) is not int or not 0 <= v <= 10**9 for v in values):
            raise ValueError(f"物料 {key[0]} 的在途与待采购量须填写已核定的非负整数。")
        # Stock that already includes outstanding transit must not receive the same credit twice.
        entries[key] = (0 if transit_in_stock else values[0], values[1])
    required = {(r["code"], r["warehouse"], r["unit"]) for r in lines}
    missing = required - entries.keys()
    if missing and graph.get("remaining_clear") is True:
        entries.update({key: (0, 0) for key in missing})
        missing = set()
    if missing:
        code, warehouse, _ = sorted(missing)[0]
        raise ValueError(f"物料 {code} 在{warehouse}尚未核定在途和待采购量，无补货也请明确填零。")
    return entries


def validate_sources(steps, from_odoo):
    """Whole orders use the reviewed template, including the identity of each item."""
    order, stock, *rest = steps
    line = "body.items.0." if from_odoo else "body.lines.0."
    expected = [
        (order, {"product": line + ("product_id.0" if from_odoo else "fk_product"),
                 "qty": line + ("product_uom_qty" if from_odoo else "qty"),
                 "number": "body.items.0.order_id.1" if from_odoo else "body.ref_client"}),
        (stock, {"code": "body.items.0.default_code" if from_odoo else "body.ref",
                 "free": "body.items.0.qty_available" if from_odoo else "body.stock_reel"}),
    ]
    if from_odoo:
        expected.append((rest[0], {"product": "body.id", "code": "body.ref"}))
    for step, names in expected:
        actual = {r["as"]: r["from"] for r in step["outputs"] if r.get("required", True)}
        if any(actual.get(k) != v for k, v in names.items()):
            raise ValueError("原单、物料或库存的来源已变化，请重新选择整单采购模板。")

    warehouse = next((v for v in order["outputs"] if v["as"] == "warehouse"), None)
    bins = [v for v in stock["outputs"] if v["as"].startswith("bin_")]
    if warehouse or bins:
        available = next(v for v in stock["outputs"] if v["as"] == "free")
        if (from_odoo or not warehouse or not 1 <= len(bins) <= 5
                or warehouse["from"] not in {"body.lines.0.fk_warehouse","body.lines.0.array_options.options_warehouse"}
                or not warehouse.get("required", True) or warehouse["type"] != "string"
                or warehouse.get("level",1) > available.get("level",1)):
            raise ValueError("请同时指定订单的仓库字段和各仓的可用数量，再核对字段密级。")
        for col in bins:
            key=col["as"][4:]
            if (not re.fullmatch(r"[1-9][0-9]{0,8}",key) or col["type"]!="integer"
                    or col["from"] != f"body.stock_warehouse.{key}.real"
                    or col.get("level",1) > available.get("level",1)):
                raise ValueError("分仓库存必须与授权的仓号和数量字段对应，且不能超过库存密级。")

    def check(step, key, source, op="copy"):
        rule = next((r for r in step["inputs"] if r["to"] == key), {})
        if (rule.get("from") != source or (rule.get("op") or "copy") != op
                or rule.get("args") or not rule.get("required", True) or "default" in rule):
            raise ValueError("原单或商品对应关系有误，请按采购模板重新选择商品。")

    lookup = "body.ids[0]" if from_odoo else "path.id"
    check(order, lookup, "input.number")
    check(stock, lookup, "order.product")
    if from_odoo:
        check(rest[0], "path.ref", "stock.code")
        check(rest[-1], "body.lines[0].fk_product", "sku.product")
        check(rest[-1], "body.lines[0].ref_fourn", "sku.code")
        check(rest[-1], "body.ref_supplier", "order.number")
    else:
        check(rest[-1], "body.vals_list[0].order_line[0][2].product_id", "stock.code", "enum")
        check(rest[-1], "body.vals_list[0].origin", "order.number")


def validate(graph):
    if type(graph.get("stock_includes_transit")) is not bool or type(graph.get("stock_includes_received")) is not bool:
        raise ValueError("请先确认库存是否包含在途和已收货数量。")
    if not graph["stock_includes_received"]:
        raise ValueError("库存未包含已收货数量，请先核对并更新库存来源。")
    if graph["stock_includes_transit"]:
        raise ValueError("此模板读取实存库存，不能包含在途。请核对库存口径后再预演。")
    steps = graph["steps"]
    writes = [step for step in steps if step["write"]]
    if len(writes) > 1:
        if len(writes) > 5 or len({w["binding_id"] for w in writes}) != len(writes):
            raise ValueError("每张订单最多拆给五份独立报价，请核对是否重复。")
        if steps[-len(writes):] != writes:
            raise ValueError("请先查齐库存，再按报价拆单。")
        base = writes[0]
        if base["id"] != "purchase":
            raise ValueError("请保留原采购步骤。")
        for extra in writes[1:]:
            if extra["path"] != base["path"] or extra["method"] != base["method"]:
                raise ValueError("各份报价必须使用同一种采购软件。")
            def structure(op):
                return [
                    {k:v for k,v in rule.items() if not (k=="options" and rule["to"] in {
                        "body.socid", "body.lines[0].subprice", "body.lines[0].tva_tx",
                        "body.vals_list[0].partner_id", "body.vals_list[0].order_line[0][2].price_unit",
                    })} for rule in op["inputs"]
                ]
            if structure(extra) != structure(base):
                raise ValueError("拆单只能改变供应商、单价和获批税率，商品对应与数量算法必须一致。")
        steps = steps[:-len(writes)] + [base]
    from_odoo = steps[0]["path"] == ODOO_READ
    paths = (
        [
            ODOO_READ,
            "/json/2/product.product/read",
            "/api/index.php/products/ref/{ref}",
            DOLI_CREATE,
        ]
        if from_odoo
        else [DOLI_READ, "/api/index.php/products/{id}", ODOO_CREATE]
    )
    if (
        [s["path"] for s in steps] != paths
        or [s["id"] for s in steps]
        != (
            ["order", "stock", "sku", "purchase"]
            if from_odoo
            else ["order", "stock", "purchase"]
        )
        or [s["write"] for s in steps] != [False] * (len(steps) - 1) + [True]
        or steps[0]["binding_id"] != steps[1]["binding_id"]
        or (from_odoo and steps[-2]["binding_id"] != steps[-1]["binding_id"])
        or graph.get("condition")
        != {"left": "order.qty", "op": "gt", "right": "stock.free"}
        or graph.get("trigger") != "manual"
        or graph.get("revision_from")
        or graph.get("line_from")
    ):
        raise ValueError(
            "整单采购需要完整的手动缺货采购模板，订单和库存须来自同一系统。"
        )
    validate_sources(steps, from_odoo)
    rules = {r["to"]: r for r in steps[-1]["inputs"]}
    vendor = rules.get("body.socid" if from_odoo else "body.vals_list[0].partner_id", {})
    if vendor.get("op") != "fixed":
        raise ValueError("请先核对固定的收单供应商。")
    prefix = "body.lines[0]." if from_odoo else "body.vals_list[0].order_line[0][2]."
    price = rules.get(prefix + ("subprice" if from_odoo else "price_unit"), {})
    quantity = rules.get(prefix + ("qty" if from_odoo else "product_qty"), {})
    if (
        price.get("op") != "fixed"
        or quantity.get("op") != "subtract"
        or quantity.get("args") != ["order.qty", "stock.free"]
    ):
        raise ValueError(
            "整单采购需要固定的获批报价，采购数量必须按订购数减去可用库存。"
        )
    amount = Decimal(str(price["options"]["value"]))
    if (
        not amount.is_finite()
        or not 0 < amount < 10**12
        or amount.as_tuple().exponent < -2
    ):
        raise ValueError("请核对已批准采购报价，单价须大于零且最多两位小数。")
    return from_odoo


def read_order(source, order, number, limit, from_odoo):
    from . import http_pipeline as p

    def fetch(ref):
        args = map_fields(order["inputs"], {"input": {"number": str(ref)}})
        return p.request(source, order, args)

    raw = fetch(number)
    if not from_odoo:
        items = raw.get("lines")
        if (
            not isinstance(items, list)
            or not 1 <= len(items) <= limit
            or raw.get("next_cursor")
            or raw.get("has_more")
            or str(raw.get("id")) != str(number)
        ):
            raise ValueError(
                f"原单明细为空、不完整或超过授权的 {limit} 行，请分批核对。"
            )
        if len({str(r.get("fk_unit")) for r in items}) != 1:
            raise ValueError("原单使用多种计量单位，请换算并分开复核。")
        return [
            (
                int(line.get("id") or 0),
                extract_fields(order["outputs"], {**raw, "lines": [line]}),
            )
            for line in items
        ], str(number)
    if "odoo_order" not in source["config"].get("directories", []):
        raise ValueError("请申请销售单明细目录权限，再按整单核对。")
    if (not isinstance(raw.get("items"), list) or len(raw["items"]) != 1
            or raw.get("next_cursor") or raw.get("has_more")):
        raise ValueError(f"原单明细分页未完成或为空，请分批核对。")
    parent = raw["items"][0]["order_id"][0]
    find = {
        "method": "POST",
        "path": "/json/2/sale.order.line/search_read",
        "write": False,
        "format": "json",
    }
    args = {
        "body": {
            "domain": [["order_id", "=", parent]],
            "fields": ["order_id", "product_id", "product_uom_qty"],
            "limit": limit + 1,
            "order": "id asc",
        }
    }
    items = []
    while len(items) <= limit:
        size = min(10, limit + 1 - len(items))
        args["body"].update(offset=len(items),limit=size)
        listed = p.request(source, find, args)
        page = listed.get("items")
        if (not isinstance(page, list) or listed.get("next_cursor") or len(page)>size
                or (listed.get("has_more") and len(page)<size)):
            raise ValueError("原单明细分页未完成，请分批核对。")
        for item in page:
            if (not isinstance(item, dict) or type(item.get("id")) is not int
                    or item["id"] <= (items[-1]["id"] if items else 0)):
                raise ValueError("订单明细行号重复、缺失或顺序已改变，请重新核对。")
            items.append(item)
        if len(page) < size:
            break
    if len(items)>limit or not any(str(item["id"])==str(number) for item in items):
        raise ValueError(f"没有找到完整的订单或超过授权的 {limit} 行，请核对原单。")
    result = []
    for line in items:
        row = fetch(line["id"]) if str(line["id"]) != str(number) else raw
        if (
            row.get("has_more") or row.get("next_cursor") or len(row.get("items", [])) != 1
            or line["order_id"][0] != parent
            or row["items"][0]["order_id"][0] != parent
            or row["items"][0]["id"] != line["id"]
            or any(row["items"][0].get(k) != line.get(k) for k in ("product_id","product_uom_qty"))
        ):
            raise ValueError("原单明细发生变化，请重新预演。")
        result.append((line["id"], extract_fields(order["outputs"], row)))
    return result, str(parent)


def validate_suppliers(receivers):
    configs = [r["config"] for r in receivers]
    if len(configs)>1:
        if len({c["origin"].lower() for c in configs})!=1:
            raise ValueError("请为同一套采购软件选择报价，避免跨企业发送。")
        if any(not c.get("quote_codes") for c in configs):
            raise ValueError("拆给多个供应商时，每份报价都必须明确适用的物料。")
    used = set()
    today = datetime.now(UTC).date().isoformat()
    for cfg in configs:
        if cfg.get("quote_from", "") > today:
            raise ValueError("所选报价尚未生效，请核对起始日期。")
        if cfg.get("quote_until") and cfg["quote_until"] < today:
            raise ValueError("采购报价已到期，请重新授权。")
        for code in cfg.get("quote_codes", []):
            key = (code, cfg.get("stock_warehouse") or "默认仓")
            if key in used:
                raise ValueError(f"物料 {code} 在{key[1]}有多份有效报价，请保留一份。")
            used.add(key)


def choose_quote(line,receivers):
    warehouse = line.get("warehouse") or "默认仓"
    matches = [i for i,r in enumerate(receivers)
               if (r["config"].get("stock_warehouse") or "默认仓") == warehouse
               and (not r["config"].get("quote_codes") or line["code"] in r["config"]["quote_codes"])]
    if len(matches)!=1:
        issue = "有多份有效报价" if matches else "没有适用的核准报价"
        raise ValueError(f"第 {line['line']} 行物料 {line['code']} 在{warehouse}{issue}，请重新选择。")
    return matches[0]


def quote_summary(config,details,from_odoo):
    # Odoo may apply product-specific taxes. Never present a guessed gross total.
    net = Decimal(0)
    tax = Decimal(0)
    for part in details:
        values=part if from_odoo else part[2]
        price = Decimal(str(values["subprice" if from_odoo else "price_unit"]))
        quantity = Decimal(str(values["qty" if from_odoo else "product_qty"]))
        if not price.is_finite() or not 0 < price <= 10**10 or price.as_tuple().exponent < -2:
            raise ValueError("核准单价必须为正数，最多两位小数。")
        amount=price*quantity
        net+=amount
        if from_odoo:
            rate=Decimal(str(values["tva_tx"]))
            if not rate.is_finite() or not 0 <= rate <= 100:
                raise ValueError("报价税率超出范围。")
            tax+=(amount*rate/100).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    return dict(currency=config["quote_currency"],until=config["quote_until"],
                net=format(net,".2f"),tax=format(tax,".2f") if from_odoo else None,
                gross=format(net+tax,".2f") if from_odoo else None)


def apply_purchase_scope(header, config, from_odoo, mixed):
    """Additional constants come only from the approved quote, never from the sale."""
    keys={"odoo_company":"company_id","odoo_receipt_type":"picking_type_id","odoo_currency":"currency_id"}
    foreign = config.get("quote_currency","CNY") != "CNY"
    if from_odoo:
        if mixed or foreign:
            raise ValueError("此接收端未授权多币种结算，不能按本位币代发。请拆开核对。")
        return
    if (mixed or foreign) and not config.get("odoo_currency"):
        raise ValueError("请为每份报价核准接收方币种编号，避免按默认币种误发。")
    for key,field in keys.items():
        if field in header:
            raise ValueError("采购组织、收货仓和币种只能在报价授权中指定。")
        if config.get(key):
            header[field]=config[key]


def check_currencies(groups, receivers, from_odoo):
    """Validate all suppliers before preparing the first outbound order."""
    codes = {receivers[i]["config"].get("quote_currency", "CNY") for i in groups}
    mixed = len(codes) > 1
    by_code, by_id = {}, {}
    for index, (_, _, assigned) in groups.items():
        cfg = receivers[index]["config"]
        code = cfg.get("quote_currency", "CNY")
        key = cfg.get("odoo_currency")
        where = f"原单第 {assigned[0]} 行"
        if from_odoo:
            if code != "CNY":
                raise ValueError(f"{where}的报价为 {code}，接收端不支持外币，请重新选择报价。")
            continue
        if (mixed or code != "CNY") and not key:
            raise ValueError(f"{where}缺少 {code} 的接收方币种编号，请核对报价授权。")
        if by_code.setdefault(code, key) != key or by_id.setdefault(key, code) != code:
            raise ValueError(f"{where}的 {code} 币种编号与其他报价冲突，请核对报价授权。")
    return mixed


def map_allocations(lines, contexts, credits, allocations, actions, receivers, from_odoo):
    """Plan all target payloads before any receiver can see an order."""
    allocations_by_quote = {}
    for line in lines:
        token = line["line"]
        key = line["code"], line["warehouse"], line["unit"]
        line["transit"], line["pending"] = credits.get(key, (0, 0))
        quantity = allocations[token]
        line["needed"] = int(quantity)
        if quantity != int(quantity):
            raise ValueError(f"第 {token} 行不是整件，请检查单位。")
        if not quantity:
            continue
        selection = choose_quote(line, receivers)
        if contexts[token]["stock"]["code"] != line["code"]:
            raise ValueError("库存物料与当前订单行不符，请重新预演。")
        operation = actions[selection]
        ctx = contexts[token]
        mapped = {**ctx, "stock": {**ctx["stock"], "free": line["qty"] - int(quantity)}}
        try:
            fields = map_fields(operation["inputs"], mapped)
        except ValueError as exc:
            raise ValueError(f"第 {token} 行物料 {line['code']} · {exc}") from None
        header = fields["body"] if from_odoo else fields["body"]["vals_list"][0]
        detail = header.pop("lines" if from_odoo else "order_line")
        payload, combined, assigned = allocations_by_quote.setdefault(selection,(fields,[],[]))
        if len(detail) != 1 or fields != payload:
            raise ValueError("供应商或订单信息不一致，请分开采购。")
        combined.extend(detail)
        assigned.append(token)
    return allocations_by_quote


def warehouse_stock(stock, item, warehouse, line):
    """Only an approved individual bin can satisfy a warehouse-specific request."""
    if not any(v["as"].startswith("bin_") for v in stock["outputs"]):
        return item
    qty = item.get("bin_" + warehouse)
    if type(qty) is not int or qty < 0:
        raise ValueError(f"第 {line} 行无法核实 {warehouse} 仓的可用数量，请核对分仓授权。未使用总库存。")
    return dict(item, free=qty, warehouse=warehouse)


def purchase_steps(graph, deps, number):
    """Use the same approved mappings, quote and validation at trial and review."""
    from app.integrations.connectors.business_picker import purchase_names

    from . import http_pipeline as p

    def check(op):
        with p.db() as c:
            row = p.resolve(c, op, graph["department"])
            p.require(
                row["revision"] == deps.get(row["id"]), "授权已变化，请重新预演。", 409
            )
            return row

    from_odoo = validate(graph)
    first, stock, *rest = graph["steps"]
    actions = [s for s in rest if s["write"]]
    reader = check(first)
    receivers = [check(s) for s in actions]
    validate_suppliers(receivers)
    limit = min(r["config"].get("purchase_limit", 1) for r in [reader,*receivers])
    p.require(limit > 1, "销售和采购两边都需要批准整单处理，请从系统授权申请。", 403)
    valid_until = min(r["config"].get("quote_until", "") for r in receivers)
    p.require(
        valid_until and valid_until >= datetime.now(UTC).date().isoformat(),
        "采购报价已到期或缺少有效期，请重新授权。",
    )
    rows, parent = read_order(reader, first, number, limit, from_odoo)
    yield first["id"], None
    lines, stocks, contexts = [], {}, {}
    for line, item in sorted(rows, key=lambda x: x[0]):
        if line <= 0 or line in contexts:
            raise ValueError("明细行号缺失或重复，请核对原单。")
        ctx = {"input": {"number": number}, "order": item}
        warehouse = str(item.get("warehouse") or item.get("warehouse_id") or "默认仓")
        unit = str(item.get("unit") or item.get("uom") or "件")
        if unit != "件":
            raise ValueError(f"第 {line} 行单位为{unit}，请先按核准的件数换算。")
        product = (item["product"], warehouse, unit)
        if product not in stocks:
            stocks[product] = p.read_pages(
                check(stock),
                stock,
                map_fields(stock["inputs"], ctx),
                graph["department"],
            )
        ctx["stock"] = warehouse_stock(stock, stocks[product], warehouse, line)
        stock_warehouse = str(ctx["stock"].get("warehouse") or ctx["stock"].get("warehouse_id") or "默认仓")
        if stock_warehouse != warehouse or str(ctx["stock"].get("unit") or "件") != unit:
            raise ValueError(f"第 {line} 行的库存仓库或单位与原单不同，请核对库存来源。")
        contexts[line] = ctx
        lines.append(
            {
                "line": line,
                "code": ctx["stock"]["code"],
                "qty": item["qty"],
                "stock": ctx["stock"]["free"],
                "warehouse": warehouse,
                "unit": unit,
            }
        )
    yield stock["id"], None
    reference = rows[0][1]["number"]
    credits = review_credits(graph, reference, lines)
    allocations = allocate(lines, credits)
    if from_odoo:
        sku = rest[0]
        for ctx in contexts.values():
            ctx["sku"] = p.read_pages(
                check(sku), sku, map_fields(sku["inputs"], ctx), graph["department"]
            )
            if ctx["sku"]["code"] != ctx["stock"]["code"]:
                raise ValueError("两边物料编码不一致，请重新对应商品。")
        yield sku["id"], None
    allocations_by_quote = map_allocations(
        lines, contexts, credits, allocations, actions, receivers, from_odoo
    )
    reviewed = {
        (e["code"], e.get("warehouse") or "默认仓"): e
        for e in graph.get("supplies", []) if e["order"] == reference
    }
    for line in lines:
        entry = reviewed.get((line["code"], line["warehouse"]), {"transit": 0})
        line["transit"] = entry["transit"]
        line["stock_includes_transit"] = graph["stock_includes_transit"]
    writes = []
    mixed = check_currencies(allocations_by_quote, receivers, from_odoo)
    for index, operation in enumerate(actions):
        if index not in allocations_by_quote:
            continue
        payload, combined, assigned = allocations_by_quote[index]
        header = payload["body"] if from_odoo else payload["body"]["vals_list"][0]
        header["lines" if from_odoo else "order_line"] = combined
        receiver = check(operation)
        apply_purchase_scope(header,receiver["config"],from_odoo,mixed)
        names = purchase_names(receiver, operation, payload["body"])
        if not names:
            raise ValueError("请先授权供应商目录，核对实际收单方。")
        result = dict(node=operation["id"],system=receiver["name"],
                      operation=operation["name"],fields=payload,names=names)
        if receiver["config"].get("quote_codes"):
            result["source_lines"] = assigned
            config=receiver["config"]
            result["quote"] = quote_summary(config,combined,from_odoo)
            result["quote"].update({k:config[k] for k in ("quote_contract","quote_from","odoo_receipt_type",
                "odoo_company","stock_warehouse","odoo_currency") if config.get(k)})
        writes.append(result)
    check(first)
    yield (
        None,
        {
            "values": {"input": {"number": number}, "order": {"number": reference}},
            "purchase": {
                "lines": lines,
                "order": parent,
                "until": valid_until,
                "from_odoo": from_odoo,
                "total": sum(line["needed"] for line in lines),
            },
            "matches": bool(writes),
            "writes": writes,
        },
    )


def compare_requirements(previous, current):
    """Compare known stable lines. A negative delta is never a cancellation instruction."""
    def by_line(rows):
        return {(r["line"],r["code"],r["warehouse"],r["unit"]):r["needed"] for r in rows}
    old, new = by_line(previous), by_line(current)
    return [dict(line=k[0],code=k[1],warehouse=k[2],unit=k[3],before=old.get(k,0),
                 after=new.get(k,0),difference=new.get(k,0)-old.get(k,0))
            for k in sorted(old.keys() | new.keys()) if old.get(k,0)!=new.get(k,0)]


def prior_allocation(graph, result, *, viewer=None):
    """Only link an original receipt after checking the current viewer can read it."""
    from . import http_pipeline as p
    order=result.get("purchase")
    if not order:
        return
    first=graph["steps"][0]
    op=next(x for x in graph["steps"] if x["write"])
    with p.db() as c:
        source=p.resolve(c,first,graph["department"])["config"]["origin"].lower()
        receiver=p.resolve(c,op,graph["department"])["config"]["origin"].lower()
        number=["order",order["order"]] if order["from_odoo"] else str(int(order["order"]))
        parent=p.digest([graph["department"],source,receiver,op["method"],op["path"],number])
        row=c.execute("""SELECT s.state,s.fingerprint,r.id,r.payload,r.state AS original_state FROM http_step_receipts s
            JOIN http_reviews r ON r.id=s.review WHERE s.business_key=%s""",(parent,)).fetchone()
        visible=False
        if row and viewer is not None:
            from fastapi import HTTPException
            from . import setup
            actor,can_review=viewer
            try:
                setup.review_access(c, actor, row["id"], can_review)
                visible=True
            except HTTPException as exc:
                if exc.status_code not in (403,404):
                    raise
    if not row:
        return
    if visible:
        result["prior_review"]=row["id"]
    writes=result["writes"]
    fingerprint=(p.split_receipt(parent,writes,writes[0]["node"])[1] if len(writes)>1
                 else p.digest(writes[0]["fields"]) if writes else None)
    complete = row["state"]=="confirmed" and row["original_state"]=="confirmed"
    if complete and row["fingerprint"]==fingerprint:
        return
    changes=[]
    if visible:
        old=json.loads(p.reveal(row["id"],row["payload"]))
        changes=compare_requirements(old.get("purchase",{}).get("lines",[]),order["lines"])
    message="原单已有采购记录，"
    if not complete:
        message+="还有接收方未确认，请在原记录中查证或继续办理。"
    elif changes:
        message+="补货需求已变化。"
    else:
        message+="请核对供应商、报价和分单方式。"
    return dict(changes=changes,message=message+"请先核对原采购单，不会自动补发或删除。")
