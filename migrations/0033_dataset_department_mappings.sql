CREATE TABLE IF NOT EXISTS dataset_department_mappings (
    dataset_version_id TEXT PRIMARY KEY REFERENCES dataset_versions (dataset_version_id),
    revision INTEGER NOT NULL CHECK (revision > 0),
    mapping JSONB NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS dataset_versions_storage_key_idx ON dataset_versions (storage_key);
