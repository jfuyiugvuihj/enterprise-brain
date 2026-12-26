"""Checks for the published read-only assistant. Live test targets a disposable site."""
import os
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.managed import Read
from app.integrations import catalog
from app.integrations.flows import Draft


DATES = {"start": "2026-12-01", "end": "2026-12-23"}


def test_no_write_or_sql_tool_can_be_selected():
    for extra in ({"operation": "approve"}, {"sql": "SELECT 1"}, {"department": "销售部"},
                  {"operation": "send"}, {"operation": "write"}, {"operation": "export"}):
        with pytest.raises(ValidationError):
            Read(**DATES, **extra)
    with pytest.raises(ValidationError):
        Draft(kind="ledger", title="台账", app_id="demo", source="ledgerpg", steps=["loop"])


def test_modified_package_cannot_be_installed(tmp_path, monkeypatch):
    assert catalog.verified()
    path = tmp_path / "catalog.json"
    path.write_bytes(catalog.CATALOG.read_bytes().replace(b'"limit": 31', b'"limit": 99'))
    monkeypatch.setattr(catalog, "CATALOG", path)
    with pytest.raises(HTTPException) as error:
        catalog.verified()
    assert error.value.status_code == 503


@pytest.mark.skipif(not os.getenv("EB_ASSISTANT_TEST_SITE"), reason="needs isolated two-department site")
def test_finance_can_reconcile_both_views_sales_cannot():
    import requests

    site = Path(os.environ["EB_ASSISTANT_TEST_SITE"])
    base = "http://127.0.0.1:18801/api/v1/"

    def login(name):
        client = requests.Session()
        client.trust_env = False
        res = client.post(base+"login", json={"username": name,
                          "password": (site / (name+".pw")).read_text().strip()}, timeout=15)
        res.raise_for_status()
        client.headers["Authorization"] = "Bearer " + res.json()["token"]
        return client

    with login("finreader") as finance, login("salesreader") as sales:
        url = base+"business/assistants"
        items = finance.get(url, timeout=10).json()["items"]
        assert len(items) == 2
        assert not sales.get(url, timeout=10).json()["items"]
        for item in items:
            query = url+"/"+item["id"]+"/query"
            assert sales.post(query, json=DATES, timeout=10).status_code == 403
            result = finance.post(query, json=DATES, timeout=15).json()
            assert (result["department"], result["count"], result["total"]) == ("财务部", 4, "99.30")
            assert [r["amount"] for r in result["rows"]] == ["100.30", None, "-1.00"]
            assert all(set(r) == {"date", "count", "amount"} for r in result["rows"])
            for op in ("write", "export", "send", "download", "approve"):
                assert finance.post(query, json=dict(DATES, operation=op), timeout=10).status_code == 422
