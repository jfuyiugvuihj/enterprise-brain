import asyncio

from fastapi import HTTPException

from app.common.identity import Principal


def _request(principal):
    return type("Request", (), {"state": type("State", (), {"principal": principal})()})()


def _principal(username: str) -> Principal:
    return Principal.from_user(
        {"username": username, "role": "manager", "department": "finance"}
    )


def test_session_routes_filter_by_registered_owner(monkeypatch, tmp_path):
    from app.api.v1 import chat
    from app.storage.sessions import SessionRegistry

    registry = SessionRegistry(tmp_path / "sessions.json")
    registry.bind("alice-session", _principal("alice"))
    registry.bind("bob-session", _principal("bob"))
    monkeypatch.setattr(chat, "session_registry", registry)
    monkeypatch.setattr(
        chat,
        "_list_sessions",
        lambda: [{"id": "alice-session"}, {"id": "bob-session"}],
    )

    response = asyncio.run(chat.list_sessions(_request(_principal("alice"))))

    assert response == {"sessions": [{"id": "alice-session"}]}


def test_session_detail_rejects_non_owner(monkeypatch, tmp_path):
    from app.api.v1 import chat
    from app.storage.sessions import SessionRegistry

    registry = SessionRegistry(tmp_path / "sessions.json")
    registry.bind("alice-session", _principal("alice"))
    monkeypatch.setattr(chat, "session_registry", registry)

    try:
        asyncio.run(chat.get_session("alice-session", _request(_principal("bob"))))
    except HTTPException as exc:
        assert exc.status_code == 404
        assert exc.detail == "resource_not_found"
    else:
        raise AssertionError("session detail must not reveal another owner's session")


def test_history_titles_show_the_question_without_rewriting_scoped_messages(monkeypatch, tmp_path):
    from app.api.v1 import chat
    from app.storage.sessions import SessionRegistry

    registry = SessionRegistry(tmp_path / "sessions.json")
    monkeypatch.setattr(chat, "session_registry", registry)
    monkeypatch.setattr(chat, "_MEM_SESSIONS", {})
    monkeypatch.setattr(chat, "_MEM_SESSION_MESSAGES", {})
    monkeypatch.setattr(chat, "_session_database_available", lambda: False)
    prompt = "仅依据以下文件《【澄川验收】差旅费用管理办法.txt》《补充说明》回答：\n12 月 8 日上海住宿能报多少？"
    for sid, username in [("new", "alice"), ("old", "alice"), ("private", "bob")]:
        registry.bind(sid, _principal(username))
        chat._save_message(sid, "user", prompt)
        if sid != "new":
            chat._MEM_SESSIONS[sid]["title"] = prompt[:30]
    chat._save_message("old", "user", "后续追问")
    response = asyncio.run(chat.list_sessions(_request(_principal("alice"))))
    assert {r["id"]: r["title"] for r in response["sessions"]} == {
        "old": "12 月 8 日上海住宿能报多少？", "new": "12 月 8 日上海住宿能报多少？"
    }
    assert chat._MEM_SESSIONS["old"]["title"] == prompt[:30]
    assert chat._MEM_SESSION_MESSAGES["new"][0]["content"] == prompt
