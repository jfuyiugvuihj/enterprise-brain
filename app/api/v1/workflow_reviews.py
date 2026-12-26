import os
from fastapi import APIRouter,Request,HTTPException
from app.common.authorization import principal_from_request
from app.integrations.access import db
from app.integrations.workflows import reviews,jobs
from app.integrations.workflows.schema import Model

router=APIRouter(prefix="/workflow-reviews")


class Decision(Model):
    revision:int
    approve:bool


def user(request):
    if os.getenv("EB_WORKFLOWS_ENABLED")!="1" or os.getenv("EB_CONNECTIONS_ENABLED")!="1":
        raise HTTPException(404)
    return principal_from_request(request)


@router.get("")
def pending(request:Request):
    actor=user(request)
    with db() as conn:
        rows=conn.execute("""SELECT *,false AS expired FROM integration_jobs WHERE reviewer=%s
            AND state='waiting' AND expires_at>now() ORDER BY created_at LIMIT 30""",(actor.username,)).fetchall()
    items=[]
    for row in rows:
        try:
            preview=reviews.permit(row,actor)
        except HTTPException:
            continue
        items.append(dict(id=row["id"],revision=row["revision"],number=row["object_no"],
            kind=row["kind"],expires=row["expires_at"],preview=preview))
    return {"items":items}


@router.post("/{key}/decision")
def decide(key:str,data:Decision,request:Request):
    return reviews.decide(key,data,user(request))
