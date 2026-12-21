#!/usr/bin/env bash
# Deploy the A&O ingest endpoint (Cloud Run). docs/AO_INGEST.md, "Going live" and "Test service".
#   ./deploy/ao_ingest/deploy.sh                    production: service ao-ingest, tables in PlexOps. From a clean main.
#   ./deploy/ao_ingest/deploy.sh --test             test copy: service ao-ingest-test, tables in voxdatalake.sandbox,
#                                                   its own keys. Any branch (clean tree). For made-up data only.
#   add --new-key                                   also add a new ingest key version
# Claude runs it with CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT=claude-operator@voxdatalake.iam.gserviceaccount.com
# (docs/CLAUDE_CODE_IAM.md); a person runs it with their own login.
set -euo pipefail
PROJECT=voxdatalake
REGION=us-central1
SA=${AO_INGEST_SA:-plex-etl-sa@${PROJECT}.iam.gserviceaccount.com}
MODE=prod NEWKEY=
for a in "$@"; do
  case "$a" in --test) MODE=test ;; --new-key) NEWKEY=1 ;; *) echo "unknown option $a" >&2; exit 1 ;; esac
done
if [ "$MODE" = test ]; then
  # Test copy: behind Google sign-in (IAP), open in a browser to the people listed (12-21: Emilio and Jennilyn).
  SERVICE=ao-ingest-test DATASET=sandbox KEYS=ao-ingest-test-keys ADMIN=ao-ingest-test-admin-keys
  ACCESS=${AO_TEST_ACCESS:-user:emilio.dominguez@parasolgroupinc.com,user:jennilyn.tockstein@parasolgroupinc.com}
  AUTH_FLAGS="--no-allow-unauthenticated --iap"
else
  # Production: A&O cannot sign in with Google, so the service checks its key itself (no IAP, public URL).
  SERVICE=ao-ingest DATASET=PlexOps KEYS=ao-ingest-keys ADMIN=ao-ingest-admin-keys ACCESS=
  AUTH_FLAGS="--allow-unauthenticated"
fi
cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ]; then echo "Commit or set aside your changes first." >&2; exit 1; fi
if [ "$MODE" = prod ] && [ "$(git rev-parse --abbrev-ref HEAD)" != main ]; then
  echo "Production deploys run from main (use --test for a test copy)." >&2; exit 1
fi
sed "s/\`voxdatalake\.PlexOps\./\`voxdatalake.${DATASET}./g" deploy/ao_ingest/schema.sql | \
  bq query --use_legacy_sql=false --project_id="$PROJECT"
if ! gcloud secrets describe "$KEYS" --project="$PROJECT" >/dev/null 2>&1; then
  gcloud secrets create "$KEYS" --project="$PROJECT" --replication-policy=automatic --labels="app=ao-ingest,mode=$MODE"
  NEWKEY=1
fi
if [ -n "$NEWKEY" ]; then
  python3 -c "import secrets;print(secrets.token_urlsafe(32),end='')" | \
    gcloud secrets versions add "$KEYS" --project="$PROJECT" --data-file=-
  echo "New ingest key in secret $KEYS (latest).$([ "$MODE" = prod ] && echo ' Send it to Conperio by a private channel.')"
fi
if ! gcloud secrets describe "$ADMIN" --project="$PROJECT" >/dev/null 2>&1; then
  gcloud secrets create "$ADMIN" --project="$PROJECT" --replication-policy=automatic --labels="app=ao-ingest,mode=$MODE"
  python3 -c "import secrets;print(secrets.token_urlsafe(24),end='')" | \
    gcloud secrets versions add "$ADMIN" --project="$PROJECT" --data-file=-
  echo "Admin key in secret $ADMIN. Read it with: gcloud secrets versions access latest --secret=$ADMIN"
fi
# The runtime account reads secrets through its project-level secretAccessor role.
SHA=$(git rev-parse --short HEAD)
gcloud run deploy "$SERVICE" --project="$PROJECT" --region="$REGION" --source=deploy/ao_ingest \
  --service-account="$SA" $AUTH_FLAGS \
  --cpu=1 --memory=256Mi --concurrency=40 --min-instances=0 --max-instances=2 --timeout=60 \
  --set-env-vars="GCP_PROJECT=${PROJECT},AO_DATASET=${PROJECT}.${DATASET}" \
  --set-secrets="AO_INGEST_KEYS=${KEYS}:latest,AO_ADMIN_KEYS=${ADMIN}:latest" \
  --labels="app=ao-ingest,mode=${MODE},build=${SHA}"
# Production: the service checks the key itself (A&O cannot sign Google ID tokens), hence --allow-unauthenticated.
# claude-operator cannot set IAM: what it is refused is printed for an admin to paste.
admin=()
try() { "$@" >/dev/null 2>&1 || admin+=("$*"); }
if [ -n "$ACCESS" ]; then
  PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
  try gcloud run services add-iam-policy-binding "$SERVICE" --project="$PROJECT" --region="$REGION" \
    --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-iap.iam.gserviceaccount.com" --role=roles/run.invoker
  for m in ${ACCESS//,/ }; do
    try gcloud iap web add-iam-policy-binding --project="$PROJECT" --resource-type=cloud-run --service="$SERVICE" \
      --region="$REGION" --member="$m" --role=roles/iap.httpsResourceAccessor
  done
fi
if [ ${#admin[@]} -gt 0 ]; then
  echo; echo "These need an admin (claude-operator cannot set IAM). Paste them in your own terminal:"; printf '%s\n' "${admin[@]}"; echo
fi
URL=$(gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)')
echo "Endpoint: $URL/v1/messages   Settings page: $URL/admin   Health: curl -s $URL/health"
