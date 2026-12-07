-- Saved Sample condition phrases for the reception and reviewer dropdowns.
CREATE TABLE IF NOT EXISTS sample_condition_master (
    id              SERIAL PRIMARY KEY,
    condition_text  TEXT        NOT NULL,
    normalized_key  TEXT        NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_sample_condition_master_normalized
    ON sample_condition_master (normalized_key)
    WHERE is_active = TRUE;

INSERT INTO sample_condition_master (condition_text, normalized_key)
SELECT DISTINCT ON (lower(trim(verify_sample_condition)))
       trim(verify_sample_condition),
       lower(trim(verify_sample_condition))
  FROM request_samples
 WHERE coalesce(trim(verify_sample_condition), '') <> ''
   AND NOT EXISTS (
       SELECT 1 FROM sample_condition_master scm
        WHERE scm.normalized_key = lower(trim(request_samples.verify_sample_condition))
          AND scm.is_active = TRUE
   )
 ORDER BY lower(trim(verify_sample_condition)), trim(verify_sample_condition);
