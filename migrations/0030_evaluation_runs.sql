CREATE TABLE evaluation_runs (
    run_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    retry_of TEXT REFERENCES evaluation_runs(run_id),
    queue_request_id TEXT UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    conditions JSONB NOT NULL,
    rows JSONB NOT NULL DEFAULT '{}'::jsonb,
    report JSONB,
    error TEXT,
    worker_token TEXT,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX evaluation_runs_one_active ON evaluation_runs ((1))
    WHERE status IN ('queued', 'running');

CREATE INDEX evaluation_runs_owner_history ON evaluation_runs (owner_id, created_at DESC);
