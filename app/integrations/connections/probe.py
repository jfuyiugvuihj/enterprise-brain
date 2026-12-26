from datetime import date
from fastapi import HTTPException
from .targets import trust, address


def probe(key, config, secret):
    kind=config["kind"]
    target=config["target"]
    if kind=="http":
        from app.integrations.connectors import http_action
        return http_action.probe(config,secret)
    ca=trust(kind,target)
    try:
        if kind in ("directory","nextcloud"):
            from app.integrations.sources.files import managed, directory
            from app.integrations.sources.nextcloud import Client
            src=managed(key,config,0)
            if src.nextcloud:
                with Client(src,auth=(secret,ca)) as client:
                    entry=client.listing()[""]
                    return [dict(id=str(entry.file_id),label=src.nextcloud.folder)]
            with directory(src):
                return [dict(id=src.mount,label=src.mount)]
        if kind=="ticket":
            from app.integrations.connectors.zammad import exchange
            me=exchange(target, "users/me",secret,ca)
            permissions=me["group_ids"]
            groups=exchange(target, "groups?per_page=100",secret,ca)
            result=[dict(id=str(g["id"]),label=g["name"],agent_id=int(me["id"]))
                    for g in groups if g.get("active",True) and
                    "full" in permissions.get(str(g["id"]),[])]
            if not result:
                raise HTTPException(403,"该账号没有可写内部备注的工单组。")
            return result
        from app.integrations.sources.views import Source, _ENGINES
        u=address(kind,target)
        spec=Source(key,config["name"],config["department"],kind,u.hostname,u.port,
                    config["database"],config["user"])
        _ENGINES[kind].read(spec,secret,ca,date.today(),date.today())
        return [{"id":"eb_ledger","label":"已授权部门台账"}]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422,"试连未通过，请核对证书、账号凭据和资源权限。原连接未变更。") from None
