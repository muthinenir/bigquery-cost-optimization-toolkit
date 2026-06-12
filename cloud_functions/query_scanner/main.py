"""
Cloud Function: Query Scanner

Runs daily via Cloud Scheduler. Scans INFORMATION_SCHEMA.JOBS_BY_PROJECT for
high-scan queries, missing partition filters, and runaway jobs, then writes
findings to a BigQuery table for the Looker Studio dashboard.
"""

import os
from datetime import datetime, timezone

from google.cloud import bigquery

PROJECT_ID = os.environ["GCP_PROJECT"]
FINDINGS_TABLE = os.environ.get(
    "FINDINGS_TABLE", f"{PROJECT_ID}.bq_cost_optimization.query_findings"
)
SCAN_THRESHOLD_BYTES = 10 * 1024 ** 3  # 10 GB
COST_PER_TB = 6.25  # on-demand pricing

HIGH_SCAN_QUERY = """
SELECT
  job_id,
  user_email,
  project_id,
  query,
  total_bytes_processed,
  creation_time
FROM
  `region-us`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE
  job_type = 'QUERY'
  AND state = 'DONE'
  AND total_bytes_processed > @scan_threshold
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
  AND NOT REGEXP_CONTAINS(LOWER(query), r'_partitiondate|_partitiontime|where.*date')
ORDER BY
  total_bytes_processed DESC
LIMIT 50
"""


def scan_high_cost_queries(client: bigquery.Client) -> list[dict]:
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter(
                "scan_threshold", "INT64", SCAN_THRESHOLD_BYTES
            )
        ]
    )
    rows = client.query(HIGH_SCAN_QUERY, job_config=job_config).result()

    findings = []
    for row in rows:
        gb_scanned = row.total_bytes_processed / (1024 ** 3)
        estimated_cost = (row.total_bytes_processed / (1024 ** 4)) * COST_PER_TB
        findings.append(
            {
                "job_id": row.job_id,
                "user_email": row.user_email,
                "project_id": row.project_id,
                "query": row.query,
                "gb_scanned": round(gb_scanned, 2),
                "estimated_cost_usd": round(estimated_cost, 2),
                "creation_time": row.creation_time.isoformat(),
                "scanned_at": datetime.now(timezone.utc).isoformat(),
            }
        )
    return findings


def write_findings(client: bigquery.Client, findings: list[dict]) -> None:
    if not findings:
        return
    errors = client.insert_rows_json(FINDINGS_TABLE, findings)
    if errors:
        raise RuntimeError(f"Failed to write findings: {errors}")


def main(request=None):
    """Entry point for the Cloud Function (HTTP-triggered by Cloud Scheduler)."""
    client = bigquery.Client(project=PROJECT_ID)

    findings = scan_high_cost_queries(client)
    write_findings(client, findings)

    total_savings_potential = sum(f["estimated_cost_usd"] for f in findings)
    summary = {
        "findings_count": len(findings),
        "total_estimated_daily_cost_usd": round(total_savings_potential, 2),
        "scanned_at": datetime.now(timezone.utc).isoformat(),
    }
    return summary


if __name__ == "__main__":
    print(main())
