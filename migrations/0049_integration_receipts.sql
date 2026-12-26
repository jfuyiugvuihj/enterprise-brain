-- A connection's latest revision is authoritative. Restoring an old mapping
-- appends a new revision so existing receipts always reference the original.
CREATE TABLE IF NOT EXISTS integration_expense_mappings (
    app_id text NOT NULL,
    connection_id text NOT NULL,
    version bigint NOT NULL CHECK (version > 0),
    department text NOT NULL CHECK (department <> ''),
    mapping jsonb NOT NULL,
    enabled boolean NOT NULL,
    actor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (app_id, connection_id, version)
);

CREATE TABLE IF NOT EXISTS integration_expense_receipts (
    id text PRIMARY KEY,
    app_id text NOT NULL,
    connection_id text NOT NULL,
    mapping_version bigint NOT NULL,
    department text NOT NULL,
    clearance integer NOT NULL,
    event_id text NOT NULL,
    source_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    content_digest text NOT NULL,
    status text NOT NULL CHECK (status IN
        ('received','prechecked','written','unknown','manual_review','superseded')),
    attempt bigint NOT NULL DEFAULT 0,
    result jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (app_id, connection_id, mapping_version)
        REFERENCES integration_expense_mappings (app_id, connection_id, version),
    UNIQUE (app_id, connection_id, event_id),
    UNIQUE (app_id, connection_id, source_id, revision)
);
