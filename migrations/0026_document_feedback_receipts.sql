CREATE TABLE document_feedback_receipts (
    receipt_key BYTEA PRIMARY KEY,
    signal TEXT NOT NULL CHECK (signal IN ('accepted', 'rejected'))
);
