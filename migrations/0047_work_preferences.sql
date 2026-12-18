CREATE TABLE IF NOT EXISTS work_preferences (
    owner_id text PRIMARY KEY,
    revision uuid NOT NULL,
    enabled boolean NOT NULL,
    scope jsonb NOT NULL,
    analysis text NOT NULL,
    project text NOT NULL,
    report text NOT NULL
);
