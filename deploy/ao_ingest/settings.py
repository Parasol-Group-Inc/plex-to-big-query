"""Settings for the A&O ingest endpoint: defaults, validation and a versioned store.

Everything Conperio might ask us to change after the demo lives here, so a change is a new settings
version saved from /admin, not a code change and a redeploy. Secrets (the keys) are NOT settings: they
stay in Secret Manager (ao-ingest-keys, ao-ingest-admin-keys).

Store: BigQuery table PlexOps.ao_ingest_settings, one row per saved version (who, when, note, JSON),
so every change is kept and can be rolled back by saving an older version again. Locally (tests, demo
without GCP) a JSON-lines file stands in for the table.
"""
import copy
import datetime as dt
import ipaddress
import json
import os
import threading
import time
from zoneinfo import ZoneInfo

CANONICAL_STATUSES = ["running", "idle", "down", "setup", "off", "planned_stop", "unknown"]
MESSAGE_FIELDS = ["message_id", "event_time", "trigger", "workcenter", "status", "reason",
                  "job_no", "part_no", "counts", "oee", "sender"]
METRIC_FIELDS = ["scope", "period_start", "period_end", "shift", "good_qty", "scrap_qty", "total_qty",
                 "availability", "performance", "quality", "oee"]
SCOPES = ["hour", "shift", "day", "setup"]

# The defaults: what we propose to Conperio before the demo. Each one has a reason in docs/AO_INGEST.md.
DEFAULTS = {
    "accepting": True,                    # False: answer 503 "retry later" (A&O keeps its queue)
    "auth": {
        "mode": "api_key_header",         # api_key_header | bearer | basic | query_param
        "header_name": "X-Api-Key",       # for api_key_header
        "query_param": "key",             # for query_param
        "basic_user": "ao",               # for basic: user name; the key is the password
    },
    "ip_allowlist": [],                   # CIDRs, e.g. ["203.0.113.10/32"]; empty = any address
    "body": {
        "envelope": "auto",               # auto | batch | single
        "batch_field": "messages",        # {"messages": [...]} (auto also takes "events" or a bare list)
        "max_messages": 500,
        "partial_accept": False,          # False: one bad message refuses the batch (nothing stored)
    },
    "field_names": {                      # canonical name -> the name A&O sends
        "message": {f: f for f in MESSAGE_FIELDS},
        "metric": {f: f for f in METRIC_FIELDS},
    },
    "message_id": {"required": False},    # False: we derive one from the content when it is missing
    "time": {
        "require_offset": False,          # True: refuse 2026-12-16T15:26:50 without -07:00 / Z
        "naive_timezone": "America/Denver",  # how to read a time without an offset
        "accept_epoch": True,             # also accept Unix seconds or milliseconds
        "missing_event_time": "reject",   # reject | use_received
        "max_future_minutes": 10,
    },
    "statuses": {
        "map": {                          # A&O's word (case ignored) -> canonical status
            "running": "running", "run": "running", "production": "running", "producing": "running",
            "idle": "idle", "waiting": "idle", "starved": "idle", "blocked": "idle",
            "down": "down", "downtime": "down", "fault": "down", "alarm": "down", "stopped": "down",
            "setup": "setup", "changeover": "setup", "set up": "setup",
            "off": "off", "offline": "off", "no shift": "off", "unscheduled": "off",
            "planned": "planned_stop", "planned downtime": "planned_stop", "break": "planned_stop",
            "lunch": "planned_stop", "meeting": "planned_stop", "maintenance": "planned_stop",
        },
        "unknown": "keep",                # keep (store as "unknown", raw word kept) | reject
    },
    "workcenters": {
        "map": {},                        # A&O's machine name -> Plex work center name
        "unknown": "keep",                # keep | reject (only names in the map are accepted)
    },
    "reasons": {                          # Gerard question 1: downtime / stop reasons
        "map": {},                        # A&O's reason code or word (case ignored) -> our reason text
        "unknown": "keep",                # keep (store as sent) | reject (only codes in the map)
        "required_for": [],               # canonical statuses that must carry a reason, e.g. ["down"]
        "status_separator": "",           # e.g. " - ": "Down - Material" -> status Down, reason Material
    },
    "metrics": {
        "scopes": list(SCOPES),
        "percent_scale": "auto",          # auto (above 2 means percent) | fraction (0.85) | percent (85)
        "count_mode": "running_total",    # question 3: running_total (newest wins) | delta (summed)
        "oee_source": "sender",           # question 4: sender | computed (A x P x Q) | sender_else_computed
    },
    "expected_every_minutes": 15,         # a work center silent for longer shows as late on /admin
}

AUTH_MODES = {"api_key_header", "bearer", "basic", "query_param"}
ENVELOPES = {"auto", "batch", "single"}
COUNT_MODES = {"running_total", "delta"}
OEE_SOURCES = {"sender", "computed", "sender_else_computed"}


def _merge(base, over):
    """Deep merge: keys in `over` win; nested dicts merge; lists and scalars replace."""
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "map":
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def with_defaults(s):
    """A full settings dict: anything missing comes from DEFAULTS (so old versions stay valid)."""
    return _merge(DEFAULTS, s or {})


def validate(s):
    """List of problems with a full settings dict (empty = valid)."""
    p = []

    def need(cond, msg):
        if not cond:
            p.append(msg)

    need(isinstance(s.get("accepting"), bool), "accepting: true or false")
    a = s.get("auth", {})
    need(a.get("mode") in AUTH_MODES, f"auth.mode: one of {sorted(AUTH_MODES)}")
    need(isinstance(a.get("header_name"), str) and a["header_name"].strip()
         and all(c.isalnum() or c == "-" for c in a["header_name"]), "auth.header_name: letters, digits and -")
    need(isinstance(a.get("query_param"), str) and a["query_param"].strip(), "auth.query_param: required")
    need(isinstance(a.get("basic_user"), str) and a["basic_user"].strip(), "auth.basic_user: required")
    ips = s.get("ip_allowlist")
    if not isinstance(ips, list):
        p.append("ip_allowlist: a list of addresses or CIDRs")
    else:
        for c in ips:
            try:
                ipaddress.ip_network(str(c), strict=False)
            except ValueError:
                p.append(f"ip_allowlist: '{c}' is not an address or CIDR")
    b = s.get("body", {})
    need(b.get("envelope") in ENVELOPES, f"body.envelope: one of {sorted(ENVELOPES)}")
    need(isinstance(b.get("batch_field"), str) and b["batch_field"].strip(), "body.batch_field: required")
    need(isinstance(b.get("max_messages"), int) and 1 <= b["max_messages"] <= 5000, "body.max_messages: 1-5000")
    need(isinstance(b.get("partial_accept"), bool), "body.partial_accept: true or false")
    fn = s.get("field_names", {})
    for group, names in (("message", MESSAGE_FIELDS), ("metric", METRIC_FIELDS)):
        m = fn.get(group, {})
        if not isinstance(m, dict):
            p.append(f"field_names.{group}: an object")
            continue
        for k, v in m.items():
            need(k in names, f"field_names.{group}: '{k}' is not one of our fields")
            need(isinstance(v, str) and v.strip(), f"field_names.{group}.{k}: a name")
        sent = [v for v in m.values() if isinstance(v, str)]
        need(len(sent) == len(set(sent)), f"field_names.{group}: two of our fields map to the same name")
    need(isinstance(s.get("message_id", {}).get("required"), bool), "message_id.required: true or false")
    t = s.get("time", {})
    need(isinstance(t.get("require_offset"), bool), "time.require_offset: true or false")
    try:
        ZoneInfo(str(t.get("naive_timezone")))
    except Exception:  # noqa: BLE001 - any failure means an unusable zone name
        p.append("time.naive_timezone: an IANA zone such as America/Denver")
    need(isinstance(t.get("accept_epoch"), bool), "time.accept_epoch: true or false")
    need(t.get("missing_event_time") in {"reject", "use_received"}, "time.missing_event_time: reject or use_received")
    need(isinstance(t.get("max_future_minutes"), int) and 0 <= t["max_future_minutes"] <= 1440,
         "time.max_future_minutes: 0-1440")
    st = s.get("statuses", {})
    if not isinstance(st.get("map"), dict):
        p.append("statuses.map: an object")
    else:
        for k, v in st["map"].items():
            need(v in CANONICAL_STATUSES, f"statuses.map['{k}']: one of {CANONICAL_STATUSES}")
    need(st.get("unknown") in {"keep", "reject"}, "statuses.unknown: keep or reject")
    w = s.get("workcenters", {})
    need(isinstance(w.get("map"), dict) and all(isinstance(v, str) and v.strip() for v in w.get("map", {}).values()),
         "workcenters.map: an object of names")
    need(w.get("unknown") in {"keep", "reject"}, "workcenters.unknown: keep or reject")
    r = s.get("reasons", {})
    need(isinstance(r.get("map"), dict) and all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
                                                for k, v in r.get("map", {}).items()), "reasons.map: an object of names")
    need(r.get("unknown") in {"keep", "reject"}, "reasons.unknown: keep or reject")
    need(isinstance(r.get("required_for"), list) and set(r.get("required_for") or []) <= set(CANONICAL_STATUSES),
         f"reasons.required_for: some of {CANONICAL_STATUSES}")
    need(isinstance(r.get("status_separator"), str) and len(r.get("status_separator", "")) <= 5,
         "reasons.status_separator: up to 5 characters, or empty")
    m = s.get("metrics", {})
    need(isinstance(m.get("scopes"), list) and m["scopes"] and set(m["scopes"]) <= set(SCOPES),
         f"metrics.scopes: some of {SCOPES}")
    need(m.get("percent_scale") in {"auto", "fraction", "percent"}, "metrics.percent_scale: auto, fraction or percent")
    need(m.get("count_mode") in COUNT_MODES, f"metrics.count_mode: one of {sorted(COUNT_MODES)}")
    need(m.get("oee_source") in OEE_SOURCES, f"metrics.oee_source: one of {sorted(OEE_SOURCES)}")
    need(isinstance(s.get("expected_every_minutes"), int) and 1 <= s["expected_every_minutes"] <= 1440,
         "expected_every_minutes: 1-1440")
    extra = set(s) - set(DEFAULTS)
    need(not extra, f"unknown settings: {sorted(extra)}")
    return p


class Store:
    """Versioned settings. load() is cached for CACHE_SECONDS so every request does not hit BigQuery."""
    CACHE_SECONDS = 30

    def __init__(self, backend):
        self.backend = backend
        self._lock = threading.Lock()
        self._cached, self._at = None, 0.0

    def current(self):
        """(version, full settings). Version 0 means nothing saved yet: the defaults."""
        with self._lock:
            if self._cached and time.monotonic() - self._at < self.CACHE_SECONDS:
                return self._cached
        latest = self.backend.latest()
        val = (latest["version"], with_defaults(json.loads(latest["settings"]))) if latest else (0, with_defaults({}))
        with self._lock:
            self._cached, self._at = val, time.monotonic()
        return val

    def save(self, settings, saved_by, note):
        full = with_defaults(settings)
        problems = validate(full)
        if problems:
            return None, problems
        latest = self.backend.latest()
        version = (latest["version"] if latest else 0) + 1
        self.backend.append({
            "version": version,
            "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "saved_by": (saved_by or "")[:100] or None,
            "note": (note or "")[:500] or None,
            "settings": json.dumps(full, separators=(",", ":"), sort_keys=True),
        })
        with self._lock:
            self._cached = None
        return version, []

    def history(self, n=20):
        return self.backend.history(n)


class FileBackend:
    def __init__(self, path):
        self.path = path

    def _rows(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def latest(self):
        rows = self._rows()
        return max(rows, key=lambda r: r["version"]) if rows else None

    def append(self, row):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def history(self, n):
        return sorted(self._rows(), key=lambda r: -r["version"])[:n]


class BigQueryBackend:
    def __init__(self, client_fn, table):
        self.client_fn, self.table = client_fn, table

    def _q(self, sql, params=()):
        from google.cloud import bigquery
        cfg = bigquery.QueryJobConfig(query_parameters=list(params))
        return [dict(r) for r in self.client_fn().query(sql, job_config=cfg).result()]

    def latest(self):
        rows = self._q(f"SELECT version, settings FROM `{self.table}` ORDER BY version DESC LIMIT 1")
        return rows[0] if rows else None

    def append(self, row):
        # A DML insert, not streaming: the new version is readable at once by every instance.
        from google.cloud import bigquery
        self._q(f"INSERT INTO `{self.table}` (version, saved_at, saved_by, note, settings) "
                "VALUES (@v, TIMESTAMP(@at), @by, @note, @s)",
                [bigquery.ScalarQueryParameter("v", "INT64", row["version"]),
                 bigquery.ScalarQueryParameter("at", "STRING", row["saved_at"]),
                 bigquery.ScalarQueryParameter("by", "STRING", row["saved_by"]),
                 bigquery.ScalarQueryParameter("note", "STRING", row["note"]),
                 bigquery.ScalarQueryParameter("s", "STRING", row["settings"])])

    def history(self, n):
        rows = self._q(f"SELECT version, CAST(saved_at AS STRING) saved_at, saved_by, note, settings "
                       f"FROM `{self.table}` ORDER BY version DESC LIMIT {int(n)}")
        return rows
