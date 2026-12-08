-- Optional remark reception typed for one sample and one test.
-- Stored on the sample, not on the product.

CREATE TABLE IF NOT EXISTS request_sample_test_remarks (
    sample_id    INTEGER NOT NULL
                 REFERENCES request_samples(id) ON DELETE CASCADE,
    test_key     TEXT    NOT NULL,
    remark_text  TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (sample_id, test_key)
);

ALTER TABLE sample_pending_tests
    ADD COLUMN IF NOT EXISTS remark_text TEXT NOT NULL DEFAULT '';
