CREATE TABLE IF NOT EXISTS expense_attachments (
    id TEXT PRIMARY KEY,
    owner_id BIGINT NOT NULL,
    request_id TEXT REFERENCES expense_workflow_requests(id),
    position SMALLINT,
    filename TEXT NOT NULL,
    mime TEXT NOT NULL CHECK (mime IN ('image/jpeg','image/png','application/pdf')),
    content BYTEA NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 10485760),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK ((request_id IS NULL AND position IS NULL)
        OR (request_id IS NOT NULL AND position IS NOT NULL AND position BETWEEN 1 AND 5)),
    UNIQUE (request_id, position)
);
CREATE INDEX IF NOT EXISTS expense_attachments_drafts_idx
    ON expense_attachments (owner_id, created_at) WHERE request_id IS NULL;
