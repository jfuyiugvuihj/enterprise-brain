"""Real source checks use only the opt-in, disposable ledger fixture."""
from datetime import date, datetime
import json
import os

import pytest

from app.integrations.sources import views


START = date(2026, 12, 1)
END = date(2026, 12, 23)
DEPT = "财务部"


def test_source_whitelist_and_limits(tmp_path, monkeypatch):
    path = tmp_path / "views.json"
    monkeypatch.setenv("EB_LEDGER_VIEWS", str(path))
    item = dict(key="ledgerpg", name="财务台账", department=DEPT, engine="postgres",
                host="10.1.2.3", port=5432, database="accounts", user="reader")
    path.write_text(json.dumps([item]))
    spec = views.configured()["ledgerpg"]
    for department in ("销售部", "", DEPT + " "):
        with pytest.raises(PermissionError):
            views.query(spec, department, START, END)
    for start, end in ((END, START), (START, date(2027, 12, 2)), ("1 OR 1=1", END)):
        with pytest.raises(ValueError):
            views.query(spec, DEPT, start, end)
    path.write_text("[]")
    with pytest.raises(PermissionError):
        views.query(spec, DEPT, START, END)
    for invalid in ([item, item], [dict(item, sql="SELECT 1")], [dict(item, host="8.8.8.8")],
                    [dict(item, department="")], [dict(item, key="../secret")]):
        path.write_text(json.dumps(invalid))
        with pytest.raises(ValueError):
            views.configured()


@pytest.mark.parametrize("key", ["ledgerpg", "ledgermy"])
def test_source_reconciliation(key, monkeypatch):
    if not (fixture := os.getenv("EB_LEDGER_TEST_FIXTURE")):
        pytest.skip("requires isolated ledger fixtures")
    monkeypatch.setenv("EB_LEDGER_VIEWS", fixture)
    spec = views.configured()[key]
    result = views.query(spec, DEPT, START, END)
    assert datetime.fromisoformat(result.pop("as_of")).utcoffset() is not None
    assert result == {
        "currency": "CNY", "count": 4, "total": "99.30",
        "rows": [
            {"date": "2026-12-01", "amount": "100.30", "count": 2},
            {"date": "2026-12-02", "amount": None, "count": 1},
            {"date": "2026-12-23", "amount": "-1.00", "count": 1},
        ],
    }
    day = date(2026, 12, 2)
    assert views.query(spec, DEPT, day, day)["total"] is None
    empty = views.query(spec, DEPT, date(2026, 12, 3), date(2026, 12, 22))
    assert (empty["total"], empty["rows"], empty["count"]) == (None, [], 0)
    day = date(2026, 11, 30)
    assert views.query(spec, DEPT, day, day)["total"] == "9007199254740993.01"
