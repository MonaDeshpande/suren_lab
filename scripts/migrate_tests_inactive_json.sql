-- Soft-removed tests on a sample (reception); keys stay in tests_json for audit.
ALTER TABLE request_samples
    ADD COLUMN IF NOT EXISTS tests_inactive_json TEXT NOT NULL DEFAULT '[]';
