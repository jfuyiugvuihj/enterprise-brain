CREATE TABLE http_targets (
 id text PRIMARY KEY, name text NOT NULL, department text NOT NULL, app_id text NOT NULL,
 config jsonb NOT NULL, credential bytea NOT NULL, owner_id text NOT NULL,
 revision integer NOT NULL DEFAULT 1, state text NOT NULL DEFAULT 'pending',
 approved_by text, tested_at timestamptz, expires_at timestamptz,
 changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE http_plans (
 id text PRIMARY KEY, draft jsonb NOT NULL, revision integer NOT NULL DEFAULT 1,
 owner_id text NOT NULL, active integer, trial jsonb, next_run timestamptz,
 changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE http_versions (
 plan text REFERENCES http_plans, revision integer NOT NULL, definition jsonb NOT NULL,
 author text NOT NULL, created_at timestamptz DEFAULT now(), PRIMARY KEY(plan,revision)
);
