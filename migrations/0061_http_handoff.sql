ALTER TABLE http_plans ADD COLUMN upstream text;
CREATE UNIQUE INDEX http_upstream_owner ON http_plans(upstream) WHERE active IS NOT NULL;
CREATE TABLE http_offsets(
 plan text REFERENCES http_plans, source text NOT NULL,
 checkpoint bytea NOT NULL, changed_at timestamptz DEFAULT now(),
 PRIMARY KEY(plan,source)
);
ALTER TABLE http_reviews ADD COLUMN resume_data bytea;
ALTER TABLE http_reviews ADD COLUMN lease_until timestamptz;
ALTER TABLE http_step_receipts ADD COLUMN attempts integer NOT NULL DEFAULT 1;
CREATE INDEX http_job_completion ON integration_jobs(workflow,version,changed_at) WHERE state='done';
