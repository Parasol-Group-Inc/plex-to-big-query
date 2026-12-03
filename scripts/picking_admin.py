#!/usr/bin/env python3
"""Picking tracker admin fail-safe (since 2026-12-03). For Emilio / Claude only: no page in the app, not for creators.

Every change in the picking app is one row in PlexOps.pick_events (append-only; never updated or deleted). When a creator
action goes wrong (a pick cancelled or edited by mistake, a rule or creator removed on Admin), this tool shows what
happened and undoes chosen actions by writing a `void` event that names them. The app skips voided events when it
rebuilds its state (tracker.active), so the original rows stay as evidence. The app reads the table once at start, so
after a void the service is restarted (`restart`, a new revision with the same image).

    python scripts/picking_admin.py history [--env prod] [--pick ID] [--actor EMAIL] [--since 2026-12-04T08:00] [--limit 200]
    python scripts/picking_admin.py show --pick ID [--env prod] [--as-of 2026-12-04T09:30]
    python scripts/picking_admin.py void --event EVENT_ID [--event ...] --reason "why" [--env prod] [--yes]
    python scripts/picking_admin.py restore --pick ID --as-of 2026-12-04T09:30 --reason "why" [--env prod] [--yes]
    python scripts/picking_admin.py restart [--env prod] [--yes]     # prod -> picking-app-prod, test -> picking-app

Reads use your own gcloud credentials. Writes (void, restore, restart) impersonate claude-operator. Without --yes
the write commands only print what they would do. Times are Mountain unless they carry an offset.

Other layers (docs/PICKING_TRACKER.md, "Fail-safe"): BigQuery time travel (7 days), a daily snapshot
Backups.PlexOps__pick_events_daily_<YYYYMMDD> (35 days), the weekly snapshot (90 days), the weekly off-project copy
(voxdatalake-dr, 120 days), and the email alert when the app cannot save.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy" / "picking_tracker"))
import tracker  # noqa: E402

PROJECT, TABLE = "voxdatalake", "voxdatalake.PlexOps.pick_events"
OPERATOR = "claude-operator@voxdatalake.iam.gserviceaccount.com"
MT = ZoneInfo("America/Denver")


def client(write: bool = False):
    from google.cloud import bigquery
    if not write:
        return bigquery.Client(project=PROJECT)
    import google.auth
    from google.auth import impersonated_credentials
    src, _ = google.auth.default()
    creds = impersonated_credentials.Credentials(source_credentials=src, target_principal=OPERATOR,
                                                 target_scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return bigquery.Client(project=PROJECT, credentials=creds)


def when(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    t = dt.datetime.fromisoformat(s)
    return (t if t.tzinfo else t.replace(tzinfo=MT)).astimezone(dt.timezone.utc)


def events(env: str, pick: str | None = None) -> list[dict]:
    from google.cloud import bigquery
    sql = f"SELECT * FROM `{TABLE}` WHERE env = @env" + (" AND pick_id IN (@pick, '_config')" if pick else "") \
        + " ORDER BY event_at, event_id"
    params = [bigquery.ScalarQueryParameter("env", "STRING", env)]
    if pick:
        params.append(bigquery.ScalarQueryParameter("pick", "STRING", pick))
    rows = client().query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
    out = []
    for r in rows:
        r = dict(r)
        r["data"] = json.loads(r["data"]) if isinstance(r.get("data"), str) and r["data"] else (r.get("data") or {})
        r["event_at"] = r["event_at"].isoformat() if hasattr(r["event_at"], "isoformat") else r["event_at"]
        out.append(r)
    return out


def voided_ids(evs: list[dict]) -> set:
    return {i for e in evs if e["kind"] == tracker.VOID for i in (e["data"].get("event_ids") or [])}


def line(e: dict, voided: set) -> str:
    t = dt.datetime.fromisoformat(e["event_at"]).astimezone(MT).strftime("%m-%d %H:%M:%S")
    d = json.dumps(e["data"], default=str)
    mark = " [VOIDED]" if e["event_id"] in voided else ""
    return (f"{t}  {e['event_id']}  {e['pick_id']:<12}  {e['kind']:<15} {e.get('actor') or '':<38} "
            f"{('item ' + str(e['item'])) if e.get('item') is not None else '':<7} {d[:90]}{mark}")


def summary(p: dict | None) -> str:
    if not p:
        return "(no such pick)"
    items = "; ".join(f"{i['part_no']} {i['state']}{' off' if i.get('off') else ''} ({len(i.get('selected') or [])} ticked)"
                      for i in p["items"])
    return (f"{p['name']} | {p['status']}{' (cancelled)' if p.get('cancelled') else ''} | picker {p.get('picker_name')} "
            f"| dest {p.get('dest')} | priority {p.get('priority')}\n    {items}")


def write_void(env: str, pick_id: str, ids: list[str], reason: str, yes: bool, me: str) -> None:
    row = {"event_id": uuid.uuid4().hex, "event_at": dt.datetime.now(dt.timezone.utc).isoformat(), "env": env,
           "pick_id": pick_id, "kind": tracker.VOID, "actor": f"admin:{me}", "picker": None, "item": None,
           "data": json.dumps({"event_ids": ids, "reason": reason}), "revision": "picking_admin.py"}
    if not yes:
        print("\nDRY RUN (add --yes to write):", json.dumps(row))
        return
    from google.cloud import bigquery
    sql = f"""INSERT INTO `{TABLE}` (event_id, event_at, env, pick_id, kind, actor, picker, item, data, revision)
              VALUES (@event_id, TIMESTAMP(@event_at), @env, @pick_id, @kind, @actor, NULL, NULL, @data, @revision)"""
    params = [bigquery.ScalarQueryParameter(k, "STRING", row[k]) for k in
              ("event_id", "event_at", "env", "pick_id", "kind", "actor", "data", "revision")]
    client(write=True).query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
    print(f"\nWritten: void {row['event_id']} for {len(ids)} event(s). Run `restart` so the app reads it.")


def me() -> str:
    return subprocess.run(["gcloud", "config", "get-value", "account"], capture_output=True, text=True).stdout.strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("history"); h.add_argument("--pick"); h.add_argument("--actor"); h.add_argument("--since")
    h.add_argument("--limit", type=int, default=200)
    s = sub.add_parser("show"); s.add_argument("--pick", required=True); s.add_argument("--as-of")
    v = sub.add_parser("void"); v.add_argument("--event", action="append", required=True); v.add_argument("--reason", required=True)
    v.add_argument("--yes", action="store_true")
    r = sub.add_parser("restore"); r.add_argument("--pick", required=True); r.add_argument("--as-of", required=True)
    r.add_argument("--reason", required=True); r.add_argument("--yes", action="store_true")
    rs = sub.add_parser("restart"); rs.add_argument("--yes", action="store_true")
    for p in (h, s, v, r, rs):
        p.add_argument("--env", default="prod", choices=["prod", "test"])
    a = ap.parse_args()

    if a.cmd == "restart":
        service = "picking-app-prod" if a.env == "prod" else "picking-app"
        cmd = ["gcloud", "run", "services", "update", service, "--region=us-central1", f"--project={PROJECT}",
               f"--update-env-vars=PICK_RELOADED_AT={dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
               f"--impersonate-service-account={OPERATOR}"]
        print(" ".join(cmd))
        if a.yes:
            subprocess.run(cmd, check=True)
        else:
            print("DRY RUN (add --yes): a new revision with the same image; the app re-reads every event at start.")
        return

    evs = events(a.env, getattr(a, "pick", None))
    voided = voided_ids(evs)
    if a.cmd == "history":
        since = when(a.since)
        rows = [e for e in evs if (not a.actor or (e.get("actor") or "").lower() == a.actor.lower())
                and (not since or dt.datetime.fromisoformat(e["event_at"]) >= since)
                and (not a.pick or e["pick_id"] == a.pick)]
        for e in rows[-a.limit:]:
            print(line(e, voided))
        print(f"\n{len(rows)} event(s); {len(voided)} voided in {a.env}.")
    elif a.cmd == "show":
        cut = when(a.as_of)
        upto = [e for e in evs if not cut or dt.datetime.fromisoformat(e["event_at"]) <= cut]
        print(summary(tracker.fold(tracker.active(upto)).get(a.pick)))
    elif a.cmd == "void":
        known = {e["event_id"]: e for e in evs}
        missing = [i for i in a.event if i not in known]
        if missing:
            sys.exit(f"Not found in {a.env}: {', '.join(missing)}")
        picks = {known[i]["pick_id"] for i in a.event}
        for i in a.event:
            print("void:", line(known[i], voided))
        for pid in picks:
            if pid != tracker.CONFIG_PICK:
                after = tracker.fold(tracker.active(evs + [{"event_id": "x", "kind": tracker.VOID, "pick_id": pid,
                                                           "data": {"event_ids": a.event}}])).get(pid)
                print(f"\n{pid} now:   {summary(tracker.fold(tracker.active(evs)).get(pid))}\n{pid} after: {summary(after)}")
        write_void(a.env, sorted(picks)[0], a.event, a.reason, a.yes, me())
    elif a.cmd == "restore":
        cut = when(a.as_of)
        later = [e["event_id"] for e in evs if e["pick_id"] == a.pick and e["kind"] != tracker.VOID
                 and e["event_id"] not in voided and dt.datetime.fromisoformat(e["event_at"]) > cut]
        if not later:
            sys.exit("Nothing after that time for this pick.")
        print(f"{len(later)} event(s) after {cut.astimezone(MT):%m-%d %H:%M} MT would be voided:")
        for e in evs:
            if e["event_id"] in later:
                print("  ", line(e, voided))
        print(f"\nnow:   {summary(tracker.fold(tracker.active(evs)).get(a.pick))}")
        print(f"after: {summary(tracker.fold(tracker.active([e for e in evs if e['event_id'] not in later])).get(a.pick))}")
        write_void(a.env, a.pick, later, a.reason, a.yes, me())


if __name__ == "__main__":
    main()
