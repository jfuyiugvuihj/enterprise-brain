CREATE TABLE IF NOT EXISTS department_directory (
    scope_key TEXT PRIMARY KEY,
    display_name TEXT NOT NULL CHECK (length(display_name) > 0),
    name_token TEXT UNIQUE
);

-- Keep historical department choices even after their last account transfers.
-- Historical keys can have labels that normalize to the same value.
INSERT INTO department_directory (scope_key, display_name)
SELECT key, key FROM (
    SELECT btrim(department, E' \t\n\r') AS key FROM users
    UNION
    SELECT btrim(department, E' \t\n\r') AS key FROM documents
) AS legacy
WHERE key <> ''
ON CONFLICT (scope_key) DO NOTHING;
