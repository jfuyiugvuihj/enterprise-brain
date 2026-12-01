from test_alert_scan_scope import alert_pg


def test_auth_crud_uses_database_and_survives_memory_reset(monkeypatch, alert_pg):
    from app.common import auth

    monkeypatch.setattr(auth, "_db_ready", True)
    monkeypatch.setattr(auth, "_raw_conn", alert_pg)
    monkeypatch.setattr(auth, "_MEM_USERS", {})

    username, password = "staff_c18_isolated", "fixture-password-842"
    ok, message = auth.create_user(username, password, role="staff", department="finance")
    assert ok, message
    assert auth.verify_password(username, password)
    account = auth.get_user(username)
    assert account["role"] == "staff"
    assert account["status"] == "active"
    assert not account["must_change_password"]
    listed = next(user for user in auth.list_users() if user["username"] == username)

    auth._MEM_USERS.clear()
    assert auth.verify_password(username, password)
    assert auth.delete_user(listed["id"])
    assert auth.get_user(username) is None
    assert not auth.verify_password(username, password)
