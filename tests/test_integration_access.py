"""Checks on real authorization types, no test substitute for a knowledge backend."""
import pytest
from fastapi import HTTPException
from app.agents.contracts import Principal
from app.common.open_platform import OpenApplication
from app.integrations.access import effective_reader, token_digest

APP = OpenApplication("app", "研发", "secret", ("knowledge.ask",), ("研发",), 1)
PUB = dict(id="one", enabled=True, department="研发", channel="employee", app_id="app")
USER = Principal.from_user(dict(id="42", username="tester", role="admin", department="研发"))


def test_application_never_inherits_admin_rights():
    reader = effective_reader(APP, PUB, USER)
    assert reader.role == "staff" and reader.clearance == 1
    assert reader.department == "研发" and not reader.is_system


@pytest.mark.parametrize("changes", [
    {"department": "销售"}, {"enabled": False}, {"app_id": "another"}, {"channel": "service"}
])
def test_employee_fails_closed(changes):
    with pytest.raises(HTTPException):
        effective_reader(APP, {**PUB, **changes}, USER)


def test_no_claimed_identity_or_legacy_grant():
    with pytest.raises(HTTPException):
        effective_reader(APP, PUB, None)
    legacy = OpenApplication("app", "研发", "secret", ("query",), ("研发",))
    with pytest.raises(HTTPException):
        effective_reader(legacy, PUB, USER)
    assert token_digest("personal-secret") != "personal-secret"
