"""Source records, rather than labels, drive project graph discovery."""
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace

from app.agents.contracts import Principal
from app.api.v1 import alerts
from app.documents import catalog
from app.semantics.execution import binding_digest
from app.semantics import registry as metrics
from app.storage import artifacts, calculations, datasets
from test_metric_execution import definition


def test_template_report_requires_an_explicit_finished_section_and_its_source_version():
    report = SimpleNamespace(artifact_type="report", owner_id="lead", request_id=None, session_id=None,
                             source_version_id="current", metadata={"source_version_ids": ["current", "prior"],
                             "calculation_run_ids": ["overview", "retained"]})
    run = dict(owner_id="lead", request_id=None, status="completed", dataset_version_id="prior",
               calculation_run_id="retained", parameters={"operation": "template_report"},
               result={"report_section": "detail"})
    assert calculations.artifact_matches_run(report, run)
    shared = {"metric": "交付工时", "analysis_scope": {"period_kind": "requested"}}
    assert calculations.artifact_matches_run(report, dict(run, result=shared))
    for change in (dict(owner_id="other"), dict(request_id="chat"), dict(status="failed"),
                   dict(dataset_version_id="another"), dict(calculation_run_id="unrelated"),
                   dict(parameters={"operation": "query_data"}), dict(result={})):
        assert not calculations.artifact_matches_run(report, dict(run, **change))


def test_versioned_provenance_rechecks_retained_inputs_and_ignores_unrelated_report(monkeypatch, tmp_path):
    from app.knowledge_graph.project_provenance import collect_provenance

    owner = Principal.from_user({"username": "owner", "role": "manager", "department": "finance"})
    outsider = Principal.from_user({"username": "outsider", "role": "manager", "department": "hr"})
    dataset_store = datasets.DatasetRegistry(tmp_path, store=datasets.InMemoryDatasetTableStore())
    monkeypatch.setattr(datasets, "dataset_registry", dataset_store)
    monkeypatch.setattr(calculations, "dataset_registry", dataset_store)
    dataset_path = tmp_path / "expenses.csv"
    dataset_path.write_text("expense\n10\n", encoding="utf-8")
    first = dataset_store.register(dataset_path, principal=owner)
    current_path = dataset_store.new_version_path(first.filename)
    current_path.parent.mkdir(parents=True, exist_ok=True)
    current_path.write_text("expense\n25\n", encoding="utf-8")
    second = dataset_store.register(current_path, filename=first.filename, principal=owner)

    monkeypatch.setattr(catalog, "DOCUMENTS_DIR", str(tmp_path))
    policy = tmp_path / "policy.md"
    policy.write_text("Use authorized expenses only.", encoding="utf-8")
    catalog.record_local_document_version(policy.name, 1, "finance", str(policy), 1,
                                          principal=owner, parse_status="ready")
    first_metric = definition(definition_id="metric-original", definition_version="v1", owner_id=owner.user_id,
                              verified_document=f"{policy.name}#version=1", source_relation_id="reviewed-policy")
    second_metric = replace(first_metric, definition_id="metric-revised", definition_version="v2")
    monkeypatch.setattr(metrics, "_table_definitions", lambda owner_id: (
        [first_metric, second_metric] if owner_id == owner.user_id else []))
    binding = {**first_metric.to_public(), "definition_id": first_metric.definition_id}
    run = {"calculation_run_id": "calc-original", "owner_id": owner.user_id, "request_id": "turn",
           "status": "completed", "dataset_version_id": first.version_id,
           "metric_definition_id": first_metric.definition_id,
           "parameters": {"scope": {"classification": first.classification, "department_ids": first.department_ids},
                          "session_id": "session:part", "metric_binding": binding},
           "result": {"metric_result": {"binding": binding}}}
    store = calculations.CalculationStorage()
    monkeypatch.setattr(store, "_query", lambda sql, params: [run] if not sql.endswith("OFFSET %s") or params[-1] == 0 else [])
    monkeypatch.setattr(calculations, "calculation_storage", store)
    monkeypatch.setattr(store, "persistence", type("PostgresRead", (), {"connection_factory": object()})())
    registry = artifacts.ArtifactRegistry(tmp_path)
    monkeypatch.setattr(artifacts, "artifact_registry", registry)
    first_path = tmp_path / "first.pdf"
    first_path.write_bytes(b"%PDF-1.4\n")
    report = registry.register(first_path, artifact_type="report", principal=owner, session_id="session",
                               request_id="turn", source_version_id=first.version_id,
                               calculation_run_ids=[run["calculation_run_id"]])
    unrelated_path = tmp_path / "unrelated.pdf"
    unrelated_path.write_bytes(b"%PDF-1.4\n")
    unrelated = registry.register(unrelated_path, artifact_type="report", principal=owner, session_id="session",
                                  request_id="different-turn", source_version_id=second.version_id)
    monkeypatch.setattr(alerts, "_database_available", lambda: False)
    monkeypatch.setattr(alerts, "_MEM_RULES", [{
        "id": 1, "name": "Expense threshold", "options": {
            "owner_id": owner.user_id, "version_policy": "fixed", "data_filename": first.filename,
            "version_id": first.version_id, "sha256": first.content_sha256,
            "metric_reference": {"definition_id": first_metric.definition_id, "definition_version": "v1",
                                 "binding_sha256": binding_digest(binding)},
        },
    }])
    monkeypatch.setattr(alerts, "_MEM_ALERTS", [{
        "id": 2, "rule_id": 1, "department": owner.department, "evidence": {
            "dataset_id": first.dataset_id, "version_id": first.version_id,
            "scope": {"role": owner.role, "department": owner.department, "department_ids": sorted(owner.department_ids)},
        },
    }])

    _, edges = collect_provenance(None, owner)
    pairs = {(edge.source.kind, edge.source.id, edge.source.version, edge.target.id) for edge in edges}
    assert ("metric", first_metric.definition_id, "v1", run["calculation_run_id"]) in pairs
    assert ("metric", second_metric.definition_id, "v2", run["calculation_run_id"]) not in pairs
    assert ("dataset", first.dataset_id, first.version_id, report.artifact_id) in pairs
    assert ("calculation", run["calculation_run_id"], "", report.artifact_id) in pairs
    assert ("calculation", run["calculation_run_id"], "", unrelated.artifact_id) not in pairs
    assert ("metric", first_metric.definition_id, "v1", "1") in pairs
    assert ("rule", "1", "", "2") in pairs
    assert ("dataset", first.dataset_id, first.version_id, "2") in pairs

    # Some older or imported records retain output rows without a named result.
    # The saved parameter binding remains the exact source for this calculation.
    run["result"]["metric_result"] = [{"value": 10}]
    _, edges = collect_provenance(None, owner)
    assert any(edge.source.id == first_metric.definition_id and edge.target.id == report.artifact_id for edge in edges)

    revised_policy = tmp_path / "policy-v2.md"
    revised_policy.write_text("Restricted policy update.", encoding="utf-8")
    catalog.record_local_document_version(policy.name, 1, "hr", str(revised_policy), 2,
                                          principal=outsider, parse_status="ready")
    owner_nodes, owner_edges = collect_provenance(None, owner)
    assert not any(node.kind == "metric" for node in owner_nodes)
    assert not any(edge.source.kind == "metric" for edge in owner_edges)

    visible, hidden_edges = collect_provenance(None, outsider)
    assert not {node.id for node in visible}.intersection((first.dataset_id, report.artifact_id, first_metric.definition_id))
    assert not any(edge.target.id == report.artifact_id for edge in hidden_edges)


def test_database_alert_graph_rechecks_source_version_permissions(monkeypatch):
    principal = Principal.from_user({"username": "manager", "role": "manager", "department": "finance"})
    allowed = {"id": 1, "department": "finance"}
    hidden = {"id": 2, "department": "finance", "evidence": {"version_id": "withdrawn"},
              "assignee": "private-assignee"}

    def execute(_sql, params):
        assert params == (["finance"],)
        return SimpleNamespace(fetchall=lambda: [allowed, hidden])

    monkeypatch.setattr(alerts, "_require_ready_store", lambda _operation: None)
    monkeypatch.setattr(alerts, "_database_available", lambda: True)
    monkeypatch.setattr(alerts, "_conn", lambda: nullcontext(SimpleNamespace(execute=execute)))
    assert alerts.graph_alert_records(principal) == [allowed]
