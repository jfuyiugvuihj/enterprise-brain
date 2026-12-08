CREATE TABLE IF NOT EXISTS expense_workflow_rules (
    department TEXT PRIMARY KEY,
    first_approver_id BIGINT NOT NULL,
    first_approver TEXT NOT NULL,
    second_approver_id BIGINT NOT NULL,
    second_approver TEXT NOT NULL,
    threshold NUMERIC(14, 2) NOT NULL CHECK (threshold >= 0),
    revision INTEGER NOT NULL CHECK (revision > 0),
    CHECK (first_approver_id <> second_approver_id)
);

CREATE TABLE IF NOT EXISTS expense_workflow_requests (
    id TEXT PRIMARY KEY,
    applicant_id BIGINT NOT NULL,
    applicant TEXT NOT NULL,
    department TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    expense_type TEXT NOT NULL,
    expense_date DATE NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'withdrawn')),
    current_step INTEGER NOT NULL CHECK (current_step IN (1, 2)),
    rule_revision INTEGER NOT NULL CHECK (rule_revision > 0),
    steps JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (applicant_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS expense_workflow_requests_owner_idx ON expense_workflow_requests (applicant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS expense_workflow_requests_steps_idx ON expense_workflow_requests USING GIN (steps jsonb_path_ops);
