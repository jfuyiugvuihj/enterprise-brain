"""Risk checks and follow-ups derived from the immutable audit journal."""
from datetime import timedelta
from app.common import audit
from app.storage.persistence import PostgresPersistenceAdapter

# A download authorization is not proof of a transfer.
TITLES = {
    "document_visibility_updated": "资料共享范围变更",
    "role_updated": "账号角色变更",
    "user_job_role_assigned": "员工岗位变更",
    "user_department_memberships_changed": "部门归属变更",
    "expense_approval_grant_updated": "审批权限变更",
    "expense_approval_process_updated": "审批流程变更",
    "expense_approval_department_reviewer_updated": "部门一审人变更",
}
STATES = {"pending": "待核实", "normal": "已核实正常", "resolved": "已处理"}
REVIEW = "audit:review"


class Changed(Exception):
    pass


class Missing(Exception):
    pass


def store():
    audit._ensure_storage()
    if not isinstance(audit._persistence, PostgresPersistenceAdapter):
        raise RuntimeError("Persistent audit history required")
    return audit._persistence


def evidence(conn, row):
    if row["outcome"] not in {"allowed", "completed", "succeeded"}:
        return ""
    if row["action"] == "users:manage":
        return TITLES.get(row["reason"], "")
    after = row.get("after_summary") or {}
    if row["action"] == "resource:delete" and after.get("deleted") is True:
        if after.get("versions_before") is not None:
            return "文档已删除，涉及 " + str(after["versions_before"]) + " 个版本"
        if row["reason"] == "dataset_deleted":
            return "经营数据表已删除"
    if row["action"] == "resource:download":
        count = conn.execute("""
            SELECT count(DISTINCT resource) FROM audit_events
            WHERE actor_username=%s AND action='resource:download' AND outcome='allowed'
              AND resource<>'' AND created_at BETWEEN %s::timestamptz - interval '10 minutes'
              AND %s::timestamptz""", (row["username"], row["created_at"], row["created_at"])).fetchone()[0]
        if count >= 3:
            return f"截至本次操作，10 分钟内有 {count} 个不同对象获准下载。不能据此确认文件已下载。"
    return ""


def pending():
    # Only the most recent decision for each original event can generate a reminder.
    with store().connection_factory() as conn:
        rows = conn.execute("""
            SELECT r.resource, r.event_id, r.created_at, r.after_summary->>'title',
                   a.actor_username, a.resource
            FROM (SELECT DISTINCT ON (resource) resource, event_id, created_at, after_summary
                  FROM audit_events WHERE action='audit:review'
                  ORDER BY resource, created_at DESC, event_id DESC) r
            JOIN audit_events a ON a.event_id=r.resource
            WHERE r.after_summary->>'status'='pending'
            ORDER BY r.created_at DESC, r.event_id DESC""").fetchall()
    return [dict(event_id=key, revision=rev, created_at=stamp.isoformat(),
                 title=title, actor=actor, resource=resource) for key, rev, stamp, title, actor, resource in rows]


def review(event_id, principal=None, decision=None):
    db = store()
    appended = None
    with db.connection_factory() as conn:
        # Concurrent decisions serialize on the original event. Never update that row.
        sql = "SELECT * FROM audit_events WHERE event_id=%s"
        cursor = conn.execute(sql + (" FOR UPDATE" if decision else ""), (event_id,))
        record = cursor.fetchone()
        if not record:
            raise Missing
        original = audit._from_durable_record(dict(zip((c.name for c in cursor.description), record)))
        history = conn.execute("""
            SELECT event_id, actor_username, created_at, after_summary
            FROM audit_events WHERE action='audit:review' AND resource=%s
            ORDER BY created_at DESC, event_id DESC""", (event_id,)).fetchall()
        # Retain the original reason if older grants have since aged out.
        title = history[0][3]["title"] if history else evidence(conn, original)
        if not title:
            raise Missing
        if decision:
            version = history[0][0] if history else ""
            previous = history[0][3]["status"] if history else ""
            if version != decision.revision or (previous == "pending" and decision.status == "pending"):
                raise Changed
            if not previous and decision.status == "resolved":
                raise Changed
            details = dict(status=decision.status, note=decision.note.strip(), title=title,
                           previous=version, original=event_id)
            appended = audit._new_event(principal, REVIEW, "completed", event_id,
                                        "audit_review_recorded", before_summary={"status": previous},
                                        after_summary=details)
            with audit._lock:
                at = audit._allocate_timestamp_locked()
            if history:
                at = max(at, history[0][2] + timedelta(microseconds=1))
            appended["timestamp"] = appended["created_at"] = audit._iso(at)
            appended["expires_at"] = audit._iso(at + timedelta(days=appended["retention_days"]))
            definition, values = db._prepare(audit.AUDIT_COLLECTION, appended["event_id"], audit._durable_record(appended))
            query, params = db._statement(definition, values, overwrite=False)
            if conn.execute(query, params).rowcount != 1:
                raise Changed
            history.insert(0, (appended["event_id"], principal.username, at, appended["after_summary"]))
    if appended:
        with audit._lock:
            if audit._view_ready:
                appended.update(persisted=True, storage_mode=audit._mode())
                audit._events.append(appended)
                del audit._events[:-audit.MAX_VIEW_EVENTS]
    return {"event": original, "title": title, "history": [
        dict(revision=key, actor=actor, created_at=stamp.isoformat(), status=data["status"],
             label=STATES[data["status"]], note=data["note"]) for key, actor, stamp, data in history
    ]}

