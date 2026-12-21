"""Authenticated local chat model selection and administration."""
from fastapi import APIRouter, HTTPException, Request, Response

from app.api.v1.feedback import _principal_or_401
from app.common.auth import principal_current_reason
from app.common.model_policy import (
    ModelServiceError, Policy, PolicyConflict, catalog, installed_models, save,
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
