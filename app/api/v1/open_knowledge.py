"""The service route requires HMAC, the employee route a live local login."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.common.auth import principal_is_current
from app.common.open_platform import verify_open_request
from app.integrations.access import (
    ASK, application, authorized_documents, effective_reader, publication,
)
from app.integrations.knowledge import answer
from app.api.v1.publications import employee_scope

router = APIRouter()


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1500)


class SignedQuestion(Question):
    publication_id: str = Field(min_length=1, max_length=80)


def _recheck(pub, reader):
    current = publication(pub["id"])
    if current["revision"] != pub["revision"]:
        raise HTTPException(403, "助手授权已变化")
    authorized_documents(reader, current)


@router.post("/open/knowledge/ask")
async def service_question(request: Request, data: SignedQuestion):
    raw = (await request.body()).decode("utf-8")
    def execute():
        principal, record = verify_open_request(dict(request.headers), raw, required_action=ASK)
        pub = publication(data.publication_id)
        reader = effective_reader(application(record["app_id"]), pub, None)
        if principal.department != pub["department"]:
            raise HTTPException(403, "请指定获准的发布部门")
        def guard():
            effective_reader(application(record["app_id"]), pub, None)
            _recheck(pub, reader)
        return answer(data.question, pub, reader, guard)
    return await run_in_threadpool(execute)


@router.post("/assistants/{pub_id}/ask")
def employee_question(pub_id: str, request: Request, data: Question):
    pub, reader = employee_scope(pub_id, request)
    def guard():
        if not principal_is_current(request.state.principal):
            raise HTTPException(403, "账号授权已变更")
        effective_reader(application(pub["app_id"]), pub, request.state.principal)
        _recheck(pub, reader)
    return answer(data.question, pub, reader, guard)
