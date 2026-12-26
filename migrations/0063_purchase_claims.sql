CREATE TABLE http_purchase_claims (
    source_key text PRIMARY KEY,
    business_key text NOT NULL REFERENCES http_step_receipts(business_key)
);
CREATE INDEX http_purchase_receipt ON http_purchase_claims(business_key);
