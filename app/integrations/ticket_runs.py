"""Separate a read-only preview from the operator's explicit internal-note action."""
import hashlib
from fastapi import HTTPException
from . import access, knowledge
from .flows import sources
from .connectors import zammad


def suggestion(ticket_id, resolve, *, flow=None, review=None, after=None):
    config, _, package = resolve()
    spec = sources("ticket")[config["source"]]
    revision = package["installed"]["revision"]

    def guard():
        actual, app, installed = resolve()
        if (config != actual or installed["installed"]["revision"] != revision
                or sources("ticket").get(spec.key) != spec):
            raise HTTPException(403, "工单接入授权已变化。")
        pub = access.publication(config["publication"])
        reader = access.effective_reader(app, pub, None)
        access.authorized_documents(reader, pub)
        return pub, reader

    pub, reader = guard()
    if not ticket_id:
        raise HTTPException(422, "请选择一张已授权的工单。")
    try:
        ticket = zammad.fetch(spec, ticket_id)
    except Exception:
        raise HTTPException(409, "无法确认工单组或客户来信，未写入建议。") from None
    fingerprint = hashlib.sha256(ticket["question"].encode()).hexdigest()
    if flow is not None:
        if (not review or review["ticket_id"] != ticket_id or review["fingerprint"] != fingerprint
                or review["article_id"] != ticket["article_id"]):
            raise HTTPException(409, "客户来信已变化，请重新试运行。")
        return _write(spec, ticket_id, flow, guard, review)
    if after:
        after("ticket.received")
    try:
        result = knowledge.answer(ticket["question"], pub, reader, guard)
    except HTTPException as exc:
        if exc.status_code == 503:
            message = exc.detail["message"] if isinstance(exc.detail, dict) else "资料或本地模型暂不可用，请稍后重新试运行。"
            raise HTTPException(503, "未写入内部备注。" + message) from None
        raise
    if not result["citations"] or result["status"] != "answered":
        raise HTTPException(409, "没有可核对的依据，未写入建议。")
    ref = "、".join(f"《{c['filename']}》第{c['version']}版" for c in result["citations"])
    note = result["answer"]
    if len(note) > package["limit"]:
        raise HTTPException(409, "建议超过本版字数上限，请人工核对。")
    return dict(suggestion=note, reference=ref, status="preview", ticket_id=ticket_id,
                article_id=ticket["article_id"], fingerprint=fingerprint)


def _write(spec, ticket_id, flow, guard, review):
    key = (spec.key, ticket_id, review["article_id"])
    guard()
    with access.db() as conn:
        created = conn.execute("""INSERT INTO integration_ticket_runs
            (source,ticket_id,article_id,flow_id,version,state) VALUES (%s,%s,%s,%s,%s,'pending')
            ON CONFLICT DO NOTHING RETURNING state""", (*key, flow["id"], flow["version"])).fetchone()
        if not created:
            row = conn.execute("""SELECT state FROM integration_ticket_runs
                WHERE source=%s AND ticket_id=%s AND article_id=%s""", key).fetchone()
            if row["state"] == "written":
                return {"status": "already_written"}
            raise HTTPException(409, "上次写入未确认，请先在原工单核对，不会重复写入。")
    try:
        guard()
        sent = zammad.deliver(spec, ticket_id, review["article_id"], review["suggestion"], review["reference"])
        if sent["status"] not in ("written", "already_written"):
            raise ValueError
    except Exception:
        raise HTTPException(409, "未确认内部备注，请在原工单核对。") from None
    with access.db() as conn:
        conn.execute("""UPDATE integration_ticket_runs SET state='written',changed_at=now()
            WHERE source=%s AND ticket_id=%s AND article_id=%s""", key)
    guard()
    return {"status": sent["status"],"article_id":sent.get("article_id")}
