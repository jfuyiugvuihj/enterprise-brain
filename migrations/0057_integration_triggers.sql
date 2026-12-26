CREATE TABLE integration_outbox (
 reference text PRIMARY KEY, job text NOT NULL REFERENCES integration_jobs,
 created_at timestamptz NOT NULL DEFAULT now(), verified_at timestamptz
);
CREATE TABLE integration_triggers (
 source text PRIMARY KEY, workflow text UNIQUE NOT NULL REFERENCES integration_graphs,
 version integer NOT NULL, kind text NOT NULL, enabled boolean NOT NULL DEFAULT true,
 cursor_id bigint NOT NULL DEFAULT 0, due timestamptz NOT NULL DEFAULT now(),
 started_at timestamptz NOT NULL DEFAULT now(), issue text,
 FOREIGN KEY(workflow,version) REFERENCES integration_graph_versions(id,version)
);
