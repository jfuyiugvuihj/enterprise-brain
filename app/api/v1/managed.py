"""Manage local packages, preview typed flows and run authorized read-only tools."""
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb

from app.api.v1.open_platform import _require_admin
from app.common.audit import record_audit
from app.common.authorization import principal_from_request
from app.integrations import catalog, flows, published_agents, ticket_runs
from app.integrations.access import db

router = APIRouter()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Package(Strict):
    code: str
    version: str
    enabled: bool
    revision: int = Field(ge=0)


class Run(Strict):
    start: date | None = None
    end: date | None = None
    ticket_id: int | None = Field(default=None, ge=1, le=2**53-1)
    sample: dict = Field(default_factory=dict, max_length=5)


class Trial(Run):
    draft: flows.Draft


class Enable(Strict):
    draft: flows.Draft
    trial: str


class Pause(Strict):
    version: int = Field(ge=1)


class Note(Strict):
    ticket_id: int = Field(ge=1, le=2**53-1)
    trial: str = Field(min_length=32, max_length=32)


class Read(Strict):
    start: date
    end: date
    operation: Literal["analyze"] = "analyze"


@router.get("/apps/packages")
def packages(request: Request):
    _require_admin(request, "integration_packages")
    return {"items": catalog.packages()}


@router.post("/apps/packages")
def install(request: Request, data: Package):
    actor = _require_admin(request, "integration_packages")
    result = catalog.set_package(**data.model_dump(), actor=actor.user_id)
    record_audit(actor, "package:install" if data.enabled else "package:disable", "allowed",
                 data.code, policy_version=data.version)
    return result


def _department_visible(actor, department):
    from app.common import auth
    return bool(actor and actor.status == "active" and actor.user_id and actor.clearance >= 1
                and department and department in (actor.department, *actor.department_ids)
                and auth.principal_is_current(actor))


def _recent_flow(row, actor):
    """Return only a current, authorized result summary. Never return source payloads."""
    with db() as conn:
        if row["kind"] == "ticket":
            hit = conn.execute("""SELECT state,changed_at AS at FROM integration_ticket_runs
                WHERE flow_id=%s AND version=%s ORDER BY changed_at DESC LIMIT 1""",
                (row["id"], row["version"])).fetchone()
            return dict(hit, version=row["version"], name=row["config"]["title"]) if hit else None
        if row["kind"] == "expense":
            hit = conn.execute("""SELECT status AS state,updated_at AS at FROM integration_expense_receipts
                WHERE app_id=%s AND connection_id=%s AND department=%s AND clearance<=%s
                AND mapping_version=%s AND created_at >= %s
                ORDER BY updated_at DESC LIMIT 1""",
                (row["app_id"], row["source"], row["department"], actor.clearance,
                 row["config"]["mapping_version"], row["created_at"])).fetchone()
            if not hit:
                return None
            return dict(hit, version=row["version"], name=row["config"]["title"])
        hit = conn.execute("""SELECT created_at AS at, outcome FROM audit_events
            WHERE action='ledger:query' AND resource=%s
            AND policy_version=%s AND after_summary->>'department'=%s
            AND (outcome='allowed' OR (outcome='denied' AND after_summary->>'result'='source_failed'))
            ORDER BY created_at DESC LIMIT 1""",
            (row["id"], str(row["version"]), row["department"])).fetchone()
        return dict(state="completed" if hit["outcome"] == "allowed" else "failed",
                    at=hit["at"], version=row["version"], name=row["config"]["title"]) if hit else None


@router.get("/apps/flows/availability")
def availability(request: Request):
    """Summarize only flows whose department and live grants can be verified."""
    actor = _require_admin(request, "integration_flows")
    with db() as conn:
        rows = conn.execute(
            """SELECT DISTINCT ON (id) * FROM integration_flows ORDER BY id, version DESC"""
        ).fetchall()
    states = {}
    for row in rows:
        if not _department_visible(actor, row["department"]):
            continue
        kind = row["kind"]
        if not row["enabled"]:
            continue
        try:
            config, app, _ = flows.live(row)
            if kind == "ledger":
                published_agents.permit(actor, row["department"])
            if kind == "ticket":
                from app.integrations import access
                pub = access.publication(config["publication"])
                reader = access.effective_reader(app, pub, None)
                access.authorized_documents(reader, pub)
        except HTTPException:
            # Do not disclose a flow whose effective authorization is no longer valid.
            continue
        states[kind] = "enabled"
        recent = _recent_flow(row, actor)
        if recent and (not states.get(kind+"_recent") or recent["at"] > states[kind+"_recent"]["at"]):
            states[kind+"_recent"] = recent
    return states


@router.get("/apps/flows")
def history(request: Request):
    _require_admin(request, "integration_flows")
    with db() as conn:
        items = conn.execute("SELECT * FROM integration_flows ORDER BY created_at DESC").fetchall()
    choices, issues = [], []
    for kind in ("ledger", "ticket"):
        try:
            choices.extend(dict(id=x.key, name=x.name, department=x.department, app_id=getattr(x,"app_id",""),
                                code=x.engine if kind == "ledger" else "ticket", kind=kind)
                           for x in flows.sources(kind).values())
        except HTTPException:
            issues.append("经营数据来源不可用" if kind == "ledger" else "工单来源不可用")
    return {"items": items, "choices": choices, "issues": issues}


@router.post("/apps/flows/preview")
def preview(request: Request, data: Trial):
    actor = _require_admin(request, "integration_flows")
    draft = data.draft
    config, _, package = flows.resolve(draft)
    previous = flows.current(draft.id, enabled=False)
    if draft.version != (previous["version"] if previous else 0):
        raise HTTPException(409, "当前流程版本已变更，请刷新。")

    def guard():
        live = flows.resolve(draft)
        if live[0] != config or live[2]["installed"]["revision"] != package["installed"]["revision"]:
            raise HTTPException(409, "配置变更，请重新试运行。")
        return live

    if draft.kind == "ledger":
        result = published_agents.analyze(actor, data.start, data.end, guard)
    elif draft.kind == "ticket":
        result = ticket_runs.suggestion(data.ticket_id, guard)
    else:
        result = flows.expense_trial(draft, data.sample)
    guard()
    trial = uuid4().hex
    proof = dict(config, version=draft.version, package_revision=package["installed"]["revision"])
    if draft.kind == "ticket":
        proof["_review"] = result
        result = {k: result[k] for k in ("status", "suggestion", "reference")}
    with db() as conn:
        conn.execute("DELETE FROM integration_trials WHERE expires_at<=now()")
        conn.execute("INSERT INTO integration_trials(id,actor,config) VALUES (%s,%s,%s)",
                     (trial, actor.user_id, Jsonb(proof)))
    record_audit(actor, "flow:preview", "allowed", draft.id)
    current = flows.current(draft.id, enabled=False)
    if (current["version"] if current else 0) != draft.version:
        raise HTTPException(409, "预演时配置已变化，请刷新后重新核对。")
    return {"trial": trial, "result": result, "department": config["department"],
            "already_enabled": bool(current and current["enabled"] and current["config"] == config)}


@router.post("/apps/flows")
def enable(request: Request, data: Enable):
    actor = _require_admin(request, "integration_flows")
    config, _, package = flows.resolve(data.draft)
    row = flows.switch(data.draft.id, data.draft.version, actor.user_id, enable=True, config=config,
                       trial=data.trial, package_revision=package["installed"]["revision"])
    record_audit(actor, "flow:enable", "allowed", row["id"], policy_version=str(row["version"]))
    return row


@router.post("/apps/flows/{ident}/pause")
def pause(ident: str, request: Request, data: Pause):
    actor = _require_admin(request, "integration_flows")
    row = flows.switch(ident, data.version, actor.user_id)
    record_audit(actor, "flow:pause", "allowed", ident, policy_version=str(row["version"]))
    return row


@router.get("/business/assistants")
def assistants(request: Request):
    actor = principal_from_request(request)
    if not actor:
        raise HTTPException(401, "请先登录。")
    with db() as conn:
        rows = conn.execute("""SELECT DISTINCT ON (id) * FROM integration_flows
                               WHERE kind='ledger' ORDER BY id,version DESC""").fetchall()
    items = []
    for row in rows:
        try:
            published_agents.permit(actor, row["department"])
            config, _, package = flows.live(row)
        except HTTPException:
            continue
        items.append(dict(id=row["id"], title=config["title"], source=config["source_name"],
                          department=row["department"], version=row["version"], days=package["limit"]))
    return {"items": items}


@router.post("/business/assistants/{ident}/query")
def query(ident: str, request: Request, data: Read):
    actor = principal_from_request(request)
    row = flows.current(ident)
    if row["kind"] != "ledger":
        raise HTTPException(403, "此入口只允许经营查询。")
    published_agents.permit(actor, row["department"])
    try:
        result = published_agents.analyze(actor, data.start, data.end, lambda: flows.live(row))
    except HTTPException as exc:
        if exc.status_code >= 500:
            record_audit(actor, "ledger:query", "denied", ident, policy_version=str(row["version"]),
                         after_summary={"department": row["department"], "result": "source_failed"})
        else:
            record_audit(actor, "ledger:query", "denied", ident)
        raise
    record_audit(actor, "ledger:query", "allowed", ident, policy_version=str(row["version"]),
                 after_summary={"department": row["department"]})
    return {**result, "version": row["version"]}


@router.post("/apps/flows/{ident}/internal-note")
def deliver(ident: str, request: Request, data: Note):
    actor = _require_admin(request, "integration_flows")
    row = flows.current(ident)
    if row["kind"] != "ticket":
        raise HTTPException(403, "此流程没有工单写入权限。")
    config, _, package = flows.live(row)
    with db() as conn:
        proof = conn.execute("""DELETE FROM integration_trials WHERE id=%s AND actor=%s
            AND expires_at>now() RETURNING config""", (data.trial, actor.user_id)).fetchone()
        review = proof["config"].pop("_review", None) if proof else None
        if not review or proof["config"] != dict(config, version=row["version"],
                                                  package_revision=package["installed"]["revision"]):
            raise HTTPException(409, "请先按已启用的流程重新试运行，并核对建议。")

    def resolve():
        live = flows.live(row)
        if live[2]["installed"]["revision"] != package["installed"]["revision"]:
            raise HTTPException(409, "连接器已变化，请重新试运行。")
        return live

    result = ticket_runs.suggestion(data.ticket_id, resolve, flow=row, review=review)
    record_audit(actor, "ticket:note", "allowed", ident, policy_version=str(row["version"]))
    return result
