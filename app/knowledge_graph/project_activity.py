"""Personal relationship shortcuts resolve only against currently readable resources."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256

from app.knowledge_graph.project_sources import _document_row_node, _visible_document, scoped_dataset_node


def _bookmark(principal, key):
    return sha256(f"{principal.user_id}\0{key}".encode()).hexdigest()


def _stamp(value):
    try:
        date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


def saved_items(principal, nodes, wanted):
    found = {}
    for node in nodes:
        token = _bookmark(principal, node.key)
        if token in wanted:
            found[token] = dict(node.as_dict(), bookmark=token)
    return [found[token] for token in wanted if token in found]


def recent_changes(principal, mine, *, limit=30, kind="", q="", utc_offset=0):
    from app.documents.catalog import current_documents
    from app.knowledge_graph.project_provenance import report_node, visible_reports
    from app.storage.datasets import dataset_registry

    rows = []

    def include(owner):
        return not mine or (owner and str(owner) == str(principal.user_id))

    words = q.casefold().split()

    def matches(label, version, date):
        if not words:
            return True
        stamp = _stamp(date)
        if not stamp:
            return False
        local = datetime.fromisoformat(stamp) + timedelta(minutes=utc_offset)
        version_text = f"版本 {str(version).split(':v')[-1]}" if version else ""
        text = f"{label} {version_text} {local:%Y-%m-%d %H:%M}".casefold()
        return all(word in text for word in words)

    def add(node, date):
        if node and (stamp := _stamp(date)):
            rows.append(dict(node.as_dict(), recorded=stamp, bookmark=_bookmark(principal, node.key)))

    if not kind or kind == "document":
        for row in current_documents():
            if (row.get("filename") and row.get("version") and include(row.get("owner_id"))
                    and matches(row["filename"], row["version"], row.get("created_at"))
                    and _visible_document(principal, row)):
                add(_document_row_node(row), row.get("created_at"))
    if not kind or kind == "dataset":
        for dataset, scope in dataset_registry.current_with_scopes():
            date = dataset.updated_at or dataset.created_at
            version = dataset.current_version_id
            if include(dataset.owner_id) and matches(dataset.filename, version, date):
                add(scoped_dataset_node(principal, dataset, version, scope), date)
    if not kind or kind == "report":
        def candidate(report):
            return include(report.owner_id) and matches(report.filename, "", report.created_at)

        for report in visible_reports(principal, candidate=candidate):
            add(report_node(report, principal), report.created_at)
    rows.sort(key=lambda item: (item["recorded"], item["key"]), reverse=True)
    return rows[:limit]


def with_activity(result, principal):
    """Enrich an already approved page. Never substitute a different version's date."""
    from app.documents.catalog import list_document_versions
    from app.storage.artifacts import artifact_registry
    from app.storage.datasets import dataset_registry

    result["focus"]["bookmark"] = _bookmark(principal, result["focus"]["key"])
    for item in result["nodes"]:
        date = None
        if item["kind"] == "document":
            date = next((row.get("created_at") for row in list_document_versions(item["id"])
                         if str(row["version"]) == item["version"]), None)
        elif item["kind"] == "dataset":
            version = dataset_registry.get_version(item["id"], version_id=item["version"])
            date = version.created_at if version else None
        elif item["kind"] == "report":
            report = artifact_registry.get(item["id"])
            date = report.created_at if report else None
        if stamp := _stamp(date):
            item["recorded"] = stamp
    return result
