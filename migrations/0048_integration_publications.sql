CREATE TABLE integration_publications (
    id text PRIMARY KEY,
    app_id text NOT NULL,
    title text NOT NULL,
    department text NOT NULL,
    channel text NOT NULL CHECK(channel IN ('employee','service')),
    documents jsonb NOT NULL,
    enabled boolean NOT NULL DEFAULT false,
    revision integer NOT NULL DEFAULT 1,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integration_personal_tokens (
    digest text PRIMARY KEY,
    publication_id text NOT NULL REFERENCES integration_publications(id),
    revision integer NOT NULL,
    username text NOT NULL,
    user_id text NOT NULL,
    auth_version integer NOT NULL,
    expires_at timestamptz NOT NULL,
    UNIQUE(publication_id,user_id)
);
CREATE TABLE integration_invocations (
    id text PRIMARY KEY,
    publication_id text NOT NULL REFERENCES integration_publications(id),
    outcome text NOT NULL,
    actor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX integration_invocations_recent ON integration_invocations (created_at DESC);
