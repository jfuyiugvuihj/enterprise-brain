"""Local self-service HTTP designer. No stored credential is returned."""

import json
import os
import re
import time
from app.integrations.connections import http_certificates as certs
from app.integrations.workflows import setup
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from app.api.v1.connections import SafeInputs, admin, audited
from app.api.v1.integration_events import _body, _parse
from app.common.open_platform import verify_open_request
from app.integrations.connectors.http_import import parse_spec
from app.integrations.connectors.http_transport import (
    TransportError,
    validate_operation,
    validate_origin,
)
from app.integrations.workflows import http_pipeline as p
from app.integrations.workflows.http_pipeline import db, require


class Safe(SafeInputs):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def safe(request):
            try:
                require(enabled(), "尚未启用自助接入。", 404)
                return await handle(request)
            except TransportError as e:
                raise HTTPException(e.status, str(e)) from None
            except (
                ValueError,
                KeyError,
                TypeError,
                ArithmeticError,
                AttributeError,
                RecursionError,
            ):
                raise HTTPException(422, "请检查必填字段、格式和数量单位。") from None

        return safe


def enabled():
    return all(
        os.getenv("EB_" + k + "_ENABLED") == "1"
        for k in ("HTTP_SELF_SERVICE", "WORKFLOWS", "CONNECTIONS")
    )


router = APIRouter(prefix="/apps/http", route_class=Safe)
Admin = Depends(admin)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def roles(actor):
    result = []
    for name in ("configure", "approve", "review", "publish", "run"):
        allowed = os.getenv("EB_HTTP_" + name.upper() + "_USERS", "").strip()
        if not allowed or actor.username in {x.strip() for x in allowed.split(",")}:
            result.append(name)
    return result


def permit(actor, role):
    require(role in roles(actor), "当前账号没有这项权限，请交给对应管理员处理。", 403)


class Permission(Model):
    constants: dict[str, str] = {}
    clearance: int = Field(default=1, ge=1, le=3)
    levels: dict[str, int] = {}
    record_path: str = ""
    absent_field: str = ""
    absent_value: str = ""
    method: Literal["GET", "POST", "PUT", "PATCH"]
    path: str
    write: bool
    verify_path: str = ""
    fields: list[str] = Field(max_length=120)


class Target(Model):
    quote_codes: list[str] = Field(default_factory=list, max_length=100)
    quote_from: str = Field(default="", max_length=10)
    quote_currency: Literal["CNY", "USD", "EUR"] = "CNY"
    quote_contract: str = Field(default="", max_length=64)
    stock_warehouse: str = Field(default="", max_length=48)
    odoo_company: int | None = Field(default=None, ge=1, le=2147483647)
    odoo_receipt_type: int | None = Field(default=None, ge=1, le=2147483647)
    odoo_currency: int | None = Field(default=None, ge=1, le=2147483647)
    purchase_limit: int = Field(default=1, ge=1, le=20)
    quote_until: str = Field(default="", max_length=10)
    directories: list[
        Literal[
            "odoo_order", "odoo_supplier", "odoo_product", "doli_order", "doli_supplier"
        ]
    ] = Field(default_factory=list, max_length=5)
    name: str = Field(min_length=1, max_length=60)
    department: str = Field(min_length=1, max_length=64)
    app_id: str
    origin: str
    ca: str = ""
    cert: str = ""
    key_file: str = ""
    auth: Literal["bearer", "basic", "api_key", "oauth2", "mtls"] = "bearer"
    header: str = "X-API-Key"
    client_id: str = ""
    token_path: str = ""
    credential: SecretStr
    permissions: list[Permission] = Field(min_length=1, max_length=24)


class Action(Model):
    revision: int
    cert: str = ""
    credential: SecretStr | None = None


class Step(Model):
    source_plan: str = Field(default="", pattern="^(?:[a-f0-9]{32})?$")
    source_revision: int = Field(default=0, ge=0)
    source_operation: str = Field(default="", max_length=40)
    id: str
    name: str = Field(max_length=80)
    binding_id: str = ""
    method: Literal["GET", "POST", "PUT", "PATCH"]
    path: str = Field(max_length=256)
    write: bool = False
    format: Literal["json", "form"] = "json"
    inputs: list[dict] = Field(max_length=60)
    outputs: list[dict] = Field(max_length=60)
    success_path: str = ""
    success_value: str = ""
    verify_path: str = ""
    idempotency_header: str = ""
    record_path: str = ""
    absent_field: str = ""
    absent_value: str = ""
    cursor_field: str = Field(default="", max_length=120)
    cursor_param: str = Field(default="", max_length=60)


class Supply(Model):
    warehouse: str = Field(default="", max_length=48)
    order: str = Field(max_length=100)
    code: str = Field(max_length=80)
    transit: int | None = Field(default=None, ge=0, le=1000000000)
    pending: int | None = Field(default=None, ge=0, le=1000000000)
    confirmed: bool = False


class Graph(Model):
    # Only positions in the local document can be shared with the helper.
    import_gaps: list[int] = Field(default_factory=list, max_length=60)
    progress: Literal["systems", "products", "order", "authorization", "preview"] = "systems"
    template_key: str = Field(default="", pattern=r"^(?:[a-z0-9_-]{1,48})?$")
    template_version: int = Field(default=0, ge=0, le=9999)
    remaining_clear: bool = False
    whole_order: bool = False
    stock_includes_transit: bool | None = None
    stock_includes_received: bool | None = None
    supplies: list[Supply] = Field(default_factory=list, max_length=20)
    name: str = Field(min_length=1, max_length=80)
    department: str = Field(max_length=64)
    steps: list[Step] = Field(min_length=1, max_length=12)
    condition: dict = {}
    workflow_id: str = ""
    revision_from: str = ""
    line_from: str = ""
    offset_from: str = ""
    offset_param: str = ""
    trigger: Literal["manual", "event", "timer", "workflow"] = "manual"
    interval: int = Field(default=60, ge=5, le=1440)
    scheduled_number: str = Field(default="", max_length=100)


class Draft(Model):
    graph: Graph
    revision: int = 0
    id: str = ""


class Run(Model):
    revision: int
    number: str = Field(min_length=1, max_length=100)


class Event(Run):
    plan: str
    event_id: str = Field(min_length=1, max_length=120)


class Publish(Model):
    revision: int
    confirmed: list[str]


class Source(Model):
    text: str = Field(max_length=262144)


@router.post("/import")
def read_spec(data: Source, actor=Admin):
    try:
        return parse_spec(data.text)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@router.post("/import-report")
def import_report(data: Source, actor=Admin):
    permit(actor, "configure")
    try:
        return parse_spec(data.text, report=True)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@router.get("/template-runs")
def template_runs(actor=Admin):
    """Expose current authorized successes and unresolved receipts visible to this actor."""
    if "run" not in roles(actor):
        return []
    with db() as c:
        rows=c.execute("""
            SELECT p.id, p.active,
                   MAX(r.changed_at) FILTER (WHERE r.state IN ('confirmed','complete')) AS checked,
                   (array_agg(r.id ORDER BY r.changed_at DESC,r.id DESC)
                       FILTER (WHERE r.state='unknown'))[1] AS pending
              FROM http_plans p JOIN http_versions v ON v.plan=p.id AND v.revision=p.active
              JOIN http_reviews r ON r.plan=p.id AND r.revision=p.active
             WHERE v.definition->'graph'->>'department'=ANY(%s)
               AND v.definition->'graph'->>'trigger'='manual'
               AND (%s OR r.requester=%s)
               AND (r.state IN ('confirmed','unknown') OR (r.state='complete'
                    AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(v.definition->'graph'->'steps') s
                                    WHERE (s->>'write')::boolean)))
             GROUP BY p.id, p.active ORDER BY bool_or(r.state='unknown') DESC, MAX(r.changed_at) DESC LIMIT 40""",
            (setup.departments(actor),"review" in roles(actor),actor.user_id)).fetchall()
        result=[]
        for row in rows:
            try:
                p.live(c,row["id"],row["active"])
            except HTTPException:
                continue
            result.append(row)
        return result


@router.get("/availability")
def template_availability(actor=Admin):
    from app.integrations.workflows.purchase_lines import DOLI_CREATE, DOLI_READ, ODOO_CREATE, ODOO_READ

    with db() as c:
        rows = c.execute(
            """SELECT app_id, department, config->'permissions' AS permissions
               FROM http_targets WHERE department=ANY(%s) AND state='active' AND expires_at>now()""",
            (setup.departments(actor),),
        ).fetchall()
    by_department = {}
    stock = False
    for row in rows:
        try:
            p.authorize(row["app_id"], "http", row["department"])
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
            continue
        paths = {(r["path"], r["method"], r["write"]) for r in row["permissions"]}
        stock |= ("/api/stock/{number}", "GET", False) in paths
        grants = by_department.setdefault(row["department"], set())
        if {(ODOO_READ, "POST", False), ("/json/2/product.product/read", "POST", False)} <= paths:
            grants.add("odoo-sales")
        if {(DOLI_READ, "GET", False), ("/api/index.php/products/{id}", "GET", False)} <= paths:
            grants.add("doli-sales")
        if {(DOLI_CREATE, "POST", True), ("/api/index.php/products/ref/{ref}", "GET", False)} <= paths:
            grants.add("doli-buy")
        if (ODOO_CREATE, "POST", True) in paths:
            grants.add("odoo-buy")
    purchase = any({"odoo-sales", "doli-buy"} <= g or {"doli-sales", "odoo-buy"} <= g
                   for g in by_department.values())
    return {"采购": "granted" if purchase else "missing", "库存": "granted" if stock else "missing"}


@router.get("/overview")
def overview(actor=Admin):
    with db() as c:
        deps = setup.departments(actor)
        drafts = (
            c.execute(
                """SELECT id,draft->>'name' AS name,revision FROM http_plans
            WHERE owner_id=%s AND (draft->>'department'='' OR draft->>'department'=ANY(%s))
            AND (active IS NULL OR revision>active+1) ORDER BY changed_at DESC LIMIT 3""",
                (actor.user_id, deps),
            ).fetchall()
            if "configure" in roles(actor)
            else []
        )
        connected = c.execute(
            """SELECT count(*) AS n FROM http_targets WHERE department=ANY(%s)
          AND state='active' AND expires_at>now()""",
            (deps,),
        ).fetchone()["n"]
        return dict(
            me=actor.user_id,
            connected=connected if roles(actor) else 0,
            drafts=drafts,
            recent=setup.review_page(c, actor, "review" in roles(actor), limit=3)[
                "items"
            ],
            help=setup.requests(c, actor, "configure" in roles(actor)),
        )


class SetupRequest(Model):
    draft_id: str
    revision: int
    department: str
    missing: Literal["connection", "account", "mapping"]


@router.post("/setup-requests")
def ask_help(data: SetupRequest, actor=Admin):
    permit(actor, "configure")
    setup.scoped(actor, data.department)
    with db() as c:
        plan = p.plan(c, data.draft_id, True)
        require(plan["owner_id"] == actor.user_id, "请由草稿创建人发起协助。", 403)
        require(
            plan["revision"] == data.revision
            and plan["draft"]["department"] in ("", data.department),
            "草稿或部门已变化，请重新打开。",
            409,
        )
        # A help request must not double as a handoff of the private draft.
        c.execute("UPDATE http_plans SET trial=NULL WHERE id=%s", (data.draft_id,))
        return c.execute(
            """INSERT INTO http_setup_requests(id,plan,revision,department,requester,missing)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (plan,revision,department,missing)
            WHERE state='pending' DO UPDATE SET changed_at=http_setup_requests.changed_at
            RETURNING id,state""",
            (
                uuid4().hex,
                data.draft_id,
                data.revision,
                data.department,
                actor.user_id,
                data.missing,
            ),
        ).fetchone()


@router.get("/setup-requests/{key}")
def request_status(key: str, actor=Admin):
    with db() as c:
        for row in setup.requests(c, actor, "configure" in roles(actor)):
            if row["id"] == key:
                return row
    raise HTTPException(404, "没有找到这项申请。")


@router.get("/setup-requests/{key}/choices")
def request_choices(key: str, actor=Admin):
    permit(actor, "configure")
    with db() as c:
        row = c.execute(
            """SELECT a.department,p.draft FROM http_setup_requests a JOIN http_plans p ON a.plan=p.id
               WHERE a.id=%s AND a.state='pending' AND a.requester<>%s AND a.revision=p.revision
                 AND a.department=ANY(%s) AND p.draft->>'department' IN ('',a.department)""",
            (key, actor.user_id, setup.departments(actor)),
        ).fetchone()
        require(row, "申请已变化，请重新查看办理清单。", 409)
        available = []
        for target in c.execute(
            """SELECT id,name,config,app_id,department,expires_at FROM http_targets
               WHERE department=%s AND state='active' AND expires_at>now() ORDER BY name,id""",
            (row["department"],),
        ).fetchall():
            if not setup.matches_target(row["draft"], target):
                continue
            try:
                p.authorize(target["app_id"], "http", target["department"])
            except HTTPException as exc:
                if exc.status_code != 403:
                    raise
                continue
            available.append({k:target[k] for k in ("id","name","department","expires_at")})
        return available


class Resolution(Model):
    target_id: str = ""


@router.post("/setup-requests/{key}/{action}")
def handle_help(
    key: str,
    action: Literal["resolve", "cancel", "return"],
    data: Resolution,
    actor=Admin,
):
    permit(actor, "configure")
    with db() as c:
        row = c.execute(
            "SELECT * FROM http_setup_requests WHERE id=%s FOR UPDATE", (key,)
        ).fetchone()
        require(row and row["state"] == "pending", "申请已处理，请查看最新状态。", 409)
        setup.scoped(actor, row["department"])
        require(
            (action == "cancel") == (row["requester"] == actor.user_id),
            "请交给对应人员处理。",
            403,
        )
        if action == "resolve":
            current = p.plan(c, row["plan"], True)
            require(
                current["revision"] == row["revision"],
                "草稿已修改，请退回重新申请。",
                409,
            )
            target = p.target(c, data.target_id, True)
            require(
                target["department"] == row["department"]
                and target["state"] == "active"
                and target["expires_at"] > p.datetime.now(p.timezone.utc),
                "请选择本部门仍有效的授权。",
                403,
            )
            p.authorize(target["app_id"], "http", row["department"])
            require(current["draft"]["department"] in ("",row["department"])
                    and setup.matches_target(current["draft"], target),
                    "这份授权不能办理申请中的操作，请核对软件和字段。", 403)
        state = {"cancel": "cancelled", "return": "returned", "resolve": "resolved"}[
            action
        ]
        c.execute(
            """UPDATE http_setup_requests SET state=%s,handled_by=%s,target_id=%s,changed_at=now()
          WHERE id=%s""",
            (
                state,
                actor.user_id,
                data.target_id if action == "resolve" else None,
                key,
            ),
        )
    return audited(actor, action, key, dict(id=key, state=state))


class Lookup(Model):
    binding_id: str
    operation: str
    query: str = Field(default="", max_length=80)
    cursor: int = Field(default=0, ge=0, le=1000)


@router.post("/lookup")
def lookup(data: Lookup, actor=Admin):
    from app.integrations.connectors.business_picker import query

    require(
        set(roles(actor)) & {"configure", "run", "publish"},
        "请由业务办理人员选单。",
        403,
    )
    return query(actor, data.binding_id, data.operation, data.query, data.cursor)


class ReviewSearch(Model):
    q: str = Field(default="", max_length=100)
    state: str = ""
    cursor: str = ""
    start: str = ""
    end: str = ""
    timezone: str = Field(default="UTC", min_length=1, max_length=80)


@router.post("/reviews/search")
def search_reviews(data: ReviewSearch, actor=Admin):
    with db() as c:
        return setup.review_page(
            c,
            actor,
            "review" in roles(actor),
            data.q,
            data.state,
            data.cursor,
            20,
            data.start,
            data.end,
            data.timezone,
        )


@router.get("/reviews")
def reviews(
    q: str = "",
    state: str = "",
    cursor: str = "",
    limit: int = 20,
    start: str = "",
    end: str = "",
    actor=Admin,
):
    with db() as c:
        return setup.review_page(
            c, actor, "review" in roles(actor), q, state, cursor, limit, start, end
        )


@router.get("")
def home(actor=Admin):
    if not roles(actor):
        with db() as c:
            return dict(me=actor.user_id, departments=[], certificates=[], client_certificates=[],
                        roles=[], canvas=[], upstream=[], targets=[], plans=[],
                        reviews=setup.review_page(c, actor, False)["items"])
    deps = setup.departments(actor)
    trust, clients = certs.choices() if deps and "configure" in roles(actor) else ([], [])
    with db() as c:
        return dict(
            me=actor.user_id,
            departments=deps,
            certificates=trust,
            client_certificates=clients,
            roles=roles(actor),
            canvas=c.execute(
                """SELECT p.id,p.active AS revision,v.definition->'graph' AS graph
                FROM http_plans p JOIN http_versions v ON v.plan=p.id AND v.revision=p.active
                WHERE v.definition->'graph'->>'trigger'='manual' AND v.definition->'graph'->>'department'=ANY(%s) ORDER BY p.changed_at DESC""",
                (deps,),
            ).fetchall(),
            upstream=c.execute(
                """SELECT g.id,v.graph->>'name' AS name,v.dependencies->>'department' AS department,v.dependencies->>'kind' AS kind
              FROM integration_graphs g JOIN integration_graph_versions v ON g.id=v.id AND g.active=v.version
              WHERE v.dependencies->>'kind' IN ('ticket','expense') AND NOT (v.dependencies ? 'notify') AND NOT (v.dependencies ? 'canvas') AND v.dependencies->>'department'=ANY(%s)""",
                (deps,),
            ).fetchall(),
            targets=c.execute(
                """SELECT id,name,department,app_id,config - 'key_file' - 'certificate_id' AS config,owner_id,revision,state,
                    approved_by,tested_at,expires_at FROM http_targets WHERE department=ANY(%s) ORDER BY changed_at DESC""",
                (deps,),
            ).fetchall(),
            plans=c.execute(
                """WITH visible AS (
                    SELECT p.*,
                           ((p.owner_id=%s AND p.draft->>'department'='')
                            OR (p.draft->>'department'=ANY(%s)
                                AND (p.owner_id=%s OR (%s AND p.trial IS NOT NULL)))) AS share_draft,
                           v.definition->'graph' AS live_graph
                    FROM http_plans p LEFT JOIN http_versions v ON v.plan=p.id AND v.revision=p.active
                    AND v.definition->'graph'->>'department'=ANY(%s)
                )
                SELECT id,owner_id,CASE WHEN share_draft THEN draft ELSE live_graph END AS draft,
                       revision,CASE WHEN live_graph IS NOT NULL THEN active END AS active,
                       changed_at,live_graph->>'trigger' AS current_trigger,
                       live_graph->>'name' AS current_name,NOT share_draft AS published_only
                FROM visible WHERE share_draft OR live_graph IS NOT NULL ORDER BY changed_at DESC""",
                (actor.user_id, deps, actor.user_id, "publish" in roles(actor), deps),
            ).fetchall(),
            reviews=setup.review_page(c, actor, "review" in roles(actor))["items"],
        )


@router.post("/targets")
def register(data: Target, actor=Admin):
    permit(actor, "configure")
    setup.scoped(actor, data.department)
    p.authorize(data.app_id, "http", data.department)
    cfg = data.model_dump(exclude={"name", "app_id", "department", "credential"})
    cfg["origin"] = validate_origin(data.origin)
    if data.purchase_limit > 1 and any(r.write for r in data.permissions):
        from datetime import date
        try:
            expires = date.fromisoformat(data.quote_until)
        except ValueError:
            raise HTTPException(422, "请选择采购报价的有效期。") from None
        require(expires.isoformat() == data.quote_until and expires >= date.today(),
                "报价已过期，请重新核准。")
    if data.quote_codes:
        from datetime import date
        from decimal import Decimal
        from app.integrations.workflows.purchase_lines import DOLI_CREATE, ODOO_CREATE

        writes = [r for r in data.permissions if r.write]
        require(data.purchase_limit > 1 and len(writes) == 1
                and writes[0].path in (DOLI_CREATE, ODOO_CREATE),
                "物料报价只适用于已核准的整单采购。")
        require(len(set(data.quote_codes)) == len(data.quote_codes) and all(
                re.fullmatch(r"[\w.-]{1,48}", v) and not p.PRIVATE.search(v) for v in data.quote_codes),
                "请填写不重复的物料编码，保留开头的零。")
        try:
            start = date.fromisoformat(data.quote_from)
        except ValueError:
            raise HTTPException(422, "请填写报价开始日期。") from None
        require(start.isoformat()==data.quote_from and data.quote_from<=data.quote_until,
                "报价开始日期不能晚于截止日期。")
        dolibarr = writes[0].path == DOLI_CREATE
        if dolibarr:
            require(not (data.odoo_company or data.odoo_receipt_type or data.odoo_currency or data.stock_warehouse),
                    "此接收端只支持默认仓，请检查报价设置。")
        if data.quote_currency != "CNY":
            require(not dolibarr and data.odoo_currency, "外币报价需要明确的 Odoo 币种编号。")
        if data.stock_warehouse:
            require(re.fullmatch(r"[1-9][0-9]{0,8}", data.stock_warehouse), "请填写销售系统中的正整数仓库编号。")
            require(data.odoo_receipt_type, "请指定与仓库对应的 Odoo 收货作业。")
        constants = writes[0].constants
        price = constants.get("body.lines[0].subprice" if dolibarr else
                              "body.vals_list[0].order_line[0][2].price_unit","")
        vendor = constants.get("body.socid" if dolibarr else "body.vals_list[0].partner_id","")
        require(re.fullmatch(r"[1-9][0-9]{0,17}",vendor)
                and re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,2})?",price)
                and Decimal(price)>0,"请核对供应商和正数采购单价。")
        if dolibarr:
            require(re.fullmatch(r"(?:[0-9]|[1-9][0-9]|100)",constants.get("body.lines[0].tva_tx","")),
                    "此模板仅支持 0 到 100 的整数税率。")
    else:
        require(not any([data.quote_from, data.quote_contract, data.stock_warehouse, data.odoo_company, data.odoo_receipt_type, data.odoo_currency]), "填写采购条件时，请指定适用的物料。")
    for k, ext in (("ca", "crt"), ("cert", "crt"), ("key_file", "key")):
        require(
            not cfg[k] or re.fullmatch(r"[a-zA-Z0-9_-]{1,60}\." + ext, cfg[k]),
            "只能选择企业证书文件名。",
        )
    if data.auth == "oauth2":
        validate_operation(dict(method="POST", path=data.token_path))
        require(data.client_id, "缺少客户端标识。")
    if data.ca:
        certs.local_file(data.ca, "crt")
    if data.auth == "mtls":
        require(not data.credential.get_secret_value(), "双向证书无需另填登录凭据。")
        cfg.update(certs.client_identity(data.cert, data.key_file))
    else:
        require(not data.cert and not data.key_file, "请先切换到双向证书认证。")
    require(
        not re.search(r"[\r\n]", data.credential.get_secret_value()),
        "凭据不能包含换行。",
    )
    require(
        data.auth == "mtls" or data.credential.get_secret_value(), "请提供登录凭据。"
    )
    for rule in cfg["permissions"]:
        require(
            set(rule["levels"]) <= set(rule["fields"])
            and all(1 <= v <= rule["clearance"] for v in rule["levels"].values()),
            "密级必须在批准范围内。",
        )
        require(
            all(
                k in rule["fields"]
                and k.startswith(("body.", "query."))
                and re.fullmatch(r"[\w.-]{1,48}", v)
                and not p.PRIVATE.search(v)
                for k, v in rule["constants"].items()
            ),
            "固定值仅限已授权的业务代码或字段名称。",
        )
        if rule["record_path"]:
            require(
                rule["record_path"].count("{id}") == 1, "记录地址必须包含唯一的 {id}。"
            )
            validate_operation(dict(method="GET", path=rule["record_path"]))
        if rule["absent_field"]:
            require(
                rule["verify_path"]
                and rule["absent_field"] in rule["fields"]
                and rule["absent_value"]
                and rule["absent_field"].startswith("body."),
                "请明确查证接口的未登记标记。",
            )
        validate_operation(rule)
        require(rule["method"] != "GET" or not rule["write"], "GET 仅用于查询。")
        require(
            rule["method"] not in ("PUT", "PATCH") or rule["write"],
            "更改操作需要审批。",
        )
        require(
            not any(p.PRIVATE.search(f) for f in rule["fields"]),
            "请移除联系方式、凭据和受限字段。",
        )
    key = uuid4().hex
    with db() as c:
        c.execute(
            """INSERT INTO http_targets(id,name,department,app_id,config,credential,owner_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                key,
                data.name,
                data.department,
                data.app_id,
                Jsonb(cfg),
                p.seal(key, data.credential.get_secret_value()),
                actor.user_id,
            ),
        )
    return audited(actor, "http_register", key, dict(id=key))


@router.post("/targets/{key}/{action}")
def change(
    key: str, action: Literal["approve", "revoke", "rotate"], data: Action, actor=Admin
):
    with db() as c:
        permit(actor, "configure" if action == "rotate" else "approve")
        row = p.target(c, key, True)
        setup.scoped(actor, row["department"])
        require(row["revision"] == data.revision, "授权状态已变，请刷新。", 409)
        if action == "approve":
            require(
                row["state"] == "pending" and row["owner_id"] != actor.user_id,
                "请另一位管理员审批。",
                403,
            )
            p.authorize(row["app_id"], "http", row["department"])
            validate_origin(row["config"]["origin"])
            certs.verify_identity(row["config"])
            c.execute(
                """UPDATE http_targets SET state='active',approved_by=%s,
                  expires_at=LEAST(now()+interval '90 days', (config->>'valid_until')::timestamptz),
                  revision=revision+1,changed_at=now() WHERE id=%s""",
                (actor.user_id, key),
            )
        elif action == "rotate":
            conf = dict(row["config"])
            secret = data.credential.get_secret_value() if data.credential else ""
            if conf["auth"] == "mtls":
                require(not secret and data.cert, "请选择客户端证书。")
                conf.update(certs.client_identity(data.cert))
            else:
                require(secret and not re.search(r"[\r\n]", secret), "请填写不含换行的新凭据。")
            c.execute(
                """UPDATE http_targets SET state='pending',config=%s,credential=%s,owner_id=%s,approved_by=NULL,expires_at=NULL,
                 revision=revision+1,tested_at=NULL,changed_at=now() WHERE id=%s""",
                (Jsonb(conf), p.seal(key, secret), actor.user_id, key),
            )
        else:
            c.execute(
                "UPDATE http_targets SET state='revoked',credential=''::bytea,revision=revision+1,changed_at=now() WHERE id=%s",
                (key,),
            )
    return audited(actor, "http_" + action, key, dict(id=key))


@router.post("/draft")
def save(data: Draft, actor=Admin):
    permit(actor, "configure")
    graph = data.graph.model_dump()
    require(all(1 <= i <= 60 for i in graph["import_gaps"]), "请重新导入说明。")
    if graph["department"]:
        setup.scoped(actor, graph["department"])
    require(len(json.dumps(graph)) < 120000, "请减少字段数量。")
    require(
        not re.search(
            r'(?i)bearer\s|-----BEGIN|https?://|"(?:secret|password|credential|token|authorization|cookie)"\s*:',
            json.dumps(graph),
        ),
        "请删除凭据和完整网址，仅在授权页面填写。",
    )
    for step in graph["steps"]:
        for row in step["inputs"] + step["outputs"]:
            require(
                set(row)
                <= {
                    "from",
                    "as",
                    "to",
                    "type",
                    "op",
                    "args",
                    "required",
                    "factor",
                    "timezone",
                    "label",
                    "code",
                    "currency",
                    "unit",
                    "level",
                    "options",
                    "default",
                },
                "请移除多余字段。",
            )
    key = data.id or uuid4().hex
    with db() as c:
        if data.id:
            previous = p.plan(c, key, True)
            setup.draft_access(actor, previous)
            require(
                previous["owner_id"] == actor.user_id,
                "请复制一份再修改他人的草稿。",
                403,
            )
            require(
                previous["revision"] == data.revision,
                f"草稿已更新到第 {previous['revision']} 版，请重新打开或另存一份。",
                409,
            )
            if previous["draft"] == graph:
                return dict(id=key, revision=data.revision)
            c.execute(
                "UPDATE http_plans SET draft=%s,revision=revision+1,trial=NULL,changed_at=now() WHERE id=%s",
                (Jsonb(graph), key),
            )
        else:
            require(not data.revision, "请重新创建草稿。")
            c.execute(
                "INSERT INTO http_plans(id,draft,owner_id) VALUES(%s,%s,%s)",
                (key, Jsonb(graph), actor.user_id),
            )
    return dict(id=key, revision=data.revision + 1)


@router.post("/plans/{key}/preview")
def preview(key: str, data: Run, actor=Admin):
    require(
        set(roles(actor)) & {"configure", "publish"}, "请由配置或发布管理员预演。", 403
    )
    with db() as c:
        row = p.plan(c, key)
        setup.draft_access(actor, row, publisher="publish" in roles(actor))
        require(row["revision"] == data.revision, "请重新打开最新草稿。", 409)
        graph = row["draft"]
        deps = p.definition(c, graph)
    result = p.read_steps(graph, deps, data.number)
    if result.get("purchase"):
        from app.integrations.workflows.purchase_lines import prior_allocation
        notice=prior_allocation(graph,result,viewer=(actor,"review" in roles(actor)))
        if notice:
            result["reconcile"]=notice
    proof = None if result.get("reconcile") else dict(
        actor=actor.user_id,
        until=time.time() + 900,
        deps=deps,
        writes=[w["node"] for w in result["writes"]],
    )
    with db() as c:
        require(
            c.execute(
                "UPDATE http_plans SET trial=%s WHERE id=%s AND revision=%s",
                (Jsonb(proof) if proof else None, key, data.revision),
            ).rowcount,
            "草稿已变化。",
            409,
        )
    return {**result, "valid_until": proof["until"] if proof else None,
            "checked_at": time.time(), "revision": data.revision}


def portable(graph):
    """Export only field structure, never actual endpoints, examples or literals."""
    names = {}

    def symbolic(s):
        require(
            isinstance(s, str)
            and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.\[\]-]{0,100}", s)
            and not p.PRIVATE.search(s)
            and not re.search(r"\d{5,}", s),
            "请先移除敏感字段和具体单号。",
        )
        return s

    def ref(s):
        node, field = s.split(".", 1)
        return names[node] + "." + symbolic(field)

    names["input"] = "input"
    result = []
    for n, step in enumerate(graph["steps"], 1):
        sid = "step" + str(n)
        fields = []
        for r in step["inputs"]:
            item = dict(
                to=symbolic(r["to"]),
                type=r.get("type", "string"),
                required=bool(r.get("required", True)),
            )
            if r.get("op") == "fixed":
                item.update(op="fixed", options={"value": ""})
            elif r.get("op") == "enum":
                item.update(op="enum", options={}, **{"from": ref(r["from"])})
            elif r.get("args"):
                item.update(op=r["op"], args=[ref(k) for k in r["args"]])
            else:
                item.update(op=r.get("op", "copy"), **{"from": ref(r["from"])})
                require(
                    item["op"] == "copy", "含单位、时区或替换规则，请先移除具体业务值。"
                )
            fields.append(item)
        outputs = [
            {
                "from": symbolic(r["from"]),
                "as": symbolic(r["as"]),
                "type": r.get("type", "string"),
            }
            for r in step["outputs"]
            if not (r["from"].startswith("body.stock_warehouse.") or r["as"].startswith("bin_")
                    or graph.get("whole_order") and r["as"] in ("warehouse", "warehouse_id"))
        ]
        require(
            all(
                r["type"] in ("string", "integer", "number", "money", "boolean")
                for r in fields + outputs
            ),
            "请检查字段类型。",
        )
        require(
            all(
                r["op"]
                in ("copy", "add", "subtract", "divide", "multiply", "enum", "fixed")
                for r in fields
            ),
            "请检查计算方式。",
        )
        result.append(
            Step(
                id=sid,
                name=("登记" if step["write"] else "查询") + str(n),
                path="",
                method=step["method"],
                write=step["write"],
                format=step["format"],
                inputs=fields,
                outputs=outputs,
            )
        )
        names[step["id"]] = sid
    rule = graph["condition"]
    cond = {}
    if rule.get("left"):
        require(
            rule["op"] in ("lt", "le", "eq", "ne", "ge", "gt"), "不支持的判断条件。"
        )
        cond = dict(left=ref(rule["left"]), right=ref(rule["right"]), op=rule["op"])
    return Graph(
        name="导入的业务", department="", steps=result, condition=cond
    ).model_dump()


@router.post("/templates/export")
def export(data: Draft, actor=Admin):
    return {"format": "eb-http-1", "graph": portable(data.graph.model_dump())}


@router.post("/templates/import-preview")
def template(data: Source, actor=Admin):
    doc = json.loads(data.text)
    require(doc["format"] == "eb-http-1", "模板格式不匹配。")
    return portable(Graph.model_validate(doc["graph"]).model_dump())


@router.post("/plans/{key}/publish")
def publish(key: str, data: Publish, actor=Admin):
    permit(actor, "publish")
    with db() as c:
        row = p.plan(c, key, True)
        setup.draft_access(actor, row, publisher="publish" in roles(actor))
        proof = row["trial"]
        g = row["draft"]
        require(
            data.revision == row["revision"]
            and proof
            and proof["actor"] == actor.user_id
            and proof["until"] > time.time(),
            "预演已过期，请重新预演并核对差异。" if proof and proof["until"] <= time.time()
            else "草稿或预演已变化，请重新打开最新草稿。",
            409,
        )
        deps = p.definition(c, g)
        upstream = g.get("workflow_id") if g["trigger"] == "workflow" else None
        if upstream:
            c.execute(
                "SELECT id FROM integration_graphs WHERE id=%s FOR UPDATE", (upstream,)
            )
            require(
                not c.execute(
                    "SELECT 1 FROM http_plans WHERE upstream=%s AND active IS NOT NULL AND id<>%s",
                    (upstream, key),
                ).fetchone(),
                "上游已被另一条业务接管，请先暂停原业务。",
                409,
            )
        require(proof["deps"] == deps, "授权已变化，请重新预演。", 409)
        writes = [x["id"] for x in g["steps"] if x["write"]]
        require(
            data.confirmed == writes == proof["writes"],
            "请选择能触发写入的单据，并逐项确认。",
        )
        require(
            g["trigger"] != "timer" or g["scheduled_number"], "请填写定时查询单号。"
        )
        c.execute(
            "INSERT INTO http_versions(plan,revision,definition,author) VALUES(%s,%s,%s,%s)",
            (key, data.revision, Jsonb(dict(graph=g, deps=deps)), actor.user_id),
        )
        c.execute(
            "UPDATE http_plans SET active=revision,trial=NULL,revision=revision+1,upstream=%s,next_run=%s WHERE id=%s",
            (
                upstream,
                p.datetime.now(p.timezone.utc)
                if g["trigger"] in ("timer", "workflow")
                else None,
                key,
            ),
        )
    return audited(actor, "publish", key, dict(version=data.revision))


@router.get("/plans/{key}/versions")
def history(key: str, actor=Admin):
    require(roles(actor), "当前账号只能查看本人办理的记录。", 403)
    with db() as c:
        return c.execute(
            "SELECT * FROM http_versions WHERE plan=%s AND definition->'graph'->>'department'=ANY(%s) ORDER BY revision DESC",
            (key, setup.departments(actor)),
        ).fetchall()


@router.post("/plans/{key}/pause")
def pause(key: str, data: Action, actor=Admin):
    permit(actor, "publish")
    with db() as c:
        require(p.plan(c, key, True)["active"] == data.revision, "版本已经变化。", 409)
        version = c.execute(
            "SELECT definition FROM http_versions WHERE plan=%s AND revision=%s",
            (key, data.revision),
        ).fetchone()
        setup.scoped(actor, version["definition"]["graph"]["department"])
        c.execute(
            "UPDATE http_plans SET active=NULL,next_run=NULL,trial=NULL WHERE id=%s",
            (key,),
        )
        outstanding = c.execute(
            """SELECT r.id, r.state, r.revision, r.created_at FROM http_reviews r
               JOIN http_versions v ON v.plan=r.plan AND v.revision=r.revision
               WHERE r.plan=%s AND r.state IN ('waiting','unknown','sending')
               AND v.definition->'graph'->>'department'=ANY(%s)
               AND (%s OR r.requester=%s)
               ORDER BY r.created_at DESC, r.id DESC LIMIT 21""",
            (key, setup.departments(actor), "review" in roles(actor), actor.user_id),
        ).fetchall()
    return audited(actor, "pause", key, dict(id=key, pending=outstanding[:20], more=len(outstanding)>20))


@router.post("/plans/{key}/run")
def run(key: str, data: Run, actor=Admin):
    permit(actor, "run")
    with db() as c:
        graph = p.live(c, key, data.revision)["graph"]
        setup.scoped(actor, graph["department"])
        require(
            graph["trigger"] == "manual",
            "该版本使用定时或事件触发。",
            409,
        )
    return p.submit(key, data.revision, data.number, actor.user_id)


@router.post("/events")
async def event(request: Request):
    body = await _body(request)

    def receive():
        _, app = verify_open_request(
            dict(request.headers), body, required_action="http.connect"
        )
        data = _parse(body, Event)
        key = data.plan
        with db() as c:
            graph = p.live(c, key, data.revision)["graph"]
            require(
                graph["trigger"] == "event"
                and p.target(c, graph["steps"][0]["binding_id"])["app_id"]
                == app["app_id"],
                "未授权事件。",
                403,
            )
        r = p.submit(
            key,
            data.revision,
            data.number,
            app["app_id"],
            app["app_id"] + "/" + data.event_id,
        )
        return dict(id=r["id"], state=r["state"])

    return await run_in_threadpool(receive)


@router.get("/reviews/{key}")
def detail(key: str, actor=Admin):
    with db() as c:
        setup.review_access(c, actor, key, "review" in roles(actor))
        r = p.review(c, key)
        definition = c.execute(
            "SELECT definition FROM http_versions WHERE plan=%s AND revision=%s",
            (r["plan"], r["revision"]),
        ).fetchone()["definition"]
        steps = definition["graph"]["steps"]
        payload=json.loads(p.reveal(key,r["payload"]))
        payload.pop("links", None)
        if r["state"] == "confirmed":
            payload["links"] = p.verified_links(c, definition, payload.get("receipts", {}))
        assigned=payload.get("routing",{}).get("reviewer")
        return dict(
            can_confirm=not assigned or assigned==actor.username,
            requester=r["requester"],
            revision=r["revision"],
            current=p.plan(c, r["plan"])["active"],
            labels={op["id"]: op["name"] for op in steps},
            verifiable=[op["id"] for op in steps if op.get("verify_path")
                        and op.get("idempotency_header") and op["write"]],
            preview=payload,
            state=r["state"],
            reason=r["reason"],
            receipts=[
                dict(
                    node=x["node"],
                    state=x["state"],
                    result=json.loads(p.reveal(x["business_key"], x["result"]))
                    if x["result"]
                    else {},
                )
                for x in c.execute(
                    "SELECT * FROM http_step_receipts WHERE review=%s", (key,)
                ).fetchall()
            ],
        )


@router.post("/reviews/{key}/{action}")
def decide(
    key: str,
    action: Literal["confirm", "return", "inspect", "retry"],
    data: dict,
    actor=Admin,
):
    permit(actor, "review")
    with db() as c:
        setup.review_access(c, actor, key, True)
    return audited(
        actor,
        action,
        key,
        p.decide(
            key,
            action,
            actor.user_id,
            str(data.get("reason", ""))[:200],
            str(data.get("node", ""))[:128],
        ),
    )
