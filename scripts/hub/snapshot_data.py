#!/usr/bin/env python3
"""Snapshot live BigQuery data for the Plex Data Hub.

    python scripts/hub/snapshot_data.py      # writes docs/hub/data_snapshot.json
    python scripts/hub/build_hub.py          # then rebuild the page

Read-only. COST (since 2026-12-02): the hub is documentation, so a build should cost
next to nothing. A build used to scan 50-62 GiB (SELECT * ... LIMIT 25 and COUNT(*) on
every view in both datasets: LIMIT does not reduce bytes billed, each view ran in full).
Now:
  * views: columns from table metadata (free); not queried, not counted ("sampled": false);
  * raw_* tables: row count and last change from __TABLES__ (free), both datasets;
  * the newest probe_log / job_run_log / etl_dispatch_log rows (small tables);
  * scorecard figures (scripts/hub/figure_queries.py): PlexProd only, re-measured when the
    last snapshot's values are older than FIGURE_TTL (24 h), else carried over;
  * business-rule measures: re-run when older than MEASURE_TTL (7 days), else carried over.
Every query is capped at MAX_BYTES (2 GiB billed). --refresh forces figures and measures.
A same-day rebuild costs ~0; a full refresh ~20 GiB (figures ~6, measures ~14).

The page shows the snapshot's timestamp: it is a picture of the moment this ran.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from google.cloud import bigquery

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from figure_queries import FIGURES  # noqa: E402

PROJECT = "voxdatalake"
DATASETS = ("PlexProd", "PlexTest")
LOG_ROWS = 60
FIGURE_ENV = "PlexProd"            # scorecard figures are measured in Prod only
FIGURE_TTL = timedelta(hours=24)
MEASURE_TTL = timedelta(days=7)
MAX_BYTES = 2 * 1024 ** 3          # per query; a bigger scan fails instead of billing
REFRESH = "--refresh" in sys.argv
OUT = ROOT / "docs" / "hub" / "data_snapshot.json"


def cell(v):
    # JSON-safe and short: the page shows samples, not full payloads
    if v is None or isinstance(v, (bool, int)):
        return v
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, Decimal):
        return float(round(v, 4))
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    s = json.dumps(v, default=str) if isinstance(v, (dict, list)) else str(v)
    s = s.replace("�", "?")  # Plex already stores some names with lost characters
    return s if len(s) <= 160 else s[:157] + "..."


def rows(client, sql):
    res = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES)).result()
    cols = [f.name for f in res.schema]
    return cols, [[cell(r[c]) for c in cols] for r in res]


def view_info(client, ds, name):
    # metadata only (free): querying a view, even with LIMIT, runs and bills all of it
    try:
        t = client.get_table(f"{PROJECT}.{ds}.{name}")
        return name, {"rows": None, "columns": [f.name for f in t.schema], "sample": [], "sampled": False}
    except Exception as exc:  # a broken view is worth showing, not fatal
        return name, {"error": str(exc).splitlines()[0][:300]}


def log_rows(client, table, order, select="*"):
    try:
        cols, data = rows(client, f"SELECT {select} FROM `{table}` ORDER BY {order} DESC LIMIT {LOG_ROWS}")
        return {"columns": cols, "rows": data}
    except Exception as exc:
        return {"error": str(exc).splitlines()[0][:300]}


def figure_value(client, ds, fid, spec):
    if not spec.get("sql"):
        return fid, None
    try:
        cols, data = rows(client, spec["sql"].format(ds=ds))
        return fid, dict(zip(cols, data[0])) if data else {"error": "no row"}
    except Exception as exc:
        return fid, {"error": str(exc).splitlines()[0][:300]}


def previous():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def fresh(stamp, ttl):
    try:
        return not REFRESH and datetime.now(timezone.utc) - datetime.fromisoformat(stamp) < ttl
    except Exception:  # noqa: BLE001
        return False


def snapshot_dataset(client, pool, ds, prev):
    tables = list(client.list_tables(f"{PROJECT}.{ds}"))
    views = [t.table_id for t in tables if t.table_type == "VIEW"]
    meta = rows(client, f"SELECT table_id, row_count, last_modified_time FROM `{PROJECT}.{ds}.__TABLES__`")[1]
    raw = {t: {"rows": n, "modified": datetime.fromtimestamp(m / 1000, timezone.utc).isoformat(timespec="minutes")}
           for t, n, m in meta if t.startswith("raw_")}
    pf = (prev.get("envs") or {}).get(ds) or {}
    if ds != FIGURE_ENV:
        figures, figures_at = {}, None
    elif pf.get("figures") and fresh(pf.get("figures_at"), FIGURE_TTL):
        figures, figures_at = pf["figures"], pf["figures_at"]
        print(f"{ds}: scorecard figures carried over from {figures_at}")
    else:
        figures = dict(pool.map(lambda kv: figure_value(client, ds, *kv), FIGURES.items()))
        figures_at = datetime.now(timezone.utc).isoformat(timespec="minutes")
    return {
        "views": dict(pool.map(lambda v: view_info(client, ds, v), views)),
        "raw": raw,
        "probe_log": log_rows(client, f"{PROJECT}.{ds}.probe_log", "probed_at", "* EXCEPT (snapshot)"),
        "job_run_log": log_rows(client, f"{PROJECT}.{ds}.job_run_log", "logged_at"),
        "figures": figures,
        "figures_at": figures_at,
    }


def rule_measures(client, prev):
    """Re-run each business rule's measure (docs/hub/business_rules.json, read-only SQL returning
    one row with `value` and optionally `detail`) for the Business rules tab. A failing query is
    recorded, never fatal."""
    path = ROOT / "docs" / "hub" / "business_rules.json"
    if not path.exists():
        return {}
    rules = [r for r in json.loads(path.read_text(encoding="utf-8")).get("rules", []) if (r.get("measure") or {}).get("sql")]
    old = prev.get("rule_measures") or {}
    if old and fresh(prev.get("rule_measures_at"), MEASURE_TTL) and all(r["id"] in old for r in rules):
        print(f"rule measures carried over from {prev.get('rule_measures_at')}")
        return old
    mt = datetime.now(timezone.utc).astimezone(__import__("zoneinfo").ZoneInfo("America/Denver")).strftime("%Y-%m-%d %H:%M MT")

    def one(r):
        try:
            rows = list(client.query(r["measure"]["sql"], job_config=bigquery.QueryJobConfig(
                use_query_cache=True, maximum_bytes_billed=MAX_BYTES)).result(timeout=120))
            row = dict(rows[0].items()) if rows else {}
            return r["id"], {"value": row.get("value"), "detail": row.get("detail"), "as_of": mt}
        except Exception as e:  # noqa: BLE001
            return r["id"], {"error": ((str(e) or repr(e)).splitlines() or [type(e).__name__])[0][:300], "as_of": mt}

    with ThreadPoolExecutor(max_workers=8) as pool:
        out = dict(pool.map(one, rules))
    bad = [k for k, v in out.items() if "error" in v]
    print(f"rule measures: {len(out) - len(bad)} of {len(out)} ok; failed: {', '.join(bad) or '-'}")
    return json.loads(json.dumps(out, default=str))


def main():
    client = bigquery.Client(project=PROJECT)
    prev = previous()
    with ThreadPoolExecutor(max_workers=8) as pool:
        envs = {ds: snapshot_dataset(client, pool, ds, prev) for ds in DATASETS}
    measures = rule_measures(client, prev)
    measures_at = prev.get("rule_measures_at") if measures is prev.get("rule_measures") else \
        datetime.now(timezone.utc).isoformat(timespec="minutes")
    snap = {
        "taken_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "envs": envs,
        "dispatch_log": log_rows(client, f"{PROJECT}.PlexOps.etl_dispatch_log", "dispatched_at"),
        "figure_specs": {k: {x: v.get(x) for x in ("sql", "format", "pct_scale", "view", "note")} for k, v in FIGURES.items()},
        "rule_measures": measures,
        "rule_measures_at": measures_at,
    }
    OUT.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    for ds, e in envs.items():
        bad = [v for v, i in e["views"].items() if "error" in i]
        print(f"{ds}: {len(e['views'])} views (metadata only), {len(e['raw'])} raw tables; view errors: {', '.join(bad) or '-'}")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
