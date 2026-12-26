"""Expense forms and acknowledgements, plus opt-in isolated PostgreSQL acceptance."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agents.contracts import Principal
from app.api.v1.integration_events import router
from app.common.open_platform import build_request_signature, register_application, revoke_application
from app.integrations import receipts
from app.integrations.delivery import ReceiptQuery, next_delivery
from app.integrations.mapping import ExpenseEvent, ExpenseMapping, MappingChange


YUAN = dict(amount_field="money", unit="yuan", type_field="type", city_code="市内交通",
            date_field="date", date_format="YYYY-MM-DD", currency_field="currency")
FEN = dict(amount_field="amount_fen", unit="fen", type_field="expense_code", city_code="CITY",
           date_field="spent_on", date_format="YYYYMMDD", currency_field=None)
EXPENSE = dict(money="160.00", type="市内交通", date="2026-12-23", currency="CNY")


def test_two_forms_produce_same_policy_request_without_user_identity():
    a = ExpenseMapping(**YUAN).convert(EXPENSE)
    b = ExpenseMapping(**FEN).convert(dict(amount_fen=16000, expense_code="CITY", spent_on=20261223))
    assert a == b == dict(amount="160.00", expense_type="市内交通费", currency="CNY",
                          expense_date="2026-12-23", policy_mode="effective_date")


@pytest.mark.parametrize("change", [
    {"unit": ""}, {"date_format": ""}, {"amount_field": "eval(x)"}, {"date_field": "type"},
    {"type_field": "user_id"}, {"callback": "http://example.invalid"},
])
def test_ambiguous_or_executable_mapping_cannot_be_enabled(change):
    with pytest.raises(ValidationError):
        ExpenseMapping(**{**YUAN, **change})


@pytest.mark.parametrize("change", [
    {"money": None}, {"money": "0.001"}, {"money": "NaN"}, {"money": True}, {"money": "-1"},
    {"currency": "USD"}, {"date": "2026-02-29"}, {"date": "20261223"}, {"type": "住宿"},
    {"employee_id": "admin"}, {"standard": "9999"}, {"callback_url": "https://example.invalid"},
])
def test_no_fallback_or_self_report(change):
    with pytest.raises(ValueError):
        ExpenseMapping(**YUAN).convert({**EXPENSE, **change})


def test_fen_rejects_fraction_and_wrong_currency():
    sample = dict(amount_fen=16000, expense_code="CITY", spent_on="20261223")
    for change in ({"amount_fen": "16000.9"}, {"currency": "USD"}):
        with pytest.raises(ValueError):
            ExpenseMapping(**FEN).convert({**sample, **change})


def test_unknown_outcome_requires_confirmation_before_retry_and_fences_late_ack():
    source = dict(id="a" * 32, source_id="trip-1", revision=1)

    def change(status, attempt, action, claimed):
        query = ReceiptQuery(**source, action=action, attempt=claimed)
        return next_delivery(status, attempt, query)

    assert change("prechecked", 0, "claim", 0) == ("unknown", 1)
    for action, attempt in [("claim", 1), ("claim", 0), ("written", 0)]:
        with pytest.raises(HTTPException) as refused:
            change("unknown", 1, action, attempt)
        assert refused.value.status_code == 409
    assert change("unknown", 1, "not_written", 1) == ("prechecked", 1)
    assert change("prechecked", 1, "claim", 1) == ("unknown", 2)
    with pytest.raises(HTTPException):
        change("unknown", 2, "written", 1)
    assert change("unknown", 2, "written", 2) == ("written", 2)
    for status in ("written", "superseded", "received", "manual_review"):
        with pytest.raises(HTTPException):
            change(status, 2, "claim", 2)


def test_signed_event_transport_requires_both_grants_and_honours_revocation(monkeypatch, tmp_path):
    monkeypatch.setenv("OPEN_PLATFORM_APP_STORE_PATH", str(tmp_path / "apps.json"))
    api = FastAPI()
    api.include_router(router)
    body = json.dumps({"id": "a" * 32})
    with TestClient(api) as client:
        path = "/integrations/receipts/query"
        assert client.post(path, content=body).status_code == 401
        assert client.get("/apps/demo/mappings").status_code == 401
        for actions in (["approval"], ["events"], ["approval", "events"]):
            app = register_application("费用", allowed_actions=actions, allowed_departments=["研发"])
            stamp = str(int(time.time()))
            signature = build_request_signature(app["app_id"], app["secret"], body, stamp)
            headers = {"X-Open-App-Id": app["app_id"], "X-Open-User": "admin",
                       "X-Open-Signature": signature, "X-Open-Timestamp": stamp}
            if len(actions) == 1:
                assert client.post(path, content=body, headers=headers).status_code == 403
            else:
                assert client.post(path, content=body + " ", headers=headers).status_code == 401
                assert client.post("/integrations/events", content=body, headers=headers).status_code == 422
                revoke_application(app["app_id"])
                assert client.post(path, content=body, headers=headers).status_code == 401


def test_isolated_postgres_concurrent_delivery_and_revision_fencing(monkeypatch):
    """Requires the two 0049 tables in a throwaway acceptance database."""
    url = os.getenv("EB_PG_ACCEPTANCE_URL", "").strip()
    if not url:
        pytest.skip("set EB_PG_ACCEPTANCE_URL for isolated PostgreSQL delivery acceptance")
    parsed = urlsplit(url)
    if (parsed.hostname not in {"127.0.0.1", "localhost"} or (parsed.port or 5432) == 5432
            or not parsed.path.startswith("/enterprise_brain_accept")):
        raise RuntimeError("refusing a non-acceptance database")
    monkeypatch.setenv("DATABASE_URL", url)
    owner = "event-test-" + uuid4().hex
    caller = receipts.Caller(Principal(user_id=owner, username=owner, department="研发"), ("研发",))
    mapping = MappingChange(mapping=YUAN, enabled=True, sample=EXPENSE)
    event = ExpenseEvent(event_id="t-1", source_id="trip", revision=1, payload=EXPENSE)
    try:
        receipts.save_mapping(owner, mapping, "研发", "admin")
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.map(lambda _: receipts.receive(caller, event), range(2))
        assert one[0]["id"] == two[0]["id"]
        assert (one[1] is None) != (two[1] is None)
        first = ReceiptQuery(id=one[0]["id"])
        with pytest.raises(HTTPException) as conflict:
            receipts.receive(caller, event.model_copy(update={"payload": {**EXPENSE, "money": "161"}}))
        assert conflict.value.status_code == 409
        new = event.model_copy(update={"event_id": "t-3", "revision": 3})
        receipt, _, _ = receipts.receive(caller, new)
        assert receipts.reconcile(caller, first, result={"manual_review": False})["status"] == "superseded"
        with pytest.raises(HTTPException) as late:
            receipts.receive(caller, event.model_copy(update={"event_id": "t-2", "revision": 2}))
        assert late.value.status_code == 409
        query = ReceiptQuery(id=receipt["id"])
        assert receipts.reconcile(caller, query, result={"manual_review": False})["status"] == "prechecked"
        claim = ReceiptQuery(id=receipt["id"], action="claim", revision=3, source_id="trip", attempt=0)
        assert receipts.reconcile(caller, claim)["status"] == "unknown"
        with pytest.raises(HTTPException) as duplicate:
            receipts.reconcile(caller, claim)
        assert duplicate.value.status_code == 409
        receipts.save_mapping(owner, mapping.model_copy(update={"version": 1, "enabled": False}), "研发", "admin")
        with pytest.raises(HTTPException) as disabled:
            receipts.reconcile(caller, query)
        assert disabled.value.status_code == 403
    finally:
        with receipts._connection() as conn:
            conn.execute("DELETE FROM integration_expense_receipts WHERE app_id=%s", (owner,))
            conn.execute("DELETE FROM integration_expense_mappings WHERE app_id=%s", (owner,))
