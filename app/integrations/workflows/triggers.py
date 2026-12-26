"""Single owner per automatic trigger. Only signed events and new customer messages enter."""
from datetime import datetime,timezone
import os
from uuid import uuid4

from fastapi import HTTPException
from app.agents.contracts import Principal
from app.common.auth import get_user
from app.integrations import flows,access
from . import jobs,registry,schema


def enabled():
    return os.getenv("EB_CONNECTIONS_ENABLED")=="1" and os.getenv("EB_WORKFLOWS_ENABLED")=="1"


def source_key(kind,app,key):
    return kind+":"+(app+":" if kind=="expense" else "")+key


def switch(conn,graph,deps,key,ver):
    conn.execute("UPDATE integration_triggers SET enabled=false WHERE workflow=%s",(key,))
    if graph.trigger=="manual":
        return
    kind=deps["kind"]
    source=source_key(kind,graph.app_id,deps["source"])
    ident=flows.flow_id(kind,graph.app_id,deps["source"])
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",("flow:"+ident,))
    if kind=="expense":
        old=flows.current(ident,enabled=False,conn=conn)
        if old:
            raise HTTPException(409,"此映射已有旧版流程，请先处理旧版归属。")
    old=conn.execute("SELECT * FROM integration_triggers WHERE source=%s FOR UPDATE",(source,)).fetchone()
    if old and old["enabled"] and old["workflow"]!=key:
        raise HTTPException(409,"该来源已有自动流程，请先暂停。")
    conn.execute("DELETE FROM integration_triggers WHERE workflow=%s OR source=%s",(key,source))
    conn.execute("""INSERT INTO integration_triggers(source,workflow,version,kind,started_at)
        VALUES(%s,%s,%s,%s,clock_timestamp())""",(source,key,ver,kind))


def publisher(row):
    user=get_user(row["actor"])
    actor=Principal.from_user(user) if user else None
    if not actor or actor.status!="active" or "admin" not in actor.roles:
        raise HTTPException(403,"发布人已失去管理权限。")
    return actor


def expense(conn,caller,event,mapping):
    if not enabled():
        return
    source=source_key("expense",caller.app_id,event.connection_id)
    row=conn.execute("""SELECT t.*,v.actor,v.dependencies FROM integration_triggers t
        JOIN integration_graph_versions v ON v.id=t.workflow AND v.version=t.version
        WHERE source=%s FOR UPDATE OF t""",(source,)).fetchone()
    if not row:
        return
    if not row["enabled"] or row["dependencies"]["mapping_version"]!=mapping["version"]:
        raise HTTPException(409,"自动流程已暂停或映射已更新。")
    owner=publisher(row)
    ident=uuid4().hex
    business=f"expense/{caller.app_id}/{event.connection_id}/{event.source_id}/{event.revision}"
    record=conn.execute("""INSERT INTO integration_jobs
        (id,workflow,version,business_key,owner_name,owner_id,reviewer,department,object_no,
         kind,state,step,payload) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'expense','queued','已收到费用事件',%s)
         RETURNING id,state,step""",(ident,row["workflow"],row["version"],business,owner.username,
         owner.user_id,"" if row["dependencies"].get("review_policy") else row["dependencies"]["reviewer_name"],mapping["department"],event.source_id,
         jobs.protect(ident,{"sample":event.payload}))).fetchone()
    conn.execute("INSERT INTO integration_job_events(event_key,job) VALUES(%s,%s)",(business,ident))
    jobs.step(conn,record,owner.username)


def managed(source):
    if not enabled():
        return False
    with access.db() as conn:
        return bool(conn.execute("SELECT 1 FROM integration_triggers WHERE source=%s",
                    (source_key("directory","",source),)).fetchone())


def tick():
    with access.db() as conn:
        row=conn.execute("""SELECT t.*,v.actor FROM integration_triggers t
            JOIN integration_graph_versions v ON v.id=t.workflow AND v.version=t.version
            WHERE t.enabled AND kind IN ('ticket','directory') AND due<=now()
            ORDER BY due LIMIT 1 FOR UPDATE OF t SKIP LOCKED""").fetchone()
        if not row:
            return
        conn.execute("""UPDATE integration_triggers SET due=now()+CASE WHEN kind='ticket'
            THEN interval '30 seconds' ELSE interval '5 minutes' END WHERE source=%s""",(row["source"],))
    issue=None
    cursor=row["cursor_id"]
    try:
        key,ver=row["workflow"],row["version"]
        owner=publisher(row)
        graph,deps=registry.active(key,ver)
        if row["kind"]=="directory":
            jobs.submit(key,schema.Start(version=ver),owner,"dir/"+key+"/"+str(row["due"]))
        else:
            from app.integrations.connectors import zammad
            spec=flows.sources("ticket")[deps["source"]]
            # Bounded scans continue on the next poll. Restart with an overlap when a pass ends.
            first=max(1,cursor)
            for page in range(first,first+10):
                recent=zammad._request(spec,f"tickets?sort_by=updated_at&order_by=desc&per_page=50&page={page}")
                if not isinstance(recent,list):
                    raise ValueError("expected ticket page")
                for ticket in recent:
                    if ticket["group_id"]!=spec.group_id:
                        continue
                    if datetime.fromisoformat(ticket["updated_at"].replace("Z","+00:00"))<row["started_at"]:
                        # Some Zammad versions ignore the requested sort order.
                        continue
                    customer,articles=zammad._snapshot(spec,ticket["id"])
                    last=articles[-1]
                    if last["sender"]!="Customer" or last["internal"]:
                        continue
                    stamp=datetime.fromisoformat(last["created_at"].replace("Z","+00:00"))
                    if stamp<=row["started_at"]:
                        continue
                    data=zammad._question(customer,last)
                    event=f"ticket/{spec.key}/{ticket['id']}/{data['article_id']}"
                    jobs.submit(key,schema.Start(version=ver,ticket_id=ticket["id"]),owner,event)
                if len(recent)<50:
                    cursor=0
                    break
                cursor=page
            else:
                issue="来信较多，正在分批核对。"
    except Exception:
        issue="自动处理受阻，请检查授权、原单和连接。"
    with access.db() as conn:
        conn.execute("UPDATE integration_triggers SET issue=%s,cursor_id=%s WHERE workflow=%s AND version=%s",
                     (issue,cursor,row["workflow"],row["version"]))
