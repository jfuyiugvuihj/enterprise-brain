CREATE TABLE integration_connections (
  binding_id text PRIMARY KEY, revision integer NOT NULL DEFAULT 0,
  active_revision integer, tested_at timestamptz, last_success timestamptz,
  changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integration_connection_versions (
  binding_id text REFERENCES integration_connections, revision integer NOT NULL,
  config jsonb NOT NULL, encrypted bytea NOT NULL, actor text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(binding_id,revision)
);
CREATE TABLE integration_connection_tests (
  test_id text PRIMARY KEY, binding_id text NOT NULL, revision integer NOT NULL,
  actor text NOT NULL, resources jsonb NOT NULL, expires_at timestamptz NOT NULL DEFAULT now()+interval '15 min',
  FOREIGN KEY(binding_id,revision) REFERENCES integration_connection_versions
);
CREATE TABLE integration_connection_grants (
  binding_id text PRIMARY KEY, revision integer NOT NULL, resource jsonb NOT NULL,
  FOREIGN KEY(binding_id,revision) REFERENCES integration_connection_versions
);
