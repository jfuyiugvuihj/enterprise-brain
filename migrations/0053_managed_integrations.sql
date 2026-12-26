CREATE TABLE integration_packages (
    code text PRIMARY KEY, version text NOT NULL, enabled boolean NOT NULL,
    revision integer NOT NULL, actor text NOT NULL, changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integration_flows (
    id text NOT NULL, version integer NOT NULL, app_id text NOT NULL,
    kind text NOT NULL, source text NOT NULL, department text NOT NULL,
    config jsonb NOT NULL, enabled boolean NOT NULL, actor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(id,version),
    UNIQUE (app_id,kind,source,version)
);
CREATE INDEX integration_flow_lookup ON integration_flows(app_id,kind,source,version DESC);
CREATE TABLE integration_trials (
    id text PRIMARY KEY, actor text NOT NULL, config jsonb NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '15 minutes'
);
CREATE TABLE integration_ticket_runs (
    source text NOT NULL, ticket_id bigint NOT NULL, article_id bigint NOT NULL,
    flow_id text NOT NULL, version integer NOT NULL, state text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(source,ticket_id,article_id)
);
