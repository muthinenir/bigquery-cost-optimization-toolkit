variable "project_id" {
  description = "GCP project ID where the toolkit is deployed"
  type        = string
}

variable "region" {
  description = "Region for Cloud Functions, Scheduler jobs, and GCS bucket"
  type        = string
  default     = "us-central1"
}
