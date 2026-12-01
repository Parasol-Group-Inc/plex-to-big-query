"""Picking tracker: the rules and the pick state, no I/O (docs/PICKING_TRACKER.md).

The app never moves anything. A manager makes a pick for a job, the app suggests containers by the floor's
rules, a picker moves them in Plex on the handheld and marks each material done on the tablet. Every change
is an event (BigQuery PlexOps.pick_events); `fold` turns the events into picks.

Rules (Jennilyn, wireframe and meeting 2026-12-01; her list of locations replaces the defaults below):
- only containers with status OK or Released;
- not past use-by (the lot's use-by, else best-by);
- not in an excluded location: any work-center location (a line), 205-*, R5-* (retains), R and D,
  z**DO NOT USE**, Pre-Weigh Waste, shipping (Ship, PreShip, Shipping Dock, Kaya Ship), the sample rooms;
- not already on another open pick (the same container is never suggested twice);
- order: first-expiring lot first (FEFO), partial containers first, finish a lot before starting the
  next; a pallet (LP) is taken whole while the need is bigger than the pallet, else containers come off it.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import os
import re
from collections import Counter, OrderedDict

ELIGIBLE_STATUSES = {s.strip() for s in os.environ.get("PICK_STATUSES", "OK,Released").split(",") if s.strip()}
# Wireframe list (205-*, R5-3, R&D, DO NOT USE, pre-weigh waste) plus, from where OK stock sat in production on
# 2026-12-01: the other retains racks (R5-*), shipping (finished goods leaving) and the two sample rooms. Until
# Jennilyn's list replaces it (PICK_EXCLUDE_LOCATIONS, comma-separated, * wildcards).
EXCLUDE_LOCATIONS = [p.strip() for p in os.environ.get(
    "PICK_EXCLUDE_LOCATIONS", "205-*,R5-*,R and D,z**DO NOT USE**,Pre-Weigh Waste,Ship,PreShip,Shipping Dock,Kaya Ship,"
    "Inspection Samples Room,Component Sample Room").split(",") if p.strip()]
EXCLUDE_LOCATION_TYPES = {"Workcenter"}
PICKER_POSITIONS = os.environ.get("PICK_PICKER_POSITIONS", r"^(Technician|Lead)\b.*\bWarehouse\b")
AREAS = [a.strip() for a in os.environ.get("PICK_AREAS", "Bottling,Blending,Labeling,Label cage,Encapsulation").split(",")]
PRIORITIES = ["Normal", "High", "Urgent"]
FAR = dt.date(9999, 12, 31)


# ── locations ───────────────────────────────────────────────────────────────
def _excluded_name(code: str) -> bool:
    # fnmatch treats [] as a class; Plex names have none, and "*" in "z**DO NOT USE**" matches itself
    return any(code == p or fnmatch.fnmatchcase(code, p) for p in EXCLUDE_LOCATIONS)


def location_index(locations: list[dict]) -> dict:
    """locationCode -> {"type", "excluded": reason or None}."""
    out = {}
    for l in locations:
        code = l.get("locationCode") or ""
        why = None
        if l.get("locationType") in EXCLUDE_LOCATION_TYPES:
            why = "at a line"
        elif _excluded_name(code):
            why = "excluded location"
        out[code] = {"type": l.get("locationType"), "excluded": why}
    return out


def area_of(dest: str | None) -> str | None:
    d = (dest or "").lower()
    for key, area in (("bottl", "Bottling"), ("packaging", "Bottling"), ("label", "Labeling"), ("first 48", "Labeling"),
                      ("pre-weigh", "Blending"), ("pw -", "Blending"), ("ps -", "Blending"), ("blend", "Blending"),
                      ("powder", "Blending"), ("encap", "Encapsulation"), ("csr", "Encapsulation"),
                      ("print", "Label cage"), ("cage", "Label cage")):
        if key in d:
            return area if area in AREAS else None
    return None


def destination_options(locations: list[dict]) -> "OrderedDict[str, list[str]]":
    """Where a pick can go, by area: the lines (work-center locations, not the SCHED placeholders), the staging
    locations and the PW / PS bins and CSR racks next to the lines."""
    by = OrderedDict((a, []) for a in AREAS)
    by["Other"] = []
    for l in locations:
        code = l.get("locationCode") or ""
        line = l.get("locationType") == "Workcenter" and not code.startswith("SCHED") and \
            code not in ("Label Approval", "Label Design", "Label Rework", "Manufacture Rework")
        near = code.endswith(" Staging") or code.startswith(("PW - ", "PS - ")) or code.endswith(" - CSR")
        if line or near:
            by.setdefault(area_of(code) or "Other", []).append(code)
    for k in by:
        by[k].sort(key=natural)
    return OrderedDict((k, v) for k, v in by.items() if v)


def natural(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s or "")]


def default_destination(operations: list[dict], loc_index: dict) -> tuple[str | None, str | None]:
    """(destination, area) from the job's operations: a real line if Plex has one, else only the area of a
    SCHED - placeholder (the job sits on 'SCHED - Bottling' until it is put on a line)."""
    for o in operations or []:
        wc = o.get("workcenterCode") or ""
        if wc and not wc.startswith("SCHED") and wc in loc_index:
            return wc, area_of(wc)
    for o in operations or []:
        wc = o.get("workcenterCode") or ""
        if wc.startswith("SCHED"):
            return None, area_of(wc.replace("SCHED - ", "")) or area_of(o.get("operationCode"))
    for o in operations or []:
        a = area_of(o.get("operationCode"))
        if a:
            return None, a
    return None, None


# ── containers ──────────────────────────────────────────────────────────────
def _date(x) -> dt.date | None:
    if not x:
        return None
    try:
        return dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def lot_index(lots: list[dict]) -> dict:
    """lotId and lotNumber -> expiry date (use-by, else best-by)."""
    out = {}
    for l in lots:
        exp = _date(l.get("useByDateTime")) or _date(l.get("bestByDateTime"))
        for k in (l.get("id"), l.get("lotNumber")):
            if k:
                out[k] = exp
    return out


def _f(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def classify(containers: list[dict], loc_idx: dict, lot_idx: dict, today: dt.date,
             reserved: dict | None = None) -> list[dict]:
    """Every container of a part with `eligible` and, when not, `why`. `reserved`: serial -> pick name."""
    reserved = reserved or {}
    full = full_quantity(containers)
    out = []
    for c in containers:
        q = _f(c.get("quantity"))
        loc = c.get("location") or ""
        exp = lot_idx.get(c.get("lotId")) or lot_idx.get(c.get("lotNo"))
        li = loc_idx.get(loc) or {}
        why = None
        if q <= 0:
            why = "empty"
        elif c.get("containerStatus") not in ELIGIBLE_STATUSES:
            why = c.get("containerStatus") or "no status"
        elif li.get("excluded"):
            why = li["excluded"]
        elif _excluded_name(loc):
            why = "excluded location"
        elif exp and exp < today:
            why = "expired"
        elif c.get("serialNo") in reserved:
            why = f"on pick {reserved[c['serialNo']]}"
        out.append({"serial": c.get("serialNo"), "qty": q, "uom": c.get("quantityInventoryUnit") or "",
                    "loc": loc, "lot": c.get("lotNo") or "", "exp": exp.isoformat() if exp else None,
                    "lp": c.get("masterUnitNo") or None, "status": c.get("containerStatus"),
                    "partial": bool(full) and q < full, "eligible": why is None, "why": why})
    return out


def full_quantity(containers: list[dict]) -> float | None:
    """A full container's quantity for this part: the most common quantity (ties: the larger). Anything less is a
    partial. None when no quantity repeats (then nothing is called partial)."""
    qs = Counter(_f(c.get("quantity")) for c in containers if _f(c.get("quantity")) > 0)
    if not qs:
        return None
    best = max(qs.items(), key=lambda kv: (kv[1], kv[0]))
    return best[0] if best[1] > 1 else None


def units(cands: list[dict]) -> list[dict]:
    """Eligible containers as pick units: a pallet (all its eligible containers) or one loose container, in pick
    order: earliest expiry first; within a lot, loose partials, then pallets, then loose full containers."""
    pallets: dict = OrderedDict()
    loose = []
    for c in cands:
        if not c["eligible"]:
            continue
        if c["lp"]:
            pallets.setdefault(c["lp"], []).append(c)
        else:
            loose.append({"kind": "container", "lp": None, "items": [c]})
    out = loose + [{"kind": "pallet", "lp": lp, "items": sorted(items, key=lambda c: (c["qty"], natural(c["serial"])))}
                   for lp, items in pallets.items()]
    for u in out:
        its = u["items"]
        u["qty"] = sum(c["qty"] for c in its)
        u["exp"] = min((c["exp"] or "9999-12-31") for c in its)
        u["lot"] = its[0]["lot"] if len({c["lot"] for c in its}) == 1 else "mixed"
        u["loc"] = its[0]["loc"] if len({c["loc"] for c in its}) == 1 else "several"
        u["partial"] = u["kind"] == "container" and its[0]["partial"]
        rank = 0 if u["partial"] else (1 if u["kind"] == "pallet" else 2)
        u["key"] = (u["exp"], u["lot"], rank, natural(u["loc"]), natural(u["lp"] or its[0]["serial"]))
    return sorted(out, key=lambda u: u["key"])


def suggest(cands: list[dict], need: float) -> list[str]:
    """Serials to pick for `need`, by the unit order above. A pallet is taken whole while what is still needed is
    at least the pallet; otherwise containers come off it (smallest first) until covered. The last container
    may go over: the rest goes to the line."""
    picked, left = [], need
    for u in units(cands):
        if left <= 1e-9:
            break
        if u["kind"] == "pallet" and u["qty"] > left:
            for c in u["items"]:
                if left <= 1e-9:
                    break
                picked.append(c["serial"])
                left -= c["qty"]
        else:
            picked += [c["serial"] for c in u["items"]]
            left -= u["qty"]
    return picked


def describe(cands: list[dict], serials: list[str]) -> str:
    """'1 partial (148) + 3 pallets + 8 containers off a 4th · 4 locations' for a plan."""
    sel = set(serials)
    parts = []
    nloc = set()
    partial = [c for c in cands if c["serial"] in sel and not c["lp"] and c["partial"]]
    loose = [c for c in cands if c["serial"] in sel and not c["lp"] and not c["partial"]]
    whole, off = 0, []
    for lp in OrderedDict((c["lp"], 1) for c in cands if c["lp"]):
        members = [c for c in cands if c["lp"] == lp and c["eligible"]]
        took = [c for c in members if c["serial"] in sel]
        if took and len(took) == len(members):
            whole += 1
        elif took:
            off.append(len(took))
        nloc.update(c["loc"] for c in took)
    nloc.update(c["loc"] for c in partial + loose)
    if partial:
        parts.append(f"{len(partial)} partial ({fmt(sum(c['qty'] for c in partial))})")
    if whole:
        parts.append(f"{whole} pallet{'s' if whole > 1 else ''}")
    for n in off:
        parts.append(f"{n} container{'s' if n > 1 else ''} off a pallet")
    if loose:
        parts.append(f"{len(loose)} container{'s' if len(loose) > 1 else ''}")
    if not parts:
        return "nothing eligible"
    return " + ".join(parts) + f" · {len(nloc)} location{'s' if len(nloc) != 1 else ''}"


def fmt(q) -> str:
    q = _f(q)
    return f"{q:,.0f}" if abs(q - round(q)) < 1e-6 else f"{q:,.2f}"


# ── picks: events -> state ──────────────────────────────────────────────────
ITEM_OPEN, ITEM_DONE, ITEM_SHORT, ITEM_OFF = "open", "done", "short", "left off"


def fold(events: list[dict]) -> "OrderedDict[str, dict]":
    """Events (sorted by time) -> picks by id. Unknown kinds are kept in the history and otherwise ignored."""
    picks: "OrderedDict[str, dict]" = OrderedDict()
    for e in events:
        pid, kind, d = e["pick_id"], e["kind"], e.get("data") or {}
        if kind == "create":
            p = {**{k: v for k, v in d.items() if k != "items"}, "id": pid, "created_at": e["event_at"],
                 "created_by": e.get("actor"), "cancelled": False, "history": [], "problems": [], "items": []}
            for i, it in enumerate(d.get("items") or []):
                p["items"].append({**it, "n": i, "state": ITEM_OPEN if it.get("include", True) else ITEM_OFF,
                                   "selected": list(it.get("plan") or []), "picked": None, "done_at": None,
                                   "done_by": None})
            picks[pid] = p
        p = picks.get(pid)
        if not p:
            continue
        p["history"].append(e)
        p["updated_at"] = e["event_at"]
        it = p["items"][e["item"]] if e.get("item") is not None and 0 <= e["item"] < len(p["items"]) else None
        if kind == "assign":
            p["picker_id"], p["picker_name"] = d.get("picker_id"), d.get("picker_name")
        elif kind == "edit":
            p.update({k: v for k, v in d.items() if k in ("name", "area", "dest", "priority", "needed_by", "note")})
        elif kind == "select" and it:
            it["selected"] = list(d.get("serials") or [])
            p["started"] = True
        elif kind in ("item_done", "item_short") and it:
            it["state"] = ITEM_DONE if kind == "item_done" else ITEM_SHORT
            it["picked"], it["done_at"], it["done_by"] = d, e["event_at"], e.get("picker") or e.get("actor")
            it["selected"] = [c["serial"] for c in d.get("containers") or []]
            p["started"] = True
        elif kind == "item_reopen" and it:
            it["state"], it["picked"], it["done_at"], it["done_by"] = ITEM_OPEN, None, None, None
        elif kind == "item_leave_off" and it:
            it["state"] = ITEM_OFF if d.get("off", True) else ITEM_OPEN
        elif kind == "problem":
            p["problems"].append({"at": e["event_at"], "by": e.get("picker") or e.get("actor"), "text": d.get("text"),
                                  "item": e.get("item")})
        elif kind == "cancel":
            p["cancelled"], p["cancel_reason"] = True, d.get("reason")
        elif kind == "reopen":
            p["cancelled"] = False
    for p in picks.values():
        summarize(p)
    return picks


def summarize(p: dict) -> dict:
    items = [i for i in p["items"] if i["state"] != ITEM_OFF]
    done = [i for i in items if i["state"] in (ITEM_DONE, ITEM_SHORT)]
    p["n_items"], p["n_done"] = len(items), len(done)
    p["short"] = any(i["state"] == ITEM_SHORT for i in items) or any(
        i.get("eligible_qty") is not None and i["eligible_qty"] < i.get("need", 0) for i in items if i["state"] == ITEM_OPEN)
    if p["cancelled"]:
        p["status"] = "Cancelled"
    elif items and len(done) == len(items):
        p["status"] = "Done"
        p["done_at"] = max(i["done_at"] for i in done)
    elif done or p.get("started"):
        p["status"] = "In progress"
    else:
        p["status"] = "Not started"
    p["open"] = p["status"] in ("Not started", "In progress")
    return p


def reserved_serials(picks, except_pick: str | None = None) -> dict:
    """serial -> pick name, for containers planned or selected on open items of open picks."""
    out = {}
    for p in picks.values():
        if not p["open"] or p["id"] == except_pick:
            continue
        for it in p["items"]:
            if it["state"] == ITEM_OPEN:
                for s in it["selected"]:
                    out[s] = p.get("name") or p["id"]
    return out


# ── business days (Recently picked) ─────────────────────────────────────────
def business_days_back(today: dt.date, n: int) -> dt.date:
    """The first day of the last n business days (Mon-Fri) up to today included."""
    d, count = today, 0
    while True:
        if d.weekday() < 5:
            count += 1
            if count == n:
                return d
        d -= dt.timedelta(days=1)


def short_name(name: str | None) -> str:
    """'POWDER | HT Rice Flour' -> 'HT Rice Flour'; 'BOTTLE | 300cc White ...' -> '300cc White ...'."""
    s = (name or "").split("|")[-1].strip()
    return s or (name or "")
