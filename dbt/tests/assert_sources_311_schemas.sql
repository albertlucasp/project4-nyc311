WITH baseline AS (
  SELECT column_name, data_type, is_nullable, ordinal_position
  FROM INFORMATION_SCHEMA.COLUMNS
  WHERE table_name = 'nyc311_baseline'
),
nightly AS (
  SELECT column_name, data_type, is_nullable, ordinal_position
  FROM INFORMATION_SCHEMA.COLUMNS
  WHERE table_name = 'nyc311_nightly'
)
SELECT
  COALESCE(baseline.column_name, nightly.column_name) AS column_name,
  baseline.data_type AS type_baseline, nightly.data_type AS type_nightly,
  baseline.ordinal_position AS pos_baseline, nightly.ordinal_position AS pos_nightly,
  CASE
    WHEN baseline.column_name IS NULL THEN 'only in nightly'
    WHEN nightly.column_name IS NULL THEN 'only in baseline'
    WHEN baseline.data_type != nightly.data_type THEN 'type differs'
    WHEN baseline.is_nullable != nightly.is_nullable THEN 'nullability differs'
    WHEN baseline.ordinal_position != nightly.ordinal_position THEN 'order differs'
  END AS issue
FROM baseline
FULL OUTER JOIN nightly ON LOWER(baseline.column_name) = LOWER(nightly.column_name)
WHERE baseline.column_name IS NULL OR nightly.column_name IS NULL
   OR baseline.data_type != nightly.data_type
   OR baseline.is_nullable != nightly.is_nullable
   OR baseline.ordinal_position != nightly.ordinal_position