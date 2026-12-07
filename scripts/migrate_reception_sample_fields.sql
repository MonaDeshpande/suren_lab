-- Reception checklist fields entered per sample.
ALTER TABLE request_samples
    ADD COLUMN IF NOT EXISTS mfg_date DATE,
    ADD COLUMN IF NOT EXISTS best_before DATE,
    ADD COLUMN IF NOT EXISTS sampling_date DATE,
    ADD COLUMN IF NOT EXISTS sampling_location TEXT,
    ADD COLUMN IF NOT EXISTS sampling_method TEXT,
    ADD COLUMN IF NOT EXISTS sample_drawn_by TEXT;
