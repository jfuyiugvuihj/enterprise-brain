from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.auth import router
from app.common.identity import Principal


def test_retrieval_configuration_requires_an_administrator():
    app = FastAPI()
    app.include_router(router)

    @app.middleware("http")
    async def session(request, call_next):
        request.state.principal = Principal.from_user({"username": "staff", "role": "staff"})
        return await call_next(request)

    with TestClient(app) as client:
        path = "/admin/retrieval-config"
        assert client.get(path).status_code == 403
        assert client.post(path + "/publish", json={"expected_revision": 0, "value": 200}).status_code == 403
        assert client.post(path + "/rollback", json={"expected_revision": 2, "target_revision": 1}).status_code == 403
