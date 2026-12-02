#!/usr/bin/env python3
"""BigQuery query cost audit (2026-12-02): who and what scans how many bytes.

Read-only. Two sources, both readable by claude-readonly (BigQuery's own job history,
INFORMATION_SCHEMA.JOBS_BY_PROJECT, is not: it needs bigquery.jobs.listAll):
  * Cloud Monitoring bigquery.googleapis.com/query/scanned_bytes_billed: daily totals.
  * Cloud Audit Logs (data_access, jobChange DONE): every billed query job with its
    principal and SQL, grouped here into the systems that run them.

    python scripts/bq_cost_audit.py [--days 7]

Prices: on-demand $6.25 per TiB after the first 1 TiB a month (per billing account).
Storage is read from Monitoring too (10 GiB free). Results feed scripts/hub/budget_tab.py
and docs/COST_ANALYSIS.md, "BigQuery queries"; update those by hand from this output.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import subprocess
import urllib.parse
import urllib.request

PROJECT = "voxdatalake"
G = 1024 ** 3
PRICE_PER_TIB = 6.25


def token() -> str:
    return subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True).stdout.strip()


def monitoring(metric: str, days: int, aligner: str, group: str | None = None) -> list:
    end = dt.datetime.now(dt.timezone.utc)
    q = {"filter": f'metric.type="bigquery.googleapis.com/{metric}"',
         "interval.startTime": (end - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "interval.endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "aggregation.alignmentPeriod": "86400s", "aggregation.perSeriesAligner": aligner,
         "aggregation.crossSeriesReducer": "REDUCE_SUM"}
    if group:
        q["aggregation.groupByFields"] = group
    url = f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token()}"})
    return json.load(urllib.request.urlopen(req)).get("timeSeries", [])


def val(p) -> float:
    v = p["value"]
    return float(v.get("int64Value") or v.get("doubleValue") or 0)


def category(who: str, q: str, ua: str, labels: dict) -> str:
    ql = q.lower()
    if "plex-etl-sa" in who:
        if "etl_dispatch_log" in ql or "etl_schedule" in ql:
            return "Dispatcher (every 5 min)"
        if any(k in ql for k in ("watchdog_log", "odbc_data_as_of", "data_freshness", "dedupe_key", "screen_recon",
                                 "api_trigger", "email_log", "plex_login_log")):
            return "Watchdog, screens and alerts"
        if "label_design_report" in ql or "label_design_push" in ql:
            return "Label Design push"
        if "create or replace view" in ql:
            return "ETL view creation"
        return "ETL bookkeeping and other"
    if "transfer" in who or "scheduled_query" in json.dumps(labels):
        return "Scheduled queries"
    if "datastudio" in ua.lower() or "looker" in json.dumps(labels).lower() or re.search(r"t0_qt_|clmn\d+_", q):
        return f"Looker Studio ({who.split('@')[0]})"
    return f"{who.split('@')[0]} (console, scripts, hub build)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args()
    daily = monitoring("query/scanned_bytes_billed", 60, "ALIGN_SUM")
    pts = sorted((p["interval"]["endTime"][:10], val(p) / G) for ts in daily for p in ts["points"])
    print("Daily GiB billed (60 days):", " ".join(f"{d[5:]}:{v:.0f}" for d, v in pts))
    last30 = sum(v for _, v in pts[-30:])
    print(f"Last 30 days: {last30:,.0f} GiB = {last30/1024:.2f} TiB, about ${max(0, last30/1024 - 1) * PRICE_PER_TIB:.2f}")
    stor = monitoring("storage/stored_bytes", 1, "ALIGN_MEAN", "resource.label.dataset_id")
    print("Storage GiB:", ", ".join(f"{ts['resource']['labels']['dataset_id']} {val(ts['points'][0]) / G:.2f}" for ts in stor))
    out = subprocess.run(
        ["gcloud", "logging", "read",
         'protoPayload.serviceName="bigquery.googleapis.com" AND protoPayload.metadata.jobChange.after="DONE" '
         'AND protoPayload.metadata.jobChange.job.jobStats.queryStats.totalBilledBytes>0',
         f"--project={PROJECT}", f"--freshness={a.days}d", "--limit=500000",
         "--format=json(protoPayload.authenticationInfo.principalEmail,"
         "protoPayload.metadata.jobChange.job.jobStats.queryStats.totalBilledBytes,"
         "protoPayload.metadata.jobChange.job.jobConfig.queryConfig.query,"
         "protoPayload.metadata.jobChange.job.jobConfig.labels,"
         "protoPayload.requestMetadata.callerSuppliedUserAgent)"],
        capture_output=True, text=True, check=True).stdout
    by, n, small, top = collections.Counter(), collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    for x in json.loads(out or "[]"):
        pp = x["protoPayload"]
        j = pp["metadata"]["jobChange"]["job"]
        b = int(j["jobStats"]["queryStats"]["totalBilledBytes"])
        q = (j["jobConfig"].get("queryConfig") or {}).get("query", "") or ""
        c = category(pp["authenticationInfo"].get("principalEmail", ""), q,
                     (pp.get("requestMetadata") or {}).get("callerSuppliedUserAgent", "") or "", j["jobConfig"].get("labels") or {})
        by[c] += b; n[c] += 1; small[c] += b <= 21 * 1024 ** 2
        top[c][re.sub(r"\s+", " ", q)[:100]] += b
    weeks = a.days / 7
    print(f"\nBy system, last {a.days} days (GiB a week; $ a month at the marginal ${PRICE_PER_TIB}/TiB):")
    for c, b in by.most_common():
        gw = b / G / weeks
        print(f"  {gw:7.1f} GiB/wk  ${gw * 4.35 / 1024 * PRICE_PER_TIB:5.2f}/mo  {n[c]:6d} jobs  "
              f"{100 * small[c] // n[c]:3d}% at the 10 MiB minimum  {c}")
        for qq, bb in top[c].most_common(3):
            print(f"        {bb / G / weeks:6.1f}  {qq}")


if __name__ == "__main__":
    main()
