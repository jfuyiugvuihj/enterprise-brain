"""Only exact IT-provisioned private origins and trust roots."""
import json
import os
from pathlib import Path
from ipaddress import IPv4Address, IPv4Network
from urllib.parse import urlsplit
from fastapi import HTTPException


def address(kind, target):
    scheme = kind if kind in ("postgres", "mysql") else "https"
    try:
        u = urlsplit(target)
        host = IPv4Address(u.hostname)
        port = u.port
        if (target == f"{scheme}://{host}" + (f":{port}" if port else "")
                and (scheme == 'https' or port)
                and any(host in IPv4Network(n) for n in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12"))):
            return u
    except (TypeError, ValueError):
        pass
    raise HTTPException(422, "请填写受信内网地址，不包含路径或账户。")


def roots():
    import re
    return {k for k in os.getenv("EB_DIRECTORY_ROOTS","").split(",") if re.fullmatch("[a-z][a-z0-9_-]{0,39}",k)}


def trust(kind, target):
    if kind=="directory":
        if target not in roots():
            raise HTTPException(403,"目录不在本机允许范围内。")
        return None
    address(kind, target)
    try:
        policy = json.loads(Path(os.environ["EB_CONNECTION_POLICY"]).read_text("utf-8-sig"))
        ca = policy.get(target)
        if isinstance(ca, str) and Path(ca).is_file():
            return ca
    except (KeyError, OSError, ValueError, AttributeError):
        raise HTTPException(503, "内网连接策略不可用。") from None
    raise HTTPException(403, "目标未开放或缺少证书，请联系部署人员。")
