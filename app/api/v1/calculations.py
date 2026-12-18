"""Authorized independent calculation history and its explicitly linked outputs."""
import re

from fastapi import APIRouter, HTTPException, Request, Response

from app.common.audit import record_audit
from app.common.authorization import principal_from_request
from app.common.permissions import ACTION_ANALYZE, ACTION_VIEW
from app.storage.calculations import calculation_storage
from app.storage.persistence import PersistenceWriteError


router = APIRouter(prefix="/calculations", tags=["calculations"])


def _principal(request: Request, response: Response):
    response.headers.update({"Cache-Control": "no-store", "Pragma": "no-cache", "Expires": "0"})
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    return principal


@router.get("")
async def list_calculations(request: Request, response: Response, trace_id: str | None = None,
                            request_id: str | None = None, limit: int = 50, offset: int = 0):
    principal = _principal(request, response)
    try:
        items = calculation_storage.list_for(principal, trace_id=trace_id, request_id=request_id, limit=limit, offset=max(0, offset))
    except PersistenceWriteError as exc:
        raise HTTPException(status_code=503, detail="calculation_history_unavailable") from exc
    return {"items": items}


@router.get("/{calculation_run_id}")
async def get_calculation(calculation_run_id: str, request: Request, response: Response):
    principal = _principal(request, response)
    try:
        record = _authorized_calculation(calculation_run_id, principal)
        return calculation_storage.with_artifacts(record, principal)
    except PersistenceWriteError as exc:
        raise HTTPException(status_code=503, detail="calculation_history_unavailable") from exc


def _authorized_calculation(calculation_run_id, principal):
    record = calculation_storage.get(calculation_run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="resource_not_found")
    allowed = calculation_storage.can_view(record, principal)
    record_audit(principal, ACTION_VIEW, "allowed" if allowed else "denied",
                 calculation_run_id, "calculation_scope_match" if allowed else "permission_denied")
    if not allowed:
        raise HTTPException(status_code=403, detail="permission_denied")
    return record


def prepare_metric_refresh(calculation_run_id, request, principal):
    """Resolve a completed, authorized monthly aggregate against today's source version."""
    from app.api.v1 import data
    from app.semantics.execution import validate_binding

    old = _authorized_calculation(calculation_run_id, principal)
    parameters = old["parameters"]
    result = old["result"]
    binding = parameters.get("metric_binding") or {}
    metric_result = result.get("metric_result") or {}
    query = parameters.get("query") or ""
    if (old["owner_id"] != principal.user_id or old["status"] != "completed"
            or parameters.get("operation") != "analyze_data" or binding.get("sharing") != "authorized"
            or not re.fullmatch(r"统计[1-9][0-9]{3}年(?:[1-9]|1[0-2])月的数据", query)
            or result.get("analysis_scope", {}).get("period_kind") != "requested"
            or metric_result.get("dimension") or metric_result.get("binding") != binding):
        raise HTTPException(status_code=409, detail="这条记录不能直接刷新，请重新发起分析。")
    current = data._authorized_dataset(request, parameters["filename"], ACTION_ANALYZE)
    original = data.dataset_registry.dataset_for_version(old["dataset_version_id"])
    if original is None or original.dataset_id != current.dataset_id:
        raise HTTPException(status_code=409, detail="原数据表已被替换，请重新选择资料。")
    try:
        validate_binding(binding, principal.user_id, current, principal=principal)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="指标口径已变化或无法使用，请重新发起分析。") from exc
    return current, query, binding


def prepare_render_regeneration(calculation_run_id, request, principal, *, session_id, question):
    from app.api.v1 import data

    try:
        old = _authorized_calculation(calculation_run_id, principal)
    except PersistenceWriteError as exc:
        raise HTTPException(status_code=503, detail="calculation_history_unavailable") from exc
    parameters = old["parameters"]
    filename = parameters.get("filename")
    if (old["owner_id"] != principal.user_id or not session_id
            or str(parameters.get("session_id") or "").split(":", 1)[0] != session_id.split(":", 1)[0]
            or old["status"] != "completed" or parameters.get("operation") != "analyze_data"
            or parameters.get("metric_binding") or not filename or parameters.get("query", "").strip() != question.strip()):
        raise HTTPException(status_code=409, detail="这条计算无法直接重新生成，请按所需条件重新提问。")
    current = data._authorized_dataset(request, filename, ACTION_ANALYZE)
    original = data.dataset_registry.dataset_for_version(old["dataset_version_id"])
    if original is None or original.dataset_id != current.dataset_id:
        raise HTTPException(status_code=409, detail="原数据表已被替换，请重新选择资料。")
    return current


@router.get("/{calculation_run_id}/reuse")
async def prepare_reanalysis(calculation_run_id: str, request: Request, response: Response):
    """Read-only draft: recheck both inputs, never create a task or run a calculation."""
    from app.api.v1 import data
    from app.semantics.execution import binding_digest, validate_binding

    principal = _principal(request, response)
    try:
        old = _authorized_calculation(calculation_run_id, principal)
        parameters = old['parameters']
        if old['status'] != 'completed' or not parameters.get('query') or not parameters.get('filename'):
            raise HTTPException(status_code=409, detail='原计算缺少已完成的问题或资料，无法复用。')
        current = data._authorized_dataset(request, parameters['filename'], ACTION_ANALYZE)
        original = data.dataset_registry.dataset_for_version(old['dataset_version_id'])
        if original is None or original.dataset_id != current.dataset_id:
            raise HTTPException(status_code=409, detail='原资料已被替换，无法直接复用。')
        binding = parameters.get('metric_binding')
        if old.get('metric_definition_id') or binding:
            if not binding or binding.get('definition_id') != old.get('metric_definition_id'):
                raise HTTPException(status_code=409, detail='原计算缺少完整指标口径，请重新选择。')
            try:
                validate_binding(binding, principal.user_id, current, principal=principal)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        preview = await data.preview_data_file(current.filename, request, response)
        if preview['version_id'] != current.version_id or preview['dataset_id'] != current.dataset_id:
            raise HTTPException(status_code=409, detail='dataset_version_changed')
        preview['reuse'] = {'calculation_run_id': calculation_run_id, 'metric_binding': binding,
                            'metric_binding_sha256': binding_digest(binding) if binding else None}
        return preview
    except PersistenceWriteError as exc:
        raise HTTPException(status_code=503, detail="calculation_history_unavailable") from exc
