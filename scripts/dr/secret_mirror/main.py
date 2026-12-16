"""Weekly off-project copy of every Secret Manager secret in voxdatalake (since 2026-12-03).

A Cloud Function in the DR project (scripts/dr/setup_dr.sh deploys it), run weekly by Cloud
Scheduler as the DR service account. For each secret in the source project it reads the latest
enabled version and, when the DR project's copy differs (or is missing), adds a new version
there. It never writes to the source project, and never deletes anything in either.

Covers the Plex credentials (gcp.odbc.vox: ODBC, screens login, REST API pair), SendGrid,
Monday, QuickBooks and terraform-tfvars (the gitignored deploy settings, kept current by [other company]
./scripts/deploy.sh). Values are never logged: the response lists secret NAMES and what happened.

Restore one into a rebuilt project:
  gcloud secrets versions access latest --secret=NAME --project=<DR> \
    | gcloud secrets versions add NAME --data-file=- --project=<NEW>
"""
import hashlib
import json
import os

import functions_framework
from google.api_core import exceptions
from google.cloud import secretmanager

SOURCE = os.environ.get("SOURCE_PROJECT", "voxdatalake")
DR = os.environ["DR_PROJECT"]


def _latest(client, project, name):
    try:
        return client.access_secret_version(name=f"projects/{project}/secrets/{name}/versions/latest").payload.data
    except (exceptions.NotFound, exceptions.FailedPrecondition):
        return None   # no secret, or no enabled version


@functions_framework.http
def mirror(request):
    client = secretmanager.SecretManagerServiceClient()
    result = {"copied": [], "current": [], "empty": [], "failed": []}
    for s in client.list_secrets(parent=f"projects/{SOURCE}"):
        name = s.name.rsplit("/", 1)[-1]
        try:
            data = _latest(client, SOURCE, name)
            if data is None:
                result["empty"].append(name)
                continue
            have = _latest(client, DR, name)
            if have is not None and hashlib.sha256(have).digest() == hashlib.sha256(data).digest():
                result["current"].append(name)
                continue
            try:
                client.create_secret(parent=f"projects/{DR}", secret_id=name,
                                     secret={"replication": {"automatic": {}},
                                             "labels": {"copied_from": SOURCE}})
            except exceptions.AlreadyExists:
                pass
            client.add_secret_version(parent=f"projects/{DR}/secrets/{name}", payload={"data": data})
            result["copied"].append(name)
        except Exception as e:  # one bad secret must not stop the rest
            result["failed"].append(f"{name}: {type(e).__name__}")
    print(json.dumps(result))   # names only, never values
    return (json.dumps(result), 500 if result["failed"] else 200, {"Content-Type": "application/json"})
