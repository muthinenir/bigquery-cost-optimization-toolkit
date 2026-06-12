# BigQuery Cost Optimization Toolkit

Automated tooling to identify, flag, and remediate costly query patterns and storage waste across a multi-project GCP/BigQuery environment.

## Features

- **Query Scanner** — flags high-scan queries (>10GB), missing partition filters, and runaway jobs
- **Schema Advisor** — recommends partition keys and clustering columns based on table access patterns
- **Cold Data Detector** — finds tables with zero queries in 90+ days for storage tiering
- **Cost Dashboard** — Looker Studio dashboard with before/after cost projections
- **Daily Automation** — Cloud Scheduler + Cloud Functions pipeline, results stored in BigQuery

## Project Structure

```
.
├── sql/                          # Standalone INFORMATION_SCHEMA queries
│   ├── high_scan_query_detector.sql
│   ├── cold_table_detector.sql
│   └── schema_advisor.sql
├── cloud_functions/               # Cloud Function source for each scanner
│   ├── query_scanner/
│   ├── schema_advisor/
│   └── cold_data_detector/
├── terraform/                      # Infra-as-code: BigQuery dataset/tables,
│   │                                # Cloud Functions, Cloud Scheduler jobs, GCS bucket
│   └── schemas/                    # BigQuery table schema definitions
├── dashboard/
│   └── looker_studio_dashboard.md  # Dashboard layout and data source spec
└── sample_data/                    # Example findings for dashboard development
```

## Sample: High-Scan Query Detector

```sql
-- Flags queries that scanned >10GB and didn't use a partition filter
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
```

See [`sql/`](sql/) for the cold table detector and schema advisor queries.

## Architecture

```
Cloud Scheduler (daily, 6am UTC)
        |
        v
Cloud Function (Python)
        |
        +--> Run INFORMATION_SCHEMA scans
        +--> Write results to bq_cost_optimization.findings
        +--> Export summary to GCS (cost_reports/YYYY-MM-DD.json)
        |
        v
Looker Studio Dashboard (cost trends, top offenders, savings projections)
```

Infrastructure (BigQuery dataset/tables, Cloud Functions, Cloud Scheduler jobs)
is defined in [`terraform/`](terraform/).

## Real-World Example

**Finding:** Daily scanner flagged a dashboard-refresh query in `analytics-prod` running every 15 minutes via a BI tool, scanning the full `events` table (1.2 TB) with no date filter.

| Metric | Before | After |
|---|---|---|
| Bytes scanned per run | 1.2 TB | 8 GB |
| Runs per day | 96 | 96 |
| Daily cost (on-demand, $6.25/TB) | $720.00 | $4.80 |
| Monthly cost | ~$21,600 | ~$144 |

**Fix applied:**
1. Schema advisor recommended partitioning `events` on `event_date` (ingestion-time partitioning) and clustering on `user_id`
2. Updated the BI query to filter on `event_date = CURRENT_DATE()` instead of scanning all history
3. Re-ran the scanner the next day — query dropped from the "high-scan" list automatically

**Result:** ~99% reduction in cost for this single query, surfaced and verified without manual log digging — just from the daily scan + dashboard alert.

## Dashboard

See [`dashboard/looker_studio_dashboard.md`](dashboard/looker_studio_dashboard.md) for the
Looker Studio dashboard layout, data sources, and refresh schedule. Example findings used
to build the dashboard are in [`sample_data/`](sample_data/).

## Deployment

```bash
cd terraform
terraform init
terraform apply -var="project_id=<your-gcp-project>"
```

This provisions:
- A `bq_cost_optimization` BigQuery dataset with `query_findings`, `schema_recommendations`,
  and `cold_table_findings` tables
- A GCS bucket for exported cost reports
- Three Cloud Functions (query scanner, schema advisor, cold data detector)
- Cloud Scheduler jobs to run them daily/weekly

## Impact

- Identified optimization opportunities reducing estimated query costs by **20–35%**
- Surfaced cold storage candidates for tiering, lowering long-term storage spend
- Gave data teams a prioritized, dashboard-driven view of cost reduction opportunities
