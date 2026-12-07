-- Reviewer final-report draft fields (persist across browser sessions).

CREATE TABLE IF NOT EXISTS reviewer_report_drafts (
    sample_code   TEXT        PRIMARY KEY,
    draft_json    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reviewer_report_drafts_updated
    ON reviewer_report_drafts (updated_at);
