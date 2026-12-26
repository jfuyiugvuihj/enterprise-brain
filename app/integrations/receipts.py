"""Short PostgreSQL transactions for signed expense events and pull acknowledgements."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from uuid import uuid4

from fastapi import HTTPException
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.agents.contracts import Principal
from app.db.connection import ConnectPolicy, connect_with_policy
from app.integrations.delivery import ReceiptQuery, next_delivery
from app.integrations.mapping import ExpenseEvent, ExpenseMapping, MappingChange


@dataclass(frozen=True)
class Caller:
    principal: Principal
    departments: tuple[str, ...]

    @property
    def app_id(self):
        return self.principal.user_id

    def subject(self, mapping):
        department = mapping["department"]
        if (not mapping["enabled"] or department not in self.departments
                or self.principal.department not in ("", department)):
            raise HTTPException(403, "此连接已停用或超出应用授权范围。")
        return self.principal.model_copy(update={"department": department})


@contextmanager
def _connection():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise HTTPException(503, "业务接入存储尚未配置。")
    try:
        with connect_with_policy(url, policy=ConnectPolicy(connect_timeout=2)) as conn:
            conn.row_factory = dict_row
            yield conn
    except psycopg.Error as exc:
        raise HTTPException(503, "回执存储暂不可用，请先核对原回执。") from exc


def _locked_mapping(conn, app_id, connection_id):
    # Serialise edits, event insertion and acknowledgement, including the first
    # insert where no row exists to lock. Never hold the lock during retrieval.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                 (f"integration:{app_id}:{connection_id}",))
    return conn.execute(
        "SELECT version, mapping, enabled, department FROM integration_expense_mappings "
        "WHERE app_id=%s AND connection_id=%s ORDER BY version DESC LIMIT 1",
        (app_id, connection_id),
    ).fetchone()


def list_mappings(app_id, *, history=False):
    distinct = "" if history else "DISTINCT ON (connection_id)"
    with _connection() as conn:
        return conn.execute(
            f"SELECT {distinct} connection_id,version,enabled,department,mapping "
            "FROM integration_expense_mappings WHERE app_id=%s ORDER BY connection_id, version DESC",
            (app_id,),
        ).fetchall()


def save_mapping(app_id, change: MappingChange, department, actor):
    with _connection() as conn:
        current = _locked_mapping(conn, app_id, change.connection_id)
        if change.version != (current["version"] if current else 0):
            raise HTTPException(409, "连接配置已更新，请重新载入并预览。")
        if current and current["department"] != department:
            raise HTTPException(409, "跨部门接入请使用新的连接编号。")
        return conn.execute(
            "INSERT INTO integration_expense_mappings "
            "(app_id,connection_id,version,enabled,department,mapping,actor) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING connection_id,version,enabled,department,mapping",
            (app_id, change.connection_id, change.version + 1, change.enabled,
             department, Jsonb(change.mapping.model_dump()), actor),
        ).fetchone()


def _public(row):
    return {k: row[k] for k in ("id", "connection_id", "event_id", "source_id", "revision",
                                 "mapping_version", "status", "attempt", "result")}


def _visible(row, principal):
    if not row or row["department"] != principal.department or row["clearance"] > principal.clearance:
        raise HTTPException(404, "未找到可用的回执。")


def _active(conn, caller, connection_id):
    mapping = _locked_mapping(conn, caller.app_id, connection_id)
    if not mapping:
        raise HTTPException(403, "费用连接未启用。")
    from app.integrations.flows import expense_gate
    expense_gate(caller.app_id, connection_id)
    return mapping, caller.subject(mapping)


def receive(caller: Caller, event: ExpenseEvent):
    """Only the inserting caller receives the converted input for the policy lookup."""
    body = json.dumps(event.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = sha256(body.encode()).hexdigest()
    key = (caller.app_id, event.connection_id)
    with _connection() as conn:
        mapping, principal = _active(conn, caller, event.connection_id)
        existing = conn.execute(
            "SELECT * FROM integration_expense_receipts WHERE app_id=%s AND connection_id=%s AND event_id=%s",
            (*key, event.event_id),
        ).fetchone()
        if existing:
            _visible(existing, principal)
            if existing["content_digest"] != digest:
                raise HTTPException(409, "此事件号已有不同内容，请核对原单和修订号。")
            return _public(existing), None, principal
        previous = conn.execute(
            "SELECT revision,status FROM integration_expense_receipts "
            "WHERE app_id=%s AND connection_id=%s AND source_id=%s ORDER BY revision DESC LIMIT 1",
            (*key, event.source_id),
        ).fetchone()
        if previous and previous["revision"] >= event.revision:
            raise HTTPException(409, "原单已有相同或更高修订，请核实最新记录。")
        if previous and previous["status"] == "unknown":
            raise HTTPException(409, "上一修订的写回状态待核实，请先查证原单。")

        try:
            data = ExpenseMapping.model_validate(mapping["mapping"]).convert(event.payload)
        except ValueError as exc:
            raise HTTPException(422, "请核对映射、费用日期、类别、金额及币种。") from exc
        from app.integrations.flows import expense_gate
        expense_gate(caller.app_id, event.connection_id, data)
        if previous:
            conn.execute(
                "UPDATE integration_expense_receipts SET status='superseded',result=NULL,updated_at=now() "
                "WHERE app_id=%s AND connection_id=%s AND source_id=%s AND revision=%s "
                "AND status IN ('received','prechecked','manual_review')",
                (*key, event.source_id, previous["revision"]),
            )
        row = conn.execute(
            "INSERT INTO integration_expense_receipts "
            "(app_id,connection_id,id,event_id,source_id,revision,mapping_version,department,clearance,"
            "content_digest,status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'received') RETURNING *",
            (*key, uuid4().hex, event.event_id, event.source_id, event.revision, mapping["version"],
             principal.department, principal.clearance, digest),
        ).fetchone()
        from .workflows.triggers import expense
        expense(conn,caller,event,mapping)
        return _public(row), data, principal


def reconcile(caller: Caller, request: ReceiptQuery, *, result=None):
    """Recheck current mapping and scope even when returning an existing receipt."""
    with _connection() as conn:
        key = (caller.app_id, request.id)
        link = conn.execute(
            "SELECT connection_id FROM integration_expense_receipts WHERE app_id=%s AND id=%s", key,
        ).fetchone()
        if not link:
            raise HTTPException(404, "未找到可用的回执。")
        mapping, principal = _active(conn, caller, link["connection_id"])
        row = conn.execute(
            "SELECT *, updated_at < now() - interval '5 minutes' AS expired "
            "FROM integration_expense_receipts WHERE app_id=%s AND id=%s", key,
        ).fetchone()
        _visible(row, principal)
        if request.source_id not in (None, row["source_id"]) or request.revision not in (None, row["revision"]):
            raise HTTPException(409, "原单或修订与回执不符。")
        status, attempt = next_delivery(row["status"], row["attempt"], request)
        if status == "received":
            if row["expired"] or row["mapping_version"] != mapping["version"]:
                result = {"manual_review": True, "reason": "等待超时或配置已变更，需人工核对。", "standard": None}
            if result is not None:
                status = "manual_review" if result["manual_review"] else "prechecked"
        if (status, attempt) != (row["status"], row["attempt"]):
            row = conn.execute(
                "UPDATE integration_expense_receipts SET status=%s,attempt=%s,result=%s,updated_at=now() "
                "WHERE app_id=%s AND id=%s RETURNING *",
                (status, attempt, Jsonb(result if row["status"] == "received" else row["result"]), *key),
            ).fetchone()
        return _public(row)
