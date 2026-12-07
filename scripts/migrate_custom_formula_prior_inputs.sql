-- Custom formula inputs may take a previously calculated test instead of a typed abbreviation.

ALTER TABLE custom_formula_inputs
    ADD COLUMN IF NOT EXISTS source_test_key TEXT NOT NULL DEFAULT '';
