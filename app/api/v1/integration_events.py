"""Administrator expense mappings and exactly two signed, service-only endpoints."""
from decimal import Decimal
import json

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.api.v1.open_platform import _require_admin
from app.common.audit import record_audit
from app.common.logger import logger
from app.common.open_platform import list_applications, open_audit_principal, verify_open_request
from app.integrations import receipts
from app.integrations.delivery import ReceiptQuery
from app.integrations.mapping import ExpenseEvent, MappingChange


router = APIRouter()
_REQUIRED = {"events", "approval"}


async def _body(request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 65536:
            raise HTTPException(413, "请只提交一笔费用和必要的映射字段。")
        raw.extend(chunk)
    try:
        return raw.decode("utf-8")
    except UnicodeError:
        raise HTTPException(400, "请提交 UTF-8 编码的 JSON。") from None


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate field")
    return data


def _parse(body, model):
    try:
        data = json.loads(body, object_pairs_hook=_unique_fields, parse_float=Decimal)
        # Also reject invalid Unicode, NUL and non-finite numeric constants.
        canonical = json.dumps(data, ensure_ascii=False, allow_nan=False, default=str).encode()
        if b"\\u0000" in canonical:
            raise ValueError("invalid character")
        return model.model_validate(data)
    except (ValueError, RecursionError):
        # Pydantic's raw errors include input values. Never echo source payloads.
        detail = ("请核对字段名、金额单位、费用类别和日期格式。" if model is MappingChange
                  else "请核对事件号、原单号、修订号或回执参数，移除无关字段。")
        raise HTTPException(422, detail) from None


def _application(app_id):
    app = next((row for row in list_applications() if row["app_id"] == app_id), None)
    if not app:
        raise HTTPException(404, "未找到此应用。")
    return app


@router.get("/apps/{app_id}/mappings")
def mappings(request: Request, app_id: str, history: bool = False):
    _require_admin(request, "integration_mappings")
    _application(app_id)
    return {"mappings": receipts.list_mappings(app_id, history=history)}


def _configure(request, app_id, body, *, preview):
    actor = _require_admin(request, "integration_mappings")
    app = _application(app_id)
    change = _parse(body, MappingChange)
    if not app["enabled"] or not _REQUIRED.issubset(app["allowed_actions"]):
        raise HTTPException(403, "请先启用应用，并授权业务事件和费用预审。")
    allowed = app["allowed_departments"]
    department = change.department or (allowed[0] if len(allowed) == 1 else "")
    if not department or department not in allowed:
        raise HTTPException(403, "请为连接选择一个已授权的部门。")
    if preview or change.enabled:
        try:
            converted = change.mapping.convert(change.sample)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        if preview:
            return {"preview": {k: converted[k] for k in ("amount", "expense_type", "expense_date", "currency")}}
    saved = receipts.save_mapping(app_id, change, department, actor.user_id)
    record_audit(actor, "integration:mapping", "allowed", app_id, policy_version=str(saved["version"]))
    return saved


@router.post("/apps/{app_id}/mappings/preview")
async def preview_mapping(request: Request, app_id: str):
    return await run_in_threadpool(_configure, request, app_id, await _body(request), preview=True)


@router.post("/apps/{app_id}/mappings")
async def configure_mapping(request: Request, app_id: str):
    return await run_in_threadpool(_configure, request, app_id, await _body(request), preview=False)


def _authenticate(headers, body):
    # This transport has no employee impersonation mode. Even the audit subject
    # is the signed application. The mapping, never a header, fixes its scope.
    headers.pop("x-open-user", None)
    principal, app = verify_open_request(headers, body, required_action="events")
    subject = open_audit_principal(principal, app)
    if "approval" not in app["allowed_actions"] or not app["allowed_departments"]:
        record_audit(subject, "integration:expense", "denied", app["app_id"], "missing_grant")
        raise HTTPException(403, "应用缺少费用预审或部门授权。")
    return receipts.Caller(subject, tuple(app["allowed_departments"]))


def _precheck(data, principal):
    from app.api.v1.open_platform import dated_precheck

    try:
        raw = dated_precheck(data, principal)
    except HTTPException as exc:
        if exc.status_code in (401, 403):
            raise
        logger.warning("Expense event requires manual review (HTTP %s)", exc.status_code)
    except Exception as exc:
        logger.warning("Expense event requires manual review (%s)", type(exc).__name__)
    else:
        # Keep a conclusion and version numbers only. No excerpts, filenames,
        # caller-controlled labels, or external identity details are retained.
        fields = ("expense_date", "amount", "currency", "expense_type", "standard", "excess_amount",
                  "risk_level", "status", "recommendation", "manual_review", "reason")
        result = {k: raw[k] for k in fields if k in raw}
        result["policy_versions"] = [{"version": item["version"]} for item in raw.get("policy_versions", [])]
        result["manual_review"] = raw.get("manual_review") is not False or raw.get("standard") is None
        result["approved"] = False
        return result
    return {"standard": None, "manual_review": True, "approved": False, "reason": "预审暂不可用，请人工核对。"}


def _dispatch(headers, body, model):
    caller = _authenticate(headers, body)
    request = _parse(body, model)
    result = None
    action = "event"
    if isinstance(request, ExpenseEvent):
        receipt, data, principal = receipts.receive(caller, request)
        request = ReceiptQuery(id=receipt["id"])
        if data is not None:
            result = _precheck(data, principal)
            # Retrieval can outlive an application grant. Verify against the
            # durable registry again before persisting or returning a result.
            caller = _authenticate(headers, body)
    else:
        action = request.action
    receipt = receipts.reconcile(caller, request, result=result)
    record_audit(caller.principal, f"integration:{action}", "allowed", receipt["id"],
                 policy_version=str(receipt["mapping_version"]))
    return receipt


@router.post("/integrations/events")
async def event(request: Request):
    return await run_in_threadpool(_dispatch, dict(request.headers), await _body(request), ExpenseEvent)


@router.post("/integrations/receipts/query")
async def receipt(request: Request):
    return await run_in_threadpool(_dispatch, dict(request.headers), await _body(request), ReceiptQuery)
