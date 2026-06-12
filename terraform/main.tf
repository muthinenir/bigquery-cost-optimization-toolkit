terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# BigQuery dataset to store scan results
resource "google_bigquery_dataset" "cost_optimization" {
  dataset_id  = "bq_cost_optimization"
  location    = "US"
  description = "Stores findings from the BigQuery Cost Optimization Toolkit"
}

resource "google_bigquery_table" "query_findings" {
  dataset_id = google_bigquery_dataset.cost_optimization.dataset_id
  table_id   = "query_findings"
  schema     = file("${path.module}/schemas/query_findings.json")
}

resource "google_bigquery_table" "schema_recommendations" {
  dataset_id = google_bigquery_dataset.cost_optimization.dataset_id
  table_id   = "schema_recommendations"
  schema     = file("${path.module}/schemas/schema_recommendations.json")
}

resource "google_bigquery_table" "cold_table_findings" {
  dataset_id = google_bigquery_dataset.cost_optimization.dataset_id
  table_id   = "cold_table_findings"
  schema     = file("${path.module}/schemas/cold_table_findings.json")
}

# GCS bucket for exported cost reports and function source archives
resource "google_storage_bucket" "reports" {
  name                        = "${var.project_id}-bq-cost-reports"
  location                    = "US"
  uniform_bucket_level_access = true
}

# Cloud Function: Query Scanner (daily)
resource "google_cloudfunctions2_function" "query_scanner" {
  name     = "bq-query-scanner"
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "main"
    source {
      storage_source {
        bucket = google_storage_bucket.reports.name
        object = "source/query_scanner.zip"
      }
    }
  }

  service_config {
    available_memory   = "256M"
    timeout_seconds    = 300
    environment_variables = {
      GCP_PROJECT = var.project_id
    }
  }
}

resource "google_cloud_scheduler_job" "query_scanner_daily" {
  name      = "bq-query-scanner-daily"
  schedule  = "0 6 * * *"
  time_zone = "UTC"

  http_target {
    uri         = google_cloudfunctions2_function.query_scanner.url
    http_method = "POST"
  }
}

# Cloud Function: Schema Advisor (weekly)
resource "google_cloudfunctions2_function" "schema_advisor" {
  name     = "bq-schema-advisor"
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "main"
    source {
      storage_source {
        bucket = google_storage_bucket.reports.name
        object = "source/schema_advisor.zip"
      }
    }
  }

  service_config {
    available_memory   = "256M"
    timeout_seconds    = 540
    environment_variables = {
      GCP_PROJECT = var.project_id
    }
  }
}

resource "google_cloud_scheduler_job" "schema_advisor_weekly" {
  name      = "bq-schema-advisor-weekly"
  schedule  = "0 6 * * 1"
  time_zone = "UTC"

  http_target {
    uri         = google_cloudfunctions2_function.schema_advisor.url
    http_method = "POST"
  }
}

# Cloud Function: Cold Data Detector (weekly)
resource "google_cloudfunctions2_function" "cold_data_detector" {
  name     = "bq-cold-data-detector"
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "main"
    source {
      storage_source {
        bucket = google_storage_bucket.reports.name
        object = "source/cold_data_detector.zip"
      }
    }
  }

  service_config {
    available_memory   = "256M"
    timeout_seconds    = 540
    environment_variables = {
      GCP_PROJECT = var.project_id
    }
  }
}

resource "google_cloud_scheduler_job" "cold_data_detector_weekly" {
  name      = "bq-cold-data-detector-weekly"
  schedule  = "0 7 * * 1"
  time_zone = "UTC"

  http_target {
    uri         = google_cloudfunctions2_function.cold_data_detector.url
    http_method = "POST"
  }
}
