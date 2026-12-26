"""Version-bound HTTP reads, reviewed writes and receiver-side reconciliation."""

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from app.integrations.connections.http_certificates import local_file, verify_identity
from uuid import uuid4

from fastapi import HTTPException

from app.integrations.access import db
from app.integrations.connections.credentials import reveal, seal
from app.integrations.connectors.http_mapping import extract_fields, map_fields
from app.integrations.connectors.http_transport import (
    TransportError,
    execute,
    validate_operation,
)
from app.integrations.flows import authorize

PRIVATE = re.compile(
    r"password|passwd|phone|mobile|token|cookie|secret|authorization|api[_-]?key|身份证|手机号|密码|原文",
    re.I,
)


def require(condition, reason, status=422):
    if not condition:
        raise HTTPException(status, reason)


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False, default=str).encode()
    ).hexdigest()


def target(conn, key, lock=False):
    row = conn.execute(
        "SELECT * FROM http_targets WHERE id=%s" + (" FOR UPDATE" if lock else ""),
        (key,),
    ).fetchone()
    require(row, "请选择已登记的系统。", 404)
    return row


def resolve(conn, op, department):
    row = target(conn, op["binding_id"])
    require(
        row["state"] == "active" and row["expires_at"] > datetime.now(timezone.utc),
        "连接已失效，请重新申请授权。",
        403,
    )
    require(row["department"] == department, "请选择同一部门的连接。", 403)
    app = authorize(row["app_id"], "http", department)
    cfg = row["config"]
    approved = cfg["permissions"]
    rule = next(
        (
            r
            for r in approved
            if r["path"] == op["path"] and r["method"] == op["method"]
        ),
        None,
    )
    require(
        rule
        and rule["write"] == op["write"]
        and rule["verify_path"] == op.get("verify_path", "")
        and all(
            rule.get(k, "") == op.get(k, "")
            for k in ("record_path", "absent_field", "absent_value")
        ),
        "此路径、用途或查证地址未获批准，请联系接口管理员。",
        403,
    )
    names = {r["to"] for r in op["inputs"]} | {r["from"] for r in op["outputs"]}
    fixed = {r["to"]:r.get("options",{}).get("value") for r in op["inputs"] if r.get("op")=="fixed"}
    require(fixed==rule.get("constants",{}),"固定字段发生变化，请重新授权。",403)
    if op.get("absent_field"):
        require(
            op.get("idempotency_header")
            and op.get("verify_path")
            and op["absent_field"] != op.get("success_path"),
            "自动补发必须指定独立的未登记标记和防重复请求头。",
        )
        names.add(op["absent_field"])
    if op.get("success_path"):
        names.add(op["success_path"])
    if op.get("cursor_field"):
        require(
            not op["write"]
            and op["method"] == "GET"
            and re.fullmatch(r"[\w-]+", op.get("cursor_param", ""))
            and op["cursor_field"].startswith("body."),
            "分页查询需要提供游标和查询参数。",
        )
        require(
            all("[]" in x["from"] for x in op["outputs"]),
            "分页读取仅支持逐行提取明细。",
        )
        names.update([op["cursor_field"], "query." + op["cursor_param"]])
    require(names <= set(rule["fields"]), "接口包含未授权字段，请检查字段范围。", 403)
    require(not any(PRIVATE.search(n) for n in names), "含受限字段，不能传送。", 403)
    levels = rule.get("levels", {})
    for item in op["outputs"] + op["inputs"]:
        field = item.get("to") or item["from"]
        require(
            type(item.get("level", 1)) is int and 1 <= item.get("level", 1) <= 3,
            "字段密级无效。",
        )
        require(
            item.get("level", 1) == levels.get(field, 1),
            "字段密级已变化，请重新申请授权。",
            403,
        )
    row["limit"] = min(int(app.max_clearance), rule.get("clearance", 1))
    return row


def verify_origin(conn, graph, op):
    """Never accept a user-edited copy as proof of an approved operation."""
    if not any(op.get(name) for name in ("source_plan", "source_revision", "source_operation")):
        return
    version = conn.execute(
        """SELECT v.definition FROM http_versions v JOIN http_plans p ON p.id=v.plan
           WHERE p.id=%s AND v.revision=%s AND p.active IS NOT NULL""",
        (op.get("source_plan"), op.get("source_revision")),
    ).fetchone()
    require(version, "来源业务已暂停或版本不存在，请重新选择操作。", 409)
    spec = version["definition"]
    source = spec["graph"]
    require(source["department"] == graph["department"] and not source.get("whole_order"),
            "来源操作的部门或采购范围不适用。", 403)
    original = next((item for item in source["steps"] if item["id"] == op.get("source_operation")), None)
    require(original and not original.get("source_plan"), "请直接选择已发布的原始操作。", 409)
    require(all(original.get(k) == op.get(k) for k in (
        "binding_id", "method", "path", "format", "write", "verify_path", "success_path",
        "success_value", "absent_field", "absent_value", "record_path", "idempotency_header",
        "cursor_field", "cursor_param", "outputs"
    )), "操作范围已改变，请重新选择来源版本。", 409)
    def schema(item):
        return [(r["to"], r.get("type"), r.get("level", 1), r.get("unit"), r.get("required", True))
                for r in item["inputs"]]
    require(schema(original) == schema(op), "操作的接收字段、单位或密级已改变。", 409)
    live_target = target(conn, op["binding_id"])
    require(spec["deps"].get(live_target["id"]) == live_target["revision"],
            "来源版本授权已改变，请重新选择操作。", 409)


def definition(conn, graph):
    levels = {"input.number": 1}
    units = {}
    refs = {"input.number"}
    ids = {"input"}
    writing = False
    actions = set()
    purchases = []
    deps = {}
    for op in graph["steps"]:
        validate_operation(op)
        verify_origin(conn, graph, op)
        require(
            not op["write"]
            or not op.get("verify_path")
            or op.get("idempotency_header"),
            "查证需要填写防重复请求头。",
        )
        require(op["name"] and op["outputs"], "请填写操作名称和返回字段。")
        require(
            not op["write"]
            or os.getenv("EB_HTTP_WRITE_DEPARTMENT", "") == graph["department"],
            "本部门尚未开放写入。",
            403,
        )
        for item in op["inputs"] + op["outputs"]:
            require(
                set(item)
                <= {
                    "to",
                    "from",
                    "type",
                    "required",
                    "as",
                    "op",
                    "args",
                    "factor",
                    "options",
                    "timezone",
                    "level",
                    "unit",
                    "code",
                    "currency",
                    "label",
                    "default",
                },
                "不支持的字段配置。",
            )
        require(
            len({r["as"] for r in op["outputs"]}) == len(op["outputs"]),
            "返回字段名称重复。",
        )
        require(
            {x["to"] for x in op["inputs"] if x["to"].startswith("path.")}
            == {"path." + k for k in re.findall(r"\{(\w+)\}", op["path"])},
            "请为每一个路径参数选择对应字段。",
        )
        for item in op["outputs"]:
            require(
                not set(item) & {"op", "args", "default", "options"}
                and item["from"].startswith("body."),
                "请直接选择响应字段。",
            )
        name = op["id"]
        require(
            name not in ids and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,39}", name),
            "步骤标识重复或不合法。",
        )
        ids.add(name)
        require(not writing or op["write"], "请将查询放在写入前。")
        if op["write"]:
            action = (op["binding_id"], op["method"], op["path"])
            require(action not in actions, "同一个写入操作不能重复添加。")
            actions.add(action)
        writing |= op["write"]
        require(op["method"] != "GET" or not op["write"], "查询不能标为写入。")
        require(
            op["method"] == "GET" or op["write"] or op["method"] == "POST",
            "修改操作必须复核。",
        )
        require(op["binding_id"], "请先为每个步骤选择系统。")
        row = resolve(conn, op, graph["department"])
        require(not row["config"].get("quote_codes") or graph.get("whole_order"),
                "这份报价限定了物料，请按整单核对。",403)
        if graph.get("whole_order") and op["write"]:
            purchases.append(row)
        deps[row["id"]] = row["revision"]
        destinations = set()
        for r in op["inputs"]:
            require(
                r.get("op")
                in (
                    None,
                    "copy",
                    "fixed",
                    "subtract",
                    "add",
                    "multiply",
                    "divide",
                    "date",
                    "scale",
                    "enum",
                ),
                "不支持的转换方式。",
            )
            if "args" in r:
                require(
                    isinstance(r["args"], list)
                    and len(r["args"]) == 2
                    and r.get("op") in ("subtract", "add", "multiply", "divide"),
                    "请指定两个计算字段。",
                )
            sources = ["input.number"] if r.get("op")=="fixed" else r.get("args") or [r.get("from")]
            require(
                all(s in refs for s in sources),
                f"{op['name']} 的来源不可用，请重新选择上一步的字段。",
            )
            require(
                r["to"].split(".")[0] in ("path", "query", "body", "headers")
                and r["to"] not in destinations,
                "请求字段位置有误或重复。",
            )
            if (r.get("op") or "copy") == "copy" and units.get(sources[0]) and r.get("unit"):
                require(units[sources[0]] == r["unit"],
                        f"{op['name']} 的来源和接收单位不同，请先确认换算方式。")
            if r.get("op") == "scale":
                from decimal import Decimal, InvalidOperation
                try:
                    factor = Decimal(str(r.get("factor", "")))
                except InvalidOperation:
                    factor = Decimal(0)
                require(factor.is_finite() and factor > 0, "请填写已核实的正数换算倍数。")
            inherited = max(levels[s] for s in sources)
            require(inherited <= r.get("level", 1),
                    f"{op['name']} 的接收字段可见级别低于来源，请重新申请授权。", 403)
            require(
                max(inherited, r.get("level", 1)) <= row["limit"],
                "来源字段密级超过接收方授权，计算后也不能发送。",
                403,
            )
            destinations.add(r["to"])
        for r in op["outputs"]:
            alias = r["as"]
            require(
                re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,39}", alias)
                and name + "." + alias not in refs,
                "请为返回值填写唯一的英文标识。",
            )
            if not writing:
                require(
                    r.get("level", 1) <= row["limit"], "读取字段超出授权密级。", 403
                )
                levels[name + "." + alias] = r.get("level", 1)
                units[name + "." + alias] = r.get("unit", "")
                refs.add(name + "." + alias)
    cond = graph.get("condition") or {}
    if cond.get("left"):
        require(
            cond["left"] in refs
            and cond.get("right") in refs
            and cond["op"] in {"lt", "le", "gt", "ge", "eq", "ne"},
            "条件需要两个可用的查询结果。",
        )
    for attr in ("revision_from", "line_from", "offset_from"):
        ref = graph.get(attr)
        require(not ref or ref in refs, "请选择已读取的版本、明细或增量字段。")
    if graph.get("offset_from"):
        first = graph["steps"][0]
        require(
            graph["trigger"] == "timer"
            and not first["write"]
            and first["method"] == "GET"
            and re.fullmatch(r"[A-Za-z_][\w-]{0,40}", graph.get("offset_param", "")),
            "请选择定时读取，并设置增量查询参数。",
        )
        first_row = target(conn, first["binding_id"])
        require(
            any(
                rule["method"] == "GET"
                and rule["path"] == first["path"]
                and "query." + graph["offset_param"] in rule["fields"]
                for rule in first_row["config"]["permissions"]
            ),
            "增量查询参数未授权。",
            403,
        )
    if graph.get("whole_order"):
        from .purchase_lines import validate, validate_suppliers
        try:
            validate(graph)
            validate_suppliers(purchases)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except (ArithmeticError, LookupError, TypeError, AttributeError):
            raise HTTPException(422, "请检查整单采购的物料、供应商和报价。") from None
    if graph.get("trigger") == "workflow":
        upstream = workflow(conn, graph)
        deps["workflow"] = upstream["version"]
    return deps


def workflow(conn, g):
    row = conn.execute(
        """SELECT v.* FROM integration_graph_versions v JOIN integration_graphs x USING(id)
       WHERE v.id=%s AND x.active=v.version""",
        (g.get("workflow_id"),),
    ).fetchone()
    require(
        row
        and row["dependencies"]["kind"] in ("ticket", "expense")
        and row["dependencies"]["department"] == g["department"],
        "请选择同部门正在运行的工单或费用流程。",
        403,
    )
    require(
        not row["dependencies"].get("notify") and not row["dependencies"].get("canvas"),
        "旧流程已启用通知，请先关闭旧通知再接管。",
        409,
    )
    from .registry import active

    active(row["id"], row["version"])
    return row


def request(row, op, fields, key="", verify=False):
    conf = dict(row["config"])
    verify_identity(conf)
    for item in ("ca", "cert", "key_file"):
        if conf.get(item):
            conf[item] = str(local_file(conf[item], "key" if item == "key_file" else "crt"))
    try:
        return execute(
            conf, reveal(row["id"], row["credential"]), op, fields, key, verify=verify
        )
    except TransportError as exc:
        raise HTTPException(exc.status, str(exc)) from None


def read_pages(row, op, fields, dept):
    from app.integrations.connectors.http_mapping import lookup, MISSING

    result = {}
    seen = set()
    for page in range(10):
        if page:
            with db() as c:
                fresh = resolve(c, op, dept)
                require(
                    fresh["revision"] == row["revision"],
                    "分页期间授权变化，已停止。",
                    409,
                )
        raw = request(row, op, fields)
        if op["path"] in ("/api/index.php/orders/{id}", "/json/2/sale.order.line/read"):
            require(not raw.get("has_more") and not raw.get("next_cursor"),
                    "原单明细分页未结束，请改用整单核对。")
        if any(re.match(r"body\.lines(?:\.0|\[0\])\.", x["from"]) for x in op["outputs"]):
            require(isinstance(raw.get("lines"), list) and len(raw["lines"]) == 1,
                    "当前模板只处理单行订单。请核对明细，选择整单采购或改用单行订单。未发送任何内容。")
        values = extract_fields(op["outputs"], raw)
        if not op.get("cursor_field"):
            return values
        for name, items in values.items():
            require(
                isinstance(items, list) and len(items) <= 100,
                "请将每页明细限制在 100 行以内。",
            )
            result.setdefault(name, []).extend(items)
        cursor = lookup({"body": raw}, op["cursor_field"])
        if cursor is MISSING or cursor is None or cursor == "":
            return result
        require(
            isinstance(cursor, (str, int))
            and len(str(cursor)) <= 256
            and cursor not in seen,
            "返回游标无效或重复，请核对分页设置。",
        )
        seen.add(cursor)
        fields.setdefault("query", {})[op["cursor_param"]] = cursor
    raise HTTPException(422, "超过 10 页，请缩小范围。")


def read_steps(graph, deps, number, offset=None):
    for step, result in staged_steps(graph, deps, number, offset):
        if step is None:
            return result


def matches_condition(cond, ctx):
    import operator
    from decimal import Decimal, InvalidOperation

    if not cond or not cond.get("left"):
        return True
    def field(ref):
        node, key = ref.split(".", 1)
        return ctx.get(node, {}).get(key)
    a, b = field(cond["left"]), field(cond["right"])
    require(a is not None and b is not None, "缺少判断依据，请人工核对。")
    if cond["op"] not in ("eq", "ne"):
        try:
            a, b = Decimal(str(a)), Decimal(str(b))
        except InvalidOperation:
            raise HTTPException(422, "判断条件需要两个可比较的数值，请核对字段。") from None
        require(a.is_finite() and b.is_finite(), "数量必须为有效数字。")
    return getattr(operator, cond["op"])(a, b)


def staged_steps(graph, deps, number, offset=None):
    """Yield after each read so legacy nodes can execute between queries."""
    if graph.get("whole_order"):
        from .purchase_lines import purchase_steps
        try:
            yield from purchase_steps(graph, deps, number)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except (ArithmeticError, LookupError, TypeError, AttributeError):
            raise HTTPException(422, "请检查订单、商品对应和报价。原单明细不完整，未发送。") from None
        return
    ctx = {"input": {"number": number}}
    writes = []
    cond = graph.get("condition") or {}
    matches = None
    for op in graph["steps"]:
        if op["write"] and matches is None:
            # Do not build or validate payloads for a branch which will not run.
            matches = matches_condition(cond, ctx)
            if not matches:
                break
        with db() as conn:
            row = resolve(conn, op, graph["department"])
            require(
                deps.get(row["id"]) == row["revision"],
                "连接已经变化，请重新预演。",
                409,
            )
        try:
            fields = map_fields(op["inputs"], ctx)
            if offset is not None and op is graph["steps"][0]:
                fields.setdefault("query", {})[graph["offset_param"]] = offset
        except ValueError as e:
            raise HTTPException(422, op["name"] + " · " + str(e)) from None
        if op["write"]:
            writes.append(
                {
                    "node": op["id"],
                    "system": row["name"],
                    "operation": op["name"],
                    "fields": fields,
                }
            )
        else:
            try:
                ctx[op["id"]] = read_pages(row, op, fields, graph["department"])
            except ValueError as e:
                raise HTTPException(422, op["name"] + " · " + str(e)) from None
            with db() as conn:
                conn.execute(
                    "UPDATE http_targets SET tested_at=now() WHERE id=%s AND revision=%s",
                    (row["id"], row["revision"]),
                )
            yield op["id"], None
    if matches is None:
        matches = matches_condition(cond, ctx)
    result = dict(values=ctx, matches=matches, writes=writes if matches else [])
    if matches:
        from app.integrations.connectors.business_picker import purchase_names

        for write in writes:
            action = next(o for o in graph["steps"] if o["id"] == write["node"])
            with db() as conn:
                target_row = resolve(conn, action, graph["department"])
                require(deps.get(target_row["id"]) == target_row["revision"], "采购授权已变，请重新预演。", 409)
            names = purchase_names(target_row, action, write["fields"].get("body", {}))
            if names:
                write["names"] = names
    for attr in ("revision_from", "line_from", "offset_from"):
        if graph.get(attr):
            node, k = graph[attr].split(".", 1)
            value = ctx[node].get(k)
            require(
                type(value) in (int, str) and 0 < len(str(value)) <= 128,
                "版本、明细或增量标记缺失，请核查原单。",
            )
            result[attr] = str(value)
    if offset is not None:
        result["offset"] = offset
    yield None, json.loads(
        json.dumps(
            result,
            default=str,
            allow_nan=False,
        )
    )


def plan(conn, key, lock=False):
    row = conn.execute(
        "SELECT * FROM http_plans WHERE id=%s" + (" FOR UPDATE" if lock else ""), (key,)
    ).fetchone()
    require(row, "没有找到流程。", 404)
    return row


def live(conn, key, version, *, running=False):
    """Only an already accepted workflow can finish on an older operation version.
    A paused plan or a changed grant always stops further work.
    """
    row = conn.execute(
        """SELECT v.* FROM http_versions v JOIN http_plans p ON p.id=v.plan
        WHERE p.id=%s AND p.active IS NOT NULL AND v.revision=%s AND (%s OR p.active=v.revision)""",
        (key, version, running),
    ).fetchone()
    require(row, "生效版本已改变，请重新选择。", 409)
    spec = row["definition"]
    require(
        definition(conn, spec["graph"]) == spec["deps"], "授权变化，请重新发布。", 409
    )
    return spec


def submit(key, version, number, actor, event=None, offset=None, *, expected=None, route=None, running=False):
    with db() as conn:
        spec = live(conn, key, version, running=running)
        if event:
            old = conn.execute(
                "SELECT * FROM http_events WHERE plan=%s AND event_key=%s", (key, event)
            ).fetchone()
            if old:
                require(old["digest"] == digest(number), "事件号已绑定其他单据。", 409)
                return {"id": old["review"], "state": "duplicate"}
    preview = read_steps(spec["graph"], spec["deps"], number, offset)
    if preview.get("purchase"):
        from .purchase_lines import prior_allocation
        notice=prior_allocation(spec["graph"],preview)
        if notice:
            raise HTTPException(409,notice["message"])
    if expected is not None:
        require(digest(preview)==expected, "判断依据已变化，请重新发起。",409)
    fingerprint=digest(preview)
    if route:
        preview["routing"]=route
    ident = uuid4().hex
    state = "waiting" if preview["writes"] else "complete"
    with db() as conn:
        plan(conn, key, True)
        live(conn, key, version, running=running)
        if event and event.startswith("canvas/"):
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",(event,))
            winner=conn.execute("SELECT review,digest FROM http_events WHERE event_key=%s",(event,)).fetchone()
            if winner:
                require(winner["digest"]==digest(number),"原单已变化，请先核对。",409)
                return {"id":winner["review"],"state":"duplicate"}
        if event:
            prior = conn.execute(
                "SELECT * FROM http_events WHERE plan=%s AND event_key=%s", (key, event)
            ).fetchone()
            if prior:
                require(
                    prior["digest"] == digest(number), "事件号已绑定其他单据。", 409
                )
                return {"id": prior["review"], "state": "duplicate"}
        conn.execute(
            """INSERT INTO http_reviews(id,plan,revision,requester,payload,fingerprint,state)
         VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                ident,
                key,
                version,
                actor,
                seal(ident, json.dumps(preview)),
                fingerprint,
                state,
            ),
        )
        if spec["graph"].get("offset_from"):
            token = preview["offset_from"]
            source = digest(
                [
                    spec["graph"]["steps"][0]["binding_id"],
                    spec["graph"]["steps"][0]["path"],
                    spec["graph"]["offset_param"],
                    number,
                ]
            )
            if state == "complete":
                save_offset(conn, key, source, token)
            else:
                conn.execute(
                    "UPDATE http_reviews SET resume_data=%s WHERE id=%s",
                    (seal(ident, json.dumps([source, token])), ident),
                )
        if event:
            conn.execute(
                "INSERT INTO http_events VALUES (%s,%s,%s,%s)",
                (key, event, digest(number), ident),
            )
    return {"id": ident, "state": state, "preview": preview}


def save_offset(c, plan_id, source, value):
    c.execute(
        """INSERT INTO http_offsets(plan,source,checkpoint) VALUES(%s,%s,%s)
        ON CONFLICT(plan,source) DO UPDATE SET checkpoint=excluded.checkpoint,changed_at=now()""",
        (plan_id, source, seal(plan_id + source, value)),
    )


def pinned(c, r, inspect):
    spec = c.execute(
        "SELECT definition FROM http_versions WHERE plan=%s AND revision=%s",
        (r["plan"], r["revision"]),
    ).fetchone()["definition"]
    if not inspect:
        from .canvas_http import guard_review
        guard_review(c, r)
        require(plan(c, r["plan"])["active"] is not None,
                "业务已暂停。可查看和退回原单，不能继续发送。", 409)
        require(definition(c, spec["graph"]) == spec["deps"],
                "原版本的授权已变化，请退回后重新发起。", 409)
        return spec
    for op in spec["graph"]["steps"]:
        row = resolve(c, op, spec["graph"]["department"])
        require(
            row["revision"] == spec["deps"][row["id"]], "原授权变更，需人工查证。", 403
        )
    return spec


def split_receipt(parent, writes, node):
    """Reserve the whole allocation on the first receipt, even after interruption."""
    parts = [(sorted(w["source_lines"]), w["fields"]) for w in writes]
    fingerprint = digest(parts)
    if writes[0]["node"] == node:
        return parent, fingerprint
    source = next(w["source_lines"] for w in writes if w["node"] == node)
    return digest([parent, "allocation", sorted(source)]), fingerprint


def explicitly_absent(op, result):
    if not op.get("absent_field"):
        return False
    from app.integrations.connectors.http_mapping import lookup
    marker = lookup({"body": result}, op["absent_field"])
    return type(marker) in (str, int, bool) and str(marker) == op["absent_value"]


def deliver(review, op, fields, number, department, deps, inspect, retry_node=""):
    binding = op["binding_id"]

    fingerprint = digest(fields)
    with db() as conn:
        spec = pinned(conn, review, inspect)
        origin = target(conn, spec["graph"]["steps"][0]["binding_id"])["config"][
            "origin"
        ].lower()
        row = resolve(conn, op, department)
        original = json.loads(reveal(review["id"], review["payload"]))
        identity = [
            department,
            origin,
            row["config"]["origin"].lower(),
            op["method"],
            op["path"],
            number,
        ]
        from .purchase_lines import DOLI_CREATE, ODOO_CREATE
        is_purchase = op["path"] in {DOLI_CREATE, ODOO_CREATE}
        whole = original.get("purchase")
        aliases = set()
        if is_purchase:
            if whole and whole["from_odoo"]:
                aliases = {digest(identity[:-1]+[str(x["line"])]) for x in whole["lines"]}
                identity[-1] = ["order", whole["order"]]
            elif str(number).isascii() and str(number).isdigit() and len(str(number)) <= 20:
                identity[-1] = str(int(number))
        else:
            for attr in ("revision_from", "line_from"):
                if attr in original:
                    identity.append([attr, original[attr]])
        key = digest(identity)
        if is_purchase and whole and len(original["writes"])>1:
            parent = key
            key, fingerprint = split_receipt(parent,original["writes"],op["id"])
            if key != parent:
                # Never let a changed allocation send the remaining groups of an old order.
                require(conn.execute(
                    "SELECT 1 FROM http_step_receipts WHERE business_key=%s AND state='confirmed' AND fingerprint=%s",
                    (parent,fingerprint)).fetchone(),"前一张采购单未核实或拆分已变，请先对账。",409)
                aliases.clear()
        if is_purchase and not inspect:
            aliases.add(key)
            for alias in sorted(aliases):
                conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (alias,))
            conflict = conn.execute(
                """SELECT 1 FROM http_purchase_claims WHERE source_key=ANY(%s) AND business_key<>%s
                   UNION ALL SELECT 1 FROM http_step_receipts WHERE business_key=ANY(%s) AND business_key<>%s
                   LIMIT 1""",(list(aliases),key,list(aliases),key)).fetchone()
            require(not conflict,"同一原单已有整单或明细采购记录，请核对回执和差额。",409)
        require(row["revision"] == deps[binding], "目标已变化。", 409)
        if not inspect:
            new = conn.execute(
                """INSERT INTO http_step_receipts(business_key,review,node,state,fingerprint)
                VALUES(%s,%s,%s,'sending',%s) ON CONFLICT DO NOTHING RETURNING business_key""",
                (key, review["id"], op["id"], fingerprint),
            ).fetchone()
        receipt = conn.execute(
            "SELECT * FROM http_step_receipts WHERE business_key=%s", (key,)
        ).fetchone()
        require(
            receipt and receipt["fingerprint"] == fingerprint,
            "该单据已有其他内容或尚未发送，请核对原单。",
            409,
        )
        if is_purchase and not inspect:
            for alias in sorted(aliases):
                conn.execute(
                    "INSERT INTO http_purchase_claims(source_key,business_key) VALUES(%s,%s) ON CONFLICT DO NOTHING",
                    (alias,key))
        if receipt["state"] == "confirmed":
            return json.loads(reveal(key, receipt["result"]))
        require(inspect or new, "上次发送的结果待核实，请先查证。", 409)
    if inspect:
        require(
            op.get("verify_path") and op.get("idempotency_header"),
            "对方没有提供查证能力，请人工核对。",
            409,
        )
    else:
        result = request(row, op, fields, key)
    if op.get("verify_path"):
        result = request(row, op, {}, key, verify=True)
        if explicitly_absent(op, result):
            require(inspect, "对方尚未登记，请先查证，不能直接重发。", 409)
            require(
                receipt["review"] == review["id"] and receipt["attempts"] == 1,
                "请从首次发送的记录查证，已补发的单据需人工核对。",
                409,
            )
            with db() as c:
                pinned(c, review, False)
            if retry_node != op["id"]:
                return None
            current = read_steps(
                spec["graph"], deps, number, original.get("offset")
            )
            require(
                digest(current) == review["fingerprint"],
                "原单已变化，不可补发。",
                409,
            )
            with db() as c:
                pinned(c, review, False)
                fresh = resolve(c, op, department)
                require(
                    c.execute(
                        """UPDATE http_step_receipts SET attempts=attempts+1,changed_at=now()
                     WHERE business_key=%s AND review=%s AND state='sending' AND attempts=1 RETURNING attempts""",
                        (key, review["id"]),
                    ).fetchone(),
                    "已补发一次，请人工核对。",
                    409,
                )
            request(fresh, op, fields, key)
            result = request(fresh, op, {}, key, verify=True)
            require(not explicitly_absent(op, result),
                    "已补发一次，对方仍未登记。请人工核对，不能再次补发。", 409)
    output = extract_fields(op["outputs"], result)
    require(
        output and all(v is not None for v in output.values()),
        "回执缺少业务编号，请人工核实。",
        409,
    )
    with db() as conn:
        conn.execute(
            """UPDATE http_step_receipts SET result=%s,state='confirmed',changed_at=now()
            WHERE business_key=%s""",
            (seal(key, json.dumps(output, default=str)), key),
        )
    return output


def receipt_link(origin, path, receipt):
    """Build links only from the approved path and a single opaque record number."""
    if not path or path.count("{id}") != 1 or not receipt:
        return None
    value = str(next(iter(receipt.values())))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", value):
        return None
    route = path.replace("{id}", value)
    if "{" in route or "}" in route:
        return None
    try:
        validate_operation(dict(method="GET", path=route))
    except TransportError:
        return None
    return origin + route


def verified_links(c, definition, receipts):
    links = {}
    graph = definition["graph"]
    for op in graph["steps"]:
        if not op.get("record_path") or not op["write"] or op["id"] not in receipts:
            continue
        try:
            target_row = resolve(c, op, graph["department"])
        except HTTPException:
            continue
        if definition["deps"].get(op["binding_id"]) != target_row["revision"]:
            continue
        url = receipt_link(target_row["config"]["origin"], op["record_path"], receipts[op["id"]])
        if url:
            links[op["id"]] = url
    return links


def review(c, key):
    r = c.execute(
        "SELECT * FROM http_reviews WHERE id=%s FOR UPDATE", (key,)
    ).fetchone()
    require(r, "没有找到记录。", 404)
    return r


def decide(key, action, actor, reason, retry_node=""):
    inspect = action in ("inspect", "retry")
    if action == "retry":
        require(retry_node, "请选择已查证未登记的操作。")
    with db() as c:
        r = review(c, key)
        require(
            r["state"] in (("unknown", "sending") if inspect else ("waiting",)),
            "该记录已处理，请刷新。",
            409,
        )
        require(action == "inspect" or r["requester"] != actor, "请另一位管理员复核。", 403)
        require(
            not r["lease_until"] or r["lease_until"] < datetime.now(timezone.utc),
            "另一位管理员正在处理，请稍后再查。",
            409,
        )
        if action == "return":
            assigned = json.loads(reveal(key, r["payload"])).get("routing", {}).get("reviewer")
            if assigned:
                from app.common import auth
                from app.agents.contracts import Principal
                person = auth.get_user(assigned)
                require(person and Principal.from_user(person).user_id == str(actor),
                        "请由这张单的指定复核人退回。", 403)
            require(reason.strip(), "请填写退回原因。")
            c.execute(
                "UPDATE http_reviews SET reviewer=%s,reason=%s,state='returned',changed_at=now() WHERE id=%s",
                (actor, reason, key),
            )
            from .canvas_http import sync
            sync(c,key,"returned")
            return {"state": "returned"}
        if action in ("confirm","retry"):
            from .canvas_http import guard_review
            guard_review(c,r,actor)
        spec = pinned(c, r, inspect)
        c.execute(
            "UPDATE http_reviews SET lease_until=now()+interval '5 minutes' WHERE id=%s",
            (key,),
        )
        old = json.loads(reveal(key, r["payload"]))
        if not inspect:
            c.execute(
                "UPDATE http_reviews SET reviewer=%s,state='sending',changed_at=now() WHERE id=%s",
                (actor, key),
            )
    number = old["values"]["input"]["number"]
    state = "unknown" if inspect else "changed"
    try:
        if not inspect:
            current = read_steps(spec["graph"], spec["deps"], number, old.get("offset"))
            if digest(current) != r["fingerprint"]:
                state = "changed"
                raise HTTPException(409, "原单已变化，本次未发送，请重新发起。")
        state = "unknown"
        results = {}
        for w in old["writes"]:
            op = next(o for o in spec["graph"]["steps"] if o["id"] == w["node"])
            # An unsent step after a lost receipt is a separate decision.
            if inspect:
                with db() as c:
                    existing = c.execute(
                        "SELECT 1 FROM http_step_receipts WHERE review=%s AND node=%s",
                        (key, op["id"]),
                    ).fetchone()
                if not existing and results:
                    state = "waiting"
                    return {"state": "waiting"}
            results[w["node"]] = deliver(
                r,
                op,
                w["fields"],
                number,
                spec["graph"]["department"],
                spec["deps"],
                inspect,
                retry_node if action == "retry" else "",
            )
            if results[w["node"]] is None:
                return {"state": "unknown", "retry_node": w["node"]}
            # A later receiver can time out. Preserve reused receipts too, since
            # their original row belongs to the first review of the order.
            if w is not old["writes"][-1]:
                with db() as c:
                    c.execute(
                        "UPDATE http_reviews SET payload=%s WHERE id=%s",
                        (seal(key, json.dumps({**old, "receipts": results})), key),
                    )
        old["receipts"] = results
        with db() as c:
            c.execute(
                "UPDATE http_reviews SET payload=%s WHERE id=%s",
                (seal(key, json.dumps(old)), key),
            )
            if r["resume_data"] and plan(c, r["plan"], True)["active"] == r["revision"]:
                source, value = json.loads(reveal(key, r["resume_data"]))
                save_offset(c, r["plan"], source, value)
        state = "confirmed"
    finally:
        with db() as c:
            c.execute(
                "UPDATE http_reviews SET state=%s,lease_until=NULL,changed_at=now() WHERE id=%s AND state!='confirmed'",
                (state, key),
            )
            from .canvas_http import sync
            sync(c,key,state)
    return {"state": state}


def tick():
    with db() as c:
        row = c.execute(
            "SELECT * FROM http_plans WHERE next_run<=now() AND active IS NOT NULL ORDER BY next_run LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if not row:
            return
        try:
            g = live(c, row["id"], row["active"])["graph"]
        except HTTPException as error:
            if error.status_code not in (403, 409, 422):
                raise
            c.execute(
                "UPDATE http_plans SET next_run=NULL,active=NULL WHERE id=%s",
                (row["id"],),
            )
            return
        c.execute(
            "UPDATE http_plans SET next_run=now()+%s*interval '1 minute' WHERE id=%s",
            (g["interval"], row["id"]),
        )
        offset = None
        if g.get("offset_from"):
            if c.execute(
                "SELECT 1 FROM http_reviews WHERE plan=%s AND state IN ('waiting','sending','unknown') LIMIT 1",
                (row["id"],),
            ).fetchone():
                return
            source = digest(
                [
                    g["steps"][0]["binding_id"],
                    g["steps"][0]["path"],
                    g["offset_param"],
                    g["scheduled_number"],
                ]
            )
            saved = c.execute(
                "SELECT checkpoint FROM http_offsets WHERE plan=%s AND source=%s",
                (row["id"], source),
            ).fetchone()
            offset = reveal(row["id"] + source, saved["checkpoint"]) if saved else None
        if g["trigger"] == "workflow":
            v = workflow(c, g)
            j = c.execute(
                """SELECT j.id,j.object_no FROM integration_jobs j
              JOIN http_versions h ON h.plan=%s AND h.revision=%s
              WHERE j.workflow=%s AND j.version=%s AND j.state='done' AND j.object_no<>'' AND j.changed_at>=h.created_at
              AND NOT EXISTS(SELECT 1 FROM http_events e WHERE e.plan=h.plan AND e.event_key='workflow/'||j.id)
              ORDER BY j.changed_at,j.id LIMIT 1""",
                (row["id"], row["active"], v["id"], v["version"]),
            ).fetchone()
            c.execute(
                "UPDATE http_plans SET next_run=now()+interval '10 seconds' WHERE id=%s",
                (row["id"],),
            )
    if g["trigger"] == "workflow" and j:
        submit(
            row["id"], row["active"], j["object_no"], "workflow", "workflow/" + j["id"]
        )
    if g["trigger"] == "timer":
        submit(
            row["id"],
            row["active"],
            g["scheduled_number"],
            "scheduler",
            "timer/" + row["next_run"].isoformat(),
            offset,
        )
