-- Custom formulas are scoped by sample category only (not package_type / CTR parameters).
UPDATE custom_formulas SET package_type = NULL WHERE package_type IS NOT NULL;
