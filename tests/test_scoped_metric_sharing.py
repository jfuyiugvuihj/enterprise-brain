from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.common.identity import Principal
from app.semantics import registry
from app.semantics.examples import encode_examples, parse_metric_example, resolve_metric_example
from app.semantics.execution import bind_metric, validate_binding
from test_alert_scan_scope import alert_pg
from test_metric_execution import definition


def test_shared_metric_follows_current_dataset_and_evidence_permissions(monkeypatch):
    from app.api.v1 import chat
    from app.storage import datasets

    def employee(name, department):
        return Principal.from_user({"id": name, "username": name, "role": "staff", "department": department})

    staff = [employee("fei", "finance"), employee("lin", "finance")]
    outsider = employee("wu", "sales")
    row = definition(owner_id=f"{registry.system_owner_id()}:scoped-metrics",
                     source_scope=("expense-data",), verified_document="费用口径.md#version=1",
                     match_terms=encode_examples(["{月份}平均报销额是多少", "算一下{月份}每笔报销的均值"]))
    table = SimpleNamespace(dataset_id="expense-data", filename="费用.csv", status="active",
                            resource_scope={"resource_type": "dataset", "classification": 1, "department": "finance"})
    document = {"owner_id": "owner", "version": 1, "classification": 1, "department": "finance"}
    current = {**document, "version": 2}
    scoped_rows = [row]
    monkeypatch.setattr(registry, "_table_definitions", lambda owner: scoped_rows if owner == row.owner_id else [])
    monkeypatch.setattr(datasets, "dataset_registry", SimpleNamespace(get=lambda key: table if key == table.dataset_id else None))
    monkeypatch.setattr(chat, "_latest_document_version", lambda filename: current.copy())
    monkeypatch.setattr(chat, "list_document_versions", lambda filename: [current.copy(), document.copy()])
    phrases = ["2026年10月平均报销额是多少", "算一下2026-10每笔报销的均值"]
    matches = [resolve_metric_example(parse_metric_example(phrase), principal.user_id, table, principal=principal)
               for phrase, principal in zip(phrases, staff)]
    assert matches[0] == matches[1] and matches[0][0]["definition_id"] == row.definition_id
    assert all(any(item["metric_name"] == row.metric_name for item in
                   registry.metric_catalog(principal.user_id, principal=principal)["metrics"]) for principal in staff)
    assert resolve_metric_example(parse_metric_example(phrases[0]), outsider.user_id, table, principal=outsider) is None
    table.resource_scope["visibility"] = "enterprise"
    # A shared table alone never grants access to the indicator's evidence.
    assert row.metric_name not in str(registry.metric_catalog(outsider.user_id, principal=outsider))
    assert row.verified_document not in str(registry.metric_catalog(outsider.user_id, principal=outsider))
    assert row.metric_name not in str(registry.metric_catalog())
    with pytest.raises(ValueError, match="不可用"):
        bind_metric(row.definition_id, outsider.user_id, table, principal=outsider)
    current["department"] = "sales"
    with pytest.raises(ValueError, match="不可用"):
        validate_binding(matches[0][0], staff[0].user_id, table, principal=staff[0])
    assert row.metric_name not in str(registry.metric_catalog(staff[0].user_id, principal=staff[0]))
    current["department"] = "finance"
    scoped_rows.append(replace(row, definition_id="new-id", definition_version="v2", status="retired"))
    assert resolve_metric_example(parse_metric_example(phrases[0]), staff[0].user_id, table, principal=staff[0]) is None


def test_admin_can_publish_and_retire_an_indicator_for_authorized_employees(alert_pg, monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1 import chat, intelligence
    from app.documents import catalog
    from app.knowledge_graph.project_sources import collect_catalog
    from app.knowledge_graph.service import KnowledgeGraph
    from app.storage import calculations, datasets
    from app.storage.persistence import PostgresPersistenceAdapter
    from tests.test_knowledge_graph_verification import _relation

    def account(name, role, department):
        return Principal.from_user({"id": name, "username": name, "role": role, "department": department})

    people = {
        "admin": account("admin", "admin", "研发部"),
        "manager": account("manager", "manager", "研发部"),
        "fei": account("fei", "staff", "研发部"),
        "lin": account("lin", "staff", "研发部"),
        "wu": account("wu", "staff", "sales"),
    }
    graph = KnowledgeGraph(store_path=tmp_path / "relations.json")
    relation = _relation(graph)
    graph.record_verification(relation, principal=people["admin"], document="合成制度.md",
                              section="报销", document_version=1)
    file = tmp_path / "expense.csv"
    file.write_text("日期,金额（元）,部门\n2026-10-01,2,研发部\n2026-11-01,5,研发部\n", encoding="utf-8")
    store = datasets.DatasetRegistry(tmp_path, store=datasets.PostgresDatasetTableStore(connection_factory=alert_pg))
    source = store.register(file, principal=people["fei"], classification="public")
    calc = calculations.CalculationStorage(PostgresPersistenceAdapter(alert_pg))
    monkeypatch.setattr(calculations, "dataset_registry", store)
    monkeypatch.setattr(calculations, "calculation_storage", calc)
    document = {"filename": "合成制度.md", "owner_id": "u-1", "version": 1, "classification": 1, "department": "研发部"}
    principal_for = lambda request: people.get(request.headers.get("test-user"))
    for module in (chat, intelligence):
        monkeypatch.setattr(module, "principal_from_request", principal_for)
        monkeypatch.setattr(module, "record_audit", lambda *args, **kwargs: None)
    monkeypatch.setattr(chat, "_latest_document_version", lambda name: document if name == "合成制度.md" else None)
    monkeypatch.setattr(catalog, "latest_document_version", lambda name: document if name == "合成制度.md" else None)
    monkeypatch.setattr(catalog, "current_documents", lambda: [document])
    monkeypatch.setattr(intelligence, "_graph", graph)
    monkeypatch.setattr(datasets, "dataset_registry", store)
    monkeypatch.setattr(registry, "_conn", alert_pg)
    monkeypatch.setattr(registry, "_database_available", lambda: True)
    app = FastAPI()
    app.include_router(intelligence.router)
    client = TestClient(app)
    endpoint = f"/knowledge-graph/relations/{relation}/definition"
    options = dict(metric_id="shared.expense", metric_name="合成月报销金额", definition_version="v1",
                   formula="SUM(金额（元）)", unit="元", dataset=source.filename, period_type="month",
                   sharing="authorized", example_questions=["{月份}报销合计", "算一下{月份}报销一共多少",
                                                            "算一下{月份}的报销总额"])
    assert client.post(endpoint, json=options, headers={"test-user": "manager"}).status_code == 403
    published = client.post(endpoint, json=options, headers={"test-user": "admin"})
    assert published.status_code == 200, published.text
    item_id = published.json()["promoted_definition_id"]
    repeat = client.post(endpoint, json=options, headers={"test-user": "admin"})
    assert repeat.json()["promoted_definition_id"] == item_id
    metric_url = "/semantics/metrics"
    for user in ("fei", "lin"):
        payload = client.get(metric_url, headers={"test-user": user}).json()
        assert any(item["provenance"]["definition_id"] == item_id for item in payload["metrics"])
        _, edges = collect_catalog(people[user])
        assert any(edge.source.id == document["filename"] and edge.target.id == item_id for edge in edges)
    assert all(node.id != item_id for node in collect_catalog(people["wu"])[0])
    for endpoint_response in (
        client.get(metric_url, headers={"test-user": "wu"}),
        client.post("/semantics/match", json={"question": options["metric_name"]}, headers={"test-user": "wu"}),
    ):
        assert endpoint_response.status_code == 200
        assert item_id not in endpoint_response.text and "合成月报销金额" not in endpoint_response.text
    saved = bind_metric(item_id, people["fei"].user_id, source, principal=people["fei"])
    from app.agents import tools
    from app.agents.evidence import new_evidence_bag
    from app.common import cache
    from app.semantics import execution

    monkeypatch.setattr(cache, "_redis", cache._MemoryRedis())
    actual = execution.calculate_metric
    executed = []

    def count_calculation(*args, **kwargs):
        executed.append(args[2])
        return actual(*args, **kwargs)

    monkeypatch.setattr(execution, "calculate_metric", count_calculation)
    for user, question in (("fei", "2026年10月报销合计"), ("lin", "算一下2026-10报销一共多少")):
        member = people[user]
        binding, query = resolve_metric_example(parse_metric_example(question), member.user_id, source, principal=member)
        context = {"filename": source.filename, "version_id": source.version_id, "query": query,
                   "sha256": source.content_sha256, "metric_binding": binding, "metric_from_example": True}
        bag = new_evidence_bag()
        config = {"configurable": {"principal": member, "data_filename": source.filename, "worker": "data",
                  "thread_id": "shared-metric", "request_id": user, "data_question": query, "data_context": context,
                  "evidence_bag": bag}}
        answer = tools._analyze_data(query, config)
        assert "合成月报销金额：2.00" in answer, answer
        recorded = calc.list_for(member, request_id=user)[0]
        assert recorded["dataset_version_id"] == source.version_id
        assert recorded["parameters"].get("result_reused", False) is (user == "lin")
        assert bool(bag["report_facts"][0].get("cached_at")) is (user == "lin")
        assert tools._verified_report_inputs(bag, member) == {
            "calculation_run_ids": [recorded["calculation_run_id"]],
            "source_version_ids": [source.version_id],
        }
    from app.agents.orchestrator import _numbered_data_answer
    from app.agents.task_review import scoped_question_items
    mixed = "① 算一下2026-10的报销总额？\n② 只依据《合成制度.md》回答：费用发生后几个工作日内提交原始凭证？"
    mixed_bag = new_evidence_bag()
    config = {"configurable": {"principal": people["lin"], "data_filename": source.filename, "worker": "data",
              "thread_id": "shared-metric", "request_id": "mixed-lin", "evidence_bag": mixed_bag}}
    mixed_answer = _numbered_data_answer(scoped_question_items(mixed), mixed, config, mixed=True)
    assert "合成月报销金额：2.00" in mixed_answer
    assert "原始凭证" not in mixed_answer
    assert calc.list_for(people["lin"], request_id="mixed-lin")[0]["parameters"]["result_reused"]
    assert mixed_bag["datasets"][0]["source_id"] == source.dataset_id
    assert executed == ["统计2026年10月的数据"]
    own_result = calc.list_for(people["fei"], request_id="fei")[0]
    assert not calc.can_view(own_result, people["lin"])
    document["department"] = "sales"
    assert not calc.can_view(own_result, people["fei"])
    with pytest.raises(ValueError, match="不可用"):
        validate_binding(saved, people["fei"].user_id, source, principal=people["fei"])
    document["department"] = "研发部"
    assert calc.can_view(own_result, people["fei"])
    assert client.post(endpoint + "/retire", headers={"test-user": "manager"}).status_code == 403
    assert client.post(endpoint + "/retire", headers={"test-user": "admin"}).status_code == 200
    assert calc.can_view(own_result, people["fei"])
    with pytest.raises(ValueError, match="不可用"):
        validate_binding(saved, people["fei"].user_id, source, principal=people["fei"])


def test_cache_key_requires_the_same_period_scope_data_and_metric_revision(monkeypatch):
    from app.common.departments import DEPARTMENT_ALIASES_ENV
    from app.semantics.result_cache import result_key

    def account(name, role="staff", department="finance"):
        return Principal.from_user({"id": name, "username": name, "role": role, "department": department})

    query = "统计2026年10月的数据"
    binding = {"sharing": "authorized", "definition_version": "v1", "filters": {"状态": "已支付"}}
    context = {"metric_from_example": True, "metric_binding": binding, "query": query,
               "version_id": "expenses:v1", "sha256": "original"}
    owner = account("fei")
    original = result_key(context, query, owner)
    assert original and result_key(context, query, account("lin")) == original
    assert result_key(context, query, account("lin", department="sales")) != original
    assert result_key(context, query, account("lin", role="manager")) != original
    for change in (
        {"version_id": "expenses:v2"}, {"sha256": "different-bytes"},
        {"query": "统计2026年11月的数据"},
        {"metric_binding": {**binding, "definition_version": "v2"}},
        {"metric_binding": {**binding, "filters": {"状态": "已提交"}}},
        {"report_body": "上轮的结果"}, {"metric_from_example": False},
    ):
        revised = {**context, **change}
        assert result_key(revised, revised["query"], owner) != original
    monkeypatch.setenv(DEPARTMENT_ALIASES_ENV, '{"FIN":"finance"}')
    assert result_key(context, query, owner) != original


def test_refresh_disconnects_previous_cache_entries_and_late_writes(monkeypatch):
    from app.common import cache
    from app.semantics.result_cache import read_result, result_generation, store_result

    monkeypatch.setattr(cache, "_redis", cache._MemoryRedis())
    key = "refresh-test"
    binding = {"definition_id": "bean-count"}
    result = {"rows": 2, "columns": ["金额"], "filter_note": "", "sheet_name": "",
              "analysis_scope": {"period_kind": "requested"}, "metric_result": {"binding": binding, "value": 900}}
    old = result_generation(key)
    store_result(old, result)
    assert read_result(old, binding)["result"]["metric_result"]["value"] == 900
    fresh = result_generation(key, refresh=True)
    assert fresh != old and read_result(result_generation(key), binding) is None
    store_result(old, result)
    assert read_result(result_generation(key), binding) is None
    store_result(fresh, {**result, "metric_result": {**result["metric_result"], "value": 200}})
    assert read_result(result_generation(key), binding)["result"]["metric_result"]["value"] == 200
