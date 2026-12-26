"""Constrain each channel to a live application, employee and explicit document set."""
import hashlib
import os

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from contextlib import contextmanager

from app.db.connection import ConnectPolicy, connect_with_policy

from app.agents.contracts import Principal
from app.common import auth
from app.common.departments import canonical_department
from app.common.monitoring import ProductionReadOnlyProtection
from app.common.open_platform import _application_for_access, _current_store, open_audit_principal
from app.common.permissions import ACTION_VIEW
from app.common.policy import authorization_decision
from app.documents.catalog import latest_document_version
from app.rag.filters import resolve_document_retrieval_scope

ASK = "knowledge.ask"


@contextmanager
def db():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(503, "发布存储未配置")
    try:
        with connect_with_policy(url, policy=ConnectPolicy(connect_timeout=4)) as conn:
            conn.row_factory = dict_row
            yield conn
    except psycopg.Error as exc:
        raise HTTPException(503, "助手存储暂不可用") from exc


def token_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def application(app_id):
    try:
        app = _application_for_access(app_id, _current_store())
    except ProductionReadOnlyProtection as exc:
        raise HTTPException(503, "授权存储不可用") from exc
    if not app or not app.enabled or ASK not in app.allowed_actions:
        raise HTTPException(403, "应用未获知识问答授权或已停用")
    return app


def effective_reader(app, pub, employee):
    dept = canonical_department(pub["department"])
    if (not app.enabled or app.app_id != pub["app_id"] or not pub["enabled"]
            or ASK not in app.allowed_actions or not dept
            or dept not in {canonical_department(d) for d in app.allowed_departments}):
        raise HTTPException(403, "发布范围已失效")
    if employee is None:
        if pub["channel"] != "service":
            raise HTTPException(403, "此助手需要员工登录")
        reader = Principal.from_user({"id": "open-app:" + app.app_id, "role": "staff",
                                      "username": "open-app:" + app.app_id, "department": dept})
    else:
        memberships = {canonical_department(d) for d in [employee.department, *employee.department_ids]}
        if (pub["channel"] != "employee" or employee.status != "active" or dept not in memberships
                or employee.clearance < 1 or not employee.user_id):
            raise HTTPException(403, "该账号不属于发布范围")
        # Reject missing read permission even for a custom role. Never inherit an admin override.
        if ACTION_VIEW not in employee.permissions:
            raise HTTPException(403, "未授予资料查看权限")
        reader = employee.model_copy(update={"roles": ["staff"], "department": dept,
            "department_ids": [], "is_system": False, "clearance": 1,
            "permissions": [ACTION_VIEW]})
    # Reuse the signed API's registered ceiling. Publications only expose tier 1.
    subject = open_audit_principal(reader, vars(app))
    return subject.model_copy(update={"clearance": min(subject.clearance, 1)})


def publication(pub_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM integration_publications WHERE id=%s", (pub_id,)).fetchone()
    if not row or not row["enabled"]:
        raise HTTPException(403, "知识助手未启用或已停用")
    return row


def visible(reader, doc):
    return (doc and doc.get("index_status") == "indexed" and doc.get("parse_status") == "ready"
            and resolve_document_retrieval_scope(reader).allows(doc)
            and authorization_decision(reader, dict(doc, resource_type="document"), action=ACTION_VIEW,
                                       require_resource_scope=True).allowed)


def authorized_documents(reader, pub):
    # Pin the exact edition selected by the administrator. A replaced file must be reviewed.
    docs = {}
    for item in pub["documents"]:
        row = latest_document_version(item["filename"])
        if (not visible(reader, row) or row["version"] != item["version"]
                or row.get("storage_path") != item["storage_path"]):
            raise HTTPException(403, "资料已换版、不可用或权限变更，请管理员重新发布")
        docs[item["filename"]] = item["version"]
    if not docs:
        raise HTTPException(403, "没有可用资料")
    return docs


def personal_identity(token):
    if not token.startswith("ebp_") or len(token) > 128:
        raise HTTPException(401, "请提供个人接入凭证")
    with db() as conn:
        binding = conn.execute("""SELECT t.* FROM integration_personal_tokens t
            JOIN integration_publications p ON p.id=t.publication_id AND p.revision=t.revision
            WHERE t.digest=%s AND t.expires_at>now() AND p.enabled""", (token_digest(token),)).fetchone()
    if not binding:
        raise HTTPException(401, "个人凭证已失效")
    user = auth.get_user(binding["username"])
    person = Principal.from_user(user) if user else None
    if (not person or person.status != "active" or person.user_id != binding["user_id"]
            or person.auth_version != binding["auth_version"]):
        raise HTTPException(401, "请重新验证账号")
    pub = publication(binding["publication_id"])
    if pub["revision"] != binding["revision"]:
        raise HTTPException(401, "发布已变更")
    return pub, effective_reader(application(pub["app_id"]), pub, person)


def log_call(request_id, pub, reader, outcome):
    with db() as conn:
        conn.execute("""INSERT INTO integration_invocations(id,publication_id,actor,outcome)
            VALUES (%s,%s,%s,%s)""", (request_id, pub["id"], reader.user_id, outcome))
