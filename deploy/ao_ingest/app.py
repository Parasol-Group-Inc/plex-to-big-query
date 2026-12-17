"""A&O ingest: machine status, counts and OEE that Conperio's A&O server sends us, into BigQuery.

v2, 2026-12-16, after Gerard Lucas's answers (Conperio): A&O sends the CURRENT state of a work center
(status, job, part) on a status or job change and on a timer, with counts and OEE per hour / shift /
day and counts per setup. It has no start/end time of past statuses, so BigQuery rebuilds them from
consecutive messages. Built and tested; NOT deployed until Conperio has seen the demo (docs/AO_INGEST.md).

    POST /v1/messages      the ingest call (auth per settings; default header X-Api-Key)
         ?dry_run=1        or header X-Dry-Run: 1 -> validate and show what would be stored, store nothing
    POST /v1/events        same (the name in the first draft of the spec)
    GET  /health           {"ok": true, ...}
    GET  /admin            settings page (needs an admin key, typed in the page)
    /admin/api/*           JSON behind X-Admin-Key

Everything Conperio might ask to change is a setting (settings.py), saved as a new version from /admin.
The keys are not settings: Secret Manager, env AO_INGEST_KEYS and AO_ADMIN_KEYS (comma-separated, so a
key can be rotated without a gap).

Storage (AO_STORE=bigquery, the default; =file for local runs and the demo):
  PlexOps.ao_messages       one row per message (insertId = message id: a quick resend does not double)
  PlexOps.ao_metrics        one row per message x (scope, period)
  PlexOps.ao_ingest_calls   one row per call, refused ones included, so we can see what A&O tried
  PlexOps.ao_ingest_settings  the settings versions
"""
import base64
import collections
import datetime as dt
import hmac
import ipaddress
import json
import os
import pathlib
import threading

from flask import Flask, jsonify, request, send_file

import ingest
import settings as cfg

PROJECT = os.environ.get("GCP_PROJECT", "voxdatalake")
DATASET = os.environ.get("AO_DATASET", f"{PROJECT}.PlexOps")
STORE = os.environ.get("AO_STORE", "bigquery")
LOCAL_DIR = pathlib.Path(os.environ.get("AO_LOCAL_DIR", "/tmp/ao_ingest"))
HERE = pathlib.Path(__file__).resolve().parent
MAX_BYTES = 4 * 1024 * 1024

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
_bq = None
_recent_calls = collections.deque(maxlen=100)  # this instance's last calls, for /admin even if BigQuery lags
_lock = threading.Lock()


def bq():
    global _bq
    if _bq is None:
        from google.cloud import bigquery
        _bq = bigquery.Client(project=PROJECT)
    return _bq


def table(name):
    return f"{DATASET}.{name}"


class FileSink:
    """Local stand-in for the BigQuery tables: one JSON-lines file per table."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def insert(self, name, rows, ids=None):
        with _lock, open(self.folder / f"{name}.jsonl", "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, default=str) + "\n")
        return []

    def read(self, name, n):
        p = self.folder / f"{name}.jsonl"
        if not p.exists():
            return []
        lines = p.read_text(encoding="utf-8").splitlines()[-n:]
        return [json.loads(x) for x in reversed(lines) if x.strip()]


class BigQuerySink:
    def insert(self, name, rows, ids=None):
        return bq().insert_rows_json(table(name), rows, row_ids=ids)

    def read(self, name, n):
        order = {"ao_messages": "received_at", "ao_ingest_calls": "received_at"}[name]
        sql = (f"SELECT * FROM `{table(name)}` WHERE DATE({order}) >= DATE_SUB(CURRENT_DATE(), INTERVAL 7 DAY) "
               f"ORDER BY {order} DESC LIMIT {int(n)}")
        return [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(r).items()}
                for r in bq().query(sql).result()]


if STORE == "file":
    sink = FileSink(LOCAL_DIR)
    store = cfg.Store(cfg.FileBackend(str(LOCAL_DIR / "settings.jsonl")))
else:
    sink = BigQuerySink()
    store = cfg.Store(cfg.BigQueryBackend(bq, table("ao_ingest_settings")))


def env_keys(var):
    return [k.strip() for k in os.environ.get(var, "").split(",") if k.strip()]


def matches(given, var):
    return bool(given) and any(hmac.compare_digest(given.encode(), k.encode()) for k in env_keys(var))


def presented_key(s):
    """The key the caller sent, read the way settings.auth says."""
    a = s["auth"]
    mode = a["mode"]
    if mode == "api_key_header":
        return request.headers.get(a["header_name"], "")
    if mode == "bearer":
        h = request.headers.get("Authorization", "")
        return h[7:].strip() if h[:7].lower() == "bearer " else ""
    if mode == "basic":
        h = request.headers.get("Authorization", "")
        if h[:6].lower() != "basic ":
            return ""
        try:
            user, _, pw = base64.b64decode(h[6:].strip()).decode().partition(":")
        except Exception:  # noqa: BLE001 - malformed header = no key
            return ""
        return pw if user == a["basic_user"] else ""
    if mode == "query_param":
        return request.args.get(a["query_param"], "")
    return ""


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or ""


def ip_allowed(s):
    nets = s["ip_allowlist"]
    if not nets:
        return True
    try:
        ip = ipaddress.ip_address(client_ip())
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n, strict=False) for n in nets)


def log_call(now, code, version, n_msgs=0, n_metrics=0, errors=None, dry=False, body_text=""):
    row = {
        "received_at": now.isoformat(),
        "status_code": code,
        "dry_run": dry,
        "messages": n_msgs,
        "metrics": n_metrics,
        "errors": json.dumps(errors, default=str)[:20000] if errors else None,
        "client_ip": client_ip()[:64],
        "user_agent": request.headers.get("User-Agent", "")[:200] or None,
        "settings_version": version,
        "body_excerpt": body_text[:4000] or None,
    }
    _recent_calls.appendleft(row)
    print(json.dumps({"severity": "INFO" if code < 400 else "WARNING", "message": f"ao_ingest call {code}",
                      "messages": n_msgs, "metrics": n_metrics, "dry_run": dry,
                      "errors": (errors or [])[:5]}, default=str)[:5000])
    try:
        failed = sink.insert("ao_ingest_calls", [row])
        if failed:
            print(json.dumps({"severity": "ERROR", "message": "ao_ingest call log failed", "errors": failed})[:3000])
    except Exception as e:  # noqa: BLE001 - the call log must never break ingestion
        print(json.dumps({"severity": "ERROR", "message": f"ao_ingest call log failed: {e}"})[:3000])


@app.get("/health")
def health():
    version, s = store.current()
    return jsonify(ok=True, keys_configured=bool(env_keys("AO_INGEST_KEYS")), accepting=s["accepting"],
                   settings_version=version, auth=s["auth"]["mode"])


@app.post("/v1/messages")
@app.post("/v1/events")
def receive():
    now = dt.datetime.now(dt.timezone.utc)
    version, s = store.current()
    body_text = request.get_data(as_text=True)[:MAX_BYTES]
    dry = request.args.get("dry_run") in ("1", "true") or request.headers.get("X-Dry-Run") in ("1", "true")

    def refuse(code, msg, errors=None, extra=None):
        log_call(now, code, version, errors=errors or [msg], dry=dry, body_text=body_text)
        r = jsonify(error=msg, **({"messages": errors} if errors else {}), **(extra or {}))
        return r, code

    if not env_keys("AO_INGEST_KEYS"):
        return refuse(503, "the endpoint has no key configured")
    if not ip_allowed(s):
        return refuse(403, "this address is not on the allow list")
    if not matches(presented_key(s), "AO_INGEST_KEYS"):
        how = {"api_key_header": f"header {s['auth']['header_name']}", "bearer": "Authorization: Bearer <key>",
               "basic": f"Basic auth, user {s['auth']['basic_user']}, the key as password",
               "query_param": f"?{s['auth']['query_param']}=<key>"}[s["auth"]["mode"]]
        return refuse(401, f"missing or wrong key (send it as {how})")
    if not s["accepting"] and not dry:
        r, code = refuse(503, "not accepting right now; keep the messages and retry")
        r.headers["Retry-After"] = "60"
        return r, code
    try:
        body = json.loads(body_text) if body_text.strip() else None
    except ValueError:
        return refuse(400, "the body is not valid JSON")
    try:
        rows, metrics, errors = ingest.process(body, s, now)
    except ingest.Bad as e:
        return refuse(400, str(e))
    if errors and not s["body"]["partial_accept"]:
        return refuse(422, "no messages were stored; fix these and resend the batch", errors=errors)
    for r in rows:
        r.update(received_at=now.isoformat(), settings_version=version)
    for m in metrics:
        m["received_at"] = now.isoformat()
    if dry:
        log_call(now, 200, version, len(rows), len(metrics), errors, True, body_text)
        return jsonify(dry_run=True, would_accept=len(rows), rejected=errors, settings_version=version,
                       messages=rows, metrics=metrics)
    if rows:
        failed = sink.insert("ao_messages", rows, [r["message_id"] for r in rows])
        if not failed and metrics:
            failed = sink.insert("ao_metrics", metrics, [m["metric_id"] for m in metrics])
        if failed:
            print(json.dumps({"severity": "ERROR", "message": "ao_ingest insert failed", "errors": failed})[:5000])
            return refuse(503, "storage failed; resend the same batch (the message ids make it safe)")
    log_call(now, 200, version, len(rows), len(metrics), errors, False, body_text if errors else "")
    out = {"accepted": len(rows), "metrics": len(metrics)}
    if errors:
        out["rejected"] = errors
    return jsonify(out)


# ---------------------------------------------------------------- admin

def admin_ok():
    return matches(request.headers.get("X-Admin-Key", ""), "AO_ADMIN_KEYS")


@app.get("/admin")
def admin_page():
    return send_file(HERE / "admin.html")


@app.before_request
def guard_admin_api():
    if request.path.startswith("/admin/api/") and not admin_ok():
        return jsonify(error="missing or wrong admin key"), 401
    return None


@app.get("/admin/api/state")
def admin_state():
    version, s = store.current()
    hist = store.history(20)
    return jsonify(version=version, settings=s, defaults=cfg.DEFAULTS, history=hist,
                   statuses=cfg.CANONICAL_STATUSES, scopes=cfg.SCOPES,
                   message_fields=cfg.MESSAGE_FIELDS, metric_fields=cfg.METRIC_FIELDS,
                   keys_configured=bool(env_keys("AO_INGEST_KEYS")), store=STORE,
                   endpoint=request.host_url.rstrip("/") + "/v1/messages")


@app.put("/admin/api/settings")
def admin_save():
    body = request.get_json(silent=True) or {}
    if not isinstance(body.get("settings"), dict):
        return jsonify(error="send {settings, note, saved_by}"), 400
    version, problems = store.save(body["settings"], body.get("saved_by"), body.get("note"))
    if problems:
        return jsonify(error="not saved", problems=problems), 422
    print(json.dumps({"severity": "NOTICE", "message": f"ao_ingest settings v{version} saved",
                      "by": body.get("saved_by"), "note": body.get("note")}))
    return jsonify(version=version)


@app.post("/admin/api/try")
def admin_try():
    """Run a sample body through the pipeline with the given (draft) or current settings. Stores nothing."""
    body = request.get_json(silent=True) or {}
    version, current = store.current()
    s = cfg.with_defaults(body["settings"]) if isinstance(body.get("settings"), dict) else current
    problems = cfg.validate(s)
    if problems:
        return jsonify(error="these settings are not valid", problems=problems), 422
    now = dt.datetime.now(dt.timezone.utc)
    try:
        rows, metrics, errors = ingest.process(body.get("body"), s, now)
    except ingest.Bad as e:
        return jsonify(status=400, error=str(e))
    code = 422 if errors and not s["body"]["partial_accept"] else 200
    return jsonify(status=code, messages=rows, metrics=metrics, rejected=errors,
                   stored=[] if code == 422 else [r["message_id"] for r in rows])


@app.get("/admin/api/recent")
def admin_recent():
    _, s = store.current()
    try:
        calls = sink.read("ao_ingest_calls", 50)
        msgs = sink.read("ao_messages", 200)
        source = STORE
    except Exception as e:  # noqa: BLE001 - show this instance's memory if BigQuery is unavailable
        calls, msgs, source = list(_recent_calls)[:50], [], f"memory ({e.__class__.__name__})"
    now = dt.datetime.now(dt.timezone.utc)
    late_after = dt.timedelta(minutes=s["expected_every_minutes"])
    seen = {}
    for m in msgs:
        wc = m.get("workcenter")
        if wc and wc not in seen:
            t = dt.datetime.fromisoformat(m["received_at"])
            seen[wc] = {"workcenter": wc, "last_received": m["received_at"], "status": m.get("status"),
                        "job_no": m.get("job_no"), "late": now - t > late_after}
    return jsonify(source=source, calls=calls, messages=msgs[:50], workcenters=sorted(seen.values(),
                   key=lambda w: w["workcenter"]))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
