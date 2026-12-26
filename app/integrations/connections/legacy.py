"""Explicit cutover preserving legacy keys and delivery receipts."""
from pathlib import Path
import hmac
import os
from fastapi import HTTPException
from app.integrations.access import db
from . import store,credentials
from .probe import probe


def filtered(raw,family):
    if not raw or not (store.enabled() or os.getenv("EB_LEGACY_HANDOFF")=="1"):
        return raw
    with db() as conn:
        for row in conn.execute("SELECT binding_id FROM integration_legacy_bindings WHERE family=%s AND managed",(family,)):
            raw.pop(row["binding_id"],None)
    return raw


def raw():
    from app.integrations.connectors.zammad import legacy as tickets
    from app.integrations.sources.views import legacy as ledgers
    from app.integrations.sources.files import legacy as folders
    for family,read in (("ticket",tickets),("ledger",ledgers),("directory",folders)):
        for key,x in read().items():
            yield family,key,x


def describe():
    with db() as conn:
        existing={r["binding_id"]:r for r in conn.execute("""SELECT l.*,c.revision,c.active_revision
            FROM integration_legacy_bindings l JOIN integration_connections c USING(binding_id)""")}
    result=[]
    for family,key,spec in raw():
        status=existing.get(key,{})
        result.append(dict(key=key,family=family,name=spec.name,department=spec.department,
                     managed=status.get("managed",False),revision=status.get("revision",0),
                     active=status.get("active_revision")))
    return result


def load(family,key,app):
    spec=next((x for f,k,x in raw() if k==key and family==f),None)
    if not spec:
        raise HTTPException(404,"旧配置已不存在。")
    c=dict(name=spec.name,department=spec.department,app_id=app,kind=family,classification=1,
           database="",user="",folder="")
    if family=="ticket":
        c.update(target=spec.origin)
        path=Path(os.environ["EB_ZAMMAD_CONFIG"]).with_name(key+".token")
        resource=str(spec.group_id)
    elif family=="ledger":
        c.update(kind=spec.engine,target=f"{spec.engine}://{spec.host}:{spec.port}",
                 user=spec.user,database=spec.database)
        path=Path(os.environ["EB_LEDGER_VIEWS"]).with_name(key+".password")
        resource="eb_ledger"
    elif spec.nextcloud:
        c.update(kind="nextcloud",classification=spec.classification,target=spec.nextcloud.origin,
                 user=spec.nextcloud.user,folder=spec.nextcloud.folder)
        path=Path("/run/secrets/brain-nextcloud-"+key)
        resource=""
    else:
        c.update(target=key,classification=spec.classification)
        path=None
        resource=key
    store.check(c)
    try:
        secret=path.read_text("utf8").rstrip("\r\n") if path else "local-mount"
    except OSError:
        raise HTTPException(409,"旧凭据不可用，请先联系部署人员。") from None
    choices=probe(key,c,secret)
    selected=next((i for i in choices if not resource or i["id"]==resource),None)
    if not selected or (family=="ticket" and selected["agent_id"]!=spec.agent_id):
        raise HTTPException(409,"旧资源或操作账号不符。")
    return c,secret,selected


def adopt(data,actor):
    key=data.key
    cfg,secret,resource=load(data.family,key,data.app_id)
    with db() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("legacy:"+key,))
        row=conn.execute("SELECT * FROM integration_legacy_bindings WHERE binding_id=%s FOR UPDATE",(key,)).fetchone()
        if row:
            cur=store.read(conn,key,True)
            store.same(cur,data.expected_revision)
            if row["family"]!=data.family or row["managed"]==data.manage or row["resource"]!=resource["id"]:
                raise HTTPException(409,"接管状态或资源已变化。")
            old=store.version(conn,key,cur["revision"])
            if old["config"]!=cfg or not hmac.compare_digest(credentials.reveal(key,old["encrypted"]).encode(),secret.encode()):
                raise HTTPException(403,"身份、凭据或来源已变更，不能恢复旧凭据。")
            if not data.manage and not cur["active_revision"]:
                raise HTTPException(403,"已暂停的授权不能通过旧配置恢复。")
        elif data.expected_revision or not data.manage:
            raise HTTPException(409,"请先核对接管状态。")
        else:
            if not conn.execute("""INSERT INTO integration_connections(binding_id) VALUES(%s)
                    ON CONFLICT DO NOTHING RETURNING binding_id""",(key,)).fetchone():
                raise HTTPException(409,"来源编号已被其他连接使用。")
        if conn.execute("""SELECT 1 FROM integration_graphs g JOIN integration_graph_versions v
                ON g.id=v.id AND g.active=v.version WHERE v.dependencies->>'source'=%s""",(key,)).fetchone():
            raise HTTPException(409,"请先暂停使用此来源的工作流。")
        if conn.execute("""SELECT 1 FROM (SELECT DISTINCT ON(id) enabled FROM integration_flows
              WHERE source=%s ORDER BY id,version DESC) a WHERE enabled""",(key,)).fetchone():
            raise HTTPException(409,"请先暂停使用此来源的旧流程。")
        from psycopg.types.json import Jsonb
        rev=data.expected_revision+1
        conn.execute("INSERT INTO integration_connection_versions(binding_id,revision,config,encrypted,actor) VALUES(%s,%s,%s,%s,%s)",
                     (key,rev,Jsonb(cfg),credentials.seal(key,secret),actor.user_id))
        conn.execute("""INSERT INTO integration_legacy_bindings(binding_id,family,managed,resource) VALUES(%s,%s,%s,%s)
            ON CONFLICT(binding_id) DO UPDATE SET managed=excluded.managed,changed_at=now()""",
            (key,data.family,data.manage,resource["id"]))
        conn.execute("""INSERT INTO integration_connection_grants VALUES(%s,%s,%s) ON CONFLICT(binding_id)
               DO UPDATE SET revision=excluded.revision,resource=excluded.resource""",(key,rev,Jsonb(resource)))
        conn.execute("""UPDATE integration_connections SET revision=%s,active_revision=%s,tested_at=now(),changed_at=now()
                     WHERE binding_id=%s""",(rev,rev if data.manage else None,key))
        conn.execute("DELETE FROM integration_connection_tests WHERE binding_id=%s",(key,))
        if data.family=="directory":
            conn.execute("UPDATE integration_directories SET enabled=false,revision=revision+1 WHERE source_id=%s",(key,))
        return {"managed":data.manage,"revision":rev}
