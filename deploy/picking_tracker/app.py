"""Vox picking tracker (2026-12-01): managers assign picks, pickers follow them on a shared tablet.
NO MOVES: pickers move containers in Plex on the handheld (Plex stamps who and when); this app makes the
lists, suggests containers by the floor's rules and records what was picked for which job.
docs/PICKING_TRACKER.md. Screens follow Jennilyn's wireframe (claude.ai artifact "Vox Picking App Wireframe"):

  /                       Pick board (creators: counts, filters, picks, who has none)
  /new?job=897            New pick: job looked up live in Plex, materials with suggested containers
  /picks/<id>             One pick: details, reassign, priority, cancel, history, where its containers are now
  /tablet                 Who's picking? (shared tablet, no login: tap your name)
  /tablet/<picker>        Picker view: my picks, one material at a time, pallets collapsed, running total
  /recent                 Recently picked: what went to each line for which job (last 5 business days)

Every read from Plex is LIVE, through the REST API only (plex_api.PlexApi, read-only): jobs, job operations,
BOM, parts, employees (pickers by position), locations, containers, lots. No Plex web login, no SQL screen.
Every change is an event in BigQuery PlexOps.pick_events (store.Store).

Run locally (reads Plex TEST, events in etl-manual/pick_events_test.jsonl):
  PLEX_ENV=test python deploy/picking_tracker/app.py      ->  http://127.0.0.1:8086
"""
from __future__ import annotations

import datetime as dt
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

from flask import Flask, abort, flash, has_request_context, jsonify, redirect, render_template, request, session, url_for

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent / "picking_app"))         # the read-only REST client is shared with the old app (after HERE: its app.py must not shadow this one)
import tracker  # noqa: E402
from plex_api import PlexApi  # noqa: E402
from store import Store  # noqa: E402

ENV = os.environ.get("PLEX_ENV", "test").lower()
MT = __import__("zoneinfo").ZoneInfo("America/Denver")
IAP_REQUIRED = os.environ.get("PICK_IAP_REQUIRED") == "1"
RECENT_DAYS = int(os.environ.get("PICK_RECENT_DAYS", "5"))
MORE_UNITS = int(os.environ.get("PICK_MORE_UNITS", "40"))      # "other options" listed on the tablet, in pick order
REPO = HERE.parents[1]

app = Flask(__name__, template_folder=str(HERE / "templates"))
# A key that survives restarts, or every open tablet gets "page out of date" after the service scales to zero:
# the secret picking-app-secret when it exists, else one derived from the Plex API secret the service already has.
app.secret_key = os.environ.get("PICKING_SECRET") or (
    hashlib.sha256(b"picking-tracker-flask:" + os.environ["PLEX_API_SECRET"].encode()).hexdigest()
    if os.environ.get("PLEX_API_SECRET") else secrets.token_hex(32))
app.config.update(SESSION_COOKIE_SECURE=bool(os.environ.get("K_SERVICE")), SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(days=30))
api = PlexApi(ENV)
store = Store(ENV, path=None if os.environ.get("PICK_STORE", "bigquery" if os.environ.get("K_SERVICE") else "file") == "bigquery"
              else os.environ.get("PICK_EVENTS_FILE", str(REPO / "etl-manual" / f"pick_events_{ENV}.jsonl")))
_pool = ThreadPoolExecutor(int(os.environ.get("PICK_WORKERS", "12")))
_cache: dict = {}
_cache_lock = threading.Lock()
_jwt_ok: dict = {}


# ── identity and safety (same as the move app, audit 2026-11-23) ────────────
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
            if request.is_json or request.headers.get("X-CSRF-Token") is not None:
                return {"ok": False, "error": "This page is out of date. Reload it and try again."}, 400
            return "This page is out of date (form token). Go back, reload it and try again.", 400
        if IAP_REQUIRED and who() == "unverified":
            return "Your sign-in could not be verified. Reload the page.", 403


@app.after_request
def _headers(resp):
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return resp


# ── live Plex reads, briefly cached ─────────────────────────────────────────
def cached(key, ttl: int, fn, refresh: bool = False):
    with _cache_lock:
        hit = _cache.get(key)
    if hit and not refresh and time.time() - hit[0] < ttl:
        return hit[1]
    value = fn()
    with _cache_lock:
        _cache[key] = (time.time(), value)
    return value


def all_jobs(refresh=False) -> dict:
    """jobNumber -> job. The API ignores a job-number filter, but all ~5,700 jobs come in about 1 s."""
    def get():
        return {str(j.get("jobNumber")): j for j in api.get("/scheduling/v1/jobs") or []}
    return cached("jobs", 60, get, refresh)


def find_job(job_no: str) -> dict | None:
    job_no = (job_no or "").strip()
    return all_jobs().get(job_no) or all_jobs(refresh=True).get(job_no)


def employees() -> list[dict]:
    return cached("employees", 600, lambda: [e for e in api.get("/mdm/v1/employees") or [] if e.get("status") == "Active"])


def person(e: dict) -> dict:
    return {"id": e["id"], "name": f"{(e.get('firstName') or '').strip()} {(e.get('lastName') or '').strip()}".strip(),
            "position": e.get("position") or ""}


def pickers() -> list[dict]:
    """Plex employees whose position matches PICK_PICKER_POSITIONS (Technician I/II, Lead of Warehouse)."""
    rx = re.compile(tracker.PICKER_POSITIONS, re.I)
    return sorted((person(e) for e in employees() if rx.search(e.get("position") or "")), key=lambda p: p["name"])


def everyone() -> list[dict]:
    return sorted((person(e) for e in employees()), key=lambda p: p["name"])


def person_by_id(pid: str) -> dict | None:
    return next((p for p in everyone() if p["id"] == pid), None)


def locations() -> list[dict]:
    return cached("locations", 3600, lambda: api.get("/inventory/v1/inventory-definitions/locations") or [])


def loc_index() -> dict:
    return cached("loc_index", 3600, lambda: tracker.location_index(locations()))


def part(part_id: str) -> dict:
    return cached(("part", part_id), 3600, lambda: api.get(f"/mdm/v1/parts/{part_id}") or {})


def bom(part_id: str) -> list[dict]:
    return cached(("bom", part_id), 600, lambda: [b for b in api.get("/engineering/v1/boms", partId=part_id) or []
                                                    if b.get("active", True)])


def operations(job_id: str) -> list[dict]:
    return cached(("ops", job_id), 60, lambda: api.get(f"/scheduling/v1/jobs/{job_id}/operations") or [])


def containers(part_id: str, fresh=False) -> list[dict]:
    return cached(("cont", part_id), 30, lambda: api.containers_for_part(part_id), fresh)


def lots(part_id: str) -> dict:
    return cached(("lots", part_id), 600, lambda: tracker.lot_index(api.lots_for_part(part_id)))


def today_mt() -> dt.date:
    return dt.datetime.now(MT).date()


def candidates(part_id: str, except_pick: str | None = None, fresh=False) -> list[dict]:
    store.load()
    return tracker.classify(containers(part_id, fresh), loc_index(), lots(part_id), today_mt(),
                            tracker.reserved_serials(store.picks, except_pick))


def materials(job: dict, except_pick: str | None = None) -> list[dict]:
    """The job's BOM components with need, eligible stock and suggested containers, all read live in parallel."""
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
                          "need": need, "per": per, "op": b.get("partOperationCode")}
    ids = list(lines)
    names = dict(zip(ids, _pool.map(lambda i: part(i).get("name") or "", ids)))
    cands = dict(zip(ids, _pool.map(lambda i: candidates(i, except_pick), ids)))
    out = []
    for cid in ids:
        m = lines[cid]
        cs = cands[cid]
        plan = tracker.suggest(cs, m["need"])
        el = sum(c["qty"] for c in cs if c["eligible"])
        planned = sum(c["qty"] for c in cs if c["serial"] in set(plan))
        hidden: dict = {}
        for c in cs:
            if not c["eligible"]:
                hidden[c["why"]] = hidden.get(c["why"], 0) + c["qty"]
        out.append({**m, "part_name": names[cid], "short_name": tracker.short_name(names[cid]), "eligible_qty": el,
                    "planned_qty": planned, "plan": plan, "describe": tracker.describe(cs, plan),
                    "covered": planned + 1e-9 >= m["need"], "hidden": hidden,
                    "lots": sorted({c["lot"] for c in cs if c["serial"] in set(plan)})})
    return out


# ── views helpers ───────────────────────────────────────────────────────────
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


@app.context_processor
def common():
    return {"env": ENV, "user": who(), "csrf": csrf_token(), "areas": tracker.AREAS, "priorities": tracker.PRIORITIES,
            "version": store.version, "exclude": ", ".join(tracker.EXCLUDE_LOCATIONS)}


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
    return {**p, "due": due_label(p), "pct": round(100 * p["n_done"] / p["n_items"]) if p["n_items"] else 0}


def sort_key(p: dict):
    return (p.get("needed_by") or "9999", -tracker.PRIORITIES.index(p.get("priority") or "Normal"), p["created_at"])


def _form(name, default=None):
    v = request.form.get(name)
    return v.strip() if isinstance(v, str) else default


def _write(fn):
    """Run a store write; on failure show why and change nothing."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        app.logger.error("pick event write failed: %s", e)
        flash(f"Not saved: {e}", "error")
        return None


# ── pages ───────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    store.load()
    return {"ok": True, "env": ENV, "store": store.stats(), "picks": len(store.picks), "version": store.version}


@app.get("/favicon.ico")
def favicon():
    return "", 204


@app.get("/api/version")
def version():
    store.load()
    pid = request.args.get("pick")
    p = store.picks.get(pid) if pid else None
    return {"v": store.version, "pv": len(p["history"]) if p else None}


@app.get("/")
def board():
    store.load()
    area, picker, status, qtext = (request.args.get(k, "") for k in ("area", "picker", "status", "q"))
    status = status or "open"
    today = today_mt().isoformat()
    picks = [row(p) for p in store.picks.values()]
    def keep(p):
        if area and p.get("area") != area:
            return False
        if picker == "none" and p.get("picker_id"):
            return False
        if picker and picker != "none" and p.get("picker_id") != picker:
            return False
        if status == "open" and not p["open"]:
            return False
        if status == "today" and not (p["status"] == "Done" and (p.get("done_at") or "")[:10] >= _utc_day_start()):
            return False
        if qtext and qtext.lower() not in " ".join(str(p.get(k) or "") for k in ("name", "job_no", "part_no", "dest")).lower():
            return False
        return True
    shown = sorted((p for p in picks if keep(p)), key=sort_key)
    open_ = [p for p in picks if p["open"]]
    load = {}
    for p in open_:
        if p.get("picker_id"):
            load[p["picker_id"]] = load.get(p["picker_id"], 0) + 1
    people = [{**pp, "open": load.get(pp["id"], 0)} for pp in safe(pickers, [])]
    stats = [("Open picks", len(open_)), ("Unassigned", sum(1 for p in open_ if not p.get("picker_id"))),
             ("In progress", sum(1 for p in open_ if p["status"] == "In progress")),
             ("Done today", sum(1 for p in picks if p["status"] == "Done" and (p.get("done_at") or "") >= _utc_day_start()))]
    return render_template("board.html", picks=shown, stats=stats, people=people, f={"area": area, "picker": picker,
                           "status": status, "q": qtext}, today=today)


def _utc_day_start() -> str:
    """Start of today (Mountain) as a UTC ISO string, to compare with event times."""
    start = dt.datetime.combine(today_mt(), dt.time(), MT)
    return start.astimezone(dt.timezone.utc).isoformat()


def safe(fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - a Plex hiccup must not take the board down
        app.logger.warning("%s failed: %s", getattr(fn, "__name__", fn), e)
        return default


@app.get("/new")
def new_pick():
    store.load()
    job_no = (request.args.get("job") or "").strip()
    ctx = {"job_no": job_no, "job": None, "mats": [], "dests": safe(lambda: tracker.destination_options(locations()), {}),
           "people": safe(pickers, []), "everyone": safe(everyone, []), "secs": None}
    if job_no:
        t = time.time()
        job = find_job(job_no)
        if not job:
            flash(f"Job {job_no} is not in Plex.", "error")
        else:
            ops = operations(job["id"])
            dest, area = tracker.default_destination(ops, loc_index())
            jp = part(job["partId"])
            mats = materials(job)
            open_same = [p for p in store.picks.values() if p["open"] and p.get("job_no") == job_no]
            ctx.update(job=job, mats=mats, ops=ops, dest=dest, area=area or "", part_name=jp.get("name") or "",
                       name=f"{tracker.short_name(jp.get('name')) or job['partNumber']} / {dest or area or '?'} / {job_no}",
                       open_same=open_same, secs=round(time.time() - t, 1))
    return render_template("new.html", **ctx)


@app.post("/picks")
def create_pick():
    store.load()
    job = find_job(_form("job_no", ""))
    if not job:
        flash("That job is not in Plex.", "error")
        return redirect(url_for("new_pick"))
    mats = materials(job)
    items = []
    for i, m in enumerate(mats):
        include = request.form.get(f"include_{i}") == "1"
        try:
            need = float(request.form.get(f"need_{i}") or m["need"])
        except ValueError:
            need = m["need"]
        plan = m["plan"] if abs(need - m["need"]) < 1e-9 else None
        if plan is None:                      # need changed on the form: suggest again for that quantity
            plan = tracker.suggest(candidates(m["part_id"]), need)
        items.append({"part_id": m["part_id"], "part_no": m["part_no"], "part_name": m["part_name"], "uom": m["uom"],
                      "need": need, "bom_need": m["need"], "eligible_qty": m["eligible_qty"], "include": include,
                      "plan": plan if include else [], "describe": m["describe"]})
    picker_id = _form("picker") or None
    pp = person_by_id(picker_id) if picker_id else None
    pid = uuid.uuid4().hex[:12]
    needed = _form("needed_by") or None
    data = {"job_no": job["jobNumber"], "job_id": job["id"], "part_id": job["partId"], "part_no": job["partNumber"],
            "job_qty": job.get("quantity"), "job_due": job.get("dueDate"), "name": _form("name") or job["jobNumber"],
            "area": _form("area") or tracker.area_of(_form("dest")), "dest": _form("dest") or None,
            "priority": _form("priority") if _form("priority") in tracker.PRIORITIES else "Normal",
            "needed_by": needed, "note": _form("note") or None, "picker_id": pp["id"] if pp else None,
            "picker_name": pp["name"] if pp else None, "items": items}
    if _write(lambda: store.add(pid, "create", data, actor=who())) is None:
        return redirect(url_for("new_pick", job=job["jobNumber"]))
    flash(f"Pick '{data['name']}' created" + (f" and given to {pp['name']}." if pp else " (unassigned)."), "ok")
    return redirect(url_for("board"))


def get_pick(pid: str) -> dict:
    store.load()
    p = store.picks.get(pid)
    if not p:
        abort(404)
    return p


@app.get("/picks/<pid>")
def pick_detail(pid):
    p = get_pick(pid)
    return render_template("pick.html", p=row(p), people=safe(pickers, []), everyone=safe(everyone, []),
                           dests=safe(lambda: tracker.destination_options(locations()), {}))


@app.post("/picks/<pid>/assign")
def assign(pid):
    p = get_pick(pid)
    pp = person_by_id(_form("picker", "")) if _form("picker") else None
    if _write(lambda: store.add(pid, "assign", {"picker_id": pp["id"] if pp else None, "picker_name": pp["name"] if pp else None},
                                actor=who(), picker=_form("as_picker"))) is not None:
        flash(f"{p['name']}: " + (f"given to {pp['name']}." if pp else "unassigned."), "ok")
    return redirect(request.form.get("next") or url_for("board"))


@app.post("/picks/<pid>/edit")
def edit(pid):
    get_pick(pid)
    d = {k: _form(k) for k in ("name", "area", "dest", "priority", "needed_by", "note") if k in request.form}
    if "priority" in d and d["priority"] not in tracker.PRIORITIES:
        d.pop("priority")
    if d and _write(lambda: store.add(pid, "edit", d, actor=who())) is not None:
        flash("Saved.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/cancel")
def cancel(pid):
    get_pick(pid)
    if _write(lambda: store.add(pid, "cancel", {"reason": _form("reason")}, actor=who())) is not None:
        flash("Pick cancelled.", "ok")
    return redirect(url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/reopen")
def reopen(pid):
    get_pick(pid)
    _write(lambda: store.add(pid, "reopen", {}, actor=who()))
    return redirect(url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/take")
def take(pid):
    """A picker grabs an unassigned pick on the tablet."""
    p = get_pick(pid)
    pp = person_by_id(_form("picker", ""))
    if not pp:
        abort(400)
    if p.get("picker_id"):
        flash(f"{p['name']} was already taken by {p.get('picker_name')}.", "error")
        return redirect(url_for("tablet"))
    _write(lambda: store.add(pid, "assign", {"picker_id": pp["id"], "picker_name": pp["name"], "took": True},
                             actor=who(), picker=pp["name"]))
    return redirect(url_for("picker_view", picker_id=pp["id"], pick=pid))


def _item(p: dict, n: int) -> dict:
    if not 0 <= n < len(p["items"]):
        abort(404)
    return p["items"][n]


def _tablet_picker() -> str | None:
    pp = person_by_id(_form("picker", "")) if _form("picker") else None
    return pp["name"] if pp else None


@app.post("/picks/<pid>/items/<int:n>/select")
def select(pid, n):
    """The picker ticked or unticked containers (saved as they tick, so another screen sees the same)."""
    p = get_pick(pid)
    it = _item(p, n)
    serials = request.form.getlist("serial")
    if it["state"] != tracker.ITEM_OPEN:
        return {"ok": False, "error": "This material is already marked done. Reopen it first."}, 409
    try:
        store.add(pid, "select", {"serials": serials}, actor=who(), picker=_tablet_picker(), item=n)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"Not saved: {e}"}, 500
    return {"ok": True, "v": store.version}


def _picked_detail(p: dict, it: dict, serials: list[str]) -> dict:
    """What was picked, from the live containers (fresh read): serial, qty, lot, location, pallet."""
    # The picker view read these containers live seconds ago (30 s cache): reuse it so "done" is instant.
    live = {c["serial"]: c for c in candidates(it["part_id"], except_pick=p["id"])}
    rows = []
    for s in serials:
        c = live.get(s) or {"serial": s, "qty": None, "lot": None, "loc": None, "lp": None}
        rows.append({k: c.get(k) for k in ("serial", "qty", "lot", "loc", "lp", "exp")})
    qty = sum(r["qty"] or 0 for r in rows)
    return {"containers": rows, "qty": qty, "need": it.get("need"), "uom": it.get("uom"), "part_no": it.get("part_no"),
            "part_name": it.get("part_name"), "lots": ", ".join(sorted({r["lot"] for r in rows if r["lot"]})),
            "lps": ", ".join(sorted({r["lp"] for r in rows if r["lp"]})), "dest": p.get("dest"),
            "missing": [r["serial"] for r in rows if r["qty"] is None]}


@app.post("/picks/<pid>/items/<int:n>/done")
def item_done(pid, n):
    p = get_pick(pid)
    it = _item(p, n)
    serials = request.form.getlist("serial")
    kind = "item_short" if request.form.get("short") == "1" else "item_done"
    if not serials and kind == "item_done":
        flash("Tick the containers you moved first (or mark it short).", "error")
        return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))
    d = _picked_detail(p, it, serials)
    if kind == "item_short":
        d["reason"] = _form("reason")
    if _write(lambda: store.add(pid, kind, d, actor=who(), picker=_tablet_picker(), item=n)) is not None:
        msg = f"{it.get('part_no')}: {'short, ' if kind == 'item_short' else ''}{tracker.fmt(d['qty'])} {it.get('uom') or ''} recorded."
        if d["missing"]:
            msg += f" Not in Plex stock any more: {', '.join(d['missing'])} (already used or moved to a line)."
        flash(msg, "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/items/<int:n>/reopen")
def item_reopen(pid, n):
    p = get_pick(pid)
    _item(p, n)
    _write(lambda: store.add(pid, "item_reopen", {}, actor=who(), picker=_tablet_picker(), item=n))
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/items/<int:n>/leave_off")
def item_leave_off(pid, n):
    p = get_pick(pid)
    _item(p, n)
    _write(lambda: store.add(pid, "item_leave_off", {"off": request.form.get("off", "1") == "1"}, actor=who(), item=n))
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.post("/picks/<pid>/problem")
def problem(pid):
    get_pick(pid)
    text = _form("text")
    n = request.form.get("item")
    if text:
        if _write(lambda: store.add(pid, "problem", {"text": text}, actor=who(), picker=_tablet_picker(),
                                    item=int(n) if n not in (None, "") else None)) is not None:
            flash("Problem reported; it shows on the pick board.", "ok")
    return redirect(request.form.get("next") or url_for("pick_detail", pid=pid))


@app.get("/picks/<pid>/where")
def where_now(pid):
    """Where each container of the pick is NOW in Plex (live): at the destination, still in the warehouse, or used."""
    p = get_pick(pid)
    out = []
    for it in p["items"]:
        sel = it["selected"]
        if not sel:
            continue
        live = {c["serialNo"]: c for c in containers(it["part_id"], fresh=True)}
        for s in sel:
            c = live.get(s)
            loc = c.get("location") if c else None
            out.append({"item": it.get("part_no"), "serial": s, "loc": loc or "not in stock (used, or not found)",
                        "at_dest": bool(loc and p.get("dest") and loc == p["dest"]), "status": c.get("containerStatus") if c else None})
    at = sum(1 for r in out if r["at_dest"])
    return render_template("_where.html", rows=out, at=at, p=p)


@app.get("/tablet")
def tablet():
    store.load()
    area = request.args.get("area", "")
    open_ = [p for p in store.picks.values() if p["open"]]
    count = {}
    for p in open_:
        if p.get("picker_id"):
            count[p["picker_id"]] = count.get(p["picker_id"], 0) + 1
    free = sorted((row(p) for p in open_ if not p.get("picker_id") and (not area or p.get("area") == area)), key=sort_key)
    people = [{**pp, "open": count.get(pp["id"], 0)} for pp in safe(pickers, [])]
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
    ctx = {"pp": pp, "mine": mine, "p": row(p) if p else None, "item": None, "units": [], "n": None}
    if p:
        items = [i for i in p["items"] if i["state"] != tracker.ITEM_OFF]
        try:
            n = int(request.args.get("item"))
        except (TypeError, ValueError):
            n = next((i["n"] for i in items if i["state"] == tracker.ITEM_OPEN), items[0]["n"] if items else None)
        if n is not None:
            it = p["items"][n]
            t = time.time()
            cands = candidates(it["part_id"], except_pick=p["id"], fresh=True)
            sel = set(it["selected"])
            if it["state"] != tracker.ITEM_OPEN and it.get("picked"):
                done_rows = it["picked"].get("containers") or []
            else:
                done_rows = None
            us = tracker.units([c for c in cands if c["eligible"] or c["serial"] in sel])
            for u in us:
                for c in u["items"]:
                    c["on"] = c["serial"] in sel
                u["on"] = sum(1 for c in u["items"] if c["on"])
                u["planned"] = u["on"] > 0
            gone = [s for s in it["selected"] if s not in {c["serial"] for c in cands}]
            more = [u for u in us if not u["planned"]]
            ctx.update(item=it, n=n, items=items, units=[u for u in us if u["planned"]],
                       more=more[:MORE_UNITS], more_left=max(0, len(more) - MORE_UNITS), gone=gone, done_rows=done_rows,
                       secs=round(time.time() - t, 1), selected_qty=sum(c["qty"] for c in cands if c["serial"] in sel))
    return render_template("picker.html", **ctx)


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
                r = {"when": it["done_at"], "line": p.get("dest") or "", "area": p.get("area") or "", "job": p.get("job_no"),
                     "job_part": tracker.short_name(p.get("name", "").split(" / ")[0]) if p.get("name") else "",
                     "mat": it.get("part_no"), "mat_name": tracker.short_name(it.get("part_name")), "lot": d.get("lots"),
                     "qty": d.get("qty"), "uom": d.get("uom") or "", "lps": d.get("lps"),
                     "n": len(d.get("containers") or []), "who": it["done_by"], "short": it["state"] == tracker.ITEM_SHORT,
                     "pick": p["id"], "serials": " ".join(c["serial"] for c in d.get("containers") or [])}
                if area and r["area"] != area:
                    continue
                if line and r["line"] != line:
                    continue
                if qtext and qtext.lower() not in " ".join(str(v or "") for v in r.values()).lower():
                    continue
                rows.append(r)
    rows.sort(key=lambda r: r["when"], reverse=True)
    return render_template("recent.html", rows=rows, lines=sorted(l for l in lines if l), f={"area": area, "line": line,
                           "q": qtext, "days": days})


def warm() -> dict:
    """Load the events and the lists every page needs (jobs, employees, locations). Runs at start in the
    background, and on /warm."""
    t = time.time()
    store.load()
    out = {"events": len(store.events)}
    for name, fn in (("jobs", all_jobs), ("employees", employees), ("locations", loc_index)):
        try:
            out[name] = len(fn())
        except Exception as e:  # noqa: BLE001
            out[name] = f"failed: {e}"
    out["seconds"] = round(time.time() - t, 2)
    return out


@app.get("/warm")
def warm_route():
    return warm()


if os.environ.get("PICK_WARM_ON_START", "1") == "1":
    threading.Thread(target=lambda: safe(warm, None), daemon=True).start()


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8086")), threaded=True)
