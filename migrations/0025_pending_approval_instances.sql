ALTER TABLE pending_approvals
    ADD COLUMN approval_id TEXT UNIQUE,
    ADD COLUMN claimed_request_id TEXT,
    ADD COLUMN claimed_until TIMESTAMPTZ,
    ADD COLUMN history_message_id BIGINT;
