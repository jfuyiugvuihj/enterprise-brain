CREATE TABLE expense_precheck_receipts (
    receipt_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    department TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX expense_precheck_owner_history ON expense_precheck_receipts (owner_id, department, created_at DESC);
