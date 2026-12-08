-- Specification lines saved on a catalog test.
-- A reviewer can save more than one line and picks one when making a food report.
-- Deactivated lines stay in the table and drop out of the reviewer's list.

CREATE TABLE IF NOT EXISTS test_specifications (
    id                   SERIAL PRIMARY KEY,
    test_key             TEXT        NOT NULL,
    specification_text   TEXT        NOT NULL,
    is_active            BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_specifications_active_text
    ON test_specifications (test_key, lower(trim(specification_text)))
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_specifications_key
    ON test_specifications (test_key, is_active);
