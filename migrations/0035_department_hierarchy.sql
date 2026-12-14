ALTER TABLE department_directory
    ADD COLUMN IF NOT EXISTS parent_key TEXT REFERENCES department_directory (scope_key),
    ADD CONSTRAINT department_directory_not_own_parent CHECK (parent_key <> scope_key);

CREATE INDEX IF NOT EXISTS department_directory_parent_idx ON department_directory (parent_key);
