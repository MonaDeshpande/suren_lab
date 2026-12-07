-- Formula versions (multiple active per base test) and non-math formula kinds.

ALTER TABLE custom_formulas
    ADD COLUMN IF NOT EXISTS formula_kind TEXT NOT NULL DEFAULT 'expression'
        CHECK (formula_kind IN ('expression', 'single_value', 'status'));

ALTER TABLE custom_formulas
    ADD COLUMN IF NOT EXISTS version_label TEXT NOT NULL DEFAULT 'Default';

ALTER TABLE custom_formulas
    ADD COLUMN IF NOT EXISTS base_test_key TEXT;

UPDATE custom_formulas
   SET base_test_key = test_key
 WHERE base_test_key IS NULL OR trim(base_test_key) = '';

ALTER TABLE custom_formulas
    ALTER COLUMN base_test_key SET NOT NULL;

DROP INDEX IF EXISTS idx_custom_formulas_test_key_active;

CREATE UNIQUE INDEX IF NOT EXISTS idx_custom_formulas_base_version_active
    ON custom_formulas (base_test_key, lower(trim(version_label)))
    WHERE is_active = TRUE AND is_validated = TRUE;

ALTER TABLE sample_test_results
    ADD COLUMN IF NOT EXISTS formula_id INTEGER
        REFERENCES custom_formulas(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_sample_test_results_formula
    ON sample_test_results (formula_id);
