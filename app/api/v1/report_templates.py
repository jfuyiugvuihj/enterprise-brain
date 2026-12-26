"""Personal report recipes and their most recent, independently dated sections."""
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from app.agents.contracts import Principal
from app.api.v1.feedback import _connect, _principal_or_401
from app.common.auth import principal_current_reason
from app.common.logger import logger
from app.insights.template_report import allowed, fields, generate, source, visible_table
from app.storage.datasets import dataset_registry

router = APIRouter(prefix='/report-templates')
_LOCAL = timezone(timedelta(hours=8))


class Recipe(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=48)
    filename: str = Field(min_length=1, max_length=255)
    version: str
    metric: str
    date_column: str
    start: date
    end: date
    note: str = Field(max_length=500)
    weekly: bool = False
    update_parts: list[Literal['summary', 'detail']] = Field(min_length=1, max_length=2)


class Edit(BaseModel):
    id: UUID
    revision: int = Field(ge=0)
    dataset_id: str
    settings: Recipe
    action: Literal['save', 'generate']


def _actor(request):
    actor = _principal_or_401(request)
    if principal_current_reason(actor):
        raise HTTPException(403, 'source_unavailable')
    return actor


def _scope(actor):
    return [actor.role, actor.clearance, actor.department, sorted(actor.department_ids)]


def _public(row):
    settings = {k: v for k, v in row['settings'].items() if k in Recipe.model_fields}
    return dict(id=row['id'], dataset_id=row['dataset_id'], revision=row['revision'], settings=settings,
                parts={k: v['label'] for k, v in row['parts'].items()},
                last_artifact=row['last_artifact'], schedule_result=row['schedule_result'])


@router.get('')
def catalog(request: Request):
    actor = _actor(request)
    datasets = {d.dataset_id: d for d in dataset_registry.active_records() if allowed(actor, d)}
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute('SELECT * FROM report_templates WHERE owner_id=%s ORDER BY updated_at DESC',
                           (actor.user_id,)).fetchall()
    return dict(datasets=[dict(id=d.dataset_id, filename=d.filename, version=d.version_id) for d in datasets.values()],
                templates=[_public(r) for r in rows if r['dataset_id'] in datasets
                           and r['settings']['scope'] == _scope(actor)])


@router.get('/fields')
def options(request: Request, filename: str, dataset_id: str):
    actor = _actor(request)
    data = source(actor, filename, dataset_id)
    frame, _ = visible_table(actor, data)
    return dict(**fields(frame), version=data.version_id,
                number=dataset_registry.version_row(data.version_id).version_number)


def _persist(cur, actor, row, key, data, spec, create, *, monday=None):
    if spec.end < spec.start or (spec.end - spec.start).days > 731:
        raise HTTPException(422, 'invalid_dates')
    settings = dict(spec.model_dump(mode='json'), scope=_scope(actor))
    parts = row['parts'] if row else {}
    last = row['last_artifact'] if row else None
    if row and (row['dataset_id'] != data.dataset_id or any(
            row['settings'][field] != settings[field] for field in ('metric', 'date_column'))):
        parts, last = {}, None
    if create:
        if monday:
            spec = spec.model_copy(update=dict(start=monday-timedelta(days=7), end=monday-timedelta(days=1),
                                              update_parts=['summary', 'detail']))
        last, parts = generate(actor, data, spec, parts)
    else:
        frame, _ = visible_table(actor, data)
        choices = fields(frame)
        if spec.date_column not in choices['dates'] or spec.metric not in choices['metrics']:
            raise HTTPException(422, 'invalid_fields')
    args = (data.dataset_id, Jsonb(settings), Jsonb(parts), last, spec.weekly)
    if not row:
        return cur.execute("""INSERT INTO report_templates(dataset_id,settings,parts,last_artifact,weekly,
            id,owner_id,username) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (*args, key, actor.user_id, actor.username)).fetchone()
    status = 'generated' if monday else (row['schedule_result'] if row['weekly'] and spec.weekly else '')
    return cur.execute("""UPDATE report_templates SET dataset_id=%s,settings=%s,parts=%s,last_artifact=%s,
            weekly=%s,revision=revision+1,updated_at=now(),last_week=COALESCE(%s,last_week),schedule_result=%s
            WHERE id=%s RETURNING *""", (*args, monday, status, key)).fetchone()


@router.post('')
def apply_edit(request: Request, edit: Edit):
    actor = _actor(request)
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        # Serialize new double-clicks too, before the first row exists.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (str(edit.id),))
        row = cur.execute("SELECT * FROM report_templates WHERE id=%s FOR UPDATE", (edit.id,)).fetchone()
        if (row and (row['owner_id'] != actor.user_id or row['settings']['scope'] != _scope(actor)
                     or row['revision'] != edit.revision)) or (not row and edit.revision):
            raise HTTPException(409, 'template_changed')
        spec = edit.settings
        data = source(actor, spec.filename, edit.dataset_id)
        if spec.version != data.version_id:
            raise HTTPException(409, 'source_changed')
        return _public(_persist(cur, actor, row, edit.id, data, spec, edit.action == 'generate'))


def weekly_reports():
    from app.api.v1.alerts import _current_owner
    today = datetime.now(_LOCAL).date()
    monday = today - timedelta(days=today.weekday())
    with _connect() as conn:
        keys = conn.execute("SELECT id FROM report_templates WHERE weekly AND last_week IS DISTINCT FROM %s",
                            (monday,)).fetchall()
    for (key,) in keys:
        with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute("""SELECT * FROM report_templates WHERE id=%s AND weekly
                AND last_week IS DISTINCT FROM %s FOR UPDATE SKIP LOCKED""", (key, monday)).fetchone()
            if not row:
                continue
            try:
                user = _current_owner(row['owner_id'], row['username'])
                if not user or user.get('status') != 'active' or user.get('must_change_password'):
                    raise HTTPException(403, 'source_unavailable')
                actor = Principal.from_user(user)
                if principal_current_reason(actor) or row['settings']['scope'] != _scope(actor):
                    raise HTTPException(403, 'source_unavailable')
                recipe = Recipe(**_public(row)['settings'])
                data = source(actor, recipe.filename, row['dataset_id'])
                recipe.version = data.version_id
                _persist(cur, actor, row, key, data, recipe, True, monday=monday)
            except Exception as exc:
                logger.warning('[Weekly report] %s %s', key, type(exc).__name__)
                status = exc.detail if isinstance(exc, HTTPException) else 'failed'
                cur.execute("""UPDATE report_templates SET last_week=%s,schedule_result=%s,
                    weekly=weekly AND %s,settings=jsonb_set(settings,'{weekly}',to_jsonb(weekly AND %s)),
                    revision=revision+1,updated_at=now() WHERE id=%s""",
                    (monday,status,status != 'source_unavailable',status != 'source_unavailable',key))
