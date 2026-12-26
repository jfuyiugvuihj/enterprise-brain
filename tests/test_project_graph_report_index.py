"""The graph can only expose report inputs from currently readable business records."""

from datetime import datetime, timezone
from types import SimpleNamespace

from psycopg.types.json import Jsonb

from app.agents.contracts import Principal
from app.api.v1 import alerts
from app.knowledge_graph.project_graph import ProjectGraph
from app.knowledge_graph.project_provenance import collect_provenance
from app.knowledge_graph.project_types import node_key
from app.storage import artifacts, calculations, datasets
from app.storage.persistence import PostgresPersistenceAdapter
from test_alert_scan_scope import alert_pg


def test_report_index_stays_in_sync_and_never_grants_graph_access(alert_pg, monkeypatch, tmp_path):
    owner = Principal.from_user({"username": "project-report-index-owner", "role": "manager",
                                 "department": "finance", "department_ids": ["finance"]})
    revoked = owner.model_copy(update={"department": "sales", "department_ids": ["sales"]})
    persistence = PostgresPersistenceAdapter(alert_pg)
    report_registry = artifacts.ArtifactRegistry(tmp_path, persistence=persistence)
    dataset_registry = datasets.DatasetRegistry(tmp_path, store=datasets.PostgresDatasetTableStore(connection_factory=alert_pg))
    calculation_storage = calculations.CalculationStorage(persistence)
    monkeypatch.setattr(artifacts, "artifact_registry", report_registry)
    monkeypatch.setattr(datasets, "dataset_registry", dataset_registry)
    monkeypatch.setattr(calculations, "dataset_registry", dataset_registry)
    monkeypatch.setattr(calculations, "calculation_storage", calculation_storage)

    data_file = tmp_path / "budget.csv"
    data_file.write_text("total\n200\n", encoding="utf-8")
    dataset = dataset_registry.register(data_file, principal=owner)
    costs_file = tmp_path / "costs.csv"
    costs_file.write_text("total\n100\n", encoding="utf-8")
    costs = dataset_registry.register(costs_file, principal=owner)
    parameters = {"session_id": "scope:worker", "scope": {"department_ids": ["finance"], "classification": "internal"}}
    run = calculation_storage.start_run(owner.user_id, dataset.version_id, "correct-turn", parameters)
    unrelated = calculation_storage.start_run(owner.user_id, dataset.version_id, "other-turn", parameters)
    for item in (run, unrelated):
        calculation_storage.complete_run(item["calculation_run_id"], {"answer": 200})
    run_id, unrelated_id = [item["calculation_run_id"] for item in (run, unrelated)]

    report_path = tmp_path / "budget.pdf"
    report_path.write_bytes(b"%PDF-1.4\n")
    report = report_registry.register(report_path, artifact_type="report", principal=owner,
                                      session_id="scope", request_id="correct-turn",
                                      source_version_id=dataset.version_id,
                                      source_version_ids=[dataset.version_id, costs.version_id],
                                      calculation_run_ids=[run_id, unrelated_id, run_id])
    report_id = report.artifact_id

    def indexed_ids(conn):
        rows = conn.execute("SELECT calculation_run_id FROM project_graph_report_inputs WHERE report_id = %s",
                            (report_id,)).fetchall()
        return {row["calculation_run_id"] for row in rows}

    def lineage(principal):
        nodes, edges = collect_provenance(None, principal)
        return ProjectGraph(nodes, edges).neighborhood(node_key("report", report_id), direction="upstream")

    with alert_pg() as conn:
        assert indexed_ids(conn) == {run_id, unrelated_id}
    result = lineage(owner)
    assert {edge["source"] for edge in result["edges"] if edge["relation"] == "produces_report"} == {
        node_key("calculation", run_id)}
    data_keys = {node_key("dataset", item.dataset_id, item.version_id) for item in (dataset, costs)}
    data_nodes = {node["key"]: node["href"] for node in result["nodes"] if node["key"] in data_keys}
    assert data_nodes.keys() == data_keys
    assert {edge["source"]: edge["evidence"]["href"] for edge in result["edges"]
            if edge["relation"] == "reads_dataset"} == data_nodes
    assert lineage(revoked) is None

    with alert_pg() as conn:
        conn.execute("DELETE FROM project_graph_report_inputs WHERE report_id = %s", (report_id,))
        conn.execute("DELETE FROM project_graph_report_datasets WHERE report_id = %s", (report_id,))
    # The database relation must actually supply the candidate read path.
    assert not {edge["relation"] for edge in lineage(owner)["edges"]} & {"produces_report", "reads_dataset"}
    with alert_pg() as conn:
        conn.execute("SELECT project_graph_rebuild_report_inputs()")
    assert any(edge["relation"] == "produces_report" for edge in lineage(owner)["edges"])
    assert {edge["source"] for edge in lineage(owner)["edges"] if edge["relation"] == "reads_dataset"} == data_keys

    with alert_pg() as conn:
        conn.execute("UPDATE artifacts SET metadata = jsonb_set(metadata, '{calculation_run_ids}', %s) "
                     "WHERE artifact_id = %s", (Jsonb([unrelated_id, unrelated_id]), report_id))
        assert indexed_ids(conn) == {unrelated_id}
        conn.rollback()
    with alert_pg() as conn:
        assert indexed_ids(conn) == {run_id, unrelated_id}
        conn.execute("UPDATE artifacts SET expires_at = %s WHERE artifact_id = %s",
                     (datetime(2026, 1, 1, tzinfo=timezone.utc), report_id))
    assert lineage(owner) is None
    assert report_registry.soft_delete(report_id)
    with alert_pg() as conn:
        assert indexed_ids(conn) == set()
        assert conn.execute("SELECT COUNT(*) AS count FROM project_graph_report_datasets WHERE report_id = %s",
                            (report_id,)).fetchone()["count"] == 0


def test_focused_rule_uses_live_alert_association_with_current_scope(alert_pg, monkeypatch):
    monkeypatch.setattr(alerts, "_database_available", lambda: True)
    monkeypatch.setattr(alerts, "_conn", alert_pg)
    manager = Principal.from_user({"username": "graph-rule-manager", "role": "manager", "department": "finance"})
    rule_ids = []
    alert_ids = []
    with alert_pg() as conn:
        for title in ("First rule", "Other rule"):
            rule_id = conn.execute("INSERT INTO alert_rules (name, metric, threshold, options) "
                                   "VALUES (%s, 'total', 50, %s) RETURNING id",
                                   (title, Jsonb({"owner_id": manager.user_id}))).fetchone()["id"]
            rule_ids.append(rule_id)
            alert_ids.append(conn.execute("INSERT INTO alerts (rule_id, department) VALUES (%s, 'finance') RETURNING id",
                                          (rule_id,)).fetchone()["id"])
        # The SQL candidate matches the selected rule but fails the alert's current scope.
        restricted = conn.execute("INSERT INTO alerts (rule_id, department) VALUES (%s, 'sales') RETURNING id",
                                  (rule_ids[0],)).fetchone()["id"]

    focus = SimpleNamespace(query_params={"kind": "rule", "id": str(rule_ids[0]), "direction": "downstream"})
    nodes, edges = collect_provenance(focus, manager)
    assert {node.id for node in nodes if node.kind == "alert"} == {str(alert_ids[0])}
    assert {(edge.source.id, edge.target.id) for edge in edges if edge.relation == "triggers_alert"} == {
        (str(rule_ids[0]), str(alert_ids[0]))}
    assert restricted not in {int(node.id) for node in nodes if node.kind == "alert"}

    with alert_pg() as conn:
        conn.execute("DELETE FROM alert_rules WHERE id = %s", (rule_ids[0],))
    nodes, edges = collect_provenance(None, manager)
    assert str(alert_ids[0]) in {node.id for node in nodes if node.kind == "alert"}
    assert not any(edge.target.id == str(alert_ids[0]) and edge.relation == "triggers_alert" for edge in edges)
