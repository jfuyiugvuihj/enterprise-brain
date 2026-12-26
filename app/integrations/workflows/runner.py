from fastapi import HTTPException
from app.agents.contracts import Principal
from app.common import auth
from app.integrations import access,ticket_runs
from . import jobs,registry,preview
from .schema import Run


def owner(job):
    from .setup import scoped
    user=auth.get_user(job["owner_name"])
    actor=Principal.from_user(user) if user else None
    if (not actor or str(actor.user_id)!=job["owner_id"] or "admin" not in actor.roles
            or not auth.principal_is_current(actor)):
        raise HTTPException(403,"发起人授权已变化。")
    scoped(actor,job["department"])
    return actor


def execute(job):
    sending=job["state"]=="sending"
    def check():
        owner(job)
        with access.db() as conn:
            row=jobs.lock(conn,job["id"])
            if (row["lease"]!=job["lease"] or row["state"]!=job["state"]
                or (sending and row["expired"]) or registry.read(job["workflow"],conn)["active"] is None):
                raise HTTPException(409,"已停止执行或复核已过期。")
    try:
        actor=owner(job)
        graph,deps=registry.active(job["workflow"],job["version"],running=True)
        check()
        data=Run.model_validate(jobs.unpack(job["id"],job["payload"]))
        def complete(title,result=None):
            if graph.plan_id:
                from .canvas_http import complete as external,permit
                permit(graph,actor,"run")
                external(job,graph,result,check)
            else:
                jobs.finish(job,"done",title,result)
        if sending:
            review=jobs.unpack(job["id"],job["review"])
            if job["kind"]=="expense":
                complete("已复核，回原系统审批")
                return
            outcome=ticket_runs.suggestion(data.ticket_id,lambda:preview.guard(graph,deps,check,running=True),
                flow={"id":job["workflow"],"version":job["version"]},review=review)
            if deps.get("notify"):
                from app.integrations.connectors.http_action import deliver
                try:
                    deliver(job,deps,lambda:preview.guard(graph,deps,check,running=True))
                except Exception:
                    jobs.finish(job,"unknown","内部备注已写入，通知待查证",outcome)
                    return
                outcome["notified"]=True
            complete("内部备注和通知已核实" if deps.get("notify") else "已核实内部备注",outcome)
            return
        if job["kind"]=="directory":
            from app.integrations.sources.files import configured
            from app.integrations.sources.sync import scan
            scan(configured()[deps["source"]])
            with access.db() as conn:
                row=conn.execute("SELECT issue,last_success FROM integration_directories WHERE source_id=%s",
                                 (deps["source"],)).fetchone()
            if not row["last_success"] or row["issue"]:
                raise HTTPException(409,"请到目录同步核对原文件。")
            preview.guard(graph,deps,check,running=True)
            jobs.finish(job,"done","同步结束，请核准资料版本",row)
            return
        result=preview.evaluate(graph,actor,data,deps,check,number=job["object_no"],running=True)
        if job["kind"]=="ticket":
            if not job["business_key"].endswith("/"+str(result["article_id"])):
                raise HTTPException(409,"已有新来信，请重新选择工单。")
            jobs.finish(job,"waiting","等待复核内部备注",review=result)
        elif job["kind"]=="expense" and preview.expense_needs_review(result):
            jobs.finish(job,"waiting","等待复核费用",review=result)
        else:
            if graph.plan_id and job["kind"]=="expense":
                jobs.finish(job,"done","无需人工复核，未进入发送分支",result)
            else:
                complete("已完成核对",result)
    except HTTPException as exc:
        if sending:
            with access.db() as conn:
                exists=conn.execute("""SELECT 1 FROM integration_ticket_runs
                    WHERE flow_id=%s AND version=%s AND source||'/'||ticket_id||'/'||article_id=%s""",
                    (job["workflow"],job["version"],job["business_key"])).fetchone()
            if exists:
                jobs.finish(job,"unknown","等待原单查证")
                return
        if exc.status_code==503 and not sending and job["attempt"]<3:
            jobs.finish(job,"queued","来源暂不可用，稍后重试",reason=exc.detail if isinstance(exc.detail,str) else None)
        else:
            jobs.finish(job,"blocked","需人工处理",reason=exc.detail if isinstance(exc.detail,str) else "请检查授权和步骤。")
    except Exception:
        jobs.finish(job,"unknown" if sending else "blocked","待核实",reason="无法确认执行结果，请核对原单。")
