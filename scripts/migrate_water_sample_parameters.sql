-- Water sample parameter (Potability, or a typed Other value).
-- Safe to re-run.

CREATE TABLE IF NOT EXISTS water_sample_parameters (
    id               SERIAL PRIMARY KEY,
    sample_id        INTEGER     NOT NULL UNIQUE
                     REFERENCES request_samples(id) ON DELETE CASCADE,
    parameter_label  TEXT        NOT NULL,
    is_other         BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_water_sample_parameters_label
    ON water_sample_parameters (parameter_label);
