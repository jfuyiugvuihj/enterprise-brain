"""Department-scoped setup and review read models. Never return stored payloads in lists."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.integrations.workflows.http_pipeline import require
from app.common.departments import canonical_department

LABELS = {
    "waiting": "等待复核",
    "returned": "已退回",
    "unknown": "待核实",
    "sending": "发送中",
    "confirmed": "已确认",
    "complete": "已查询",
    "changed": "原单已变化",
}


def departments(actor):
    names = {d for d in [actor.department, *actor.department_ids] if d}
    return sorted(
        names | {canonical_department(d) for d in names if canonical_department(d)}
    )


def scoped(actor, department):
    require(department in departments(actor), "请使用有该部门授权的账号。", 403)


def draft_access(actor, row, *, publisher=False):
    if row["draft"].get("department"):
        scoped(actor, row["draft"]["department"])
    if row["owner_id"] != actor.user_id:
        require(publisher and row["draft"].get("department") and row.get("trial"),
                "这份草稿尚未提交给发布管理员。", 403)


def review_access(c, actor, key, reviewer):
    row = c.execute(
        """SELECT r.requester, v.definition->'graph'->>'department' AS department
        FROM http_reviews r JOIN http_versions v ON v.plan=r.plan AND v.revision=r.revision
        WHERE r.id=%s""",
        (key,),
    ).fetchone()
    require(
        row and (reviewer or row["requester"] == actor.user_id),
        "没有找到可查看的记录。",
        404,
    )
    scoped(actor, row["department"])


def review_page(
    c, actor, reviewer, query="", state="", cursor="", limit=20, start=None, end=None, timezone="UTC"
):
    clauses = ["v.definition->'graph'->>'department'=ANY(%s)", "(%s OR r.requester=%s)"]
    params = [departments(actor), reviewer, actor.user_id]
    try:
        zone = ZoneInfo(timezone)
        first = date.fromisoformat(start) if start else None
        last = date.fromisoformat(end) if end else None
        if first and last:
            require(first <= last, "开始日期不能晚于结束日期。")
        if first:
            clauses.append("r.created_at >= %s")
            params.append(datetime.combine(first, datetime.min.time(), zone))
        if last:
            clauses.append("r.created_at < %s")
            params.append(datetime.combine(last + timedelta(days=1), datetime.min.time(), zone))
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        require(False, "请检查查单日期和所在时区。")
    if state:
        clauses.append("r.state=%s")
        params.append(state)
    if query.strip():
        clauses.append("""(strpos(lower(v.definition->'graph'->>'name'), lower(%s))>0
          OR r.id=%s OR r.state=ANY(%s) OR strpos(to_char(r.created_at AT TIME ZONE %s,'YYYY-MM-DD'),%s)>0)""")
        term = query.strip()
        params.extend([term, term, [k for k, v in LABELS.items() if term in v], zone.key, term])
    if cursor:
        stamp, key = cursor.split("|", 1)
        clauses.append("(r.changed_at,r.id)<(%s,%s)")
        params.extend([datetime.fromisoformat(stamp), key])
    require(1 <= limit <= 50, "每页最多显示 50 条记录。")
    rows = c.execute(
        """SELECT r.id,r.plan,r.revision,r.requester,r.state,r.reviewer,
        r.created_at,r.changed_at,v.definition->'graph'->>'name' AS name
        FROM http_reviews r JOIN http_versions v ON v.plan=r.plan AND v.revision=r.revision
        WHERE """
        + " AND ".join(clauses)
        + " ORDER BY r.changed_at DESC,r.id DESC LIMIT %s",
        (*params, limit + 1),
    ).fetchall()
    for row in rows:
        row["label"] = LABELS.get(row["state"], "查看进度")
    token = ""
    if len(rows) > limit:
        last = rows[limit - 1]
        token = last["changed_at"].isoformat() + "|" + last["id"]
    return dict(items=rows[:limit], next_cursor=token)


_PURCHASE_DEFAULTS = {
    "body.socid", "body.lines[0].subprice", "body.lines[0].tva_tx",
    "body.vals_list[0].partner_id", "body.vals_list[0].order_line[0][2].price_unit",
}


def _covers(step, grant, purchasing):
    if any(grant.get(k) != step.get(k) for k in ("path", "method", "write")):
        return False
    for key in ("record_path", "verify_path", "absent_field", "absent_value"):
        if (step.get(key) or "") != (grant.get(key) or ""):
            return False
    levels = grant.get("levels", {})
    names, fixed = set(), {}
    for field in step["inputs"] + step["outputs"]:
        name = field.get("to") or field.get("from")
        if not name or field.get("level", 1) != levels.get(name, 1):
            return False
        names.add(name)
        if field.get("op") == "fixed":
            fixed[name] = field.get("options", {}).get("value")
    names.update(step[k] for k in ("absent_field", "success_path") if step.get(k))
    if step.get("cursor_field"):
        names.update((step["cursor_field"], "query." + step.get("cursor_param", "")))
    values = grant.get("constants", {})
    if fixed.keys() != values.keys() or not names.issubset(grant.get("fields", [])):
        return False
    return all(values[k] == v or (purchasing and k in _PURCHASE_DEFAULTS) for k, v in fixed.items())


def matches_target(graph, target):
    """Suggest only a connection the requester can select for a complete group."""
    from .purchase_lines import DOLI_READ, ODOO_READ

    config = target["config"]
    if graph.get("whole_order") and config.get("purchase_limit", 1) < 2:
        return False
    if not graph.get("whole_order") and config.get("quote_codes"):
        return False
    steps = [s for s in graph["steps"] if not (s["write"] and s["id"] in {
        "supplier_1", "supplier_2", "supplier_3", "supplier_4"
    })]
    ids = [step["id"] for step in steps]
    grouped = (ids in (["order", "stock", "sku", "purchase"], ["order", "stock", "purchase"])
               and steps[0]["path"] in (ODOO_READ, DOLI_READ))
    groups = [steps[:2], steps[2:]] if grouped else [[s] for s in graph["steps"]]
    permissions = config.get("permissions", [])
    return any(all(any(_covers(s, rule, grouped and s["id"] == "purchase")
                       for rule in permissions) for s in group) for group in groups)


def requests(c, actor, handler):
    from fastapi import HTTPException
    from app.integrations.flows import authorize
    rows = c.execute(
        """SELECT a.id,a.plan,a.department,a.missing,a.requester,a.state,a.changed_at,
        a.revision, a.target_id, p.draft->>'name' AS name, p.revision<>a.revision AS outdated,
        CASE WHEN p.revision=a.revision THEN p.draft->'import_gaps' END AS import_gaps,
        t.name AS software,t.app_id,t.expires_at, t.state='active' AND t.expires_at>now() AS available,
        (SELECT count(*) FROM jsonb_array_elements(p.draft->'steps') op
         WHERE op->>'write'='true') AS writes,
        jsonb_array_length(p.draft->'steps') AS operations
        FROM http_setup_requests a JOIN http_plans p ON a.plan=p.id
        LEFT JOIN http_targets t ON t.id=a.target_id AND t.department=a.department
        WHERE a.department=ANY(%s) AND (a.requester=%s OR (%s AND a.state='pending'))
        AND (coalesce(p.draft->>'department','')='' OR p.draft->>'department'=a.department)
        ORDER BY a.changed_at DESC,a.id DESC""",
        (departments(actor), actor.user_id, handler),
    ).fetchall()

    for row in rows:
        app_id = row.pop("app_id")
        if row["state"] == "resolved" and row["available"]:
            try:
                authorize(app_id, "http", row["department"])
            except HTTPException:
                row["available"] = False
        if not row["available"]:
            row["target_id"] = row["software"] = None
        if row["outdated"]:
            row["writes"] = row["operations"] = None
    return rows
