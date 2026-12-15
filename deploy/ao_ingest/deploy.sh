#!/usr/bin/env bash
# Deploy the A&O ingest endpoint (Cloud Run service ao-ingest). Draft 2026-12-14: run only once
# Conperio confirms they will send (docs/AO_INGEST.md, "Going live"). From a clean main.
#   ./deploy/ao_ingest/deploy.sh             build, deploy, create the table and view
#   ./deploy/ao_ingest/deploy.sh --new-key   also add a new key version to secret ao-ingest-keys
set -euo pipefail
PROJECT=voxdatalake
REGION=us-central1
SERVICE=ao-ingest
SA=${AO_INGEST_SA:-plex-etl-sa@${PROJECT}.iam.gserviceaccount.com}
cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ] || [ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]; then
  echo "Run from a clean main." >&2; exit 1
fi
bq query --use_legacy_sql=false --project_id="$PROJECT" < deploy/ao_ingest/schema.sql
if ! gcloud secrets describe ao-ingest-keys --project="$PROJECT" >/dev/null 2>&1; then
  gcloud secrets create ao-ingest-keys --project="$PROJECT" --replication-policy=automatic
  set -- --new-key
fi
if [ "${1:-}" = --new-key ]; then
  python3 -c "import secrets;print(secrets.token_urlsafe(32),end='')" | \
    gcloud secrets versions add ao-ingest-keys --project="$PROJECT" --data-file=-
  echo "New key stored in secret ao-ingest-keys (latest). Send it to Conperio by a private channel."
fi
SHA=$(git rev-parse --short HEAD)
gcloud run deploy "$SERVICE" --project="$PROJECT" --region="$REGION" --source=deploy/ao_ingest \
  --service-account="$SA" --allow-unauthenticated \
  --cpu=1 --memory=256Mi --concurrency=40 --min-instances=0 --max-instances=2 --timeout=60 \
  --set-env-vars="GCP_PROJECT=${PROJECT}" \
  --set-secrets="AO_INGEST_KEYS=ao-ingest-keys:latest" \
  --labels="app=ao-ingest,build=${SHA}"
# The service checks X-Api-Key itself (A&O cannot sign Google ID tokens), hence --allow-unauthenticated.
echo "Health: curl -s \$(gcloud run services describe $SERVICE --project=$PROJECT --region=$REGION --format='value(status.url)')/health"
