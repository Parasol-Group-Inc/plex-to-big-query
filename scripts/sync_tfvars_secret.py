#!/usr/bin/env python3
"""Keep a cloud copy of terraform/terraform.tfvars in Secret Manager (since 2026-12-03).

terraform.tfvars is gitignored (it holds real emails and settings), so until 12-03 the only
copies were the laptop and the Windows-only scripts/backup_to_bucket.ps1. ./scripts/deploy.sh
runs this on every deploy: when the file differs from the secret's latest version, it adds a
new version of secret `terraform-tfvars` (declared in terraform/main.tf). The DR project copies
that secret off-project every week (scripts/dr/, docs/DISASTER_RECOVERY.md).

Never fails a deploy: any problem prints a warning and exits 0.
Auth: GOOGLE_OAUTH_ACCESS_TOKEN when set (deploy_as_claude.sh), else `gcloud auth print-access-token`.

Restore:  gcloud secrets versions access latest --secret=terraform-tfvars --project=voxdatalake > terraform/terraform.tfvars
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

PROJECT = os.environ.get("GCP_PROJECT", "voxdatalake")
SECRET = "terraform-tfvars"
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "terraform", "terraform.tfvars")
API = f"https://secretmanager.googleapis.com/v1/projects/{PROJECT}/secrets/{SECRET}"


def token() -> str:
    t = os.environ.get("GOOGLE_OAUTH_ACCESS_TOKEN")
    if t:
        return t
    return subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True,
                          check=True).stdout.strip()


def call(url, body=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {token()}",
                                          "Content-Type": "application/json"},
                                 method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    if not os.path.exists(PATH):
        print("tfvars backup: no terraform/terraform.tfvars here, nothing to copy.")
        return 0
    data = open(PATH, "rb").read()
    try:
        try:
            cur = base64.b64decode(call(f"{API}/versions/latest:access")["payload"]["data"])
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            cur = None   # no version yet
        if cur is not None and hashlib.sha256(cur).digest() == hashlib.sha256(data).digest():
            print("tfvars backup: Secret Manager copy is current.")
            return 0
        v = call(f"{API}:addVersion", {"payload": {"data": base64.b64encode(data).decode()}})
        print(f"tfvars backup: terraform.tfvars copied to secret {SECRET}, version {v['name'].rsplit('/', 1)[-1]}.")
    except Exception as e:  # never block a deploy on this
        print(f"WARNING tfvars backup: could not copy terraform.tfvars to secret {SECRET}: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
