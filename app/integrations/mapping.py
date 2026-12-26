"""Flat, allow-listed expense forms. No expression evaluator or identity delegation."""
from datetime import date
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_\-\p{Han}][a-zA-Z0-9_.:\-\p{Han}]{0,127}$")]
Column = Annotated[str, Field(pattern=r"^[a-zA-Z_\p{Han}][a-zA-Z0-9_\-\p{Han}]{0,63}$")]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ExpenseMapping(StrictInput):
    amount_field: Column
    unit: Literal["yuan", "fen"]
    type_field: Column
    city_code: Identifier
    date_field: Column
    date_format: Literal["YYYY-MM-DD", "YYYYMMDD"]
    currency_field: Column | None  # explicit null selects a fixed-CNY source

    @model_validator(mode="after")
    def check_columns(self):
        columns = [self.amount_field, self.type_field, self.date_field]
        if self.currency_field:
            columns.append(self.currency_field)
        reserved = {"department", "user", "user_id", "username", "employee", "employee_id",
                    "principal", "standard", "standard_source", "callback_url", "callback"}
        if len(set(columns)) != len(columns) or reserved.intersection(k.lower() for k in columns):
            raise ValueError("请分别选择不同的费用字段，不能使用身份、限额或回调字段。")
        return self

    def convert(self, payload: dict) -> dict:
        columns = {self.amount_field, self.type_field, self.date_field}
        if self.currency_field:
            columns.add(self.currency_field)
        if set(payload) != columns:
            raise ValueError("请按映射提供全部费用字段，并移除未配置的字段。")
        if self.currency_field and payload[self.currency_field] != "CNY":
            raise ValueError("只支持人民币费用。")
        if payload[self.type_field] != self.city_code:
            raise ValueError("仅受理已配置的市内交通类别。")

        raw = str(payload[self.amount_field])
        pattern = r"[0-9]{1,16}" if self.unit == "fen" else r"[0-9]{1,14}(?:\.[0-9]{1,2})?"
        if not re.fullmatch(pattern, raw) or Decimal(raw) <= 0:
            raise ValueError("金额须大于零。元最多保留两位小数，分须为整数。")
        amount = Decimal(raw) / (100 if self.unit == "fen" else 1)

        day = str(payload[self.date_field])
        expected = r"[0-9]{8}" if self.date_format == "YYYYMMDD" else r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
        if not re.fullmatch(expected, day):
            raise ValueError("费用日期与所选格式不一致。")
        try:
            expense_date = date.fromisoformat(day)
        except ValueError:
            raise ValueError("费用日期无效。") from None

        return dict(amount=format(amount, ".2f"), expense_type="市内交通费", currency="CNY",
                    expense_date=expense_date.isoformat(), policy_mode="effective_date")


class MappingChange(StrictInput):
    connection_id: Identifier = "default"
    department: str = Field(default="", max_length=128)
    mapping: ExpenseMapping
    sample: dict = Field(default_factory=dict)
    enabled: bool = False
    version: int = Field(ge=0, default=0)


class ExpenseEvent(StrictInput):
    connection_id: Identifier = "default"
    event_id: Identifier
    source_id: Identifier
    revision: int = Field(gt=0, le=2**63 - 1)
    payload: dict
