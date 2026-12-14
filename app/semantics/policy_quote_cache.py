"""Reuse only a verified, verbatim clause from the currently published source."""
import hashlib
import json
from typing import NamedTuple

from app.agents.task_review import receipt_deadline_clause, receipt_deadline_unit
from app.common import cache
from app.common.logger import logger
from app.common.permissions import ACTION_VIEW
from app.rag.filters import DocumentRetrievalScope, resolve_document_retrieval_scope
from app.semantics.result_cache import result_generation


class QuoteSource(NamedTuple):
    key: str
    filename: str
    version: str
    index_version: str
    scope: DocumentRetrievalScope


def quote_source(question, filename, selection, principal):
    from app.documents.catalog import latest_document_version
    from app.rag import indexing

    selected = selection.get("requested_documents") or []
    unit = receipt_deadline_unit(question, filename)
    if (not unit or len(selected) != 1 or selected[0].get("filename") != filename
            or ACTION_VIEW not in principal.permissions):
        return None
    try:
        row = latest_document_version(filename)
        scope = resolve_document_retrieval_scope(principal)
        if not row or not scope.allows(row) or row.get("parse_status") != "ready":
            return None
        version = str(row.get("version") or "")
        if not version.isdecimal() or version != selected[0].get("version_id"):
            return None
        index = indexing.document_index_id(filename)
        pg_current = indexing.PostgresIndexStore().current_version_ids([index]).get(index)
        versions, current = indexing.read_index_metadata()
        if not pg_current or current.get(index) != pg_current or not any(
            entry.index_version_id == pg_current and entry.index_id == index and entry.status == "published"
            and not entry.retirement and entry.chunk_count == 1
            and entry.source_version_id == indexing.document_resource_version_id(filename, int(version))
            for entry in versions
        ):
            return None
    except Exception as exc:
        logger.info("[PolicyQuoteCache] source validation bypassed: %s", type(exc).__name__)
        return None
    identity = [filename, version, pg_current, unit, row.get("classification"), row.get("department"),
                row.get("visibility"), scope.filters]
    digest = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return QuoteSource(f"shared-policy-quote:v1:{cache.AUTHORIZATION_DATA_REVISION}:{digest}",
                       filename, version, pg_current, scope)


def _eligible(source, evidence):
    return (evidence.get("source_name") == source.filename and evidence.get("version_id") == source.version
            and evidence.get("index_version_id") == source.index_version and evidence.get("permission_checked") is True
            and evidence.get("provenance_status") == "verified" and source.scope.allows(evidence.get("metadata") or {}))


def load_quote(source, question, *, regenerate=False):
    if source is None:
        return None, []
    slot = result_generation(source.key, refresh=regenerate)
    if not slot or regenerate:
        return slot, []
    try:
        raw = cache.get_redis().get(slot)
        if raw:
            evidence = json.loads(raw)
            if (isinstance(evidence, list) and evidence and all(isinstance(row, dict) and _eligible(source, row) for row in evidence)
                    and receipt_deadline_clause(question, source.filename, evidence)):
                return slot, evidence
    except Exception as exc:
        logger.warning("[PolicyQuoteCache] read bypassed: %s", type(exc).__name__)
    return slot, []


def remember_quote(slot, source, question, evidence):
    if not slot or source is None or not evidence or not all(_eligible(source, row) for row in evidence):
        return
    # A truncated excerpt cannot rule out a conflicting clause later in the document.
    if not all(hashlib.sha256(str(row.get("excerpt") or "").encode()).hexdigest() ==
               row["metadata"].get("content_sha256") for row in evidence):
        return
    clause = receipt_deadline_clause(question, source.filename, evidence)
    if not clause:
        return
    rows = []
    for row in evidence:
        if clause in row["excerpt"]:
            metadata = {key: row["metadata"].get(key) for key in ("classification", "department", "visibility", "content_sha256")}
            rows.append({**row, "excerpt": clause, "metadata": metadata})
    try:
        value = json.dumps(rows, ensure_ascii=False, allow_nan=False)
        if rows and len(value.encode()) <= 16384:
            cache.get_redis().setex(slot, cache.answer_cache_ttl_seconds(), value)
    except Exception as exc:
        logger.warning("[PolicyQuoteCache] write bypassed: %s", type(exc).__name__)
