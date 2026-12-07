-- Unsaved New sample registration form, one row per user.
-- Safe to re-run.

CREATE TABLE IF NOT EXISTS reception_intake_drafts (
    user_id     INTEGER     PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    draft_json  JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
