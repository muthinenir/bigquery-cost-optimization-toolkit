"""
Cloud Function: Schema Advisor

Runs weekly via Cloud Scheduler. Analyzes query predicates against table
metadata to recommend partition keys and clustering columns, then writes
recommendations to BigQuery for the dashboard.
"""

import os
import re
from collections import Counter
from datetime import datetime, timezone

from google.cloud import bigquery

PROJECT_ID = os.environ["GCP_PROJECT"]
RECOMMENDATIONS_TABLE = os.environ.get(
    "RECOMMENDATIONS_TABLE",
    f"{PROJECT_ID}.bq_cost_optimization.schema_recommendations",
)

QUERY_HISTORY = """
SELECT
  referenced_table.dataset_id AS dataset_id,
  referenced_table.table_id AS table_id,
  query
FROM
  `region-us`.INFORMATION_SCHEMA.JOBS_BY_PROJECT,
  UNNEST(referenced_tables) AS referenced_table
WHERE
  job_type = 'QUERY'
  AND state = 'DONE'
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
"""

PREDICATE_COLUMN_RE = re.compile(
    r"where[\s\S]*?\b([a-z_]*(?:date|timestamp|created|updated|id)[a-z_]*)\b\s*[=<>]",
    re.IGNORECASE,
)

PARTITION_HINTS = ("date", "timestamp")
CLUSTERING_HINTS = ("id",)


def classify_column(column: str) -> str:
    lowered = column.lower()
    if any(hint in lowered for hint in PARTITION_HINTS):
        return "PARTITION candidate"
    if lowered.endswith(CLUSTERING_HINTS):
        return "CLUSTERING candidate"
    return "review"


def build_recommendations(client: bigquery.Client) -> list[dict]:
    rows = client.query(QUERY_HISTORY).result()

    usage: Counter[tuple[str, str, str]] = Counter()
    for row in rows:
        for column in PREDICATE_COLUMN_RE.findall(row.query):
            usage[(row.dataset_id, row.table_id, column.lower())] += 1

    recommendations = []
    now = datetime.now(timezone.utc).isoformat()
    for (dataset_id, table_id, column), count in usage.items():
        if count < 5:
            continue
        recommendations.append(
            {
                "dataset_id": dataset_id,
                "table_id": table_id,
                "column_name": column,
                "usage_count": count,
                "recommendation": classify_column(column),
                "generated_at": now,
            }
        )

    recommendations.sort(key=lambda r: r["usage_count"], reverse=True)
    return recommendations


def write_recommendations(client: bigquery.Client, recommendations: list[dict]) -> None:
    if not recommendations:
        return
    errors = client.insert_rows_json(RECOMMENDATIONS_TABLE, recommendations)
    if errors:
        raise RuntimeError(f"Failed to write recommendations: {errors}")


def main(request=None):
    client = bigquery.Client(project=PROJECT_ID)
    recommendations = build_recommendations(client)
    write_recommendations(client, recommendations)
    return {"recommendations_count": len(recommendations)}


if __name__ == "__main__":
    print(main())
