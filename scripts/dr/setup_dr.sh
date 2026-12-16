#!/usr/bin/env bash
# One-time setup (safe to re-run) of the disaster-recovery project: a second GCP project that
# holds weekly copies of everything in voxdatalake that is not in git (since 2026-12-03).
# docs/DISASTER_RECOVERY.md, "Off-project copies". Run by a project OWNER (Emilio or Jennilyn)
# from the primary folder, with their own login (not the claude configuration):
#
#   ./scripts/dr/setup_dr.sh                 # project id voxdatalake-dr
#   DR_PROJECT=other-id ./scripts/dr/setup_dr.sh
#
# What it does, each step skipped when already done:
#   1. creates the DR project in voxdatalake's folder, links the same billing account
#   2. puts a deletion lien on BOTH projects (a project cannot be deleted until the lien is removed)
#   3. a service account dr-backup@<DR> that can only READ voxdatalake (BigQuery, secrets, buckets)
#   4. BigQuery: datasets dr_backup (120-day copies) + dr_meta (run log); weekly scheduled query
#      scripts/dr/dr_copy_weekly.sql (Tuesday 08:00 UTC, after Monday's snapshots)
#   5. Cloud Storage: bucket gs://<DR>-backup (versioned) and weekly Storage Transfer jobs from the
#      Terraform-state (holds the laptop backups), build-assets (ODBC driver + licence),
#      report-configs and monday-sync-backups buckets
#   6. Secrets: Cloud Function dr-secret-mirror + a weekly Cloud Scheduler job (Wednesday)
#   7. lets voxdatalake's watchdog read dr_meta, so it can mail when a DR copy stops
#   8. runs each copy once, now
#
# Nothing here writes to voxdatalake's data: the only voxdatalake changes are IAM grants (read-only
# roles for the DR account) and the lien. Jennilyn's datasets are only read.
set -euo pipefail
SRC=voxdatalake
DR=${DR_PROJECT:-voxdatalake-dr}
REGION=us-central1
SA_NAME=dr-backup
SA="${SA_NAME}@${DR}.iam.gserviceaccount.com"
BUCKET="gs://${DR}-backup"
SRC_BUCKETS=(voxdatalake-terraform-state voxdatalake-build-assets voxdatalake-report-configs voxdatalake-monday-sync-backups)
WATCHDOG_SA="plex-etl-sa@${SRC}.iam.gserviceaccount.com"
cd "$(git rev-parse --show-toplevel)"

if [ "${CLOUDSDK_ACTIVE_CONFIG_NAME:-}" = "claude" ]; then
  echo "Run this with your own Owner login, not the claude configuration." >&2; exit 1
fi
echo "Setting up DR project $DR for $SRC as $(gcloud config get-value account 2>/dev/null)."
step() { echo; echo "== $*"; }

step "1. Project"
if ! gcloud projects describe "$DR" >/dev/null 2>&1; then
  FOLDER=$(gcloud projects describe "$SRC" --format='value(parent.id)')
  gcloud projects create "$DR" --folder="$FOLDER" --name="voxdatalake DR"
fi
BILLING=$(gcloud billing projects describe "$SRC" --format='value(billingAccountName)' | sed 's|billingAccounts/||')
if [ "$(gcloud billing projects describe "$DR" --format='value(billingEnabled)')" != "True" ]; then
  gcloud billing projects link "$DR" --billing-account="$BILLING"
fi
DR_NUMBER=$(gcloud projects describe "$DR" --format='value(projectNumber)')
gcloud services enable bigquery.googleapis.com bigquerydatatransfer.googleapis.com storagetransfer.googleapis.com \
  secretmanager.googleapis.com cloudfunctions.googleapis.com run.googleapis.com cloudbuild.googleapis.com \
  cloudscheduler.googleapis.com artifactregistry.googleapis.com iam.googleapis.com --project="$DR"

step "2. Deletion liens"
# REST, not `gcloud alpha resource-manager liens`: the alpha component is often not installed and
# gcloud then waits on a hidden install prompt (12-03, the first run stopped here).
TOKEN=$(gcloud auth print-access-token)
for p in "$SRC" "$DR"; do
  if curl -s -H "Authorization: Bearer $TOKEN" \
       "https://cloudresourcemanager.googleapis.com/v1/liens?parent=projects/${p}" | grep -q "DR lien"; then
    echo "lien already on $p"
  else
    curl -s -f -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
      "https://cloudresourcemanager.googleapis.com/v1/liens" \
      -d "{\"parent\":\"projects/${p}\",\"restrictions\":[\"resourcemanager.projects.delete\"],\"reason\":\"DR lien: holds data or its only off-project copy (docs/DISASTER_RECOVERY.md)\",\"origin\":\"plex-to-big-query\"}" \
      >/dev/null && echo "lien added on $p" || echo "WARN: could not add the lien on $p (needs resourcemanager.projects.updateLiens)"
  fi
done

step "3. Service account (read-only on $SRC)"
gcloud iam service-accounts describe "$SA" --project="$DR" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --project="$DR" --display-name="DR copies (reads voxdatalake only)"
for role in roles/bigquery.dataViewer roles/bigquery.metadataViewer roles/secretmanager.secretAccessor roles/secretmanager.viewer; do
  gcloud projects add-iam-policy-binding "$SRC" --member="serviceAccount:$SA" --role="$role" --condition=None -q >/dev/null
done
for role in roles/bigquery.dataEditor roles/bigquery.jobUser roles/secretmanager.admin; do
  gcloud projects add-iam-policy-binding "$DR" --member="serviceAccount:$SA" --role="$role" --condition=None -q >/dev/null
done
# Data Transfer Service runs the scheduled query as $SA.
gcloud iam service-accounts add-iam-policy-binding "$SA" --project="$DR" \
  --member="serviceAccount:service-${DR_NUMBER}@gcp-sa-bigquerydatatransfer.iam.gserviceaccount.com" \
  --role=roles/iam.serviceAccountTokenCreator -q >/dev/null \
  || echo "WARN: the Data Transfer service agent does not exist yet; re-run this script after step 4 creates it."

step "4. BigQuery copies"
bq --project_id="$DR" show dr_backup >/dev/null 2>&1 || \
  bq --project_id="$DR" mk --dataset --location=US --default_table_expiration=10368000 \
    --description="Weekly full copies of voxdatalake's hand-built tables (scripts/dr/dr_copy_weekly.sql), 120 days" "$DR:dr_backup"
bq --project_id="$DR" show dr_meta >/dev/null 2>&1 || \
  bq --project_id="$DR" mk --dataset --location=US --description="DR run logs (no expiry)" "$DR:dr_meta"
QUERY=$(sed "s/{DR}/${DR}/g" scripts/dr/dr_copy_weekly.sql)
PARAMS=$(python3 -c 'import json,sys; print(json.dumps({"query": sys.stdin.read()}))' <<<"$QUERY")
EXISTING=$(bq ls --transfer_config --transfer_location=us --project_id="$DR" --format=json 2>/dev/null \
  | python3 -c 'import json,sys; print(next((c["name"] for c in json.load(sys.stdin) if c["displayName"]=="dr_copy_weekly"), ""))' 2>/dev/null || true)
if [ -z "$EXISTING" ]; then
  bq mk --transfer_config --project_id="$DR" --location=US --data_source=scheduled_query \
    --display_name=dr_copy_weekly --schedule="every tuesday 08:00" --params="$PARAMS" \
    --service_account_name="$SA"
  EXISTING=$(bq ls --transfer_config --transfer_location=us --project_id="$DR" --format=json \
    | python3 -c 'import json,sys; print(next(c["name"] for c in json.load(sys.stdin) if c["displayName"]=="dr_copy_weekly"))')
else
  bq update --transfer_config --params="$PARAMS" --service_account_name="$SA" "$EXISTING"
fi

step "5. Bucket copies"
gcloud storage buckets describe "$BUCKET" >/dev/null 2>&1 || \
  gcloud storage buckets create "$BUCKET" --project="$DR" --location=US --uniform-bucket-level-access
gcloud storage buckets update "$BUCKET" --versioning >/dev/null
# Asking for the transfer service account CREATES it in a new project; `authorize` fails until it
# exists (12-03: "Service account project-...@storage-transfer-service... does not exist").
# A personal login must name the project to bill (x-goog-user-project), or the call is refused
# (12-03, third run). The name is predictable, so fall back to it and show Google's answer.
STS_REPLY=$(curl -s -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "x-goog-user-project: ${DR}" \
  "https://storagetransfer.googleapis.com/v1/googleServiceAccounts/${DR}")
STS_AGENT=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("accountEmail", ""))' "$STS_REPLY" 2>/dev/null || true)
if [ -z "$STS_AGENT" ]; then
  echo "Storage Transfer answered: $STS_REPLY"
  STS_AGENT="project-${DR_NUMBER}@storage-transfer-service.iam.gserviceaccount.com"
fi
echo "transfer service account: $STS_AGENT"
for i in 1 2 3 4 5 6; do
  gcloud transfer authorize --add-missing --project="$DR" >/dev/null 2>&1 && break
  echo "waiting for the new transfer service account to appear ($i/6) ..."; sleep 20
done
for b in "${SRC_BUCKETS[@]}"; do
  for role in roles/storage.objectViewer roles/storage.legacyBucketReader; do
    gcloud storage buckets add-iam-policy-binding "gs://$b" --member="serviceAccount:$STS_AGENT" --role="$role" -q >/dev/null
  done
  if ! gcloud transfer jobs list --project="$DR" --format='value(transferSpec.gcsDataSource.bucketName)' 2>/dev/null | grep -qx "$b"; then
    gcloud transfer jobs create "gs://$b" "$BUCKET/$b/" --project="$DR" --name="dr-copy-$b" \
      --description="Weekly DR copy of gs://$b" --schedule-repeats-every=7d >/dev/null
  fi
done

step "6. Secret copies"
# New projects build functions as the default compute account, which no longer gets build rights by
# itself; without this the deploy fails with "missing permission on the build service account".
gcloud projects add-iam-policy-binding "$DR" --member="serviceAccount:${DR_NUMBER}-compute@developer.gserviceaccount.com" \
  --role=roles/cloudbuild.builds.builder --condition=None -q >/dev/null || true
gcloud functions deploy dr-secret-mirror --gen2 --runtime=python312 --region="$REGION" \
  --source=scripts/dr/secret_mirror --entry-point=mirror --trigger-http --no-allow-unauthenticated \
  --service-account="$SA" --set-env-vars="DR_PROJECT=${DR},SOURCE_PROJECT=${SRC}" \
  --memory=256Mi --timeout=300 --max-instances=1 --project="$DR" -q
URL=$(gcloud functions describe dr-secret-mirror --gen2 --region="$REGION" --project="$DR" --format='value(serviceConfig.uri)')
gcloud functions add-invoker-policy-binding dr-secret-mirror --region="$REGION" --project="$DR" \
  --member="serviceAccount:$SA" >/dev/null
if ! gcloud scheduler jobs describe dr-secret-mirror-weekly --location="$REGION" --project="$DR" >/dev/null 2>&1; then
  gcloud scheduler jobs create http dr-secret-mirror-weekly --location="$REGION" --project="$DR" \
    --schedule="0 9 * * 3" --time-zone=UTC --uri="$URL" --http-method=POST \
    --oidc-service-account-email="$SA" --oidc-token-audience="$URL" >/dev/null
fi

step "7. Watchdog can read the DR run log"
bq add-iam-policy-binding --member="serviceAccount:$WATCHDOG_SA" --role=roles/bigquery.dataViewer "$DR:dr_meta" >/dev/null \
  || echo "WARN: grant $WATCHDOG_SA BigQuery Data Viewer on $DR:dr_meta in the console (Sharing > Permissions)."

step "8. First run of each copy"
bq mk --transfer_run --run_time="$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$EXISTING" || true
gcloud scheduler jobs run dr-secret-mirror-weekly --location="$REGION" --project="$DR" || true
for b in "${SRC_BUCKETS[@]}"; do gcloud transfer jobs run "dr-copy-$b" --project="$DR" >/dev/null || true; done

echo
echo "Done. In ~15 min check:"
echo "  bq query --use_legacy_sql=false --project_id=$DR 'SELECT * FROM \`$DR.dr_meta.dr_copy_runs\` ORDER BY run_at DESC LIMIT 3'"
echo "  gcloud secrets list --project=$DR"
echo "  gcloud storage ls $BUCKET"
echo "Then set dr_project = \"$DR\" in terraform/terraform.tfvars and deploy, so the watchdog checks the DR copies."
