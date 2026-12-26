-- Explicitly shared feedback is separate from anonymous document activity counts.
CREATE TABLE IF NOT EXISTS answer_corrections (
    id bigserial PRIMARY KEY,
    reporter text NOT NULL,
    session_id text NOT NULL,
    turn_id text NOT NULL,
    question text NOT NULL,
    original_answer text NOT NULL,
    reason text NOT NULL,
    filename text NOT NULL,
    original_version integer NOT NULL,
    original_stamp text NOT NULL,
    revision integer NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (reporter, session_id, turn_id)
);
CREATE TABLE IF NOT EXISTS answer_publications (
    correction_id bigint NOT NULL REFERENCES answer_corrections(id),
    revision integer NOT NULL,
    reviewer text NOT NULL,
    answer text NOT NULL,
    aliases text[] NOT NULL,
    phrases text[] NOT NULL,
    version integer NOT NULL,
    stamp text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (correction_id, revision)
);
CREATE INDEX IF NOT EXISTS answer_publications_phrases ON answer_publications USING gin(phrases);
