import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.agents.contracts import Principal
from app.documents import catalog
from app.knowledge_graph import document_extraction as extraction
from app.knowledge_graph.service import KnowledgeGraph
from test_alert_scan_scope import alert_pg


def _principal(name="reviewer", department="研发部"):
    return Principal(user_id=name, username=name, department=department,
                     permissions=["resource:view", "resource:approve"])


def _register(root, filename, version, text, department="研发部"):
    location = root / catalog.build_storage_name(filename, version)
    location.write_text(text, encoding="utf-8")
    catalog.record_local_document_version(
        filename, 1, department, str(location), version=version,
        owner_id="author", parse_status="ready", index_status="indexed",
    )


def test_related_title_is_only_a_hint_and_preserves_version(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_db_available", False)
    _register(tmp_path, "收款.txt", 1, "旧说明")
    _register(tmp_path, "收款.txt", 2, "现行说明")
    _register(tmp_path, "流程.txt", 1,
              "无需参考资料：《收款》。\n相关资料：《收款》第1版。\n"
              "另见《收款》第1版。\n详见《收款》，仅作反例。\n相关资料：《收款》第3版。")
    candidate, = extraction._candidates(extraction._exact_version("流程.txt", 1))
    assert candidate.relation == "相关资料"
    assert candidate.source_locator == {"line": 2}
    assert candidate.target_document_version == 1
    assert candidate.source_quote == "相关资料：《收款》第1版。"


def test_plain_title_keeps_each_visible_alternative_pending(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_db_available", False)
    _register(tmp_path, "回款指引.txt", 1, "第一份")
    _register(tmp_path, "回款指引.md", 1, "第二份")
    _register(tmp_path, "复核.txt", 1, "禁止参照回款指引。\n办理回款登记时，请参照回款指引第1版。\n详见回款指引，仅作反例。")
    hints = list(extraction._candidates(extraction._exact_version("复核.txt", 1)))
    assert {r.target for r in hints} == {"回款指引.txt", "回款指引.md"}
    assert all(not r.verified and r.source_locator == {"line": 2} and r.relation == "相关资料" for r in hints)


def test_exact_extraction_survives_retry_and_requires_independent_review(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_db_available", False)
    quote = "本办法替代《旧制度》v1。"
    _register(tmp_path, "新版.md", 1,
              f"序言\n{quote}\n{quote}\n本办法引用《同名》。\n不得使用《旧制度》。\n"
              "举例：不生效的规定如下。必须使用《旧制度》。")
    _register(tmp_path, "旧制度.txt", 1, "旧版原文")
    _register(tmp_path, "旧制度.txt", 2, "新版原文")
    _register(tmp_path, "同名.txt", 1, "同名文档一")
    _register(tmp_path, "同名.md", 1, "同名文档二", "市场部")
    path = tmp_path / "graph.json"
    graph = KnowledgeGraph(path)

    assert extraction.queue_document("新版.md", 1, graph=graph)
    assert extraction.status_for_document("新版.md", 1, _principal(), graph=graph) == {
        "status": "queued", "candidate_count": 0,
    }
    extraction.run_pending_extractions(graph=KnowledgeGraph(path))
    graph = KnowledgeGraph(path)
    extraction.run_pending_extractions(graph=graph)
    assert extraction.status_for_document("新版.md", 1, _principal(), graph=graph) == {
        "status": "complete", "candidate_count": 1,
    }
    row, = graph.browse(principal=_principal())
    assert (row["source_entity"], row["source_document_version"]) == ("新版.md", 1)
    assert (row["relation"], row["target"], row["target_document_version"]) == ("替代", "旧制度.txt", 1)
    assert row["source_quote"] == quote
    assert row["source_locator"] == {"line": 2}
    assert list(extraction.iter_verified_document_relations(_principal(), graph=graph)) == []
    assert graph.browse(document="新版.md", principal=_principal()) == []
    with pytest.raises(PermissionError, match="self_verification_refused"):
        graph.record_verification(row["relation_id"], principal=_principal("author"))
    graph.record_verification(row["relation_id"], principal=_principal())
    reviewed, = extraction.iter_verified_document_relations(_principal(), graph=graph)
    assert reviewed.verified_document_version == 1
    employee = _principal().model_copy(update={"permissions": ["resource:view"]})
    assert len(graph.browse(document="新版.md", principal=employee)) == 1
    assert len(list(extraction.iter_verified_document_relations(employee, graph=graph))) == 1
    assert "version_number=1&source_line=2" in extraction.document_relation_evidence_href(reviewed)

    _register(tmp_path, "旧制度.txt", 3, "当前版改为其他部门", "市场部")
    assert graph.browse(principal=_principal()) == []
    assert list(extraction.iter_verified_document_relations(_principal(), graph=graph)) == []
    assert extraction.status_for_document("新版.md", 1, _principal(), graph=graph)["candidate_count"] == 0


def test_extraction_status_api_hides_an_unreadable_version(tmp_path, monkeypatch):
    from app.api.v1 import intelligence

    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_db_available", False)
    monkeypatch.setattr(intelligence, "_graph", KnowledgeGraph(tmp_path / "graph.json"))
    _register(tmp_path, "制度.txt", 1, "现行制度")
    app = FastAPI()
    app.include_router(intelligence.router, prefix="/api/v1")

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        department = {"engineering": "研发部", "sales": "市场部"}[request.headers["department"]]
        request.state.principal = _principal(department=department)
        return await call_next(request)

    with TestClient(app) as client:
        url = "/api/v1/knowledge-graph/document-extraction"
        params = {"document": "制度.txt", "version": 1}
        allowed = client.get(url, params={"document": "制度.txt"}, headers={"department": "engineering"})
        hidden = client.get(url, params=params, headers={"department": "sales"})
        missing = client.get(url, params=params | {"document": "不存在.txt"},
                             headers={"department": "sales"})
    assert allowed.json() == {"status": "missing", "candidate_count": 0}
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()


def test_document_link_index_rebuilds_without_restoring_rejected_relations(alert_pg, tmp_path, monkeypatch):
    from app.storage import artifacts
    from app.storage.persistence import PostgresPersistenceAdapter

    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_db_available", False)
    monkeypatch.setattr(artifacts, "artifact_registry", artifacts.ArtifactRegistry(
        tmp_path, persistence=PostgresPersistenceAdapter(alert_pg),
    ))
    _register(tmp_path, "制度.md", 1, "本制度引用《表单.txt》。")
    _register(tmp_path, "表单.txt", 1, "表单要求填写发票号码。")
    journal = tmp_path / "review.json"
    worker = KnowledgeGraph(journal)
    browser = KnowledgeGraph(journal)
    reviewer = _principal()
    assert extraction.queue_document("制度.md", 1, graph=worker)
    extraction.run_pending_extractions(graph=worker)
    relation, = worker.browse(principal=reviewer)
    key = relation["relation_id"]
    request = {"graph": browser, "documents": {("制度.md", 1)}}
    assert list(extraction.iter_verified_document_relations(reviewer, **request)) == []
    worker.record_verification(key, principal=reviewer)
    assert [row.relation_id for row in extraction.iter_verified_document_relations(reviewer, **request)] == [key]
    with alert_pg() as conn:
        assert conn.execute("SELECT relation_id FROM project_graph_document_links").fetchone()["relation_id"] == key
        conn.execute("SELECT project_graph_reset_document_index()")
    outsider = _principal("outsider", "市场部")
    assert list(extraction.iter_verified_document_relations(outsider, **request)) == []
    assert len(list(extraction.iter_verified_document_relations(reviewer, **request))) == 1
    assert [row.relation_id for row in extraction.iter_verified_document_relations(
        reviewer, query="表单 1", **request,
    )] == [key]
    assert not list(extraction.iter_verified_document_relations(reviewer, query="表单 2", **request))
    assert not list(extraction.iter_verified_document_relations(outsider, query="表单 1", **request))
    worker.record_verification(key, principal=reviewer, outcome="rejected")
    assert list(extraction.iter_verified_document_relations(reviewer, **request)) == []
    with alert_pg() as conn:
        assert conn.execute("SELECT relation_id FROM project_graph_document_links").fetchone() is None
