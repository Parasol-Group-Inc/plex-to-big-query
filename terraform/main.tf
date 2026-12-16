terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.40"
    }
    # Only for the deploy guard below.
    external = {
      source  = "hashicorp/external"
      version = "~> 2.3"
    }
  }

  # Shared remote state so any team member can safely run plan/apply --
  # state is no longer tied to a single machine. Bucket is created outside
  # this config (gcloud storage buckets create) so `terraform destroy`
  # can never delete the bucket holding its own state. Versioning is on --
  # to roll back, restore a prior object generation and re-init.
  backend "gcs" {
    bucket = "voxdatalake-terraform-state"
    prefix = "plex-to-big-query"
  }
}

provider "google" {
  project = var.gcp_project
  region  = var.gcp_region
}

# ── Deploy guard ─────────────────────────────────────────────────────────────
# Runs scripts/tf_guard.py on EVERY plan and apply, and fails them unless this
# is the primary folder, on `main`, clean, and equal to origin/main. Added
# 2026-09-25 after an apply from dev-scorecard rolled back a Label Design fix
# (CLAUDE.md, "Known friction"). Deploy with scripts/deploy.sh; a read-only
# plan from elsewhere needs TF_GUARD_OVERRIDE="<reason>".
data "external" "deploy_guard" {
  program     = ["python", "${path.module}/../scripts/tf_guard.py"]
  working_dir = path.module
}

output "deployed_from" {
  description = "Branch and commit the last plan/apply ran from (the deploy guard's view)."
  value       = data.external.deploy_guard.result
}

# ── ETL image ────────────────────────────────────────────────────────────────
# A job Terraform CREATES (new pipeline, or a rename, which is a destroy and
# recreate) starts on local.etl_image. Existing jobs ignore it: Cloud Build
# moves their image. It used to be var.image_url, which nothing kept current
# (several deploys stale on 2026-09-04 and again on 2026-10-22), so a rename
# would have rolled that job back. It now reads the image a live reference
# job runs, which Cloud Build's deploy-all keeps on the newest build;
# var.image_url is only the fallback for a project with no jobs yet
# (image_reference_job = "").
data "google_cloud_run_v2_job" "image_reference" {
  count    = var.image_reference_job == "" ? 0 : 1
  name     = var.image_reference_job
  location = var.gcp_region
}

locals {
  etl_image = (var.image_reference_job == "" ? var.image_url
  : data.google_cloud_run_v2_job.image_reference[0].template[0].template[0].containers[0].image)
}

output "etl_image" {
  description = "The image any job created by this apply starts on."
  value       = local.etl_image

  precondition {
    condition     = can(regex("/plex-pipeline/etl[:@]", local.etl_image)) && !endswith(local.etl_image, ":latest")
    error_message = "The ETL image must be a pinned build from the plex-pipeline/etl repository, not :latest."
  }
}

data "google_project" "current" {
  project_id = var.gcp_project
}

resource "google_project_service" "required" {
  for_each = toset([
    "run.googleapis.com",
    "cloudscheduler.googleapis.com",
    "bigquery.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudbuild.googleapis.com",
    "iam.googleapis.com",
    "storage.googleapis.com",
    # The ETL dispatcher (deploy/etl_dispatcher/) and the Plex API extractor
    # are Gen 2 Cloud Functions.
    "cloudfunctions.googleapis.com",
    # The picking app's company sign-in (Cloud Run with IAP, deploy/picking_app/deploy.sh).
    "iap.googleapis.com",
  ])

  project            = var.gcp_project
  service            = each.value
  disable_on_destroy = false
}

resource "google_service_account" "etl" {
  account_id   = var.service_account_name
  display_name = "Plex ETL Service Account"
  description  = "Used by the Plex to BigQuery Cloud Run job"
}

resource "google_project_iam_member" "etl_roles" {
  for_each = toset([
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/secretmanager.secretAccessor",
    "roles/artifactregistry.reader",
    "roles/run.invoker",
  ])

  project = var.gcp_project
  role    = each.value
  member  = "serviceAccount:${google_service_account.etl.email}"
}

# ── The retry schedulers need a permission run.invoker does not grant ────────
#
# Every *-retry scheduler POSTs to the job's :run endpoint with an `overrides`
# body, to set RUN_MODE=retry. Cloud Run gates a request carrying overrides on
# `run.jobs.runWithOverrides`, a SEPARATE permission from the `run.jobs.run`
# that roles/run.invoker grants. The daily schedulers send a bare `{}` and so
# never needed it; the retries did, never had it, and were rejected with
# PERMISSION_DENIED (code=7) on every firing. The schedulers report ENABLED
# throughout — the refusal shows only in `status` — which is why this went
# unnoticed through 23 failed and 39 partial runs. See OPEN_ITEMS D2.
#
# roles/run.developer carries this permission but also allows deploying and
# modifying Cloud Run services, which the ETL account has no business doing,
# so this is a custom role holding that one permission and nothing else.
resource "google_project_iam_custom_role" "run_with_overrides" {
  role_id     = "plexEtlRunWithOverrides"
  title       = "Plex ETL - run jobs with overrides"
  description = "Lets the retry schedulers and the ETL dispatcher invoke a Cloud Run job with an overrides body (roles/run.invoker alone cannot), and lets the dispatcher read an execution's status."
  # run.executions.get (added 2026-10-19): the dispatcher reads a run's Cloud
  # Run execution to tell a crash from a run still in progress. Read-only.
  permissions = ["run.jobs.runWithOverrides", "run.executions.get"]
}

resource "google_project_iam_member" "etl_run_with_overrides" {
  project = var.gcp_project
  role    = google_project_iam_custom_role.run_with_overrides.id
  member  = "serviceAccount:${google_service_account.etl.email}"
}

resource "google_service_account_iam_member" "scheduler_token_creator" {
  service_account_id = google_service_account.etl.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:service-${data.google_project.current.number}@gcp-sa-cloudscheduler.iam.gserviceaccount.com"
}

# ── Report config bucket — edit YAML/SQL files here to change reports ─────────

resource "google_storage_bucket" "report_configs" {
  name                        = var.report_configs_bucket
  location                    = var.bq_location
  uniform_bucket_level_access = true

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.required]
}

# Grant the ETL service account read access to the config bucket
resource "google_storage_bucket_iam_member" "etl_config_reader" {
  bucket = google_storage_bucket.report_configs.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.etl.email}"
}

# Report configs and SQL: every object below is `source`-linked to its file in
# reports/, so Terraform keeps GCS equal to the repo on every apply. Change a
# file on a dev branch, merge to main, and run ./scripts/deploy.sh.
# Do NOT edit these objects in the GCS Console or `gcloud storage cp` them into
# the prod reports/ or sql/ paths: the next apply silently reverts the edit,
# and an apply from a branch that lacks it rolls prod back — which is what
# happened to label_design_view.sql on 2026-09-22 (CLAUDE.md, Known friction).

resource "google_storage_bucket_object" "sales_orders_config_prod" {
  name         = "reports/sales_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sales_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_config_test" {
  name         = "test/sales_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/sales_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_view_sql" {
  name         = "sql/sales_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_view.sql"
  content_type = "text/plain"
}

resource "google_bigquery_dataset" "plex" {
  dataset_id                 = var.bq_dataset
  location                   = var.bq_location
  delete_contents_on_destroy = false
}

resource "google_artifact_registry_repository" "etl" {
  location      = var.gcp_region
  repository_id = var.artifact_registry_repo
  format        = "DOCKER"
  description   = "Plex ETL Docker images"
}

resource "google_bigquery_table" "sync_metadata" {
  dataset_id          = google_bigquery_dataset.plex.dataset_id
  table_id            = var.metadata_table
  deletion_protection = false

  schema = jsonencode([
    {
      name = "table_name"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "last_sync_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "max_modified_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "rows_written"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "synced_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    }
  ])
}

# IAM token of edominguez.parasol: LEGACY since 2026-11-18, no job reads it (kept, not
# destroyed, as a rollback; docs/PLEX_CREDENTIALS.md)
resource "google_secret_manager_secret" "access_token" {
  secret_id = var.secret_access_token
  replication {
    auto {}
  }
}

# IAM token of the company Plex user gcp.odbc.vox (var.plex_odbc_user_gcp), read by EVERY
# ODBC job, prod and test, since 2026-11-18 (prod since 11-17). The secret's name keeps
# "-prod" from the first, prod-only step; secret IDs can't be renamed. The old
# access_token secret (edominguez.parasol) is no longer read by any job.
moved {
  from = google_secret_manager_secret.access_token_prod
  to   = google_secret_manager_secret.access_token_gcp
}

resource "google_secret_manager_secret" "access_token_gcp" {
  secret_id = var.secret_access_token_gcp
  replication {
    auto {}
  }
}

# Cloud copy of the gitignored terraform/terraform.tfvars (since 2026-12-03). No version here:
# ./scripts/deploy.sh adds one through scripts/sync_tfvars_secret.py whenever the file changed,
# and the DR project copies it off-project weekly (docs/DISASTER_RECOVERY.md).
resource "google_secret_manager_secret" "terraform_tfvars" {
  secret_id = "terraform-tfvars"
  replication {
    auto {}
  }
}

# SendGrid API key — optional, only needed when SENDGRID_ENABLED=true
resource "google_secret_manager_secret" "sendgrid_api_key" {
  secret_id = var.secret_sendgrid_key
  replication {
    auto {}
  }
}

# Username/password auth — kept for fallback / future use
resource "google_secret_manager_secret" "odbc_user" {
  secret_id = var.secret_odbc_user
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret" "odbc_password" {
  secret_id = var.secret_odbc_password
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret" "company_code" {
  secret_id = var.secret_company_code
  replication {
    auto {}
  }
}

resource "google_cloud_run_v2_job" "etl" {
  name     = var.cloud_run_job
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        # 1 GiB since 2026-12-02: the largest pipeline (29 extractions; raw_Part_v_Flat_BOM ~232K rows)
        # had no out-of-memory yet at the 512 MiB default; headroom before the BOM grows.
        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        # Plex connection — IAM auth
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        # Plex connection — username/password auth (fallback)
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        # Report config — GCS path to the YAML that defines which views to extract.
        # Edit the YAML in GCS to change queries/filters without redeployment.
        # Leave empty to fall back to legacy single-view mode (PLEX_VIEW below).
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = var.report_config_gcs_path
        }
        # Legacy single-view config (used when REPORT_CONFIG_GCS_PATH is empty)
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        # Sync config
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        # Email reporting (optional — leave SENDGRID_ENABLED=false to disable)
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      # 1200s, not 600s (2026-10-23): a slow Plex or a BigQuery load queue
      # killed both sales-orders runs on 2026-10-22 at 6 PM at the 600s limit.
      # 1800s (2026-10-27): the 6 PM run has grown every night since (926s,
      # 1117s, then 1241s and cut off). Normal runs take about 250s.
      timeout = "1800s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# Retries the same job if today's scheduled run failed. Fires every day at
# the same time regardless — main.py checks job_run_log and no-ops if
# today's scheduled run already succeeded/partial.
# ── Test environment ── same image, test Plex host, PlexTest dataset ──────────

resource "google_bigquery_dataset" "plex_test" {
  dataset_id                 = var.bq_dataset_test
  location                   = var.bq_location
  delete_contents_on_destroy = false
}

resource "google_bigquery_table" "sync_metadata_test" {
  dataset_id          = google_bigquery_dataset.plex_test.dataset_id
  table_id            = var.metadata_table
  deletion_protection = false

  schema = jsonencode([
    {
      name = "table_name"
      type = "STRING"
      mode = "REQUIRED"
    },
    {
      name = "last_sync_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "max_modified_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    },
    {
      name = "rows_written"
      type = "INTEGER"
      mode = "REQUIRED"
    },
    {
      name = "synced_at"
      type = "TIMESTAMP"
      mode = "REQUIRED"
    }
  ])
}

resource "google_cloud_run_v2_job" "etl_test" {
  name     = var.cloud_run_job_test
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        # 1 GiB since 2026-12-02: the largest pipeline (29 extractions; raw_Part_v_Flat_BOM ~232K rows)
        # had no out-of-memory yet at the 512 MiB default; headroom before the BOM grows.
        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        # Plex connection — IAM auth (test host)
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        # Plex connection — username/password auth (fallback)
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        # Report config — GCS path to the YAML that defines which views to extract
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = var.report_config_gcs_path_test
        }
        # Legacy single-view config (used when REPORT_CONFIG_GCS_PATH is empty)
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        # Sync config
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        # Email reporting
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        # Batch emails (main.py EMAIL_ROLE): the nightly test cascade mails only
        # at its ends: "first" on the first job by cron time, "last" (the digest)
        # on the last; every other test job is "middle". Moving a test cron
        # means moving these two.
        env {
          name  = "EMAIL_ROLE"
          value = "first"
        }
      }
      max_retries = 1
      # 1200s, not 600s (2026-10-23): a slow Plex or a BigQuery load queue
      # killed both sales-orders runs on 2026-10-22 at 6 PM at the 600s limit.
      timeout = "1200s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# 2026-11-12 (Emilio: save money): the test cascade runs Monday-Friday only (the tfvars cron
# keeps its minute and hour; the day-of-week becomes 1-5), and the *_test_retry schedulers are
# gone: they started a container every night that did nothing unless a test run had failed.
locals {
  test_cron_weekdays = "${join(" ", slice(split(" ", var.scheduler_cron_test), 0, 4))} 1-5"
}

resource "google_cloud_scheduler_job" "etl_test" {
  name        = var.scheduler_job_test
  description = "Triggers Plex to BigQuery ETL job (test)"
  schedule    = local.test_cron_weekdays
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Work Orders report — GCS config files ─────────────────────────────────────

resource "google_storage_bucket_object" "work_orders_config_prod" {
  name         = "reports/work_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/work_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "work_orders_config_test" {
  name         = "test/work_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/work_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "work_orders_view_sql" {
  name         = "sql/work_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/work_orders_view.sql"
  content_type = "text/plain"
}

# ── Work Orders report — prod (PlexProd, 4 AM UTC) ───────────────────────────

resource "google_cloud_run_v2_job" "etl_work_orders" {
  name     = "plex-etl-work-orders"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/work_orders.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      # 1200s, not 600s (2026-10-23): a slow Plex or a BigQuery load queue
      # killed both sales-orders runs on 2026-10-22 at 6 PM at the 600s limit.
      timeout = "1200s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Work Orders report — test (PlexTest, 5 AM UTC) ───────────────────────────

resource "google_cloud_run_v2_job" "etl_work_orders_test" {
  name     = "plex-etl-work-orders-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/work_orders.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      # 1200s, not 600s (2026-10-23): a slow Plex or a BigQuery load queue
      # killed both sales-orders runs on 2026-10-22 at 6 PM at the 600s limit.
      timeout = "1200s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_work_orders_test" {
  name        = "plex-work-orders-sync-test"
  description = "Triggers Plex to BigQuery work orders ETL job (test)"
  schedule    = "30 19 * * 1-5" # 7:30 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_work_orders_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# NetSuite parity reports (docs/NETSUITE_REPORT_BUILD_PLAN.md) — added 2026-08-10/11
#
# All 4 reports below (Purchasing Open Orders, Part Obsolescence, Inventory
# Activity, Inventory Snapshot/Valuation Summary) are live. The first three
# use a single bq_view mapping and were deployed 2026-08-10 against the
# then-current image. Inventory Snapshot's report.yaml has a LIST-form
# bq_view (2 views from 1 extraction run) — deployment was held until the
# new main.py (bq_view_configs/validate_bq_view) was built, pushed, and
# smoke-tested via Cloud Build on 2026-08-11.
# ═══════════════════════════════════════════════════════════════════════════

# ── Purchasing Open Orders report — GCS config files ─────────────────────────

resource "google_storage_bucket_object" "purchasing_open_orders_config_prod" {
  name         = "reports/purchasing_open_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/purchasing_open_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "purchasing_open_orders_config_test" {
  name         = "test/purchasing_open_orders.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/purchasing_open_orders.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "purchasing_open_orders_view_sql" {
  name         = "sql/purchasing_open_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/purchasing_open_orders_view.sql"
  content_type = "text/plain"
}

# ── Purchasing Open Orders — prod (PlexProd, 6 AM UTC) ───────────────────────

resource "google_cloud_run_v2_job" "etl_purchasing_open_orders" {
  name     = "plex-etl-purchasing-open-orders"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/purchasing_open_orders.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      # Raised 2026-10-27: the 6 PM Mountain batch runs slow most nights (slow Plex
      # reads or BigQuery uploads) and was cutting this job off. See CHANGELOG.
      timeout = "1200s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Purchasing Open Orders — test (PlexTest, 7 AM UTC) ───────────────────────

resource "google_cloud_run_v2_job" "etl_purchasing_open_orders_test" {
  name     = "plex-etl-purchasing-open-orders-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/purchasing_open_orders.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_purchasing_open_orders_test" {
  name        = "plex-purchasing-open-orders-sync-test"
  description = "Triggers Plex to BigQuery purchasing open orders ETL job (test)"
  schedule    = "50 19 * * 1-5" # 7:50 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_purchasing_open_orders_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Part Obsolescence report — GCS config files ──────────────────────────────

resource "google_storage_bucket_object" "part_obsolescence_config_prod" {
  name         = "reports/part_obsolescence.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/part_obsolescence.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_obsolescence_config_test" {
  name         = "test/part_obsolescence.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/part_obsolescence.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_obsolescence_view_sql" {
  name         = "sql/part_obsolescence_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_obsolescence_view.sql"
  content_type = "text/plain"
}

# ── Part Obsolescence — prod (PlexProd, 8 AM UTC) ─────────────────────────────

resource "google_cloud_run_v2_job" "etl_part_obsolescence" {
  name     = "plex-etl-part-obsolescence"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/part_obsolescence.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Part Obsolescence — test (PlexTest, 9 AM UTC) ─────────────────────────────

resource "google_cloud_run_v2_job" "etl_part_obsolescence_test" {
  name     = "plex-etl-part-obsolescence-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/part_obsolescence.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_part_obsolescence_test" {
  name        = "plex-part-obsolescence-sync-test"
  description = "Triggers Plex to BigQuery part obsolescence ETL job (test)"
  schedule    = "10 20 * * 1-5" # 8:10 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_part_obsolescence_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Inventory Activity report — GCS config files ─────────────────────────────

resource "google_storage_bucket_object" "inventory_activity_config_prod" {
  name         = "reports/inventory_activity.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/inventory_activity.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_activity_config_test" {
  name         = "test/inventory_activity.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/inventory_activity.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_activity_view_sql" {
  name         = "sql/inventory_activity_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_activity_view.sql"
  content_type = "text/plain"
}

# ── Inventory Activity — prod (PlexProd, 10 AM UTC) ───────────────────────────

resource "google_cloud_run_v2_job" "etl_inventory_activity" {
  name     = "plex-etl-inventory-activity"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/inventory_activity.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Inventory Activity — test (PlexTest, 11 AM UTC) ───────────────────────────

resource "google_cloud_run_v2_job" "etl_inventory_activity_test" {
  name     = "plex-etl-inventory-activity-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/inventory_activity.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_inventory_activity_test" {
  name        = "plex-inventory-activity-sync-test"
  description = "Triggers Plex to BigQuery inventory activity ETL job (test)"
  schedule    = "30 20 * * 1-5" # 8:30 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_inventory_activity_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Inventory Snapshot / Valuation Summary report. Its report.yaml has a
# list-form bq_view (2 views from 1 extraction run) — requires the bq_view-
# list support in main.py (bq_view_configs/validate_bq_view). Enabled
# 2026-08-11 after that main.py was built, pushed, and deployed to
# plex-etl/plex-etl-test via Cloud Build (smoke test passed).
# ═══════════════════════════════════════════════════════════════════════════

resource "google_storage_bucket_object" "inventory_snapshot_config_prod" {
  name         = "reports/inventory_snapshot.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/inventory_snapshot.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_snapshot_config_test" {
  name         = "test/inventory_snapshot.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/inventory_snapshot.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_snapshot_view_sql" {
  name         = "sql/inventory_snapshot_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_snapshot_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_valuation_summary_view_sql" {
  name         = "sql/inventory_valuation_summary_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_valuation_summary_view.sql"
  content_type = "text/plain"
}

resource "google_cloud_run_v2_job" "etl_inventory_snapshot" {
  name     = "plex-etl-inventory-snapshot"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/inventory_snapshot.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_run_v2_job" "etl_inventory_snapshot_test" {
  name     = "plex-etl-inventory-snapshot-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/inventory_snapshot.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_inventory_snapshot_test" {
  name        = "plex-inventory-snapshot-sync-test"
  description = "Triggers Plex to BigQuery inventory snapshot ETL job (test)"
  schedule    = "50 20 * * 1-5" # 8:50 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_inventory_snapshot_test.name}:run"
    body        = base64encode("{}")
    oauth_token { service_account_email = google_service_account.etl.email }
  }
}

# sales_orders_open_report SQL — new view added to the existing sales_orders
# report's bq_view list (reports/sales_orders.yaml). Requires the bq_view-list
# support in main.py, deployed 2026-08-11 — see block comment further up.
resource "google_storage_bucket_object" "sales_orders_open_view_sql" {
  name         = "sql/sales_orders_open_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_open_view.sql"
  content_type = "text/plain"
}

# ═══════════════════════════════════════════════════════════════════════════
# MFG Job Schedule build (2026-08-11) — see docs/MFG_JOB_SCHEDULE_BUILD_PLAN.md
# ═══════════════════════════════════════════════════════════════════════════

# mfg_job_schedule_report SQL + the updated work_orders.yaml configs (8 new
# extractions) — second bq_view on the EXISTING plex-etl-work-orders(-test)
# job. No new Cloud Run job/scheduler needed; work_orders_config_prod/test
# and work_orders_view_sql (defined earlier) already track these files by
# content hash and will re-upload them on apply.
resource "google_storage_bucket_object" "mfg_job_schedule_view_sql" {
  name         = "sql/mfg_job_schedule_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_schedule_view.sql"
  content_type = "text/plain"
}

# labeling_open_work_orders_report SQL — third bq_view on the same
# plex-etl-work-orders(-test) job, Plex-native rebuild of NetSuite's
# "Labeling | Open WO: Results". See reports-list/production.md.
resource "google_storage_bucket_object" "labeling_open_work_orders_view_sql" {
  name         = "sql/labeling_open_work_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/labeling_open_work_orders_view.sql"
  content_type = "text/plain"
}

# ═══════════════════════════════════════════════════════════════════════════
# Catch-up batch (2026-08-19): 12 bq_view SQL files that were added to an
# EXISTING report's bq_view list (yaml already deployed) but never got a
# matching google_storage_bucket_object resource here — so `terraform apply`
# never actually uploaded them, and each one 404'd the first time its job
# tried to load it from GCS ("Failed to load view SQL ... 404 ... No such
# object"). Confirmed live 2026-08-19 against plex-etl-quality-nonconformance-test.
# Uploaded manually via `gcloud storage cp` to unblock the same night's runs;
# these resources make Terraform track them going forward like every other
# SQL file. No new Cloud Run job/scheduler needed for any of these — all 12
# ride on an existing job's periodic run.

# printing_open_work_orders_report — 4th bq_view on plex-etl-work-orders(-test).
resource "google_storage_bucket_object" "printing_open_work_orders_view_sql" {
  name         = "sql/printing_open_work_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/printing_open_work_orders_view.sql"
  content_type = "text/plain"
}

# purchasing_po_pending_approval_report — 2nd bq_view on
# plex-etl-purchasing-open-orders(-test).
resource "google_storage_bucket_object" "purchasing_po_pending_approval_view_sql" {
  name         = "sql/purchasing_po_pending_approval_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/purchasing_po_pending_approval_view.sql"
  content_type = "text/plain"
}

# inventory_risk_analysis_report — 2nd bq_view on
# plex-etl-part-on-hand-inventory(-test).
resource "google_storage_bucket_object" "inventory_risk_analysis_view_sql" {
  name         = "sql/inventory_risk_analysis_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_risk_analysis_view.sql"
  content_type = "text/plain"
}

# quality_turnaround_time_report — 2nd bq_view on
# plex-etl-quality-nonconformance(-test), added 2026-08-14. This one had been
# broken since that date, not just introduced by today's catch-up.
resource "google_storage_bucket_object" "quality_turnaround_time_view_sql" {
  name         = "sql/quality_turnaround_time_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_turnaround_time_view.sql"
  content_type = "text/plain"
}

# quality_deviation_report — 3rd bq_view on plex-etl-quality-nonconformance(-test),
# added 2026-08-19. See catalog/plex_quality_views_catalog.md "Deviations".
resource "google_storage_bucket_object" "quality_deviation_view_sql" {
  name         = "sql/quality_deviation_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_deviation_view.sql"
  content_type = "text/plain"
}

# 6 additional bq_view entries on the existing plex-etl(-test) [sales_orders]
# job — NetSuite parity reports, see docs/NETSUITE_REPORT_BUILD_PLAN.md.
resource "google_storage_bucket_object" "sales_orders_pending_approval_view_sql" {
  name         = "sql/sales_orders_pending_approval_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_pending_approval_view.sql"
  content_type = "text/plain"
}

# Added 2026-08-21 — "Orders Pending Approval by Sales Rep", a thin alias
# over sales_orders_pending_approval_view.sql (see that SQL file's header).
resource "google_storage_bucket_object" "sales_orders_pending_approval_by_rep_view_sql" {
  name         = "sql/sales_orders_pending_approval_by_rep_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_pending_approval_by_rep_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_pending_accounting_approval_view_sql" {
  name         = "sql/sales_orders_pending_accounting_approval_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_pending_accounting_approval_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_aging_view_sql" {
  name         = "sql/sales_orders_aging_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_aging_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_over_10k_view_sql" {
  name         = "sql/sales_orders_over_10k_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_over_10k_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_over_10k_bottles_view_sql" {
  name         = "sql/sales_orders_over_10k_bottles_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_over_10k_bottles_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_customers_by_rep_view_sql" {
  name         = "sql/sales_customers_by_rep_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_customers_by_rep_view.sql"
  content_type = "text/plain"
}

# Added 2026-09-22 — the Inside Sales roster behind the manual-data app's
# sales-goal dropdown. Rides the sales_orders pipeline; see
# reports/sql/sales_reps_view.sql for why the old "reps who sold something
# this month" list was the wrong source.
resource "google_storage_bucket_object" "sales_reps_view_sql" {
  name         = "sql/sales_reps_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_reps_view.sql"
  content_type = "text/plain"
}

# Added 2026-12-09 (Jennilyn) — every customer address with its ship-to /
# bill-to / remit-to flags. Rides the sales_orders pipeline.
resource "google_storage_bucket_object" "customer_addresses_view_sql" {
  name         = "sql/customer_addresses_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/customer_addresses_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_revenue_by_rep_view_sql" {
  name         = "sql/sales_revenue_by_rep_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_revenue_by_rep_view.sql"
  content_type = "text/plain"
}

# ── Quality Non-Conformance report — GCS config files ────────────────────────

resource "google_storage_bucket_object" "quality_nonconformance_config_prod" {
  name         = "reports/quality_nonconformance.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/quality_nonconformance.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_nonconformance_config_test" {
  name         = "test/quality_nonconformance.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/quality_nonconformance.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_nonconformance_view_sql" {
  name         = "sql/quality_nonconformance_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_nonconformance_view.sql"
  content_type = "text/plain"
}

# ── Quality Non-Conformance — prod (PlexProd, 2 PM UTC) ───────────────────────

resource "google_cloud_run_v2_job" "etl_quality_nonconformance" {
  name     = "plex-etl-quality-nonconformance"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/quality_nonconformance.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Quality Non-Conformance — test (PlexTest, 3 PM UTC) ───────────────────────

resource "google_cloud_run_v2_job" "etl_quality_nonconformance_test" {
  name     = "plex-etl-quality-nonconformance-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/quality_nonconformance.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_quality_nonconformance_test" {
  name        = "plex-quality-nonconformance-sync-test"
  description = "Triggers Plex to BigQuery quality non-conformance ETL job (test)"
  schedule    = "10 21 * * 1-5" # 9:10 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_quality_nonconformance_test.name}:run"
    body        = base64encode("{}")
    oauth_token { service_account_email = google_service_account.etl.email }
  }
}

# ── Part On-Hand Inventory report — GCS config files ──────────────────────────

resource "google_storage_bucket_object" "part_on_hand_inventory_config_prod" {
  name         = "reports/part_on_hand_inventory.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/part_on_hand_inventory.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_on_hand_inventory_config_test" {
  name         = "test/part_on_hand_inventory.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/part_on_hand_inventory.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_on_hand_inventory_view_sql" {
  name         = "sql/part_on_hand_inventory_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_on_hand_inventory_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "mfg_job_schedule_inventory_availability_view_sql" {
  name         = "sql/mfg_job_schedule_inventory_availability_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_schedule_inventory_availability_view.sql"
  content_type = "text/plain"
}

# Added 2026-09-11 — cycle counting. Warehouse_v_Cycle_Count does not exist on
# this tenant; the data lives under the Part module, so this rides the
# part_on_hand_inventory pipeline rather than getting a job of its own.
resource "google_storage_bucket_object" "part_cycle_count_view_sql" {
  name         = "sql/part_cycle_count_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_cycle_count_view.sql"
  content_type = "text/plain"
}

# Raw material container status changes (Jennilyn 2026-12-02, raw material testing TAT):
# reads raw_Part_v_Container_Change2, extracted by the part_on_hand_inventory pipeline.
resource "google_storage_bucket_object" "raw_material_container_status_changes_view_sql" {
  name         = "sql/raw_material_container_status_changes_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/raw_material_container_status_changes_view.sql"
  content_type = "text/plain"
}

# ── Part On-Hand Inventory — prod (PlexProd, 4 PM UTC) ────────────────────────

resource "google_cloud_run_v2_job" "etl_part_on_hand_inventory" {
  name     = "plex-etl-part-on-hand-inventory"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        # 2 GiB since 2026-12-02: raw_Part_v_Container_Change2 (~250K rows x 45 columns)
        # was killed for memory at the default 512 MiB while being written.
        resources {
          limits = {
            cpu    = "1"
            memory = "2Gi"
          }
        }
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/part_on_hand_inventory.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      # Raised 2026-10-27: the 6 PM Mountain batch runs slow most nights (slow Plex
      # reads or BigQuery uploads) and was cutting this job off. See CHANGELOG.
      timeout = "1200s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Part On-Hand Inventory — test (PlexTest, 5 PM UTC) ────────────────────────

resource "google_cloud_run_v2_job" "etl_part_on_hand_inventory_test" {
  name     = "plex-etl-part-on-hand-inventory-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        # 2 GiB since 2026-12-02: raw_Part_v_Container_Change2 (~250K rows x 45 columns)
        # was killed for memory at the default 512 MiB while being written.
        resources {
          limits = {
            cpu    = "1"
            memory = "2Gi"
          }
        }
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/part_on_hand_inventory.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_part_on_hand_inventory_test" {
  name        = "plex-part-on-hand-inventory-sync-test"
  description = "Triggers Plex to BigQuery part on-hand inventory ETL job (test)"
  schedule    = "30 21 * * 1-5" # 9:30 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_part_on_hand_inventory_test.name}:run"
    body        = base64encode("{}")
    oauth_token { service_account_email = google_service_account.etl.email }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Catch-up batch (2026-08-22): 6 bq_view SQL files pushed to GCS manually
# during the 2026-08-21 NetSuite-parity build (per that day's commit
# messages) but never given a matching google_storage_bucket_object resource
# here — the same 404-on-first-load gap the 2026-08-19 catch-up batch above
# fixed for a different 12 files. All 6 ride on an existing job's periodic
# run; no new Cloud Run job/scheduler needed.
resource "google_storage_bucket_object" "encap_daily_report_view_sql" {
  name         = "sql/encap_daily_report_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/encap_daily_report_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "blending_daily_report_view_sql" {
  name         = "sql/blending_daily_report_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/blending_daily_report_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "labeling_daily_report_view_sql" {
  name         = "sql/labeling_daily_report_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/labeling_daily_report_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "packaging_daily_report_view_sql" {
  name         = "sql/packaging_daily_report_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/packaging_daily_report_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_orders_rush_open_view_sql" {
  name         = "sql/sales_orders_rush_open_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_orders_rush_open_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_order_allocation_view_sql" {
  name         = "sql/sales_order_allocation_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_order_allocation_view.sql"
  content_type = "text/plain"
}

# bottling_job_schedule_report — new 9th bq_view on the existing
# plex-etl-work-orders(-test) job (see reports/work_orders.yaml). No new
# Cloud Run job/scheduler needed. See spreadsheets/bottling_job_schedule.md.
resource "google_storage_bucket_object" "bottling_job_schedule_view_sql" {
  name         = "sql/bottling_job_schedule_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/bottling_job_schedule_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "mfg_job_schedule_success_metrics_view_sql" {
  name         = "sql/mfg_job_schedule_success_metrics_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_schedule_success_metrics_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "mfg_job_schedule_fg_testing_pending_view_sql" {
  name         = "sql/mfg_job_schedule_fg_testing_pending_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_schedule_fg_testing_pending_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "mfg_job_schedule_gate_stats_view_sql" {
  name         = "sql/mfg_job_schedule_gate_stats_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_schedule_gate_stats_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "weekly_production_update_view_sql" {
  name         = "sql/weekly_production_update_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/weekly_production_update_view.sql"
  content_type = "text/plain"
}

# Work center OEE per day from Plex alone (2026-12-14, draft): status log + production + rates.
resource "google_storage_bucket_object" "workcenter_oee_daily_view_sql" {
  name         = "sql/workcenter_oee_daily_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/workcenter_oee_daily_view.sql"
  content_type = "text/plain"
}

# Production records with Plex's screens merged in while ODBC is frozen
# (OPEN_ITEMS D30, 2026-11-06). Every production report reads this view
# instead of raw_Part_v_Production; first bq_view in work_orders.yaml.
resource "google_storage_bucket_object" "part_production_current_view_sql" {
  name         = "sql/part_production_current_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_production_current_view.sql"
  content_type = "text/plain"
}

# ═══════════════════════════════════════════════════════════════════════════
# Purchasing Pending Requisitions — "Vox | Purchasing | Pending Order
# Requisitions" (NetSuite parity, customsearch2935). Scaffolded 2026-08-13,
# deployed 2026-08-22. Confirmed schema-only against vox.test.odbc.plex.com —
# the test tenant has zero real Requisition rows, so the Item_Key vs Part_Key
# join choice is unverified against real data (see reports/sql/
# purchasing_pending_requisitions_view.sql header). Reuses raw_Common_v_Supplier
# (purchasing_open_orders) and raw_Part_v_Part (sales_orders) — scheduled after
# both so those tables are already populated.
# ═══════════════════════════════════════════════════════════════════════════

# ── Purchasing Pending Requisitions report — GCS config files ───────────────

resource "google_storage_bucket_object" "purchasing_pending_requisitions_config_prod" {
  name         = "reports/purchasing_pending_requisitions.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/purchasing_pending_requisitions.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "purchasing_pending_requisitions_config_test" {
  name         = "test/purchasing_pending_requisitions.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/purchasing_pending_requisitions.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "purchasing_pending_requisitions_view_sql" {
  name         = "sql/purchasing_pending_requisitions_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/purchasing_pending_requisitions_view.sql"
  content_type = "text/plain"
}

# ── Purchasing Pending Requisitions — prod (PlexProd, 9:40 PM Mountain) ──────

resource "google_cloud_run_v2_job" "etl_purchasing_pending_requisitions" {
  name     = "plex-etl-purchasing-pending-requisitions"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/purchasing_pending_requisitions.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Purchasing Pending Requisitions — test (PlexTest, 9:50 PM Mountain) ──────

resource "google_cloud_run_v2_job" "etl_purchasing_pending_requisitions_test" {
  name     = "plex-etl-purchasing-pending-requisitions-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/purchasing_pending_requisitions.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  # Image is deliberately NOT managed by Terraform — deploy/cloudbuild.yaml
  # (or a manual `gcloud run jobs update --image=...`) owns the deployed
  # image tag for every plex-etl-* job. Terraform still declares an initial
  # image (local.etl_image: the reference job's live one) for first-time
  # creation, but ignores drift
  # on this field afterward — the standard split for "IaC owns resource
  # shape, CI/CD owns application version" (see HashiCorp's ignore_changes
  # docs). This is what stops a routine `terraform apply` from silently
  # reverting a job to a stale/different image.
  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_purchasing_pending_requisitions_test" {
  name        = "plex-purchasing-pending-requisitions-sync-test"
  description = "Triggers Plex to BigQuery purchasing pending requisitions ETL job (test)"
  schedule    = "50 21 * * 1-5" # 9:50 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_purchasing_pending_requisitions_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Open Quotes — "Vox | Open Quotes" (NetSuite parity). SQL/business rule
# built and schema-confirmed 2026-08-14/21, but discovered 2026-08-23 (while
# writing docs/reports/) to have NEVER been wired up to any Cloud Run job,
# scheduler, or GCS config — reports-list/sales.md incorrectly called it
# "Deployed." Deploying for real now. Sales_v_Quote had 0 real rows on the
# test tenant at confirmation time — logic is schema-confirmed, not yet
# checked against a real quote.
# ═══════════════════════════════════════════════════════════════════════════

# ── Open Quotes report — GCS config files ────────────────────────────────────

resource "google_storage_bucket_object" "sales_quotes_config_prod" {
  name         = "reports/sales_quotes.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sales_quotes.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_quotes_config_test" {
  name         = "test/sales_quotes.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/sales_quotes.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_quotes_open_view_sql" {
  name         = "sql/sales_quotes_open_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_quotes_open_view.sql"
  content_type = "text/plain"
}

# ── Open Quotes — prod (PlexProd, 10:00 PM Mountain) ─────────────────────────

resource "google_cloud_run_v2_job" "etl_sales_quotes" {
  name     = "plex-etl-sales-quotes"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/sales_quotes.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Open Quotes — test (PlexTest, 10:10 PM Mountain) ─────────────────────────

resource "google_cloud_run_v2_job" "etl_sales_quotes_test" {
  name     = "plex-etl-sales-quotes-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/sales_quotes.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_sales_quotes_test" {
  name        = "plex-sales-quotes-sync-test"
  description = "Triggers Plex to BigQuery Open Quotes ETL job (test)"
  schedule    = "10 22 * * 1-5" # 10:10 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_sales_quotes_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Open RMA's — "Vox | Open RMA's" (NetSuite parity). Same story as Open
# Quotes above: SQL/business rule built and schema-confirmed 2026-08-14/21,
# but discovered 2026-08-23 to have never been wired up. Sales_v_Return had
# 0 real rows on the test tenant at confirmation time.
# ═══════════════════════════════════════════════════════════════════════════

# ── Open RMA's report — GCS config files ─────────────────────────────────────

resource "google_storage_bucket_object" "sales_returns_config_prod" {
  name         = "reports/sales_returns.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sales_returns.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_returns_config_test" {
  name         = "test/sales_returns.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/sales_returns.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_returns_open_view_sql" {
  name         = "sql/sales_returns_open_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_returns_open_view.sql"
  content_type = "text/plain"
}

# ── Open RMA's — prod (PlexProd, 10:20 PM Mountain) ──────────────────────────

resource "google_cloud_run_v2_job" "etl_sales_returns" {
  name     = "plex-etl-sales-returns"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/sales_returns.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Open RMA's — test (PlexTest, 10:30 PM Mountain) ──────────────────────────

resource "google_cloud_run_v2_job" "etl_sales_returns_test" {
  name     = "plex-etl-sales-returns-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/sales_returns.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_sales_returns_test" {
  name        = "plex-sales-returns-sync-test"
  description = "Triggers Plex to BigQuery Open RMA's ETL job (test)"
  schedule    = "30 22 * * 1-5" # 10:30 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_sales_returns_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Approve Vendor Return Authorizations — "Quality | Approve Vendor Return
# Authorizations" (NetSuite parity). SQL/business rule built and
# schema-confirmed 2026-08-14, correctly marked "scaffolded, needs
# data-scientist input" in reports-list/supply-chain.md (unlike Open
# Quotes/Open RMA's, this one was never falsely claimed as deployed) but
# found 2026-08-23 to have zero Terraform/GCS footprint. Deploying now —
# the underlying data question (Approving/Approved flags are dead on every
# status) doesn't block shipping the status-exclusion proxy already used
# elsewhere in this pipeline.
# ═══════════════════════════════════════════════════════════════════════════

# ── Approve Vendor Return Authorizations — GCS config files ─────────────────

resource "google_storage_bucket_object" "quality_supplier_returns_config_prod" {
  name         = "reports/quality_supplier_returns.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/quality_supplier_returns.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_supplier_returns_config_test" {
  name         = "test/quality_supplier_returns.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/quality_supplier_returns.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_supplier_returns_pending_view_sql" {
  name         = "sql/quality_supplier_returns_pending_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_supplier_returns_pending_view.sql"
  content_type = "text/plain"
}

# ── Approve Vendor Return Authorizations — prod (PlexProd, 10:40 PM Mountain) ─

resource "google_cloud_run_v2_job" "etl_quality_supplier_returns" {
  name     = "plex-etl-quality-supplier-returns"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/quality_supplier_returns.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # Stage B of the probe rollout (2026-10-19): no Cloud Run task retry —
      # the dispatcher sends one follow-up probe 15 min after a failure instead.
      max_retries = 0
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Approve Vendor Return Authorizations — test (PlexTest, 10:50 PM Mountain) ─

resource "google_cloud_run_v2_job" "etl_quality_supplier_returns_test" {
  name     = "plex-etl-quality-supplier-returns-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/quality_supplier_returns.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_quality_supplier_returns_test" {
  name        = "plex-quality-supplier-returns-sync-test"
  description = "Triggers Plex to BigQuery Approve Vendor Return Authorizations ETL job (test)"
  schedule    = "50 22 * * 1-5" # 10:50 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_quality_supplier_returns_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Vox Nutrition Scorecard migration — new bq_view SQL, added 2026-09-01 ────
# No new Cloud Run jobs/schedulers: every view below is a new `bq_view`
# entry on an EXISTING pipeline's reports/*.yaml (sales_orders, work_orders,
# quality_nonconformance, inventory_activity, inventory_snapshot,
# part_on_hand_inventory — see those files' google_storage_bucket_object
# resources above for the prod/test config objects themselves, unchanged in
# shape by this addition). These SQL file objects just need to exist in GCS
# for the next scheduled run of each pipeline to pick them up. See
# score-card-reference/VOX_SCORECARD_PLEX_MIGRATION_MAP.md for the full
# per-view rationale and score-card tile mapping.

resource "google_storage_bucket_object" "sales_revenue_summary_view_sql" {
  name         = "sql/sales_revenue_summary_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_revenue_summary_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_order_value_by_status_view_sql" {
  name         = "sql/sales_order_value_by_status_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_order_value_by_status_view.sql"
  content_type = "text/plain"
}

# ── 2026-09-01 Emilio/Jennilyn meeting corrections (meetings-reference/Sep-1/) ──
# Shipping module views — see reports/sales_orders.yaml for the full story.

resource "google_storage_bucket_object" "shipping_revenue_report_sql" {
  name         = "sql/shipping_revenue_report.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/shipping_revenue_report.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "shipping_pending_revenue_view_sql" {
  name         = "sql/shipping_pending_revenue_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/shipping_pending_revenue_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "shipping_daily_report_view_sql" {
  name         = "sql/shipping_daily_report_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/shipping_daily_report_view.sql"
  content_type = "text/plain"
}

# ── Goals migration seam (2026-09-09). The resolver reads the Apps Script
# web app's table first and falls back to the spreadsheet ETL's table, and the
# v2_* goal views are generated copies of the originals that read it. Both
# generations ship side by side until the spreadsheet ETL is sunset; see
# scripts/gen_v2_goal_views.py.




resource "google_storage_bucket_object" "inventory_available_to_sell_view_sql" {
  name         = "sql/inventory_available_to_sell_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_available_to_sell_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "approaching_msl_view_sql" {
  name         = "sql/approaching_msl_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/approaching_msl_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_out_of_stock_view_sql" {
  name         = "sql/inventory_out_of_stock_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_out_of_stock_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_disposition_cost_view_sql" {
  name         = "sql/quality_disposition_cost_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_disposition_cost_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_cost_by_category_view_sql" {
  name         = "sql/quality_cost_by_category_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_cost_by_category_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "quality_fpy_by_area_month_view_sql" {
  name         = "sql/quality_fpy_by_area_month_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/quality_fpy_by_area_month_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "mfg_job_open_caps_view_sql" {
  name         = "sql/mfg_job_open_caps_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/mfg_job_open_caps_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "bottling_job_open_view_sql" {
  name         = "sql/bottling_job_open_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/bottling_job_open_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "bottling_job_open_with_orders_view_sql" {
  name         = "sql/bottling_job_open_with_orders_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/bottling_job_open_with_orders_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_valuation_total_view_sql" {
  name         = "sql/inventory_valuation_total_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_valuation_total_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_lot_detail_view_sql" {
  name         = "sql/inventory_lot_detail_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_lot_detail_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_avg_daily_usage_view_sql" {
  name         = "sql/inventory_avg_daily_usage_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_avg_daily_usage_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "inventory_top_quantity_view_sql" {
  name         = "sql/inventory_top_quantity_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/inventory_top_quantity_view.sql"
  content_type = "text/plain"
}

# ── 2026-09-04 buildable-now scorecard items ───────────────────────────────
# Everything the Sep 1 requirements meeting asked for that nothing was
# blocking. All five views reuse raw tables already being extracted — no new
# extractions[] entries, no new Plex ODBC calls. See
# score-card-reference/VOX_SCORECARD_PLEX_MIGRATION_MAP.md.

resource "google_storage_bucket_object" "sales_mtd_by_status_change_view_sql" {
  name         = "sql/sales_mtd_by_status_change_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_mtd_by_status_change_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_mtd_summary_view_sql" {
  name         = "sql/sales_mtd_summary_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_mtd_summary_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_revenue_run_rate_view_sql" {
  name         = "sql/sales_revenue_run_rate_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_revenue_run_rate_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "pipeline_plex_value_view_sql" {
  name         = "sql/pipeline_plex_value_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/pipeline_plex_value_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "production_monthly_by_workcenter_group_view_sql" {
  name         = "sql/production_monthly_by_workcenter_group_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/production_monthly_by_workcenter_group_view.sql"
  content_type = "text/plain"
}

# ── 2026-09-04 goal-vs-actual views ───────────────────────────────────────
# These three read `scorecard_goals`, a maintained BigQuery table fed from a
# Google Sheet by an Apps Script (deploy/goals_sheet_to_bigquery.gs). That
# table is NOT managed by Terraform and NOT created by the ETL — it was
# created by hand in both datasets 2026-09-04. If it is ever dropped, these
# three views stop being creatable; the DDL to rebuild it is in
# docs/reports/scorecard_goals.md.

resource "google_storage_bucket_object" "scorecard_goals_resolved_view_sql" {
  name         = "sql/scorecard_goals_resolved_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/scorecard_goals_resolved_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "revenue_vs_goal_view_sql" {
  name         = "sql/revenue_vs_goal_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/revenue_vs_goal_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "sales_vs_goal_view_sql" {
  name         = "sql/sales_vs_goal_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/sales_vs_goal_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "production_vs_goal_view_sql" {
  name         = "sql/production_vs_goal_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/production_vs_goal_view.sql"
  content_type = "text/plain"
}


# ═══════════════════════════════════════════════════════════════════════════
# LABEL DESIGN QUEUE — added 2026-09-12
#
# The pipeline's configs and SQL shipped 2026-09-11 with no Cloud Run job or
# scheduler behind them, so `label_design_report` had never been created and
# the job had never run at all. This block is the missing half.
#
# HOURLY ON WEEKDAYS — not the single overnight run every other pipeline uses.
# This is an operational queue the labeling team works from, so it refreshes
# every hour from 5 AM to 5 PM Mountain (Jennilyn, 2026-10-01 — the team
# starts at 5). Each run is probe-gated: a cycle with nothing new in Plex
# costs one small fingerprint query and stops, so the hourly cadence is cheap.
#
# MONDAY TO FRIDAY (Emilio, 2026-10-02 — closes OPEN_ITEMS L9). An earlier
# version of this block ran all seven days, reasoning that orders are entered
# over the weekend and a weekday-only refresh would hand the team a two-day-
# stale queue on Monday morning. The 5 AM start is what retired that argument:
# Monday's first run sweeps up everything entered over the weekend before the
# team arrives, so nobody waits on a stale queue. Weekend orders simply do not
# reach the board until Monday 5 AM, which is the intended behaviour while
# nobody works the queue at weekends. If that changes, change it back here —
# all three schedules below must move together.
# ═══════════════════════════════════════════════════════════════════════════

resource "google_storage_bucket_object" "label_design_config_prod" {
  name         = "reports/label_design.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/label_design.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "label_design_config_test" {
  name         = "test/label_design.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/label_design.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "label_design_view_sql" {
  name         = "sql/label_design_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/label_design_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "label_design_push_latency_view_sql" {
  name         = "sql/label_design_push_latency_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/label_design_push_latency_view.sql"
  content_type = "text/plain"
}

# ── Label Design queue — prod (PlexProd, 9:30 AM & 1:30 PM Mountain, daily) ─

resource "google_cloud_run_v2_job" "etl_label_design" {
  name     = "plex-etl-label-design"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/label_design.yaml"
        }
        # After a run that extracted, start the Monday push straight away
        # (2026-10-22), so a new order reaches the board minutes after the
        # probe sees it. A start that fails turns the run partial, and the
        # next probe runs again. See POST_RUN_JOB in main.py.
        env {
          name  = "POST_RUN_JOB"
          value = google_cloud_run_v2_job.label_design_push.name
        }
        # Plex's REST API as a third source (2026-11-20): before reading ODBC,
        # ask the API for Label Design lines that neither ODBC nor the last
        # screen read has, and start a releases-only screen read if there is
        # one (weekdays 5:00 AM-5:50 PM MT). Prod only. plex_api_releases.py.
        env {
          name  = "API_SCREENS_TRIGGER"
          value = "1"
        }
        # Its own scheduler, not the dispatcher, starts this job, so it reads
        # the dispatcher's outage breaker itself (2026-10-27): while Plex is
        # down it ends as a silent `skipped` instead of a failed connect
        # every 15 minutes. See OUTAGE_BREAKER_TABLE in main.py.
        env {
          name  = "OUTAGE_BREAKER_TABLE"
          value = "PlexOps.etl_dispatch_log"
        }
        env {
          name  = "GCP_REGION"
          value = var.gcp_region
        }
        # Hourly behind the change probe (reports/label_design.yaml): a mail on
        # every run that found something would be noise. A partial or failed
        # run still mails; a clean one is recorded in `job_run_log` and
        # `probe_log` instead. See EMAIL_MODE in main.py.
        env {
          name  = "EMAIL_MODE"
          value = "on_error"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # 0 since 2026-10-29 (audit A5): a retry of a failed connect hit Plex twice
      # per run during an outage. The next 15-minute run is the retry.
      max_retries = 0
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# EVERY 15 MINUTES since 2026-10-22 (hourly from 2026-10-01), which is only
# affordable because of the change probe in reports/label_design.yaml: a run
# whose probe fingerprint matches the last clean run's skips all 15
# extractions in seconds. Only a new order, line or release changes the
# fingerprint. A run that extracts starts the Monday push itself
# (POST_RUN_JOB). 5:00 AM - 5:45 PM Mountain (Jennilyn, 2026-10-01 — the
# team starts at 5). The days are NOT
# settled: it still runs weekends, pending an answer (OPEN_ITEMS L9).
resource "google_cloud_scheduler_job" "etl_label_design" {
  name        = "plex-label-design-sync"
  description = "Triggers Plex to BigQuery Label Design queue ETL job (every 15 min, probe-gated)"
  schedule    = "*/15 5-17 * * 1-5" # every 15 min 5:00 AM - 5:45 PM Mountain, Mon-Fri — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_label_design.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# NO RETRY TRIGGER for Label Design (both were removed 2026-10-01). The probe
# replaced it: a fingerprint is stored as 'applied' only after a clean run, so
# a failed or partial run leaves the reference where it was and the next hourly
# probe sees a difference and runs again — within the hour, instead of at 9:45
# PM. (The retry trigger had never produced a single run anyway — OPEN_ITEMS
# D2.) The test pipelines' `-retry` schedulers were removed 2026-11-12 (cost cuts).

# ── Label Design queue — test (PlexTest, 9:40 AM & 1:40 PM Mountain, daily) ─

resource "google_cloud_run_v2_job" "etl_label_design_test" {
  name     = "plex-etl-label-design-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/label_design.yaml"
        }
        # Hourly behind the change probe (reports/label_design.yaml): a mail on
        # every run that found something would be noise. A partial or failed
        # run still mails; a clean one is recorded in `job_run_log` and
        # `probe_log` instead. See EMAIL_MODE in main.py.
        env {
          name  = "EMAIL_MODE"
          value = "on_error"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      max_retries = 1
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_label_design_test" {
  name        = "plex-label-design-sync-test"
  description = "Triggers Plex to BigQuery Label Design queue ETL job (test, hourly, probe-gated)"
  schedule    = "5 5-17 * * 1-5" # hourly at :05, 5 AM - 5 PM Mountain, Mon-Fri — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region
  paused      = true # 2026-11-12 (save money): it ran ~10 times a weekday against the prod view; run it by hand when testing

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_label_design_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# LABEL DESIGN → MONDAY PUSH — added 2026-09-24
#
# Replaces the Sheet + Apps Script hop (deploy/archive/label_design_sync/). Same image
# as the ETL, different command: `python -m label_design_service.push` reads
# `label_design_report` and creates one Monday item per new order + part,
# deduped on an LCR hash written into the item itself. Every attempt is
# audited in `<dataset>.label_design_push_log` (created by the job).
#
# SCHEDULED 30 MINUTES AFTER THE ETL, not chained to it. The ETL's worst case
# is two 600s attempts (max_retries = 1), so +30 min always reads a view this
# cycle refreshed, and a failed ETL can't take the push down with it — the
# push just re-reads the last good view, and dedupe makes that harmless.
#
# HOURLY since 2026-10-01, behind its own gate: push.py counts the view rows
# whose LCR the audit table has never seen and returns before reading the
# Monday API key or paging the board when that count is 0. So an hour with no
# new orders costs one small BigQuery query and no Monday calls at all.
#
# TEST ONLY FOR NOW: PlexTest → "Plex Import" (18432111755), Ashley's review
# copy of Design & QA. There is deliberately no prod job yet — Plex prod has
# no Label Design releases until the 19 Oct cutover, and which board prod
# pushes to (Design & QA itself, or this one) hasn't been decided.
#
# BOARD SINCE 2026-10-27: "Plex Import Test" (18437236736), for test and prod.
# "Plex Import" is sunset. A board move carries a status value across by the
# label's COLOUR, not its name (tested 2026-10-27), and its labels' colours did
# not match Design & QA's: Bottle Material arrived blank, Medium as Normal, some
# Reason Codes as other codes. The new board's status labels were recoloured to
# Design & QA's. A label added to one board must get the same colour on the
# other. push.py dedupes against the push log for EVERY board, so nothing
# already pushed to "Plex Import" is pushed again.
# ═══════════════════════════════════════════════════════════════════════════

# Value added by hand, never in state:
#   printf '%s' "$TOKEN" | gcloud secrets versions add monday-api-key --data-file=- --project=voxdatalake
resource "google_secret_manager_secret" "monday_api_key" {
  secret_id = "monday-api-key"
  replication {
    auto {}
  }
}

# The TEST push (plex-etl-label-design-push-test + plex-label-design-push-sync-test,
# paused since the 2026-10-19 cutover) was removed 2026-10-27: it pointed at the
# team's live board, so it could never run, and the push now also edits Design &
# QA's status labels. Test a push with DRY_RUN=1 against PlexTest instead.

# ── Label Design push — PRODUCTION (built dormant, 2026-10-08) ────────────────
# Stood up ahead of cutover so the whole prod path exists and gets images from
# Cloud Build, but it is DELIBERATELY NOT RELEASED: the scheduler below is
# `paused = true`, so nothing fires on its own. It reads the PROD view
# (var.bq_dataset) and writes to the SAME "Plex Import" board the test push
# uses (18432111755) — the board the team moved to for good. While prod is
# paused there is no test/prod duplication; at cutover, pause the TEST push
# scheduler and un-pause this one, and prod takes over the same board.
#
# Mirrored label_design_push_test (removed 2026-10-27) except the dataset;
# max_retries = 0: an automatic repeat of a run that tripped the new-row alarm
# is exactly what the alarm is there to stop.
resource "google_cloud_run_v2_job" "label_design_push" {
  name     = "plex-etl-label-design-push"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        args  = ["python", "-m", "label_design_service.push"]
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "MONDAY_BOARD_ID"
          value = "18437236736"
        }
        env {
          name  = "MONDAY_GROUP_TITLE"
          value = "New from Plex"
        }
        # Design & QA: the board the team moves items to. Its status label
        # colours are the reference (labels.py); the push adds a label it lacks.
        env {
          name  = "MOVE_TO_BOARD_ID"
          value = "18395121955"
        }
        env {
          name  = "SECRET_MONDAY_API_KEY"
          value = google_secret_manager_secret.monday_api_key.secret_id
        }
        # Problem emails (push.py "EMAIL", 2026-10-27): same settings and
        # recipients as the ETL jobs; at most one email a day per problem.
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
      }
      max_retries = 0
      timeout     = "900s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "label_design_push" {
  name        = "plex-label-design-push-sync"
  description = "End-of-day sweep: pushes any Label Design rows (PlexProd) still missing from the Plex Import Test Monday board"
  # ONE SWEEP A DAY since 2026-10-22 (hourly at :35 before). Each ETL run that
  # extracts now starts this job itself (POST_RUN_JOB), so the sweep only
  # catches a push that failed. 6:05 PM is after the last 5:45 PM run and its
  # push, so two pushes never run at once (they would both create the item).
  schedule  = "5 18 * * 1-5" # 6:05 PM Mountain, Mon-Fri
  time_zone = var.scheduler_time_zone
  region    = var.gcp_region

  # RELEASED 2026-10-19 (cutover). Before the first scheduled run, the board
  # had been emptied, and a dry run showed 38 new items and no hand-typed
  # duplicates.
  paused = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.label_design_push.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Label Design repair — RETIRED 2026-10-27 ─────────────────────────────────
# plex-etl-label-design-repair and plex-label-design-repair-sync (2026-10-22)
# refilled the pushed columns a "Plex Import" -> Design & QA move left blank.
# Removed when the push moved to "Plex Import Test", whose label colours match
# Design & QA's (a move matches status labels by colour; see the push header). Code: git history of
# label_design_service/repair.py; CHANGELOG 2026-10-27.

# ===========================================================================
# PLEX REST API -> BIGQUERY LANDING — Cloud Function (Gen 2)
# Added 2026-10-12 as Cloud Run job, pivoted to Cloud Function 2026-10-13.
#
# The ODBC ETL is for heavy processes (ODBC driver, large extractions). This
# is a lightweight near-real-time pull: stdlib HTTP + BigQuery client, no ODBC,
# no Docker image, deployed as a single Python file via `gcloud functions deploy`.
# Pioneer for future API-based reports.
#
# Source: deploy/plex_api_function/ (main.py + requirements.txt)
#
# Deploy (from the repo root):
#   gcloud functions deploy plex-api-extract-test \
#     --gen2 --runtime=python312 --region=us-central1 \
#     --source=deploy/plex_api_function \
#     --entry-point=plex_api_extract \
#     --trigger-http --no-allow-unauthenticated \
#     --service-account=<etl SA email> \
#     --timeout=540 --memory=512Mi \
#     --set-env-vars="GCP_PROJECT=voxdatalake,BQ_DATASET=PlexTest,PLEX_API_BASE=https://test.connect.plex.com,SECRET_PLEX_API_CONSUMER_KEY=plex-api-consumer-key,SECRET_PLEX_API_CONSUMER_SECRET=plex-api-consumer-secret" \
#     --project=voxdatalake
#
# Secrets (values added by hand, never in state):
#   printf '%s' "$KEY"    | gcloud secrets versions add plex-api-consumer-key    --data-file=- --project=voxdatalake
#   printf '%s' "$SECRET" | gcloud secrets versions add plex-api-consumer-secret --data-file=- --project=voxdatalake
#
# NO SCHEDULER yet: run by hand. Once shapes are confirmed, add a
# google_cloud_scheduler_job here pointing at the function URL.
# ===========================================================================
resource "google_secret_manager_secret" "plex_api_consumer_key" {
  secret_id = "plex-api-consumer-key"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret" "plex_api_consumer_secret" {
  secret_id = "plex-api-consumer-secret"
  replication {
    auto {}
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Audit - Part Info and Routing — added 2026-10-19. Rebuilds the Plex stored
# procedure Audit - Part_Info_and_Routing (Shannon Hadley) from 14 raw tables;
# the join runs in BigQuery (reports/sql/part_info_routing_view.sql).
# Part_v_Approved_Workcenter (~65k rows) is pulled in keyset pages (page_key).
#
# Nightly for now, 11:00 PM prod / 11:10 PM test (after the 10:50 PM end of the
# cascade). Phase 2 of docs/PROBE_BUILD_PLAN.md moves the PROD job onto the
# dispatcher (1/6/11 PM probe + 4 AM full) and removes its scheduler. No
# -retry schedulers: the probe is the retry.
# ═══════════════════════════════════════════════════════════════════════════

resource "google_storage_bucket_object" "part_routing_config_prod" {
  name         = "reports/part_routing.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/part_routing.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_routing_config_test" {
  name         = "test/part_routing.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/part_routing.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_info_routing_view_sql" {
  name         = "sql/part_info_routing_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_info_routing_view.sql"
  content_type = "text/plain"
}

# Third view (2026-10-19): Vox Nutrition Item List with Shelf Life Details.
resource "google_storage_bucket_object" "part_shelf_life_view_sql" {
  name         = "sql/part_shelf_life_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_shelf_life_view.sql"
  content_type = "text/plain"
}

# Second view on the same pipeline (2026-10-19): the wContainerType procedure.
resource "google_storage_bucket_object" "part_info_routing_container_view_sql" {
  name         = "sql/part_info_routing_container_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_info_routing_container_view.sql"
  content_type = "text/plain"
}

# ── Part Info and Routing — prod (PlexProd, 11:00 PM Mountain) ──────────────

resource "google_cloud_run_v2_job" "etl_part_routing" {
  name     = "plex-etl-part-routing"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/part_routing.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # No Cloud Run task retry and no -retry scheduler (probe rollout decision,
      # 2026-10-19): an immediate re-run usually repeats the same error.
      max_retries = 0
      # Raised 2026-10-27: the 6 PM Mountain batch runs slow most nights (slow Plex
      # reads or BigQuery uploads) and was cutting this job off. See CHANGELOG.
      timeout = "1200s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Part Info and Routing — test (PlexTest, 11:10 PM Mountain) ──────────────

resource "google_cloud_run_v2_job" "etl_part_routing_test" {
  name     = "plex-etl-part-routing-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/part_routing.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        env {
          name  = "EMAIL_ROLE"
          value = "middle"
        }
      }
      # No Cloud Run task retry and no -retry scheduler (probe rollout decision,
      # 2026-10-19): an immediate re-run usually repeats the same error.
      max_retries = 0
      timeout     = "900s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_part_routing_test" {
  name        = "plex-part-routing-sync-test"
  description = "Triggers Plex to BigQuery Part Info and Routing ETL job (test)"
  schedule    = "10 23 * * 1-5" # 11:10 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_part_routing_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# Part Lot — added 2026-10-21 (Jennilyn). Two views from 22 raw tables:
# part_lot_attribute_specs_report (the Part Lot Attributes screen for every
# active part) and part_lot_inheritance_report (the Lot Management box).
# Four tables are 250k-325k rows and are pulled in keyset pages (page_key),
# hence the 1800s timeout instead of part_routing's 900s.
#
# PROD has no Cloud Scheduler job: it runs from PlexOps.etl_schedule through
# the dispatcher (rows added by SQL after the first deploy, see
# docs/reports/part_lot_inheritance_report.md). Test keeps its own nightly
# scheduler, 11:20 PM, after part_routing's 11:10 PM.
# ═══════════════════════════════════════════════════════════════════════════

resource "google_storage_bucket_object" "part_lot_config_prod" {
  name         = "reports/part_lot.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/part_lot.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_lot_config_test" {
  name         = "test/part_lot.yaml"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/test/part_lot.yaml"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_lot_attribute_specs_view_sql" {
  name         = "sql/part_lot_attribute_specs_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_lot_attribute_specs_view.sql"
  content_type = "text/plain"
}

resource "google_storage_bucket_object" "part_lot_inheritance_view_sql" {
  name         = "sql/part_lot_inheritance_view.sql"
  bucket       = google_storage_bucket.report_configs.name
  source       = "${path.module}/../reports/sql/part_lot_inheritance_view.sql"
  content_type = "text/plain"
}

# ── Part Lot — prod (PlexProd; run times are rows in PlexOps.etl_schedule) ──

resource "google_cloud_run_v2_job" "etl_part_lot" {
  name     = "plex-etl-part-lot"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/reports/part_lot.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
      }
      # No Cloud Run task retry and no -retry scheduler (probe rollout decision,
      # 2026-10-19): an immediate re-run usually repeats the same error.
      max_retries = 0
      # Raised 2026-10-27: the 6 PM Mountain batch runs slow most nights (slow Plex
      # reads or BigQuery uploads) and was cutting this job off. See CHANGELOG.
      timeout = "2400s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# ── Part Lot — test (PlexTest, 11:20 PM Mountain) ──────────────────────────

resource "google_cloud_run_v2_job" "etl_part_lot_test" {
  name     = "plex-etl-part-lot-test"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset_test
        }
        env {
          name  = "BQ_TABLE"
          value = var.bq_table
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host_test
        }
        env {
          name  = "PLEX_PORT"
          value = "19995"
        }
        env {
          name  = "PLEX_SERVER_DATASOURCE"
          value = "ReportDataSource"
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        env {
          name  = "PLEX_DSN"
          value = var.plex_dsn
        }
        env {
          name  = "SECRET_ODBC_USER"
          value = var.secret_odbc_user
        }
        env {
          name  = "SECRET_ODBC_PASSWORD"
          value = var.secret_odbc_password
        }
        env {
          name  = "SECRET_COMPANY_CODE"
          value = var.secret_company_code
        }
        env {
          name  = "REPORT_CONFIG_GCS_PATH"
          value = "gs://${var.report_configs_bucket}/test/part_lot.yaml"
        }
        env {
          name  = "PLEX_VIEW"
          value = var.plex_view
        }
        env {
          name  = "PLEX_FILTER"
          value = var.plex_filter
        }
        env {
          name  = "PLEX_DATE_COL"
          value = var.plex_date_col
        }
        env {
          name  = "METADATA_TABLE"
          value = var.metadata_table
        }
        env {
          name  = "BACKFILL_MINUTES"
          value = tostring(var.backfill_minutes)
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "REPORT_SUBJECT"
          value = var.report_subject
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        env {
          name  = "COMPANY_NAME"
          value = var.company_name
        }
        # Batch emails (main.py EMAIL_ROLE): the nightly test cascade mails only
        # at its ends: "first" on the first job by cron time, "last" (the digest)
        # on the last; every other test job is "middle". Moving a test cron
        # means moving these two.
        env {
          name  = "EMAIL_ROLE"
          value = "last"
        }
      }
      # No Cloud Run task retry and no -retry scheduler (probe rollout decision,
      # 2026-10-19): an immediate re-run usually repeats the same error.
      max_retries = 0
      timeout     = "1800s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "etl_part_lot_test" {
  name        = "plex-part-lot-sync-test"
  description = "Triggers Plex to BigQuery Part Lot ETL job (test)"
  schedule    = "20 23 * * 1-5" # 11:20 PM Mountain, Mon-Fri (test cascade weekdays only, 11-12) — see scheduler_time_zone
  time_zone   = var.scheduler_time_zone
  region      = var.gcp_region

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.etl_part_lot_test.name}:run"
    body        = base64encode("{}")

    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ═══════════════════════════════════════════════════════════════════════════
# ETL DISPATCHER — probe rollout phase 2 (docs/PROBE_BUILD_PLAN.md), 2026-10-19
#
# The prod schedule moves from per-job Cloud Scheduler crons into a TABLE,
# PlexOps.etl_schedule, so times change with a SQL UPDATE instead of a deploy.
# Cloud Scheduler cannot read BigQuery, so one scheduler calls the dispatcher
# (a Gen 2 Cloud Function) every 5 minutes; it starts the jobs whose slot has
# come, with RUN_MODE=probe|full, and sends ONE follow-up probe 15 minutes after
# a failed or partial run. Every start is a row in PlexOps.etl_dispatch_log.
#
# STAGED. Stage A: the dataset, tables and dispatcher, prod rows seeded
# disabled (deploy/etl_dispatcher/seed_schedule.sql). Stage B (live, see the
# note below): prod rows enabled, prod nightly + -retry schedulers removed,
# prod max_retries = 0.
#
# The function is deployed with gcloud, like the Plex API extractor (no
# archive provider, no image). From the repo root:
#   gcloud functions deploy etl-dispatcher \
#     --gen2 --runtime=python312 --region=us-central1 \
#     --source=deploy/etl_dispatcher --entry-point=dispatch \
#     --trigger-http --no-allow-unauthenticated \
#     --service-account=<etl SA email> \
#     --timeout=300 --memory=512Mi --max-instances=1 \
#     --set-env-vars=GCP_PROJECT=voxdatalake,OPS_DATASET=PlexOps \
#     --project=voxdatalake
# --max-instances=1: two overlapping ticks must not race; the slot key in the
# dispatch log makes a repeat harmless, but one instance makes it impossible.
# The ETL service account already holds roles/run.invoker project-wide, which
# covers invoking a Gen 2 function, so no extra binding is needed.
# ORDER: deploy the function BEFORE running deploy.sh, or this scheduler gets a
# 404 every 5 minutes until it exists. Keep --max-instances=1 and --timeout=300
# on every redeploy: they are only in this command.
# ═══════════════════════════════════════════════════════════════════════════

# STAGE B (2026-10-19): the 13 prod nightly schedulers and the 12 prod -retry
# schedulers are REMOVED — prod runs only when the dispatcher starts it from
# PlexOps.etl_schedule (enabled the same day), and a failed run gets one
# follow-up probe 15 min later instead of a 9:45 PM retry. Prod jobs have
# max_retries = 0. Test jobs keep their nightly scheduler and -retry.

resource "google_bigquery_dataset" "ops" {
  dataset_id                 = "PlexOps"
  location                   = var.bq_location
  description                = "ETL operations: the prod run schedule and the dispatcher's log. Not report data."
  delete_contents_on_destroy = false
}

# One row per job per time. Edit with SQL; the dispatcher reads it every 5 min.
resource "google_bigquery_table" "etl_schedule" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "etl_schedule"
  deletion_protection = true
  description         = "Prod ETL run times (America/Denver). mode: probe | full. See docs/OPERATIONS.md § ETL schedule."

  schema = jsonencode([
    { name = "job_name", type = "STRING", mode = "REQUIRED", description = "Cloud Run job, e.g. plex-etl-sales-orders" },
    { name = "run_time", type = "STRING", mode = "REQUIRED", description = "HH:MM, America/Denver wall clock" },
    { name = "mode", type = "STRING", mode = "REQUIRED", description = "probe (skip if unchanged) or full (always extract)" },
    { name = "enabled", type = "BOOL", mode = "REQUIRED" },
    { name = "note", type = "STRING", mode = "NULLABLE" },
    { name = "updated_by", type = "STRING", mode = "NULLABLE" },
    { name = "updated_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "days", type = "STRING", mode = "NULLABLE", description = "all | weekdays | weekends (America/Denver); NULL = all. Since 2026-11-12 weekends run only a 04:xx probe and the 23:xx probe." },
  ])
}

# One row per start, written by the dispatcher; the job fills outcome/finished_at.
resource "google_bigquery_table" "etl_dispatch_log" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "etl_dispatch_log"
  deletion_protection = true
  description         = "Every job start by the ETL dispatcher, and how it ended."

  schema = jsonencode([
    { name = "dispatch_id", type = "STRING", mode = "REQUIRED" },
    { name = "job_name", type = "STRING", mode = "REQUIRED" },
    { name = "mode", type = "STRING", mode = "REQUIRED" },
    { name = "reason", type = "STRING", mode = "REQUIRED", description = "schedule | follow-up | canary | recovery | external; inert alert rows (outcome alert): screens-alert, stale-alert, login-alert" },
    { name = "scheduled_for", type = "TIMESTAMP", mode = "NULLABLE", description = "the schedule slot (UTC); NULL for a follow-up" },
    { name = "followup_of", type = "STRING", mode = "NULLABLE", description = "dispatch_id of the failed run this follows up" },
    { name = "dispatched_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "execution_name", type = "STRING", mode = "NULLABLE" },
    { name = "outcome", type = "STRING", mode = "NULLABLE", description = "success | partial | failed | skipped | skipped-busy | lost | dispatch-failed | succeeded-unrecorded; NULL while running" },
    { name = "finished_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "detail", type = "STRING", mode = "NULLABLE" },
  ])
}

# Is Plex ODBC stable again? One row, read by reports that switch to the live
# Plex screens while ODBC is down (docs/PLEX_SCREEN_EXTRACTION.md, D30).
# "Bad" = a held slot, a lost run, a run that failed to connect or died
# (execution failed/cancelled), or a run still open after 2 h. Stable = at
# least 2 clean runs (success/skipped) since the last bad one, the first of
# them 6+ hours ago. Connection health only: a frozen copy can connect, so
# each report adds its own data check. Backtested 2026-11-06: false from
# 11-04 13:00 MT throughout the outage.
resource "google_bigquery_table" "odbc_health" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "odbc_health"
  deletion_protection = false
  description         = "One row: is Plex ODBC stable (2+ clean runs over 6+ h since the last failure)? From etl_dispatch_log."

  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH log AS (
        SELECT job_name, outcome, dispatched_at, finished_at, detail
        FROM `${var.gcp_project}.${google_bigquery_dataset.ops.dataset_id}.${google_bigquery_table.etl_dispatch_log.table_id}`
        WHERE dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
      ),
      bad AS (
        SELECT MAX(COALESCE(finished_at, dispatched_at)) AS last_bad_at
        FROM log
        WHERE outcome IN ('held-outage', 'lost')
           OR (outcome = 'failed'
               AND (STARTS_WITH(IFNULL(detail, ''), 'ODBC connection failed')
                    OR STARTS_WITH(IFNULL(detail, ''), 'execution failed or was cancelled')))
           OR (outcome IS NULL AND dispatched_at < TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 HOUR))
      ),
      ok AS (
        SELECT MIN(l.finished_at) AS stable_since, MAX(l.finished_at) AS last_ok_at, COUNT(*) AS ok_runs
        FROM log l CROSS JOIN bad b
        WHERE l.outcome IN ('success', 'skipped')
          AND l.dispatched_at > IFNULL(b.last_bad_at, TIMESTAMP '1970-01-01')
      )
      SELECT
        b.last_bad_at,
        o.stable_since,
        o.last_ok_at,
        o.ok_runs,
        ROUND(TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), o.stable_since, MINUTE) / 60, 1) AS stable_hours,
        IFNULL(o.stable_since <= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 6 HOUR)
               AND o.ok_runs >= 2, FALSE) AS odbc_stable
      FROM bad b CROSS JOIN ok o
    SQL
  }
}

resource "google_cloud_scheduler_job" "etl_dispatcher" {
  name        = "plex-etl-dispatcher"
  description = "Every 5 minutes: start the ETL jobs due in PlexOps.etl_schedule (docs/PROBE_BUILD_PLAN.md)"
  schedule    = "*/5 * * * *"
  time_zone   = "America/Denver"
  region      = var.gcp_region

  # A tick is idempotent (slot key in the dispatch log), so a retry is safe.
  retry_config {
    retry_count = 1
  }
  # Longer than the function's 300 s timeout, so a slow tick is not cut off
  # and retried while it is still working (the default is 180 s).
  attempt_deadline = "320s"

  http_target {
    http_method = "POST"
    uri         = "https://${var.gcp_region}-${var.gcp_project}.cloudfunctions.net/etl-dispatcher"

    oidc_token {
      service_account_email = google_service_account.etl.email
      audience              = "https://${var.gcp_region}-${var.gcp_project}.cloudfunctions.net/etl-dispatcher"
    }
  }
}

# Weekly snapshots of the BigQuery-only tables (no Plex source, no copy in git) into
# voxdatalake.Backups, 90-day expiry. backup_snapshots.sql finds the tables (since 12-03).
# Monday 06:00 UTC, as the ETL service account (project-wide dataEditor + jobUser).
resource "google_bigquery_data_transfer_config" "backup_snapshots_weekly" {
  display_name         = "backup_snapshots_weekly"
  location             = "US"
  data_source_id       = "scheduled_query"
  schedule             = "every monday 06:00"
  service_account_name = google_service_account.etl.email
  params = {
    query = file("${path.module}/backup_snapshots.sql")
  }
}

# Daily history of every view / table / routine definition in the project (since 2026-12-03),
# into voxdatalake.Backups.object_definitions (a row only when something changed; no expiry).
# Covers the console-built views (VoxScorecardsLive) whose SQL was only copied by hand from a
# laptop (scripts/backup_custom_views.py). Read-only on every dataset but Backups.
# 12:00 UTC = 5 AM MT. The watchdog's `backups` check reads object_definitions_runs.
resource "google_bigquery_data_transfer_config" "backup_definitions_daily" {
  display_name         = "backup_definitions_daily"
  location             = "US"
  data_source_id       = "scheduled_query"
  schedule             = "every day 12:00"
  service_account_name = google_service_account.etl.email
  params = {
    query = file("${path.module}/backup_definitions.sql")
  }
}

# Daily history of gross vs netted component demand (docs/BOM_DEMAND_NETTING.md), so
# Jennilyn can trend both. 13:00 UTC = after the 4 AM MT full prod run. The query
# creates PlexProd.msl_demand_daily if missing and replaces today's rows, so a re-run
# is safe. Same service account as the backup query.
resource "google_bigquery_data_transfer_config" "msl_demand_daily" {
  display_name         = "msl_demand_daily"
  location             = "US"
  data_source_id       = "scheduled_query"
  schedule             = "every day 13:00"
  service_account_name = google_service_account.etl.email
  params = {
    query = file("${path.module}/msl_demand_daily.sql")
  }
}

# Monthly usage per part (Jennilyn, 2026-11-10): what production consumed through the BOM,
# same method as approaching_msl_report (docs/reports/part_usage_monthly.md). 1st of the
# month 13:30 UTC = after the 4 AM MT full prod run; records the PREVIOUS month. Creates
# PlexProd.part_usage_monthly if missing and replaces that month's rows, so a re-run is safe.
# Same service account as the backup query.
# The measurement behind part_usage_monthly AND the month-to-date view (one definition, so
# they always agree): usage per part for one month, days counted through yesterday.
resource "google_bigquery_routine" "part_usage_for_month" {
  dataset_id      = google_bigquery_dataset.plex.dataset_id
  routine_id      = "part_usage_for_month"
  routine_type    = "TABLE_VALUED_FUNCTION"
  language        = "SQL"
  description     = "Usage per part for one calendar month (MSL method), through yesterday. docs/reports/part_usage_monthly.md"
  definition_body = file("${path.module}/part_usage_for_month.sql")
  arguments {
    name      = "target_month"
    data_type = jsonencode({ typeKind = "DATE" })
  }
}

# The current month so far (Jennilyn, 2026-11-10: "a version that updates throughout the
# month"): the same function for this month, through yesterday, so it moves every day as the
# ETL loads production. Empty on the 1st (no complete day yet). Same columns as the table.
resource "google_bigquery_table" "part_usage_month_to_date" {
  dataset_id          = google_bigquery_dataset.plex.dataset_id
  table_id            = "part_usage_month_to_date"
  deletion_protection = false
  description         = "Usage per part for the current month so far (through yesterday), same method and columns as part_usage_monthly."
  view {
    use_legacy_sql = false
    query          = "SELECT * FROM `${var.gcp_project}.${google_bigquery_dataset.plex.dataset_id}.${google_bigquery_routine.part_usage_for_month.routine_id}`(DATE_TRUNC(CURRENT_DATE('America/Denver'), MONTH))"
  }
}

resource "google_bigquery_data_transfer_config" "part_usage_monthly" {
  depends_on           = [google_bigquery_routine.part_usage_for_month]
  display_name         = "part_usage_monthly"
  location             = "US"
  data_source_id       = "scheduled_query"
  schedule             = "1 of month 13:30"
  service_account_name = google_service_account.etl.email
  params = {
    query = file("${path.module}/part_usage_monthly.sql")
  }
}

# ══ Screens reconciliation, watchdog and Google-side alerts (2026-11-10) ═══════
# After Plex ODBC served frozen data on 11-10 while every run succeeded, and an
# audit found the weekly backup and the manual-data push failing silently.
# Runbooks: docs/PLEX_SCREEN_EXTRACTION.md "Reconciliation (cloud job)" and
# docs/OPERATIONS.md "Watchdog and screen reconciliation".

locals {
  # Google Monitoring mails this address directly (not SendGrid), so an alert
  # still arrives when our code, our schedulers or SendGrid are down.
  ops_alert_email = trimspace(split(",", var.report_to_emails)[0])
}

# Every screen record read by scripts/screen_recon.py, every 4 hours (30 days).
resource "google_bigquery_table" "screen_snapshot" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "screen_snapshot"
  deletion_protection = false
  description         = "Plex screen records read every 4 h by plex-live-screens (scripts/screen_recon.py). 30-day partitions."
  time_partitioning {
    type          = "DAY"
    field         = "fetch_started_at"
    expiration_ms = 2592000000
  }
  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED" },
    { name = "screen", type = "STRING", mode = "REQUIRED", description = "releases | production | history | revenue" },
    { name = "record_key", type = "STRING", mode = "REQUIRED" },
    { name = "row_hash", type = "STRING", mode = "REQUIRED", description = "hash of the compared measures" },
    { name = "event_time", type = "TIMESTAMP", mode = "NULLABLE", description = "record/ship time when the screen has one" },
    { name = "fetch_started_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "payload", type = "STRING", mode = "NULLABLE", description = "the compared measures, JSON" },
  ])
}

# One row per screen per run (every 4 h): the verdict on ODBC.
resource "google_bigquery_table" "screen_recon" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "screen_recon"
  deletion_protection = true
  description         = "Hourly Plex screens vs ODBC vs BigQuery verdict per screen (scripts/screen_recon.py)."
  time_partitioning {
    type  = "DAY"
    field = "run_started_at"
  }
  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED" },
    { name = "screen", type = "STRING", mode = "REQUIRED" },
    { name = "run_started_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "fetch_started_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "fetch_ok", type = "BOOLEAN", mode = "NULLABLE" },
    { name = "fetch_error", type = "STRING", mode = "NULLABLE" },
    { name = "screen_rows", type = "INT64", mode = "NULLABLE" },
    { name = "fetch_seconds", type = "FLOAT64", mode = "NULLABLE", description = "how long the screen read took" },
    { name = "screenshots", type = "INT64", mode = "NULLABLE", description = "screenshots saved for this screen (bucket in plex_login_log docs)" },
    { name = "prev_screen_rows", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_ok", type = "BOOLEAN", mode = "NULLABLE" },
    { name = "odbc_error", type = "STRING", mode = "NULLABLE" },
    { name = "odbc_rows", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_max_key", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_max_time", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "compared", type = "INT64", mode = "NULLABLE" },
    { name = "excluded_recent", type = "INT64", mode = "NULLABLE" },
    { name = "missing_tail", type = "INT64", mode = "NULLABLE" },
    { name = "missing_hole", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_extra", type = "INT64", mode = "NULLABLE" },
    { name = "status_diff", type = "INT64", mode = "NULLABLE" },
    { name = "value_diff", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_newer", type = "INT64", mode = "NULLABLE" },
    { name = "bq_missing", type = "INT64", mode = "NULLABLE" },
    { name = "odbc_lag_min", type = "FLOAT64", mode = "NULLABLE", description = "age of the oldest screen record or edit ODBC lacks" },
    { name = "bq_modified_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "verdict", type = "STRING", mode = "NULLABLE", description = "current | behind | diverged | odbc_unreachable | pipeline_behind | screens_failed" },
    { name = "detail", type = "STRING", mode = "NULLABLE", description = "JSON: why + first examples" },
    { name = "tolerance_min", type = "INT64", mode = "NULLABLE" },
    { name = "grace_min", type = "INT64", mode = "NULLABLE" },
    { name = "live_action", type = "STRING", mode = "NULLABLE" },
    { name = "alert", type = "STRING", mode = "NULLABLE", description = "the alert kind mailed by this run, if any" },
    { name = "recorded_at", type = "TIMESTAMP", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_table" "screen_recon_diff" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "screen_recon_diff"
  deletion_protection = false
  description         = "Each screen vs ODBC difference found by scripts/screen_recon.py (up to 500 per screen per run). 90 days."
  time_partitioning {
    type          = "DAY"
    field         = "recorded_at"
    expiration_ms = 7776000000
  }
  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED" },
    { name = "screen", type = "STRING", mode = "REQUIRED" },
    { name = "record_key", type = "STRING", mode = "REQUIRED" },
    { name = "kind", type = "STRING", mode = "REQUIRED", description = "missing_tail | missing_hole | odbc_extra | status_diff | value_diff | bq_missing" },
    { name = "field", type = "STRING", mode = "NULLABLE" },
    { name = "screen_value", type = "STRING", mode = "NULLABLE" },
    { name = "odbc_value", type = "STRING", mode = "NULLABLE" },
    { name = "event_time", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "first_seen_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "odbc_updated_at", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "age_min", type = "FLOAT64", mode = "NULLABLE" },
    { name = "recorded_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

# Which report groups read the Plex screens now. Read by label_design_report,
# shipping_revenue_report and part_production_current (their live_switch), by
# main.py (no ODBC alert while the screens are in use) and by screen_recon.py.
# Live after ONE bad verdict among a screen's last 2 runs (failed reads ignored),
# back to ODBC after 2 clean runs (8 h at the 4-hourly schedule). 2 = RECON_CLEAN_RUNS
# in the job. Production is not compared (Emilio, 2026-11-10): no row, never live.
resource "google_bigquery_table" "live_source" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "live_source"
  deletion_protection = false
  description         = "Per report group: is ODBC behind the Plex screens (odbc_behind), and does the report take rows from the screens (use_live)? From screen_recon. Since 2026-11-11 Label Design always combines (use_live TRUE), revenue never switches."
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH screen_groups AS (
        SELECT 'label_design' AS report_group, 'releases' AS screen UNION ALL
        SELECT 'revenue', 'history' UNION ALL
        SELECT 'revenue', 'revenue'
      ),
      runs AS (
        SELECT screen, run_started_at, verdict, odbc_lag_min,
               ROW_NUMBER() OVER (PARTITION BY screen ORDER BY run_started_at DESC) AS rn
        FROM `${var.gcp_project}.${google_bigquery_dataset.ops.dataset_id}.${google_bigquery_table.screen_recon.table_id}`
        WHERE verdict IS NOT NULL AND verdict != 'screens_failed'
          AND run_started_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 DAY)
      )
      SELECT
        g.report_group,
        IFNULL(LOGICAL_OR(r.verdict IN ('behind', 'diverged', 'odbc_unreachable')), FALSE) AS odbc_behind,
        -- 2026-11-11: label_design always takes the lines ODBC lacks from the screens
        -- (label_design_view.sql); revenue is not time critical (Jennilyn), never switches.
        g.report_group = 'label_design' AS use_live,
        MAX(r.run_started_at) AS last_run_at,
        MAX(IF(r.rn = 1, r.odbc_lag_min, NULL)) AS latest_lag_min,
        STRING_AGG(DISTINCT IF(r.rn = 1, CONCAT(r.screen, ': ', r.verdict), NULL)
                   ORDER BY IF(r.rn = 1, CONCAT(r.screen, ': ', r.verdict), NULL)) AS latest_verdicts  -- ordered since 12-02 (was random)
      FROM screen_groups g
      LEFT JOIN runs r ON r.screen = g.screen AND r.rn <= 2
      GROUP BY g.report_group
    SQL
  }
}

# Every Plex web login by the screens job (first and re-logins), success or not.
resource "google_bigquery_table" "plex_login_log" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "plex_login_log"
  deletion_protection = true
  description         = "Plex web logins by plex-live-screens: time, user, ok, error, seconds, screenshot (gs://<project>-plex-screenshots)."
  time_partitioning {
    type  = "DAY"
    field = "attempted_at"
  }
  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED" },
    { name = "attempted_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "reason", type = "STRING", mode = "NULLABLE", description = "first | re-login (session ended mid-screen)" },
    { name = "user", type = "STRING", mode = "NULLABLE" },
    { name = "ok", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "error", type = "STRING", mode = "NULLABLE" },
    { name = "seconds", type = "FLOAT64", mode = "NULLABLE" },
    { name = "final_url", type = "STRING", mode = "NULLABLE" },
    { name = "screenshot", type = "STRING", mode = "NULLABLE" },
    { name = "job", type = "STRING", mode = "NULLABLE" },
    { name = "execution", type = "STRING", mode = "NULLABLE" },
  ])
}

# Screenshots of every login and screen read by plex-live-screens, by Mountain date
# and time: plex-screens/YYYY/MM/DD/HHMM-MT_<run>/NN_<what>.png. Kept 365 days.
resource "google_storage_bucket" "plex_screenshots" {
  name                        = "${var.gcp_project}-plex-screenshots"
  location                    = "US"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  lifecycle_rule {
    condition {
      age = 365
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket_iam_member" "etl_screenshots_writer" {
  bucket = google_storage_bucket.plex_screenshots.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.etl.email}"
}

resource "google_bigquery_table" "watchdog_log" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "watchdog_log"
  deletion_protection = false
  description         = "Every watchdog check result, every 30 min (watchdog.py). 90 days."
  time_partitioning {
    type          = "DAY"
    field         = "checked_at"
    expiration_ms = 7776000000
  }
  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED" },
    { name = "checked_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "check_id", type = "STRING", mode = "REQUIRED" },
    { name = "ok", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "detail", type = "STRING", mode = "NULLABLE" },
    { name = "alerted", type = "BOOLEAN", mode = "NULLABLE" },
  ])
}

# Plex web login for the screens job. Versions are added by hand (never in git):
#   printf '%s' "$VALUE" | gcloud secrets versions add plex-portal-password --data-file=-
resource "google_secret_manager_secret" "plex_portal_username" {
  secret_id = "plex-portal-username"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret" "plex_portal_password" {
  secret_id = "plex-portal-password"
  replication {
    auto {}
  }
}

# The watchdog lists schedulers and jobs; the screens job lists push executions.
resource "google_project_iam_member" "etl_watch_roles" {
  for_each = toset(["roles/cloudscheduler.viewer", "roles/run.viewer"])
  project  = var.gcp_project
  role     = each.value
  member   = "serviceAccount:${google_service_account.etl.email}"
}

# backup_snapshots_weekly creates snapshots with an expiry, which needs
# bigquery.tables.deleteSnapshot on Backups; it failed on 10-27, 11-02 and 11-09.
resource "google_bigquery_dataset_iam_member" "etl_backups_owner" {
  dataset_id = "Backups"
  role       = "roles/bigquery.dataOwner"
  member     = "serviceAccount:${google_service_account.etl.email}"
}

resource "google_cloud_run_v2_job" "live_screens" {
  name     = "plex-live-screens"
  location = var.gcp_region

  template {
    parallelism = 1
    task_count  = 1
    template {
      service_account = google_service_account.etl.email
      # Cloud Build replaces this with the screens image (Dockerfile.screens).
      containers {
        image = local.etl_image
        args  = ["python", "scripts/screen_recon.py"]
        resources {
          limits = {
            cpu    = "2"
            memory = "4Gi"
          }
        }
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "BQ_DATASET"
          value = var.bq_dataset
        }
        env {
          name  = "OUTPUT_MODE"
          value = "bigquery"
        }
        env {
          name  = "PLEX_HOST"
          value = var.plex_host
        }
        env {
          name  = "PLEX_ODBC_USER"
          value = var.plex_odbc_user_gcp
        }
        env {
          name  = "SECRET_ACCESS_TOKEN"
          value = google_secret_manager_secret.access_token_gcp.secret_id
        }
        # Secret NAMES; screen_recon.py reads them at run time (a value_source ref to a
        # secret with no version yet would stop the job from being created).
        env {
          name  = "SECRET_PLEX_PORTAL_USERNAME"
          value = google_secret_manager_secret.plex_portal_username.secret_id
        }
        env {
          name  = "SECRET_PLEX_PORTAL_PASSWORD"
          value = google_secret_manager_secret.plex_portal_password.secret_id
        }
        env {
          name  = "RECON_LAG_TOLERANCE_MIN"
          value = "300"
        }
        env {
          name  = "RECON_ALERT_LAG_MIN"
          value = "360"
        }
        env {
          name  = "RECON_REVENUE_ALERT_LAG_MIN"
          value = "720"
        }
        env {
          name  = "RECON_CLEAN_RUNS"
          value = "2"
        }
        env {
          name  = "SCREENSHOT_BUCKET"
          value = google_storage_bucket.plex_screenshots.name
        }
        # Failed Plex logins are mailed on their own, to this address only.
        env {
          name  = "LOGIN_ALERT_EMAILS"
          value = local.ops_alert_email
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
      }
      max_retries = 0
      timeout     = "2700s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "live_screens" {
  name        = "plex-live-screens-sync"
  description = "Every 4 h: Plex screens (Label Design, revenue, shipments) vs ODBC; Label Design takes lines ODBC lacks from the screens (scripts/screen_recon.py)"
  schedule    = "20 1,5,9,13,17,21 * * 1-5" # just after ODBC's ~4-hourly refreshes (11-11); weekdays (11-12)
  time_zone   = "America/Denver"
  region      = var.gcp_region
  paused      = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.live_screens.name}:run"
    body        = base64encode("{}")
    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# 2026-11-12 (save money): weekends read the three screens 3 times a day, not 6. Gaps stay
# at 8 h, inside the 9 h recon-heartbeat alert; the watchdog allows 9 h on weekends.
resource "google_cloud_scheduler_job" "live_screens_weekend" {
  name        = "plex-live-screens-weekend-sync"
  description = "Saturday and Sunday 05:20, 13:20, 21:20 MT: Plex screens vs ODBC (scripts/screen_recon.py)"
  schedule    = "20 5,13,21 * * 0,6"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  paused      = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.live_screens.name}:run"
    body        = base64encode("{}")
    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# 2026-11-11: the Label Design releases screen hourly on weekday working hours, so a
# new order reaches Monday within the hour (label_design_view.sql takes the lines ODBC
# lacks from it). Skips 9, 13 and 17, when the 4-hourly run (just after ODBC's refreshes) reads all three screens.
resource "google_cloud_scheduler_job" "live_screens_releases" {
  name        = "plex-live-screens-releases-sync"
  description = "Weekdays hourly 6:20 AM-5:20 PM MT: the Label Design releases screen only (RECON_ONLY=releases)"
  schedule    = "20 6,7,8,10,11,12,14,15,16 * * 1-5"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  paused      = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.live_screens.name}:run"
    body = base64encode(jsonencode({
      overrides = {
        containerOverrides = [{
          env = [{ name = "RECON_ONLY", value = "releases" }]
        }]
      }
    }))
    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# Every email any job sends (email_utils._send), read by the watchdog's morning digest (2026-12-01).
resource "google_bigquery_table" "email_log" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "email_log"
  deletion_protection = false
  description         = "One row per email sent by any ETL, screens or watchdog job (email_utils._send). Feeds the 7 AM morning digest. 180 days."
  time_partitioning {
    type          = "DAY"
    field         = "sent_at"
    expiration_ms = 15552000000
  }
  schema = jsonencode([
    { name = "sent_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "job_name", type = "STRING", mode = "NULLABLE" },
    { name = "environment", type = "STRING", mode = "NULLABLE" },
    { name = "kind", type = "STRING", mode = "NULLABLE" },
    { name = "subject", type = "STRING", mode = "NULLABLE" },
    { name = "needs_action", type = "BOOLEAN", mode = "NULLABLE" },
    { name = "to_emails", type = "STRING", mode = "NULLABLE" },
    { name = "from_email", type = "STRING", mode = "NULLABLE" },
    { name = "sendgrid_status", type = "INT64", mode = "NULLABLE" },
    { name = "error", type = "STRING", mode = "NULLABLE" },
    { name = "body_text", type = "STRING", mode = "NULLABLE" },
  ])
}

resource "google_cloud_run_v2_job" "watchdog" {
  name     = "plex-etl-watchdog"
  location = var.gcp_region

  template {
    template {
      service_account = google_service_account.etl.email
      containers {
        image = local.etl_image
        args  = ["python", "watchdog.py"]
        env {
          name  = "GCP_PROJECT"
          value = var.gcp_project
        }
        env {
          name  = "DIGEST_TO_EMAILS"
          value = var.digest_to_emails
        }
        env {
          name  = "GCP_REGION"
          value = var.gcp_region
        }
        env {
          name  = "SENDGRID_ENABLED"
          value = var.sendgrid_enabled
        }
        env {
          name  = "REPORT_FROM_EMAIL"
          value = var.report_from_email
        }
        env {
          name  = "REPORT_TO_EMAILS"
          value = var.report_to_emails
        }
        env {
          name  = "SECRET_SENDGRID_KEY"
          value = var.secret_sendgrid_key
        }
        # The DR project (scripts/dr/setup_dr.sh, since 12-03). Empty = not set up, check skipped.
        env {
          name  = "DR_PROJECT"
          value = var.dr_project
        }
      }
      max_retries = 0
      timeout     = "600s"
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

resource "google_cloud_scheduler_job" "watchdog" {
  name        = "plex-etl-watchdog-sync"
  description = "Weekdays every 30 min: check that every part of the ETL ran and its data is current (watchdog.py)"
  schedule    = "10,40 * * * 1-5"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  paused      = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.watchdog.name}:run"
    body        = base64encode("{}")
    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# 2026-11-12 (save money): hourly on weekends; the 90 min heartbeat alert still holds.
resource "google_cloud_scheduler_job" "watchdog_weekend" {
  name        = "plex-etl-watchdog-weekend-sync"
  description = "Saturday and Sunday hourly: the watchdog (watchdog.py)"
  schedule    = "10 * * * 0,6"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  paused      = false

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/jobs/${google_cloud_run_v2_job.watchdog.name}:run"
    body        = base64encode("{}")
    oauth_token {
      service_account_email = google_service_account.etl.email
    }
  }
}

# ── Google Monitoring: alerts that do not depend on our code or SendGrid ──────
resource "google_monitoring_notification_channel" "ops_email" {
  display_name = "Plex ETL operations (email)"
  type         = "email"
  labels = {
    email_address = local.ops_alert_email
  }
}

resource "google_logging_metric" "watchdog_heartbeat" {
  name   = "plex_watchdog_heartbeat"
  filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"plex-etl-watchdog\" AND textPayload:\"watchdog heartbeat\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_logging_metric" "recon_heartbeat" {
  name   = "plex_recon_heartbeat"
  filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"plex-live-screens\" AND textPayload:\"recon heartbeat\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_logging_metric" "email_failures" {
  name   = "plex_email_failures"
  filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name:\"plex-\" AND (textPayload:\"Failed to send\" OR textPayload:\"SendGrid config incomplete\" OR textPayload:\"Could not fetch SendGrid\" OR textPayload:\"email failed\")"
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_logging_metric" "task_timeouts" {
  name   = "plex_task_timeouts"
  filter = "resource.type=\"cloud_run_job\" AND resource.labels.job_name:\"plex-\" AND textPayload:\"maximum timeout\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_monitoring_alert_policy" "watchdog_silent" {
  display_name          = "Plex ETL watchdog stopped"
  combiner              = "OR"
  notification_channels = [google_monitoring_notification_channel.ops_email.id]
  documentation {
    content = "No watchdog heartbeat for 90 min: plex-etl-watchdog or its scheduler is not running, so nothing checks the ETL. docs/OPERATIONS.md, Watchdog."
  }
  conditions {
    display_name = "no watchdog heartbeat in 90 min"
    condition_absent {
      filter   = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.watchdog_heartbeat.name}\" AND resource.type=\"cloud_run_job\""
      duration = "5400s"
      aggregations {
        alignment_period   = "600s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
}

resource "google_monitoring_alert_policy" "recon_silent" {
  display_name          = "Plex screens reconciliation stopped"
  combiner              = "OR"
  notification_channels = [google_monitoring_notification_channel.ops_email.id]
  documentation {
    content = "No heartbeat from plex-live-screens for 9 h (it runs every 4 h): nothing compares ODBC with the Plex screens. docs/PLEX_SCREEN_EXTRACTION.md, Reconciliation."
  }
  conditions {
    display_name = "no recon heartbeat in 9 h"
    condition_absent {
      filter   = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.recon_heartbeat.name}\" AND resource.type=\"cloud_run_job\""
      duration = "32400s"
      aggregations {
        alignment_period   = "600s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
}

resource "google_monitoring_alert_policy" "email_failures" {
  display_name          = "Plex ETL emails failing"
  combiner              = "OR"
  notification_channels = [google_monitoring_notification_channel.ops_email.id]
  documentation {
    content = "A Plex ETL job could not send its email (SendGrid key, config or service). Our own alerts may not be arriving."
  }
  conditions {
    display_name = "email send failures"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.email_failures.name}\" AND resource.type=\"cloud_run_job\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period     = "3600s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }
  alert_strategy {
    auto_close = "86400s"
  }
}

resource "google_monitoring_alert_policy" "task_timeouts" {
  display_name          = "Plex ETL runs killed by timeout"
  combiner              = "OR"
  notification_channels = [google_monitoring_notification_channel.ops_email.id]
  documentation {
    content = "More than 3 Plex ETL runs killed by their task timeout in an hour. A killed run sends no email of its own."
  }
  conditions {
    display_name = "task timeouts > 3 per hour"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.task_timeouts.name}\" AND resource.type=\"cloud_run_job\""
      comparison      = "COMPARISON_GT"
      threshold_value = 3
      duration        = "0s"
      aggregations {
        alignment_period     = "3600s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }
  alert_strategy {
    auto_close = "86400s"
  }
}

# ── Which source each report reads, and how current it is (2026-11-10) ─────────
# One row per (dataset, report group). data_source applies the same rule as the
# views' live_switch: 'live' only in PlexProd, while live_source.use_live AND the
# group's live table(s) were loaded in the last 5 h; otherwise 'odbc'.
# data_as_of: when the screens were read (live), or the newest change ODBC had
# delivered into the raw tables (odbc), in Plex's Mountain clock (odbc_loaded_at: when
# the ETL last rewrote the group's raw table; the label shows both). So a frozen ODBC
# copy shows as an old data_as_of even while every run succeeds (the 11-10 case).
# Every report built on label_design_report / shipping_revenue_report /
# part_production_current carries these two columns from here; Looker can show
# this view as a banner. Does not depend on any ETL-created view.
#
# Since 2026-12-02 the expensive part is stored, not recomputed per read: the MAX over the
# raw tables, their load times and the live_* read times are in data_freshness_facts,
# rebuilt by PlexOps.refresh_data_freshness(ds) whenever an input table changed (main.py
# after a write, screen_recon after a load, the watchdog every pass as a safety net). The
# view reads facts + live_source: 20 MiB per read instead of 150 MiB (15 tables at
# BigQuery's 10 MiB minimum each), on ~2,200 reads a week. Same columns, same rules; the
# parts that depend on "now" (the 5 h / 3 h windows, the +10 min cap) stay in the view.
resource "google_bigquery_table" "data_freshness_facts" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "data_freshness_facts"
  deletion_protection = false
  description         = "Stored inputs of PlexOps.data_freshness, rebuilt by PlexOps.refresh_data_freshness(ds) when a raw/live input table changes. Do not edit by hand: CALL the procedure."
  schema = jsonencode([
    { name = "dataset", type = "STRING", mode = "REQUIRED" },
    { name = "report_group", type = "STRING", mode = "REQUIRED" },
    { name = "raw_table", type = "STRING", mode = "NULLABLE" },
    { name = "odbc_ns", type = "INT64", mode = "NULLABLE", description = "Newest change in the group's raw table(s), Plex wall-clock nanoseconds" },
    { name = "odbc_loaded_at", type = "TIMESTAMP", mode = "NULLABLE", description = "When the ETL last rewrote raw_table" },
    { name = "screens_read_at", type = "TIMESTAMP", mode = "NULLABLE", description = "MAX(loaded_at) of the group's live_* table(s) (PlexProd)" },
    { name = "inputs_modified_at", type = "TIMESTAMP", mode = "NULLABLE", description = "Newest last_modified_time of the input tables when these facts were computed" },
    { name = "refreshed_at", type = "TIMESTAMP", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_routine" "refresh_data_freshness" {
  dataset_id      = google_bigquery_dataset.ops.dataset_id
  routine_id      = "refresh_data_freshness"
  routine_type    = "PROCEDURE"
  language        = "SQL"
  description     = "Rebuild data_freshness_facts for one dataset (PlexProd | PlexTest) if any input table changed since the last rebuild; otherwise returns after a metadata check."
  definition_body = templatefile("${path.module}/refresh_data_freshness.sql", { project = var.gcp_project })
  arguments {
    name      = "ds"
    data_type = jsonencode({ typeKind = "STRING" })
  }
  depends_on = [google_bigquery_table.data_freshness_facts]
}

resource "google_bigquery_table" "data_freshness" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "data_freshness"
  deletion_protection = false
  description         = "Per dataset and report group: which source the reports read (odbc | live) and how current that data is."
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH joined AS (
        SELECT
          f.dataset,
          f.report_group,
          -- capped at now + 10 min: a hand-typed future date must not look fresh
          IF(f.odbc_ns > 0, LEAST(TIMESTAMP(DATETIME(TIMESTAMP_MICROS(DIV(f.odbc_ns, 1000))), 'America/Denver'),
                                  TIMESTAMP_ADD(CURRENT_TIMESTAMP(), INTERVAL 10 MINUTE)), NULL) AS odbc_data_as_of,
          f.odbc_loaded_at,
          IF(f.dataset = 'PlexProd', f.screens_read_at, NULL) AS screens_read_at,
          -- whole group on the screens: dormant since 11-11 (revenue never switches;
          -- Label Design combines, see screens_fill_in)
          f.dataset = 'PlexProd' AND f.report_group != 'label_design'
            AND IFNULL(ls.use_live, FALSE)
            AND IFNULL(f.screens_read_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 5 HOUR), FALSE) AS on_screens,
          -- Label Design: ODBC lines plus the lines only the screens have (read < 3 h ago)
          f.dataset = 'PlexProd' AND f.report_group = 'label_design'
            AND IFNULL(f.screens_read_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 3 HOUR), FALSE) AS screens_fill_in,
          IF(f.dataset = 'PlexProd', ls.latest_lag_min, NULL) AS odbc_lag_min,
          IF(f.dataset = 'PlexProd', ls.latest_verdicts, NULL) AS latest_verdicts,
          IF(f.dataset = 'PlexProd', ls.last_run_at, NULL) AS last_check_at
        FROM `${var.gcp_project}.${google_bigquery_dataset.ops.dataset_id}.${google_bigquery_table.data_freshness_facts.table_id}` f
        LEFT JOIN `${var.gcp_project}.${google_bigquery_dataset.ops.dataset_id}.${google_bigquery_table.live_source.table_id}` ls
          ON ls.report_group = f.report_group
      )
      SELECT
        dataset,
        report_group,
        IF(on_screens, 'live', 'odbc') AS data_source,
        IF(on_screens, screens_read_at, odbc_data_as_of) AS data_as_of,
        IF(on_screens,
           CONCAT('Plex screens, read ', FORMAT_TIMESTAMP('%m-%d %H:%M MT', screens_read_at, 'America/Denver')),
           CONCAT(COALESCE(CONCAT('ODBC, loaded ', FORMAT_TIMESTAMP('%m-%d %H:%M', odbc_loaded_at, 'America/Denver'),
                                  ', newest change ', FORMAT_TIMESTAMP('%m-%d %H:%M MT', odbc_data_as_of, 'America/Denver')),
                           'ODBC, no data'),
                  IF(screens_fill_in,
                     CONCAT('; new lines from Plex screens, read ',
                            FORMAT_TIMESTAMP('%m-%d %H:%M MT', screens_read_at, 'America/Denver')), ''))) AS data_label,
        odbc_data_as_of,
        odbc_loaded_at,
        screens_read_at,
        odbc_lag_min,
        latest_verdicts,
        last_check_at,
        screens_fill_in
      FROM joined
    SQL
  }
}


# ── Picking & staging app (2026-11-20, docs/PICKING_STAGING_APP.md) ─────────────
#
# Cloud Run service `picking-app`, deployed by deploy/picking_app/deploy.sh (gcloud), not
# here: it sits behind IAP (company Google sign-in), and Cloud Run's built-in IAP
# (`gcloud run deploy --iap`) is not in the pinned google provider (~> 5.40). Same reason
# the Cloud Functions above are deployed with gcloud. The script also grants who may open it
# (roles/iap.httpsResourceAccessor) and creates the working-hours keep-warm scheduler
# `picking-app-warm`. It runs as the ETL service account (Plex secrets, BigQuery, the
# screenshots bucket, where the saved Plex session is kept under picking-app/).
# What Terraform owns: the IAP API (above) and the move log below.

# One row per move attempt from the app: who asked (IAP user), what, from, to, Plex's
# answer and the location read back. Plex records every move as gcp.odbc.vox, so this
# table is the only record of which person asked.
resource "google_bigquery_table" "picking_move_log" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "picking_move_log"
  deletion_protection = true
  description         = "Picking & staging app: every container move attempt (who asked, serial, from, to, Plex's answer, location read back). docs/PICKING_STAGING_APP.md"
  time_partitioning {
    type  = "DAY"
    field = "at"
  }
  schema = jsonencode([
    { name = "at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "env", type = "STRING", mode = "NULLABLE", description = "test | prod (Plex environment)" },
    { name = "requested_by", type = "STRING", mode = "NULLABLE", description = "IAP user email (the person who clicked)" },
    { name = "set_no", type = "STRING", mode = "NULLABLE" },
    { name = "job_no", type = "STRING", mode = "NULLABLE" },
    { name = "serial", type = "STRING", mode = "NULLABLE" },
    { name = "moved_as", type = "STRING", mode = "NULLABLE", description = "the serial, or the LP when the whole pallet moved in one call; NULL when not sent to Plex" },
    { name = "from_location", type = "STRING", mode = "NULLABLE" },
    { name = "to_location", type = "STRING", mode = "NULLABLE" },
    { name = "ok", type = "BOOLEAN", mode = "NULLABLE", description = "Plex said success AND the API read it back at to_location" },
    { name = "message", type = "STRING", mode = "NULLABLE" },
    { name = "verified_location", type = "STRING", mode = "NULLABLE" },
    { name = "left_pallet", type = "STRING", mode = "NULLABLE", description = "LP the container left (moved alone off a partly ticked pallet)" },
    # 2026-11-23: review dialog + full audit trail, enough for deploy/picking_app/restore_moves.py to undo any move
    { name = "event", type = "STRING", mode = "NULLABLE", description = "preview | cancelled | move | refused | restore (NULL = before 2026-11-23, a move)" },
    { name = "batch_id", type = "STRING", mode = "NULLABLE", description = "one review (plan) = one batch; restore rows use restore-<batch>" },
    { name = "part_id", type = "STRING", mode = "NULLABLE" },
    { name = "part_no", type = "STRING", mode = "NULLABLE" },
    { name = "lp_before", type = "STRING", mode = "NULLABLE", description = "pallet (LP) the container was on before" },
    { name = "status_before", type = "STRING", mode = "NULLABLE" },
    { name = "qty_before", type = "FLOAT", mode = "NULLABLE" },
    { name = "before_json", type = "STRING", mode = "NULLABLE", description = "the container's full live API record before the move" },
    { name = "after_json", type = "STRING", mode = "NULLABLE", description = "the container's full live API record after the move" },
    { name = "plan_json", type = "STRING", mode = "NULLABLE", description = "the reviewed plan item (preview rows)" },
    { name = "plex_request", type = "STRING", mode = "NULLABLE", description = "exact payload sent to Plex's Move Container request" },
    { name = "plex_response", type = "STRING", mode = "NULLABLE", description = "Plex's raw answer (first 4000 characters)" },
    { name = "plex_status", type = "INTEGER", mode = "NULLABLE" },
    { name = "plex_ms", type = "INTEGER", mode = "NULLABLE" },
    { name = "user_agent", type = "STRING", mode = "NULLABLE" },
    { name = "revision", type = "STRING", mode = "NULLABLE", description = "Cloud Run revision that made the row" },
  ])
}

# ── Picking tracker (2026-12-01): picks assigned and tracked, no moves (docs/PICKING_TRACKER.md) ──
# Append-only: every change to a pick is one row, `env` test or prod. Each app (Cloud Run picking-app = test,
# picking-app-prod = production; one instance each) reads only its env and folds the
# rows into each pick's state in memory and writes a row BEFORE applying a change.
resource "google_bigquery_table" "pick_events" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "pick_events"
  deletion_protection = true
  description         = "Picking tracker: every change to a pick (create, assign, select containers, item done/short, cancel...). Append-only; the app folds it into each pick's state. docs/PICKING_TRACKER.md"
  time_partitioning {
    type  = "DAY"
    field = "event_at"
  }
  clustering = ["pick_id"]
  schema = jsonencode([
    { name = "event_id", type = "STRING", mode = "REQUIRED", description = "unique id of this row" },
    { name = "event_at", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "env", type = "STRING", mode = "NULLABLE", description = "Plex environment the app read: test | prod" },
    { name = "pick_id", type = "STRING", mode = "REQUIRED", description = "the pick; _config for the settings edited on the Admin page" },
    { name = "kind", type = "STRING", mode = "REQUIRED", description = "create | assign | edit | select | item_done | item_short | item_reopen | item_leave_off | problem | cancel | reopen; config (pick_id _config: rules, approved creators, pickers)" },
    { name = "actor", type = "STRING", mode = "NULLABLE", description = "who clicked: the Google account (IAP) on a desk; on the shared tablet the account it is signed in with" },
    { name = "picker", type = "STRING", mode = "NULLABLE", description = "picker named on the tablet (Plex employee name), when the change came from the tablet" },
    { name = "item", type = "INTEGER", mode = "NULLABLE", description = "material line of the pick (0-based), for item events" },
    { name = "data", type = "STRING", mode = "NULLABLE", description = "the change itself, JSON" },
    { name = "revision", type = "STRING", mode = "NULLABLE", description = "Cloud Run revision that wrote the row" },
  ])
}

# ── Picking app fail-safe (2026-12-03, docs/PICKING_TRACKER.md "Fail-safe") ──────────
# Daily snapshot of the picking record, kept 35 days, on top of time travel (7 days), the weekly snapshot (90 days)
# and the weekly off-project copy (voxdatalake-dr). 07:30 UTC = 00:30 MT, after the day's picking.
resource "google_bigquery_data_transfer_config" "backup_pick_events_daily" {
  display_name         = "backup_pick_events_daily"
  location             = "US"
  data_source_id       = "scheduled_query"
  schedule             = "every day 07:30"
  service_account_name = google_service_account.etl.email
  params = {
    query = <<-SQL
      EXECUTE IMMEDIATE FORMAT("""
        CREATE SNAPSHOT TABLE IF NOT EXISTS `voxdatalake.Backups.PlexOps__pick_events_daily_%s`
        CLONE `voxdatalake.PlexOps.pick_events`
        OPTIONS (expiration_timestamp = TIMESTAMP_ADD(CURRENT_TIMESTAMP(), INTERVAL 35 DAY))""",
        FORMAT_DATE('%Y%m%d', CURRENT_DATE('America/Denver')));
    SQL
  }
}

# Email when the picking app could not save a change (the floor would see "Not saved"): BigQuery refused or timed out.
resource "google_logging_metric" "picking_write_failures" {
  name   = "picking_app_write_failures"
  filter = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name:\"picking-app\" AND textPayload:\"pick event write failed\""
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
  }
}

resource "google_monitoring_alert_policy" "picking_write_failures" {
  display_name          = "Picking app could not save a change"
  combiner              = "OR"
  notification_channels = [google_monitoring_notification_channel.ops_email.id]
  documentation {
    content = "picking-app (test) or picking-app-prod failed to write to PlexOps.pick_events: a creator or picker saw 'Not saved'. Check the service logs (\"pick event write failed\") and BigQuery. docs/PICKING_TRACKER.md, \"Fail-safe\"."
  }
  conditions {
    display_name = "pick event write failures"
    condition_threshold {
      filter          = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.picking_write_failures.name}\" AND resource.type=\"cloud_run_revision\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }
  alert_strategy {
    auto_close = "86400s"
  }
}

# ── Picking app shift hours (Jennilyn 12-03, decision 7) ─────────────────────────
# One instance of picking-app-prod (the production app; since 12-03 the test app picking-app scales to zero again) is
# kept running on weekdays 5:30 AM - 3:30 PM Mountain, so the floor never waits for a
# cold start (6.3 s of blank page measured 12-03). Outside those hours it scales to zero as before (the list screens
# then show their last-seen copy, sw.js). About $4 a month. The "on" job re-applies the setting every hour of the shift,
# because a redeploy (deploy/picking_tracker/deploy.sh) may reset it. A SERVICE-level minimum: no new revision.
# The scaler account can only read and update picking-app-prod (custom role, granted on that service) and act as its runtime
# account (plex-etl-sa), which an update of the service requires.
resource "google_service_account" "picking_scaler" {
  account_id   = "picking-scaler"
  display_name = "Picking app shift hours (sets picking-app-prod's minimum instances)"
}

resource "google_project_iam_custom_role" "picking_scaler" {
  role_id     = "pickingAppScaler"
  title       = "Picking app scaler"
  description = "Read and update one Cloud Run service's settings (granted only on picking-app-prod, on the service)."
  permissions = ["run.services.get", "run.services.update", "run.operations.get"]
}

# Granted on the picking-app-prod service itself (12-03): a project-level binding with a resource.name condition never
# matched (Cloud Run passes no resource attributes to the condition; every call was denied). Setting a service's IAM
# needs run.services.setIamPolicy, so this one is applied by an Owner (./scripts/deploy.sh as Emilio or Jennilyn).
resource "google_cloud_run_v2_service_iam_member" "picking_scaler" {
  project  = var.gcp_project
  location = var.gcp_region
  name     = "picking-app-prod"
  role     = google_project_iam_custom_role.picking_scaler.name
  member   = "serviceAccount:${google_service_account.picking_scaler.email}"
}

resource "google_service_account_iam_member" "picking_scaler_acts_as_runtime" {
  service_account_id = google_service_account.etl.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.picking_scaler.email}"
}

locals {
  picking_app_scaling_uri = "https://run.googleapis.com/v2/projects/${var.gcp_project}/locations/${var.gcp_region}/services/picking-app-prod?updateMask=scaling.minInstanceCount"
}

resource "google_cloud_scheduler_job" "picking_app_shift_on" {
  name        = "picking-app-shift-on"
  description = "Keep one picking-app-prod instance running in shift hours (weekdays 5:30 AM - 3:30 PM MT; re-applied hourly). docs/PICKING_TRACKER.md"
  schedule    = "30 5-14 * * 1-5"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  http_target {
    http_method = "PATCH"
    uri         = local.picking_app_scaling_uri
    body        = base64encode(jsonencode({ scaling = { minInstanceCount = 1 } }))
    headers     = { "Content-Type" = "application/json" }
    oauth_token {
      service_account_email = google_service_account.picking_scaler.email
    }
  }
}

resource "google_cloud_scheduler_job" "picking_app_shift_off" {
  name        = "picking-app-shift-off"
  description = "End of shift: picking-app-prod scales to zero again (weekdays 3:30 PM MT). docs/PICKING_TRACKER.md"
  schedule    = "30 15 * * 1-5"
  time_zone   = "America/Denver"
  region      = var.gcp_region
  http_target {
    http_method = "PATCH"
    uri         = local.picking_app_scaling_uri
    body        = base64encode(jsonencode({ scaling = { minInstanceCount = 0 } }))
    headers     = { "Content-Type" = "application/json" }
    oauth_token {
      service_account_email = google_service_account.picking_scaler.email
    }
  }
}

# One row per material line that was marked done or short: what went where, for which job, by whom.
resource "google_bigquery_table" "picks_done_view" {
  dataset_id          = google_bigquery_dataset.ops.dataset_id
  table_id            = "picks_done"
  deletion_protection = false
  description         = "Picking tracker: each material line marked done/short (last event wins), with the pick's job, destination and picker. docs/PICKING_TRACKER.md"
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH voided AS (   -- admin fail-safe (scripts/picking_admin.py): void events undo earlier events
        SELECT id FROM `${google_bigquery_table.pick_events.project}.${google_bigquery_dataset.ops.dataset_id}.pick_events`,
          UNNEST(JSON_VALUE_ARRAY(data, '$.event_ids')) AS id
        WHERE kind = 'void'
      ),
      events AS (
        SELECT * FROM `${google_bigquery_table.pick_events.project}.${google_bigquery_dataset.ops.dataset_id}.pick_events`
        WHERE kind != 'void' AND event_id NOT IN (SELECT id FROM voided)
      ),
      created AS (
        SELECT pick_id, event_at AS created_at, actor AS created_by,
               JSON_VALUE(data, '$.job_no') AS job_no, JSON_VALUE(data, '$.part_no') AS job_part_no,
               JSON_VALUE(data, '$.name') AS pick_name, JSON_VALUE(data, '$.area') AS area,
               JSON_VALUE(data, '$.dest') AS destination, env
        FROM events
        WHERE kind = 'create'
      ),
      item_last AS (
        SELECT * FROM events
        WHERE kind IN ('item_done', 'item_short', 'item_reopen')
        QUALIFY ROW_NUMBER() OVER (PARTITION BY pick_id, item ORDER BY event_at DESC) = 1
      )
      SELECT c.pick_id, c.pick_name, c.job_no, c.job_part_no, c.area, c.destination, c.env,
             c.created_at, c.created_by, i.item, i.kind AS outcome, i.event_at AS done_at,
             i.picker, i.actor AS done_by,
             JSON_VALUE(i.data, '$.part_no') AS part_no,
             SAFE_CAST(JSON_VALUE(i.data, '$.need') AS FLOAT64) AS need_qty,
             SAFE_CAST(JSON_VALUE(i.data, '$.qty') AS FLOAT64) AS picked_qty,
             JSON_VALUE(i.data, '$.uom') AS uom,
             JSON_VALUE(i.data, '$.lots') AS lots,
             JSON_VALUE(i.data, '$.lps') AS pallets,
             ARRAY_LENGTH(JSON_QUERY_ARRAY(i.data, '$.containers')) AS containers,
             i.data AS detail
      FROM item_last i JOIN created c USING (pick_id)
      WHERE i.kind != 'item_reopen'
    SQL
  }
}
