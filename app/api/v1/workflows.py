import os
from fastapi import APIRouter,Depends,HTTPException
from app.api.v1.connections import admin
from app.common.audit import record_audit
from app.integrations.access import db
from app.integrations.workflows import registry,preview,schema
from app.integrations.workflows.canvas_http import check_scope, permit
from app.integrations.workflows.setup import departments


def enabled(actor=Depends(admin)):
    if os.getenv("EB_WORKFLOWS_ENABLED")!="1":
        raise HTTPException(404)
    return actor


router=APIRouter(prefix="/apps/workflows",dependencies=[Depends(enabled)])


@router.get("")
def index(actor=Depends(enabled)):
    with db() as conn:
        rows=conn.execute("""SELECT g.*,t.issue FROM integration_graphs g
            LEFT JOIN integration_triggers t ON t.workflow=g.id AND t.enabled
            WHERE NOT EXISTS (
              SELECT 1 FROM (VALUES ('plan'), ('alternate')) AS source(prefix)
              WHERE COALESCE(g.graph->>(prefix||'_id'),'')<>''
              AND NOT EXISTS (SELECT 1 FROM http_versions v
                  WHERE v.plan=g.graph->>(prefix||'_id')
                  AND v.revision=(g.graph->>(prefix||'_revision'))::int
                  AND v.definition->'graph'->>'department'=ANY(%s))
            ) ORDER BY changed_at DESC""",(departments(actor),)).fetchall()
        return {"items":rows}


@router.get("/{key}/versions")
def versions(key:str,actor=Depends(enabled)):
    with db() as conn:
        check_scope(conn,registry.read(key,conn)["graph"],actor)
        return {"items":conn.execute("""SELECT version,graph,created_at,actor FROM integration_graph_versions
            WHERE id=%s AND (COALESCE(graph->>'plan_id','')='' OR dependencies->>'department'=ANY(%s))
            ORDER BY version DESC""",(key,departments(actor))).fetchall()}


@router.post("")
def create(data:schema.Draft,actor=Depends(enabled)):
    return registry.save(None,data,actor)


@router.put("/{key}/draft")
def update(key:str,data:schema.Draft,actor=Depends(enabled)):
    return registry.save(key,data,actor)


@router.post("/{key}/validate")
def validate(key:str,data:schema.Version,actor=Depends(enabled)):
    graph=registry.current(key,data)
    permit(graph,actor,"configure")
    deps,_=preview.resolve(graph)
    return {"department":deps["department"]}


@router.post("/{key}/preview")
def trial(key:str,data:schema.Trial,actor=Depends(enabled)):
    result=registry.trial(key,data,actor)
    record_audit(actor,"workflow:preview","allowed",key)
    return result


@router.post("/{key}/review")
def review(key:str,data:schema.Version,actor=Depends(enabled)):
    with db() as conn:
        check_scope(conn, registry.read(key,conn)["graph"],actor)
        return registry.comparison(key,data,conn,actor=actor)


@router.post("/{key}/publish")
def publish(key:str,data:schema.Publish,actor=Depends(enabled)):
    result=registry.publish(key,data,actor)
    record_audit(actor,"workflow:publish","allowed",key,policy_version=str(result["version"]))
    return result


@router.post("/{key}/pause")
def pause(key:str,data:schema.Revision,actor=Depends(enabled)):
    with db() as conn:
        from app.integrations.workflows.canvas_http import permit
        graph=conn.execute("SELECT graph FROM integration_graph_versions WHERE id=%s AND version=%s",(key,data.version)).fetchone()
        if graph:
            permit(schema.Graph.model_validate(graph["graph"]),actor,"publish")
        if not conn.execute("UPDATE integration_graphs SET active=NULL WHERE id=%s AND active=%s RETURNING id",
                            (key,data.version)).fetchone():
            raise HTTPException(409,"版本已变化，请刷新。")
        conn.execute("UPDATE integration_triggers SET enabled=false WHERE workflow=%s",(key,))
        conn.execute("""UPDATE integration_jobs SET state='blocked',step='流程已暂停，需重新发起',
          review=NULL,payload=NULL,revision=revision+1,changed_at=now() WHERE workflow=%s
          AND state IN ('queued','working','waiting','approved','external')""",(key,))
    record_audit(actor,"workflow:pause","allowed",key)
    return {"paused":True}


@router.post("/{key}/copy-legacy")
def copy_legacy(key:str,data:schema.Revision,actor=Depends(enabled)):
    from app.integrations.workflows.import_legacy import copy
    return copy(key,data.version,actor)
