-- Word observation block uploaded for a custom formula version or an inbuilt test.
-- The file is layout only. Protocol generation fills {{placeholders}}.

CREATE TABLE IF NOT EXISTS formula_layouts (
    id          SERIAL PRIMARY KEY,
    formula_id  INTEGER UNIQUE
                REFERENCES custom_formulas(id) ON DELETE CASCADE,
    test_key    TEXT,
    filename    TEXT        NOT NULL DEFAULT '',
    docx        BYTEA       NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT formula_layouts_target_check CHECK (
        (formula_id IS NOT NULL AND test_key IS NULL)
        OR (formula_id IS NULL AND test_key IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_formula_layouts_inbuilt_test
    ON formula_layouts (test_key)
    WHERE formula_id IS NULL;
