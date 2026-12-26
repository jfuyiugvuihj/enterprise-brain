"""Management operates on known source identifiers, never user-supplied filesystem paths."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.api.v1.open_platform import _require_admin
from app.common.audit import record_audit
from app.integrations.access import db
from app.integrations.sources.files import configured, directory
from app.integrations.sources.sync import scan
from app.integrations.sources.nextcloud import Client

router = APIRouter()


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["enable", "pause", "sync"]
    revision: int


def _item(source):
    with db() as conn:
        state = conn.execute("SELECT * FROM integration_directories WHERE source_id=%s",
                             (source.key,)).fetchone()
        files = conn.execute("""SELECT filename,basename,state,version,updated_at,
            CASE WHEN remote_etag IS NOT NULL THEN inode END AS remote_id
            FROM integration_directory_files WHERE source_id=%s ORDER BY updated_at DESC, filename""",
            (source.key,)).fetchall()
    if state and state["scope"] != source.scope:
        return dict(id=source.key, name=source.name, department=source.department,
                    classification=source.classification, enabled=False, locked=True,
                    issue="授权范围已变化，请为该目录分配新的来源编号。", files=[])
    enabled = bool(state and state["enabled"])
    issue = state["issue"] if enabled else ""
    if not source.nextcloud:
        try:
            with directory(source):
                pass
        except OSError:
            issue = "无法读取原目录，请确认挂载为只读。"
    return dict(id=source.key, name=source.name, department=source.department,
                classification=source.classification, enabled=enabled, files=files,
                cloud=bool(source.nextcloud),
                folder=source.nextcloud.folder if source.nextcloud else None,
                scan_mode=state["scan_mode"] if state else None,
                revision=state["revision"] if state else 0, issue=issue,
                last_success=state["last_success"] if state else None,
                last_scan=state["last_scan"] if state else None)


@router.get("/apps/directories/availability")
def availability(request: Request):
    """Summarize only the currently authorized, scoped directory revisions."""
    from app.common import auth
    actor = _require_admin(request, "directory_sync")
    if not actor or actor.status != "active" or not auth.principal_is_current(actor):
        return {}
    sources = {key: source for key, source in configured().items()
               if source.department in (actor.department, *actor.department_ids)
               and source.classification <= actor.clearance}
    if not sources:
        return {"directory": "missing"}
    with db() as conn:
        states = conn.execute(
            "SELECT source_id,scope,enabled,issue,revision,last_success,last_scan "
            "FROM integration_directories WHERE source_id=ANY(%s)", (list(sources),)
        ).fetchall()
        counts = conn.execute("""SELECT source_id,count(*) AS count FROM integration_directory_files
            WHERE source_id=ANY(%s) AND state='ready' GROUP BY source_id""",
            (list(sources),)).fetchall()
    ready = {r["source_id"]: r["count"] for r in counts}
    by_id = {r["source_id"]: r for r in states}
    result = {"directory": "configured", "directory_recent": None}
    for key, source in sources.items():
        row = by_id.get(key)
        if not row or source.scope != row["scope"]:
            if result["directory"] != "enabled":
                result["directory"] = "check"
            continue
        if not row["enabled"]:
            continue
        if row["issue"]:
            if row["last_scan"] and (not result["directory_recent"] or row["last_scan"] > result["directory_recent"]["at"]):
                result["directory_recent"] = dict(state="failed", at=row["last_scan"], version=row["revision"], name=source.name)
            if result["directory"] != "enabled":
                result["directory"] = "check"
            continue
        result["directory"] = "enabled"
        if row["last_success"]:
            recent = dict(state="completed", at=row["last_success"], version=row["revision"],
                          count=ready.get(key, 0), name=source.name)
            if not result["directory_recent"] or recent["at"] > result["directory_recent"]["at"]:
                result["directory_recent"] = recent
    return result


@router.get("/apps/directories")
def directories(request: Request):
    _require_admin(request, "directory_sync")
    return {"items": [_item(source) for source in configured().values()]}


@router.post("/apps/directories/{source_id}")
def control(source_id: str, data: Operation, request: Request):
    actor = _require_admin(request, "directory_sync")
    source = configured().get(source_id)
    if not source:
        raise HTTPException(404, "未配置此目录。")
    cloud_id = None
    if data.action == "enable":
        try:
            if source.nextcloud:
                with Client(source) as client:
                    cloud_id = client.listing()[""].file_id
            else:
                with directory(source):
                    pass
        except (OSError, ValueError) as exc:
            if source.nextcloud:
                raise HTTPException(409, "无法验证网盘只读共享。请检查连接、证书和共享权限。") from exc
            raise HTTPException(409, "请先检查只读挂载和访问权限。") from exc
    with db() as conn:
        conn.execute("""INSERT INTO integration_directories (source_id,scope,revision)
                        VALUES (%s,%s,0) ON CONFLICT DO NOTHING""", (source_id, source.scope))
        row = conn.execute("SELECT * FROM integration_directories WHERE source_id=%s FOR UPDATE",
                           (source_id,)).fetchone()
        if row["scope"] != source.scope or row["revision"] != data.revision:
            raise HTTPException(409, "目录或授权已变化，请刷新确认。")
        if cloud_id and row["cloud_id"] and row["cloud_id"] != cloud_id:
            raise HTTPException(409, "网盘目录已被替换，请为新目录单独授权。")
        if data.action != "sync":
            conn.execute("""UPDATE integration_directories SET enabled=%s,revision=revision+1,
                            last_success=NULL,
                            cloud_id=COALESCE(cloud_id,%s)
                            WHERE source_id=%s""", (data.action == "enable", cloud_id, source_id))
        elif not row["enabled"]:
            raise HTTPException(409, "目录已暂停。")
    record_audit(actor, "directory:" + data.action, "allowed", source_id)
    if data.action != "pause":
        scan(source)
    return _item(source)
