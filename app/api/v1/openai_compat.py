"""Text-only chat completion transport. Personal tokens never authenticate admin routes."""
import json
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.integrations.access import authorized_documents, personal_identity
from app.integrations.knowledge import answer

router = APIRouter()


class Message(BaseModel):
    role: Literal["user","assistant","system"]
    content: str = Field(max_length=12000)


class Completion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    messages: list[Message] = Field(min_length=1,max_length=40)
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = Field(default=None,gt=0,le=16384)
    user: str | None = None


def _identity(request):
    scheme, _, key = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(401, "需要个人接入凭证")
    pub, reader = personal_identity(key)
    authorized_documents(reader, pub)
    return pub, reader


@router.get("/v1/models")
def models(request: Request):
    pub, _ = _identity(request)
    return {"object":"list", "data":[{"id":pub["id"], "object":"model", "owned_by":"enterprise",
             "created":int(pub["updated_at"].timestamp())}]}


@router.post("/v1/chat/completions")
def chat(request: Request, data: Completion):
    pub, reader = _identity(request)
    if data.model != pub["id"]:
        raise HTTPException(403, "此凭证未绑定所选助手")
    # Each request is an independent query. History and caller-supplied roles are never evidence.
    last = data.messages[-1]
    if last.role != "user" or not 0 < len(last.content.strip()) <= 1500:
        raise HTTPException(422, "请以一条有效问题结束会话")
    def guard():
        current, actor = _identity(request)
        if current["revision"] != pub["revision"] or actor != reader:
            raise HTTPException(403, "授权已变更")
    result = answer(last.content.strip(), pub, reader, guard)
    content = result["answer"]
    if result["citations"]:
        content += "\n\n参考资料：" + "、".join(
            f'{c["filename"]}（第{c["version"]}版）' for c in result["citations"])
    meta = {"id":"chatcmpl-"+result["request_id"],"created":int(time.time()),"model":pub["id"]}
    if not data.stream:
        return {**meta,"object":"chat.completion","choices":[{"index":0,"finish_reason":"stop",
                "message":{"role":"assistant","content":content}}]}

    def chunks():
        # Buffer until evidence and access are checked. Recheck before every emitted fragment.
        for start in range(0, len(content)+48, 48):
            try:
                guard()
            except Exception:
                yield 'data: {"error":{"message":"access unavailable"}}\n\n'
                return
            done = start >= len(content)
            delta = {} if done else {"content":content[start:start+48]}
            if start == 0:
                delta["role"] = "assistant"
            chunk = {**meta,"object":"chat.completion.chunk","choices":[
                {"index":0,"delta":delta,"finish_reason":"stop" if done else None}]}
            yield "data: "+json.dumps(chunk,ensure_ascii=False)+"\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(chunks(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
