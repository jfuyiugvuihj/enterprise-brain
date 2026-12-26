"""
Day 11: Data API — Excel 画像 / 图表生成 / 报表导出
"""
import asyncio
import hashlib
import json
import mimetypes
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Annotated
from zipfile import BadZipFile

import pandas as pd
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from app.common.no_store import NO_STORE_HEADERS
from pydantic import BaseModel, Field
from app.tools.excel import (
    UnsupportedDataFile,
    accepted_data_file_extensions,
    ensure_data_file_readable,
    load_excel,
    merged_value_ranges,
    merged_values_for_preview,
    profile_dataframe,
)
from app.tools.chart import bar_chart, line_chart, pie_chart, radar_chart
from app.tools.visualize import gantt_chart, mindmap
from app.tools.export import generate_pdf_report, export_to_excel
from app.common.logger import logger
from app.api.v1.restricted import DATA_FILE_TEMPLATE, restricted_summary
from app.common.audit import record_audit, record_resource_denials
from app.common import department_directory
from app.common.authorization import authorize_request, principal_from_request
from app.common.permissions import (
    BUSINESS_ROLES,
    ACTION_ANALYZE,
    ACTION_MANAGE_USERS,
    ACTION_DELETE,
    ACTION_DOWNLOAD,
    ACTION_EXPORT,
    ACTION_UPLOAD,
    ACTION_VIEW,
)
from app.common.policy import authorization_decision, _classification_level
from app.common.rbac import filter_dataframe_rows_with_scope
from app.documents.file_security import (
    DatasetFilenameConflictError,
    UploadSecurityError,
    guard_dataset_name_conflict,
    inspect_dataset_upload,
    sanitize_upload_filename,
)
from app.documents.knowledge_ingest import index_dataset_copy
from app.storage import artifacts as artifact_storage, department_mapping
from app.storage.calculations import calculation_storage
from app.storage.datasets import DatasetOwnerScopeMissing, DatasetRowConflict, dataset_registry
from app.storage.persistence import PersistenceWriteError
from app.tools.gross_margin import (
    COST_COLUMN,
    DATE_COLUMN,
    FORMULA,
    PRODUCT_COLUMN,
    REFUND_DATE_COLUMN,
    SALES_COLUMN,
    GrossMarginInputError,
    calculate_gross_margin,
)

router = APIRouter()
DATA_DIR = os.getenv("DATA_DIR", "./data")


async def _publish_dataset_update(principal, record, file_path, df, department, visibility):
    """Publish vectors, data lineage and knowledge catalogue in one PG transaction."""
    from app.storage.datasets import DatasetRegistry, PostgresDatasetTableStore
    from app.documents.catalog import record_document_version
    from app.documents.knowledge_ingest import classification_level_for
    from app.common.auth import get_user
    from app.agents.contracts import Principal
    published = {}

    def publish(connection):
        current_user = get_user(principal.user_id)
        if (not current_user or current_user.get('status', 'active') != 'active'
                or current_user.get('must_change_password')
                or int(current_user.get('auth_version', 0)) != principal.auth_version):
            raise PermissionError('account_changed')
        current = Principal.from_user(current_user)
        registry = DatasetRegistry(root=dataset_registry.root,
            metadata_path=dataset_registry.metadata_path,
            store=PostgresDatasetTableStore(connection=connection))
        connection.execute('SELECT dataset_id FROM datasets WHERE dataset_id=%s FOR UPDATE', (record.dataset_id,)).fetchone()
        actual = registry.get(record.dataset_id)
        if (actual is None or not authorization_decision(current, actual.resource_scope,
                action=ACTION_UPLOAD, require_resource_scope=True).allowed
                or (current.role == 'staff' and actual.owner_id != current.user_id)):
            raise PermissionError('permission_denied')
        updated = registry.register(file_path, principal=current, filename=record.filename,
            expected_version_id=record.version_id,
            schema_snapshot={'columns': list(map(str, df.columns)), 'rows': int(len(df))})
        metadata = record_document_version(record.filename, classification_level_for(updated.classification),
            department, str(file_path), owner_id=updated.owner_id, size_bytes=file_path.stat().st_size,
            parse_status='ready', index_status='indexed', visibility=visibility, connection=connection)
        published.update(dataset=updated, metadata=metadata)

    receipt = await index_dataset_copy(display_filename=record.filename, storage_path=file_path,
        department=department, classification=record.classification,
        retriever=_knowledge_base_retriever(), owner_id=record.owner_id, publish=publish, visibility=visibility)
    if receipt.get('status') != 'indexed' or 'dataset' not in published:
        record_audit(principal, ACTION_UPLOAD, 'failed', record.dataset_id, 'dataset_version_not_published',
            before_summary={'version_id': record.version_id})
        current = dataset_registry.get(record.dataset_id)
        if current is None or current.version_id != record.version_id:
            raise HTTPException(status_code=409, detail='dataset_version_changed')
        raise HTTPException(status_code=503, detail='dataset_update_not_published')
    from app.documents.catalog import _record_local_version
    _record_local_version(published['metadata'])
    record_audit(principal, ACTION_UPLOAD, 'succeeded', record.dataset_id, 'dataset_version_published',
        before_summary={'version_id': record.version_id},
        after_summary={'version_id': published['dataset'].version_id})
    return published['dataset'], receipt
os.makedirs(DATA_DIR, exist_ok=True)
#: 收口名单不是另一份手抄：它就是 app/tools/excel.py 那张「扩展名 -> 读引擎」的声明表
#: （`DATA_READ_ENGINES`）现算出来的键。上一版这里写着 {".xlsx", ".xls", ".csv"}，而 .xls 的
#: 引擎（xlrd）从来不在依赖里 —— 闸门放了行，脚下那条腿是断的，客户传 .xls 换来一条 500。
#: 今天加一枚没有引擎的后缀，tests/test_r336_read_engine_backs_the_whitelist.py 当场咬人。
DATA_FILE_EXTENSIONS = accepted_data_file_extensions()
# A dataset is owned by the account that uploaded it, and the registry derives that
# ownership from a department scope. An account without one - the first administrator
# of a fresh install, unless AUTH_DEPARTMENT named its department - can sign in and
# manage users but cannot own data, which is a refusal, not a server fault.
# R714: that refusal is recognized here by its type, never by its sentence. Until now this
# route compared ``str(exc)`` against a copy of the registry's own words, so rewording the
# prose anywhere in storage silently changed what a department-free caller hears, and the
# copy here was a second statement of a rule the registry states once. The type is the
# contract; the sentence is prose.
OWNER_SCOPE_REQUIRED = "department_scope_required"

# R180: file-level authorization (app/common/policy.py) and row-level ownership
# (app/common/rbac.py) are two independent judgments; the preview route only ever
# ran the first one (criterion 1). The two public codes below are NOT a new error
# shape: they are the already-ratified members of app/agents/contracts.py
# ErrorEnvelope.code, also consumed by frontend/src/lib/errcodes.js and emitted on the
# tool leg by app/agents/tools.py. Which rbac reason earns which code is decided in
# exactly ONE place -- the translation layer in tools.py -- so this route asks that
# layer instead of restating its table (test_r64_row_scope_error_codes forbids a second
# copy); the two strings are pinned against the canonical ones by test_r180.
ROW_SCOPE_DENIED = "row_scope_denied"
NO_VISIBLE_ROWS = "no_visible_rows"


def _format_data_file_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _dataset_row_owner_id(record) -> str | None:
    """The owning account of one catalogue row, spelled the way the document catalogue spells it.

    The value is the ``DatasetRecord.owner_id`` this route already holds, so reading it opens no
    second lookup and no second permission chain, and it never travels for a row the caller was
    refused at. The unowned rule is the one in ``app/documents/catalog.py::public_document_row``
    (``None if _is_unowned(value) else str(value)``, unowned meaning ``None`` or whitespace-only),
    restated here instead of imported so an API router does not grow a new import edge into the
    document layer for one field: an empty owner is ``None``, never ``""`` and never a word like
    未分配. A row the registry never heard of (``record is None``) has no owner to state and answers
    ``None`` as well -- the key is present on every row, because "nobody is on record" and "this
    surface does not speak about owners" are different answers.

    R337 gives one more shape that same answer: a record object carrying no owner column at all (a
    hand-built row, never one ``app/storage/datasets.py`` produces -- it fills ``owner_id`` for every
    row it reads) is nobody-on-record too, and answers ``None``. It must not raise: inside the preview
    route an ``AttributeError`` would surface as a 500 `dataset_preview_failed`, which reports a
    missing ownership field as a server fault.
    """
    try:
        value = None if record is None else record.owner_id
    except AttributeError:
        return None
    if value is None or str(value).strip() == "":
        return None
    return str(value)


def _safe_data_filename(filename: str) -> str:
    """Filename legality for a dataset, answered by the guard the knowledge base uses.

    R700 judgement 2. This was a private two-line rule that quietly *stripped* directories
    out of a name (`Path("a/b.csv").name` -> `b.csv`) and waved a disguise like
    `policy.pdf.xlsx` through. It now asks `app/documents/file_security.py`, the same guard
    POST /api/v1/upload refuses with: a path separator, a leading dot and a middle
    extension that is itself a document or executable suffix are all refusals. The public
    code stays the documented `invalid_filename`, so no response shape moves and
    `frontend/src/lib/errcodes.js` gains no key.
    """
    try:
        return sanitize_upload_filename(filename)
    except UploadSecurityError as exc:
        raise HTTPException(status_code=400, detail="invalid_filename") from exc


def _knowledge_base_retriever():
    """The handle that answers knowledge-base reads today, borrowed from the route that owns it.

    R700 writes through it instead of building a `DocumentRetriever` of its own because the
    hot subset of the index lives per handle: a private handle would park the new rows in
    the durable store while the handle that answers questions keeps answering without them
    until the next process start. The import is lazy -- `app/api/v1/chat.py` constructs its
    handle at import time, and this route must stay loadable without pulling that along.
    """
    from app.api.v1 import chat

    return chat.retriever


def _refuse_unreadable_data_file(filename: str) -> None:
    """收口名单之外的数据文件：400 具名拒绝，不是 500「系统坏了」。

    判据只有 `app/tools/excel.py` 那一处（`ensure_data_file_readable`），本函数只负责把它翻成
    HTTP 形状：`code` 复用封闭枚举里已有的 `unsupported_file`（零新增错误码），`message` 是给
    员工的那句下一步做什么。上传与预览两条腿都问这一处，不各写一份后缀判断。
    """
    try:
        ensure_data_file_readable(filename)
    except UnsupportedDataFile as exc:
        raise HTTPException(
            status_code=400, detail={"code": exc.code, "message": str(exc)}
        ) from exc


def _resolve_data_path(filename: str) -> Path:
    safe_name = _safe_data_filename(filename)
    path = Path(DATA_DIR) / safe_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="resource_not_found")
    return path


def _authorized_dataset(request: Request, filename: str, action: str):
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    record = dataset_registry.get_active_by_filename(_safe_data_filename(filename))
    if record is None:
        raise HTTPException(status_code=404, detail="resource_not_found")
    decision = authorization_decision(
        principal,
        record.resource_scope,
        action=action,
        require_resource_scope=True,
    )
    record_audit(
        principal,
        action,
        "allowed" if decision.allowed else "denied",
        record.dataset_id,
        decision.reason_code,
    )
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason_code)
    return record


class DatasetDepartmentMapping(BaseModel):
    expected_version_id: str = Field(min_length=1)
    expected_revision: int = Field(ge=0)
    column: str = Field(min_length=1, max_length=512)
    values: dict[str, str] = Field(max_length=5000)
    grant_access: bool = False


def _mapping_preview(record, column, entry):
    import hashlib

    with open(record.storage_path, 'rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != record.content_sha256:
            raise department_mapping.MappingConflict('文件内容与登记版本不一致，请重新上传。')
    selected = column if column is not None else (entry or {}).get('column', '')
    columns, frames = department_mapping.inspect_frames(record.storage_path, selected)
    counts = {}
    total = missing = 0
    for frame in frames:
        total += len(frame)
        if not selected or selected not in frame:
            missing += len(frame)
            continue
        for raw in frame[selected]:
            value = department_mapping.source_value(raw)
            if value:
                counts[value] = counts.get(value, 0) + 1
            else:
                missing += 1
    mapping = {key: entry[key] for key in ('column', 'values', 'grant_access')} if entry else None
    assignments = mapping['values'] if mapping and mapping['column'] == selected else {}
    return {'version_id': record.version_id, 'revision': entry['revision'] if entry else 0,
            'columns': columns, 'values': [{'value': value, 'rows': counts[value]} for value in sorted(counts)],
            'unassigned_rows': missing + sum(count for value, count in counts.items() if value not in assignments),
            'total_rows': total, 'mapping': mapping, 'departments': department_directory.list_departments()}


@router.get('/data-files/{filename}/department-mapping')
def get_dataset_department_mapping(filename: str, request: Request, response: Response, column: str | None = None):
    authorize_request(request, ACTION_MANAGE_USERS, resource_name='dataset_department_mapping')
    record = _authorized_dataset(request, filename, ACTION_VIEW)
    response.headers.update(NO_STORE_HEADERS)
    try:
        return _mapping_preview(record, column, department_mapping.read_mapping(record.version_id))
    except department_mapping.MappingConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (department_mapping.MappingUnavailable, department_directory.DirectoryUnavailable, OSError) as exc:
        raise HTTPException(status_code=503, detail='部门映射暂时无法读取。') from exc


@router.put('/data-files/{filename}/department-mapping')
def put_dataset_department_mapping(filename: str, payload: DatasetDepartmentMapping, request: Request, response: Response):
    authorize_request(request, ACTION_MANAGE_USERS, resource_name='dataset_department_mapping')
    record = _authorized_dataset(request, filename, ACTION_VIEW)
    response.headers.update(NO_STORE_HEADERS)
    if payload.expected_version_id != record.version_id:
        raise HTTPException(status_code=409, detail='数据文件版本已变化，请刷新后重试。')
    try:
        previous = department_mapping.read_mapping(record.version_id)
        preview = _mapping_preview(record, payload.column, previous)
        if payload.column not in preview['columns'] or not payload.values:
            raise HTTPException(status_code=422, detail='请选择部门列，并至少为一个值分配部门。')
        if set(payload.values) - {row['value'] for row in preview['values']}:
            raise HTTPException(status_code=422, detail='映射包含表格里没有的值，请重新读取。')
        if set(payload.values.values()) - {row['key'] for row in preview['departments']}:
            raise HTTPException(status_code=422, detail='映射包含无效部门，请重新选择。')
        mapping = {'column': payload.column, 'values': payload.values, 'grant_access': payload.grant_access}
        department_mapping.save_mapping(record, payload.expected_revision, mapping)
        entry = department_mapping.read_mapping(record.version_id)
        updated = _mapping_preview(record, payload.column, entry)
        record_audit(principal_from_request(request), ACTION_MANAGE_USERS, 'allowed', record.dataset_id,
                     'dataset_department_mapping_published', after_summary={
                         'version_id': record.version_id, 'revision': updated['revision'],
                         'mapped_value_count': len(payload.values), 'grant_access': payload.grant_access,
                     })
        return updated
    except department_mapping.MappingConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (department_mapping.MappingUnavailable, department_directory.DirectoryUnavailable, OSError) as exc:
        raise HTTPException(status_code=503, detail='部门映射暂时无法保存，请刷新核对。') from exc


class TableSource(BaseModel):
    filename: str = Field(min_length=1)
    version_id: str = Field(min_length=1)


class GrossMarginRequest(BaseModel):
    sales: TableSource
    cost: TableSource
    start_date: date
    end_date: date
    cost_basis_confirmed: bool = False


def _authorized_table_source(request, selected, principal):
    message = '所选资料暂不可用，请核对两份资料并重新选择。'
    try:
        current = _authorized_dataset(request, selected.filename, ACTION_ANALYZE)
    except HTTPException as exc:
        if exc.status_code not in (403, 404):
            raise
        raise HTTPException(status_code=404, detail=message) from exc
    if current.version_id != selected.version_id:
        raise HTTPException(status_code=409, detail='dataset_version_changed')
    version = dataset_registry.resolve_version(current.filename, current.version_id)
    scope = version.resource_scope if version else None
    if not authorization_decision(principal, scope, action=ACTION_ANALYZE, require_resource_scope=True).allowed:
        raise HTTPException(status_code=404, detail=message)
    return version


class ReconciliationSource(TableSource):
    key: str = Field(min_length=1, max_length=256)
    amount: str = Field(min_length=1, max_length=256)


class ReconciliationRequest(BaseModel):
    orders: ReconciliationSource
    receipts: ReconciliationSource
    download_revision: str | None = Field(None, pattern=r'^[0-9a-f]{64}$')


def _reconciliation_frame(record, selected, principal):
    path = Path(record.storage_path)
    if not _preview_digest_matches(path, record.content_sha256):
        raise HTTPException(status_code=409, detail='dataset_version_changed')
    mapping = department_mapping.mapping_for_path(path, version_id=record.version_id, enforce_dataset_grant=True)
    if mapping == {}:
        raise HTTPException(status_code=409, detail='dataset_version_mapping_unavailable')
    frame = department_mapping.load_rows(path, mapping=mapping, text_columns=(selected.key, selected.amount))
    visible, _ = filter_dataframe_rows_with_scope(frame, role=principal.role, department=principal.department,
                                                  dept_mapping=mapping, department_ids=principal.department_ids)
    return visible, _row_mapping_rules(mapping)


@router.post('/data-files/reconcile')
def reconcile_tables(data: ReconciliationRequest, request: Request, response: Response):
    from app.common.auth import principal_current_reason
    from app.semantics.receivables import reconcile, workbook

    response.headers.update(NO_STORE_HEADERS)
    principal = _authorized_principal(request, ACTION_ANALYZE)
    inputs = (data.orders, data.receipts)
    if data.download_revision:
        _authorized_principal(request, ACTION_EXPORT)
        for source in inputs:
            _authorized_dataset(request, source.filename, ACTION_DOWNLOAD)
    records = [_authorized_table_source(request, source, principal) for source in inputs]
    if records[0].dataset_id == records[1].dataset_id:
        raise HTTPException(status_code=400, detail='请分别选择订单表和回款表。')
    try:
        scoped = [_reconciliation_frame(record, source, principal) for record, source in zip(records, inputs)]
    except (OSError, ValueError, BadZipFile) as exc:
        raise HTTPException(status_code=400, detail='无法读取表格，请检查文件格式和列名。') from exc
    if sum(len(frame) for frame, _ in scoped) > 50000:
        raise HTTPException(status_code=400, detail='两张表合计超过五万条，请先按相同期间缩小核对范围。')
    try:
        result = reconcile(scoped[0][0], scoped[1][0], data.orders.key, data.orders.amount,
                           data.receipts.key, data.receipts.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    revision = hashlib.sha256(json.dumps([[s.model_dump() for s in inputs], result],
                                         sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if data.download_revision and revision != data.download_revision:
        raise HTTPException(status_code=409, detail='核对范围已变化，请重新核对后下载。')
    content = workbook(result, inputs) if data.download_revision else None
    reason = principal_current_reason(principal)
    if reason:
        raise HTTPException(status_code=503 if reason == 'storage_unavailable' else 403, detail=reason)
    for source, previous, (_, mapping) in zip(inputs, records, scoped):
        current = _authorized_table_source(request, source, principal)
        latest = department_mapping.mapping_for_path(Path(current.storage_path),
            version_id=current.version_id, enforce_dataset_grant=True)
        if current != previous or latest == {} or _row_mapping_rules(latest) != mapping:
            raise HTTPException(status_code=409, detail='dataset_version_changed')
    record_audit(principal, ACTION_EXPORT if content else ACTION_ANALYZE, 'succeeded',
                 records[0].dataset_id, 'orders_reconciled',
                 after_summary={'source_version_ids': [r.version_id for r in records],
                                'matched': result['matched'], 'unresolved': result['unresolved']})
    if content:
        return Response(content, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={**NO_STORE_HEADERS, 'Content-Disposition': 'attachment; filename="orders.xlsx"'})
    return {**result, 'revision': revision}


def _margin_frame(record, principal, amount_column):
    path = Path(record.storage_path)
    with path.open('rb') as data:
        if hashlib.file_digest(data, 'sha256').hexdigest() != record.content_sha256:
            raise GrossMarginInputError('资料内容与登记版本不一致，请重新上传或更新版本。')
    mapping = department_mapping.mapping_for_path(path, version_id=record.version_id, enforce_dataset_grant=True)
    frame = department_mapping.load_rows(path, mapping=mapping,
        text_columns=(DATE_COLUMN, PRODUCT_COLUMN, amount_column, REFUND_DATE_COLUMN))
    visible, _ = filter_dataframe_rows_with_scope(frame, role=principal.role, department=principal.department,
                                                  dept_mapping=mapping, department_ids=principal.department_ids)
    return visible


@router.post('/data-files/gross-margin')
def gross_margin(data: GrossMarginRequest, request: Request, response: Response):
    """Use the regular dataset and calculation permissions for both inputs."""
    from app.common.auth import principal_current_reason

    response.headers.update(NO_STORE_HEADERS)
    principal = _authorized_principal(request, ACTION_ANALYZE)
    if not data.cost_basis_confirmed:
        raise HTTPException(status_code=400, detail='请确认成本表是同期间已结转的商品销售成本，且已处理退款冲回。')
    sales = _authorized_table_source(request, data.sales, principal)
    cost = _authorized_table_source(request, data.cost, principal)
    if sales.dataset_id == cost.dataset_id:
        raise HTTPException(status_code=400, detail='请选择不同的销售表和成本表。')
    try:
        result = calculate_gross_margin(_margin_frame(sales, principal, SALES_COLUMN),
                                        _margin_frame(cost, principal, COST_COLUMN), data.start_date, data.end_date)
    except GrossMarginInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (ValueError, OSError, BadZipFile) as exc:
        raise HTTPException(status_code=400, detail='无法读取所选资料，请重新选择并核对版次。') from exc

    reason = principal_current_reason(principal)
    if reason:
        raise HTTPException(status_code=503 if reason == 'storage_unavailable' else 403, detail=reason)
    _authorized_table_source(request, data.sales, principal)
    _authorized_table_source(request, data.cost, principal)
    sources = [{'kind': kind, 'filename': record.filename, 'version_id': record.version_id,
                'sha256': record.content_sha256} for kind, record in (('sales', sales), ('cost', cost))]
    result['sources'] = sources
    try:
        run = calculation_storage.start_run(principal.user_id, sales.version_id, principal.request_id, {
            'operation': 'gross_margin', 'filename': sales.filename, 'source_version_ids': [sales.version_id, cost.version_id],
            'period': result['period'], 'currency': result['currency'], 'cost_basis_confirmed': True,
            'role': principal.role, 'department': principal.department, 'clearance': principal.clearance,
            'authorization_department_ids': sorted(principal.department_ids),
            'scope': {'department_ids': artifact_storage.owner_department_scope(principal) or list(sales.department_ids),
                      'classification': max((sales.classification, cost.classification), key=_classification_level)},
        }, formula=FORMULA)
        calculation_storage.complete_run(run['calculation_run_id'], result)
    except PersistenceWriteError as exc:
        raise HTTPException(status_code=503, detail='calculation_history_unavailable') from exc
    record_audit(principal, ACTION_ANALYZE, 'succeeded', run['calculation_run_id'], 'gross_margin_calculated',
                 after_summary={'source_version_ids': [sales.version_id, cost.version_id], 'period': result['period']})
    return {**result, 'calculation_run_id': run['calculation_run_id']}


class PairedNumber(BaseModel):
    calculation: str = ""
    orders: ReconciliationSource | None = None
    receipts: ReconciliationSource | None = None
    revision: str = ""
    index: int = Field(ge=0, le=2)
    code: str = ""
    shown: str
    download: bool = False


@router.post("/data-files/paired-number")
async def paired_number(selection: PairedNumber, request: Request, response: Response):
    from app.agents.number_sources import detail_workbook
    from app.agents.paired_sources import paired_details
    from app.common.auth import principal_current_reason

    response.headers.update(NO_STORE_HEADERS)
    owner = _authorized_principal(request, ACTION_ANALYZE)
    if selection.download:
        _authorized_principal(request, ACTION_EXPORT)
    saved = run = None
    if selection.calculation and not selection.orders and not selection.receipts:
        run = calculation_storage.get(selection.calculation)
        if (not run or run["owner_id"] != owner.user_id or run["status"] != "completed"
                or run["parameters"].get("operation") != "gross_margin" or not calculation_storage.can_view(run, owner)):
            raise HTTPException(404, "resource_not_found")
        saved = run["result"]
        refs = [TableSource(**row) for row in saved["sources"]]
    elif selection.orders and selection.receipts and not selection.calculation and selection.revision:
        refs = [selection.orders, selection.receipts]
    else:
        raise HTTPException(400, "invalid_selection")

    async def snapshot():
        pairs = []
        for ref in refs:
            current = _authorized_dataset(request, ref.filename, ACTION_DOWNLOAD if selection.download else ACTION_VIEW)
            if not run and current.version_id != ref.version_id:
                raise HTTPException(409, "source_changed")
            original = _pinned_preview_record(current, ref.version_id, owner)
            pairs.append((original, await _pinned_preview_mapping(current, original)))
        if len(pairs) != 2 or pairs[0][0].dataset_id == pairs[1][0].dataset_id:
            raise HTTPException(409, "source_changed")
        return pairs

    try:
        inputs = await snapshot()
        result = await asyncio.to_thread(paired_details, inputs, owner, selection, saved)
        content = await asyncio.to_thread(detail_workbook, result) if selection.download else None
        if principal_current_reason(owner) or inputs != await snapshot() or (run and not calculation_storage.can_view(run, owner)):
            raise HTTPException(409, "source_changed")
        if content is not None:
            return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={**NO_STORE_HEADERS, "Content-Disposition": 'attachment; filename="sources.xlsx"'})
        return result
    except (ValueError, KeyError, TypeError, OSError, BadZipFile) as exc:
        raise HTTPException(409, "cannot_verify_original") from exc


def _json_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def build_dataframe_preview(df: pd.DataFrame, filename: str, limit: int = 100, *, rows_limited: bool = False) -> dict:
    df, merge_notes = merged_values_for_preview(df, merged_value_ranges(df), rows_limited=rows_limited)
    sample = df.head(limit)
    rows = [
        {str(key): _json_value(value) for key, value in row.items()}
        for row in sample.to_dict(orient="records")
    ]
    return {
        "filename": filename,
        "columns": [str(column) for column in df.columns],
        "rows": rows,
        "profile": profile_dataframe(df),
        "truncated": len(df) > limit,
        **({"merge_notice": " ".join(merge_notes)} if merge_notes else {}),
    }


def _row_scope_status(scope_info: dict) -> dict:
    """Turn one row-level filtering result into a status layer for the route body.

    This is the row-level judgment, kept in its own field and deliberately separate
    from the file-level grant `_authorized_dataset` already produced (criterion 1):
    the two are not to be folded into each other's return. It carries counts and a
    stable code only -- no data rows, no column names, no other account's department
    (criterion 4). When a frame had rows but the caller may see none of them, the code
    and the sentence come from the tool leg's translation layer, which shares one
    judgement source for both: it says `row_scope_denied` only when rbac can show the
    department dimension really hid rows, and the neutral `no_visible_rows` when it
    cannot -- so a frame cleared by some other, unratified dimension is never dressed
    up as a permission call, and a real refusal never degrades into an empty list or a
    bare "empty table" (criteria 2 and 3). A genuinely empty table (rows_in == 0) is
    left to the R170 `empty` profile marker with a blank code, and an administrator or
    any caller who does get rows keeps a blank code.
    """
    # Lazy: main.py does not load app.agents.tools at startup, and pulling langchain in
    # through a router import is what chat.py deliberately avoids at module top.
    from app.agents.tools import _row_scope_code, _row_scope_reason

    rows_in = int(scope_info.get("rows_in") or 0)
    rows_visible = int(scope_info.get("rows_visible") or 0)
    limited = rows_visible < rows_in
    # Only a frame that came back with nothing left is this layer's to explain; a
    # partially visible frame is a normal answer and an empty table is R170's.
    cleared = rows_in > 0 and rows_visible == 0
    code = _row_scope_code(scope_info) if cleared else ""
    message = _row_scope_reason(scope_info) if cleared else ""
    status = {
        "code": code,
        "reason_code": str(scope_info.get("reason_code") or ""),
        "rows_in": None if limited else rows_in,
        "rows_visible": rows_visible,
        "limited": limited,
    }
    if message:
        status["message"] = message
    return status


# ==================== Excel 上传 + 画像 ====================

@router.get("/data-files")
async def list_data_files(request: Request = None):
    return await asyncio.to_thread(_list_data_files, request)


def _list_data_files(request: Request | None, *, header_filter=None):
    files = []
    # A registered file the caller is refused at the file level is neither appended to
    # `files` nor dropped in silence: it is counted and its reason kept, so the catalogue
    # can say "these exist but you cannot see them" without naming them (naming a resource
    # an account has no scope for is its own leak, and every other dataset route already
    # hides behind 403/404). R180 criteria 2/3/4. Nothing about the tally is shaped here
    # any more: the leg hands its own (dataset id, reason code) pairs to the one shared
    # builder (app/api/v1/restricted.py) and that one sentence template - the canon is
    # `restricted -> the one shared projection` in docs/api/contract-v1.md, and
    # tests/test_r200_restricted_single_source.py keeps every exit honest to it.
    restricted_withheld: list[tuple[str, str]] = []
    principal = principal_from_request(request) if request is not None else None
    for record in dataset_registry.active_records():
        path = Path(record.storage_path)
        if path.suffix.lower() not in DATA_FILE_EXTENSIONS:
            continue
        if request is not None:
            decision = authorization_decision(
                principal,
                record.resource_scope,
                action=ACTION_VIEW,
                require_resource_scope=True,
            )
            if not decision.allowed:
                # Registered, present, refused at the file level. The old code just
                # continued: "there is a file you cannot open" answered exactly like
                # "there is no file", with no audit trail. Now it both speaks and lands
                # on the audit path (subject / dataset id / verdict, zero body).
                restricted_withheld.append((record.dataset_id, decision.reason_code))
                continue
        if header_filter is not None and not header_filter(path):
            continue
        stat = path.stat()
        item = {
            "filename": record.filename,
            "owner_id": _dataset_row_owner_id(record),
            "size": stat.st_size,
            "size_label": _format_data_file_size(stat.st_size),
            "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
            "extension": Path(record.filename).suffix.lower(),
            "_modified_timestamp": stat.st_mtime,
        }
        item.update(
            {
                "dataset_id": record.dataset_id,
                "version_id": record.version_id,
                "classification": record.classification,
                "classification_level": _classification_level(record.classification),
                "department_ids": list(record.department_ids),
            }
        )
        files.append(item)
    restricted_count = len(restricted_withheld)
    files.sort(key=lambda item: item["_modified_timestamp"], reverse=True)
    for item in files:
        item.pop("_modified_timestamp")
    result = {"files": files}
    if restricted_count:
        record_resource_denials(principal, ACTION_VIEW, restricted_withheld)
        result["restricted"] = restricted_summary(restricted_withheld, DATA_FILE_TEMPLATE)
    return result


@router.post("/upload-excel")
async def upload_excel(
    request: Request,
    file: UploadFile = File(...),
    classification: Annotated[str | None, Form()] = None,
    new_version: Annotated[bool, Form()] = False,
    expected_version_id: Annotated[str | None, Form()] = None,
):
    """上传 Excel/CSV → 解析 → 返回数据画像，并把同一份表格并进知识库（R700）。"""
    filename = _safe_data_filename(file.filename)
    principal = _authorized_principal(request, ACTION_UPLOAD)
    if new_version:
        # A new version is an update of an existing dataset, never a way to create one
        # under an already-used name. The registry keeps the dataset id and appends a
        # version row, so alert finding keys stay stable across a data refresh.
        existing = dataset_registry.get_active_by_filename(filename)
        if existing is None:
            raise HTTPException(status_code=404, detail="resource_not_found")
        record = _authorized_dataset(request, filename, ACTION_UPLOAD)
        if expected_version_id is not None and expected_version_id != record.version_id:
            raise HTTPException(status_code=409, detail='dataset_version_changed')
        expected_version_id = record.version_id
        from app.documents.catalog import latest_document_version
        knowledge = latest_document_version(filename) or {}
        knowledge_department = str(knowledge.get('department') or '')
        knowledge_visibility = str(knowledge.get('visibility') or 'private')
        if not knowledge_department and len(record.department_ids) == 1:
            knowledge_department = str(record.department_ids[0])
        from app.common.departments import canonical_department
        if canonical_department(knowledge_department) not in {canonical_department(v) for v in record.department_ids}:
            raise HTTPException(status_code=409, detail='dataset_scope_requires_management')
        if principal.role == "staff" and str(record.owner_id) != str(principal.user_id):
            raise HTTPException(status_code=403, detail="owner_mismatch")
        if classification is not None and _classification_level(classification) != _classification_level(record.classification):
            raise HTTPException(status_code=400, detail="classification_change_requires_management")
        classification = record.classification
    # 冲突那一格今天起由 `app/documents/file_security.py` 定夺（R700 判据②）：登记表还是本路由
    # 自己查（只有它认得自己的账），但「同名即拒、不是新版本」这条规则写在两路共读的那本字典
    # 旁边，数据集不会悄悄长出知识库的版本语义，反过来也不会。
    else:
        try:
            guard_dataset_name_conflict(filename, dataset_registry.get_active_by_filename(filename))
            from app.documents.catalog import latest_document_version
            guard_dataset_name_conflict(filename, latest_document_version(filename))
        except DatasetFilenameConflictError as exc:
            raise HTTPException(status_code=409, detail="dataset_filename_conflict") from exc
        if classification is None:
            classification = "1"
    if not isinstance(classification, str) or _classification_level(classification) not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="invalid_classification")
    if _classification_level(classification) > principal.clearance:
        raise HTTPException(status_code=400, detail="invalid_classification")
    # 拒绝发生在落盘之前：读不动的格式既不该留在 DATA_DIR 里，也不该走到 load_excel 那一步
    # 才炸出一条 import 失败（那正是旧版 .xls 的下场）。
    _refuse_unreadable_data_file(filename)
    file_path = dataset_registry.new_version_path(filename)
    content = await file.read()
    # 类型与表头两格同样并进那本字典：后缀必须在 `_ALLOWED_TYPES` 里，表头字节必须对得上那一格
    # 声明的签名。于是同一份文件在两条上传路上答同一个码——伪造的 .xlsx 在写第一个字节之前就被
    # 拒（过去它先落盘，再在 openpyxl 上炸成一条 500），与 POST /upload 对同一份文件的答复一致。
    try:
        inspect_dataset_upload(filename, content)
    except UploadSecurityError as exc:
        raise HTTPException(
            status_code=400, detail=getattr(exc, "code", None) or "unsupported_file"
        ) from exc

    temp_path = file_path.with_name(f".{file_path.name}.upload")
    with open(temp_path, "wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, file_path)

    try:
        df = await asyncio.to_thread(load_excel, str(file_path))
        if new_version:
            original_frame = await asyncio.to_thread(load_excel, record.storage_path)
            import hashlib
            if hashlib.sha256(content).hexdigest() == record.content_sha256:
                dataset, receipt = record, {'status': 'unchanged'}
            else:
                dataset, receipt = await _publish_dataset_update(principal, record, file_path, df, knowledge_department, knowledge_visibility)
        else:
            dataset = dataset_registry.register(file_path, principal=principal, filename=filename, classification=classification)
    except Exception as exc:
        if file_path.exists():
            file_path.unlink()
        if isinstance(exc, DatasetOwnerScopeMissing):
            raise HTTPException(status_code=403, detail=OWNER_SCOPE_REQUIRED) from exc
        if isinstance(exc, DatasetRowConflict):
            raise HTTPException(status_code=409, detail='dataset_version_changed') from exc
        raise
    if Path(dataset.storage_path).resolve() != file_path.resolve():
        file_path.unlink()
    preview = build_dataframe_preview(df, filename)
    # R337: 上传回执也是资源出口，owner 只能走目录列表那一枚同源 helper。取值用一枚局部名，是为了让
    # 「读的就是手上这枚 dataset」在形状上也是一眼可读的一件事；不开第二次查询，也不长第二条权限链。
    owner_id = _dataset_row_owner_id(dataset)
    preview.update(
        {
            "dataset_id": dataset.dataset_id,
            "version_id": dataset.version_id,
            "classification": dataset.classification,
            "owner_id": owner_id,
            **({'version_unchanged': dataset.version_id == expected_version_id} if new_version else {}),
        }
    )

    # R700 判据①：这条表格的第二条命。入库只走知识库既有那条腿的四个出口（正文=loader 的
    # load_document，值不值得入=documents/index_policy 的判定，写=retriever.add_document，
    # 关键词=tools.rebuild_bm25），本路由不另起第二套入库腿，也不新增任何 Chroma 写点。
    # 读数只进日志：数据集那一半的字段与状态码一个字不许改（判据②），所以知识库这一腿
    # 无论成功、被策略排除、还是模型没在，都不许把一次已注册成功的上传回报成故障。
    if new_version:
        old_columns, new_columns = set(map(str, original_frame.columns)), set(map(str, df.columns))
        preview['version_change'] = {'previous_version_id': record.version_id, 'version_id': dataset.version_id,
            'previous_rows': len(original_frame), 'rows': len(df),
            'added_columns': sorted(new_columns - old_columns), 'removed_columns': sorted(old_columns - new_columns)}
        preview['knowledge_index'] = receipt
        return preview
    await index_dataset_copy(
        display_filename=filename,
        storage_path=dataset.storage_path,
        department=str(knowledge_department if new_version else getattr(principal, "department", "") or ""),
        classification=dataset.classification,
        retriever=_knowledge_base_retriever(),
        owner_id=str(dataset.owner_id),
    )

    return preview



def _pinned_preview_record(current, version_id, principal):
    record = dataset_registry.resolve_version(current.filename, version_id)
    if record is None or record.dataset_id != current.dataset_id or not authorization_decision(
        principal, record.resource_scope, action=ACTION_VIEW, require_resource_scope=True
    ).allowed:
        raise HTTPException(status_code=404, detail="resource_not_found", headers=NO_STORE_HEADERS)
    return record


def _preview_digest_matches(path: Path, digest: str) -> bool:
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == digest
    except FileNotFoundError:
        return False


def _row_mapping_rules(mapping):
    if mapping is None:
        return None
    return {key: mapping.get(key) for key in ("column", "values", "grant_access", "dataset_departments")}


async def _pinned_preview_mapping(current, record):
    path = Path(record.storage_path)
    if not await asyncio.to_thread(_preview_digest_matches, path, record.content_sha256):
        raise HTTPException(status_code=409, detail="dataset_version_bytes_unavailable", headers=NO_STORE_HEADERS)
    mapping = await asyncio.to_thread(
        department_mapping.mapping_for_path, path, version_id=record.version_id, enforce_dataset_grant=True
    )
    current_mapping = mapping
    if current.version_id != record.version_id:
        current_mapping = await asyncio.to_thread(
            department_mapping.mapping_for_path, Path(current.storage_path),
            version_id=current.version_id, enforce_dataset_grant=True,
        )
    if mapping == {} or current_mapping == {} or _row_mapping_rules(mapping) != _row_mapping_rules(current_mapping):
        raise HTTPException(status_code=409, detail="dataset_version_mapping_unavailable", headers=NO_STORE_HEADERS)
    return mapping


@router.get("/data-files/{filename}/preview")
async def preview_data_file(
    filename: str,
    request: Request,
    response: Response,
    version_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
):
    response.headers.update(NO_STORE_HEADERS)
    return await _scoped_data_read(filename, request, version_id)


@router.get("/data-files/{filename}/project-rows")
async def preview_project_rows(filename: str, request: Request, response: Response,
                               version_id: str = Query(..., min_length=1, max_length=128),
                               project: str = Query(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"),
                               offset: int = Query(0, ge=0), q: str = ""):
    response.headers.update(NO_STORE_HEADERS)
    if len(q) > 160:
        raise HTTPException(status_code=422, detail="invalid_search")
    return await _scoped_data_read(filename, request, version_id, project=project, offset=offset, q=q)


def _matching_column(frame, code):
    pattern = re.compile(r"(?<![a-zA-Z0-9_-])" + re.escape(code) + r"(?![a-zA-Z0-9_-])", re.I)
    for name, column in frame.items():
        if column.astype("string[python]").str.contains(pattern, na=False).any():
            return str(name)
    return None


@router.get("/data-files/project-matches")
async def project_matches(request: Request, response: Response,
                          code: str = Query(..., pattern=r"^[a-zA-Z]{1,12}-[0-9]{1,12}$"),
                          offset: int = Query(0, ge=0)):
    """Search a bounded set of current versions without returning any row contents."""
    response.headers.update(NO_STORE_HEADERS)
    catalog = (await list_data_files(request))["files"]
    matches = []
    incomplete = False
    for row in catalog[offset:offset + 8]:
        if await request.is_disconnected():
            break
        try:
            result = await _scoped_data_read(row["filename"], request, row["version_id"], code=code)
        except HTTPException as error:
            if error.status_code == 401:
                raise
            incomplete = True
            continue
        if result["column"] is not None:
            matches.append(result)
    return {"matches": matches, "incomplete": incomplete,
            "next_offset": offset + 8 if len(catalog) > offset + 8 else None}


async def _scoped_data_read(filename, request, version_id, *, code=None, business=False, project=None, offset=0, q="",
                            progress=False, recipient=None):
    current = _authorized_dataset(request, filename, ACTION_VIEW)
    principal = principal_from_request(request)
    if progress and current.version_id != version_id:
        raise HTTPException(409, 'dataset_version_changed')
    record = _pinned_preview_record(current, version_id, principal) if version_id else current
    path = Path(record.storage_path)
    # 登记表里可能留着一份切换前落盘的 .xls：那一格同样只能给一句具名拒绝，
    # 不许顺着 `except Exception` 滑成 500 dataset_preview_failed（那是把拒绝伪装成故障）。
    _refuse_unreadable_data_file(record.filename)
    try:
        if version_id:
            mapping = await _pinned_preview_mapping(current, record)
        else:
            mapping = await asyncio.to_thread(department_mapping.mapping_for_path, path,
                                               version_id=record.version_id, enforce_dataset_grant=True)
        if business or project is not None:
            from app.knowledge_graph.project_business import IDENTIFIERS
            df = await asyncio.to_thread(department_mapping.load_rows, path, mapping=mapping, text_columns=IDENTIFIERS)
        else:
            df = await asyncio.to_thread(department_mapping.load_rows, path, mapping=mapping)
        # R180: the preview is a structured excerpt channel, so it must apply the same
        # row-level scope app/agents/tools.py uses on the tool leg, not only the file-level
        # grant above. `_authorized_dataset` (file level) already ran and, for a
        # department mismatch, already answered 403 with the policy reason; reaching here
        # means the caller may open the file, which is NOT the same as seeing every row.
        # `_authorized_dataset` already answered 401 for a missing principal, so None can
        # only come from a direct call with the file-level gate stubbed out. No principal
        # means no department to scope by: fail closed (rbac's
        # `authorization_unavailable`), never a channel that sees every row (criterion 1).
        scoped_df, scope_info = filter_dataframe_rows_with_scope(
            df,
            role=getattr(principal, "role", "") or "",
            department=getattr(principal, "department", "") or "",
            dept_mapping=mapping,
            department_ids=getattr(principal, 'department_ids', ()),
        )
        row_scope = _row_scope_status(scope_info)
        if row_scope["code"] == ROW_SCOPE_DENIED:
            # Authorized for the file, refused every row: record the refusal on the existing
            # audit path with subject / dataset id / verdict only -- no data rows (criterion 4).
            record_audit(
                principal, ACTION_VIEW, "denied", record.dataset_id, ROW_SCOPE_DENIED
            )
        if business:
            from app.knowledge_graph.project_business import identified_rows
            business_rows = await asyncio.to_thread(identified_rows, scoped_df)
        elif project is not None:
            from app.knowledge_graph.project_business import project_rows
            filtered = await asyncio.to_thread(project_rows, scoped_df, project, q)
            if progress:
                from app.insights.project_progress import project_items
                revision = (mapping or {}).get('revision', 0)
                args = (project, filename, version_id, revision)
                items = await asyncio.to_thread(project_items, filtered, *args)
                if recipient and items:
                    other, _ = filter_dataframe_rows_with_scope(
                        df, role=recipient.role, department=recipient.department,
                        dept_mapping=mapping, department_ids=recipient.department_ids)
                    visible = await asyncio.to_thread(project_rows, other, project)
                    keys = {r['key'] for r in await asyncio.to_thread(project_items, visible, *args)}
                    items = [r for r in items if r['key'] in keys]
                preview = dict(items=items, revision=revision)
            else:
                page = filtered.iloc[offset:offset + 10]
                preview = {
                    "filename": filename, "project": project,
                    "rows": [{str(k): _json_value(v) for k, v in row.items()} for row in page.to_dict("records")],
                    "total": len(filtered), "next_offset": offset + 10 if len(filtered) > offset + 10 else None,
                }
        elif code is not None:
            match = await asyncio.to_thread(_matching_column, scoped_df, code)
        else:
            preview = build_dataframe_preview(scoped_df, record.filename, rows_limited=len(scoped_df) < len(df))
        if version_id:
            # Check again after parsing so a changed active version or mapping cannot
            # authorize rows that were selected under the earlier policy.
            latest = dataset_registry.get_active_by_filename(current.filename)
            if latest is None or latest.version_id != current.version_id:
                raise HTTPException(status_code=409, detail="dataset_version_changed", headers=NO_STORE_HEADERS)
            checked = _pinned_preview_record(latest, version_id, principal)
            latest_mapping = await _pinned_preview_mapping(latest, checked)
            if checked != record or _row_mapping_rules(latest_mapping) != _row_mapping_rules(mapping):
                raise HTTPException(status_code=409, detail="dataset_version_changed", headers=NO_STORE_HEADERS)
        if business:
            return business_rows
        if code is not None:
            return {"filename": record.filename, "version_id": record.version_id, "column": match}
        preview["row_scope"] = row_scope
        # R337: the preview names its owner with the same single reader the catalogue row above uses,
        # over the record already in hand -- no second lookup, no second permission chain.
        # `classification` is deliberately NOT added here: whether registration fields belong on a
        # preview surface is an open ruling, not an oversight (docs/api/contract-v1.md, R337).
        owner_id = _dataset_row_owner_id(record)
        preview.update(
            {
                "dataset_id": record.dataset_id,
                "version_id": record.version_id,
                "owner_id": owner_id,
            }
        )
        return preview
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Data] preview failed: {filename}")
        raise HTTPException(status_code=500, detail="dataset_preview_failed") from exc


@router.get("/project-progress")
async def project_progress(request: Request, response: Response,
                           project: str = Query(..., pattern=r"^[A-Za-z]{1,12}-[0-9]{1,12}$"),
                           offset: int = Query(0, ge=0)):
    from app.knowledge_graph.project_business import may_contain_identifiers
    from app.insights.project_followup import add_receipts, manager_for
    response.headers.update(NO_STORE_HEADERS)
    authorize_request(request, ACTION_ANALYZE, resource_name="project_progress")
    actor = principal_from_request(request)
    catalog = (await asyncio.to_thread(_list_data_files, request, header_filter=may_contain_identifiers))['files']
    items = []
    partial = False
    for entry in catalog[offset:offset + 8]:
        try:
            source = await _scoped_data_read(entry['filename'], request, entry['version_id'],
                                             project=project, progress=True)
        except HTTPException as exc:
            if exc.status_code in (401, 403):
                raise
            partial = True
            continue
        items.extend(source['items'])
    recipient = None
    if any(i['state'] == 'pending' for i in items) and actor.role in BUSINESS_ROLES:
        await asyncio.to_thread(add_receipts, actor, items)
        recipient = await asyncio.to_thread(manager_for, actor)
    return dict(items=items, partial=partial, recipient=recipient.username if recipient else '',
                next_offset=offset + 8 if len(catalog) > offset + 8 else None)


class ProjectRequest(TableSource):
    project: str = Field(pattern=r"^[A-Za-z]{1,12}-[0-9]{1,12}$")
    key: str = Field(pattern=r"^[0-9a-f]{64}$")
    recipient: str = Field(min_length=1, max_length=160)


@router.post("/project-progress/follow")
async def follow_project(data: ProjectRequest, request: Request, response: Response):
    from app.insights.project_followup import manager_for, request_followup
    response.headers.update(NO_STORE_HEADERS)
    authorize_request(request, ACTION_ANALYZE, resource_name="project_followup")
    actor = principal_from_request(request)
    if actor.role not in BUSINESS_ROLES:
        raise HTTPException(403, 'permission_denied')
    manager = await asyncio.to_thread(manager_for, actor)
    if not manager or manager.username != data.recipient:
        raise HTTPException(409, 'recipient_changed')
    source = await _scoped_data_read(data.filename, request, data.version_id, project=data.project,
                                     progress=True, recipient=manager)
    item = next((i for i in source['items'] if i['key'] == data.key and i['state'] == 'pending'), None)
    if not item:
        raise HTTPException(409, 'project_item_changed')
    receipt = await asyncio.to_thread(request_followup, actor, manager, source, item)
    record_audit(actor, ACTION_ANALYZE, 'allowed', str(receipt['id']), 'project_followup')
    return receipt


@router.get("/data-files/{filename}/file")
async def get_data_file(
    filename: str, request: Request, inline: bool = False,
    expected_version_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
):
    record = _authorized_dataset(request, filename, ACTION_DOWNLOAD)
    if expected_version_id is not None and record.version_id != expected_version_id:
        raise HTTPException(status_code=409, detail="dataset_version_changed", headers=NO_STORE_HEADERS)
    path = Path(record.storage_path)
    await asyncio.to_thread(
        authorize_raw_table_download, request, path, record.dataset_id, version_id=record.version_id
    )
    if expected_version_id is not None:
        active = dataset_registry.get_active_by_filename(record.filename)
        if active != record or not await asyncio.to_thread(_preview_digest_matches, path, record.content_sha256):
            raise HTTPException(status_code=409, detail="dataset_version_changed", headers=NO_STORE_HEADERS)
    media_type, _ = mimetypes.guess_type(record.filename)
    return FileResponse(
        path,
        filename=record.filename,
        media_type=media_type or "application/octet-stream",
        content_disposition_type="inline" if inline else "attachment",
        headers=dict(NO_STORE_HEADERS),
    )


def authorize_raw_table_download(request: Request, path: Path, resource_id: str, *, version_id=None) -> None:
    """Raw bytes cannot apply row filtering; refuse if any sheet contains hidden rows.

    The data and document routes share this check. Checking only the preview sheet
    would expose other (including hidden) sheets when the complete workbook is sent.
    """
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    if principal.role == "admin":
        return
    _refuse_unreadable_data_file(str(path))
    try:
        mapping = department_mapping.mapping_for_path(path, version_id=version_id, enforce_dataset_grant=bool(version_id))
        _, frames = department_mapping.inspect_frames(path, (mapping or {}).get('column', ''))
        for frame in frames:
            visible, info = filter_dataframe_rows_with_scope(
                frame, role=principal.role, department=principal.department or "", dept_mapping=mapping,
                department_ids=principal.department_ids,
            )
            if len(visible) != len(frame) or info.get("reason_code") == "authorization_unavailable":
                record_audit(
                    principal, ACTION_DOWNLOAD, "denied", resource_id, ROW_SCOPE_DENIED
                )
                raise HTTPException(status_code=403, detail=ROW_SCOPE_DENIED)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("[Data] raw download scope check failed")
        raise HTTPException(status_code=500, detail="dataset_preview_failed") from exc


@router.delete("/data-files/{filename}")
async def delete_data_file(filename: str, request: Request):
    """Retire a dataset: authorize, remove the file, tombstone the row, audit (R8).

    The order is the one ``DELETE /api/v1/documents/{filename}`` already uses - bytes
    first, catalogue last - so a cleanup that stops halfway leaves the record active and
    the request retryable rather than forgetting a file still sitting on the disk. A
    dataset owned by somebody else is answered with the policy's own reason at 403, not
    hidden behind a 404: that is what ``_authorized_dataset`` has always done for every
    other dataset route, and its owner reaches the deletion through ``owner_match``
    without any new grant. What is *not* touched on purpose: artifacts generated from a
    dataset, the dataframe cache, and anything in the knowledge-base index. Only the
    uploaded file and its own registry row are this route's subject.
    """
    record = _authorized_dataset(request, filename, ACTION_DELETE)
    from app.documents.catalog import latest_document_version
    linked = latest_document_version(filename)
    if linked and Path(linked.get("storage_path") or "").resolve() == Path(record.storage_path).resolve():
        # Retire the shared knowledge entry before removing the dataset bytes.
        # The document route keeps an active dataset's original file in place.
        from app.api.v1.chat import delete_document
        await delete_document(filename, request)
    principal = principal_from_request(request)
    path = Path(record.storage_path)
    size_before = path.stat().st_size if path.is_file() else None
    owner_id = _dataset_row_owner_id(record)
    before = {
        "filename": record.filename,
        "owner_id": owner_id,
        "department_ids": list(record.department_ids),
        "classification": record.classification,
        "size_bytes": size_before,
    }

    def _audit(outcome: str, reason: str, after: dict) -> None:
        # The authorization decision was already audited by _authorized_dataset; this is
        # the completion record, named for its stage like the document route does.
        record_audit(
            principal,
            ACTION_DELETE,
            outcome,
            record.dataset_id,
            reason,
            request_id=principal.request_id or None,
            resource_scope=record.resource_scope,
            before_summary=before,
            after_summary=after,
        )

    try:
        os.remove(path)
    except OSError as exc:
        logger.exception(f"[Data] dataset file could not be removed: {record.filename}")
        _audit("failed", "dataset_cleanup_incomplete", {"deleted": False, "stage": "physical_cleanup"})
        raise HTTPException(status_code=500, detail="internal_error") from exc

    if not dataset_registry.soft_delete(record.dataset_id):
        # The bytes are gone and the row refused to retire, which leaves exactly the
        # residue this route exists to prevent. Reported as a failure rather than
        # smoothed over: a retry now answers 404 because the active lookup needs a file.
        logger.error(f"[Data] dataset row could not be retired: {record.dataset_id}")
        _audit(
            "failed",
            "dataset_cleanup_incomplete",
            {"deleted": False, "stage": "catalog", "file_removed": True},
        )
        raise HTTPException(status_code=500, detail="internal_error")

    _audit(
        "allowed",
        "dataset_deleted",
        {"deleted": True, "stage": "completed", "file_removed": True, "record_status": "deleted"},
    )
    return {
        "status": "ok",
        "filename": record.filename,
        "dataset_id": record.dataset_id,
        "file_removed": True,
        "record_status": "deleted",
    }


# ==================== 图表生成 ====================

class ChartRequest(BaseModel):
    type: str                          # bar / line / pie / radar / gantt / mindmap
    title: str = ""
    labels: list[str] | None = None    # bar/pie/line x轴
    values: list[float] | None = None  # bar/pie 值
    datasets: dict[str, list[float]] | None = None  # line/radar 多系列
    categories: list[str] | None = None   # radar 维度
    tasks: list[dict] | None = None       # gantt 任务
    root: str | None = None               # mindmap 中心
    branches: dict[str, list[str]] | None = None  # mindmap 分支


def _authorized_principal(request: Request, action: str):
    principal = principal_from_request(request)
    if principal is None:
        raise HTTPException(status_code=401, detail="authentication_required")
    decision = authorization_decision(principal, None, action=action)
    if not decision.allowed:
        raise HTTPException(status_code=403, detail=decision.reason_code)
    return principal


def _artifact_response(path: str, artifact_type: str, principal) -> dict:
    """Register one generated file and answer with its delivery URLs.

    The request identity is the generating request's own (R509): this route has no
    conversation behind it, so it records a request and leaves the session unrecorded rather
    than inventing one. The registry, not this function, decides how those two names are
    spelled and stored.
    """
    artifact = artifact_storage.register_artifact(
        path,
        artifact_type=artifact_type,
        principal=principal,
        request_id=principal.request_id,
    )
    return {
        "path": artifact.content_url,
        "download_url": artifact.download_url,
        "artifact": artifact.public_payload(),
        "error": None,
    }


def _require_artifact_scope(principal) -> None:
    """Refuse an artifact an owner could not be recorded for, before doing the work.

    The registry rejects an owner without a department, and until now that arrived as
    HTTP 200 with ``{"error": ...}``, so a caller could not tell a failure from a
    result. ``upload_excel`` already answers 403 with this code.
    """
    if not str(getattr(principal, "department", "") or ""):
        raise HTTPException(status_code=403, detail=OWNER_SCOPE_REQUIRED)


@router.post("/chart")
async def generate_chart(req: ChartRequest, request: Request):
    """根据参数生成图表，返回图片路径"""
    try:
        principal = _authorized_principal(request, ACTION_ANALYZE)
        _require_artifact_scope(principal)
        if req.type == "bar":
            path = bar_chart(req.labels, req.values, title=req.title)
        elif req.type == "line":
            path = line_chart(req.labels, req.datasets, title=req.title)
        elif req.type == "pie":
            path = pie_chart(req.labels, req.values, title=req.title)
        elif req.type == "radar":
            path = radar_chart(req.categories, req.datasets, title=req.title)
        elif req.type == "gantt":
            path = gantt_chart(req.tasks, title=req.title)
        elif req.type == "mindmap":
            path = mindmap(req.root, req.branches, title=req.title)
        else:
            raise HTTPException(status_code=400, detail="unsupported_chart_type")

        # 转成相对 URL
        return _artifact_response(path, "chart", principal)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"图表生成失败: {e}")
        raise HTTPException(status_code=500, detail="chart_generation_failed") from e

# ==================== 报告导出 ====================

class ExportRequest(BaseModel):
    format: str = "pdf"                # pdf / excel
    title: str = ""
    sections: list[dict] | None = None  # pdf: [{type, content}]
    sheets: dict[str, list[dict]] | None = None  # excel: {"Sheet1": [{col:val}]}


@router.post("/export")
async def export_report(req: ExportRequest, request: Request):
    """生成 PDF 或 Excel 报告，返回下载链接"""
    try:
        principal = _authorized_principal(request, ACTION_EXPORT)
        _require_artifact_scope(principal)
        if req.format == "pdf":
            path = generate_pdf_report(
                title=req.title,
                sections=req.sections or []
            )
        elif req.format == "excel":
            path = export_to_excel(
                title=req.title,
                sheets=req.sheets or {}
            )
        else:
            raise HTTPException(status_code=400, detail="unsupported_export_format")

        return _artifact_response(path, "report", principal)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导出失败: {e}")
        raise HTTPException(status_code=500, detail="export_failed") from e
