#!/usr/bin/env python3
"""OPTIONAL: copy the picking app's Admin settings from the test app to the production app.

Not used at go-live (12-03, Emilio: production starts fresh; the team adds its creators on the production Admin page).
Kept for a later need, e.g. after rebuilding the production app's settings.

Admin settings (approved creators, pickers shown / hidden / added through Other, rule changes) are config events in
PlexOps.pick_events with `pick_id = '_config'`, and the app reads only its own environment's events. Without this, the
production app would start with no creators but the deploy-time bootstrap (Emilio, Jennilyn). This copies the CURRENT
state of each setting (after any undo) as one new production event per setting, actor `admin:copied-from-test`.
Picks are never copied.

    python scripts/picking_copy_config.py            # dry run: what would be written
    python scripts/picking_copy_config.py --yes      # write (impersonates claude-operator)

Run it before or right after `PLEX_ENV_FOR_APP=prod ./deploy/picking_tracker/deploy.sh`, then
`python scripts/picking_admin.py restart --yes` if the app was already running on prod. Safe to run twice: settings
that already match production are skipped.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from picking_admin import TABLE, client, events  # noqa: E402
import tracker  # noqa: E402  (picking_admin puts deploy/picking_tracker on the path)


def current(env: str) -> dict:
    return tracker.fold_config(tracker.active(events(env)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    src, dst = current("test"), current("prod")
    rows = []
    for lst in ("creator", "picker", "rule"):
        for key, r in src[lst].items():
            d = dst[lst].get(key)
            if d and d.get("active") == r.get("active") and d.get("value") == r.get("value"):
                continue
            data = {"list": lst, "key": key, "active": r.get("active", True), "value": r.get("value")}
            rows.append({"event_id": uuid.uuid4().hex, "event_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                         "env": "prod", "pick_id": tracker.CONFIG_PICK, "kind": "config",
                         "actor": "admin:copied-from-test", "data": json.dumps(data, default=str)})
            label = (r.get("value") or {}).get("name") if isinstance(r.get("value"), dict) else None
            print(f"{lst:<8} {key:<40} {'active' if r.get('active', True) else 'off':<7} {label or ''}"
                  f"{'' if lst != 'rule' else ' ' + json.dumps(r.get('value'))[:90]}")
    print(f"\n{len(rows)} setting(s) to copy to prod" + ("" if a.yes else " (dry run; add --yes to write)"))
    if not rows or not a.yes:
        return
    from google.cloud import bigquery
    sql = f"""INSERT INTO `{TABLE}` (event_id, event_at, env, pick_id, kind, actor, picker, item, data, revision)
              SELECT r.event_id, TIMESTAMP(r.event_at), r.env, r.pick_id, r.kind, r.actor, NULL, NULL, r.data,
                     'picking_copy_config.py'
              FROM UNNEST(@rows) AS r"""
    struct = [bigquery.StructQueryParameter(None, *[bigquery.ScalarQueryParameter(k, "STRING", row[k])
                                                    for k in ("event_id", "event_at", "env", "pick_id", "kind", "actor", "data")])
              for row in rows]
    client(write=True).query(sql, job_config=bigquery.QueryJobConfig(
        query_parameters=[bigquery.ArrayQueryParameter("rows", "STRUCT", struct)])).result()
    print(f"Written: {len(rows)} config event(s) in prod.")


if __name__ == "__main__":
    main()
