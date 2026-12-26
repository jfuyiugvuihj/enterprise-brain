CREATE TABLE IF NOT EXISTS report_templates (
    id uuid PRIMARY KEY,
    owner_id text NOT NULL,
    username text NOT NULL,
    dataset_id text NOT NULL,
    settings jsonb NOT NULL,
    revision integer NOT NULL DEFAULT 1,
    parts jsonb NOT NULL DEFAULT '{}',
    last_artifact text,
    last_week date,
    weekly boolean NOT NULL DEFAULT false,
    schedule_result text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS report_templates_owner ON report_templates(owner_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS report_templates_weekly ON report_templates(id) WHERE weekly;
