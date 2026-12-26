"""A user explicitly shares one cited answer. Reviewers publish a separate, versioned answer."""
import hashlib
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.feedback import _connect, _principal_or_401, _principal_username, _visibility_decision
from app.common.auth import principal_current_reason
from app.common.permissions import ACTION_VIEW
from app.common.policy import is_administrator
from app.documents.catalog import list_document_versions

router = APIRouter(prefix="/feedback/answers")
_JOIN = """ FROM answer_corrections c LEFT JOIN answer_publications p
    ON p.correction_id=c.id AND p.revision=c.revision """
_SELECT = """SELECT c.*,p.answer,p.aliases,p.version,p.stamp,p.reviewer,p.published_at""" + _JOIN


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    session_id: str = Field(min_length=1, max_length=160)
    turn_id: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1, max_length=300)


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0)
    stamp: str = Field(min_length=64, max_length=64)
    answer: str = Field(min_length=1, max_length=1000)
    aliases: list[str] = Field(max_length=10)
    checked: Literal[True]
    reviewed_ids: list[int] | None = None


def _actor(request, admin=False):
    principal = _principal_or_401(request)
    if principal_current_reason(principal) or (admin and not is_administrator(principal)):
        raise HTTPException(403, "permission_denied")
    return principal


def question_text(raw):
    return re.sub(r"^仅依据以下文件(?:《[^》\r\n]+》)+回答：\r?\n", "", raw).strip()


def phrase(raw):
    # Preserve numbers, case, negation, internal spaces and punctuation in identifiers.
    return raw.strip().rstrip("？?。").strip()


def _stamp(row):
    identity = (row["filename"], row["version"], row.get("created_at"), row.get("storage_path"))
    return hashlib.sha256(repr(identity).encode()).hexdigest()


def _versions(principal, row, catalog):
    name = row["filename"]
    if name not in catalog:
        catalog[name] = list_document_versions(name)
    versions = catalog[name]
    old = next((v for v in versions if v["version"] == row["original_version"]), None)
    if not old or _stamp(old) != row["original_stamp"]:
        return None
    if not all(_visibility_decision(principal, name, v)[0] for v in (old, versions[0])):
        return None
    return old, versions[0]


def _state(row, current):
    if not row["revision"]:
        return "pending"
    return "published" if row["stamp"] == _stamp(current) else "stale"


def _group_key(row):
    return row["filename"], row["original_stamp"], row["original_version"], phrase(row["question"])


def _review_group(cur, row):
    # Only merge feedback on the exact document instance and normalized question.
    # Keep one publication owner even when a later report reopens the review.
    candidates = cur.execute(_SELECT + """
        WHERE c.filename=%s AND c.original_stamp=%s AND c.original_version=%s
        ORDER BY c.id""", (row["filename"], row["original_stamp"], row["original_version"])).fetchall()
    return [candidate for candidate in candidates if _group_key(candidate) == _group_key(row)]


@router.post("")
def report_answer(request: Request, report: Report):
    from app.api.v1 import chat
    actor = _actor(request)
    chat._authorize_session_request(request, report.session_id)
    history, _ = chat._history_scope_face(chat._get_session_messages(report.session_id), actor, report.session_id)
    for i, item in enumerate(history):
        if item.get("role") == "assistant" and item.get("request_id") == report.turn_id:
            break
    else:
        raise HTTPException(404, "resource_not_found")
    sources = {(s["source"], int(s["document_version_id"])) for s in item.get("sources", [])}
    if not i or history[i-1]["role"] != "user" or len(sources) != 1 or item.get("answer_withheld"):
        raise HTTPException(409, "unavailable_turn")
    name, number = sources.pop()
    if not name.lower().endswith((".txt", ".docx", ".md", ".pdf")):
        raise HTTPException(409, "unavailable_turn")
    original = chat._document_version_for_read(request, name, ACTION_VIEW, "", number)
    question = question_text(history[i-1]["content"])
    if not phrase(question) or len(question) > 500:
        raise HTTPException(422, "question_too_long")
    with _connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('answer_publications'))")
        conn.execute("""INSERT INTO answer_corrections
            (reporter,session_id,turn_id,question,original_answer,reason,filename,original_version,original_stamp)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (reporter,session_id,turn_id) DO NOTHING""",
            (_principal_username(actor), report.session_id, report.turn_id, question,
             item["content"], report.reason, name, number, _stamp(original)))
    return {"received": True}


@router.get("")
def list_answers(request: Request, session_id: str = ""):
    from app.api.v1 import chat
    actor = _actor(request, admin=not session_id)
    if session_id:
        chat._authorize_session_request(request, session_id)
    sql = _SELECT
    params = ()
    if session_id:
        sql += " WHERE reporter=%s AND session_id=%s"
        params = (_principal_username(actor), session_id)
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(sql + " ORDER BY c.updated_at DESC,c.id DESC", params).fetchall()
    result, catalog, groups = [], {}, {}
    for row in rows:
        pair = _versions(actor, row, catalog)
        if not pair:
            continue
        state = _state(row, pair[1])
        if session_id:
            result.append(dict(turn_id=row["turn_id"], state=state, version=row["version"],
                               answer=row["answer"] if state == "published" else None))
            continue
        group = groups.setdefault(_group_key(row), dict(
            id=row["id"], state=state, question=row["question"], filename=row["filename"],
            original_version=row["original_version"], current_version=pair[1]["version"],
            updated_at=row["updated_at"], count=0))
        group["count"] += 1
        group["id"] = min(group["id"], row["id"])
        if state == "pending":
            group["state"] = "pending"
    if not session_id:
        result = list(groups.values())
    return {"items": result}


def _require_pair(actor, row):
    pair = _versions(actor, row, {}) if row else None
    if not pair:
        raise HTTPException(404, "resource_not_found")
    return pair


@router.get("/{item_id}")
def answer_detail(request: Request, item_id: int):
    from app.api.v1 import chat
    from app.documents.preview import MAX_PREVIEW_CHARS, build_document_preview
    from app.rag.loader import load_pdf
    actor = _actor(request, admin=True)
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(_SELECT + " WHERE c.id=%s", (item_id,)).fetchone()
        original, current = _require_pair(actor, row)
        group = _review_group(cur, row)
        row = group[0]
    previews = {}
    for version in (original, current):
        number = version["version"]
        if number in previews:
            continue
        checked = chat._document_version_for_read(request, row["filename"], ACTION_VIEW, "", number)
        if _stamp(checked) != _stamp(version):
            raise HTTPException(409, "version_changed")
        preview = build_document_preview(chat._document_storage_path(checked), row["filename"],
                                         principal=actor, version=checked)
        if preview.get("kind") == "pdf":
            text = load_pdf(chat._document_storage_path(checked), enable_ocr=False)
            preview = {"text": text[:MAX_PREVIEW_CHARS], "truncated": len(text) > MAX_PREVIEW_CHARS}
        previews[number] = {"text": preview.get("text") or "", "truncated": bool(preview.get("truncated"))}
    return {**{key: row[key] for key in ("id", "question", "original_answer", "reason", "filename",
             "original_version", "answer", "aliases", "revision", "version", "reviewer", "published_at")},
            "reports": [{key: item[key] for key in ("id", "original_answer", "reason")} for item in group],
            "state": "pending" if any(not item["revision"] for item in group) else _state(row, current),
            "stamp": _stamp(current),
            "current_version": current["version"], "previews": previews}


@router.post("/{item_id}/publish")
def publish_answer(request: Request, item_id: int, edit: Publication):
    actor = _actor(request, admin=True)
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('answer_publications'))")
        row = cur.execute(_SELECT + " WHERE c.id=%s FOR UPDATE OF c", (item_id,)).fetchone()
        _, current = _require_pair(actor, row)
        group = _review_group(cur, row)
        if (row["revision"] != edit.revision or _stamp(current) != edit.stamp
                or group[0]["id"] != item_id
                or (edit.reviewed_ids or [item_id]) != [item["id"] for item in group]):
            raise HTTPException(409, "version_changed")
        keys = [phrase(s) for s in [row["question"], *edit.aliases]]
        if any(not k or len(k) > 500 or "\x00" in k for k in keys) or len(set(keys)) != len(keys):
            raise HTTPException(422, "invalid_alias")
        ids = [item["id"] for item in group]
        if cur.execute("SELECT 1" + _JOIN + " WHERE c.id<>ALL(%s) AND c.filename=%s AND p.stamp=%s AND p.phrases && %s::text[]",
                       (ids, row["filename"], edit.stamp, keys)).fetchone():
            raise HTTPException(409, "duplicate_phrase")
        # Each reporter sees the receipt on their own turn. Only the canonical
        # row participates in future lookups, preventing an ambiguous match.
        cur.execute("""INSERT INTO answer_publications
                    (correction_id,revision,reviewer,answer,aliases,phrases,version,stamp)
                    SELECT id, revision + 1, %s, %s, %s, CASE WHEN id=%s THEN %s::text[] ELSE '{}'::text[] END, %s, %s
                    FROM answer_corrections WHERE id=ANY(%s)""",
                    (_principal_username(actor), edit.answer, edit.aliases, item_id, keys, current["version"], edit.stamp, ids))
        cur.execute("UPDATE answer_corrections SET revision=revision+1,updated_at=now() WHERE id=ANY(%s)", (ids,))
    return {"state": "published", "version": current["version"]}


def reviewed_answer(principal, message, selected):
    """Return a single current match. Ambiguous, inaccessible or stale matches bypass the cache."""
    key = phrase(question_text(message))
    if not key or "\x00" in key or len(key) > 500 or len(selected) > 1:
        return False, None
    with _connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(_SELECT + " WHERE p.phrases @> %s::text[]", ([key],)).fetchall()
    candidates = [r for r in rows if not selected or r["filename"] in selected]
    if not candidates or principal_current_reason(principal):
        return bool(candidates), None
    matches = []
    for row in candidates:
        pair = _versions(principal, row, {})
        if not pair or _state(row, pair[1]) != "published":
            continue
        latest = pair[1]
        name, number = row["filename"], row["version"]
        source = {k: latest.get(k) for k in ("classification", "department", "visibility")}
        source.update(source=name, document_version_id=str(number), source_id=f"{name}#version={number}")
        text = f"经人工核实 · 《{name}》第 {number} 版\n\n{row['answer']}"
        matches.append((text, {name: source}))
    return True, matches[0] if len(matches) == 1 else None
