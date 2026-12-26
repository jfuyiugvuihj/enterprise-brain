from fastapi import HTTPException
from app.integrations.access import db
from . import registry,jobs,preview


def permit(row,actor):
    if row["reviewer"]!=actor.username or row["state"]!="waiting" or row["expired"]:
        raise HTTPException(409,"此复核已失效或不属于当前账号。")
    graph,deps=registry.active(row["workflow"],row["version"],running=True)
    value=jobs.unpack(row["id"],row["review"])
    if row["kind"]=="expense" and graph.review_policy:
        original=preview.reviewer_for(graph,deps["department"],value.get("amount"))
    else:
        original=preview.reviewer(graph,deps["department"])
    if str(original.user_id)!=str(actor.user_id):
        raise HTTPException(403,"复核权限已变化。")
    if row["kind"]=="ticket":
        from app.integrations.connectors.zammad import fetch
        from app.integrations.flows import sources
        from hashlib import sha256
        try:
            ticket=fetch(sources("ticket")[deps["source"]],value["ticket_id"])
        except Exception:
            raise HTTPException(409,"请核对原单状态。") from None
        if ticket["article_id"]!=value["article_id"] or sha256(ticket["question"].encode()).hexdigest()!=value["fingerprint"]:
            raise HTTPException(409,"来信已变化，需重新运行。")
        return dict(question=ticket["question"],reference=value["reference"],suggestion=value["suggestion"],
                    target=deps["source_name"])
    elif row["kind"]=="expense":
        from .schema import Run
        original=Run.model_validate(jobs.unpack(row["id"],row["payload"]))
        latest=preview.evaluate(graph,actor,original,deps)
        if latest!=value:
            raise HTTPException(409,"预审制度或结果已变化，请重新核对。")
    return value


def decide(key,data,actor):
    with db() as conn:
        row=jobs.lock(conn,key)
        if row["revision"]!=data.revision:
            raise HTTPException(409,"复核已处理或修订已变化。")
        permit(row,actor)
        yes=data.approve
        result=conn.execute("""UPDATE integration_jobs SET state=%s,step=%s,
            revision=revision+1,changed_at=now(),due=now(),
            review=CASE WHEN %s THEN review ELSE NULL END,payload=CASE WHEN %s THEN payload ELSE NULL END
            WHERE id=%s AND expires_at>clock_timestamp() RETURNING id,state,step,revision""",
            ("approved" if yes else "rejected","复核通过" if yes else "已退回，未写入",yes,yes,key)).fetchone()
        if not result:
            raise HTTPException(409,"复核已超时。")
        jobs.step(conn,result,actor.username)
    if yes:
        jobs.notify(result)
    return result
