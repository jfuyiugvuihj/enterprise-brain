"""Authenticated local chat model selection and administration."""
import hashlib
import shutil
import tempfile

import httpx
from filelock import FileLock, Timeout
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.api.v1.feedback import _principal_or_401
from app.common.auth import principal_current_reason
from app.common.audit import record_audit
from app.common.gguf import validate_gguf
from app.common.model_import import create_local, import_name, preflight, store_weights
from app.common.model_policy import (
    ModelServiceError, Policy, PolicyConflict, catalog, installed_models, save, _file,
)
from app.common.no_store import NO_STORE_HEADERS
from app.common.policy import is_administrator

router = APIRouter(prefix="/models")


def _admin(request: Request, response: Response) -> bool:
    response.headers.update(NO_STORE_HEADERS)
    actor = _principal_or_401(request)
    if principal_current_reason(actor):
        raise HTTPException(403, "登录状态已变化，请重新登录。")
    return is_administrator(actor)


@router.get("")
def list_models(request: Request, response: Response):
    admin = _admin(request, response)
    try:
        return catalog(installed_models(), admin)
    except ModelServiceError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.put("")
def save_policy(edit: Policy, request: Request, response: Response):
    if not _admin(request, response):
        raise HTTPException(403, "仅管理员可以保存模型设置。")
    try:
        installed = installed_models()
        saved = save(edit, installed)
        return catalog(installed, True, saved)
    except PolicyConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ModelServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _require_import_admin(request, response):
    if not _admin(request, response):
        raise HTTPException(403, "仅管理员可以导入模型文件。")


async def _receive(request, stream, size):
    digest = hashlib.sha256()
    received = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        received += len(chunk)
        if received > size:
            raise ValueError("文件大小与声明不符，请重新选择。")
        digest.update(chunk)
        await run_in_threadpool(stream.write, chunk)
    if received != size:
        raise ValueError("文件未传输完整，请重新选择。")
    await run_in_threadpool(validate_gguf, stream, size)
    return digest.hexdigest()


@router.post("/import", status_code=201)
async def import_model(request: Request, response: Response, name: str):
    await run_in_threadpool(_require_import_admin, request, response)
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "请直接选择一个本地 GGUF 文件。")
    length = request.headers.get("content-length", "")
    if not length.isdecimal() or len(length) > 12:
        raise HTTPException(411, "未能确认文件大小，请重新选择文件。")
    size = int(length)
    try:
        target = import_name(name)
        lock = _file().with_name("import.lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        # Serialize imports across workers. No policy lock is held during upload.
        with FileLock(str(lock), timeout=0):
            before = await run_in_threadpool(preflight, target, size)
            if shutil.disk_usage(tempfile.gettempdir()).free < 2 * size + 512 * 1024**2:
                raise HTTPException(507, "服务器临时空间不足，请预留两倍文件大小和 512 MiB 空间。")
            with tempfile.TemporaryFile() as stream:
                digest = await _receive(request, stream, size)
                await run_in_threadpool(_require_import_admin, request, response)
                await run_in_threadpool(store_weights, stream, size, digest)
            await run_in_threadpool(_require_import_admin, request, response)
            policy = await run_in_threadpool(preflight, target, size, registering=True)
            installed_size = await run_in_threadpool(create_local, target, digest)
            await run_in_threadpool(record_audit, _principal_or_401(request), "model_import", "allowed", target)
            return {"name": target, "size_bytes": installed_size, "sha256": digest,
                    "policy": policy, "previous_revision": before.revision}
    except Timeout as exc:
        raise HTTPException(409, "已有模型正在导入，请稍后再试。") from exc
    except ClientDisconnect as exc:
        raise HTTPException(400, "上传已中断。") from exc
    except PolicyConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ModelServiceError as exc:
        raise HTTPException(503, str(exc)) from exc
    except (httpx.HTTPError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(503, "本地模型服务未确认导入结果，请重新读取列表并检查服务和磁盘空间。") from exc
    except OSError as exc:
        raise HTTPException(507, "服务器无法暂存模型，请检查可用空间和写入权限。") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
