CREATE TABLE integration_directories (
    source_id text PRIMARY KEY,
    scope text NOT NULL,
    enabled boolean NOT NULL DEFAULT false,
    revision integer NOT NULL DEFAULT 1,
    last_scan timestamptz,
    issue text NOT NULL DEFAULT ''
);
CREATE TABLE integration_directory_files (
    object_id text PRIMARY KEY,
    source_id text NOT NULL REFERENCES integration_directories(source_id),
    filename text NOT NULL UNIQUE,
    basename text NOT NULL,
    inode text NOT NULL,
    digest text NOT NULL DEFAULT '',
    version integer NOT NULL DEFAULT 0,
    state text NOT NULL CHECK (state IN ('ready', 'blocked', 'missing', 'changed')),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX directory_files_source ON integration_directory_files(source_id, basename);
