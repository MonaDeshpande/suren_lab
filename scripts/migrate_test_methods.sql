-- Per-test method library, the method reception chose on a sample,
-- named tests that are not customized yet, and in-app admin notices.

CREATE TABLE IF NOT EXISTS test_methods (
    id           SERIAL PRIMARY KEY,
    test_key     TEXT        NOT NULL,
    method_text  TEXT        NOT NULL,
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_methods_active_text
    ON test_methods (test_key, lower(trim(method_text)))
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_methods_key
    ON test_methods (test_key, is_active);

CREATE TABLE IF NOT EXISTS request_sample_test_methods (
    sample_id    INTEGER NOT NULL
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT    NOT NULL,
    method_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

CREATE TABLE IF NOT EXISTS sample_pending_tests (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER NOT NULL
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    test_name        TEXT    NOT NULL,
    method_text      TEXT    NOT NULL DEFAULT '',
    status           TEXT    NOT NULL DEFAULT 'pending_customization'
                     CHECK (status IN ('pending_customization', 'customized')),
    linked_test_key  TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sample_pending_tests_sample
    ON sample_pending_tests (sample_id, status);

CREATE TABLE IF NOT EXISTS admin_notifications (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    pending_test_id  INTEGER
                     REFERENCES sample_pending_tests(id) ON DELETE CASCADE,
    message          TEXT        NOT NULL,
    source           TEXT        NOT NULL
                     CHECK (source IN ('ctr', 'analyst')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at          TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_notifications_pending_source
    ON admin_notifications (pending_test_id, source);

CREATE INDEX IF NOT EXISTS idx_admin_notifications_unread
    ON admin_notifications (read_at, created_at DESC);
