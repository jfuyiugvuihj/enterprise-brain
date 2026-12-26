"""An offline package is a declarative policy for an adapter in this release.

The trusted digest is compiled into the server. There is no plugin import,
network installer, unpacking or client-supplied manifest.
"""
import hashlib
import json
from pathlib import Path

from fastapi import HTTPException
from .access import db

CATALOG = Path(__file__).resolve().parents[2] / "integrations" / "catalog.json"
DIGEST = "4531ccee4b2d9c5a1247f9e6beb9015fe1320b0f36a1dc20846adf149452a0ad"


def verified():
    try:
        raw = CATALOG.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != DIGEST:
            raise ValueError
        return [r for r in json.loads(raw) if r["api"] == 1]
    except (OSError, ValueError):
        raise HTTPException(503, "本地连接器目录缺失或校验失败，请恢复对应版本的离线包。") from None


def packages():
    with db() as conn:
        installed = {r["code"]: r for r in conn.execute("SELECT * FROM integration_packages")}
    return [dict(item, installed=installed.get(item["code"])) for item in verified()]


def active(code):
    for item in packages():
        grant = item["installed"]
        if (item["code"] == code and grant and grant["enabled"]
                and item["version"] == grant["version"]):
            return item
    raise HTTPException(403, "连接器未安装或已停用。")


def set_package(code, version, enabled, revision, actor):
    if enabled and not any(r["code"] == code and r["version"] == version for r in verified()):
        raise HTTPException(409, "本版本未通过本地兼容性检查。")
    with db() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("package:"+code,))
        old = conn.execute("SELECT * FROM integration_packages WHERE code=%s", (code,)).fetchone()
        if revision != (old["revision"] if old else 0):
            raise HTTPException(409, "连接器状态已变化，请刷新。")
        if not enabled and (not old or old["version"] != version):
            raise HTTPException(409, "请核对已安装版本。")
        return conn.execute("""INSERT INTO integration_packages(code,version,enabled,revision,actor)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT(code) DO UPDATE SET
            version=EXCLUDED.version,enabled=EXCLUDED.enabled,actor=EXCLUDED.actor,
            revision=EXCLUDED.revision,changed_at=now() RETURNING *""",
            (code, version, enabled, revision+1, actor)).fetchone()
