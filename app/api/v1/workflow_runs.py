from fastapi import APIRouter,Depends,HTTPException
from app.api.v1.workflows import enabled
from app.integrations.access import db
from app.integrations.workflows import jobs,registry,schema
from app.integrations.workflows.setup import departments, scoped

NOTICE_MISSING="原单已核实，通知未送达"

router=APIRouter(prefix="/apps",dependencies=[Depends(enabled)])


@router.post("/workflows/{key}/run")
def run(key:str,data:schema.Start,actor=Depends(enabled)):
    return jobs.submit(key,data,actor)


@router.get("/runs")
def history(q:str="",actor=Depends(enabled)):
    with db() as conn:
        rows=conn.execute(f"""SELECT {jobs.COLUMNS} FROM integration_jobs WHERE position(%s in object_no)>0
            AND department=ANY(%s) ORDER BY created_at DESC LIMIT 100""",(q,departments(actor))).fetchall()
        return {"items":rows}


@router.get("/runs/{key}")
def detail(key:str,actor=Depends(enabled)):
    with db() as conn:
        row=jobs.lock(conn,key)
        scoped(actor,row["department"])
        item={k:row[k] for k in jobs.COLUMNS.split(",")}
        review=conn.execute("""SELECT e.review,r.state FROM http_events e JOIN http_reviews r ON r.id=e.review
            WHERE e.event_key=%s""",("canvas/"+key,)).fetchone()
        if review:
            item["http_review"]=review
        item["can_retry_notice"]=row["state"]=="unknown" and row["step"]==NOTICE_MISSING
        item["steps"]=conn.execute("SELECT step,state,actor,at FROM integration_job_steps WHERE id=%s ORDER BY seq",(key,)).fetchall()
    if row["result"] and not row["expired"] and row["owner_name"]==actor.username:
        try:
            _,deps=registry.active(row["workflow"],row["version"],running=True)
            if row["kind"]=="ledger":
                from app.integrations.published_agents import permit
                permit(actor,deps["department"])
            item["result"]=jobs.unpack(key,row["result"])
        except HTTPException:
            pass
    return item


@router.post("/runs/{key}/cancel")
def cancel(key:str,data:schema.Revision,actor=Depends(enabled)):
    with db() as conn:
        row=jobs.lock(conn,key)
        scoped(actor,row["department"])
        if row["revision"]!=data.version or row["state"] not in ("queued","waiting","approved","working"):
            raise HTTPException(409,"已进入写入阶段或状态已变化，请核对原单。")
        result=conn.execute("""UPDATE integration_jobs SET state='cancelled',step='已取消',review=NULL,
            payload=NULL,revision=revision+1,changed_at=now() WHERE id=%s RETURNING id,state,step""",(key,)).fetchone()
        jobs.step(conn,result,actor.username)
        return result


@router.post("/runs/{key}/reconcile")
def reconcile(key:str,data:schema.Revision,actor=Depends(enabled)):
    return _recover(key,data,actor,retry=False)


@router.post("/runs/{key}/retry-notice")
def retry_notice(key:str,data:schema.Revision,actor=Depends(enabled)):
    return _recover(key,data,actor,retry=True)


def _recover(key,data,actor,*,retry):
    from app.integrations.connectors import zammad,http_action
    from app.integrations.workflows.runner import owner
    from app.integrations.flows import sources
    with db() as conn:
        row=jobs.lock(conn,key)
        scoped(actor,row["department"])
        if row["revision"]!=data.version or row["state"]!="unknown" or row["kind"]!="ticket":
            raise HTTPException(409,"当前记录不支持查证。")
        def guard():
            owner(row)
            return registry.active(row["workflow"],row["version"])[1]
        deps=guard()
        if retry and (not deps.get("notify") or row["step"]!=NOTICE_MISSING):
            raise HTTPException(409,"请先核实原单和接收方状态。")
        source,ticket,article=row["business_key"].split("/")
        spec=sources("ticket")[deps["source"]]
        try:
            _,articles=zammad._snapshot(spec,int(ticket))
            subject="企业智脑内部建议 · 来信 "+article
            ids=[zammad._verify_note(spec,a,int(ticket),subject) for a in articles if a.get("subject")==subject]
            if len(ids)!=1 or source!=spec.key:
                raise ValueError()
        except Exception:
            raise HTTPException(409,"无法确认唯一内部备注，请人工核对。没有再次写入。") from None
        conn.execute("""UPDATE integration_ticket_runs SET state='written' WHERE source=%s AND ticket_id=%s
            AND article_id=%s""",(source,int(ticket),int(article)))
        outcome=dict(article_id=ids[0])
        state,title="done","已查证原单"
        if deps.get("notify"):
            ok=http_action.deliver(row,deps,guard,mode="retry" if retry else "inspect")
            outcome["notified"]=ok
            state,title=("done","已核实原单与通知") if ok else ("unknown",NOTICE_MISSING)
        result=conn.execute("""UPDATE integration_jobs SET state=%s,step=%s,review=NULL,
            payload=NULL,result=%s,expires_at=now()+interval '15 minutes',revision=revision+1,changed_at=now()
            WHERE id=%s RETURNING id,state,step""",(state,title,jobs.protect(key,outcome),key)).fetchone()
        jobs.step(conn,result,actor.username)
        return result
