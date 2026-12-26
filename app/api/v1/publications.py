"""Administrator publication controls and personal desktop-client credentials."""
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from app.api.v1.open_platform import _require_admin
from app.common.audit import record_audit
from app.common.authorization import principal_from_request
from app.documents.catalog import current_documents, latest_document_version
from app.integrations.access import (
    application, authorized_documents, db, effective_reader, publication, token_digest, visible,
)

router = APIRouter()


class Document(BaseModel):
    filename: str = Field(min_length=1, max_length=512)
    version: int = Field(ge=1)


class Draft(BaseModel):
    title: str = Field(min_length=1, max_length=50)
    department: str
    channel: Literal["employee", "service"]
    documents: list[Document] = Field(min_length=1, max_length=12)


class Change(BaseModel):
    revision: int
    enabled: bool


def _project(row):
    return {**row, "documents": [Document(**d).model_dump() for d in row["documents"]]}


def _reader(app_id, dept):
    return effective_reader(application(app_id), dict(app_id=app_id, department=dept,
                            channel="service", enabled=True), None)


@router.get("/apps/publications")
def list_publications(request: Request):
    _require_admin(request, "publications")
    with db() as conn:
        rows = conn.execute("SELECT * FROM integration_publications ORDER BY updated_at DESC").fetchall()
    return {"items": [_project(r) for r in rows]}


@router.get("/apps/invocations")
def invocations(request: Request, q: str = "", offset: int = 0):
    _require_admin(request, "invocations")
    with db() as conn:
        rows = conn.execute("""SELECT i.*,p.title FROM integration_invocations i
            JOIN integration_publications p ON i.publication_id=p.id
            WHERE strpos(lower(p.title || ' ' || i.id), lower(%s))>0
            ORDER BY i.created_at DESC, i.id LIMIT 21 OFFSET %s""", (q[:100], max(0, offset))).fetchall()
    return {"items": rows[:20], "more": len(rows)>20}


@router.get("/apps/{app_id}/eligible")
def eligible(app_id: str, department: str, request: Request):
    _require_admin(request, "publication_scope")
    reader = _reader(app_id, department)
    return {"items": [Document(**d) for d in current_documents() if visible(reader, d)]}


@router.post("/apps/{app_id}/publications")
def create_publication(app_id: str, data: Draft, request: Request):
    admin = _require_admin(request, "publications")
    reader = _reader(app_id, data.department)
    if not data.title.strip() or len({d.filename for d in data.documents}) != len(data.documents):
        raise HTTPException(422, "请填写名称并移除重复资料")
    docs = []
    for d in data.documents:
        row = latest_document_version(d.filename)
        if not visible(reader, row) or row["version"] != d.version or not row.get("storage_path"):
            raise HTTPException(409, "资料已变化，请重新选择")
        docs.append(dict(d.model_dump(), storage_path=row["storage_path"]))
    with db() as conn:
        row = conn.execute("""INSERT INTO integration_publications
            (id, app_id, title, department, channel, documents)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
            ("kb-"+secrets.token_hex(10), app_id, data.title.strip(), data.department, data.channel,
             Jsonb(docs))).fetchone()
    record_audit(admin, "publication:create", "allowed", row["id"])
    return _project(row)


@router.put("/apps/publications/{pub_id}")
def toggle(pub_id: str, data: Change, request: Request):
    admin = _require_admin(request, "publications")
    with db() as conn:
        row = conn.execute("SELECT * FROM integration_publications WHERE id=%s FOR UPDATE",
                           (pub_id,)).fetchone()
        if not row or row["revision"] != data.revision:
            raise HTTPException(409, "该发布已被其他人修改，请重新查看")
        if data.enabled:
            authorized_documents(_reader(row["app_id"], row["department"]), row)
        updated = conn.execute("""UPDATE integration_publications SET enabled=%s,revision=revision+1,
            updated_at=now() WHERE id=%s RETURNING *""", (data.enabled, pub_id)).fetchone()
        conn.execute("DELETE FROM integration_personal_tokens WHERE publication_id=%s", (pub_id,))
    record_audit(admin, "publication:enable" if data.enabled else "publication:disable", "allowed", pub_id)
    return _project(updated)


def employee_scope(pub_id, request):
    person = principal_from_request(request)
    if not person:
        raise HTTPException(401, "请先登录")
    try:
        pub = publication(pub_id)
        reader = effective_reader(application(pub["app_id"]), pub, person)
    except HTTPException as exc:
        record_audit(person, "publication:access", "denied", pub_id, str(exc.detail))
        raise
    return pub, reader


@router.get("/assistants/{pub_id}")
def describe(pub_id: str, request: Request):
    pub, reader = employee_scope(pub_id, request)
    authorized_documents(reader, pub)
    return {"title": pub["title"], "id": pub_id, "revision": pub["revision"]}


@router.get("/assistants/{pub_id}/source")
async def source(pub_id: str, filename: str, version: int, request: Request):
    """Enforce both a current publication grant and normal employee download rights."""
    from starlette.concurrency import run_in_threadpool
    from app.api.v1.chat import get_document_file

    def check():
        pub, reader = employee_scope(pub_id, request)
        if authorized_documents(reader, pub).get(filename) != version:
            raise HTTPException(403, "引用不在发布范围内")

    await run_in_threadpool(check)
    return await get_document_file(filename, request, version_number=version)


@router.post("/assistants/{pub_id}/credential")
def issue(pub_id: str, request: Request, response: Response):
    pub, user = employee_scope(pub_id, request)
    authorized_documents(user, pub)
    value = "ebp_" + secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute("""INSERT INTO integration_personal_tokens
            (digest,publication_id,revision,username,user_id,auth_version,expires_at)
            VALUES (%s,%s,%s,%s,%s,%s,now()+interval '8 hours')
            ON CONFLICT (publication_id,user_id) DO UPDATE
            SET digest=excluded.digest,revision=excluded.revision,auth_version=excluded.auth_version,
                username=excluded.username,expires_at=excluded.expires_at""",
            (token_digest(value), pub_id, pub["revision"], user.username, user.user_id, user.auth_version))
    record_audit(user, "publication:token", "allowed", pub_id)
    response.headers["Cache-Control"] = "no-store"
    return {"token": value, "expires_in": 28800, "model": pub_id}


@router.delete("/assistants/{pub_id}/credential")
def revoke(pub_id: str, request: Request):
    user = principal_from_request(request)
    if not user:
        raise HTTPException(401, "请先登录")
    with db() as conn:
        conn.execute("DELETE FROM integration_personal_tokens WHERE publication_id=%s AND user_id=%s",
                     (pub_id, user.user_id))
    record_audit(user, "publication:revoke_token", "allowed", pub_id)
    return {"revoked": True}
