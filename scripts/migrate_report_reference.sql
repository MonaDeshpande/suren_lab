-- Word file whose layout is kept when the generated final report is not acceptable.
ALTER TABLE sample_protocols
    ADD COLUMN IF NOT EXISTS report_reference_filename TEXT,
    ADD COLUMN IF NOT EXISTS report_reference_docx BYTEA;
