"""Pull delivery. The authenticated source writes locally, then acknowledges this receipt.

A claim durably marks an uncertain outcome before returning. If the response or
ack is lost, query by id and check the remote source/revision/receipt together.
Only a signed confirmation of absence can release another claim. There is no
outbound HTTP client or automatic queue retry in this mode.
"""
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator

from app.integrations.mapping import Identifier, StrictInput


class ReceiptQuery(StrictInput):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    action: Literal["query", "claim", "written", "not_written"] = "query"
    source_id: Identifier | None = None
    revision: int | None = Field(default=None, gt=0, le=2**63 - 1)
    attempt: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_binding(self):
        if self.action != "query" and None in (self.source_id, self.revision, self.attempt):
            raise ValueError("写回操作须核对原单号、修订号和尝试次数。")
        return self


def next_delivery(status: str, attempt: int, request: ReceiptQuery) -> tuple[str, int]:
    if request.action == "query":
        return status, attempt
    if request.attempt == attempt:
        if request.action == "claim" and status == "prechecked":
            return "unknown", attempt + 1
        if request.action == "written" and status in {"unknown", "written"}:
            return "written", attempt
        if request.action == "not_written" and status == "unknown":
            return "prechecked", attempt
    raise HTTPException(409, "请先核对原单与最新回执，不能重复写回。")
