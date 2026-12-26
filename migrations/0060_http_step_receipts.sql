CREATE TABLE http_reviews (
 id text PRIMARY KEY, plan text NOT NULL, revision integer NOT NULL, requester text NOT NULL,
 payload bytea NOT NULL, fingerprint text NOT NULL, state text NOT NULL, reason text, reviewer text,
 created_at timestamptz NOT NULL DEFAULT now(), changed_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(plan,revision) REFERENCES http_versions(plan,revision)
);
CREATE INDEX http_review_recent ON http_reviews(changed_at DESC);
CREATE TABLE http_step_receipts (
 business_key text PRIMARY KEY, review text NOT NULL REFERENCES http_reviews,
 node text NOT NULL, state text NOT NULL, fingerprint text NOT NULL,
 result bytea, changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE http_events (
 plan text REFERENCES http_plans, event_key text NOT NULL, digest text NOT NULL,
 review text NOT NULL REFERENCES http_reviews, PRIMARY KEY(plan,event_key)
);
