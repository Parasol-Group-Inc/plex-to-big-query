"""A&O ingest: machine status, counts and OEE that Conperio's A&O server sends us, into BigQuery.

Draft built 2026-12-14, NOT deployed: deploy once Conperio confirms they will send (docs/AO_INGEST.md).

    POST /v1/events      X-Api-Key: <key>   {"events": [ {...}, ... ]}   -> 200 {"accepted": n}
    GET  /health                                                       -> 200 {"ok": true}

Why an endpoint: A&O's data stays on its local server (Auto Record Production is off, so it never
reaches Plex), we have no local SQL Server, and Conperio offered "calling a web endpoint" (Niklas,
12-14). A&O pushes; nothing at the plant has to be reachable from outside.

Each event is one row of PlexOps.ao_machine_events (schema.sql). event_id is the sender's id and our
insertId, so a resend after a timeout does not double count (BigQuery drops a repeated insertId for
about a minute; the view ao_machine_events_dedup in schema.sql keeps the newest row per event_id for
anything later). A batch is all or nothing: one bad event refuses the batch with every error listed,
so A&O can fix and resend it whole.
"""
import datetime as dt
import hmac
import json
import os
import re

from flask import Flask, jsonify, request

PROJECT = os.environ.get("GCP_PROJECT", "voxdatalake")
TABLE = os.environ.get("AO_TABLE", f"{PROJECT}.PlexOps.ao_machine_events")
MAX_EVENTS = 1000
MAX_BYTES = 2 * 1024 * 1024
EVENT_TYPES = {"status", "count", "oee"}
STATUSES = {"running", "idle", "down", "setup", "off", "planned_stop", "unknown"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
_bq = None


def bq():
    global _bq
    if _bq is None:
        from google.cloud import bigquery
        _bq = bigquery.Client(project=PROJECT)
    return _bq


def keys():
    """Accepted keys: AO_INGEST_KEYS, comma-separated, so a key can be rotated without a gap."""
    return [k.strip() for k in os.environ.get("AO_INGEST_KEYS", "").split(",") if k.strip()]


def authorized(given):
    return bool(given) and any(hmac.compare_digest(given.encode(), k.encode()) for k in keys())


def parse_time(v):
    """ISO 8601 with an offset (2026-12-14T08:15:00-07:00 or ...Z). A time without an offset is refused:
    the plant is on Mountain time and the server may not be, so we never guess."""
    if not isinstance(v, str):
        return None
    try:
        t = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(dt.timezone.utc) if t.tzinfo else None


def num(v):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError
    return float(v)


def frac(v):
    x = num(v)
    if x is not None and not 0 <= x <= 2:
        raise ValueError
    return x


def text(v, n=200):
    if v is None:
        return None
    if not isinstance(v, (str, int)):
        raise ValueError
    return str(v).strip()[:n] or None


def validate(e, now):
    """(row, errors) for one event."""
    errs = []
    if not isinstance(e, dict):
        return None, ["not an object"]
    eid = e.get("event_id")
    if not isinstance(eid, str) or not re.fullmatch(r"[A-Za-z0-9_.:\-]{1,128}", eid):
        errs.append("event_id: 1-128 characters of letters, digits, _ . : -")
    et = e.get("event_type")
    if et not in EVENT_TYPES:
        errs.append(f"event_type: one of {sorted(EVENT_TYPES)}")
    wc = e.get("workcenter")
    if not (isinstance(wc, str) and wc.strip()):
        errs.append("workcenter: required (the Plex work center name, e.g. 'Bottling Line 2')")
    start = parse_time(e.get("start_time"))
    end = parse_time(e.get("end_time")) if e.get("end_time") is not None else None
    if start is None:
        errs.append("start_time: ISO 8601 with a UTC offset, e.g. 2026-12-14T08:15:00-07:00")
    if e.get("end_time") is not None and end is None:
        errs.append("end_time: ISO 8601 with a UTC offset, or null while the status is still open")
    if start and end and end < start:
        errs.append("end_time is before start_time")
    if start and start > now + dt.timedelta(minutes=10):
        errs.append("start_time is in the future")
    status = e.get("status")
    if et == "status" and status not in STATUSES:
        errs.append(f"status: one of {sorted(STATUSES)} for a status event")
    if et != "status" and status is not None and status not in STATUSES:
        errs.append(f"status: one of {sorted(STATUSES)} or absent")
    row = None
    try:
        row = {
            "event_id": eid,
            "event_type": et,
            "workcenter": text(e.get("workcenter")),
            "workcenter_key": int(e["workcenter_key"]) if e.get("workcenter_key") is not None else None,
            "start_time": start.isoformat() if start else None,
            "end_time": end.isoformat() if end else None,
            "status": status,
            "reason": text(e.get("reason")),
            "job_no": text(e.get("job_no"), 50),
            "part_no": text(e.get("part_no"), 100),
            "good_qty": num(e.get("good_qty")),
            "scrap_qty": num(e.get("scrap_qty")),
            "ideal_rate_per_hour": num(e.get("ideal_rate_per_hour")),
            "availability": frac(e.get("availability")),
            "performance": frac(e.get("performance")),
            "quality": frac(e.get("quality")),
            "oee": frac(e.get("oee")),
            "payload": json.dumps(e, separators=(",", ":"), ensure_ascii=False)[:20000],
        }
    except (ValueError, TypeError, KeyError):
        errs.append("numbers: good_qty, scrap_qty, ideal_rate_per_hour must be numbers; availability, "
                    "performance, quality, oee fractions between 0 and 2 (0.85 = 85%); workcenter_key an integer")
    return row, errs


@app.get("/health")
def health():
    return jsonify(ok=True, keys_configured=len(keys()) > 0)


@app.post("/v1/events")
def events():
    if not keys():
        return jsonify(error="the endpoint has no key configured"), 503
    if not authorized(request.headers.get("X-Api-Key", "")):
        return jsonify(error="missing or wrong X-Api-Key"), 401
    body = request.get_json(silent=True)
    evs = body.get("events") if isinstance(body, dict) else None
    if not isinstance(evs, list) or not evs:
        return jsonify(error='body must be JSON {"events": [ ... ]} with at least one event'), 400
    if len(evs) > MAX_EVENTS:
        return jsonify(error=f"at most {MAX_EVENTS} events per call"), 413
    now = dt.datetime.now(dt.timezone.utc)
    rows, errors, seen = [], [], set()
    for i, e in enumerate(evs):
        row, errs = validate(e, now)
        if row and row["event_id"] in seen:
            errs.append("event_id repeated in this batch")
        if errs:
            errors.append({"index": i, "event_id": e.get("event_id") if isinstance(e, dict) else None, "errors": errs})
        else:
            seen.add(row["event_id"])
            row["received_at"] = now.isoformat()
            row["sender"] = str(body.get("sender") or "")[:100] or None
            rows.append(row)
    if errors:
        return jsonify(error="no events were stored; fix these and resend the batch", events=errors), 422
    failed = bq().insert_rows_json(TABLE, rows, row_ids=[r["event_id"] for r in rows])
    if failed:
        print(json.dumps({"severity": "ERROR", "message": "ao_ingest insert failed", "errors": failed})[:5000])
        return jsonify(error="storage failed; resend the same batch (event_id makes it safe)"), 503
    print(json.dumps({"severity": "INFO", "message": f"ao_ingest stored {len(rows)} event(s)",
                      "types": sorted({r['event_type'] for r in rows})}))
    return jsonify(accepted=len(rows))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
