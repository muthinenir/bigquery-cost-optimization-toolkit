-- Tables with no read activity in the last 90 days
-- Used to generate storage tiering recommendations

SELECT
  table_schema AS dataset_id,
  table_name,
  ROUND(SUM(size_bytes) / POW(1024, 3), 2) AS size_gb,
  MAX(t.last_modified_time) AS last_modified
FROM
  `region-us`.INFORMATION_SCHEMA.TABLE_STORAGE t
LEFT JOIN (
  SELECT
    referenced_table.dataset_id,
    referenced_table.table_id,
    MAX(creation_time) AS last_queried
  FROM
    `region-us`.INFORMATION_SCHEMA.JOBS_BY_PROJECT,
    UNNEST(referenced_tables) AS referenced_table
  GROUP BY 1, 2
) q
  ON t.table_schema = q.dataset_id AND t.table_name = q.table_id
WHERE
  q.last_queried IS NULL
  OR q.last_queried < TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)
GROUP BY 1, 2, 4
ORDER BY size_gb DESC;
