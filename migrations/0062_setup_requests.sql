CREATE TABLE http_setup_requests (
  id text PRIMARY KEY,
  plan text NOT NULL REFERENCES http_plans(id),
  revision integer NOT NULL,
  department text NOT NULL,
  requester text NOT NULL,
  missing text NOT NULL CHECK (missing IN ('connection','mapping','account')),
  state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','cancelled','resolved','returned')),
  handled_by text,
  target_id text REFERENCES http_targets(id),
  changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX http_setup_once ON http_setup_requests(plan, revision, department, missing)
WHERE state='pending';
CREATE INDEX http_setup_recent ON http_setup_requests(department, changed_at DESC);
CREATE INDEX http_reviews_page ON http_reviews(changed_at DESC,id DESC);
