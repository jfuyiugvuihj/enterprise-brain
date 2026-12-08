CREATE TABLE IF NOT EXISTS job_roles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('staff', 'manager', 'admin', 'auditor'))
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS job_role_id TEXT REFERENCES job_roles (id);
