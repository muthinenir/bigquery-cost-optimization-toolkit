-- Flags queries that scanned >10GB and didn't use a partition filter
-- Run daily over the last 24 hours of job history

SELECT
  job_id,
  user_email,
  project_id,
  query,
  total_bytes_processed,
  ROUND(total_bytes_processed / POW(1024, 3), 2) AS gb_scanned,
  ROUND(total_bytes_processed / POW(1024, 4) * 6.25, 2) AS estimated_cost_usd, -- $6.25/TB on-demand
  creation_time
FROM
  `region-us`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE
  job_type = 'QUERY'
  AND state = 'DONE'
  AND total_bytes_processed > 10 * POW(1024, 3)  -- > 10 GB
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
  AND NOT REGEXP_CONTAINS(LOWER(query), r'_partitiondate|_partitiontime|where.*date')
ORDER BY
  total_bytes_processed DESC
LIMIT 50;
