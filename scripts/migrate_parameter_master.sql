-- Reusable parameter names typed at Reception (not the built-in labels).
CREATE TABLE IF NOT EXISTS parameter_master (
    id              SERIAL PRIMARY KEY,
    parameter_text  TEXT        NOT NULL,
    normalized_key  TEXT        NOT NULL,
    is_active       BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_parameter_master_normalized
    ON parameter_master (normalized_key)
    WHERE is_active = TRUE;

INSERT INTO parameter_master (parameter_text, normalized_key)
SELECT DISTINCT ON (lower(trim(parameter_label)))
       trim(parameter_label),
       lower(trim(parameter_label))
  FROM water_sample_parameters
 WHERE coalesce(trim(parameter_label), '') <> ''
   AND lower(trim(parameter_label)) NOT IN (
        'fssai', 'basic nutrition', 'detailed nutrition', 'potability', 'other'
   )
   AND NOT EXISTS (
       SELECT 1 FROM parameter_master pm
        WHERE pm.normalized_key = lower(trim(water_sample_parameters.parameter_label))
          AND pm.is_active = TRUE
   )
 ORDER BY lower(trim(parameter_label)), trim(parameter_label);

INSERT INTO parameter_master (parameter_text, normalized_key)
SELECT DISTINCT ON (lower(trim(parameters)))
       trim(parameters),
       lower(trim(parameters))
  FROM request_samples
 WHERE coalesce(trim(parameters), '') <> ''
   AND lower(trim(parameters)) NOT IN (
        'fssai', 'basic nutrition', 'detailed nutrition', 'potability', 'other'
   )
   AND NOT EXISTS (
       SELECT 1 FROM parameter_master pm
        WHERE pm.normalized_key = lower(trim(request_samples.parameters))
          AND pm.is_active = TRUE
   )
 ORDER BY lower(trim(parameters)), trim(parameters);
