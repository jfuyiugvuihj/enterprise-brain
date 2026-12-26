"""PostgreSQL owns intent and leases. Redis only carries opaque wakeups."""
import json
import os
from uuid import uuid4
import redis
from fastapi import HTTPException
from app.common.reliable_queue import ReliableQueue
from app.integrations.access import db
from app.integrations.connections.credentials import seal,reveal
from . import registry
from .schema import Run

COLUMNS="id,workflow,version,owner_name,reviewer,department,object_no,kind,state,step,revision,reason,created_at,changed_at"


def protect(key,value):
    return seal(key,json.dumps(value,ensure_ascii=False,default=str))


def unpack(key,blob):
    return json.loads(reveal(key,blob))


def queue():
    return ReliableQueue(redis.Redis.from_url(os.environ["REDIS_URL"],socket_connect_timeout=1,
                         socket_timeout=4), name="enterprise-brain:integration-jobs")


def notify(row):
    try:
        queue().enqueue({"id":row["id"]},row["id"]+":"+str(row["revision"]))
    except Exception:
        pass  # PostgreSQL recovery also runs without Redis.


def step(conn,row,actor):
    conn.execute("INSERT INTO integration_job_steps(id,step,state,actor) VALUES(%s,%s,%s,%s)",
                 (row["id"],row["step"],row["state"],actor))


def lock(conn,key):
    row=conn.execute("SELECT *,expires_at<=now() AS expired FROM integration_jobs WHERE id=%s FOR NO KEY UPDATE",(key,)).fetchone()
    if not row:
        raise HTTPException(404,"没有找到该运行。")
    return row


def submit(workflow,data,actor,event=None):
    graph,deps=registry.active(workflow,data.version)
    kind=deps["kind"]
    from .canvas_http import permit
    permit(graph,actor,"run")
    number=data.number.strip() if graph.plan_id else ""
    if graph.plan_id and kind!="ticket" and not number:
        raise HTTPException(422,"请填写业务单号。")
    ident=uuid4().hex
    business=ident
    if kind=="ticket":
        from app.integrations.connectors import zammad
        from app.integrations.flows import sources
        source=sources("ticket")[deps["source"]]
        try:
            article=zammad.fetch(source,data.ticket_id)
            number=str(zammad._request(source,"tickets/"+str(data.ticket_id))["number"])
        except Exception:
            raise HTTPException(409,"请从授权组选择有新来信的工单。") from None
        business=f"{source.key}/{data.ticket_id}/{article['article_id']}"
    payload=Run.model_validate(data.model_dump(exclude={"version"})).model_dump(mode="json")
    reviewer_name="" if graph.review_policy else graph.reviewer
    with db() as conn:
        if registry.read(workflow,conn,True)["active"]!=data.version:
            raise HTTPException(409,"发布版本已变化。")
        if event:
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",(event,))
            old=conn.execute("SELECT job AS id FROM integration_job_events WHERE event_key=%s",(event,)).fetchone()
            if old:
                return old
        row=conn.execute("""INSERT INTO integration_jobs
          (id,workflow,version,business_key,owner_name,owner_id,reviewer,department,object_no,
           kind,state,step,payload) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'queued','等待执行',%s)
           ON CONFLICT DO NOTHING RETURNING id,state,step,revision""",
          (ident,workflow,data.version,business,actor.username,actor.user_id,reviewer_name,
           deps["department"],number,kind,protect(ident,payload))).fetchone()
        if not row:
            raise HTTPException(409,"相同来信已有待处理记录，请查看运行记录。")
        if event:
            conn.execute("INSERT INTO integration_job_events(event_key,job) VALUES(%s,%s)",(event,ident))
        step(conn,row,actor.username)
    notify(row)
    return row


def claim(key=None):
    with db() as conn:
        conn.execute("""UPDATE integration_jobs SET state='unknown',step='等待原单查证',review=NULL,
          payload=NULL,revision=revision+1,changed_at=now() WHERE state='sending' AND lease_until<now()""")
        conn.execute("""UPDATE integration_jobs SET state='expired',step='复核已超时',review=NULL,
          payload=NULL,revision=revision+1,changed_at=now() WHERE state IN ('waiting','approved') AND expires_at<=now()""")
        conn.execute("UPDATE integration_jobs SET result=NULL WHERE result IS NOT NULL AND expires_at<=now()")
        row=conn.execute("""SELECT * FROM integration_jobs WHERE (%s::text IS NULL OR id=%s)
          AND ((state IN ('queued','approved') AND due<=now()) OR (state='working' AND lease_until<now()))
          ORDER BY due LIMIT 1 FOR UPDATE SKIP LOCKED""",(key,key)).fetchone()
        if not row:
            return
        state="sending" if row["state"]=="approved" else "working"
        title="核对原单并写入" if state=="sending" else "读取授权来源"
        current=conn.execute("""UPDATE integration_jobs SET state=%s,step=%s,lease=%s,
            lease_until=now()+interval '4 minutes',attempt=attempt+1,revision=revision+1,changed_at=now()
            WHERE id=%s RETURNING *""",(state,title,uuid4().hex,row["id"])).fetchone()
        step(conn,current,"工作流服务")
        return current


def finish(job,state,title,result=None,review=None,reason=None,*,conn=None):
    from contextlib import nullcontext
    key=job["id"]
    with (db() if conn is None else nullcontext(conn)) as conn:
        row=conn.execute("""UPDATE integration_jobs SET state=%s,step=%s,review=%s,
            result=%s,reason=%s,reviewer=COALESCE(%s,reviewer),lease=NULL,revision=revision+1,
            payload=CASE WHEN %s THEN payload ELSE NULL END,
            expires_at=now()+interval '15 minutes',changed_at=now(),
            due=now()+attempt*interval '30 seconds'
            WHERE id=%s AND lease=%s AND state=%s RETURNING id,step,state""",
            (state,title,protect(key,review) if review else None,protect(key,result) if result else None,
             reason, (review or {}).get('reviewer_name') if state=='waiting' and job['kind']=='expense' else None,
             state in ('queued','waiting'),key,job['lease'],job['state'])).fetchone()
        if row:
            step(conn,row,"工作流服务")
