-- Store the standard sample parameter names with any custom word.
INSERT INTO parameter_master (parameter_text, normalized_key)
SELECT v.parameter_text, lower(v.parameter_text)
  FROM (
        VALUES
            ('FSSAI'),
            ('Basic Nutrition'),
            ('Detailed Nutrition')
       ) AS v(parameter_text)
 WHERE NOT EXISTS (
       SELECT 1
         FROM parameter_master pm
        WHERE pm.normalized_key = lower(v.parameter_text)
          AND pm.is_active = TRUE
 );
