CREATE TABLE integration_jobs (
 id text PRIMARY KEY, workflow text NOT NULL, version integer NOT NULL,
 FOREIGN KEY(workflow,version) REFERENCES integration_graph_versions(id,version),
 business_key text NOT NULL, owner_name text NOT NULL, owner_id text NOT NULL,
 reviewer text, department text NOT NULL, object_no text NOT NULL, kind text NOT NULL,
 state text NOT NULL, step text NOT NULL, revision integer NOT NULL DEFAULT 1,
 attempt integer NOT NULL DEFAULT 0, lease text, lease_until timestamptz, due timestamptz NOT NULL DEFAULT now(),
 payload bytea, review bytea, result bytea, expires_at timestamptz, reason text,
 created_at timestamptz NOT NULL DEFAULT now(), changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX integration_job_pending ON integration_jobs(business_key)
 WHERE state IN ('queued','working','waiting','approved','sending','unknown');
CREATE INDEX integration_job_ready ON integration_jobs(state,due);
CREATE TABLE integration_job_steps (
 id text REFERENCES integration_jobs, seq bigint GENERATED ALWAYS AS IDENTITY,
 step text NOT NULL, state text NOT NULL, actor text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(id,seq)
);
CREATE TABLE integration_job_events (
 event_key text PRIMARY KEY, job text REFERENCES integration_jobs, created_at timestamptz NOT NULL DEFAULT now()
);
