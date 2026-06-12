-- Analyzes filter and join columns used across recent queries against a table
-- to recommend partition keys and clustering columns.
--
-- Approach: parse `referenced_tables` and look at column usage in WHERE/JOIN
-- clauses via job statistics. This simplified version surfaces candidate
-- columns based on naming conventions and frequency of use in predicates.

WITH query_columns AS (
  SELECT
    referenced_table.dataset_id,
    referenced_table.table_id,
    query,
    creation_time
  FROM
    `region-us`.INFORMATION_SCHEMA.JOBS_BY_PROJECT,
    UNNEST(referenced_tables) AS referenced_table
  WHERE
    job_type = 'QUERY'
    AND state = 'DONE'
    AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
),

candidate_columns AS (
  SELECT
    dataset_id,
    table_id,
    REGEXP_EXTRACT_ALL(
      LOWER(query),
      r'where[\s\S]*?\b([a-z_]*(?:date|timestamp|created|updated|id)[a-z_]*)\b\s*[=<>]'
    ) AS columns_used
  FROM query_columns
),

flattened AS (
  SELECT
    dataset_id,
    table_id,
    column_name
  FROM candidate_columns,
  UNNEST(columns_used) AS column_name
)

SELECT
  dataset_id,
  table_id,
  column_name,
  COUNT(*) AS usage_count,
  CASE
    WHEN REGEXP_CONTAINS(column_name, r'date|timestamp') THEN 'PARTITION candidate'
    WHEN REGEXP_CONTAINS(column_name, r'id$') THEN 'CLUSTERING candidate'
    ELSE 'review'
  END AS recommendation
FROM flattened
GROUP BY 1, 2, 3
HAVING usage_count >= 5
ORDER BY usage_count DESC;
