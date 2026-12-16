#!/usr/bin/env bash
# Build and deploy the picking tracker, behind IAP (docs/PICKING_TRACKER.md, "Two apps").
#
# Two Cloud Run services from ONE image (since 2026-12-03):
#   picking-app        the TEST app, Plex TEST: features and experiments land here first; the team's test address
#   picking-app-prod   the PRODUCTION app, Plex PROD: the floor
#
#   PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh      build once, deploy BOTH (the normal deploy)
#   PLEX_ENV_FOR_APP=test ./deploy/picking_tracker/deploy.sh      only the test app (an experiment ahead of production)
#   PLEX_ENV_FOR_APP=prod ./deploy/picking_tracker/deploy.sh      only the production app
#   ./deploy/picking_tracker/deploy.sh --access user:a@x.com     also let a@x.com open it (repeatable; group:... works)
#   ./deploy/picking_tracker/deploy.sh --no-build                 redeploy the image of this commit
#
# Run from the primary folder on a clean main. Writes, so Claude runs it with
# CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT=claude-operator@... set.
#
# picking-app is the same service as the old move app (deploy/picking_app/, 2026-11-20 to 12-01). Roll back to the move app: gcloud run services update-traffic picking-app --region=us-central1
# --to-revisions=<old revision>=100 (its last revision is in docs/PICKING_TRACKER.md).
# The tracker reads Plex (REST API GETs). Its one write, the Blend schedule (CR5, 12-11), is on in both apps since 12-14
# (code default; PICK_PLEX_WRITES=0 turns it off); in production it writes only once someone has the blend_scheduler role.
# ONE instance on purpose: the picks live in that process's memory (deploy/picking_tracker/store.py).
set -euo pipefail
PROJECT=voxdatalake
REGION=us-central1
if [ -n "${PICKING_SA:-}" ]; then SA=$PICKING_SA
elif gcloud iam service-accounts describe "picking-app-sa@${PROJECT}.iam.gserviceaccount.com" --project="$PROJECT" >/dev/null 2>&1; then
  SA=picking-app-sa@${PROJECT}.iam.gserviceaccount.com
else SA=plex-etl-sa@${PROJECT}.iam.gserviceaccount.com; fi
case "${PLEX_ENV_FOR_APP:-}" in
  both) ENVS="test prod" ;;
  test|prod) ENVS=$PLEX_ENV_FOR_APP ;;
  *) echo "Set PLEX_ENV_FOR_APP=both (normal), test or prod." >&2; exit 2 ;;
esac
service_for() { if [ "$1" = prod ]; then echo picking-app-prod; else echo picking-app; fi; }

build=1; access=()
while [ $# -gt 0 ]; do
  case "$1" in
    --no-build) build=0 ;;
    --access) access+=("$2"); shift ;;
    *) echo "unknown argument $1" >&2; exit 2 ;;
  esac
  shift
done

cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ] || [ "$(git rev-parse --abbrev-ref HEAD)" != "main" ]; then
  echo "Run from a clean main (git status is not clean or not on main)." >&2; exit 1
fi
if ! bq show "${PROJECT}:PlexOps.pick_events" >/dev/null 2>&1; then
  echo "PlexOps.pick_events does not exist yet: run ./scripts/deploy.sh (Terraform) first." >&2; exit 1
fi
SHA=$(git rev-parse --short HEAD)
IMAGE=${REGION}-docker.pkg.dev/${PROJECT}/plex-pipeline/picking-tracker:${SHA}
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')

if [ "$build" = 1 ]; then
  gcloud builds submit --project="$PROJECT" --config deploy/picking_tracker/cloudbuild.yaml \
    --substitutions=SHORT_SHA="$SHA" .
fi

# Approved creators who may always act (the Admin page's list is empty at first). Others are added on /admin.
BOOTSTRAP=${PICK_BOOTSTRAP_CREATORS:-emilio.dominguez@parasolgroupinc.com,jennilyn.tockstein@parasolgroupinc.com}
SECRET_KEY_REF=""
if gcloud secrets describe picking-app-secret --project="$PROJECT" >/dev/null 2>&1; then SECRET_KEY_REF=",PICKING_SECRET=picking-app-secret:latest"; fi

admin=()
try() { "$@" >/dev/null 2>&1 || admin+=("$*"); }
for ENV_NOW in $ENVS; do
SERVICE=$(service_for "$ENV_NOW")
# --set-env-vars / --set-secrets REPLACE the move app's (PICKING_SESSION_GCS, the Plex portal login ...): none carries over.
gcloud run deploy "$SERVICE" --project="$PROJECT" --region="$REGION" --image="$IMAGE" \
  --service-account="$SA" --no-allow-unauthenticated --iap \
  --cpu=1 --memory=512Mi --concurrency=40 --min-instances=0 --max-instances=1 --timeout=120 \
  --cpu-throttling --cpu-boost \
  --set-env-vars="^|^PLEX_ENV=${ENV_NOW}|PICK_STORE=bigquery|PICK_IAP_REQUIRED=1|PICK_BOOTSTRAP_CREATORS=${BOOTSTRAP}" \
  --set-secrets="PLEX_API_KEY=plex-api-consumer-key:latest,PLEX_API_SECRET=plex-api-consumer-secret:latest${SECRET_KEY_REF}" \
  --labels="app=picking-tracker,plex-env=${ENV_NOW},build=${SHA}"

URL=https://${SERVICE}-${PROJECT_NUMBER}.${REGION}.run.app
try gcloud run services add-iam-policy-binding "$SERVICE" --project="$PROJECT" --region="$REGION" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-iap.iam.gserviceaccount.com" --role=roles/run.invoker
for m in ${access[@]+"${access[@]}"}; do
  try gcloud iap web add-iam-policy-binding --project="$PROJECT" --resource-type=cloud-run --service="$SERVICE" \
    --region="$REGION" --member="$m" --role=roles/iap.httpsResourceAccessor
done
echo "Deployed ${IMAGE} to ${URL} (Plex ${ENV_NOW})."
echo "Everyone at the company may view and use the tablet pages (requirements v1): an admin grants that once with"
echo "  gcloud iap web add-iam-policy-binding --project=$PROJECT --resource-type=cloud-run --service=$SERVICE --region=$REGION --member=domain:parasolgroupinc.com --role=roles/iap.httpsResourceAccessor"
echo "(the shared warehouse tablet account is then in that domain too)."
done
if [ ${#admin[@]} -gt 0 ]; then
  echo; echo "These need an admin (claude-operator cannot set IAM). Paste them:"; printf '%s\n' "${admin[@]}"
fi
