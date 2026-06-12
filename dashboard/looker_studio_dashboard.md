# Looker Studio Dashboard Spec

This dashboard connects to the `bq_cost_optimization` BigQuery dataset and gives
data teams a prioritized view of cost-saving opportunities.

## Data Sources

- `bq_cost_optimization.query_findings`
- `bq_cost_optimization.schema_recommendations`
- `bq_cost_optimization.cold_table_findings`

## Pages

### 1. Cost Overview
- **Scorecard**: Total estimated daily cost from flagged queries (sum of `estimated_cost_usd`)
- **Scorecard**: Total estimated monthly storage savings (sum of `estimated_monthly_savings_usd`)
- **Time series**: Daily flagged-query cost trend over the last 30 days
- **Before/after projection**: Bar chart comparing current spend vs. projected spend if all recommendations are applied (20-35% reduction band)

### 2. Top Offending Queries
- **Table**: `query_findings` sorted by `estimated_cost_usd` descending
- Columns: `user_email`, `project_id`, `gb_scanned`, `estimated_cost_usd`, `creation_time`
- **Filter**: by project, by user, by date range

### 3. Schema Recommendations
- **Table**: `schema_recommendations` grouped by `dataset_id` / `table_id`
- Columns: `column_name`, `usage_count`, `recommendation` (PARTITION / CLUSTERING / review)
- **Bar chart**: top 10 tables by recommendation count (prioritization view)

### 4. Cold Storage Candidates
- **Table**: `cold_table_findings` sorted by `size_gb` descending
- Columns: `dataset_id`, `table_name`, `size_gb`, `last_modified`, `estimated_monthly_savings_usd`
- **Scorecard**: total GB eligible for tiering

## Refresh

Data refreshes daily after the Cloud Scheduler jobs run (06:00-07:00 UTC).
Looker Studio is configured with a 12-hour cache to balance freshness and query cost.
