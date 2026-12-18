"""Resolve project objects through the same scopes used by their business pages."""

from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import urlencode

from app.common.policy import ACTION_VIEW, authorization_decision
from app.knowledge_graph.project_types import Edge, Node

_LOOKUPS: ContextVar[dict | None] = ContextVar("project_graph_lookups", default=None)


@contextmanager
def project_lookup_scope():
    from app.storage.datasets import dataset_read_scope

    token = _LOOKUPS.set({})
    try:
        with dataset_read_scope():
            yield
    finally:
        _LOOKUPS.reset(token)


def _cached(principal, key, read):
    cache = _LOOKUPS.get()
    if cache is None:
        return read()
    # Bound to a single request, including cached denials and missing versions.
    key = (principal.user_id, principal.auth_version, *key)
    if key not in cache:
        cache[key] = read()
    return cache[key]


def _visible_document(principal, version: dict) -> bool:
    # Import at lookup time because document publication also writes graph candidates.
    from app.api.v1.chat import _document_authorization_decision

    return _document_authorization_decision(principal, version["filename"], version, ACTION_VIEW).allowed


def _document_row_node(row: dict) -> Node:
    filename = row["filename"]
    version = str(row["version"])
    href = "/docs?" + urlencode({"document": filename, "version": version})
    return Node("document", filename, version, filename, href)


def document_node(principal, filename: str, version: int | str | None = None) -> Node | None:
    return _cached(principal, ("document", filename, str(version or "")),
                   lambda: _read_document_node(principal, filename, version))


def _read_document_node(principal, filename: str, version) -> Node | None:
    from app.documents.catalog import latest_document_version, list_document_versions

    if not filename:
        return None
    current = latest_document_version(filename)
    if not current or not _visible_document(principal, current):
        return None
    if version is None or version == "":
        return _document_row_node(current)
    if str(current["version"]) == str(version):
        return _document_row_node(current)
    retained = next((row for row in list_document_versions(filename)
                     if str(row.get("version")) == str(version)), None)
    return _document_row_node(retained) if retained and _visible_document(principal, retained) else None


def dataset_node(principal, version_id: str) -> Node | None:
    return _cached(principal, ("dataset", version_id), lambda: _read_dataset_node(principal, version_id))


def _read_dataset_node(principal, version_id: str) -> Node | None:
    from app.storage.datasets import dataset_registry

    if not version_id:
        return None
    scope = dataset_registry.scope_for_version(version_id)
    return scoped_dataset_node(principal, dataset_registry.dataset_for_version(version_id), version_id, scope)


def scoped_dataset_node(principal, dataset, version_id, scope):
    if not authorization_decision(principal, scope, action=ACTION_VIEW, require_resource_scope=True).allowed:
        return None
    if dataset is None:
        return None
    href = "/data?" + urlencode({"filename": dataset.filename, "version": version_id})
    return Node("dataset", dataset.dataset_id, version_id, dataset.filename, href)


def metric_document_node(principal, definition) -> Node | None:
    if not definition.verified_against_documents:
        return None
    raw = definition.verified_document.strip()
    filename, marker, version = raw.rpartition("#version=")
    if marker:
        return document_node(principal, filename, version) if version.isdigit() else None
    return document_node(principal, raw)


def metric_visible(principal, definition) -> bool:
    if not definition.verified_against_documents:
        return not definition.source_relation_id
    return metric_document_node(principal, definition) is not None


def metric_node(definition) -> Node:
    from app.semantics.examples import EXAMPLE_PREFIX
    from app.semantics.registry import SOURCE_CODE

    # Graph discovery can show related rules without using broad terms to bind a calculation.
    terms = tuple(term for term in definition.match_terms if not term.startswith(EXAMPLE_PREFIX))
    if definition.source == SOURCE_CODE and definition.metric_id == "expense.travel.total":
        terms += ("报销", "差旅报销")
    return Node("metric", definition.definition_id, definition.definition_version, definition.metric_name,
                search_terms=terms)


def collect_catalog(principal) -> tuple[list[Node], list[Edge]]:
    from app.documents.catalog import current_documents
    from app.semantics import registry
    from app.storage.datasets import dataset_registry

    nodes = [_document_row_node(row) for row in current_documents()
             if row.get("filename") and row.get("version") and _visible_document(principal, row)]
    edges = []
    for dataset in dataset_registry.list():
        node = dataset_node(principal, dataset.current_version_id)
        if node:
            nodes.append(node)

    owner = str(principal.user_id)
    definitions = {definition.definition_id: definition
                   for definition in registry.effective_definitions(owner, principal=principal)}
    definitions.update({definition.definition_id: definition
                        for definition in registry.visible_table_definitions(owner, principal=principal)})
    for definition in definitions.values():
        if not definition.definition_id:
            continue
        basis = metric_document_node(principal, definition)
        if basis is None and (definition.verified_against_documents or definition.source_relation_id):
            continue
        metric = metric_node(definition)
        nodes.append(metric)
        if basis and "#version=" in definition.verified_document:
            nodes.append(basis)
            edges.append(Edge(basis, metric, "defines_metric", "核实并发布为指标口径",
                              definition.verified_section, basis.href))
    return nodes, edges


def collect_document_relations(principal, *, documents=None, query: str = "") -> tuple[list[Node], list[Edge]]:
    from app.knowledge_graph.document_extraction import iter_verified_document_relations, locator_section

    nodes, edges = [], []
    for record in iter_verified_document_relations(principal, documents=documents, query=query):
        source = document_node(principal, record.source_entity, record.source_document_version)
        target = document_node(principal, record.target, record.target_document_version)
        if source and target:
            nodes.extend((source, target))
            # Follow dependency flows from the referenced basis to its consumer.
            # Supersession is a time relation from the replaced item to its replacement.
            label = {"引用": "被引用", "替代": "被替代为", "要求使用表单": "被要求使用",
                     "相关资料": "列为相关资料"}[record.relation]
            location = locator_section(record.source_locator)
            where = {"section": location}
            if record.source_locator.get("page"):
                where["page"] = record.source_locator["page"]
            edges.append(Edge(target, source, record.relation, label,
                              f"{location} · {record.source_quote}", source.href + "&" + urlencode(where)))
    return nodes, edges
