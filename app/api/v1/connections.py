"""Administrator-only connection management. No credential is serialized back."""
from typing import Literal
from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from app.api.v1.open_platform import _require_admin
from app.common.audit import record_audit
from app.integrations.access import db
from app.integrations.connections import store

from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError


class SafeInputs(APIRoute):
    def get_route_handler(self):
        original=super().get_route_handler()
        async def safe(request):
            try:
                return await original(request)
            except RequestValidationError:
                raise HTTPException(422,"连接字段格式有误，请检查后重新输入。") from None
        return safe


router = APIRouter(prefix="/apps/connections",route_class=SafeInputs)


def admin(request: Request):
    actor = _require_admin(request,"integration_connections")
    if not store.enabled():
        raise HTTPException(404,"尚未启用连接管理。")
    return actor


class Change(BaseModel):
    model_config=ConfigDict(extra="forbid")
    expected_revision: int=Field(ge=0)


class Config(Change):
    name: str=Field(min_length=1,max_length=64)
    app_id: str=Field(min_length=1,max_length=128)
    department: str=Field(min_length=1,max_length=64)
    kind: Literal["ticket","postgres","mysql","directory","nextcloud","http"]
    target: str=Field(min_length=1,max_length=170)
    database: str=Field(default="",max_length=63)
    user: str=Field(default="",max_length=63)
    folder: str=Field(default="",max_length=100)
    classification: int=Field(default=1,ge=1,le=5)
    credential: SecretStr | None=None


class Activate(Change):
    resource: str=""
    test_id: str=""


def audited(actor,action,key,result):
    record_audit(actor,"connection:"+action,"allowed",key)
    return result


@router.get("/roots")
def roots(actor=Depends(admin)):
    from app.integrations.connections.targets import roots
    return {"items": sorted(roots())}


@router.get("")
def connections(actor=Depends(admin)):
    with db() as conn:
        return {"items":store.items(conn)}


def save(key,data,actor):
    config=data.model_dump(exclude={"expected_revision","credential"})
    if any(not v.isprintable() or v!=v.strip() for v in config.values() if isinstance(v,str)) or not data.name.strip():
        raise HTTPException(422,"连接名称与字段需为可显示文本。")
    credential=data.credential.get_secret_value() if data.credential else ""
    if data.kind=="directory":
        credential="local-mount"
    if len(credential)>4096:
        raise HTTPException(422,"凭据过长。")
    item=store.save(key,data.expected_revision,config,credential,actor.user_id)
    return audited(actor,"save",item["binding_id"],item)


@router.post("")
def create(data: Config, actor=Depends(admin)):
    return save(None,data,actor)


@router.patch("/{key}")
@router.post("/{key}/rotate")
def update(key:str,data:Config,actor=Depends(admin)):
    return save(key,data,actor)


@router.post("/{key}/test")
def test_connection(key:str,data:Change,actor=Depends(admin)):
    try:
        result=store.prove(key,data.expected_revision,actor.user_id)
    except HTTPException:
        record_audit(actor,"connection:test","denied",key)
        raise
    return audited(actor,"test",key,result)


@router.post("/{key}/activate")
def activate(key:str,data:Activate,actor=Depends(admin)):
    return audited(actor,"activate",key,store.switch(key,data,actor.user_id))


@router.post("/{key}/pause")
def pause(key:str,data:Change,actor=Depends(admin)):
    return audited(actor,"pause",key,store.switch(key,data,actor.user_id,True))


@router.get("/{key}/dependencies")
def dependencies(key:str,actor=Depends(admin)):
    with db() as conn:
        store.read(conn,key)
        rows=conn.execute("""SELECT * FROM (SELECT DISTINCT ON(id) id,config->>'title' AS title,enabled,version
               FROM integration_flows WHERE source=%s ORDER BY id,version DESC) r WHERE enabled""",(key,)).fetchall()
        rows.extend(conn.execute("""SELECT p.id,p.graph->>'name' AS title,true AS enabled,p.version
            FROM integration_graph_versions p JOIN integration_graphs h ON h.id=p.id AND h.active=p.version
            WHERE p.dependencies->>'source'=%s OR p.dependencies->'notify'->>'id'=%s""",(key,key)).fetchall())
    return {"items":rows}


@router.get("/{key}/operations")
def operations(key:str,actor=Depends(admin)):
    from app.integrations.connectors.http_action import describe
    row=next(iter(store.live(["http"],key)),None)
    if not row: raise HTTPException(404,"没有启用的内网连接。")
    store.check(row["config"])
    return {"items":describe(row["config"]["target"])}


@router.get("/{key}/resources")
def tickets(key:str,q:str="",actor=Depends(admin)):
    from app.integrations.connectors import zammad
    spec=zammad.configured().get(key)
    if not spec or not spec.revision:
        raise HTTPException(404,"没有可用的工单连接。")
    from urllib.parse import quote
    path="tickets/search?query="+quote(q,safe="") if q else "tickets?per_page=50"
    try:
        rows=zammad._request(spec,path)
        result=[dict(id=x["id"],number=x["number"]) for x in rows if x["group_id"]==spec.group_id
                and q in str(x["number"])]
        return {"items":result}
    except (KeyError,ValueError,zammad.Unavailable):
        raise HTTPException(503,"工单列表不可用。") from None


class Takeover(Change):
    family: Literal["ledger","ticket","directory"]
    key: str
    app_id: str
    manage: bool


@router.get("/legacy")
def legacy_list(actor=Depends(admin)):
    from app.integrations.connections.legacy import describe
    return {"items":describe()}


@router.post("/legacy")
def cutover(data:Takeover,actor=Depends(admin)):
    from app.integrations.connections.legacy import adopt
    result=adopt(data,actor)
    return audited(actor,"adopt" if data.manage else "restore",data.key,result)
