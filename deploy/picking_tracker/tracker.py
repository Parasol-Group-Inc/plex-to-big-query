"""Picking tracker: the rules and the pick state, no I/O (docs/PICKING_TRACKER.md).

The app never moves anything. A creator makes a pick for a job, the app suggests containers by the floor's
rules, a picker moves them in Plex on the handheld and marks each material done on the tablet. Every change is
an event (BigQuery PlexOps.pick_events); `fold` turns the events into picks, and `fold_config` the config
events (rules, approved creators, pickers added as "Other") into the settings Jennilyn edits without a deploy.

Rules: Jennilyn's "Vox Picking App · Requirements v1" (2026-12-01), section "Pick rules":
- eligible only if status OK or Released; not at a workcenter (a line); not in location group Retains (Quality
  Holding until 12-07: its 201-204 racks are picked from, only 205 is avoided); not in a named location (R and D, Receiving ..., DO NOT USE, pre-weigh waste / returns);
  not starting with 205; not R#-#; best-by / use-by not before today; not on another open pick; matching the
  line's lot or expiration lock;
- order: oldest date first; partial containers and partial pallets first; stay on ONE lot when it can cover
  the need, after using up the partials of older lots; whole pallets, then containers off a pallet only for
  the remainder; stop when covered (the last container goes whole: never split);
- a unit mismatch between the requirement and the stock is flagged instead of suggested.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import re
from collections import Counter, OrderedDict

# ── defaults (the requirements doc); config events override every key ──────
DEFAULT_RULES = {
    "statuses": ["OK", "Released"],
    "exclude_types": ["Workcenter"],
    # Sample Room (Component Sample Room, Sample Room, SR-A/B ...) and Quarantine: out since 12-03 (Jennilyn, decision 6).
    # Supply Crib, Subcontractor and Bottling Return stay in ("it would encourage them to put that stuff away or use it").
    # Quality Holding: back in on 12-07 (team: "we want 201-204 locations, just avoid 205"). Its 567 locations are the
    # 201-204 racks plus four named ones; Customer Returns stays out by name below. Quality Released Staging is picked
    # from (team, 12-07: "can we add this one to be picked from as well?").
    "exclude_groups": ["Retains", "Sample Room", "Quarantine"],
    "exclude_locations": ["R and D", "Receiving", "Receiving Dock", "Receiving Inspection", "Reefer Truck",
                          "Customer Returns",
                          "Quarantine Labels", "Inspection Samples Room", "Warehouse Office", "WIP - CSR",
                          "z**DO NOT USE**", "Pre-Weigh Waste", "Pre-Weigh Returns"],
    "exclude_patterns": ["205*", "R[0-9]-[0-9]*", "R[0-9][0-9]-[0-9]*"],
    # CR2 (Jennilyn's change requests, 12-10; Diego): PW locations ("PW - B10", "PW-B9") are the blending staging area.
    # Material there is already picked for another blend: never a source. Any case; spaces around the dash ignored.
    "exclude_prefixes": ["PW"],
    "picker_positions": [r"^(Technician|Lead)\b.*\bWarehouse\b"],
    # area -> Plex workcenter groups (raw_Part_v_Workcenter.Workcenter_Group) and extra destinations
    "area_groups": {"Bottling": ["Bottling"], "Blending": ["Blending", "Pre-Weigh"], "Labeling": ["Labeling"],
                    "Label cage": ["Printing"]},
    "area_destinations": {"Blending": ["Pre-Weigh Staging"]},
    # CR2: PW locations are valid destinations for Blending picks only (Bottling and Labeling: their lines only).
    "area_destination_prefixes": {"Blending": ["PW"]},
    "not_destinations": ["Label Approval", "Label Design", "Label Rework"],
}
RULE_HELP = {
    "statuses": "Container statuses that can be picked",
    "exclude_types": "Plex location types never picked from (Workcenter = any line)",
    "exclude_groups": "Plex location groups never picked from",
    "exclude_locations": "Locations never picked from (exact names)",
    "exclude_patterns": "Location name patterns never picked from (* = anything, [0-9] = a digit)",
    "exclude_prefixes": "Location prefixes never picked from (any case, spaces ignored: PW = blend staging)",
    "picker_positions": "Plex positions listed as pickers (a pattern, any case)",
    "area_groups": "Area = Plex workcenter groups (its lines are the destinations)",
    "area_destinations": "Area = other allowed destinations",
    "area_destination_prefixes": "Area = locations starting with these are also destinations",
    "not_destinations": "Workcenters never offered as destinations",
}
AREAS = list(DEFAULT_RULES["area_groups"])
PRIORITIES = ["Normal", "High", "Urgent"]
CLOSED_JOB = {"Completed", "Cancelled", "Closed"}
PROBLEM_REASONS = ["Container not where Plex says", "Wrong quantity", "Damaged", "Other"]


def rules_from(cfg: dict | None) -> dict:
    out = json.loads(json.dumps(DEFAULT_RULES))
    for k, v in ((cfg or {}).get("rule") or {}).items():
        if k in out and v.get("active", True) and v.get("value") is not None:
            out[k] = v["value"]
    return out


# ── locations ───────────────────────────────────────────────────────────────
def has_prefix(code: str | None, prefixes) -> bool:
    """'PW - B10', 'PW-B9', 'pw -a3' start with PW; 'PWR room' does not (a letter after the prefix: another word)."""
    c = re.sub(r"\s+", "", code or "").lower()
    for p in prefixes or []:
        q = re.sub(r"\s+", "", p or "").lower()
        if q and c.startswith(q) and (len(c) == len(q) or not c[len(q)].isalpha()):
            return True
    return False


STAGING_WHY = "PW blend staging (already picked for a blend)"


def _name_excluded(code: str, rules: dict) -> bool:
    if has_prefix(code, rules.get("exclude_prefixes")):
        return True
    if code in rules["exclude_locations"]:
        return True
    # fnmatchcase: "*" anything, "[0-9]" a digit; "z**DO NOT USE**" is matched exactly above
    return any(fnmatch.fnmatchcase(code, p) for p in rules["exclude_patterns"])


def location_index(locations: list[dict], groups: dict | None, rules: dict) -> dict:
    """locationCode -> {type, group, excluded: reason or None}. `groups`: location -> Plex location group (from
    our copy of Common_v_Location / Common_v_Location_Group; None when not loaded yet)."""
    out = {}
    for l in locations:
        code = l.get("locationCode") or ""
        grp = (groups or {}).get(code)
        why = None
        if has_prefix(code, rules.get("exclude_prefixes")):
            why = STAGING_WHY
        elif l.get("locationType") in rules["exclude_types"]:
            why = "at a line" if l.get("locationType") == "Workcenter" else f"{l.get('locationType')} location"
        elif grp and grp in rules["exclude_groups"]:
            why = grp
        elif _name_excluded(code, rules):
            why = "excluded location"
        out[code] = {"type": l.get("locationType"), "group": grp, "excluded": why}
    return out


def area_of_group(group: str | None, rules: dict) -> str | None:
    for area, groups in rules["area_groups"].items():
        if group in groups:
            return area
    return None


def destination_options(locations: list[dict], wc_groups: dict, rules: dict) -> "OrderedDict[str, list[str]]":
    """Area -> destinations: the area's workcenters (Type Workcenter, in its Plex workcenter groups; not the SCHED
    placeholders) plus its extra destinations (Blending: Pre-Weigh Staging)."""
    by = OrderedDict((a, []) for a in rules["area_groups"])
    codes = {l.get("locationCode") for l in locations}
    for l in locations:
        code = l.get("locationCode") or ""
        if l.get("locationType") != "Workcenter" or code.startswith("SCHED") or code in rules["not_destinations"]:
            continue
        area = area_of_group(wc_groups.get(code), rules) or area_by_name(code)
        if area in by:
            by[area].append(code)
    for area, extra in rules["area_destinations"].items():
        for code in extra:
            if code in codes and code not in by.setdefault(area, []):
                by[area].append(code)
    for area, prefixes in (rules.get("area_destination_prefixes") or {}).items():
        for code in sorted(c for c in codes if c and has_prefix(c, prefixes)):
            if code not in by.setdefault(area, []):
                by[area].append(code)
    for k in by:
        by[k].sort(key=natural)
    return by


def area_by_name(code: str | None) -> str | None:
    """Fallback when our copy's workcenter groups are not loaded."""
    d = (code or "").lower()
    for key, area in (("bottl", "Bottling"), ("label", "Labeling"), ("first 48", "Labeling"), ("pre-weigh", "Blending"),
                      ("blend", "Blending"), ("print", "Label cage"), ("cage", "Label cage")):
        if key in d:
            return area
    return None


def natural(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s or "")]


def default_destination(operations: list[dict], wc_groups: dict, rules: dict, dest_ok: set) -> tuple[str | None, str | None]:
    """(destination, area) from the job's scheduled workcenter: the line itself when it is a destination, else only
    the area (a job on 'SCHED - Bottling' waits to be put on a line)."""
    for o in operations or []:
        wc = o.get("workcenterCode") or ""
        if not wc:
            continue
        area = area_of_group(wc_groups.get(wc), rules) or area_by_name(wc)
        return (wc if wc in dest_ok else None), area
    for o in operations or []:
        a = area_by_name(o.get("operationCode"))
        if a:
            return None, a
    return None, None


# ── units ───────────────────────────────────────────────────────────────────
UNIT_ALIASES = {"ea": "ea", "each": "ea", "eaches": "ea", "pcs": "ea", "pc": "ea", "pieces": "ea", "piece": "ea",
                "kg": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg", "g": "g", "gram": "g", "grams": "g",
                "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb", "l": "l", "liter": "l", "liters": "l"}


def unit_key(u: str | None) -> str:
    u = (u or "").strip().lower()
    return UNIT_ALIASES.get(u, u)


# ── containers ──────────────────────────────────────────────────────────────
def _date(x) -> dt.date | None:
    if not x:
        return None
    try:
        return dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def lot_index(lots: list[dict]) -> dict:
    """lotId and lotNumber -> expiry: the EARLIER of best-by and use-by (a container past either is out)."""
    out = {}
    for l in lots:
        ds = [d for d in (_date(l.get("bestByDateTime")), _date(l.get("useByDateTime"))) if d]
        exp = min(ds) if ds else None
        for k in (l.get("id"), l.get("lotNumber")):
            if k:
                out[k] = exp
    return out


def _f(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def classify(containers: list[dict], loc_idx: dict, lot_idx: dict, today: dt.date, rules: dict,
             reserved: dict | None = None, lock: dict | None = None) -> list[dict]:
    """Every container of a part with `eligible` and, when not, `why`. `reserved`: serial -> pick name.
    `lock`: {"lot": lotNo} or {"exp_on_or_after": "YYYY-MM-DD"} from the pick line."""
    reserved, lock = reserved or {}, lock or {}
    full = full_quantity(containers)
    lock_exp = _date(lock.get("exp_on_or_after"))
    out = []
    for c in containers:
        q = _f(c.get("quantity"))
        loc = c.get("location") or ""
        exp = lot_idx.get(c.get("lotId")) or lot_idx.get(c.get("lotNo"))
        li = loc_idx.get(loc) or {}
        why = None
        if q <= 0:
            why = "empty"
        elif c.get("containerStatus") not in rules["statuses"]:
            why = c.get("containerStatus") or "no status"
        elif li.get("excluded"):
            why = li["excluded"]
        elif _name_excluded(loc, rules):
            why = STAGING_WHY if has_prefix(loc, rules.get("exclude_prefixes")) else "excluded location"
        elif exp and exp < today:
            why = "expired"
        elif c.get("serialNo") in reserved:
            why = f"on pick {reserved[c['serialNo']]}"
        elif lock.get("lot") and (c.get("lotNo") or "") != lock["lot"]:
            why = "not the locked lot"
        elif lock_exp and (not exp or exp < lock_exp):
            why = f"expires before {lock_exp.isoformat()}"
        out.append({"serial": c.get("serialNo"), "qty": q, "uom": c.get("quantityInventoryUnit") or "",
                    "loc": loc, "lot": c.get("lotNo") or "", "exp": exp.isoformat() if exp else None,
                    "lp": c.get("masterUnitNo") or None, "status": c.get("containerStatus"),
                    "partial": bool(full) and q < full, "eligible": why is None, "why": why})
    return out


def _mode(values) -> float | None:
    """Most common value (ties: the larger); None when nothing repeats."""
    qs = Counter(v for v in values if v > 0)
    if not qs:
        return None
    best = max(qs.items(), key=lambda kv: (kv[1], kv[0]))
    return best[0] if best[1] > 1 else None


def full_quantity(containers: list[dict]) -> float | None:
    """A full container's quantity for this part: the most common container quantity. Less is a partial."""
    return _mode(_f(c.get("quantity")) for c in containers)


def unit_mismatch(need_uom: str, cands: list[dict]) -> str | None:
    """'job needs kgs, stock is in eaches' when the requirement's unit differs from the eligible stock's."""
    units = Counter(unit_key(c["uom"]) for c in cands if c["eligible"] and c["uom"])
    if not units or not need_uom:
        return None
    stock = units.most_common(1)[0][0]
    if unit_key(need_uom) != stock:
        shown = next(c["uom"] for c in cands if c["eligible"] and unit_key(c["uom"]) == stock)
        return f"the job needs {need_uom}, the stock is in {shown}"
    return None


def units(cands: list[dict]) -> list[dict]:
    """Eligible containers as pick units: one loose container, or a pallet's containers OF ONE LOT. A pallet holding two
    lots is two units, one per lot, so oldest-first uses the older lot's containers first (Jennilyn 12-03: a pallet with
    two lots is fine when one of them gets used up). There is no "usual pallet" any more (12-03: pallet sizes are not
    standard). Sorted oldest date, then lot, location, pallet."""
    pallets: dict = OrderedDict()
    loose = []
    for c in cands:
        if not c["eligible"]:
            continue
        if c["lp"]:
            pallets.setdefault((c["lp"], c["lot"]), []).append(c)
        else:
            loose.append({"kind": "container", "lp": None, "items": [c]})
    out = loose + [{"kind": "pallet", "lp": lp, "items": sorted(items, key=lambda c: (c["qty"], natural(c["serial"])))}
                   for (lp, _lot), items in pallets.items()]
    for u in out:
        its = u["items"]
        u["qty"] = sum(c["qty"] for c in its)
        u["exp"] = min((c["exp"] or "9999-12-31") for c in its)
        u["lot"] = its[0]["lot"]
        u["loc"] = its[0]["loc"] if len({c["loc"] for c in its}) == 1 else "several"
        u["partial"] = its[0]["partial"] if u["kind"] == "container" else False
        u["key"] = (u["exp"], u["lot"], natural(u["loc"]), natural(u["lp"] or its[0]["serial"]))
    return sorted(out, key=lambda u: u["key"])


def _fill_lot(us: list[dict], need: float) -> tuple[list[str], float]:
    """Within one lot (Jennilyn 12-03, decision 1): when one unit covers what is still needed, take the SMALLEST such
    unit; otherwise take the largest and look again. A pallet bigger than what is left gives up containers, chosen
    the same way. A container is never split. Returns (serials, still needed)."""
    picked, left, pool = [], need, list(us)
    while left > 1e-9 and pool:
        cover = [u for u in pool if u["qty"] + 1e-9 >= left]
        if cover:
            u = min(cover, key=lambda u: (u["qty"], u["key"]))
            if u["kind"] == "pallet" and u["qty"] > left + 1e-9 and len(u["items"]) > 1:
                singles = [{"kind": "container", "qty": c["qty"], "items": [c], "key": (natural(c["serial"]),)}
                           for c in u["items"]]
                more, left = _fill_lot(singles, left)
                return picked + more, left
            return picked + [c["serial"] for c in u["items"]], left - u["qty"]
        u = max(pool, key=lambda u: u["qty"])          # ties: the first in date / lot / location order
        pool.remove(u)
        picked += [c["serial"] for c in u["items"]]
        left -= u["qty"]
    return picked, left


def suggest(cands: list[dict], need: float) -> list[str]:
    """Serials to pick for `need` (rules decided by Jennilyn on 12-03, docs/PICKING_TRACKER.md "The rules"):
    1. Oldest first (FIFO): lots in date order. A lot that cannot cover what is still needed is used up whole, so a
       small older remainder never goes to waste ("use up that two kilos first"), then the next lot.
    2. The first lot that covers what is left: the smallest unit that covers it, otherwise the largest first.
    3. Not enough eligible stock: everything (short)."""
    if need <= 0:
        return []
    us = units(cands)
    picked, left = [], need
    for lk in OrderedDict(((u["exp"], u["lot"]), 1) for u in us):
        mine = [u for u in us if (u["exp"], u["lot"]) == lk]
        total = sum(u["qty"] for u in mine)
        if total + 1e-9 < left:
            for u in mine:
                picked += [c["serial"] for c in u["items"]]
            left -= total
            continue
        more, left = _fill_lot(mine, left)
        return picked + more
    return picked


def lots_in(cands: list[dict], serials: list[str]) -> list[str]:
    """The lots a plan uses, oldest first ('' = no lot). Create pick warns at 3 or more (12-03: two is normal)."""
    sel = set(serials)
    seen = OrderedDict()
    for c in sorted((c for c in cands if c["serial"] in sel), key=lambda c: (c["exp"] or "9999-12-31", c["lot"])):
        seen.setdefault(c["lot"], 1)
    return list(seen)


def describe(cands: list[dict], serials: list[str]) -> str:
    """'1 partial (148) + 3 pallets + 8 containers off a pallet · 4 locations' for a plan."""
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


# ── job sets: one line per material (CR1, CR4) ─────────────────────────────
WEIGH_REVISION = "Weigh"   # a weighing (Pre-Weigh) job's part revision starts with it: WeighRaw, WeighGrm, WeighMg (12-11,
                           # both Plex environments); its BOM is the part itself.


def is_weighing(revision: str | None) -> bool:
    return (revision or "").startswith(WEIGH_REVISION)


def set_lines(jobs: list[dict], lines_of: dict) -> tuple[list[dict], list[dict]]:
    """Lines for a pick over one or more job sets. `jobs`: member jobs (API rows) each with "_set" (its set number);
    `lines_of`: job number -> its BOM lines (part_id, part_no, uom, need, per).

    1. A line whose material ANOTHER job of the same set makes is dropped: in a blend set the blend job's BOM lists the
       weighed parts, and its weighing jobs make exactly those (Plex PROD set 800: blend job 4306 needs 0.0123 x 435 =
       5.35 kg of 12387-01VOXNU-1; weighing job 4307 makes 5.351 kg of it from the same part). Kept, the material
       would be asked for twice. A weighing job's own line (the part it weighs) is kept: the job that makes it is itself.
    2. The rest: one line per material and unit, need summed, `jobs` = every job it covers (CR1: Recently picked lists
       them all), `job_no` = their numbers.
    Returns (lines, dropped)."""
    made = {(j.get("_set"), j.get("partId")): str(j.get("jobNumber")) for j in jobs}
    out: "OrderedDict[tuple, dict]" = OrderedDict()
    dropped = []
    for j in jobs:
        jn = str(j.get("jobNumber"))
        for l in lines_of.get(jn) or []:
            maker = made.get((j.get("_set"), l["part_id"]))
            if maker and maker != jn:
                dropped.append({**l, "job_no": jn, "made_by": maker, "set_no": j.get("_set")})
                continue
            key = (l["part_id"], unit_key(l.get("uom")))
            row = out.get(key)
            if row is None:
                row = out[key] = {"part_id": l["part_id"], "part_no": l["part_no"], "uom": l.get("uom") or "",
                                  "need": 0.0, "per": l.get("per"), "jobs": [], "job_id": j.get("id")}
            row["need"] += float(l.get("need") or 0)
            row["jobs"].append({"job_no": jn, "job_id": j.get("id"), "set_no": j.get("_set"), "need": float(l.get("need") or 0)})
    for row in out.values():
        row["job_no"] = ", ".join(x["job_no"] for x in row["jobs"])
        row["breakdown"] = breakdown(row)
    return list(out.values()), dropped


def breakdown(line: dict) -> str:
    """'Blend job sets 800, 801, 802, 803 · 85.61 kg each' (CR4 picker view), or 'Job 4307' for one job."""
    jobs = line.get("jobs") or []
    if len(jobs) <= 1:
        return f"Job {jobs[0]['job_no']}" if jobs else ""
    sets = list(OrderedDict((x.get("set_no"), 1) for x in jobs if x.get("set_no")))
    needs = [x["need"] for x in jobs]
    uom = line.get("uom") or ""
    each = (f"{fmt(needs[0])} {uom} each" if max(needs) - min(needs) <= 1e-6
            else " + ".join(fmt(n) for n in needs) + f" {uom}")
    if len(sets) > 1:
        return f"Blend job sets {', '.join(sets)} · {each}"
    return f"Jobs {', '.join(x['job_no'] for x in jobs)} · {each}"


def compare_sets(sets: list[dict], tolerance: float = 0.10) -> dict:
    """CR4 step 3: do the job sets make the same blend? `sets`: [{"set_no", "materials": {part_no: need}}]. The
    reference is the most common material list; a set is flagged when its list differs, or when one of its quantities
    is more than `tolerance` (10%) from the median of the sets that have that material. Returns set_no -> [reasons]."""
    if not sets:
        return {}
    keyed = Counter(tuple(sorted(s["materials"])) for s in sets)
    ref = set(keyed.most_common(1)[0][0])
    out = {}
    for s in sets:
        why = []
        mine = set(s["materials"])
        if mine - ref:
            why.append("extra material: " + ", ".join(sorted(mine - ref)))
        if ref - mine:
            why.append("missing: " + ", ".join(sorted(ref - mine)))
        for part in sorted(mine & ref):
            vals = sorted(x["materials"][part] for x in sets if part in x["materials"])
            med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
            q = s["materials"][part]
            if med > 0 and abs(q - med) / med > tolerance:
                why.append(f"{part}: {fmt(q)} vs {fmt(med)} in the others ({(q - med) / med:+.0%})")
        out[s["set_no"]] = why
    return out


# ── picks: events -> state ──────────────────────────────────────────────────
ITEM_OPEN, ITEM_DONE, ITEM_SHORT, ITEM_OFF = "open", "done", "short", "left off"
CONFIG_PICK = "_config"


VOID = "void"


def active(events: list[dict]) -> list[dict]:
    """The events that count: every event except `void` events and the events they void (since 2026-12-03, the admin
    fail-safe scripts/picking_admin.py). Nothing is ever deleted: a mistaken creator action is undone by a void event
    naming its event_id, written by an admin outside the app; the app folds `active(events)`."""
    voided = {i for e in events if e.get("kind") == VOID for i in ((e.get("data") or {}).get("event_ids") or [])}
    return [e for e in events if e.get("kind") != VOID and e.get("event_id") not in voided]


def fold(events: list[dict]) -> "OrderedDict[str, dict]":
    """Events (in time order) -> picks by id. Config events (pick_id _config) are skipped here."""
    picks: "OrderedDict[str, dict]" = OrderedDict()
    for e in events:
        pid, kind, d = e["pick_id"], e["kind"], e.get("data") or {}
        if pid == CONFIG_PICK:
            continue
        if kind == "create":
            p = {**{k: v for k, v in d.items() if k != "items"}, "id": pid, "created_at": e["event_at"],
                 "created_by": e.get("actor"), "cancelled": False, "history": [], "problems": [], "items": []}
            for i, it in enumerate(d.get("items") or []):
                p["items"].append({**it, "n": i, "state": ITEM_OPEN if it.get("include", True) else ITEM_OFF,
                                   "selected": list(it.get("plan") or []), "locs": dict(it.get("plan_locs") or {}),
                                   # CR3: what each container was when it was planned / ticked (qty, lot, pallet).
                                   # Coverage counts these, not the live read: a container moved to the line stays.
                                   "snap": dict(it.get("plan_snap") or {}), "dropped": {},
                                   "picked": None, "done_at": None, "done_by": None})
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
            it["locs"].update(d.get("locs") or {})
            it["snap"].update(d.get("snap") or {})
            if e.get("picker"):
                p.setdefault("started_at", e["event_at"])
                it["touched"] = True
        elif kind in ("item_done", "item_short") and it:
            it["state"] = ITEM_DONE if kind == "item_done" else ITEM_SHORT
            it["picked"], it["done_at"], it["done_by"] = d, e["event_at"], e.get("picker") or e.get("actor")
            it["selected"] = [c["serial"] for c in d.get("containers") or []]
            p.setdefault("started_at", e["event_at"])
        elif kind == "dropoff" and it:
            # CR3: the picker confirms containers dropped at the destination, pallet by pallet (undo: "undo": true)
            for s_ in d.get("serials") or []:
                if d.get("undo"):
                    it["dropped"].pop(s_, None)
                else:
                    it["dropped"][s_] = {"at": e["event_at"], "by": e.get("picker") or e.get("actor")}
        elif kind == "item_reopen" and it:
            it["state"], it["picked"], it["done_at"], it["done_by"] = ITEM_OPEN, None, None, None
        elif kind == "item_leave_off" and it:
            it["state"] = ITEM_OFF if d.get("off", True) else ITEM_OPEN
        elif kind == "problem":
            p["problems"].append({"at": e["event_at"], "by": e.get("picker") or e.get("actor"), "text": d.get("text"),
                                  "reason": d.get("reason"), "item": e.get("item")})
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
    p["short"] = any(i["state"] == ITEM_SHORT or i.get("approved_short") for i in items)
    if p["cancelled"]:
        p["status"] = "Cancelled"
    elif items and len(done) == len(items):
        p["status"] = "Done"
        p["done_at"] = max(i["done_at"] for i in done)
    elif done or p.get("started_at"):
        p["status"] = "In progress"
    else:
        p["status"] = "Not started"
    p["open"] = p["status"] in ("Not started", "In progress")
    return p


def reserved_serials(picks, except_pick: str | None = None) -> dict:
    """serial -> pick name, for containers planned or selected on open items of open picks (one open pick each)."""
    out = {}
    for p in picks.values():
        if not p["open"] or p["id"] == except_pick:
            continue
        for it in p["items"]:
            if it["state"] == ITEM_OPEN:
                for s in it["selected"]:
                    out[s] = p.get("name") or p["id"]
    return out


def fold_config(events: list[dict]) -> dict:
    """Config events -> {"rule": {key: row}, "creator": {email: row}, "picker": {employee id: row}, "scheduler": {email:
    row} (CR5: the blend_scheduler role, on the same approved-user list)}; the last event
    per (list, key) wins. A row: {"value", "active", "by", "at"}."""
    out: dict = {"rule": {}, "creator": {}, "picker": {}, "scheduler": {}}
    for e in events:
        if e["pick_id"] != CONFIG_PICK or e["kind"] != "config":
            continue
        d = e.get("data") or {}
        lst, key = d.get("list"), d.get("key")
        if lst in out and key:
            out[lst][key.lower() if lst in ("creator", "scheduler") else key] = {
                "value": d.get("value"), "active": d.get("active", True), "by": e.get("actor"), "at": e["event_at"]}
    return out


# ── blend scheduling runs (CR5) ────────────────────────────────────────────
SCHED_PREFIX = "_sched_"     # pick_id of a scheduling run's events: fold() ignores them (no "create")


def fold_schedule(events: list[dict]) -> "OrderedDict[str, dict]":
    """Scheduling-run events -> runs by id, newest last. A run: the plan (`sched_plan`: who, the job sets, the two
    workcenters, every job operation to change with its current and new workcenter), then one `sched_result` per
    update tried (ok, or the Plex error), and `sched_retry` (failed -> pending again)."""
    runs: "OrderedDict[str, dict]" = OrderedDict()
    for e in events:
        pid = e.get("pick_id") or ""
        if not pid.startswith(SCHED_PREFIX):
            continue
        d = e.get("data") or {}
        if e["kind"] == "sched_plan":
            runs[pid] = {**{k: v for k, v in d.items() if k != "updates"}, "id": pid, "by": e.get("actor"),
                         "at": e["event_at"], "updates": [{**u, "i": i, "state": "pending", "error": None, "tried_at": None}
                                                          for i, u in enumerate(d.get("updates") or [])]}
            continue
        r = runs.get(pid)
        if not r:
            continue
        if e["kind"] == "sched_result" and 0 <= (d.get("i") if d.get("i") is not None else -1) < len(r["updates"]):
            u = r["updates"][d["i"]]
            u.update(state="ok" if d.get("ok") else "failed", error=d.get("error"), tried_at=e["event_at"],
                     seen_wc=d.get("seen_wc"))
        elif e["kind"] == "sched_retry":
            for u in r["updates"]:
                if u["state"] == "failed":
                    u["state"] = "pending"
    for r in runs.values():
        c = Counter(u["state"] for u in r["updates"])
        r["n_ok"], r["n_failed"], r["n_pending"] = c["ok"], c["failed"], c["pending"]
    return runs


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
    """'POWDER | HT Rice Flour' -> 'HT Rice Flour'."""
    s = (name or "").split("|")[-1].strip()
    return s or (name or "")
