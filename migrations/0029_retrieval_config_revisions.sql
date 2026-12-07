CREATE TABLE retrieval_config_revisions (
    revision BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    value INTEGER NOT NULL CHECK (value BETWEEN 1 AND 1000),
    previous_revision BIGINT NOT NULL CHECK (previous_revision >= 0),
    previous_value BIGINT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('publish', 'rollback')),
    source_revision BIGINT,
    actor TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
