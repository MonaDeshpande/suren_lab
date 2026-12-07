-- Allow the same sample code on more than one active sample row.

ALTER TABLE request_samples DROP CONSTRAINT IF EXISTS request_samples_sample_code_key;

DROP INDEX IF EXISTS idx_request_samples_code_active;
