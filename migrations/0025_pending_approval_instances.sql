ALTER TABLE pending_approvals
    ADD COLUMN approval_id TEXT UNIQUE,
    ADD COLUMN claimed_request_id TEXT;
