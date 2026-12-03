variable "gcp_project" {
  type        = string
  description = "GCP project ID"
}

variable "gcp_region" {
  type        = string
  description = "GCP region for Cloud Run and Scheduler"
  default     = "us-central1"
}

variable "bq_dataset" {
  type        = string
  description = "BigQuery dataset name"
}

variable "bq_location" {
  type        = string
  description = "BigQuery dataset location"
  default     = "US"
}

variable "bq_table" {
  type        = string
  description = "Target BigQuery table name"
}

variable "metadata_table" {
  type        = string
  description = "Metadata table name"
  default     = "sync_metadata"
}

variable "plex_host" {
  type        = string
  description = "Plex ODBC hostname (vox.odbc.plex.com for prod, vox.test.odbc.plex.com for test)"
  default     = "vox.odbc.plex.com"
}

variable "plex_odbc_user" {
  type        = string
  description = "LEGACY since 2026-11-18: no job reads it (jobs use plex_odbc_user_gcp). Kept so terraform.tfvars, which still sets it, stays valid."
}

variable "plex_odbc_user_gcp" {
  type        = string
  description = "Plex ODBC login of every job, prod and test: the company user gcp.odbc.vox (prod since 2026-11-17, test since 2026-11-18). Its token is in secret_access_token_gcp. docs/PLEX_CREDENTIALS.md"
  default     = "gcp.odbc.vox"
}

variable "plex_dsn" {
  type        = string
  description = "ODBC DSN name — used for username/password auth fallback only"
  default     = "PlexProduction"
}

variable "secret_access_token" {
  type        = string
  description = "LEGACY since 2026-11-18: the token of edominguez.parasol, no longer read by any job (jobs use secret_access_token_gcp)."
  default     = "plex-access-token"
}

variable "secret_access_token_gcp" {
  type        = string
  description = "Secret Manager secret with the Plex IAM token of plex_odbc_user_gcp, read by every ODBC job. The name keeps -prod from the first, prod-only step (2026-11-17)."
  default     = "plex-access-token-prod"
}

variable "backfill_minutes" {
  type        = number
  description = "Backfill window in minutes"
  default     = 5
}

variable "secret_odbc_user" {
  type        = string
  description = "Secret Manager secret name for ODBC username"
  default     = "plex-odbc-user"
}

variable "secret_odbc_password" {
  type        = string
  description = "Secret Manager secret name for ODBC password"
  default     = "plex-odbc-password"
}

variable "secret_company_code" {
  type        = string
  description = "Secret Manager secret name for CompanyCode"
  default     = "plex-company-code"
}

variable "cloud_run_job" {
  type        = string
  description = "Cloud Run job name for the SALES ORDERS pipeline (renamed 2026-09-04 from the legacy generic \"plex-etl\")"
  default     = "plex-etl-sales-orders"
}

variable "scheduler_job" {
  type        = string
  description = "Cloud Scheduler job name for the SALES ORDERS pipeline (renamed 2026-09-04 from the legacy generic \"plex-daily-sync\")"
  default     = "plex-sales-orders-sync"
}

variable "scheduler_cron" {
  type        = string
  description = "Cron schedule"
  default     = "0 2 * * *"
}

variable "scheduler_time_zone" {
  type        = string
  description = "Scheduler time zone"
  default     = "UTC"
}

variable "service_account_name" {
  type        = string
  description = "Service account name (without domain)"
  default     = "plex-etl-sa"
}

variable "artifact_registry_repo" {
  type        = string
  description = "Artifact Registry repository name"
  default     = "plex-pipeline"
}

variable "image_url" {
  type        = string
  description = <<-EOT
    Full container image URL in Artifact Registry, e.g.
    us-central1-docker.pkg.dev/PROJECT/REPO/etl:<git-short-sha>.

    Always pin this to an immutable commit-SHA tag — never ":latest". Every
    google_cloud_run_v2_job resource has a `lifecycle { ignore_changes }` on
    its image field, so this value only matters on first creation of a job;
    deploy/cloudbuild.yaml (or a manual `gcloud run jobs update --image=...`)
    is what actually moves a job to a new image afterward. Keeping this
    pinned rather than floating means a from-scratch `terraform apply`
    always creates jobs on a known-good build instead of whatever ":latest"
    happens to resolve to at apply time.

    Since 2026-10-22 this is only the fallback for image_reference_job = "":
    new jobs normally start on the reference job's live image instead.
  EOT
}

variable "image_reference_job" {
  type        = string
  description = <<-EOT
    A live plex-etl-* job whose current image every NEWLY CREATED job starts
    on (local.etl_image in main.tf). Cloud Build's deploy-all moves every job
    to each new build, so this is always the newest deployed image, where a
    hand-kept var.image_url went stale. "" falls back to var.image_url, for a
    project whose jobs do not exist yet.
  EOT
  default     = "plex-etl-sales-orders"
}

# ── Plex query config ─────────────────────────────────────────────────────────

variable "plex_view" {
  type        = string
  description = "Plex view or stored procedure name to query (e.g. Part_v_Part)"
  default     = "Part_v_Part"
}

variable "plex_filter" {
  type        = string
  description = "SQL WHERE clause to apply (include the word WHERE, or leave empty for all rows)"
  default     = "WHERE Part_Type = 'Raw Materials'"
}

variable "plex_date_col" {
  type        = string
  description = "Timestamp column name for incremental sync. Leave empty for full refresh."
  default     = ""
}

# ── Email reporting ───────────────────────────────────────────────────────────

variable "sendgrid_enabled" {
  type        = string
  description = "Set to 'true' to enable email reports after each run"
  default     = "false"
}

variable "report_from_email" {
  type        = string
  description = "Verified sender email address in SendGrid"
  default     = ""
}

variable "report_to_emails" {
  type        = string
  description = "Comma-separated list of report recipient emails"
  default     = ""
}

variable "digest_to_emails" {
  type        = string
  description = "Comma-separated recipients of the watchdog's 7 AM MT morning digest (one email a day summarising every email the jobs sent, from PlexOps.email_log). Empty = no digest. Since 2026-12-01: Jennilyn gets this instead of every email."
  default     = ""
}

variable "dr_project" {
  type        = string
  description = "The disaster-recovery project that holds weekly off-project copies (scripts/dr/setup_dr.sh, since 2026-12-03). The watchdog checks its run log dr_meta.dr_copy_runs. Empty = not set up yet; the check is skipped."
  default     = ""
}

variable "report_subject" {
  type        = string
  description = "Email subject line for run reports"
  default     = "Plex to BigQuery ETL Report"
}

variable "secret_sendgrid_key" {
  type        = string
  description = "Secret Manager secret name for the SendGrid API key"
  default     = "sendgrid-api-key"
}

variable "company_name" {
  type        = string
  description = "Company name shown in the email subject's fallback shape, [Plex ETL] {company_name} — DATE, used only when a report has no category set. A report with a category gets [Plex ETL] {category}: {report names} — DATE instead. Status and PRODUCTION/TEST never appear in the subject."
  default     = "Parasol"
}

# ── Test environment ──────────────────────────────────────────────────────────

variable "plex_host_test" {
  type        = string
  description = "Test Plex ODBC hostname"
  default     = "vox.test.odbc.plex.com"
}

variable "bq_dataset_test" {
  type        = string
  description = "BigQuery dataset for the test pipeline"
  default     = "PlexTest"
}

variable "cloud_run_job_test" {
  type        = string
  description = "Cloud Run job name for the SALES ORDERS test pipeline (renamed 2026-09-04 from \"plex-etl-test\")"
  default     = "plex-etl-sales-orders-test"
}

variable "scheduler_job_test" {
  type        = string
  description = "Cloud Scheduler job name for the SALES ORDERS test pipeline (renamed 2026-09-04 from \"plex-daily-sync-test\")"
  default     = "plex-sales-orders-sync-test"
}

variable "scheduler_cron_test" {
  type        = string
  description = "Cron schedule for the test pipeline (offset from prod to avoid overlap)"
  default     = "0 3 * * *"
}

# ── Report config (GCS-backed, editable without deployment) ───────────────────

variable "report_configs_bucket" {
  type        = string
  description = "GCS bucket name for report configuration YAML files and SQL view definitions"
  default     = ""
}

variable "report_config_gcs_path" {
  type        = string
  description = "GCS URI of the report config YAML for the production Cloud Run job (gs://bucket/path)"
  default     = ""
}

variable "report_config_gcs_path_test" {
  type        = string
  description = "GCS URI of the report config YAML for the test Cloud Run job (gs://bucket/path)"
  default     = ""
}

# ── Failure retry (all 4 jobs) ─────────────────────────────────────────────────

variable "retry_scheduler_cron" {
  type        = string
  description = "Cron schedule for the failure-retry trigger — fires daily regardless; the job itself no-ops if today's scheduled run already succeeded/partial"
  default     = "0 6 * * *"
}

variable "retry_time_zone" {
  type        = string
  description = "Time zone for the retry scheduler (IANA name — Cloud Scheduler handles DST automatically)"
  default     = "America/Denver"
}
