"""Small, explicitly granted ERP directory lookups. Never accept a URL or fields from UI."""

from app.integrations.workflows import http_pipeline as pipeline

SOURCES = {
    "odoo_order": (
        "sale.order.line",
        "order_id.name",
        ["order_id", "product_id", "product_uom_qty"],
    ),
    "odoo_product": (
        "product.product",
        "display_name",
        ["display_name", "default_code", "uom_id"],
    ),
    "odoo_supplier": ("res.partner", "name", ["name"]),
    "doli_supplier": ("thirdparties", "name", ["name", "code_fournisseur"]),
    "doli_order": ("orders", "ref_client", ["ref_client", "ref"]),
}


def query(actor, binding_id, operation, term, offset):
    from app.integrations.workflows.setup import scoped

    pipeline.require(
        operation in SOURCES and 0 <= offset <= 1000, "请选择支持查找的业务。"
    )
    model, field, fields = SOURCES[operation]
    with pipeline.db() as c:
        target = pipeline.target(c, binding_id)
        scoped(actor, target["department"])
        pipeline.require(
            operation in target["config"].get("directories", []),
            "没有开通此项查找，请管理员核对访问范围。",
            403,
        )
        pipeline.require(
            target["state"] == "active"
            and target["expires_at"] > pipeline.datetime.now(pipeline.timezone.utc),
            "连接已过期或撤销。",
            403,
        )
        pipeline.authorize(target["app_id"], "http", target["department"])
    if operation.startswith("odoo_"):
        domain = [[field, "ilike", term]]
        if operation == "odoo_supplier":
            domain.append(["supplier_rank", ">", 0])
        op = dict(
            path="/json/2/" + model + "/search_read",
            method="POST",
            write=False,
            format="json",
        )
        args = {
            "body": {
                "domain": domain,
                "fields": fields,
                "offset": offset,
                "limit": 11,
                "order": "id asc",
            }
        }
    else:
        # No client supplied SQL or filter expressions reach Dolibarr.
        op = dict(
            path="/api/index.php/" + model, method="GET", write=False, format="json"
        )
        params = {"limit": 10, "page": offset // 10, "sortorder": "ASC"}
        if operation == "doli_supplier":
            params["mode"] = 4
        args = {"query": params}
    result = pipeline.request(target, op, args).get("items")
    pipeline.require(isinstance(result, list), "软件没有返回可选清单。")
    with pipeline.db() as c:
        latest = pipeline.target(c, binding_id)
        pipeline.require(
            latest["revision"] == target["revision"] and latest["state"] == "active"
            and latest["expires_at"] > pipeline.datetime.now(pipeline.timezone.utc),
            "查询期间授权已变化，请重新选择。",
            409,
        )
        pipeline.authorize(latest["app_id"], "http", latest["department"])
    items = []
    for row in result[:10]:
        key = str(row["id"])
        pipeline.require(key.isdecimal() and 0 < len(key) <= 20, "记录编号无效。")
        if operation == "odoo_order":
            label = row["order_id"][1]
            note = f"{row['product_id'][1]} · {row['product_uom_qty']} 件"
        elif operation == "odoo_product":
            label = row["display_name"]
            note = row["uom_id"][1]
        elif operation == "doli_order":
            label = row.get("ref_client") or row["ref"]
            note = row["ref"]
        else:
            label = row["name"]
            note = row.get("code_fournisseur") or "供应商"
        if (
            operation.startswith("doli_")
            and term.casefold() not in (str(label) + " " + str(note)).casefold()
        ):
            continue
        item = dict(ref=key, label=str(label)[:120], description=str(note)[:120],
                    department=target["department"], source=target["name"])
        if operation == "odoo_product":
            item.update(unit=str(note)[:60], specification=str(row.get("default_code") or "")[:80])
        if operation == "odoo_order":
            item["specification"] = str(row["product_id"][1])[:120]
        items.append(item)
    more = len(result) > 10 if operation.startswith("odoo_") else len(result) == 10
    return dict(
        items=items, next_cursor=offset + 10 if more and offset < 1000 else None
    )


def purchase_names(target, op, body):
    """Resolve fixed recipients against this connection, never trust a client label."""
    allowed = target["config"].get("directories", [])
    if op["path"] == "/api/index.php/supplierorders" and "doli_supplier" in allowed:
        supplier = body.get("socid")
        model = "doli_supplier"
    elif op["path"] == "/json/2/purchase.order/create" and "odoo_supplier" in allowed:
        vals = body.get("vals_list") or []
        if len(vals) != 1 or not isinstance(vals[0], dict):
            return {}
        supplier = vals[0].get("partner_id")
        model = "odoo_supplier"
    else:
        return {}
    if not supplier:
        return {}
    pipeline.require(
        str(supplier).isascii()
        and str(supplier).isdigit()
        and 0 < len(str(supplier)) <= 18,
        "请重新选择已授权的供应商。",
    )
    if model == "doli_supplier":
        lookup = dict(
            path="/api/index.php/thirdparties", method="GET", write=False, format="json"
        )
        params = {
            "query": {
                "mode": 4,
                "limit": 2,
                "sqlfilters": f"(t.rowid:=:{int(supplier)})",
            }
        }
    else:
        lookup = dict(
            path="/json/2/res.partner/search_read",
            method="POST",
            write=False,
            format="json",
        )
        params = {
            "body": {
                "domain": [["id", "=", int(supplier)], ["supplier_rank", ">", 0]],
                "fields": ["name"],
                "limit": 2,
            }
        }
    rows = pipeline.request(target, lookup, params).get("items")
    pipeline.require(
        isinstance(rows, list)
        and len(rows) == 1
        and str(rows[0].get("id")) == str(supplier)
        and rows[0].get("name"),
        "无法确认供应商名称。请核对供应商是否仍有效，重新选取后预演。",
    )
    return {"supplier": str(rows[0]["name"])[:120]}
