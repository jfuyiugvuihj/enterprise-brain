"""Reconcile document links from the latest durable review snapshot."""

from hashlib import sha256
import json

from psycopg import Error
from psycopg.rows import tuple_row

from app.common.logger import logger
from app.storage.persistence import PostgresPersistenceAdapter


def document_index_candidates(records, documents):
    """Filter candidate IDs in PostgreSQL. Authorization stays with the review ledger."""
    from app.storage.artifacts import artifact_registry

    persistence = artifact_registry.persistence
    if not isinstance(persistence, PostgresPersistenceAdapter):
        return None
    links = sorted((row.relation_id, row.source_entity, row.source_document_version,
                    row.target, row.target_document_version) for row in records)
    fingerprint = sha256(json.dumps(links, ensure_ascii=False).encode("utf-8")).hexdigest()
    try:
        with persistence.connection_factory() as connection, connection.cursor(row_factory=tuple_row) as cursor:
            # Serialize replacement; a reader only uses the verified snapshot it supplied.
            state = cursor.execute(
                "SELECT fingerprint FROM project_graph_document_index_state WHERE singleton"
            ).fetchone()
            if state != (fingerprint,):
                if not cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(hashtext('project_graph_document_links'))"
                ).fetchone()[0]:
                    return None
                cursor.execute("DELETE FROM project_graph_document_links")
                cursor.executemany("""
                    INSERT INTO project_graph_document_links
                    (relation_id, source_name, source_version, target_name, target_version)
                    VALUES (%s,%s,%s,%s,%s)
                """, links)
                cursor.execute("""
                    INSERT INTO project_graph_document_index_state (singleton, fingerprint) VALUES (TRUE, %s)
                    ON CONFLICT (singleton) DO UPDATE SET fingerprint = EXCLUDED.fingerprint
                """, (fingerprint,))
            if documents is None:
                return None
            names, versions = zip(*documents) if documents else ([], [])
            matches = cursor.execute("""
                WITH wanted AS (SELECT * FROM unnest(%s::text[], %s::integer[]) AS v(name, version))
                SELECT ARRAY(
                    SELECT relation_id FROM project_graph_document_links JOIN wanted
                        ON (source_name, source_version) = (wanted.name, wanted.version)
                    UNION
                    SELECT relation_id FROM project_graph_document_links JOIN wanted
                        ON (target_name, target_version) = (wanted.name, wanted.version)
                )
                FROM project_graph_document_index_state WHERE singleton AND fingerprint = %s
            """, (list(names), list(versions), fingerprint)).fetchone()
            return set(matches[0]) if matches is not None else None
    except Error as error:
        logger.debug("Document graph index unavailable: %s", type(error).__name__)
        return None
