"""HTTP entry points for in-site expense approvals."""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field

from app.approval import workflow
from app.common import auth, department_directory, job_roles
from app.common.audit import record_audit
from app.common.authorization import authorize_request, principal_from_request
from app.common.no_store import NO_STORE_HEADERS
from app.common.permissions import ACTION_APPROVE, ACTION_MANAGE_USERS, ACTION_UPLOAD, ACTION_VIEW


router = APIRouter(prefix='/expense-workflows')


class RuleInput(BaseModel):
    department: str = Field(min_length=1, max_length=200)
    first_approver: str = Field(min_length=1, max_length=200)
    second_approver: str = Field(min_length=1, max_length=200)
    threshold: Decimal = Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)
    expected_revision: int = Field(ge=0, strict=True)


class ReviewerInput(BaseModel):
    approver: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(ge=0, strict=True)


class ProcessInput(ReviewerInput):
    mode: Literal['department', 'central']


class DepartmentReviewerInput(ReviewerInput):
    department: str = Field(min_length=1, max_length=200)


class GrantInput(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    kind: Literal['department', 'finance', 'central']
    department: str = Field(default='', max_length=200)
    enabled: bool = Field(strict=True)


class ExpenseInput(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2, allow_inf_nan=False)
    expense_type: str = Field(min_length=1, max_length=100)
    expense_date: date
    description: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')


class StepInput(BaseModel):
    expected_step: int = Field(ge=1, le=2, strict=True)
    note: str = Field(default='', max_length=1000)


class DecisionInput(StepInput):
    decision: Literal['approve', 'reject']


class ReassignInput(StepInput):
    approver: str = Field(min_length=1, max_length=200)
    expected_approver: str = Field(min_length=1, max_length=200)
    note: str = Field(min_length=1, max_length=1000)


def _run(operation, **arguments):
    try:
        return operation(**arguments)
    except (workflow.Forbidden, job_roles.ActorChanged) as exc:
        raise HTTPException(status_code=403, detail=str(exc) or '当前账号无权操作。') from exc
    except job_roles.Missing as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except job_roles.Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (auth.UserStoreUnavailable, department_directory.DirectoryUnavailable) as exc:
        raise HTTPException(status_code=503, detail='费用审批暂时不可用。') from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _authorized(request, response, action):
    response.headers.update(NO_STORE_HEADERS)
    authorize_request(request, action, resource_name='expense_workflow')
    return principal_from_request(request)


@router.get('/config')
def configuration(request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    return _run(workflow.configuration, actor=actor)


@router.get('/access')
def access(request: Request, response: Response):
    return _run(workflow.access, actor=_authorized(request, response, ACTION_VIEW))


@router.put('/config/grants')
def save_grant(body: GrantInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    grant = _run(workflow.save_grant, actor=actor, **body.model_dump())
    record_audit(actor, ACTION_MANAGE_USERS, 'allowed', 'expense_workflow:grant',
                 'expense_approval_grant_updated', after_summary=grant)
    return grant


@router.put('/config')
def save_configuration(body: RuleInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    rule = _run(workflow.save_rule, actor=actor, **body.model_dump())
    record_audit(actor, ACTION_MANAGE_USERS, 'allowed', f"expense_workflow:{rule['department']}",
                 'expense_approval_rule_updated', before_summary={'revision': body.expected_revision},
                 after_summary={'revision': rule['revision']})
    return rule


@router.put('/config/process')
def save_process(body: ProcessInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    process = _run(workflow.save_process, actor=actor, **body.model_dump())
    record_audit(actor, ACTION_MANAGE_USERS, 'allowed', 'expense_workflow:company',
                 'expense_approval_process_updated', before_summary={'revision': body.expected_revision},
                 after_summary=process)
    return process


@router.put('/config/department-reviewer')
def save_department_reviewer(body: DepartmentReviewerInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    reviewer = _run(workflow.save_department_reviewer, actor=actor, **body.model_dump())
    record_audit(actor, ACTION_MANAGE_USERS, 'allowed', f"expense_workflow:{reviewer['department']}",
                 'expense_approval_department_reviewer_updated', before_summary={'revision': body.expected_revision},
                 after_summary={'revision': reviewer['revision'], 'approver': reviewer['approver']})
    return reviewer


@router.get('/requests')
def list_requests(request: Request, response: Response, offset: int = Query(default=0, ge=0),
                  view: Literal['own', 'assigned', 'blocked'] | None = None):
    actor = _authorized(request, response, ACTION_VIEW)
    rows = _run(workflow.list_requests, actor=actor, offset=offset, view=view)
    return {'requests': rows[:100], 'next_offset': offset + 100 if len(rows) > 100 else None}


@router.get('/requests/submissions/{idempotency_key}')
def read_submission(request: Request, response: Response,
                    idempotency_key: str = Path(min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')):
    actor = _authorized(request, response, ACTION_VIEW)
    return _run(workflow.read_submission, actor=actor, idempotency_key=idempotency_key)


@router.post('/requests', status_code=201)
def submit_expense(body: ExpenseInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_UPLOAD)
    result, created = _run(workflow.submit, actor=actor, **body.model_dump())
    if created:
        record_audit(actor, ACTION_UPLOAD, 'allowed', result['id'], 'expense_approval_submitted',
                     after_summary={'rule_revision': result['rule_revision']})
    return result


@router.put('/requests/{request_id}/decision')
def decide_expense(request_id: str, body: DecisionInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_VIEW)
    try:
        result = _run(workflow.decide, actor=actor, request_id=request_id, **body.model_dump())
    except HTTPException as exc:
        if exc.status_code == 403:
            record_audit(actor, ACTION_APPROVE, 'denied', request_id, 'expense_approval_reviewer_denied')
        raise
    record_audit(actor, ACTION_APPROVE, 'allowed', request_id, 'expense_approval_decision',
                 before_summary={'step': body.expected_step}, after_summary={'status': result['status']})
    return result


@router.put('/requests/{request_id}/reassign')
def reassign(request_id: str, body: ReassignInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_MANAGE_USERS)
    result, previous = _run(workflow.reassign, actor=actor, request_id=request_id, **body.model_dump())
    record_audit(actor, ACTION_MANAGE_USERS, 'allowed', request_id, 'expense_approval_reassigned',
                 before_summary={'step': body.expected_step, 'approver': previous},
                 after_summary={'approver': body.approver, 'reason': body.note.strip()})
    return result


@router.put('/requests/{request_id}/withdraw')
def withdraw_expense(request_id: str, body: StepInput, request: Request, response: Response):
    actor = _authorized(request, response, ACTION_UPLOAD)
    result = _run(workflow.decide, actor=actor, request_id=request_id, decision='withdraw', **body.model_dump())
    record_audit(actor, ACTION_UPLOAD, 'allowed', request_id, 'expense_approval_withdrawn')
    return result
