"""IT-approved HTTP operations. Origins, paths and fields never come from requests."""
import hashlib
import json
import os
import re
from pathlib import Path

import requests
from fastapi import HTTPException
from app.integrations.connections.targets import trust
from app.integrations.access import db


SOURCES={"number","status"}

def operations(origin):
    ca=trust("http",origin)
    try:
        entry=json.loads(Path(os.environ["EB_CONNECTION_POLICY"]).read_text("utf-8-sig"))["actions"][origin]
        if isinstance(entry,str):
            entry={"record_status":dict(label="仅传工单号与已写入状态",method="POST",path=entry,
                verify_path=entry,fields={"ticket_no":"number","status":"status"},
                response={"ticket_no":"number","status":"status"})}
        if not isinstance(entry,dict) or not 1<=len(entry)<=20:
            raise ValueError()
        for key,op in entry.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",key): raise ValueError()
            if op["method"] not in ("GET","POST"): raise ValueError()
            for path in (op["path"],op["verify_path"],op.get("health_path",op["verify_path"])):
                if not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+){0,6}",path): raise ValueError()
            for mapping in (op["fields"],op["response"]):
                if not isinstance(mapping,dict) or not 1<=len(mapping)<=5: raise ValueError()
                if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",k) or v not in SOURCES for k,v in mapping.items()):
                    raise ValueError()
            if "number" not in op["fields"].values() or "number" not in op["response"].values(): raise ValueError()
        return entry,ca
    except (KeyError,ValueError,OSError,TypeError):
        raise HTTPException(403,"未登记或无效的内网接口操作。") from None

def route(origin):
    ops,ca=operations(origin)
    if "record_status" not in ops: raise HTTPException(403,"未登记状态通知操作。")
    return ops["record_status"]["path"],ca

def signature(origin):
    ops,ca=operations(origin)
    entry=json.loads(Path(os.environ["EB_CONNECTION_POLICY"]).read_text("utf-8-sig"))["actions"][origin]
    data=entry.encode() if isinstance(entry,str) else json.dumps(ops,sort_keys=True,ensure_ascii=False).encode()
    return hashlib.sha256(data+Path(ca).read_bytes()).hexdigest()

def describe(origin):
    ops,_=operations(origin)
    return [dict(id=k,label=v["label"],method=v["method"],fields=v["fields"]) for k,v in ops.items()]

def mapped(op,fields,root,write):
    refs={"number":root+".number","status":write+".status"}
    if fields!={k:refs[v] for k,v in op["fields"].items()}:
        raise HTTPException(422,"字段映射超出已批准范围。")

def operation_request(origin,token,action,values,key,verify=False):
    ops,ca=operations(origin)
    if action not in ops: raise HTTPException(403,"接口操作已撤权。")
    op=ops[action]
    method="GET" if verify else op["method"]
    path=op["verify_path"] if verify else op["path"]
    fields={k:values[v] for k,v in op["fields"].items()}
    headers={"Authorization":"Bearer "+token,"Accept-Encoding":"identity","Idempotency-Key":key}
    try:
        with requests.Session() as session:
            session.trust_env=False
            kw={"params":fields} if method=="GET" else {"json":fields}
            with session.request(method,origin+path,headers=headers,verify=ca,timeout=(3,6),
                                 stream=True,allow_redirects=False,**kw) as response:
                if verify and response.status_code==404: return False
                if response.status_code!=200: raise ValueError()
                raw=response.raw.read(4097)
                if len(raw)>4096: raise ValueError()
                result=json.loads(raw)
                if verify and result=={}: return False
                expected={k:values[v] for k,v in op["response"].items()}
                if result!=expected: raise ValueError()
                return True
    except Exception:
        raise HTTPException(503,"内网接口未确认结果，请查证。") from None

def request(origin,token,key=None,body=None):
    path,ca=route(origin)
    headers={"Authorization":"Bearer "+token,"Accept-Encoding":"identity"}
    if key:
        headers["Idempotency-Key"]=key
    if body is not None and (not key or set(body)!={"ticket_no","status"} or body["status"]!="written"
            or not re.fullmatch("[0-9]{1,30}",str(body["ticket_no"]))):
        raise HTTPException(403,"只允许传递工单号和已确认状态。")
    try:
        with requests.Session() as s:
            s.trust_env=False
            with s.request("POST" if body else "GET",origin+path,json=body,headers=headers,verify=ca,
                           timeout=(3,6),stream=True,allow_redirects=False) as r:
                if r.status_code!=200:
                    raise ValueError()
                raw=r.raw.read(4097)
                if len(raw)>4096:
                    raise ValueError()
                return json.loads(raw)
    except Exception:
        raise HTTPException(503,"内网通知服务未确认结果，请查证。") from None


def probe(config,secret):
    origin=config["target"]
    ops,ca=operations(origin)
    op=next(iter(ops.values()))
    path=op.get("health_path",op["verify_path"])
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.get(origin+path,headers={"Authorization":"Bearer "+secret},verify=ca,
                             timeout=(3,6),allow_redirects=False,stream=True) as response:
                raw=response.raw.read(4097)
                if response.status_code!=200 or len(raw)>4096 or json.loads(raw)!={"ready":True}: raise ValueError()
    except Exception:
        raise HTTPException(409,"接口只读试连未通过。") from None
    return [dict(id="record_status",label="已登记操作",policy=signature(origin),operations=describe(origin))]


def binding(key,department,action="record_status",fields=None,root=None,write=None):
    from app.integrations.connections import store
    row=next(iter(store.live(["http"],key)),None)
    if not row or row["config"]["department"]!=department:
        raise HTTPException(403,"通知连接已停止或部门不一致。")
    cfg=row["config"]
    store.check(cfg)
    if row["resource"].get("policy")!=signature(cfg["target"]):
        raise HTTPException(409,"接收路径或证书已变化，请重新试连。")
    ops,_=operations(cfg["target"])
    if action not in ops: raise HTTPException(403,"接口操作已撤权。")
    if fields is not None: mapped(ops[action],fields,root,write)
    result=dict(id=key,revision=row["revision"],policy=row["resource"]["policy"],origin=cfg["target"])
    if action!="record_status": result["action"]=action
    return result


def deliver(job,deps,guard,*,mode="initial"):
    """A retry always reads the receiver first. Only an explicit empty result permits POST."""
    from app.integrations.connections import store
    dest=deps["notify"]
    key=hashlib.sha256((job["business_key"]+"|"+dest["id"]).encode()).hexdigest()
    payload=dict(ticket_no=job["object_no"],status="written")
    def send(body=None):
        guard()
        if binding(dest["id"],deps["department"],dest.get("action","record_status"))!=dest:
            raise HTTPException(409,"接收方授权已改变。")
        token=store.get_secret(dest["id"],dest["revision"])
        values={"number":job["object_no"],"status":"written"}
        return operation_request(dest["origin"],token,dest.get("action","record_status"),values,key,verify=body is None)
    with db() as conn:
        new=conn.execute("""INSERT INTO integration_outbox(reference,job) VALUES(%s,%s)
            ON CONFLICT DO NOTHING RETURNING reference""",(key,job["id"])).fetchone()
        record=conn.execute("SELECT job,verified_at FROM integration_outbox WHERE reference=%s",(key,)).fetchone()
    if record["job"]!=job["id"]:
        raise HTTPException(409,"此原单已有其他运行记录，请先核对。")
    if record["verified_at"]:
        return True
    confirmed=False if new and mode=="initial" else send()
    if not confirmed:
        if mode=="inspect": return False
        if mode=="retry" or (mode=="initial" and new):
            if not send(payload): raise HTTPException(409,"通知响应无法核对。")
            confirmed=send()
    if not confirmed: raise HTTPException(409,"内网通知未确认，请查证。")
    guard()
    with db() as conn:
        conn.execute("UPDATE integration_outbox SET verified_at=now() WHERE reference=%s AND job=%s",(key,job["id"]))
    store.success(dest["id"],dest["revision"])
    return True
