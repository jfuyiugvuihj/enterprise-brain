from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import intelligence
from app.knowledge_graph.service import KnowledgeGraph
from tests.test_knowledge_graph_verification import DOC, SECTION, _principal, _relation


def test_review_by_id_preserves_visibility_and_persistence(tmp_path, monkeypatch):
    store = tmp_path / "relations.json"
    graph = KnowledgeGraph(store_path=store)
    relation_id = _relation(graph)
    accounts = {
        "author": _principal("u-1", approve=True),
        "reviewer": _principal("u-9", approve=True),
        "outsider": _principal("u-8", department="other", approve=True),
        "staff": _principal("u-7"),
    }
    monkeypatch.setattr(intelligence, "_graph", graph)
    monkeypatch.setattr(
        intelligence, "principal_from_request", lambda request: accounts.get(request.headers.get("test-user"))
    )
    audits = []
    monkeypatch.setattr(intelligence, "record_audit", lambda *args: audits.append(args))
    app = FastAPI()
    app.include_router(intelligence.router)
    client = TestClient(app)
    base = "/knowledge-graph/relations"
    review = f"{base}/{relation_id}/verification"
    evidence = {"outcome": "verified", "document": DOC, "section": SECTION}
    reviewer = {"test-user": "reviewer"}

    assert client.get(base, headers=reviewer).json()["relations"] == []
    assert client.get(review).status_code == 401
    assert client.get(review, headers={"test-user": "staff"}).status_code == 403
    assert client.post(review, headers={"test-user": "staff"}, json=evidence).status_code == 403
    outsider = {"test-user": "outsider"}
    for response in (client.get(review, headers=outsider), client.post(review, headers=outsider, json=evidence)):
        assert response.status_code == 404
        assert response.json() == client.get(f"{base}/missing/verification", headers=outsider).json()
    assert client.post(review, headers={"test-user": "author"}, json=evidence).status_code == 403
    assert client.get(review, headers=reviewer).json()["relation_id"] == relation_id
    assert client.post(review, headers=reviewer, json={**evidence, "section": ""}).status_code == 400

    def fail_write(*args):
        raise OSError("disk failure")

    with monkeypatch.context() as failed_store:
        failed_store.setattr(graph._store, "upsert", fail_write)
        assert client.post(review, headers=reviewer, json=evidence).status_code == 503
        assert graph._relations[relation_id].verification_state == "unverified"

    verified = client.post(review, headers=reviewer, json=evidence)
    assert verified.status_code == 200
    assert verified.json()["verified_by"] == "u-9"
    assert verified.json()["verified_section"] == SECTION
    rejected = client.post(review, headers=reviewer, json={"outcome": "rejected", "note": "wrong rule"})
    assert rejected.status_code == 200
    saved = KnowledgeGraph(store_path=store).get(relation_id, principal=accounts["reviewer"])
    assert (saved.verification_state, saved.verified_section, saved.verification_note) == ("rejected", "", "wrong rule")
    assert audits[-1][1:] == ("resource:approve", "allowed", relation_id, "relation_rejected")
    assert client.get(base, headers=reviewer).json()["relations"] == []
