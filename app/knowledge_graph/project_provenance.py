"""Read business provenance through the sources' current authorization policies."""

from collections.abc import Mapping
from dataclasses import replace
from functools import lru_cache
from urllib.parse import urlencode

from app.agents.contracts import Principal
from app.common.permissions import ACTION_VIEW
from app.common.policy import authorization_decision
from app.knowledge_graph.project_index import declared_calculation_ids, declared_report_datasets, report_input_candidates
from app.knowledge_graph.project_types import Edge, Node
from app.semantics import registry as semantics
from app.semantics.execution import binding_digest
from app.storage import artifacts, calculations, datasets


def _detail(path: str, **query: object) -> str:
    return f"{path}?{urlencode(query)}"


def _metric_applies(definition, reference: Mapping) -> bool:
    """An overwritten version label alone cannot establish historical provenance."""
    snapshot = definition.to_public()
    fields = ("metric_name", "formula", "unit", "filters")
    if any(key in reference and reference[key] != snapshot[key] for key in fields):
        return False
    expected = reference.get("binding_sha256")
    if not expected and {"provenance", "status", "execution"}.issubset(reference):
        expected = binding_digest(dict(reference))
    if expected:
        for status in semantics.ACTIVE_STATUSES | {definition.status}:
            saved = replace(definition, status=status)
            if binding_digest({**saved.to_public(), "definition_id": saved.definition_id}) == expected:
                return True
        return False
    return all(key in reference for key in fields)


def visible_reports(principal, *, candidate=None):
    return [
        record for record in artifacts.artifact_registry.list_active(artifact_type="report")
        if (candidate is None or candidate(record))
        and authorization_decision(principal, record.resource_scope, action=ACTION_VIEW, require_resource_scope=True).allowed
        and artifacts.artifact_sources_allowed(record, principal)
    ]


def report_node(record, principal):
    return Node("report", record.artifact_id, "", record.filename,
                        _detail("/artifacts", artifact=record.artifact_id),
                        owner=principal.username if record.owner_id == principal.user_id else "")


def collect_provenance(request, principal: Principal, *, input_run_id: str = "") -> tuple[list[Node], list[Edge]]:
    """Collect nodes and evidence in the supplied request principal's current scope."""
    from app.api.v1 import alerts
    from app.insights.alert_evidence import visible_observations
    from app.knowledge_graph.project_sources import dataset_node, document_node, metric_document_node, metric_node, metric_visible
    from app.rag.indexing import document_index_id, document_resource_version_id, read_index_metadata
    from app.semantics.sharing import shared_definition_allowed

    if not authorization_decision(principal, None, action=ACTION_VIEW).allowed:
        return [], []

    nodes, edges = {}, {}

    def add(node: Node) -> Node:
        nodes[node.key] = node
        return node

    def connect(source: Node | None, target: Node, relation: str, label: str, evidence: str,
                *, evidence_links_to_source: bool = False):
        if source is None:
            return
        add(source)
        edge = Edge(source, target, relation, label, evidence,
                    source.href if evidence_links_to_source else target.href)
        edges[edge.key] = edge

    @lru_cache(maxsize=None)
    def dataset(version_id: str) -> Node | None:
        return dataset_node(principal, version_id) if version_id else None

    @lru_cache(maxsize=None)
    def document(filename: str, version: str) -> Node | None:
        return document_node(principal, filename, version) if filename and version else None

    @lru_cache(maxsize=1)
    def retained_indexes():
        versions, _ = read_index_metadata()
        return {version.index_version_id: version for version in versions
                if version.status in {"published", "superseded"}}

    definitions = {}
    for item in semantics.visible_table_definitions(principal.user_id, principal=principal):
        if item.definition_id and item.definition_version and metric_visible(principal, item):
            node = add(metric_node(item))
            definitions[(node.id, node.version)] = (node, item)

    @lru_cache(maxsize=1)
    def shared_history():
        owner = semantics.scoped_shared_owner_id()
        return {(item.definition_id, item.definition_version): item
                for item in semantics._table_definitions(owner) if item.owner_id == owner}

    def metric(reference: Mapping | None, definition_id: str | None = None) -> Node | None:
        if not isinstance(reference, Mapping):
            return None
        identifier = str(reference.get("definition_id") or "")
        version = str(reference.get("definition_version") or "")
        if not identifier or not version or (definition_id is not None and identifier != definition_id):
            return None
        pair = definitions.get((identifier, version))
        if pair:
            return pair[0] if _metric_applies(pair[1], reference) else None
        historical = shared_history().get((identifier, version))
        if historical is None or not _metric_applies(historical, reference) or not shared_definition_allowed(historical, principal):
            return None
        basis = metric_document_node(principal, historical)
        if basis is None:
            return None
        node = add(metric_node(historical))
        definitions[(identifier, version)] = (node, historical)
        edge = Edge(add(basis), node, "defines_metric", "核实并发布为指标口径", historical.verified_section, basis.href)
        edges[edge.key] = edge
        return node

    query = request.query_params if request is not None else {}
    rule_rows = [] if input_run_id else alerts.graph_rule_records(principal)
    if input_run_id:
        alert_rows = []
    elif query.get("kind") == "rule" and query.get("direction") == "downstream":
        selected_rule = next((row["id"] for row in rule_rows if str(row["id"]) == query.get("id")), None)
        alert_rows = alerts.graph_alert_records(principal, rule_id=selected_rule) if selected_rule is not None else []
    else:
        alert_rows = alerts.graph_alert_records(principal)
    observations = {row["id"]: [*visible_observations(principal, row), row.get("evidence") or {}]
                    for row in alert_rows}
    # A report is a sink. Its upstream walk never visits another report.
    target = query.get("id") if query.get("kind") == "report" and query.get("direction") == "upstream" else None
    if input_run_id:
        reports, report_calculations, report_datasets = [], {}, {}
    else:
        reports = visible_reports(principal, candidate=(lambda item: item.artifact_id == target) if target else None)
        report_calculations, report_datasets = report_input_candidates(artifacts.artifact_registry.persistence, reports)
    provenance_ids = {run_id for candidates in report_calculations.values() for run_id in candidates}
    provenance_ids.update(observation["calculation_run_id"] for rows in observations.values()
                          for observation in rows if observation.get("calculation_run_id"))
    dataset_version = query.get("version", "") if query.get("kind") == "dataset" else ""
    if query.get("kind") == "calculation" and query.get("id"):
        provenance_ids.add(query["id"])
    elif query.get("q", "").startswith("calc_"):
        provenance_ids.add(query["q"])

    storage = calculations.calculation_storage
    runs, run_nodes, run_metrics = {}, {}, {}
    if getattr(storage.persistence, "connection_factory", None) is not None:
        if input_run_id:
            selected = storage.get(input_run_id)
            records = [selected] if selected and storage.can_view(selected, principal) else []
        else:
            records = storage.iter_for(principal, provenance_ids=provenance_ids,
                                       provenance_dataset_version=dataset_version)
        for row in records:
            if row["status"] != "completed":
                continue
            run_id = row["calculation_run_id"]
            parameters = row["parameters"]
            input_node = dataset(row["dataset_version_id"])
            label = f"{input_node.label} · 计算 {run_id[-8:]}" if input_node else f"计算 {run_id}"
            margin = parameters.get("operation") == "gross_margin"
            versions = parameters["source_version_ids"] if margin else [row["dataset_version_id"]]
            sources = ()
            if margin:
                # Only name the pair when both historical sources are still visible.
                cost = dataset(versions[1])
                if not input_node or not cost:
                    continue
                period = parameters.get("period") or {}
                dates = " 至 ".join(str(period[k]) for k in ("start_date", "end_date") if period.get(k))
                sources = ((input_node.label, input_node.version), (cost.label, cost.version))
                label = " · ".join(filter(None, ("商品毛利", dates, "尾号 " + run_id[-8:])))
            node = add(Node("calculation", run_id, "", label, margin_sources=sources,
                            search_terms=tuple(name for name, _ in sources)))
            runs[run_id] = row
            run_nodes[run_id] = node
            for version_id in versions:
                connect(dataset(version_id), node, "reads_dataset", "读取数据", "计算记录保存的实际数据版本")
            metric_result = row["result"].get("metric_result")
            if not isinstance(metric_result, Mapping):
                metric_result = {}
            if parameters.get("operation") == "alert_threshold":
                binding = row["result"].get("metric_definition")
            else:
                binding = metric_result.get("binding") or (
                    parameters.get("metric_binding") if parameters.get("operation") != "query_data" else None
                )
                if metric_result.get("binding_sha256") and binding:
                    binding = {**binding, "binding_sha256": metric_result["binding_sha256"]}
            source = metric(binding, row.get("metric_definition_id"))
            if source is not None:
                run_metrics[run_id] = source
                connect(source, node, "uses_metric", "使用口径", "计算记录保存的指标口径版本")

    rules, alert_nodes = {}, {}
    for row in rule_rows:
        rule_id = str(row["id"])
        options = row.get("options") or {}
        node = add(Node("rule", rule_id, "", row["name"], _detail("/insights", rule=rule_id),
                        owner=options.get("owner_username") or ""))
        rules[rule_id] = node
        connect(metric(options.get("metric_reference")), node, "uses_metric", "使用口径", "规则配置登记的指标口径版本")
        if options.get("version_policy") == "fixed" and options.get("version_id"):
            version = datasets.dataset_registry.version_row(options["version_id"])
            if version and version.content_sha256 == options.get("sha256"):
                connect(dataset(options["version_id"]), node, "pins_dataset", "固定数据版本", "规则配置固定的数据版本与校验值")

    for row in alert_rows:
        alert_id = str(row["id"])
        rule = rules.get(str(row.get("rule_id") or ""))
        label = f"{rule.label} · 告警 {alert_id}" if rule else f"告警 {alert_id}"
        node = add(Node("alert", alert_id, "", label, _detail("/insights", alert=alert_id),
                        owner=row.get("assignee") or ""))
        alert_nodes[alert_id] = node
        connect(rule, node, "triggers_alert", "触发告警", "告警台账记录的触发规则")
        for observed in observations[row["id"]]:
            source = dataset(str(observed.get("version_id") or ""))
            if source and source.id == observed.get("dataset_id"):
                connect(source, node, "reads_dataset", "读取数据", "已授权的告警观测记录保存的数据版本")
            connect(metric(observed.get("metric_definition")), node, "uses_metric", "使用口径", "已授权的告警观测记录保存的指标口径版本")
            run_id = observed.get("calculation_run_id")
            run = runs.get(run_id)
            if (run and run["parameters"].get("operation") == "alert_threshold"
                    and run["dataset_version_id"] == observed.get("version_id")
                    and run["owner_id"] == observed.get("owner_id")
                    and run["result"].get("observed_at") == observed.get("observed_at")):
                connect(run_nodes[run_id], node, "produces_alert", "生成告警观测", "告警观测登记的计算编号")

    for record in reports:
        node = add(report_node(record, principal))
        metadata = record.metadata
        for version_id in declared_report_datasets(record).intersection(report_datasets.get(record.artifact_id, ())):
            connect(dataset(version_id), node, "reads_dataset", "读取数据", "报告生成记录保存的数据版本",
                    evidence_links_to_source=True)
        for source in metadata.get("source_documents", []):
            filename = str(source.get("source_name") or "")
            version = str(source.get("version_id") or "")
            index = retained_indexes().get(source.get("index_version_id"))
            if (filename and version.isdigit() and index and index.index_id == document_index_id(filename)
                    and index.source_version_id == document_resource_version_id(filename, int(version))):
                connect(document(filename, version), node, "cites_document", "引用资料", "报告生成记录保存的原文版本",
                        evidence_links_to_source=True)
        connect(alert_nodes.get(str(metadata.get("source_alert_id") or "")), node,
                "uses_alert", "使用告警", "报告生成记录登记的来源告警")
        declared_calculations = declared_calculation_ids(record)
        linked = {key: runs[key] for key in report_calculations.get(record.artifact_id, ())
                  if key in runs and key in declared_calculations and calculations.artifact_matches_run(record, runs[key])}
        sections = {key: run["result"].get("report_section") for key, run in linked.items()
                    if run["parameters"].get("operation") == "template_report"}
        for run_id in linked:
            note = "报告生成记录登记的已完成计算"
            if run_id in sections:
                section = sections[run_id]
                if section is None and len(sections) == 2:
                    other = next(value for key, value in sections.items() if key != run_id)
                    section = {"summary": "detail", "detail": "summary"}.get(other)
                note = {"summary": "用于报告概览", "detail": "用于报告明细"}.get(section, "用于报告概览与明细")
            connect(run_nodes[run_id], node, "produces_report", "生成报告", note)
            connect(run_metrics.get(run_id), node, "uses_metric", "使用口径", "报告登记的计算保存的指标口径版本")

    return list(nodes.values()), list(edges.values())
