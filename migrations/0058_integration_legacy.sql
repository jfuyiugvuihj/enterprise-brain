CREATE TABLE integration_legacy_bindings (
 binding_id text PRIMARY KEY REFERENCES integration_connections,
 family text NOT NULL, managed boolean NOT NULL DEFAULT false, resource text NOT NULL,
 changed_at timestamptz NOT NULL DEFAULT now()
);
