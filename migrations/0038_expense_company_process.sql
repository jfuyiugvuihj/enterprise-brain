CREATE TABLE IF NOT EXISTS expense_workflow_process (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    mode TEXT NOT NULL CHECK (mode IN ('department', 'central')),
    approver TEXT NOT NULL,
    approver_id BIGINT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0)
);

CREATE TABLE IF NOT EXISTS expense_workflow_department_reviewers (
    department TEXT PRIMARY KEY,
    approver TEXT NOT NULL,
    approver_id BIGINT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0)
);
