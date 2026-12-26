"""Personal shortcuts. Only store explicit choices, never add them to model context."""
import asyncio
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.feedback import _connect
from app.api.v1.project_graph import _authorized
from app.common.permissions import BUSINESS_ROLES
from app.api.v1.report_templates import _actor, _scope, catalog
from app.common.no_store import NO_STORE_HEADERS
from app.knowledge_graph.project_business import collect_business

router = APIRouter(prefix="/work-preferences")


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: UUID | None
    enabled: bool
    analysis: Literal["", "overview", "breakdown", "trend", "budget", "anomaly", "quality"]
    project: str = Field(max_length=64)
    report: str = Field(max_length=36)


def _read(actor):
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute("SELECT * FROM work_preferences WHERE owner_id=%s", (actor.user_id,)).fetchone()


def _save(actor, revision, edit=None):
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        owner = actor.user_id
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (owner,))
        row = cur.execute("SELECT revision FROM work_preferences WHERE owner_id=%s FOR UPDATE", (owner,)).fetchone()
        if (row and row["revision"]) != revision:
            raise HTTPException(409, "changed")
        cur.execute("DELETE FROM work_preferences WHERE owner_id=%s", (owner,))
        if edit:
            return cur.execute("""INSERT INTO work_preferences
                (owner_id,revision,enabled,scope,analysis,project,report)
                VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING revision""",
                (owner, uuid4(), edit.enabled, Jsonb(_scope(actor)), edit.analysis, edit.project, edit.report)
            ).fetchone()


async def _choices(request, response, project, report):
    projects, reports = {}, {}
    if report:
        rows = (await asyncio.to_thread(catalog, request))["templates"]
        reports = {str(r["id"]): r["settings"]["name"] for r in rows}
    if project:
        _authorized(request, response)
        nodes, _ = await collect_business(request)
        projects = {p.id: p.label for p in nodes if p.kind == "project" and "名称不一致，待核对" not in p.label}
    return projects, reports


def _actor_for_preferences(request, response):
    response.headers.update(NO_STORE_HEADERS)
    return _actor(request)


@router.get("")
async def preferences(request: Request, response: Response, edit: bool = False):
    actor = await asyncio.to_thread(_actor_for_preferences, request, response)
    row = await asyncio.to_thread(_read, actor)
    allowed = actor.role in BUSINESS_ROLES
    valid = allowed and row and row["scope"] == _scope(actor)
    if not edit and not (valid and row["enabled"]):
        return {}
    projects, reports = await _choices(request, response, allowed and (edit or row["project"]),
                                       allowed and (edit or row["report"]))
    project = row["project"] if valid and row["project"] in projects else ""
    report = row["report"] if valid and row["report"] in reports else ""
    result = dict(analysis=row["analysis"] if valid else "", project=project, report=report,
                  projectLabel=projects.get(project), reportLabel=reports.get(report))
    if edit:
        result.update(projects=projects, reports=reports, revision=row and row["revision"],
                      enabled=bool(valid and row["enabled"]),
                      hidden=bool(row and (not valid or row["project"] != project or row["report"] != report)))
    return result


@router.put("")
async def update(request: Request, response: Response, edit: Preferences):
    actor = await asyncio.to_thread(_actor_for_preferences, request, response)
    if actor.role not in BUSINESS_ROLES:
        raise HTTPException(403, "unavailable")
    if not (edit.analysis or edit.project or edit.report):
        raise HTTPException(422, "empty")
    projects, reports = await _choices(request, response, edit.project, edit.report)
    if (edit.project and edit.project not in projects) or (edit.report and edit.report not in reports):
        raise HTTPException(409, "unavailable")
    return await asyncio.to_thread(_save, actor, edit.revision, edit)


@router.delete("")
def remove(request: Request, response: Response, revision: UUID):
    _save(_actor_for_preferences(request, response), revision)
    return {"deleted": True}
