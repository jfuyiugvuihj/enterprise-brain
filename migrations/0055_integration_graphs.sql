CREATE TABLE integration_odoo_pairs (
 id text PRIMARY KEY, options jsonb NOT NULL, issuer text NOT NULL,
 digest text UNIQUE, expires_at timestamptz NOT NULL, handshake_at timestamptz,
 revoked boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integration_graphs (
 id text PRIMARY KEY, draft_revision integer NOT NULL DEFAULT 1,
 graph jsonb NOT NULL, layout jsonb NOT NULL, actor text NOT NULL, active integer,
 changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integration_graph_versions (
 id text REFERENCES integration_graphs, version integer NOT NULL, graph jsonb NOT NULL,
 dependencies jsonb NOT NULL, actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(id,version)
);
CREATE TABLE integration_graph_trials (
 trial_id text PRIMARY KEY, id text REFERENCES integration_graphs, revision integer NOT NULL,
 actor text NOT NULL, dependencies jsonb NOT NULL, expires_at timestamptz NOT NULL
);
