-- Only endpoint identities and relation IDs are derived from the review ledger.
CREATE TABLE project_graph_document_index_state (
    singleton BOOLEAN PRIMARY KEY CHECK (singleton),
    fingerprint TEXT NOT NULL
);

CREATE TABLE project_graph_document_links (
    relation_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_version INTEGER NOT NULL,
    target_name TEXT NOT NULL,
    target_version INTEGER NOT NULL
);

CREATE INDEX project_graph_document_links_source_idx
    ON project_graph_document_links (source_name, source_version);
CREATE INDEX project_graph_document_links_target_idx
    ON project_graph_document_links (target_name, target_version);

-- The next graph read populates the index from the current review ledger.
CREATE FUNCTION project_graph_reset_document_index()
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('project_graph_document_links'));
    DELETE FROM project_graph_document_links;
    DELETE FROM project_graph_document_index_state;
END;
$$;
