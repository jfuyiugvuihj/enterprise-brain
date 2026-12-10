"""Live data and evidence checks for a shared indicator."""
from app.common.permissions import ACTION_ANALYZE, ACTION_VIEW
from app.common.policy import authorization_decision


def document_evidence_allowed(principal, reference: str) -> bool:
    from app.api.v1.chat import (
        _document_authorization_decision,
        _latest_document_version,
        list_document_versions,
    )

    filename, separator, version = str(reference or "").rpartition("#version=")
    if not principal or not filename or not separator or not version:
        return False
    current = _latest_document_version(filename)
    if not current or current.get("status") == "deleted":
        return False
    if not _document_authorization_decision(principal, filename, current, ACTION_VIEW).allowed:
        return False
    if str(current.get("version")) == version:
        return True
    historical = next((row for row in list_document_versions(filename)
                       if str(row.get("version")) == version and row.get("status") != "deleted"), None)
    return historical is not None and _document_authorization_decision(
        principal, filename, historical, ACTION_VIEW,
    ).allowed


def shared_definition_allowed(definition, principal, dataset=None) -> bool:
    if not principal or not definition.verified_against_documents or len(definition.source_scope) != 1:
        return False
    dataset_id = definition.source_scope[0]
    if dataset is None:
        from app.storage.datasets import dataset_registry

        dataset = dataset_registry.get(dataset_id)
    if dataset is None or dataset.dataset_id != dataset_id or dataset.status != "active":
        return False
    return authorization_decision(
        principal, dataset.resource_scope, action=ACTION_ANALYZE, require_resource_scope=True,
    ).allowed and document_evidence_allowed(principal, definition.verified_document)
