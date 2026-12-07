-- Unify food catalog test keys (remove bn_* and protocol_family).
-- Run once on dev DB after deploying application code.

BEGIN;

-- custom_formulas.test_key renames
UPDATE custom_formulas SET test_key = 'moisture' WHERE test_key = 'bn_moisture';
UPDATE custom_formulas SET test_key = 'total_ash_wet' WHERE test_key = 'bn_total_ash';
UPDATE custom_formulas SET test_key = 'total_fat' WHERE test_key = 'bn_total_fat';
UPDATE custom_formulas SET test_key = 'protein' WHERE test_key = 'bn_protein';
UPDATE custom_formulas SET test_key = 'carbohydrate' WHERE test_key = 'bn_carbohydrate';
UPDATE custom_formulas SET test_key = 'calories' WHERE test_key = 'bn_calories';
UPDATE custom_formulas SET test_key = 'acid_insoluble_ash' WHERE test_key = 'bn_ash_insoluble_hcl';
UPDATE custom_formulas SET test_key = 'crude_fibre' WHERE test_key = 'bn_crude_fibre';
UPDATE custom_formulas SET test_key = 'added_sugar' WHERE test_key = 'bn_added_sugar';
UPDATE custom_formulas SET test_key = 'total_sugar' WHERE test_key = 'bn_total_sugar';

-- protocol / analyst results
UPDATE sample_test_results SET test_key = 'moisture' WHERE test_key = 'bn_moisture';
UPDATE sample_test_results SET test_key = 'total_ash_wet' WHERE test_key = 'bn_total_ash';
UPDATE sample_test_results SET test_key = 'total_fat' WHERE test_key = 'bn_total_fat';
UPDATE sample_test_results SET test_key = 'protein' WHERE test_key = 'bn_protein';
UPDATE sample_test_results SET test_key = 'carbohydrate' WHERE test_key = 'bn_carbohydrate';
UPDATE sample_test_results SET test_key = 'calories' WHERE test_key = 'bn_calories';
UPDATE sample_test_results SET test_key = 'acid_insoluble_ash' WHERE test_key = 'bn_ash_insoluble_hcl';
UPDATE sample_test_results SET test_key = 'crude_fibre' WHERE test_key = 'bn_crude_fibre';
UPDATE sample_test_results SET test_key = 'added_sugar' WHERE test_key = 'bn_added_sugar';
UPDATE sample_test_results SET test_key = 'total_sugar' WHERE test_key = 'bn_total_sugar';

-- test package membership
UPDATE sample_test_package_tests SET test_key = 'moisture' WHERE test_key = 'bn_moisture';
UPDATE sample_test_package_tests SET test_key = 'total_ash_wet' WHERE test_key = 'bn_total_ash';
UPDATE sample_test_package_tests SET test_key = 'total_fat' WHERE test_key = 'bn_total_fat';
UPDATE sample_test_package_tests SET test_key = 'protein' WHERE test_key = 'bn_protein';
UPDATE sample_test_package_tests SET test_key = 'carbohydrate' WHERE test_key = 'bn_carbohydrate';
UPDATE sample_test_package_tests SET test_key = 'calories' WHERE test_key = 'bn_calories';
UPDATE sample_test_package_tests SET test_key = 'acid_insoluble_ash' WHERE test_key = 'bn_ash_insoluble_hcl';
UPDATE sample_test_package_tests SET test_key = 'crude_fibre' WHERE test_key = 'bn_crude_fibre';
UPDATE sample_test_package_tests SET test_key = 'added_sugar' WHERE test_key = 'bn_added_sugar';
UPDATE sample_test_package_tests SET test_key = 'total_sugar' WHERE test_key = 'bn_total_sugar';

-- catalog_test_specs if present
UPDATE catalog_test_specs SET test_key = 'moisture' WHERE test_key = 'bn_moisture';
UPDATE catalog_test_specs SET test_key = 'total_ash_wet' WHERE test_key = 'bn_total_ash';
UPDATE catalog_test_specs SET test_key = 'total_fat' WHERE test_key = 'bn_total_fat';
UPDATE catalog_test_specs SET test_key = 'protein' WHERE test_key = 'bn_protein';
UPDATE catalog_test_specs SET test_key = 'carbohydrate' WHERE test_key = 'bn_carbohydrate';
UPDATE catalog_test_specs SET test_key = 'calories' WHERE test_key = 'bn_calories';
UPDATE catalog_test_specs SET test_key = 'acid_insoluble_ash' WHERE test_key = 'bn_ash_insoluble_hcl';
UPDATE catalog_test_specs SET test_key = 'crude_fibre' WHERE test_key = 'bn_crude_fibre';
UPDATE catalog_test_specs SET test_key = 'added_sugar' WHERE test_key = 'bn_added_sugar';
UPDATE catalog_test_specs SET test_key = 'total_sugar' WHERE test_key = 'bn_total_sugar';

-- Drop duplicate moisture rows after merge (same sample_id + test_key)
DELETE FROM sample_test_results a
    USING sample_test_results b
WHERE a.id > b.id
  AND a.sample_id = b.sample_id
  AND a.test_key = b.test_key
  AND a.test_key = 'moisture';

ALTER TABLE custom_formulas DROP COLUMN IF EXISTS protocol_family;

-- JSON test lists on samples (simple string replace for legacy keys)
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_moisture', 'moisture') WHERE tests_json LIKE '%bn_moisture%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_total_ash', 'total_ash_wet') WHERE tests_json LIKE '%bn_total_ash%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_total_fat', 'total_fat') WHERE tests_json LIKE '%bn_total_fat%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_protein', 'protein') WHERE tests_json LIKE '%bn_protein%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_carbohydrate', 'carbohydrate') WHERE tests_json LIKE '%bn_carbohydrate%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_calories', 'calories') WHERE tests_json LIKE '%bn_calories%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_ash_insoluble_hcl', 'acid_insoluble_ash') WHERE tests_json LIKE '%bn_ash_insoluble_hcl%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_crude_fibre', 'crude_fibre') WHERE tests_json LIKE '%bn_crude_fibre%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_added_sugar', 'added_sugar') WHERE tests_json LIKE '%bn_added_sugar%';
UPDATE request_samples SET tests_json = replace(tests_json, 'bn_total_sugar', 'total_sugar') WHERE tests_json LIKE '%bn_total_sugar%';

COMMIT;
