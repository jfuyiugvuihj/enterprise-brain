"""Authenticated encryption. A separate deployment secret never enters PostgreSQL."""
import os
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
import base64
from fastapi import HTTPException


def vault():
    try:
        key = Path(os.environ["EB_CONNECTION_KEY"]).read_bytes()
        if len(key) == 32:
            return Fernet(base64.urlsafe_b64encode(key))
    except (KeyError, OSError):
        pass
    raise HTTPException(503, "本机凭据存储未就绪，请联系部署人员。")


def seal(binding, text):
    return vault().encrypt((binding+"\0"+text).encode())


def reveal(binding, blob):
    try:
        ident, value = vault().decrypt(bytes(blob)).decode().split("\0", 1)
        if ident == binding:
            return value
    except (InvalidToken, ValueError):
        pass
    raise HTTPException(503, "凭据无法读取，请重新配置。")
