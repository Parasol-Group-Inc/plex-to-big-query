"""Vox picking tracker (2026-12-01): creators assign picks, pickers follow them on a shared tablet.
NO MOVES: pickers move containers in Plex on the handheld (Plex stamps who and when); this app makes the
lists, suggests containers by the floor's rules and records what was picked for which job.
docs/PICKING_TRACKER.md; spec: Jennilyn's "Vox Picking App · Requirements v1" and her wireframe.

  /                       Pick board (everyone views; approved creators act)
  /new?job=897            Create pick (approved creators): job read live, materials with suggestions, lot locks
  /picks/<id>             One pick: lines, containers by pallet, history; creators reassign / edit / cancel
  /tablet                 Who's picking? (shared tablet: tap your name)
  /tablet/<employee id>   Picker view: my picks, one material at a time, pallets collapsed, running total
  /recent                 Recently picked: what went to each line for which job (last 5 business days)
  /admin                  Rules, approved creators, pickers (approved creators; no deploy needed)

Plex reads (read only): the REST API, live (jobs, operations, BOM, parts, employees, locations, containers,
lots); our BigQuery copy for what the API lacks (workcenter groups, location groups, job sets: daily-cache data).
Every change is an event in BigQuery PlexOps.pick_events (store.Store).

Run locally (Plex TEST; events in etl-manual/pick_events_test.jsonl):
  PLEX_ENV=test python deploy/picking_tracker/app.py      ->  http://127.0.0.1:8086
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import os
import re
import secrets
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import Flask, abort, flash, has_request_context, redirect, render_template, request, session, url_for

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# Connection fail-safe (12-07): a Plex read gives up after 20 s (3 tries, under a minute in all), so a hung Plex shows
# "Plex is not answering" instead of a blank page that Cloud Run cuts at 120 s.
os.environ.setdefault("PLEX_API_TIMEOUT", "20")
sys.path.append(str(HERE.parent / "picking_app"))   # the read-only REST client, shared with the old app (after HERE)
import tracker  # noqa: E402
from plex_api import PlexApi  # noqa: E402
from store import Refused, Store  # noqa: E402

ENV = os.environ.get("PLEX_ENV", "test").lower()
MT = __import__("zoneinfo").ZoneInfo("America/Denver")
IAP_REQUIRED = os.environ.get("PICK_IAP_REQUIRED") == "1"
RECENT_DAYS = int(os.environ.get("PICK_RECENT_DAYS", "5"))
MORE_UNITS = int(os.environ.get("PICK_MORE_UNITS", "40"))
LIVE_TTL = int(os.environ.get("PICK_LIVE_TTL", "60"))          # containers: "under a minute old"
# The production app's address, linked from the test app's banner (docs/PICKING_TRACKER.md "Two apps").
# Job-set picks (12-07, Jennilyn: the team asked to pick Blending / Pre-Weigh by job set instead of by job). One pick
# holds a line per member job, each line keeping its own job number. TEST app only until the team approves it.
JOBSET_PICKS = os.environ.get("PICK_JOBSET", "0" if ENV == "prod" else "1") == "1"
PROD_URL = os.environ.get("PICK_PROD_URL", "https://picking-app-prod-651304971296.us-central1.run.app")
COPY_DATASET = os.environ.get("PICK_COPY_DATASET", "PlexProd" if ENV == "prod" else "PlexTest")
# Approved creators come from config (admin screen). These may always act, so the list can be started.
BOOTSTRAP = {e.strip().lower() for e in os.environ.get(
    "PICK_BOOTSTRAP_CREATORS", "" if os.environ.get("K_SERVICE") else "local").split(",") if e.strip()}
REPO = HERE.parents[1]

app = Flask(__name__, template_folder=str(HERE / "templates"))
# A key that survives restarts (else every open tablet gets "page out of date" after a scale to zero).
app.secret_key = os.environ.get("PICKING_SECRET") or (
    hashlib.sha256(b"picking-tracker-flask:" + os.environ["PLEX_API_SECRET"].encode()).hexdigest()
    if os.environ.get("PLEX_API_SECRET") else secrets.token_hex(32))
app.config.update(SESSION_COOKIE_SECURE=bool(os.environ.get("K_SERVICE")), SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30))
api = PlexApi(ENV)
store = Store(ENV, path=None if os.environ.get("PICK_STORE", "bigquery" if os.environ.get("K_SERVICE") else "file") == "bigquery"
              else os.environ.get("PICK_EVENTS_FILE", str(REPO / "etl-manual" / f"pick_events_{ENV}.jsonl")))
_pool = ThreadPoolExecutor(int(os.environ.get("PICK_WORKERS", "12")))
_side = ThreadPoolExecutor(int(os.environ.get("PICK_WORKERS", "12")))   # lots / names next to containers (own pool: no deadlock)
_cache: dict = {}
_cache_lock = threading.Lock()
_key_locks: dict = {}
_jwt_ok: dict = {}


# ── identity and safety ─────────────────────────────────────────────────────
def _verify_iap(token: str) -> str | None:
    key = hashlib.sha256(token.encode()).hexdigest()
    hit = _jwt_ok.get(key)
    if hit and hit[1] > time.time():
        return hit[0]
    try:
        from google.auth.transport import requests as ga_requests
        from google.oauth2 import id_token
        claims = id_token.verify_token(token, ga_requests.Request(), audience=os.environ.get("PICK_IAP_AUDIENCE") or None,
                                       certs_url="https://www.gstatic.com/iap/verify/public_key")
        if claims.get("iss") != "https://cloud.google.com/iap" or not claims.get("email"):
            return None
        _jwt_ok[key] = (claims["email"], float(claims.get("exp", time.time() + 300)))
        return claims["email"]
    except Exception as e:  # noqa: BLE001
        app.logger.warning("IAP JWT not verified: %s", e)
        return None


def who() -> str:
    if not has_request_context():
        return os.environ.get("PICK_USER", "local")
    if getattr(request, "_who", None):
        return request._who
    tok = request.headers.get("X-Goog-IAP-JWT-Assertion")
    hdr = request.headers.get("X-Goog-Authenticated-User-Email", "")
    if tok:
        u = _verify_iap(tok) or "unverified"
    elif IAP_REQUIRED:
        u = "unverified"
    else:
        u = hdr.split(":", 1)[-1] if hdr else os.environ.get("PICK_USER", "local")
    request._who = u
    return u


def creator_row(email: str | None = None) -> dict | None:
    store.load()
    email = (email or who()).lower()
    row = store.config["creator"].get(email)
    if row and row.get("active", True):
        return {"email": email, **(row.get("value") or {})}
    if email in BOOTSTRAP:
        return {"email": email, "name": email.split("@")[0], "areas": []}
    return None


def is_creator() -> bool:
    return creator_row() is not None


def creator_name(email: str | None) -> str:
    row = creator_row(email) if email else None
    return (row or {}).get("name") or (email or "").split("@")[0]


def creator_only(fn):
    @functools.wraps(fn)
    def wrap(*a, **k):
        if not is_creator():
            if request.method == "GET":
                return render_template("denied.html"), 403
            abort(403)
        return fn(*a, **k)
    return wrap


def csrf_token() -> str:
    session.permanent = True            # the shared tablet keeps its token for 30 days
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


@app.before_request
def _guard():
    if request.method == "POST":
        tok = request.form.get("csrf") or request.headers.get("X-CSRF-Token")
        if not tok or not secrets.compare_digest(str(tok), str(session.get("csrf", ""))):
            if request.headers.get("X-CSRF-Token") is not None:
                return {"ok": False, "error": "This page is out of date. Reload it and try again."}, 400
            try:
                return render_template("error.html", code=400, back=_back(),
                                       msg="This page was open too long (its form expired). Reload it and do it again."), 400
            except Exception:  # noqa: BLE001
                return "This page is out of date. Go back, reload it and try again.", 400
        if IAP_REQUIRED and who() == "unverified":
            return "Your sign-in could not be verified. Reload the page.", 403
        # 12-07 audit: a double tap (or a resubmitted form) saved twice: two identical picks, two "done" events.
        # Every form carries a token made when the page loaded (base.html); a token seen before is not saved again.
        once = request.form.get("once")
        if once:
            with _ONCE_LOCK:
                now = time.time()
                for k in [k for k, t in _ONCE.items() if now - t > 6 * 3600]:
                    del _ONCE[k]
                seen = once in _ONCE
                _ONCE[once] = now
            if seen:
                flash("Already saved: that button was pressed twice, so it was saved once.", "ok")
                return redirect(_back())


_ONCE: dict = {}
_ONCE_LOCK = threading.Lock()


def _back() -> str:
    """Where to send someone back to: the page they came from (same site only), else the board."""
    ref = request.referrer or ""
    return ref if ref.startswith(request.host_url) else url_for("board")


def _plex_down(e) -> bool:
    try:
        import requests
        return isinstance(e, requests.RequestException)
    except ImportError:
        return False


@app.errorhandler(Exception)
def _any_error(e):
    """Plex unreachable or another unexpected error: a page that says so, never a bare server error (12-07)."""
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return _error_page(e)
    app.logger.error("unhandled on %s: %r", request.path, e)
    if _plex_down(e):
        msg = ("Plex is not answering right now (it may be slow or down). Nothing was lost: what you ticked is saved. "
               "Try again in a minute.")
        if request.headers.get("X-CSRF-Token") is not None:
            return {"ok": False, "error": "Not saved: Plex is not answering. It retries with your next tick."}, 503
        try:
            return render_template("error.html", code=503, msg=msg, back=_back()), 503
        except Exception:  # noqa: BLE001
            return msg, 503
    return _error_page(e)


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(500)
def _error_page(e):
    """12-07 audit: errors were bare server pages with no way back."""
    code = getattr(e, "code", 500) or 500
    if request.headers.get("X-CSRF-Token") is not None or request.path.startswith("/api/"):
        return {"ok": False, "error": f"Error {code}. Reload the page."}, code
    if code >= 500:
        app.logger.error("page error on %s: %s", request.path, getattr(e, "original_exception", e))
    msg = {400: "That request was not complete. Go back, reload the page and try again.",
           403: "Only approved pick creators can do this. Ask Jennilyn or Emilio to add you on the Admin page.",
           404: "That page or pick does not exist (it may have been cancelled or the link is old).",
           }.get(code, "Something went wrong on our side. Nothing was saved. Try again; if it keeps happening, tell Emilio.")
    try:
        return render_template("error.html", code=code, msg=msg, back=_back()), code
    except Exception:  # noqa: BLE001 - the error page must never fail
        return f"{msg} <a href='/'>Back to the pick board</a>", code


@app.after_request
def _headers(resp):
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return resp


# ── reads, cached; one call per key at a time (many tablets refreshing share it) ──
def cached(key, ttl: int, fn, refresh: bool = False):
    with _cache_lock:
        hit = _cache.get(key)
        lock = _key_locks.setdefault(key, threading.Lock())
    if hit and not refresh and time.time() - hit[0] < ttl:
        return hit[1]
    with lock:
        with _cache_lock:
            hit = _cache.get(key)
        if hit and time.time() - hit[0] < (2 if refresh else ttl):   # another request just read it
            return hit[1]
        value = fn()
        with _cache_lock:
            _cache[key] = (time.time(), value)
        return value


def rules() -> dict:
    store.load()
    return tracker.rules_from(store.config)


def all_jobs(refresh=False) -> dict:
    """jobNumber -> job. The API ignores a job-number filter, but all ~5,700 jobs come in about 1 s."""
    return cached("jobs", 60, lambda: {str(j.get("jobNumber")): j for j in api.get("/scheduling/v1/jobs") or []}, refresh)


def find_job(job_no: str) -> dict | None:
    job_no = (job_no or "").strip()
    return all_jobs().get(job_no) or all_jobs(refresh=True).get(job_no)


def employees() -> list[dict]:
    return cached("employees", 3600, lambda: [e for e in api.get("/mdm/v1/employees") or [] if e.get("status") == "Active"])


def person(e: dict) -> dict:
    return {"id": e["id"], "name": f"{(e.get('firstName') or '').strip()} {(e.get('lastName') or '').strip()}".strip(),
            "position": e.get("position") or "", "user_id": e.get("userId")}


def everyone() -> list[dict]:
    return sorted((person(e) for e in employees()), key=lambda p: p["name"])


def person_by_id(pid: str) -> dict | None:
    return next((p for p in everyone() if p["id"] == pid), None)


def pickers() -> list[dict]:
    """Active pickers: Plex employees whose position matches the rule (Warehouse Technicians), plus people added as
    "Other"; minus anyone switched off on the admin screen."""
    rx = [re.compile(p, re.I) for p in rules()["picker_positions"]]
    conf = store.config["picker"]
    out = []
    for p in everyone():
        row = conf.get(p["id"])
        by_position = any(r.search(p["position"]) for r in rx)
        if row is not None and not row.get("active", True):
            continue
        if by_position or row is not None:
            out.append({**p, "source": "Warehouse Technician" if by_position else "Other"})
    return out


def add_other_picker(pp: dict) -> None:
    if not any(x["id"] == pp["id"] for x in pickers()):
        store.add(tracker.CONFIG_PICK, "config", {"list": "picker", "key": pp["id"], "active": True,
                                                  "value": {"name": pp["name"], "source": "Other"}}, actor=who())


def locations() -> list[dict]:
    return cached("locations", 3600, lambda: api.get("/inventory/v1/inventory-definitions/locations") or [])


def bq_rows(sql: str, **params) -> list[dict]:
    from google.cloud import bigquery
    client = store._client() if not store.path else bigquery.Client(project="voxdatalake")
    cfg = bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter(k, "STRING", v) for k, v in params.items()])
    return [dict(r) for r in client.query(sql.replace("{ds}", f"voxdatalake.{COPY_DATASET}"), job_config=cfg).result()]


def loc_groups() -> dict | None:
    """location -> Plex location group, from our copy (part_routing ETL). None until that table exists."""
    def get():
        try:
            return {r["Location"]: r["Location_Group"] for r in bq_rows(
                "SELECT l.Location, g.Location_Group FROM `{ds}.raw_Common_v_Location` l "
                "JOIN `{ds}.raw_Common_v_Location_Group` g "
                "ON SAFE_CAST(g.Location_Group_Key AS INT64) = SAFE_CAST(l.Location_Group_Key AS INT64)")}
        except Exception as e:  # noqa: BLE001 - name rules still apply
            app.logger.warning("location groups unavailable: %s", e)
            return None
    return cached("loc_groups", 6 * 3600, get)


COPY_TABLES = ("raw_Common_v_Location", "raw_Common_v_Location_Group", "raw_Part_v_Job_Set", "raw_Part_v_Job_Set_Member",
               "raw_Part_v_Workcenter")


def copy_refreshed() -> str | None:
    """When our BigQuery copy of the reference data (location groups, job sets, workcenter groups) was last refreshed,
    for the header (12-03: "Plex Prod, and the latest copy refresh time"). Metadata only; cached 10 minutes."""
    def get():
        try:
            rows = bq_rows("SELECT TIMESTAMP_MILLIS(MAX(last_modified_time)) AS t FROM `{ds}.__TABLES__` "
                           "WHERE table_id IN UNNEST(@t)".replace("@t", "[" + ",".join(f"'{t}'" for t in COPY_TABLES) + "]"))
            return rows[0]["t"].isoformat() if rows and rows[0]["t"] else None
        except Exception as e:  # noqa: BLE001
            app.logger.warning("copy refresh time unavailable: %s", e)
            return None
    return cached(("copy_refreshed",), 600, get)


def wc_groups() -> dict:
    """workcenter code -> Plex workcenter group (Bottling, Blending, Pre-Weigh, Labeling, Printing ...)."""
    def get():
        try:
            return {r["Workcenter_Code"]: r["Workcenter_Group"] for r in bq_rows(
                "SELECT Workcenter_Code, Workcenter_Group FROM `{ds}.raw_Part_v_Workcenter`")}
        except Exception as e:  # noqa: BLE001
            app.logger.warning("workcenter groups unavailable: %s", e)
            return {}
    return cached("wc_groups", 6 * 3600, get)


def job_set_of(job_no: str) -> str | None:
    def get():
        try:
            rows = bq_rows("SELECT CAST(s.Job_Set_No AS STRING) AS n FROM `{ds}.raw_Part_v_Job` j "
                           "JOIN `{ds}.raw_Part_v_Job_Set_Member` m ON SAFE_CAST(m.Job_Key AS INT64) = SAFE_CAST(j.Job_Key AS INT64) "
                           "JOIN `{ds}.raw_Part_v_Job_Set` s ON SAFE_CAST(s.Job_Set_Key AS INT64) = SAFE_CAST(m.Job_Set_Key AS INT64) "
                           "WHERE CAST(j.Job_No AS STRING) = @no LIMIT 1", no=job_no)
            return rows[0]["n"] if rows else None
        except Exception as e:  # noqa: BLE001 - shown as unknown
            app.logger.warning("job set unavailable: %s", e)
            return None
    return cached(("jobset", job_no), 3600, get)


def set_info(set_no: str) -> dict | None:
    """A Plex job set from our copy: its description, due date and member job numbers (Part_v_Job_Set_Member)."""
    def get():
        rows = bq_rows("SELECT CAST(s.Job_Set_No AS STRING) AS set_no, s.Description AS descr, CAST(s.Due_Date AS STRING) AS due, "
                       "CAST(j.Job_No AS STRING) AS job_no FROM `{ds}.raw_Part_v_Job_Set` s "
                       "JOIN `{ds}.raw_Part_v_Job_Set_Member` m ON SAFE_CAST(m.Job_Set_Key AS INT64) = SAFE_CAST(s.Job_Set_Key AS INT64) "
                       "JOIN `{ds}.raw_Part_v_Job` j ON SAFE_CAST(j.Job_Key AS INT64) = SAFE_CAST(m.Job_Key AS INT64) "
                       "WHERE CAST(s.Job_Set_No AS STRING) = @no", no=set_no)
        if not rows:
            return None
        jobs = sorted({r["job_no"] for r in rows}, key=lambda x: (len(x), x))
        return {"set_no": set_no, "descr": rows[0]["descr"] or "", "due": rows[0]["due"], "jobs": jobs}
    return cached(("set", set_no), 600, get)


def source(job_no: str = "", set_no: str = "") -> dict:
    """What a pick is made from: one job, or (JOBSET_PICKS) every open job of a job set. Returns {error} or
    {job: the job shown on the page (the set's first open job for a set), jobs, lines: BOM lines each with its job,
    set: set_info or None, closed: member jobs left out because they are closed}."""
    if set_no:
        if not JOBSET_PICKS:
            return {"error": "Picks by job set are not switched on in this app."}
        info = safe(lambda: set_info(set_no), None)
        if not info:
            return {"error": f"Job set {set_no} is not in our copy of Plex (refreshed every morning)."}
        found = [j for j in _pool.map(find_job, info["jobs"]) if j]
        jobs = [j for j in found if j.get("jobStatus") not in tracker.CLOSED_JOB]
        closed = [j["jobNumber"] for j in found if j.get("jobStatus") in tracker.CLOSED_JOB]
        if not jobs:
            return {"error": f"Job set {set_no} has no open jobs in Plex ({len(closed)} closed)."}
    else:
        job = find_job(job_no)
        if not job:
            return {"error": f"Job {job_no} is not in Plex."}
        if job.get("jobStatus") in tracker.CLOSED_JOB:
            return {"error": f"Job {job_no} is {job['jobStatus']} in Plex: closed jobs cannot be picked."}
        info, jobs, closed = None, [job], []
    lines = []
    for j, ls in zip(jobs, _pool.map(bom_lines, jobs)):
        lines += [{**l, "job_no": j["jobNumber"], "job_id": j["id"]} for l in ls]
    return {"job": jobs[0], "jobs": jobs, "lines": lines, "set": info, "closed": closed}


def loc_index() -> dict:
    return cached(("loc_index", store.version), 3600, lambda: tracker.location_index(locations(), loc_groups(), rules()))


def dest_options():
    return tracker.destination_options(locations(), wc_groups(), rules())


def part(part_id: str) -> dict:
    return cached(("part", part_id), 3600, lambda: api.get(f"/mdm/v1/parts/{part_id}") or {})


def bom(part_id: str) -> list[dict]:
    return cached(("bom", part_id), 600, lambda: [b for b in api.get("/engineering/v1/boms", partId=part_id) or []
                                                    if b.get("active", True)])


def operations(job_id: str) -> list[dict]:
    return cached(("ops", job_id), 60, lambda: api.get(f"/scheduling/v1/jobs/{job_id}/operations") or [])


def containers(part_id: str, fresh=False) -> list[dict]:
    v = cached(("cont", part_id), LIVE_TTL, lambda: api.containers_for_part(part_id), fresh)
    if not v and not fresh:
        # Audit 12-02 (B4): Plex answers a failed or timed-out read as "no containers" (404 -> []), which was cached
        # for a minute and saved picks with an empty plan. An empty answer is never trusted from the cache: read again.
        v = api.containers_for_part(part_id)
        with _cache_lock:
            _cache[("cont", part_id)] = (time.time(), v)
    return v


def lots(part_id: str) -> dict:
    return cached(("lots", part_id), 600, lambda: tracker.lot_index(api.lots_for_part(part_id)))


def today_mt() -> dt.date:
    return dt.datetime.now(MT).date()


def candidates(part_id: str, except_pick: str | None = None, fresh=False, lock: dict | None = None) -> list[dict]:
    store.load()
    f_lots = _side.submit(lots, part_id)                 # ~2 s each for a big part: read both at once
    conts = containers(part_id, fresh)
    return tracker.classify(conts, loc_index(), f_lots.result(), today_mt(), rules(),
                            tracker.reserved_serials(store.picks, except_pick), lock)


def lock_label(lock: dict | None) -> str:
    lock = lock or {}
    if lock.get("lot"):
        return f"Lot {lock['lot']} only"
    if lock.get("exp_on_or_after"):
        return f"Expiring on or after {lock['exp_on_or_after']}"
    return "Lot: any, oldest first"


def bom_lines(job: dict) -> list[dict]:
    lines: dict = {}
    for b in bom(job["partId"]):
        cid = b.get("componentPartId")
        if not cid:
            continue
        per = float(b.get("quantity") or 0)
        need = per if b.get("quantityFixed") else per * float(job.get("quantity") or 0)
        if cid in lines:
            lines[cid]["need"] += need
        else:
            lines[cid] = {"part_id": cid, "part_no": b.get("componentPartNumber"), "uom": b.get("componentUnitOfMeasure") or "",
                          "need": need, "per": per}
    return list(lines.values())


def material(m: dict, need: float, lock: dict | None, except_pick: str | None = None, exclude=()) -> dict:
    """One material line: eligible stock, the suggestion, coverage, what is hidden and why, unit check. `exclude`:
    containers an earlier line of the same pick already holds (a job set can need one material on two jobs)."""
    cs = candidates(m["part_id"], except_pick, lock=lock)
    if exclude:
        cs = [{**c, "eligible": False, "why": "on another line of this pick"} if c["serial"] in exclude else c for c in cs]
    mismatch = tracker.unit_mismatch(m["uom"], cs)
    plan = [] if mismatch else tracker.suggest(cs, need)
    sel = set(plan)
    planned = sum(c["qty"] for c in cs if c["serial"] in sel)
    hidden: dict = {}
    for c in cs:
        if not c["eligible"]:
            hidden[c["why"]] = hidden.get(c["why"], 0) + c["qty"]
    return {**m, "need": need, "lock": lock or {}, "eligible_qty": sum(c["qty"] for c in cs if c["eligible"]),
            "planned_qty": planned, "plan": plan, "plan_locs": {c["serial"]: c["loc"] for c in cs if c["serial"] in sel},
            "plan_lps": {c["serial"]: c.get("lp") for c in cs if c["serial"] in sel and c.get("lp")},
            "over": max(0.0, planned - need) if planned + 1e-9 >= need else 0.0,
            "describe": f"Unit mismatch: {mismatch}" if mismatch else tracker.describe(cs, plan),
            "mismatch": mismatch, "covered": not mismatch and planned + 1e-9 >= need, "hidden": hidden,
            "lots": sorted({c["lot"] for c in cs if c["serial"] in sel}),
            # 12-03 decisions 2 and 3: say when a suggestion holds containers with no lot (expiry not checked), and
            # count the lots it uses (Create pick warns at 3 or more; two is normal when an older lot is used up).
            "no_lot": sum(1 for c in cs if c["serial"] in sel and not c["lot"]),
            "lot_count": len(tracker.lots_in(cs, plan)),
            "eligible_lots": sorted({c["lot"] for c in cs if c["eligible"] and c["lot"]})}


def materials(job: dict, needs: dict | None = None, locks: dict | None = None, lines: list | None = None) -> list[dict]:
    lines = lines if lines is not None else bom_lines(job)
    groups: dict = {}
    for i, m in enumerate(lines):
        groups.setdefault(m["part_id"], []).append(i)

    def group(idx):
        # lines of the same material run in order, each skipping what the earlier ones planned
        used, out = set(), []
        name = part(lines[idx[0]]["part_id"]).get("name") or ""
        for i in idx:
            r = material(lines[i], (needs or {}).get(i, lines[i]["need"]), (locks or {}).get(i), exclude=used)
            used |= set(r["plan"])
            r["part_name"] = name
            out.append((i, r))
        return out
    res = dict(r for g in _pool.map(group, groups.values()) for r in g)
    out = [res[i] for i in range(len(lines))]
    for m in out:
        m["short_name"] = tracker.short_name(m["part_name"])
    return out


def lock_from(form_or_args, i: int) -> dict:
    mode = form_or_args.get(f"lockmode_{i}") or "any"
    if mode == "lot" and form_or_args.get(f"lot_{i}"):
        return {"lot": form_or_args.get(f"lot_{i}")}
    if mode == "exp" and form_or_args.get(f"exp_{i}"):
        return {"exp_on_or_after": form_or_args.get(f"exp_{i}")[:10]}
    return {}


# ── template helpers ────────────────────────────────────────────────────────
@app.template_filter("q")
def q_filter(x) -> str:
    return tracker.fmt(x)


@app.template_filter("mt")
def mt_filter(at) -> str:
    try:
        t = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00")).astimezone(MT)
    except ValueError:
        return str(at)[:16]
    d = t.date()
    if d == today_mt():
        day = "Today"
    elif d == today_mt() - dt.timedelta(days=1):
        day = "Yesterday"
    elif (today_mt() - d).days < 7:
        day = t.strftime("%a")
    else:
        day = t.strftime("%m-%d")
    return f"{day} {t.strftime('%-I:%M %p')}"


# When this process started and when its background warm-up (Plex jobs, people, locations) finished. Cloud Run
# scales to zero, so the first visit after a quiet spell starts a new process: pages say "waking up" until the
# warm-up is done (since 2026-12-03, base.html).
BOOT = {"at": time.time(), "warm_done": None}


def warming() -> bool:
    return BOOT["warm_done"] is None and os.environ.get("PICK_WARM_ON_START", "1") == "1"


@app.context_processor
def common():
    return {"env": ENV, "user": who(), "csrf": csrf_token(), "areas": tracker.AREAS, "priorities": tracker.PRIORITIES,
            "version": store.version, "creator": is_creator(), "reasons": tracker.PROBLEM_REASONS,
            "warming": warming(), "copy_at": safe(copy_refreshed, None), "prod_url": PROD_URL}


def due_label(p: dict) -> str:
    nb = p.get("needed_by")
    if not nb:
        return ""
    try:
        d = dt.date.fromisoformat(nb[:10])
    except ValueError:
        return nb
    t = today_mt()
    lbl = "Today" if d == t else "Tomorrow" if d == t + dt.timedelta(days=1) else ("Overdue " + d.strftime("%m-%d")) if d < t else d.strftime("%a %m-%d")
    return lbl + (" " + nb[11:16] if len(nb) > 11 else "")


def row(p: dict) -> dict:
    return {**p, "due": due_label(p), "pct": round(100 * p["n_done"] / p["n_items"]) if p["n_items"] else 0,
            "what": what_label(p)}


def what_label(p: dict) -> str:
    """Job and material, shown under every pick name (12-07 usage: 17 of 22 production picks were all named "Night
    Time Fat Burn / Blend / 595", one per Pre-Weigh job; the picker's list showed 17 identical names)."""
    on = [i for i in p.get("items") or [] if i.get("state") != tracker.ITEM_OFF]
    if p.get("set_no"):
        return f"Job set {p['set_no']} · {len(p.get('set_jobs') or [])} jobs · {len(on)} materials"
    if len(on) == 1:
        it = on[0]
        mat = f"{it.get('part_no')}{' · ' + tracker.short_name(it.get('part_name')) if it.get('part_name') else ''}"
    else:
        mat = f"{len(on)} materials"
    return f"Job {p.get('job_no')} · {mat}"


def sort_key(p: dict):
    """Priority (Urgent, High, Normal), then needed by, then created."""
    return (-tracker.PRIORITIES.index(p.get("priority") or "Normal"), p.get("needed_by") or "9999", p["created_at"])


def _form(name, default=None):
    v = request.form.get(name)
    return v.strip() if isinstance(v, str) else default


def _write(fn):
    try:
        r = fn()
        return True if r is None else r       # None means "not saved"; a config write returns None (audit 12-02)
    except Refused as e:                      # the pick changed first (pressed twice, two devices): nothing written
        flash(str(e), "error")
        return None
    except Exception as e:  # noqa: BLE001
        app.logger.error("pick event write failed: %s", e)        # the write-failure alert watches this line
        # 12-07 audit: the raw database error was shown to pickers
        flash("Not saved: the app could not reach its database. Nothing changed; try again in a minute.", "error")
        return None


def safe(fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - a Plex hiccup must not take a page down
        app.logger.warning("%s failed: %s", getattr(fn, "__name__", fn), e)
        return default


def _utc_day_start() -> str:
    return dt.datetime.combine(today_mt(), dt.time(), MT).astimezone(dt.timezone.utc).isoformat()


# ── pages ───────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    store.load()
    return {"ok": True, "env": ENV, "store": store.stats(), "picks": len(store.picks), "version": store.version,
            "copy_dataset": COPY_DATASET, "location_groups": loc_groups() is not None}


@app.get("/sw.js")
def service_worker():
    """The last-seen-screens worker (sw.js), served from the root so it covers every page. Never cached by the
    browser's HTTP cache, so a deploy reaches devices at their next visit."""
    resp = app.response_class((HERE / "sw.js").read_text(), mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.get("/favicon.ico")
@app.get("/apple-touch-icon.png")
@app.get("/apple-touch-icon-precomposed.png")
def favicon():
    # iPads ask for the home-screen icons on every visit (the only errors in production logs, 12-07): answer "none".
    return "", 204


@app.get("/api/version")
def version():
    store.load()
    return {"v": store.version, "warming": warming()}


@app.get("/")
def board():
    store.load()
    area, picker, status, qtext = (request.args.get(k, "") for k in ("area", "picker", "status", "q"))
    area = "" if area == "all" else area
    status = status or "open"
    picks = [row(p) for p in store.picks.values()]
    in_area = [p for p in picks if not area or p.get("area") == area]
    day0 = _utc_day_start()

    def keep(p):
        if picker == "none" and p.get("picker_id"):
            return False
        if picker and picker != "none" and p.get("picker_id") != picker:
            return False
        if status == "open" and not p["open"]:
            return False
        if status == "progress" and p["status"] != "In progress":
            return False
        if status == "today" and not (p["status"] == "Done" and (p.get("done_at") or "") >= day0):
            return False
        if qtext and qtext.lower() not in " ".join(str(p.get(k) or "") for k in ("name", "job_no", "part_no")).lower():
            return False
        return True
    shown = sorted((p for p in in_area if keep(p)), key=sort_key)
    open_ = [p for p in in_area if p["open"]]
    load = {}
    for p in (q for q in picks if q["open"]):
        if p.get("picker_id"):
            load[p["picker_id"]] = load.get(p["picker_id"], 0) + 1
    people = [{**pp, "open": load.get(pp["id"], 0)} for pp in safe(pickers, [])]
    a = area or "all"
    stats = [("Open picks", len(open_), url_for("board", area=a, status="open")),
             ("Unassigned", sum(1 for p in open_ if not p.get("picker_id")), url_for("board", area=a, status="open", picker="none")),
             ("In progress", sum(1 for p in open_ if p["status"] == "In progress"), url_for("board", area=a, status="progress")),
             ("Done today", sum(1 for p in in_area if p["status"] == "Done" and (p.get("done_at") or "") >= day0),
              url_for("board", area=a, status="today"))]
    return render_template("board.html", picks=shown, stats=stats, people=people, new=request.args.get("new"),
                           f={"area": area, "picker": picker, "status": status, "q": qtext})


def default_needed_by() -> str:
    t = dt.datetime.now(MT).replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
    if t.date() != today_mt():
        t = dt.datetime.combine(today_mt(), dt.time(23, 0), MT)
    return t.strftime("%Y-%m-%dT%H:%M")


@app.get("/new")
@creator_only
def new_pick():
    store.load()
    job_no = (request.args.get("job") or "").strip()
    set_no = (request.args.get("set") or "").strip() if JOBSET_PICKS else ""
    ctx = {"job_no": job_no, "set_no": set_no, "jobset_on": JOBSET_PICKS, "job": None, "mats": [], "set": None,
           "dests": safe(dest_options, {}), "people": safe(pickers, []),
           "everyone": safe(everyone, []), "secs": None, "needed_by": default_needed_by(), "error": None}
    if job_no or set_no:
        t = time.time()
        src = source(job_no=job_no, set_no=set_no)
        if src.get("error"):
            ctx["error"] = src["error"]
        else:
            job = src["job"]
            # Everything at once: operations, part, job set (BigQuery) and the materials (Plex, in parallel inside).
            f_ops = _pool.submit(operations, job["id"])
            f_part = _pool.submit(part, job["partId"])
            f_set = _pool.submit(lambda: set_no or safe(lambda: job_set_of(job["jobNumber"]), None))
            mats = materials(job, lines=src["lines"])
            ops, jp = f_ops.result(), f_part.result()
            dests = ctx["dests"]
            dest, area = tracker.default_destination(ops, safe(wc_groups, {}), rules(),
                                                     {d for ds in dests.values() for d in ds})
            members = {j["jobNumber"] for j in src["jobs"]}
            open_same = [p for p in store.picks.values() if p["open"] and (
                p.get("job_no") in members or any(i.get("job_no") in members for i in p["items"]))]
            if set_no:
                d = tracker.short_name(src["set"]["descr"]) or src["set"]["descr"]
                name = f"{d} / {dest or '?'} / set {set_no}" if d else f"Job set {set_no} / {dest or '?'}"
            else:
                name = f"{tracker.short_name(jp.get('name')) or job['partNumber']} / {dest or '?'} / {job_no}"
            ctx.update(job=job, mats=mats, ops=ops, dest=dest, area=area or "", part_name=jp.get("name") or "",
                       job_set=f_set.result(), set=src["set"], set_jobs=src["jobs"], set_closed=src["closed"],
                       name=name, open_same=open_same, secs=round(time.time() - t, 1))
    return render_template("new.html", **ctx)


@app.get("/new/line")
@creator_only
def new_line():
    """Re-run one material's suggestion after a lot lock or need change (Create pick page)."""
    src = source(job_no=request.args.get("job", ""), set_no=request.args.get("set", "") if JOBSET_PICKS else "")
    if src.get("error"):
        return {"ok": False, "error": src["error"]}, 404
    try:
        i = int(request.args.get("i", ""))
        m = src["lines"][i]
        need = float(request.args.get("need") or m["need"])
    except (ValueError, IndexError):
        return {"ok": False, "error": "bad line"}, 400
    r = material({**m, "part_name": part(m["part_id"]).get("name") or ""}, need, lock_from(request.args, i))
    return {"ok": True, "describe": r["describe"], "planned": tracker.fmt(r["planned_qty"]), "eligible": tracker.fmt(r["eligible_qty"]),
            "covered": r["covered"], "over": tracker.fmt(r.get("over") or 0) if r.get("over") else "", "gap": tracker.fmt(max(0, need - r["planned_qty"])), "lots": ", ".join(r["lots"]),
            "mismatch": r["mismatch"], "no_lot": r["no_lot"], "lot_count": r["lot_count"]}


@app.post("/picks")
@creator_only
def create_pick():
    store.load()
    set_no = _form("set_no", "") if JOBSET_PICKS else ""
    src = source(job_no=_form("job_no", ""), set_no=set_no)
    if src.get("error"):
        flash(src["error"], "error")
        return redirect(url_for("new_pick"))
    job, lines = src["job"], src["lines"]
    again = url_for("new_pick", set=set_no) if set_no else url_for("new_pick", job=job["jobNumber"])
    needs, locks = {}, {}
    for i, m in enumerate(lines):
        try:
            needs[i] = float(request.form.get(f"need_{i}") or m["need"])
        except ValueError:
            needs[i] = m["need"]
        locks[i] = lock_from(request.form, i)
    mats = materials(job, needs, locks, lines=lines)
    me = creator_name(who())
    items = []
    undecided = []
    for i, m in enumerate(mats):
        include = request.form.get(f"include_{i}") == "1"
        if not m["covered"]:
            # 12-03 decision 5: every short line needs an explicit Pick partial or Leave off (the page asks; this is
            # the backstop for a line that became short after the page was read).
            choice = request.form.get(f"short_{i}")
            if choice not in ("partial", "off"):
                undecided.append(m["part_no"])
            include = choice == "partial"
        short = include and not m["covered"]
        items.append({"job_no": lines[i]["job_no"], "job_id": lines[i]["job_id"], "part_id": m["part_id"], "part_no": m["part_no"], "part_name": m["part_name"], "uom": m["uom"],
                      "need": m["need"], "bom_need": lines[i]["need"], "eligible_qty": m["eligible_qty"], "include": include,
                      "lock": m["lock"], "plan": m["plan"] if include else [], "plan_locs": m["plan_locs"] if include else {},
                      "plan_lps": m.get("plan_lps", {}) if include else {},
                      "describe": m["describe"], "mismatch": m["mismatch"], "approved_short": short,
                      "approved_by": me if short else None, "available_qty": m["planned_qty"]})
    if undecided:
        flash("Choose Pick partial or Leave off for each short material before creating the pick: "
              + ", ".join(undecided) + ".", "error")
        return redirect(again)
    dest = _form("dest") or None
    if not dest:          # audit 12-02: the form marks it required; the server did not check
        flash("Choose where the material goes (destination) before creating the pick.", "error")
        return redirect(again)
    if not any(it["include"] for it in items):
        flash("Nothing to pick: every material is left off. Tick at least one material, or don't create the pick.", "error")
        return redirect(again)
    picker_id = _form("picker") or None
    pp = person_by_id(picker_id) if picker_id else None
    pid = uuid.uuid4().hex[:12]
    data = {"job_no": f"set {set_no}" if set_no else job["jobNumber"], "job_id": job["id"],
            "job_set": set_no or safe(lambda: job_set_of(job["jobNumber"]), None),
            "set_no": set_no or None, "set_jobs": [j["jobNumber"] for j in src["jobs"]] if set_no else None,
            "part_id": job["partId"], "part_no": job["partNumber"], "part_made": part(job["partId"]).get("name"),
            "job_qty": job.get("quantity"), "job_due": job.get("dueDate"), "name": _form("name") or job["jobNumber"],
            "area": _form("area") or tracker.area_of_group(safe(wc_groups, {}).get(dest or ""), rules()) or tracker.area_by_name(dest),
            "dest": dest, "priority": _form("priority") if _form("priority") in tracker.PRIORITIES else "Normal",
            "needed_by": _form("needed_by") or None, "note": _form("note") or None,
            "picker_id": pp["id"] if pp else None, "picker_name": pp["name"] if pp else None, "items": items}
    if _write(lambda: store.add(pid, "create", data, actor=who())) is None:
        return redirect(again)
    if pp:
        safe(lambda: add_other_picker(pp), None)          # "Other (search Plex users; adds them to the picker list)"
    flash(f"Pick '{data['name']}' created" + (f" and given to {pp['name']}." if pp else " (unassigned)."), "ok")
    return redirect(url_for("board", area=data["area"] or "all", new=pid))


def get_pick(pid: str) -> dict:
    store.load()
    p = store.picks.get(pid)
    if not p:
        abort(404)
    return p


@app.get("/picks/<pid>")
def pick_detail(pid):
    p = get_pick(pid)
    groups = {}
    for it in p["items"]:
        lps = it.get("plan_lps") or {}
        cs = (it["picked"] or {}).get("containers") or [{"serial": s, "lp": lps.get(s), "loc": it["locs"].get(s)}
                                                         for s in it["selected"]]
        g: dict = {}
        for c in cs:
            g.setdefault(c.get("lp") or "", []).append(c)
        groups[it["n"]] = g
    return render_template("pick.html", p=row(p), by_lp=groups, people=safe(pickers, []), everyone=safe(everyone, []),
                           dests=safe(dest_options, {}))


@app.post("/picks/<pid>/assign")
@creator_only
def assign(pid):
    p = get_pick(pid)
    pp = person_by_id(_form("picker", "")) if _form("picker") else None
    if _write(lambda: store.add(pid, "assign", {"picker_id": pp["id"] if pp else None, "picker_name": pp["name"] if pp else None},
                                actor=who())) is not None:
        if pp:
            safe(lambda: add_other_picker(pp), None)
        flash(f"{p['name']}: " + (f"given to {pp['name']}." if pp else "unassigned."), "ok")
    return redirect(request.form.get("next") or url_for("board"))


@app.post("/picks/<pid>/edit")
@creator_only
def edit(pid):
    get_pick(pid)
    d = {k: _form(k) for k in ("name", "area", "dest", "priority", "needed_by", "note") if k in request.form}
    if "priority" in d and d["priority"] not in tracker.PRIORITIES:
        d.pop("priority")
    if d and _write(lambda: store.add(pid, "edit", d, actor=who())) is not None:
        flash("Saved.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/cancel")
@creator_only
def cancel(pid):
    get_pick(pid)
    if _write(lambda: store.add(pid, "cancel", {"reason": _form("reason")}, actor=who(),
                                guard=lambda q: "This pick was already cancelled." if q and q.get("cancelled") else None)) is not None:
        flash("Pick cancelled; its containers are free for other picks.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


def held_elsewhere(p: dict, serials) -> dict:
    """serial -> the other open pick holding it (one open pick per container, AT7). Audit 12-02: reopen, put back
    on and reopen-an-item used to bring containers back without this check, and select / done accepted them."""
    taken = tracker.reserved_serials(store.picks, except_pick=p["id"])
    return {s: taken[s] for s in serials if s in taken}


def held_message(held: dict) -> str:
    names = sorted(set(held.values()))
    return (f"{len(held)} of these containers are on another open pick ({', '.join(names)}): "
            f"{', '.join(sorted(held)[:5])}{' ...' if len(held) > 5 else ''}.")


@app.post("/picks/<pid>/reopen")
@creator_only
def reopen(pid):
    p = get_pick(pid)
    held = held_elsewhere(p, [s for it in p["items"] if it["state"] == tracker.ITEM_OPEN for s in it["selected"]])
    if held:
        flash(f"Not reopened. {held_message(held)} Cancel or change that pick first, or create a new pick for this job.",
              "error")
        return redirect(url_for("pick_detail", pid=pid))
    if _write(lambda: store.add(pid, "reopen", {}, actor=who(),
                                guard=lambda q: None if q and q.get("cancelled") else "This pick is not cancelled.")) is not None:
        flash("Pick reopened.", "ok")
    return redirect(url_for("pick_detail", pid=pid))


def _item(p: dict, n: int) -> dict:
    if not 0 <= n < len(p["items"]):
        abort(404)
    return p["items"][n]


@app.post("/picks/<pid>/items/<int:n>/leave_off")
@creator_only
def item_leave_off(pid, n):
    p = get_pick(pid)
    it = _item(p, n)
    off = request.form.get("off", "1") == "1"
    held = {} if off or not p["open"] else held_elsewhere(p, it["selected"])
    if held:
        flash(f"Not put back on. {held_message(held)}", "error")
        return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))
    if _write(lambda: store.add(pid, "item_leave_off", {"off": off}, actor=who(), item=n)):
        flash(f"{it['part_no']} {'left off this pick: its containers are free for other picks' if off else 'is back on this pick'}.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


# ── tablet ──────────────────────────────────────────────────────────────────
def _tablet_picker() -> str | None:
    pp = person_by_id(_form("picker", "")) if _form("picker") else None
    return pp["name"] if pp else None


@app.post("/picks/<pid>/take")
def take(pid):
    """A picker grabs an unassigned pick on the tablet ("Who's taking it?")."""
    p = get_pick(pid)
    pp = person_by_id(_form("picker", ""))
    if not pp:
        abort(400)
    if p.get("cancelled"):
        flash(f"{p['name']} was cancelled.", "error")
        return redirect(url_for("tablet"))
    if p.get("picker_id"):
        flash(f"{p['name']} was already taken by {p.get('picker_name')}.", "error")
        return redirect(url_for("tablet"))
    if _write(lambda: store.add(pid, "assign", {"picker_id": pp["id"], "picker_name": pp["name"], "took": True},
                                actor=who(), picker=pp["name"],
                                guard=lambda q: f"{q['name']} was already taken by {q.get('picker_name')}."
                                if q and q.get("picker_id") and q["picker_id"] != pp["id"] else None)) is None:
        return redirect(url_for("tablet"))
    return redirect(url_for("picker_view", picker_id=pp["id"], pick=pid))


@app.post("/tablet/other")
def tablet_other():
    """'Other': a Plex user picked by name opens their picks and joins the picker list (source Other)."""
    pp = person_by_id(_form("employee", ""))
    if not pp:
        flash("Pick a name from the list.", "error")
        return redirect(url_for("tablet"))
    _write(lambda: add_other_picker(pp))
    return redirect(url_for("picker_view", picker_id=pp["id"]))


def not_yours(p: dict) -> str | None:
    """Audit 12-02: any name tapped on the tablet could tick and close anyone's pick.
    Audit 12-03: a CANCELLED pick could still be ticked and marked done; nothing changes on one now."""
    if p.get("cancelled"):
        return f"{p['name']} was cancelled. Ask a creator to reopen it if it is still needed."
    tid = _form("picker")
    if tid and p.get("picker_id") and p["picker_id"] != tid:
        return f"{p['name']} is {p.get('picker_name') or 'someone else'}'s pick. Ask a creator to reassign it."
    return None


def bad_serials(p: dict, it: dict, serials: list[str], live: dict) -> str | None:
    """Audit 12-02: select and done accepted any text as a serial, and containers held by another open pick.
    Allowed: a container of this material in Plex now, or one already on this line (planned or ticked; it may be
    used up by the time the picker marks done)."""
    known = set(live) | set(it["selected"]) | set(it["locs"]) | set(it.get("plan") or [])
    unknown = [s for s in serials if s not in known]
    if unknown:
        return f"Not a container of {it.get('part_no')}: {', '.join(unknown[:5])}."
    held = held_elsewhere(p, [s for s in serials if s not in it["selected"]])
    return held_message(held) if held else None


@app.post("/picks/<pid>/items/<int:n>/select")
def select(pid, n):
    """The picker ticked or unticked containers (saved as they tick, so the board sees it)."""
    p = get_pick(pid)
    it = _item(p, n)
    serials = request.form.getlist("serial")
    if it["state"] != tracker.ITEM_OPEN:
        return {"ok": False, "error": "This material is already marked done. Reopen it first."}, 409
    if (msg := not_yours(p)):
        return {"ok": False, "error": msg}, 409
    live = {c["serial"]: c for c in candidates(it["part_id"], except_pick=p["id"], lock=it.get("lock"))}
    if (msg := bad_serials(p, it, serials, live)):
        return {"ok": False, "error": msg}, 409
    locs = {s: live[s]["loc"] for s in serials if s in live and s not in it["locs"]}
    try:
        store.add(pid, "select", {"serials": serials, "locs": locs}, actor=who(), picker=_tablet_picker(), item=n)
    except Exception as e:  # noqa: BLE001
        app.logger.error("pick event write failed: %s", e)        # the write-failure alert watches this line
        return {"ok": False, "error": f"Not saved: {e}"}, 500
    return {"ok": True, "v": store.version}


def _picked_detail(p: dict, it: dict, serials: list[str]) -> dict:
    """What was picked: serial, qty, lot, the location it came from (recorded when planned / ticked), pallet."""
    live = {c["serial"]: c for c in candidates(it["part_id"], except_pick=p["id"], lock=it.get("lock"))}
    rows = []
    for s in serials:
        c = live.get(s) or {"serial": s, "qty": None, "lot": None, "loc": None, "lp": None}
        r = {k: c.get(k) for k in ("serial", "qty", "lot", "lp", "exp")}
        r["loc"] = it["locs"].get(s) or c.get("loc")          # where it was picked FROM
        r["now"] = c.get("loc")
        rows.append(r)
    qty = sum(r["qty"] or 0 for r in rows)
    return {"containers": rows, "qty": qty, "need": it.get("need"), "uom": it.get("uom"), "part_no": it.get("part_no"),
            "part_name": it.get("part_name"), "lots": ", ".join(sorted({r["lot"] for r in rows if r["lot"]})),
            "lps": ", ".join(sorted({r["lp"] for r in rows if r["lp"]})), "dest": p.get("dest"),
            "missing": [r["serial"] for r in rows if r["qty"] is None]}


@app.post("/picks/<pid>/items/<int:n>/done")
def item_done(pid, n):
    """'Moved in Plex · mark done': allowed when the ticked total covers the need, or the creator approved the line
    short. Then on to the next unfinished material; the last one makes the pick Done."""
    p = get_pick(pid)
    it = _item(p, n)
    serials = request.form.getlist("serial")
    tablet_id = _form("picker")
    back = url_for("picker_view", picker_id=tablet_id, pick=pid, item=n) if tablet_id else url_for("pick_detail", pid=pid)
    if it["state"] != tracker.ITEM_OPEN:
        flash("Already marked done.", "error")
        return redirect(back)
    if (msg := not_yours(p)):
        flash(msg, "error")
        return redirect(back)
    live = {c["serial"]: c for c in candidates(it["part_id"], except_pick=p["id"], lock=it.get("lock"))}
    if (msg := bad_serials(p, it, serials, live)):
        flash(f"Not marked done. {msg}", "error")
        return redirect(back)
    d = _picked_detail(p, it, serials)
    covered = d["qty"] + 1e-9 >= float(it.get("need") or 0)
    # An approved-short line with nothing eligible in stock can be closed with nothing ticked (audit 12-02, B-4).
    nothing_to_pick = it.get("approved_short") and not any(c["eligible"] for c in live.values())
    if (not serials and not nothing_to_pick) or (not covered and not it.get("approved_short")):
        flash(f"Not covered yet: {tracker.fmt(d['qty'])} of {tracker.fmt(float(it.get('need') or 0))} {it.get('uom') or ''} "
              "ticked. Tick what you moved until it covers the need, or report a problem.", "error")
        return redirect(back)
    kind = "item_done" if covered else "item_short"
    if _write(lambda: store.add(pid, kind, d, actor=who(), picker=_tablet_picker(), item=n,
                                guard=lambda q: "Already marked done." if q and q["items"][n]["state"] != tracker.ITEM_OPEN
                                else None)) is None:
        return redirect(back)
    msg = f"{it.get('part_no')}: {tracker.fmt(d['qty'])} {it.get('uom') or ''} recorded{' (short, approved)' if kind == 'item_short' else ''}."
    if d["missing"]:
        msg += f" Not in Plex stock any more: {', '.join(d['missing'])} (already used, or moved to a line)."
    flash(msg, "ok")
    if not tablet_id:
        return redirect(back)
    p = store.picks[pid]
    nxt = next((i["n"] for i in p["items"] if i["state"] == tracker.ITEM_OPEN), None)
    if nxt is None:
        flash(f"{p['name']} is done.", "ok")
        return redirect(url_for("picker_view", picker_id=tablet_id))
    return redirect(url_for("picker_view", picker_id=tablet_id, pick=pid, item=nxt))


@app.post("/picks/<pid>/items/<int:n>/reopen")
def item_reopen(pid, n):
    p = get_pick(pid)
    it = _item(p, n)
    tablet_id = _form("picker")
    held = held_elsewhere(p, it["selected"]) if it["state"] != tracker.ITEM_OPEN else {}
    if held:
        flash(f"Not reopened. {held_message(held)} Tick other containers on a new pick, or ask a creator.", "error")
    elif not (msg := not_yours(p)):
        _write(lambda: store.add(pid, "item_reopen", {}, actor=who(), picker=_tablet_picker(), item=n,
                                 guard=lambda q: "Already reopened." if q and q["items"][n]["state"] == tracker.ITEM_OPEN
                                 else None))
    else:
        flash(msg, "error")
    return redirect(url_for("picker_view", picker_id=tablet_id, pick=pid, item=n) if tablet_id else url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/problem")
def problem(pid):
    get_pick(pid)
    reason = _form("reason") if _form("reason") in tracker.PROBLEM_REASONS else "Other"
    text = _form("text") or ""
    n = request.form.get("item")
    if _write(lambda: store.add(pid, "problem", {"reason": reason, "text": f"{reason}{': ' + text if text else ''}"},
                                actor=who(), picker=_tablet_picker(), item=int(n) if n not in (None, "") else None)) is not None:
        flash("Problem reported; it shows on the pick board.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.get("/picks/<pid>/where")
def where_now(pid):
    """Where each container of the pick is NOW in Plex (live)."""
    p = get_pick(pid)
    out = []
    for it in p["items"]:
        if not it["selected"]:
            continue
        live = {c["serialNo"]: c for c in containers(it["part_id"], fresh=True)}
        for s in it["selected"]:
            c = live.get(s)
            loc = c.get("location") if c else None
            out.append({"item": it.get("part_no"), "serial": s, "loc": loc or "not in stock (used, or not found)",
                        "at_dest": bool(loc and p.get("dest") and loc == p["dest"]), "status": c.get("containerStatus") if c else None})
    return render_template("_where.html", rows=out, at=sum(1 for r in out if r["at_dest"]), p=p)


@app.get("/tablet")
def tablet():
    store.load()
    area = request.args.get("area", "")
    area = "" if area == "all" else area
    open_ = [p for p in store.picks.values() if p["open"]]
    count = {}
    for p in open_:
        if p.get("picker_id"):
            count[p["picker_id"]] = count.get(p["picker_id"], 0) + 1
    free = sorted((row(p) for p in open_ if not p.get("picker_id") and (not area or p.get("area") == area)), key=sort_key)
    people = sorted(({**pp, "open": count.get(pp["id"], 0)} for pp in safe(pickers, [])), key=lambda x: x["name"])
    return render_template("tablet.html", people=people, free=free, area=area, everyone=safe(everyone, []))


@app.get("/tablet/<picker_id>")
def picker_view(picker_id):
    store.load()
    pp = person_by_id(picker_id)
    if not pp:
        abort(404)
    mine = sorted((row(p) for p in store.picks.values() if p.get("picker_id") == picker_id and
                   (p["open"] or (p["status"] == "Done" and (p.get("done_at") or "") >= _utc_day_start()))), key=sort_key)
    pid = request.args.get("pick") or next((p["id"] for p in mine if p["open"]), None)
    p = store.picks.get(pid) if pid else None
    if p and p.get("cancelled"):
        # Audit 12-03: a cancelled pick opened by its link showed replacement containers as if it were live.
        flash(f"{p['name']} was cancelled. Nothing to pick for it.", "error")
        return redirect(url_for("picker_view", picker_id=picker_id))
    ctx = {"pp": pp, "mine": mine, "p": row(p) if p else None, "item": None, "units": [], "n": None}
    if p:
        items = [i for i in p["items"] if i["state"] != tracker.ITEM_OFF]
        ctx["left_off"] = [i for i in p["items"] if i["state"] == tracker.ITEM_OFF]
        # 12-07 review: a pick reassigned to someone else looked fully live here; ticks failed only in a small grey line
        if p.get("picker_id") and p["picker_id"] != picker_id:
            ctx["not_mine"] = p.get("picker_name") or "someone else"
        try:
            n = int(request.args.get("item"))
        except (TypeError, ValueError):
            n = next((i["n"] for i in items if i["state"] == tracker.ITEM_OPEN), items[0]["n"] if items else None)
        if n is not None and 0 <= n < len(p["items"]) and p["items"][n]["state"] == tracker.ITEM_OFF:
            # 12-07 review: a line left off by a creator while the picker had it open was a bare 404
            flash(f"{p['items'][n].get('part_no')} was left off this pick by a creator: nothing to pick for it.", "error")
            return redirect(url_for("picker_view", picker_id=picker_id, pick=p["id"]))
        if n is not None and n not in {i["n"] for i in items}:
            abort(404)        # audit 12-02: item=99 was a 500, item=-1 showed the last line
        if n is not None:
            ctx["problems"] = [x for x in p.get("problems") or [] if x.get("item") == n]
        if n is not None:
            ctx.update(item_context(p, n, fresh=request.args.get("fresh") == "1"), items=items)
    return render_template("picker.html", **ctx)


def item_context(p: dict, n: int, fresh: bool) -> dict:
    """The picker's material: recommended units (planned / ticked) and other options. On Refresh a ticked container
    that is gone, or moved somewhere other than the destination, is flagged and a replacement suggested (ticked;
    saved with the next tick or with 'mark done')."""
    it = p["items"][n]
    t = time.time()
    cands = candidates(it["part_id"], except_pick=p["id"], fresh=fresh, lock=it.get("lock"))
    live = {c["serial"]: c for c in cands}
    sel = list(it["selected"])
    flags, keep = {}, []
    for s in sel:
        c = live.get(s)
        was = it["locs"].get(s)
        if not c:
            flags[s] = "gone from Plex stock (used, or not found)"
        elif p.get("dest") and c["loc"] == p["dest"]:
            flags[s] = f"already at {p['dest']}"
            keep.append(s)
        elif was and c["loc"] != was:
            flags[s] = f"moved: was {was}, now {c['loc']}"
        elif not c["eligible"]:
            flags[s] = f"no longer eligible: {c['why']}"
        else:
            keep.append(s)
    need = float(it.get("need") or 0)
    replaced = []
    if it["state"] == tracker.ITEM_OPEN and any(s not in keep for s in sel):
        have = sum(live[s]["qty"] for s in keep if s in live)
        if have < need:
            replaced = tracker.suggest([c for c in cands if c["serial"] not in set(sel)], need - have)
    on = set(keep) | set(replaced)
    plan = set(it.get("plan") or [])
    us = tracker.units([c for c in cands if c["eligible"] or c["serial"] in set(sel)])
    for u in us:
        for c in u["items"]:
            c["on"] = c["serial"] in on
            c["flag"] = flags.get(c["serial"])
            c["replacement"] = c["serial"] in replaced
        u["on"] = sum(1 for c in u["items"] if c["on"])
        # 12-07 (Gary, job 4966): unticking everything emptied Recommended ("Nothing planned") although the pick had a
        # plan; the planned units now stay in Recommended, unticked, so the picker can tick them back.
        u["planned"] = any(c["serial"] in set(sel) or c["serial"] in on or c["serial"] in plan for c in u["items"])
    more = [u for u in us if not u["planned"]]
    planned_lots = {u["lot"] for u in us if u["planned"]}
    return {"item": it, "n": n, "units": [u for u in us if u["planned"]], "more": more[:MORE_UNITS],
            "more_left": max(0, len(more) - MORE_UNITS), "more_pallets": sum(1 for u in more if u["kind"] == "pallet"),
            "more_loose": sum(1 for u in more if u["kind"] != "pallet"), "more_lots": len({u["lot"] for u in more} - planned_lots),
            "gone": [s for s in sel if s not in live], "flags": flags, "replaced": replaced,
            "lock_label": lock_label(it.get("lock")), "secs": round(time.time() - t, 1), "fresh": fresh,
            "selected_qty": sum(live[s]["qty"] for s in on if s in live),
            "nothing_to_pick": not any(c["eligible"] for c in cands) and not sel}


@app.get("/recent")
def recent():
    store.load()
    area, line, qtext = (request.args.get(k, "") for k in ("area", "line", "q"))
    try:
        days = max(1, min(30, int(request.args.get("days", RECENT_DAYS))))
    except ValueError:
        days = RECENT_DAYS
    since = dt.datetime.combine(tracker.business_days_back(today_mt(), days), dt.time(), MT).astimezone(dt.timezone.utc).isoformat()
    rows, lines = [], set()
    for p in store.picks.values():
        for it in p["items"]:
            if it["state"] in (tracker.ITEM_DONE, tracker.ITEM_SHORT) and it["done_at"] and it["done_at"] >= since:
                d = it["picked"] or {}
                lines.add(p.get("dest") or "")
                cs = d.get("containers") or []
                r = {"when": it["done_at"], "line": p.get("dest") or "", "area": p.get("area") or "", "job": it.get("job_no") or p.get("job_no"),
                     "job_part": tracker.short_name(p.get("part_made")) if p.get("part_made") else "",
                     "mat": it.get("part_no"), "mat_name": tracker.short_name(it.get("part_name")), "lot": d.get("lots"),
                     "qty": d.get("qty"), "uom": d.get("uom") or "", "lps": d.get("lps"), "containers": cs,
                     "n": len(cs), "who": it["done_by"], "short": it["state"] == tracker.ITEM_SHORT, "pick": p["id"],
                     # 12-07 review: a cancelled pick's lines stayed listed as if the material went to the line
                     "cancelled": bool(p.get("cancelled"))}
                hay = " ".join([str(r[k] or "") for k in ("job", "lot", "lps", "mat", "mat_name", "line", "who")] +
                               [c.get("serial") or "" for c in cs]).lower()
                if area and r["area"] != area:
                    continue
                if line and r["line"] != line:
                    continue
                if qtext and qtext.lower() not in hay:
                    continue
                rows.append(r)
    rows.sort(key=lambda r: r["when"], reverse=True)
    return render_template("recent.html", rows=rows, lines=sorted(l for l in lines if l),
                           f={"area": area, "line": line, "q": qtext, "days": days})


# ── admin: rules, approved creators, pickers (no deploy needed) ─────────────
def _rule_text(v) -> str:
    if isinstance(v, dict):
        return "\n".join(f"{k} = {', '.join(x)}" for k, x in v.items())
    return "\n".join(v)


def _rule_parse(key: str, text: str):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if isinstance(tracker.DEFAULT_RULES[key], dict):
        out = {}
        for l in lines:
            if "=" in l:
                k, v = l.split("=", 1)
                out[k.strip()] = [x.strip() for x in v.split(",") if x.strip()]
        return out
    return lines


@app.get("/admin")
@creator_only
def admin():
    store.load()
    r = rules()
    cfg = store.config
    names = {p["id"]: p["name"] for p in safe(everyone, [])}
    return render_template(
        "admin.html", rules=[(k, tracker.RULE_HELP[k], _rule_text(r[k]), k in cfg["rule"] and cfg["rule"][k].get("active", True))
                             for k in tracker.DEFAULT_RULES],
        creators=sorted(({"email": e, **(row.get("value") or {}), "active": row.get("active", True), "by": row.get("by"),
                          "at": row.get("at")} for e, row in cfg["creator"].items()),
                        key=lambda c: (not c["active"], c.get("name") or c["email"])),
        pickers=sorted([{"id": i, "name": names.get(i) or (row.get("value") or {}).get("name"),
                         "source": (row.get("value") or {}).get("source"), "active": row.get("active", True),
                         "by": row.get("by"), "at": row.get("at")} for i, row in cfg["picker"].items()] +
                       [{"id": x["id"], "name": x["name"], "source": x["source"], "active": True, "by": "Plex position",
                         "at": None} for x in safe(pickers, []) if x["id"] not in cfg["picker"]],
                       key=lambda x: x["name"] or ""),
        bootstrap=sorted(BOOTSTRAP), groups_loaded=loc_groups() is not None)


@app.post("/admin/rule")
@creator_only
def admin_rule():
    key = _form("key", "")
    if key not in tracker.DEFAULT_RULES:
        abort(400)
    value = None if request.form.get("reset") == "1" else _rule_parse(key, request.form.get("text", ""))
    if key == "picker_positions":
        for pat in value or []:
            try:
                re.compile(pat)
            except re.error as e:
                flash(f"Not saved: '{pat}' is not a valid pattern ({e}).", "error")
                return redirect(url_for("admin"))
    if _write(lambda: store.add(tracker.CONFIG_PICK, "config", {"list": "rule", "key": key, "value": value,
                                                               "active": value is not None}, actor=who())) is not None:
        flash(f"Rule '{key}' {'reset to the default' if value is None else 'saved'}. New suggestions use it now.", "ok")
    return redirect(url_for("admin"))


@app.post("/admin/creator")
@creator_only
def admin_creator():
    email = (_form("email", "") or "").lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", email):
        flash("Enter a full email address.", "error")
        return redirect(url_for("admin"))
    active = request.form.get("active", "1") == "1"
    old = (store.config["creator"].get(email) or {}).get("value") or {}
    value = {"name": _form("name") or old.get("name") or email.split("@")[0],
             "areas": [a for a in request.form.getlist("areas") if a in tracker.AREAS] or old.get("areas") or []}
    if _write(lambda: store.add(tracker.CONFIG_PICK, "config", {"list": "creator", "key": email, "value": value,
                                                               "active": active}, actor=who())) is not None:
        flash(f"{value['name']} ({email}) {'can create picks' if active else 'removed from the creators'}.", "ok")
    return redirect(url_for("admin"))


@app.post("/admin/picker")
@creator_only
def admin_picker():
    pp = person_by_id(_form("id", ""))
    if not pp:
        abort(400)
    active = request.form.get("active", "1") == "1"
    if _write(lambda: store.add(tracker.CONFIG_PICK, "config", {"list": "picker", "key": pp["id"], "active": active,
                                                               "value": {"name": pp["name"], "source": _form("source") or "Other"}},
                                actor=who())):
        flash(f"{pp['name']} {'is shown on the tablet again' if active else 'is hidden from the tablet and the Pickers list (still findable under Other, like anyone in Plex)'}.", "ok")
    return redirect(url_for("admin"))


# ── warm-up ─────────────────────────────────────────────────────────────────
def warm() -> dict:
    """Load the events and the lists every page needs. Runs at start in the background, and on /warm."""
    t = time.time()
    store.load()
    out = {"events": len(store.events)}
    for name, fn in (("jobs", all_jobs), ("employees", employees), ("locations", locations),
                     ("location_groups", loc_groups), ("workcenter_groups", wc_groups)):
        try:
            v = fn()
            out[name] = len(v) if v is not None else None
        except Exception as e:  # noqa: BLE001
            out[name] = f"failed: {e}"
    out["seconds"] = round(time.time() - t, 2)
    return out


@app.get("/warm")
def warm_route():
    return warm()


def _warm_on_start():
    safe(warm, None)
    BOOT["warm_done"] = time.time()
    app.logger.info("warm-up done %.1f s after start", BOOT["warm_done"] - BOOT["at"])


if os.environ.get("PICK_WARM_ON_START", "1") == "1":
    threading.Thread(target=_warm_on_start, daemon=True).start()


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8086")), threaded=True)
