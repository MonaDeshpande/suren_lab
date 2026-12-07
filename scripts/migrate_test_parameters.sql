-- Parameter names locked to a catalog test, the name reception chose
-- for one sample, and notices when the analyst changes that name.

CREATE TABLE IF NOT EXISTS test_parameters (
    id              SERIAL PRIMARY KEY,
    test_key        TEXT        NOT NULL,
    parameter_text  TEXT        NOT NULL,
    is_default      BOOLEAN     NOT NULL DEFAULT FALSE,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_parameters_active_text
    ON test_parameters (test_key, lower(trim(parameter_text)))
    WHERE is_active = TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS idx_test_parameters_one_default
    ON test_parameters (test_key)
    WHERE is_active = TRUE AND is_default = TRUE;

CREATE INDEX IF NOT EXISTS idx_test_parameters_key
    ON test_parameters (test_key, is_active);

CREATE TABLE IF NOT EXISTS request_sample_test_parameters (
    sample_id       INTEGER NOT NULL
                    REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key        TEXT    NOT NULL,
    parameter_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

CREATE TABLE IF NOT EXISTS reception_notifications (
    id           SERIAL PRIMARY KEY,
    sample_id    INTEGER
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT        NOT NULL,
    message      TEXT        NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at      TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_reception_notifications_unread_test
    ON reception_notifications (sample_id, test_key)
    WHERE read_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_reception_notifications_unread
    ON reception_notifications (read_at, created_at DESC);
