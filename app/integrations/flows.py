"""Only predeclared, acyclic routes. No expressions, URLs, SQL or code in a flow."""
from decimal import Decimal
import hashlib
import json
from typing import Literal

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from app.agents.contracts import Principal
from app.common.monitoring import ProductionReadOnlyProtection
from app.common.open_platform import _application_for_access, _current_store, open_audit_principal
from . import access, catalog, receipts
from .access import db
from .mapping import ExpenseMapping

GRANTS = {"http": {"http.connect"}, "expense": {"events", "approval"}, "ticket": {"knowledge.ask", "ticket.internal"},
          "ledger": {"query", "analyze"}}


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["expense", "ticket", "ledger"]
    app_id: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=48)
    publication: str = Field(default="", max_length=128)
    version: int = Field(default=0, ge=0)
    metric: Literal["total", "daily"] = "daily"

    @property
    def id(self):
        return flow_id(self.kind, self.app_id, self.source)


def flow_id(kind, app_id, source):
    return hashlib.sha256(f"{kind}\0{app_id}\0{source}".encode()).hexdigest()[:32]


def current(ident, *, enabled=True, conn=None):
    if conn is None:
        with db() as link:
            return current(ident, enabled=enabled, conn=link)
    row = conn.execute("SELECT * FROM integration_flows WHERE id=%s ORDER BY version DESC LIMIT 1",
                       (ident,)).fetchone()
    if enabled and (not row or not row["enabled"]):
        raise HTTPException(403, "流程未启用或已暂停。")
    return row


def authorize(app_id, kind, department):
    try:
        app = _application_for_access(app_id, _current_store())
    except ProductionReadOnlyProtection:
        raise HTTPException(503, "无法核对应用授权。") from None
    if not (app and app.enabled and department and department in app.allowed_departments
            and GRANTS[kind].issubset(app.allowed_actions)):
        raise HTTPException(403, "应用授权与该部门或流程所需权限不一致。")
    return app


def sources(kind):
    try:
        if kind == "ticket":
            from .connectors.zammad import configured
        else:
            from .sources.views import configured
        return configured()
    except Exception:
        raise HTTPException(503, "无法核对来源配置，请检查本机挂载。") from None


def mapping_for(app_id, source):
    mapping = next((m for m in receipts.list_mappings(app_id) if m["connection_id"] == source), None)
    if not mapping or not mapping["enabled"]:
        raise HTTPException(403, "请先启用本应用的费用字段映射。")
    return mapping


def resolve(draft):
    kind, key = draft.kind, draft.source
    if kind != "ticket" and draft.publication:
        raise HTTPException(422, "此流程不接收知识助手。")
    binding = {}
    if kind == "expense":
        mapping = mapping_for(draft.app_id, key)
        dept, code = mapping["department"], kind
        binding["mapping_version"] = mapping["version"]
    else:
        spec = sources(kind).get(key)
        if not spec or (getattr(spec,"app_id","") and spec.app_id!=draft.app_id):
            raise HTTPException(403, "未配置该来源。")
        dept, code = spec.department, kind if kind == "ticket" else spec.engine
        binding["source_name"] = spec.name
        binding["source_binding"] = hashlib.sha256(json.dumps(
            {k:v for k,v in vars(spec).items() if v or k not in ("app_id","revision")}, sort_keys=True, default=str).encode()).hexdigest()
        if kind == "ticket":
            pub = access.publication(draft.publication)
            if pub["department"] != dept or pub["app_id"] != draft.app_id or pub["channel"] != "service":
                raise HTTPException(403, "请选择同应用、同部门的服务端知识助手。")
            binding["pub_revision"] = pub["revision"]
    app = authorize(draft.app_id, kind, dept)
    package = catalog.active(code)
    return dict(draft.model_dump(exclude={"version"}), department=dept, code=code, **binding), app, package


def live(row):
    actual = current(row["id"])
    if actual["version"] != row["version"]:
        raise HTTPException(409, "流程已更新，请重新选择。")
    config, app, package = resolve(Draft.model_validate({k: v for k, v in row["config"].items()
                                                         if k in Draft.model_fields}))
    if config != row["config"]:
        raise HTTPException(403, "来源、映射或授权范围已变化，请重新试运行。")
    return config, app, package


def expense_limit(package, data):
    if Decimal(str(data["amount"])) > package["limit"]:
        raise HTTPException(422, "金额超过当前连接器预审范围，请人工复核。")


def expense_gate(app_id, source, data=None):
    # Original signed integrations with no managed flow retain their contract.
    row = current(flow_id("expense", app_id, source), enabled=False)
    if row:
        _, _, package = live(row)
        if data is not None:
            expense_limit(package, data)


def expense_trial(draft, sample, *, after=None):
    from app.api.v1.integration_events import _precheck
    config, app, package = resolve(draft)
    mapping = mapping_for(app.app_id, draft.source)
    try:
        values = ExpenseMapping.model_validate(mapping["mapping"]).convert(sample)
    except ValueError:
        raise HTTPException(422, "试算样例与字段映射不一致，请检查类别、日期和金额。") from None
    if after:
        after("expense.convert")
    expense_limit(package, values)
    reader = Principal.from_user(dict(id=app.app_id, username=app.app_name, role="staff",
                                     department=config["department"]))
    result = _precheck(values, open_audit_principal(reader, vars(app)))
    # A missing policy may omit the amount. Only the authorized mapping defines it.
    return dict(result, amount=values["amount"])


def switch(ident, expected, actor, *, enable=False, config=None, trial=None, package_revision=None):
    with db() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("flow:"+ident,))
        if enable and config and config.get("kind")=="expense":
            from .workflows.triggers import enabled, source_key
            if enabled() and conn.execute("SELECT 1 FROM integration_triggers WHERE source=%s",
                (source_key("expense",config["app_id"],config["source"]),)).fetchone():
                raise HTTPException(409,"此来源已由工作流接管。")
        old = current(ident, enabled=False, conn=conn)
        if expected != (old["version"] if old else 0):
            raise HTTPException(409, "版本已变化，请刷新后再操作。")
        if enable:
            permit = conn.execute("""DELETE FROM integration_trials WHERE id=%s AND actor=%s
                AND expires_at>now() RETURNING config,expires_at""", (trial, actor)).fetchone()
            review = permit["config"].pop("_review", None) if permit else None
            if not permit or permit["config"] != dict(config, version=expected, package_revision=package_revision):
                raise HTTPException(409, "配置已变化或试运行已过期，请重新试运行。")
            if review:
                conn.execute("""INSERT INTO integration_trials(id,actor,config,expires_at)
                    VALUES (%s,%s,%s,%s)""", (trial, actor, Jsonb(dict(permit["config"],
                    version=expected+1, _review=review)), permit["expires_at"]))
        elif not old or not old["enabled"]:
            raise HTTPException(409, "流程未启用。")
        else:
            config = old["config"]
        if flow_id(config["kind"], config["app_id"], config["source"]) != ident:
            raise HTTPException(403, "流程归属不一致。")
        return conn.execute("""INSERT INTO integration_flows
            (id,version,app_id,kind,source,department,config,enabled,actor)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (ident, expected+1, config["app_id"], config["kind"], config["source"],
             config["department"], Jsonb(config), enable, actor)).fetchone()
