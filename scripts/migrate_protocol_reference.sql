-- Word file whose layout is kept when the generated protocol preview is not acceptable.
ALTER TABLE sample_protocols
    ADD COLUMN IF NOT EXISTS reference_filename TEXT,
    ADD COLUMN IF NOT EXISTS reference_docx BYTEA;
