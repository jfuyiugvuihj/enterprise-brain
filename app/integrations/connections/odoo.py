"""Pair a pre-provisioned service identity with exactly one Odoo company."""
import hashlib
import secrets
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb

from app.api.v1.connections import admin
from app.common.audit import record_audit
from app.common.open_platform import verify_open_request
from app.integrations.access import db
from app.integrations.flows import authorize
from .store import enabled

router = APIRouter()
PLUGIN = "18.0.4.0.0"


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    database: UUID
    company: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=128)
    city_code: str = Field(min_length=1, max_length=100)


class Offer(Company):
    app_id: str = Field(min_length=1, max_length=128)
    department: str = Field(min_length=1, max_length=64)
    trigger: Literal["line","submit","all"]
    writeback: Literal["lines","sheet","both"]


class Redemption(Company):
    code: str = Field(min_length=20, max_length=64)
    plugin: Literal["18.0.4.0.0"]


def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()


@router.get("/apps/odoo")
def pairs(actor=Depends(admin)):
    with db() as conn:
        items = conn.execute("""SELECT id,options,handshake_at,expires_at,revoked,
              expires_at<=now() AS expired FROM integration_odoo_pairs
              ORDER BY created_at DESC LIMIT 100""").fetchall()
    return {"items":items, "plugin":PLUGIN}


@router.post("/apps/odoo")
def offer(data: Offer, actor=Depends(admin)):
    authorize(data.app_id, "expense", data.department)
    code, key = secrets.token_urlsafe(18), uuid4().hex
    with db() as conn:
        conn.execute("""UPDATE integration_odoo_pairs SET revoked=true,digest=NULL
            WHERE options->>'database'=%s AND options->>'company'=%s AND digest IS NOT NULL""",
            (str(data.database),str(data.company)))
        conn.execute("""INSERT INTO integration_odoo_pairs(id,options,issuer,digest,expires_at)
            VALUES(%s,%s,%s,%s,now()+interval '5 minutes')""",
            (key,Jsonb(data.model_dump(mode="json")),actor.user_id,digest(code)))
    record_audit(actor,"odoo:offer","allowed",key)
    return {"code":code,"id":key}


@router.post("/apps/odoo/{key}/cancel")
def cancel(key: str, actor=Depends(admin)):
    with db() as conn:
        if not conn.execute("""UPDATE integration_odoo_pairs SET digest=NULL,revoked=true
                WHERE id=%s AND handshake_at IS NULL RETURNING id""",(key,)).fetchone():
            raise HTTPException(409,"配对码已使用。请从应用授权中撤销访问。")
    record_audit(actor,"odoo:cancel","allowed",key)
    return {"cancelled":True}


@router.post("/integrations/odoo/pair")
async def redeem(request: Request):
    if not enabled():
        raise HTTPException(404)
    raw = await request.body()
    try:
        if len(raw)>2048:
            raise ValueError()
        data = Redemption.model_validate_json(raw)
        _, app = verify_open_request(dict(request.headers),raw.decode(),"approval")
    except ValueError:
        raise HTTPException(422,"请核对插件版本和配对信息。") from None
    with db() as conn:
        row = conn.execute("""SELECT id,options FROM integration_odoo_pairs
              WHERE digest=%s AND expires_at>now() AND NOT revoked AND handshake_at IS NULL
              FOR UPDATE""",(digest(data.code),)).fetchone()
        target = data.model_dump(mode="json",exclude={"code","plugin"})
        if (not row or row["options"]["app_id"]!=app["app_id"]
                or any(row["options"][k]!=v for k,v in target.items())):
            raise HTTPException(409,"配对信息不一致、已失效或已使用。")
        cfg=row["options"]
        authorize(cfg["app_id"],"expense",cfg["department"])
        stamp=conn.execute("""UPDATE integration_odoo_pairs SET digest=NULL,handshake_at=now()
           WHERE id=%s RETURNING handshake_at""",(row["id"],)).fetchone()
    return {"pair":row["id"], "plugin":PLUGIN, "trigger":cfg["trigger"],
            "writeback":cfg["writeback"], **stamp}
