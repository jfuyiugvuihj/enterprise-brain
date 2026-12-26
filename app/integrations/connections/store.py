"""Each edit produces an isolated draft. Only a tested revision can replace a live one."""
import os
from uuid import uuid4
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from app.integrations.access import db
from app.integrations.flows import authorize
from . import credentials
from .targets import trust


def enabled():
    return os.getenv("EB_CONNECTIONS_ENABLED") == "1"


def check(c):
    if c["kind"]=="http":
        from app.integrations.connectors.http_action import operations
        authorize(c["app_id"],"expense",c["department"])
        operations(c["target"])
        return
    if c["kind"] in ("directory","nextcloud"):
        from app.integrations.access import application
        app=application(c["app_id"])
        if c["department"] not in app.allowed_departments or c["classification"]>app.max_clearance:
            raise HTTPException(403,"目录超出应用的部门或密级范围。")
        trust(c["kind"],c["target"])
        return
    authorize(c["app_id"], "ticket" if c["kind"]=="ticket" else "ledger", c["department"])
    trust(c["kind"], c["target"])


def read(conn, key, lock=False):
    row=conn.execute("SELECT * FROM integration_connections WHERE binding_id=%s" +
                     (" FOR UPDATE" if lock else ""), (key,)).fetchone()
    if not row:
        raise HTTPException(404,"找不到连接。")
    return row


def version(conn, key, rev):
    row=conn.execute("SELECT * FROM integration_connection_versions WHERE binding_id=%s AND revision=%s",
                     (key,rev)).fetchone()
    if not row:
        raise HTTPException(409,"连接版本已变化。")
    return row


def same(row, expected):
    if row["revision"] != expected:
        raise HTTPException(409,"连接已被其他人修改，请重新打开。")


def public(row):
    state = "active" if row["active_revision"] else ("paused" if row["resource"] else "draft")
    return dict(row["config"], binding_id=row["binding_id"], revision=row["revision"],
                active_revision=row["active_revision"],has_credential=True,state=state,
                tested_at=row["tested_at"],last_success=row["last_success"],
                resource=row["resource"], active_name=row["active_name"],dependencies=row["dependencies"])


def items(conn, key=None):
    rows=conn.execute("""SELECT c.*,v.config,g.resource,a.config->>'name' AS active_name,
        (SELECT count(*) FROM (SELECT DISTINCT ON (id) enabled FROM integration_flows
         WHERE source=c.binding_id ORDER BY id,version DESC) s WHERE enabled) +
        (SELECT count(*) FROM integration_graph_versions p JOIN integration_graphs h ON h.id=p.id AND h.active=p.version
         WHERE p.dependencies->>'source'=c.binding_id OR p.dependencies->'notify'->>'id'=c.binding_id) AS dependencies
        FROM integration_connections c JOIN integration_connection_versions v USING(binding_id,revision)
        LEFT JOIN integration_connection_grants g USING(binding_id)
        LEFT JOIN integration_connection_versions a ON (a.binding_id,a.revision)=(c.binding_id,c.active_revision)
        WHERE NOT EXISTS (SELECT 1 FROM integration_legacy_bindings b WHERE b.binding_id=c.binding_id AND NOT b.managed)
          AND (%s::text IS NULL OR c.binding_id=%s) ORDER BY c.changed_at DESC,c.binding_id""",(key,key)).fetchall()
    return [public(r) for r in rows]


def save(key, expected, config, secret, actor):
    check(config)
    with db() as conn:
        if key is None:
            key="uc"+uuid4().hex
            conn.execute("INSERT INTO integration_connections(binding_id) VALUES(%s)",(key,))
        row=read(conn,key,True)
        same(row,expected)
        if expected:
            if conn.execute("SELECT 1 FROM integration_legacy_bindings WHERE binding_id=%s AND NOT managed",(key,)).fetchone():
                raise HTTPException(409,"此来源已切回旧配置。")
            previous=version(conn,key,expected)["config"]
            if previous["kind"]!=config["kind"]:
                raise HTTPException(409,"不能更换连接类型，请另建连接。")
            if previous["kind"] in ("directory","nextcloud") and previous!=config and row["active_revision"]:
                raise HTTPException(409,"已启用目录只能换密，请为新范围创建独立连接。")
        if not secret:
            if not expected:
                raise HTTPException(422,"首次接入需要提供凭据。")
            old=version(conn,key,expected)
            if old["config"] != config:
                raise HTTPException(422,"更改连接配置需重新提供凭据。")
            secret=credentials.reveal(key,old["encrypted"])
        rev=expected+1
        conn.execute("""INSERT INTO integration_connection_versions(binding_id,revision,config,encrypted,actor)
                      VALUES (%s,%s,%s,%s,%s)""",(key,rev,Jsonb(config),credentials.seal(key,secret),actor))
        conn.execute("UPDATE integration_connections SET revision=%s,tested_at=NULL,changed_at=now() WHERE binding_id=%s",(rev,key))
        return items(conn,key)[0]


def prove(key, rev, actor):
    from .probe import probe
    with db() as conn:
        same(read(conn,key),rev)
        row=version(conn,key,rev)
    check(row["config"])
    resources=probe(key,row["config"],credentials.reveal(key,row["encrypted"]))
    proof=uuid4().hex
    with db() as conn:
        same(read(conn,key,True),rev)
        conn.execute("DELETE FROM integration_connection_tests WHERE expires_at<=now() OR binding_id=%s",(key,))
        conn.execute("""INSERT INTO integration_connection_tests(test_id,binding_id,revision,actor,resources)
                        VALUES(%s,%s,%s,%s,%s)""",(proof,key,rev,actor,Jsonb(resources)))
        conn.execute("UPDATE integration_connections SET tested_at=now() WHERE binding_id=%s",(key,))
    return dict(test_id=proof,resources=resources)


def switch(key, data, actor, pause=False):
    rev=data.expected_revision
    with db() as conn:
        same(read(conn,key,True),rev)
        if conn.execute("SELECT 1 FROM integration_legacy_bindings WHERE binding_id=%s AND NOT managed",(key,)).fetchone():
            raise HTTPException(409,"此来源已切回旧配置。")
        if pause:
            # Re-enabling the same credential must never resurrect a publication or an old trial.
            conn.execute("""DELETE FROM integration_graph_trials WHERE dependencies->>'source'=%s
                          OR dependencies->'notify'->>'id'=%s""",(key,key))
            conn.execute("""WITH stopped AS (
                UPDATE integration_graphs g SET active=NULL FROM integration_graph_versions v
                WHERE g.id=v.id AND g.active=v.version AND
                (v.dependencies->>'source'=%s OR v.dependencies->'notify'->>'id'=%s) RETURNING g.id)
                UPDATE integration_triggers SET enabled=false WHERE workflow IN (SELECT id FROM stopped)""",(key,key))
            conn.execute("UPDATE integration_directories SET enabled=false,revision=revision+1 WHERE source_id=%s AND enabled",(key,))
        if not pause:
            c=version(conn,key,rev)["config"]
            check(c)
            proof=conn.execute("""SELECT resources FROM integration_connection_tests
                WHERE binding_id=%s AND revision=%s AND actor=%s AND test_id=%s AND expires_at>now()""",
                (key,rev,actor,data.test_id)).fetchone()
            choice=next((r for r in proof["resources"] if r["id"]==data.resource),None) if proof else None
            if not choice:
                raise HTTPException(409,"请先用当前账号试连并选择已授权资源。")
            conn.execute("""INSERT INTO integration_connection_grants VALUES(%s,%s,%s)
                ON CONFLICT(binding_id) DO UPDATE SET revision=excluded.revision,resource=excluded.resource""",
                (key,rev,Jsonb(choice)))
        conn.execute("DELETE FROM integration_connection_tests WHERE binding_id=%s",(key,))
        conn.execute("""UPDATE integration_connections SET active_revision=%s,changed_at=now(),last_success=NULL
                        WHERE binding_id=%s""",(None if pause else rev,key))
        return items(conn,key)[0]


def live(kinds, key=None):
    if not enabled():
        return []
    with db() as conn:
        return conn.execute("""SELECT v.binding_id,v.config,v.revision,g.resource FROM integration_connections c
             JOIN integration_connection_grants g ON (g.binding_id,g.revision)=(c.binding_id,c.active_revision)
             JOIN integration_connection_versions v ON (v.binding_id,v.revision)=(g.binding_id,g.revision)
             WHERE v.config->>'kind'=ANY(%s) AND (%s::text IS NULL OR c.binding_id=%s)""",
             (list(kinds),key,key)).fetchall()


def get_secret(key, rev):
    with db() as conn:
        if not enabled() or read(conn,key)["active_revision"]!=rev:
            raise HTTPException(403,"连接已停止，请重新核对。")
        row=version(conn,key,rev)
    check(row["config"])
    return credentials.reveal(key,row["encrypted"])


def success(key,rev):
    with db() as conn:
        updated=conn.execute("UPDATE integration_connections SET last_success=now() WHERE binding_id=%s AND active_revision=%s",(key,rev))
        if not updated.rowcount:
            raise HTTPException(409,"连接在操作过程中发生变化，请核对原单。")
