-- Remove legacy custom_formulas.protocol_family (unified food catalog).
ALTER TABLE custom_formulas DROP COLUMN IF EXISTS protocol_family;
