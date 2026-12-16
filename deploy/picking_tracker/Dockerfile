# Picking tracker (2026-12-01), Cloud Run service picking-app: docs/PICKING_TRACKER.md "Deploying".
# Build from the repo root:  docker build -f deploy/picking_tracker/Dockerfile -t picking-tracker .
# Read-only REST API client only: no Playwright, no browser (the move app's image was ~2 GB).
# ONE worker on purpose: the pick state lives in that process (store.py); threads serve requests.
FROM python:3.12-slim
WORKDIR /app
COPY deploy/picking_tracker/requirements.txt deploy/picking_tracker/requirements.txt
RUN pip install --no-cache-dir -r deploy/picking_tracker/requirements.txt
COPY deploy/picking_app/plex_api.py deploy/picking_app/plex_api.py
COPY deploy/picking_tracker deploy/picking_tracker
ENV PLEX_ENV=test PICK_STORE=bigquery PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app
USER app
CMD exec gunicorn --chdir deploy/picking_tracker -w 1 --threads 24 -b 0.0.0.0:${PORT:-8080} --timeout 120 app:app
