"""Turn what A&O sends into rows, under the current settings. Pure: no Flask, no BigQuery.

The shape follows Gerard Lucas (Conperio, 2026-12-16): A&O has no start/end time of past statuses; it
sends the CURRENT state of a work center (status, job, part) when the status or job changes and on a
timer, with counts and OEE per hour, shift and day, and counts per setup (the loaded job). So one
message = one work center at one moment. Status periods (start/end) are rebuilt in BigQuery from
consecutive messages (view ao_status_periods in schema.sql).

One message ->
  one row of ao_messages  (the state at event_time)
  one row of ao_metrics per (scope, period) in its counts / oee lists, merged when both name it
"""
import datetime as dt
import hashlib
import json
import re
from zoneinfo import ZoneInfo

from settings import CANONICAL_STATUSES

ID_RE = re.compile(r"[A-Za-z0-9_.:\-]{1,128}")


class Bad(Exception):
    pass


def parse_time(v, s, field):
    """A UTC datetime from ISO 8601 (with or without offset, per settings) or Unix seconds/ms."""
    t = s["time"]
    if isinstance(v, bool):
        raise Bad(f"{field}: a time")
    if isinstance(v, (int, float)):
        if not t["accept_epoch"]:
            raise Bad(f"{field}: ISO 8601 text, e.g. 2026-12-16T15:26:50-07:00 (numbers are turned off)")
        secs = v / 1000 if v > 1e11 else v
        try:
            return dt.datetime.fromtimestamp(secs, dt.timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise Bad(f"{field}: not a usable Unix time") from None
    if not isinstance(v, str) or not v.strip():
        raise Bad(f"{field}: a time")
    try:
        d = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        raise Bad(f"{field}: ISO 8601, e.g. 2026-12-16T15:26:50-07:00") from None
    if d.tzinfo is None:
        if t["require_offset"]:
            raise Bad(f"{field}: needs a UTC offset (-07:00 or Z)")
        d = d.replace(tzinfo=ZoneInfo(t["naive_timezone"]))
    return d.astimezone(dt.timezone.utc)


def text(v, field, n=200):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise Bad(f"{field}: text")
    return str(v).strip()[:n] or None


def number(v, field):
    if v is None or v == "":
        return None
    if isinstance(v, str):
        try:
            v = float(v.strip().rstrip("%"))
        except ValueError:
            raise Bad(f"{field}: a number") from None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Bad(f"{field}: a number")
    return float(v)


def ratio(v, s, field):
    """OEE parts as a fraction (0.85), whatever scale A&O sends."""
    x = number(v, field)
    if x is None:
        return None
    scale = s["metrics"]["percent_scale"]
    if scale == "percent" or (scale == "auto" and x > 2):
        x /= 100
    if not 0 <= x <= 2:
        raise Bad(f"{field}: between 0 and 2 as a fraction (0.85) or 0-200 as a percent")
    return round(x, 6)


def pick(obj, names, canonical):
    """The value A&O sent under its own name for one of our fields."""
    return obj.get(names.get(canonical, canonical))


def unpack(body, s):
    """The list of messages in a request body, per body.envelope."""
    b = s["body"]
    env, field = b["envelope"], b["batch_field"]
    if env in ("auto", "batch"):
        if isinstance(body, list):
            return body if env == "auto" else _bad_env(f'body: {{"{field}": [...]}}')
        if isinstance(body, dict):
            for k in ([field] if env == "batch" else [field, "messages", "events"]):
                if isinstance(body.get(k), list):
                    return body[k]
            if env == "batch":
                return _bad_env(f'body: {{"{field}": [...]}}')
    if env in ("auto", "single") and isinstance(body, dict):
        return [body]
    return _bad_env("body: a JSON message" + ("" if env == "single" else f' or {{"{field}": [...]}}'))


def _bad_env(msg):
    raise Bad(msg)


def derived_id(m):
    """A stable id from the content, for senders that send none: a resend of the same message dedupes."""
    raw = json.dumps(m, sort_keys=True, separators=(",", ":"), default=str)
    return "h-" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def metric_rows(m, s, names, base):
    """Rows for ao_metrics from the message's counts and oee lists, merged by (scope, period)."""
    out, order = {}, []
    mn = s["field_names"]["metric"]
    for listname, kind in (("counts", "count"), ("oee", "oee")):
        items = pick(m, names, listname)
        if items is None:
            continue
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list):
            raise Bad(f"{names.get(listname, listname)}: a list of objects")
        for i, it in enumerate(items):
            where = f"{names.get(listname, listname)}[{i}]"
            if not isinstance(it, dict):
                raise Bad(f"{where}: an object")
            scope = text(pick(it, mn, "scope"), f"{where}.scope", 20)
            scope = (scope or "").lower()
            if scope not in s["metrics"]["scopes"]:
                raise Bad(f"{where}.scope: one of {s['metrics']['scopes']}")
            ps = pick(it, mn, "period_start")
            pstart = parse_time(ps, s, f"{where}.period_start") if ps is not None else None
            if pstart is None and scope != "setup":
                raise Bad(f"{where}.period_start: required for scope '{scope}'")
            pe = pick(it, mn, "period_end")
            pend = parse_time(pe, s, f"{where}.period_end") if pe is not None else None
            row = {
                "scope": scope,
                "period_start": pstart.isoformat() if pstart else None,
                "period_end": pend.isoformat() if pend else None,
                "shift": text(pick(it, mn, "shift"), f"{where}.shift", 20),
            }
            if kind == "count":
                for f in ("good_qty", "scrap_qty", "total_qty"):
                    row[f] = number(pick(it, mn, f), f"{where}.{mn.get(f, f)}")
            else:
                for f in ("availability", "performance", "quality", "oee"):
                    row[f] = ratio(pick(it, mn, f), s, f"{where}.{mn.get(f, f)}")
            key = (scope, row["period_start"], base["job_no"] if scope == "setup" else None)
            if key not in out:
                order.append(key)
                out[key] = dict(base, **{k: None for k in ("good_qty", "scrap_qty", "total_qty", "availability",
                                                           "performance", "quality", "oee")})
            for k, v in row.items():
                if v is not None or k not in out[key]:
                    out[key][k] = v
    rows = [out[k] for k in order]
    src = s["metrics"]["oee_source"]
    for r in rows:
        r["metric_id"] = f"{r['message_id']}:{r['scope']}:{r['period_start'] or r['job_no'] or '-'}"
        has_counts = any(r.get(f) is not None for f in ("good_qty", "scrap_qty", "total_qty"))
        r["count_mode"] = s["metrics"]["count_mode"] if has_counts else None
        parts = [r.get(f) for f in ("availability", "performance", "quality")]
        computed = round(parts[0] * parts[1] * parts[2], 6) if all(x is not None for x in parts) else None
        if src == "computed" or (src == "sender_else_computed" and r.get("oee") is None):
            r["oee"], r["oee_source"] = computed, ("computed" if computed is not None else None)
        else:
            r["oee_source"] = "sender" if r.get("oee") is not None else None
    return rows


def normalize(m, s, now):
    """(message row, metric rows) for one message, or raises Bad."""
    if not isinstance(m, dict):
        raise Bad("each message is a JSON object")
    names = s["field_names"]["message"]
    errors = []

    def attempt(fn):
        try:
            return fn()
        except Bad as e:
            errors.append(str(e))
            return None

    mid = pick(m, names, "message_id")
    if mid is None:
        if s["message_id"]["required"]:
            errors.append(f"{names['message_id']}: required (reuse it when you resend)")
        mid = derived_id(m)
    elif not (isinstance(mid, (str, int)) and not isinstance(mid, bool) and ID_RE.fullmatch(str(mid))):
        errors.append(f"{names['message_id']}: 1-128 letters, digits, _ . : -")
    mid = str(mid)

    et_raw = pick(m, names, "event_time")
    if et_raw is None:
        if s["time"]["missing_event_time"] == "use_received":
            event_time, time_source = now, "received"
        else:
            event_time, time_source = None, None
            errors.append(f"{names['event_time']}: required (when the status or count was read at the machine)")
    else:
        event_time, time_source = attempt(lambda: parse_time(et_raw, s, names["event_time"])), "sender"
        if event_time and event_time > now + dt.timedelta(minutes=s["time"]["max_future_minutes"]):
            errors.append(f"{names['event_time']}: in the future")

    wc_raw = attempt(lambda: text(pick(m, names, "workcenter"), names["workcenter"]))
    wc = None
    if not wc_raw:
        errors.append(f"{names['workcenter']}: required (the machine / work center)")
    else:
        wmap = {k.lower(): v for k, v in s["workcenters"]["map"].items()}
        wc = wmap.get(wc_raw.lower())
        if wc is None:
            if s["workcenters"]["unknown"] == "reject":
                errors.append(f"{names['workcenter']}: '{wc_raw}' is not in our work center list")
            wc = wc_raw

    st_raw = attempt(lambda: text(pick(m, names, "status"), names["status"], 120))
    rs = s["reasons"]
    reason_raw = attempt(lambda: text(pick(m, names, "reason"), names["reason"]))
    sep = rs["status_separator"]
    if st_raw and sep and sep in st_raw:
        st_raw, _, embedded = (x.strip() for x in st_raw.partition(sep))
        reason_raw = reason_raw or embedded or None
    st_raw = st_raw[:60] if st_raw else st_raw
    status = None
    if st_raw:
        smap = {k.lower(): v for k, v in s["statuses"]["map"].items()}
        status = smap.get(st_raw.lower()) or (st_raw.lower() if st_raw.lower() in CANONICAL_STATUSES else None)
        if status is None:
            if s["statuses"]["unknown"] == "reject":
                errors.append(f"{names['status']}: '{st_raw}' is not a status we know")
            status = "unknown"

    reason = None
    if reason_raw:
        rmap = {k.lower(): v for k, v in rs["map"].items()}
        reason = rmap.get(reason_raw.lower())
        if reason is None:
            if rs["unknown"] == "reject" and rmap:
                errors.append(f"{names['reason']}: '{reason_raw}' is not a reason code we know")
            reason = reason_raw
    elif status and status in rs["required_for"]:
        errors.append(f"{names['reason']}: required when the status is {status}")

    row = {
        "message_id": mid,
        "event_time": event_time.isoformat() if event_time else None,
        "time_source": time_source,
        "trigger": (attempt(lambda: text(pick(m, names, "trigger"), names["trigger"], 40)) or "unspecified").lower(),
        "workcenter": wc,
        "workcenter_raw": wc_raw,
        "status": status,
        "status_raw": st_raw,
        "reason": reason,
        "reason_code": reason_raw,
        "job_no": attempt(lambda: text(pick(m, names, "job_no"), names["job_no"], 50)),
        "part_no": attempt(lambda: text(pick(m, names, "part_no"), names["part_no"], 100)),
        "sender": attempt(lambda: text(pick(m, names, "sender"), names["sender"], 100)),
    }
    base = {"message_id": mid, "event_time": row["event_time"], "workcenter": wc,
            "job_no": row["job_no"], "part_no": row["part_no"]}
    metrics = attempt(lambda: metric_rows(m, s, names, base)) or []
    if not errors and not status and not metrics:
        errors.append(f"nothing to store: send {names['status']}, {names['counts']} or {names['oee']}")
    if errors:
        raise Bad("; ".join(errors))
    row["payload"] = json.dumps(m, separators=(",", ":"), ensure_ascii=False, default=str)[:20000]
    return row, metrics


def process(body, s, now, sender_default=None):
    """(message rows, metric rows, errors[]) for a whole request body. Raises Bad for the envelope."""
    msgs = unpack(body, s)
    if not msgs:
        raise Bad("no messages in the body")
    if len(msgs) > s["body"]["max_messages"]:
        raise Bad(f"at most {s['body']['max_messages']} messages per call")
    rows, metrics, errors, seen = [], [], [], set()
    for i, m in enumerate(msgs):
        try:
            r, ms = normalize(m, s, now)
            if r["message_id"] in seen:
                raise Bad("message id repeated in this batch")
        except Bad as e:
            mid = m.get(s["field_names"]["message"]["message_id"]) if isinstance(m, dict) else None
            errors.append({"index": i, "message_id": mid, "errors": str(e).split("; ")})
            continue
        seen.add(r["message_id"])
        r["sender"] = r["sender"] or sender_default
        rows.append(r)
        metrics.extend(ms)
    return rows, metrics, errors
