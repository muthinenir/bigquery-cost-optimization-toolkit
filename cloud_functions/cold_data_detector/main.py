"""
Cloud Function: Cold Data Detector

Runs weekly via Cloud Scheduler. Finds tables with zero queries in the last
90 days and generates storage tiering recommendations (e.g. moving to
long-term storage or archiving to GCS).
"""

import os
from datetime import datetime, timezone

from google.cloud import bigquery

PROJECT_ID = os.environ["GCP_PROJECT"]
TIERING_TABLE = os.environ.get(
    "TIERING_TABLE", f"{PROJECT_ID}.bq_cost_optimization.cold_table_findings"
)
COLD_THRESHOLD_DAYS = 90

# Active storage: $0.02/GB/month, Long-term storage: $0.01/GB/month
ACTIVE_STORAGE_RATE = 0.02
LONG_TERM_STORAGE_RATE = 0.01

COLD_TABLES_QUERY = """
SELECT
  table_schema AS dataset_id,
  table_name,
  SUM(size_bytes) AS size_bytes,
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
  OR q.last_queried < TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @cold_days DAY)
GROUP BY 1, 2, 4
"""


def find_cold_tables(client: bigquery.Client) -> list[dict]:
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("cold_days", "INT64", COLD_THRESHOLD_DAYS)
        ]
    )
    rows = client.query(COLD_TABLES_QUERY, job_config=job_config).result()

    findings = []
    now = datetime.now(timezone.utc).isoformat()
    for row in rows:
        size_gb = row.size_bytes / (1024 ** 3)
        monthly_savings = size_gb * (ACTIVE_STORAGE_RATE - LONG_TERM_STORAGE_RATE)
        findings.append(
            {
                "dataset_id": row.dataset_id,
                "table_name": row.table_name,
                "size_gb": round(size_gb, 2),
                "last_modified": row.last_modified.isoformat()
                if row.last_modified
                else None,
                "estimated_monthly_savings_usd": round(monthly_savings, 2),
                "recommendation": "Move to long-term storage / archive to GCS",
                "scanned_at": now,
            }
        )
    return findings


def write_findings(client: bigquery.Client, findings: list[dict]) -> None:
    if not findings:
        return
    errors = client.insert_rows_json(TIERING_TABLE, findings)
    if errors:
        raise RuntimeError(f"Failed to write findings: {errors}")


def main(request=None):
    client = bigquery.Client(project=PROJECT_ID)
    findings = find_cold_tables(client)
    write_findings(client, findings)

    total_savings = sum(f["estimated_monthly_savings_usd"] for f in findings)
    return {
        "cold_tables_found": len(findings),
        "total_estimated_monthly_savings_usd": round(total_savings, 2),
    }


if __name__ == "__main__":
    print(main())
