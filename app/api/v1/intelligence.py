"""Business intelligence routes.

Every route resolves the canonical Principal from the authenticated request, applies
the same default-deny policy used by the resource routes, and writes an audit record.
Nothing here infers an identity from a client-supplied field, and the approval
pre-check reports the caller's own department rather than a claimed one.
"""
import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import date
from decimal import Decimal
import math
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.agents.contracts import AgentResult
from app.approval.assistant import (
    STANDARD_SOURCE_AUTO,
    STANDARD_SOURCE_EXPLICIT,
    build_precheck,
    match_expense_type,
    precheck_payload,
    resolve_standard_from_knowledge_base,
    resolve_standard_source,
    to_decimal,
)
from app.common import department_directory
from app.common.audit import record_audit
from app.common.monitoring import ProductionReadOnlyProtection
from app.common.authorization import principal_from_request, verify_department_self_report
from app.common.permissions import ACTION_ANALYZE, ACTION_APPROVE, ACTION_EXPORT, ACTION_UPLOAD, ACTION_VIEW
from app.common.policy import authorization_decision, is_administrator
from app.common.logger import logger
from app.dashboard.service import build_dashboard
from app.insights.rules import detect_insights
from app.knowledge_graph.service import (
    REASON_STORE_FAILURE,
    REASON_UNCONFIGURED,
    KnowledgeGraph,
    RelationVisibilityError,
    RelationVersionChanged,
)
from app.quality.provenance import build_answer_provenance
from app.semantics.registry import match_metric_definition, metric_catalog

_graph = KnowledgeGraph()


@asynccontextmanager
async def _document_extraction_lifespan(_app):
    from app.knowledge_graph.document_extraction import recover_document_extractions

    recovery = asyncio.create_task(recover_document_extractions(_graph))
    try:
        yield
    finally:
        recovery.cancel()
        with suppress(asyncio.CancelledError):
            await recovery


router = APIRouter(lifespan=_document_extraction_lifespan)


class DashboardRequest(BaseModel):
    rows: list[dict] = []
    insights: list[dict] = []


class InsightsRequest(BaseModel):
    rows: list[dict] = []


ExpenseMaterial = Literal["receipt", "business_purpose", "approval"]
_EXPENSE_MATERIALS = ("receipt", "business_purpose", "approval")


class ApprovalRequest(BaseModel):
    """One expense pre-check request.

    Employees use their authenticated primary department. Administrators can specify a
    current directory key. Older clients can continue using the legacy department field.
    ``standard_source`` says where the compared number comes from, and ``standard`` is
    only consulted in ``explicit`` mode.
    """
    amount: Decimal
    standard: Decimal | None = None
    department: str = ""
    department_key: str | None = Field(default=None, max_length=100)
    expense_type: str
    evidence: list[str] = Field(default_factory=list)
    standard_source: str = STANDARD_SOURCE_EXPLICIT
    expense_date: date | None = None
    lodging_city: str = Field(default="", max_length=40)
    amount_per_person_night: bool = False
    materials: list[ExpenseMaterial] | None = None
    retain_result: bool = False


class RelationRequest(BaseModel):
    source_entity: str
    relation: str
    target: str
    source: str


class RelationVerificationRequest(BaseModel):
    outcome: str
    expected_version: int | None = Field(default=None, ge=1)
    document: str = ""
    section: str = ""
    note: str = ""


class RelationPublicationRequest(BaseModel):
    definition_text: str = Field(default="", max_length=500)
    aliases: list[str] = Field(default_factory=list, max_length=12)
    metric_id: str = Field(min_length=1, max_length=100)
    metric_name: str = Field(default="", max_length=200)
    definition_version: str = Field(min_length=1, max_length=100)
    formula: str = Field(min_length=1, max_length=500)
    unit: str = Field(min_length=1, max_length=30)
    dataset: str = Field(min_length=1, max_length=250)
    period_type: Literal["day", "month", "quarter", "year", "event"] = "day"
    filters: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=12)
    example_questions: list[str] = Field(default_factory=list, max_length=12)
    sharing: Literal["personal", "authorized"] = "personal"


class ProvenanceRequest(BaseModel):
    results: list[dict] = []


class SemanticRequest(BaseModel):
    question: str = ""


def _relation_refusal_reason() -> str:
    """Say why a graph write was refused, from the graph's own state.

    ``ProductionReadOnlyProtection`` covers two different facts: this deployment never
    configured a durable store, and a configured store that then failed to open or to
    accept a write. The first is a deployment the owner has not enabled, the second is an
    outage, so they must not leave through the same code. The state read here is the same
    object ``/api/v1/health/details`` reports, so the response, the audit reason and the
    health section cannot drift apart over the name of one refusal.
    """
    try:
        state = _graph.storage_state()
    except Exception as exc:  # pragma: no cover - a failed probe must not hide a refusal
        logger.warning(f"[Intelligence] relation refusal unclassified: {type(exc).__name__}")
        return REASON_STORE_FAILURE
    return str(state.get("reason") or REASON_STORE_FAILURE)


def _authorized(request: Request, action: str, resource_name: str):
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    decision = authorization_decision(principal, None, action=action)
    record_audit(principal, action, "allowed" if decision.allowed else "denied", resource_name, decision.reason_code)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason_code)
    return principal


@router.post("/dashboard")
async def dashboard(data: DashboardRequest, request: Request):
    principal = _authorized(request, ACTION_ANALYZE, "dashboard")
    result = build_dashboard(data.rows, data.insights)
    result["generated_for"] = str(principal.user_id)
    result["row_count"] = len(data.rows)
    return result


@router.post("/insights/detect")
async def insights_detect(data: InsightsRequest, request: Request):
    _authorized(request, ACTION_ANALYZE, "insights")
    return {"insights": detect_insights(data.rows), "row_count": len(data.rows)}


def _precheck_department(data: ApprovalRequest, principal) -> tuple[str, str]:
    key = (data.department_key or "").strip()
    if key and is_administrator(principal):
        try:
            entries = department_directory.list_departments()
        except department_directory.DirectoryUnavailable as exc:
            raise HTTPException(status_code=503, detail={"code": "department_directory_unavailable", "message": "部门目录暂时不可用。"}) from exc
        for entry in entries:
            if entry["key"] == key:
                return key, entry["name"]
        raise HTTPException(status_code=400, detail={
            "code": "validation_error", "message": "所选部门已不在目录中，请刷新后重新选择。",
        })

    scope = {"action": ACTION_VIEW, "resource_name": "approval_precheck"}
    department = verify_department_self_report(principal, data.department, **scope)
    if key:
        verify_department_self_report(principal, key, **scope)
    return department, department_directory.display_name_for(department)


@router.post("/approval/precheck")
async def approval_precheck(data: ApprovalRequest, request: Request):
    """Pre-check one expense against a standard the server can account for.

    Employees can repeat their department or let the server use the authenticated
    primary department. Administrators can select a department from the directory.
    The standard either arrives as ``explicit`` -- the caller's own number, the historical
    behaviour -- or is retrieved and read out of the policy text this principal may see,
    in which case the request's number is not a fallback and an index that cannot be
    asked answers 503 rather than continuing with a guess.
    """
    principal = _authorized(request, ACTION_VIEW, "approval_precheck")
    return await _check_expense(data, principal)


async def _check_expense(data: ApprovalRequest, principal, *, details=False, search=None):
    # R75: the judgment is made once, in app/approval/assistant.py. What this transport may
    # decide for itself is only what silence means, and it means the settled R40 default --
    # a client written before ``standard_source`` existed sends a number and expects it used.
    requested_source = resolve_standard_source(data.standard_source, silent_default=STANDARD_SOURCE_EXPLICIT)
    department, department_name = await run_in_threadpool(_precheck_department, data, principal)

    standard = data.standard
    evidence = data.evidence
    standard_evidence: list[str] = []
    policy_date_status = "not_checked"
    resolved = {}
    if requested_source == STANDARD_SOURCE_AUTO:
        # Retrieved or nothing: both the figure and its provenance are overwritten from
        # the search result below, unconditionally, so a knowledge base that states no
        # limit leaves an unverifiable conclusion rather than the number that happened to
        # be in the request.
        try:
            date_options = {"expense_date": data.expense_date} if data.expense_date is not None else {}
            if search is not None:
                date_options["search"] = search
            if data.retain_result or details:
                date_options["include_details"] = True
            if data.lodging_city or data.amount_per_person_night:
                date_options.update(lodging_city=data.lodging_city, amount_per_person_night=data.amount_per_person_night)
            resolved = await run_in_threadpool(
                resolve_standard_from_knowledge_base, data.expense_type, principal, **date_options
            )
        except Exception as exc:
            logger.warning(f"[Intelligence] approval standard retrieval failed: {type(exc).__name__}: {exc}")
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "retrieval_unavailable",
                    "message": "the policy standard could not be retrieved",
                },
            ) from exc
        standard = resolved["standard"]
        evidence = standard_evidence = resolved["evidence"]
        if data.expense_date is not None:
            policy_date_status = resolved.get("policy_date_status", "no_applicable_policy")

    try:
        result = build_precheck(
            to_decimal(data.amount, field="amount"),
            None if standard is None else to_decimal(standard, field="standard"),
            department,
            data.expense_type,
            evidence,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail={"code": "validation_error", "message": str(exc)}
        ) from exc
    payload = precheck_payload(result, requested_by=str(principal.user_id))
    if department_name != department:
        payload["department_name"] = department_name
    payload["standard_source"] = requested_source
    # Provenance this server verified, never the caller's own text: the list stays empty
    # in explicit mode because no retrieved passage stood behind that number.
    payload["standard_evidence"] = standard_evidence
    payload["matched_expense_type"] = match_expense_type(data.expense_type)
    for key in ("lodging_city", "amount_per_person_night", "lodging_notice"):
        if key in resolved:
            payload[key] = resolved[key]
    if resolved.get("lodging_notice"):
        payload["recommendation"] = resolved["lodging_notice"]
    if data.expense_date is not None:
        payload["expense_date"] = data.expense_date.isoformat()
        payload["policy_date_status"] = policy_date_status
    if data.materials is not None:
        payload["missing_materials"] = [item for item in _EXPENSE_MATERIALS if item not in data.materials]
    if data.retain_result or details:
        payload["policy_documents"] = resolved.get("policy_documents") or []
        payload["policy_reference_complete"] = resolved.get("policy_reference_complete", not standard_evidence)
        payload["policy_deadline"] = resolved.get("policy_deadline")
    if data.retain_result:
        from app.approval.precheck_history import PrecheckHistoryUnavailable, save_receipt
        try:
            snapshot = {**payload, "evidence": payload["standard_evidence"]}
            # History is indexed by the caller's assignment. The selected reporting
            # department and its display name are recorded in the receipt payload.
            receipt = await run_in_threadpool(save_receipt, principal.user_id, principal.department or "", snapshot)
            payload.update(receipt, history_status="saved")
        except PrecheckHistoryUnavailable:
            payload["history_status"] = "unavailable"
    return payload


class ExpenseLine(BaseModel):
    expense_type: str = Field(min_length=1, max_length=80)
    expense_date: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    lodging_city: str = Field(default='', max_length=40)
    amount_per_person_night: bool = False
    materials: list[ExpenseMaterial] = Field(default_factory=list, max_length=3)


class ExpenseBatch(BaseModel):
    entries: list[ExpenseLine] = Field(min_length=1, max_length=10)
    department_key: str | None = Field(default=None, max_length=100)
    download_revision: str | None = Field(None, pattern=r'^[0-9a-f]{64}$')


@router.post("/approval/check-batch")
async def check_expenses(data: ExpenseBatch, request: Request, response: Response):
    import hashlib
    import json
    from app.approval.batch import expense_workbook, reviewed_expense
    from app.approval.assistant import retrieve_expense_hits
    from app.common.auth import principal_current_reason
    from app.common.no_store import NO_STORE_HEADERS

    response.headers.update(NO_STORE_HEADERS)
    principal = _authorized(request, ACTION_VIEW, "expense_batch")
    if data.download_revision:
        _authorized(request, ACTION_EXPORT, "expense_batch")
    # Only share retrieval within this user's request. Dates, cities and access
    # to historical editions are checked independently for each row.
    results = {}

    def search(query, caller, top_k):
        key = (query, top_k)
        if key not in results:
            results[key] = retrieve_expense_hits(query, caller, top_k=top_k)
        return results[key]

    rows = []
    for number, item in enumerate(data.entries, 1):
        if await request.is_disconnected():
            raise HTTPException(status_code=400, detail={"code": "expense_check_cancelled", "message": '已停止核对。'})
        if not item.expense_type.strip() or (match_expense_type(item.expense_type) == '住宿费'
                and (not item.lodging_city.strip() or not item.amount_per_person_night)):
            raise HTTPException(status_code=400, detail={"code": "invalid_expense_row", "message": f'请核对第 {number} 笔的费用类型、住宿城市和每人每晚的金额。'})
        check = ApprovalRequest(**item.model_dump(), standard_source=STANDARD_SOURCE_AUTO,
                                department_key=data.department_key)
        row = await _check_expense(check, principal, details=True, search=search)
        rows.append(reviewed_expense(number, row))
    reason = principal_current_reason(principal)
    if reason:
        raise HTTPException(status_code=503 if reason == 'storage_unavailable' else 403, detail=reason)
    revision = hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if data.download_revision:
        if data.download_revision != revision:
            raise HTTPException(status_code=409, detail={"code": "expense_policy_changed", "message": '适用制度或可见范围已变化，请重新核对。'})
        content = await run_in_threadpool(expense_workbook, rows)
        return Response(content, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={**NO_STORE_HEADERS, 'Content-Disposition': 'attachment; filename="expenses.xlsx"'})
    return {'rows': rows, 'revision': revision}


@router.get("/approval/prechecks")
def expense_prechecks(request: Request, q: str = "", offset: int = 0, limit: int = 30, oldest: bool = False):
    from app.approval.precheck_history import PrecheckHistoryUnavailable, list_receipts

    principal = _authorized(request, ACTION_VIEW, "approval_precheck")
    department = verify_department_self_report(
        principal, "", action=ACTION_VIEW, resource_name="approval_precheck"
    )
    try:
        if not 1 <= limit <= 30 or offset < 0 or len(q) > 160 or "\x00" in q:
            raise HTTPException(400, detail="validation_error")
        rows = list_receipts(principal.user_id, department, q=q, offset=offset, limit=limit + 1, oldest=oldest)
        return {"receipts": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}
    except PrecheckHistoryUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/approval/prechecks/{receipt_id}")
def expense_precheck_receipt(receipt_id: str, request: Request):
    from app.api.v1.chat import _document_version_for_read
    from app.approval.precheck_history import PrecheckHistoryUnavailable, read_receipt

    principal = _authorized(request, ACTION_VIEW, "approval_precheck")
    department = verify_department_self_report(
        principal, "", action=ACTION_VIEW, resource_name="approval_precheck"
    )
    try:
        receipt = read_receipt(receipt_id, principal.user_id, department)
    except PrecheckHistoryUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if receipt is None:
        raise HTTPException(status_code=404, detail="resource_not_found")
    result = receipt["payload"]
    references = result["policy_documents"]
    withheld = bool(result.get("standard_evidence") and not result.get("policy_reference_complete", False))
    try:
        for source in references:
            _document_version_for_read(request, source["filename"], ACTION_VIEW, "", source["version"])
    except HTTPException as exc:
        if exc.status_code not in (403, 404):
            raise
        withheld = True
    if withheld:
        result.pop("lodging_notice", None)
        result = {**result, "standard": None, "excess_amount": None, "excess_ratio": None,
                  "standard_evidence": [], "evidence": [], "policy_documents": [], "policy_deadline": None,
                  "status": "当前无法核对原制度", "risk_level": "unknown",
                  "recommendation": "请按当前权限重新自查后核对适用制度。", "policy_withheld": True}
    return {**result, "receipt_id": receipt["receipt_id"], "created_at": receipt["created_at"]}


@router.post("/knowledge-graph/relations")
async def add_relation(data: RelationRequest, request: Request):
    principal = _authorized(request, ACTION_UPLOAD, "knowledge_graph_relation")
    try:
        record = _graph.add_relation(
            data.source_entity,
            data.relation,
            data.target,
            data.source,
            principal=principal,
            department_ids=list(principal.department_ids) or None,
            # A candidate relation inherits the author clearance, so a reviewer can only
            # be somebody in the author's department holding at least that clearance. The
            # listing a client sees is narrower than that: every record is written
            # ``private``, and app/knowledge_graph/service.py::discloses_to honours the
            # label, so browsing another author's claim takes an administrator.
            classification=str(principal.clearance),
        )
    except ProductionReadOnlyProtection as exc:
        reason = _relation_refusal_reason()
        logger.warning(f"[Intelligence] relation write refused ({reason}): {exc}")
        record_audit(principal, "resource:upload", "denied", "knowledge_graph_relation", reason)
        # An unconfigured deployment answers 409 knowledge_graph_unconfigured, not 503
        # storage_read_only and not 404. Not 503: that means "temporarily unavailable,
        # retry later", and nothing a client retries will configure
        # KNOWLEDGE_GRAPH_STORE_PATH -- the customer would retry forever, monitoring
        # would bill a feature that was never enabled as downtime, and the audit trail
        # would blame storage for a decision the operator still has to make. Not 404
        # either: the resource exists -- the route, the collection and the promotion exit
        # are all here -- so what conflicts is this write against the current state of
        # the deployment, which is exactly the fact 409 carries. Hiding that behind "not
        # found" would be worse than stating it: a reader of the response would go and
        # fix the wrong thing. A store that was configured and then failed keeps the 503.
        raise HTTPException(
            status_code=409 if reason == REASON_UNCONFIGURED else 503, detail=reason
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="relation_source_required") from exc
    except PermissionError as exc:
        logger.warning(f"[Intelligence] relation refused: {exc}")
        # The audit line keeps the permission the caller actually lacked -- the service
        # names it -- while the response stays one stable code. Three kinds of refusal
        # (not configured, no permission, store really read-only) have to be tellable
        # apart in the trail, which is what a storage_read_only stamp on all of them
        # destroyed.
        record_audit(
            principal,
            "resource:upload",
            "denied",
            "knowledge_graph_relation",
            str(exc).strip() or "permission_denied",
        )
        detail = "authorization_unavailable" if str(exc).strip() == "department_required" else "permission_denied"
        raise HTTPException(status_code=403, detail=detail) from exc
    return record.to_dict()


@router.get("/knowledge-graph/relations")
async def list_relations(
    source_entity: str | None = None,
    relation: str | None = None,
    request: Request = None,
    document: str | None = None,
):
    """Enumerate the relations this caller may be shown.

    ``source_entity`` keeps the semantics it has always had: the whole registered name,
    character for character (app/knowledge_graph/service.py::_listing). ``document`` is the
    R344 addition and does not widen it -- the new parameter asks either end of a row, and
    asks it through the document-identity normalisation, so it is a different question and
    gets a different name. Give both and they intersect.

    ``document`` sits after ``request`` in the signature on purpose: callers in this repo
    (and in tests) pass the request positionally as the third argument, and query-parameter
    order in the response contract is not decided by signature order.
    """
    principal = _authorized(request, ACTION_VIEW, "knowledge_graph_relation")
    rows = _graph.browse(source_entity, relation, document=document, principal=principal)
    for row in rows:
        row["owned_by_me"] = row.get("owner_id") == principal.user_id
    return {"relations": rows}


@router.get("/knowledge-graph/document-extraction")
def document_extraction_status(
    request: Request, response: Response, document: str, version: int | None = Query(default=None, ge=1),
):
    from app.knowledge_graph.document_extraction import status_for_document

    principal = _authorized(request, ACTION_VIEW, "document_extraction")
    status = status_for_document(document, version, principal, graph=_graph)
    if status is None:
        raise HTTPException(status_code=404, detail="resource_not_found", headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return status


@router.get("/knowledge-graph/relations/{relation_id}/verification")
def get_relation_for_verification(relation_id: str, request: Request):
    principal = _authorized(request, ACTION_APPROVE, relation_id)
    record = _graph.get(relation_id, principal=principal)
    if record is None:
        raise HTTPException(status_code=404, detail="resource_not_found")
    if record.owner_id == principal.user_id:
        raise HTTPException(
            status_code=403,
            detail={"code": "self_verification_refused", "message": "请由另一位有审批权限的同事复核这条关系。"},
        )
    return record.to_dict()


@router.post("/knowledge-graph/relations/{relation_id}/verification")
def verify_relation(relation_id: str, data: RelationVerificationRequest, request: Request):
    principal = _authorized(request, ACTION_APPROVE, relation_id)
    try:
        existing = _graph.get(relation_id, principal=principal)
        if existing is not None and existing.promoted_definition_id:
            raise HTTPException(status_code=409, detail="relation_definition_already_published")
        source = {}
        if (existing is not None and existing.source_document_version is None
                and existing.owner_id != principal.user_id and data.outcome == "verified"):
            from app.documents.catalog import latest_document_version
            from app.api.v1.chat import _document_version_for_read

            named = data.document.strip()
            if named and latest_document_version(named) is not None:
                version = _document_version_for_read(request, named, ACTION_VIEW, "", None)
                source["document_version"] = int(version["version"])
        record = _graph.record_verification(relation_id, principal=principal, **data.model_dump(), **source)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="resource_not_found") from exc
    except RelationVersionChanged as exc:
        raise HTTPException(status_code=409, detail="relation_version_changed") from exc
    except ValueError as exc:
        messages = {
            "relation_verification_evidence_required": "核实关系时请填写核实文档和章节或页码。",
            "relation_verification_outcome": "请选择核实或驳回。",
        }
        raise HTTPException(status_code=400, detail={"code": str(exc), "message": messages.get(str(exc), "无法保存复核结果。")}) from exc
    except PermissionError as exc:
        reason = str(exc)
        record_audit(principal, ACTION_APPROVE, "denied", relation_id, reason)
        if reason == "permission_denied":
            raise HTTPException(status_code=404, detail="resource_not_found") from exc
        raise HTTPException(
            status_code=403,
            detail={"code": reason, "message": "请由另一位有审批权限的同事复核这条关系。"},
        ) from exc
    except ProductionReadOnlyProtection as exc:
        reason = _relation_refusal_reason()
        record_audit(principal, ACTION_APPROVE, "denied", relation_id, reason)
        raise HTTPException(status_code=409 if reason == REASON_UNCONFIGURED else 503, detail=reason) from exc
    record_audit(principal, ACTION_APPROVE, "allowed", record.relation_id, f"relation_{record.verification_state}")
    return record.to_dict()


def _definition_error(exc, principal, relation_id):
    import psycopg

    from app.knowledge_graph.promotion import MetricDefinitionConflict, MetricDefinitionUnavailable

    if isinstance(exc, LookupError):
        raise HTTPException(status_code=404, detail="resource_not_found") from exc
    if isinstance(exc, PermissionError):
        record_audit(principal, ACTION_APPROVE, "denied", relation_id, str(exc))
        if isinstance(exc, RelationVisibilityError):
            raise HTTPException(status_code=404, detail="resource_not_found") from exc
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, (psycopg.Error, ProductionReadOnlyProtection, MetricDefinitionUnavailable)):
        raise HTTPException(status_code=503, detail="metric_definition_unavailable") from exc
    if isinstance(exc, MetricDefinitionConflict):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/knowledge-graph/relations/{relation_id}/definition")
def publish_relation_definition(relation_id: str, data: RelationPublicationRequest, request: Request):
    import psycopg
    from app.api.v1.chat import _document_version_for_read
    from app.knowledge_graph.promotion import publish_reviewed_definition
    from app.storage.datasets import dataset_registry

    principal = _authorized(request, ACTION_APPROVE, relation_id)
    try:
        record = _graph.reviewable(relation_id, principal=principal)
        if record.verified_document_version is None:
            raise ValueError("relation_requires_versioned_source")
        _document_version_for_read(request, record.verified_document, ACTION_VIEW, "", record.verified_document_version)
        dataset = dataset_registry.get_active_by_filename(data.dataset)
        if not dataset or not authorization_decision(
            principal, dataset.resource_scope, action=ACTION_ANALYZE, require_resource_scope=True,
        ).allowed:
            raise LookupError("dataset_not_found")
        fields = data.model_dump(exclude={"dataset", "sharing"})
        for key in ("metric_id", "metric_name", "definition_version", "formula", "unit"):
            fields[key] = fields[key].strip()
        if not all(fields[key] for key in ("metric_id", "definition_version", "formula", "unit")) or any(
            not key.strip() or isinstance(value, float) and not math.isfinite(value)
            for key, value in fields["filters"].items()
        ):
            raise ValueError("invalid_metric_definition")
        from app.semantics.examples import publication_terms
        fields["definition_text"] = fields["definition_text"].strip()
        aliases = fields.pop("aliases")
        if aliases or fields["definition_text"]:
            fields["match_terms"] = publication_terms(fields["metric_name"], aliases)
        fields["source_scope"] = [dataset.dataset_id]
        published = publish_reviewed_definition(
            _graph, relation_id, principal=principal, fields=fields,
            source_version=(record.verified_document, record.verified_document_version, record.verified_section),
            shared=data.sharing == "authorized",
        )
    except (LookupError, PermissionError, ValueError, ProductionReadOnlyProtection, psycopg.Error) as exc:
        _definition_error(exc, principal, relation_id)
    reason = "shared_metric_published" if data.sharing == "authorized" else "relation_definition_published"
    record_audit(principal, ACTION_APPROVE, "allowed", relation_id, reason)
    return published.to_dict()


@router.post("/knowledge-graph/relations/{relation_id}/definition/retire")
def retire_relation_definition(relation_id: str, request: Request):
    import psycopg
    from app.knowledge_graph.promotion import retire_reviewed_definition

    principal = _authorized(request, ACTION_APPROVE, relation_id)
    try:
        record = retire_reviewed_definition(_graph, relation_id, principal=principal)
    except (LookupError, PermissionError, ValueError, ProductionReadOnlyProtection, psycopg.Error) as exc:
        _definition_error(exc, principal, relation_id)
    record_audit(principal, ACTION_APPROVE, "allowed", relation_id, "relation_definition_retired")
    return record.to_dict()


@router.post("/provenance/summary")
async def provenance_summary(data: ProvenanceRequest, request: Request):
    principal = _authorized(request, ACTION_VIEW, "provenance")
    normalized = []
    for item in data.results:
        payload = dict(item)
        payload.setdefault("worker", "unknown")
        payload.setdefault("status", "failed")
        try:
            normalized.append(AgentResult.model_validate(payload))
        except Exception as exc:
            logger.warning(f"[Intelligence] invalid agent result: {type(exc).__name__}: {exc}")
            raise HTTPException(status_code=400, detail="invalid_agent_result") from exc
    summary = build_answer_provenance(normalized)
    # These results arrive from the caller; the server has no verified run to compare
    # them against yet, so the summary must not claim otherwise.
    summary["provenance_source"] = "client_provided"
    summary["server_verified"] = False
    summary["requested_by"] = str(principal.user_id)
    return summary


@router.post("/semantics/match")
async def semantics_match(data: SemanticRequest, request: Request):
    principal = _authorized(request, ACTION_VIEW, "semantics")
    match = match_metric_definition(data.question, owner_id=str(principal.user_id), principal=principal)
    if match is None:
        return {"context": None, "definition_source": None, "provenance": None}
    provenance = match["definition"]["provenance"]
    return {
        "context": match["context"].model_dump(),
        # The context already carries definition_version and the warning; the source is
        # repeated at the top level so a caller can tell a curated metric_definitions row
        # from the code fallback without reading the warning text.
        "definition_source": provenance["source"],
        "provenance": provenance,
    }


@router.get("/semantics/metrics")
async def semantics_metrics(request: Request):
    """Every metric definition a question can be answered from, with its provenance.

    Read-only (request 2 / B-5). Each entry states its ``definition_version`` and where
    the definition came from. ``verified_against_documents`` is decided per row, not for
    the whole table: it is true only once a human has reconciled the wording against a
    named document and section (request R15-b), and the unreconciled warning stays on the
    rest, so the flag can be cleared without pretending it was never set.
    """
    principal = _authorized(request, ACTION_VIEW, "semantics")
    return metric_catalog(owner_id=str(principal.user_id), principal=principal)
