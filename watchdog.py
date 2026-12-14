#!/usr/bin/env python3
"""Watchdog: every 30 minutes, check that every part of the ETL actually ran.

    python watchdog.py              # check, log to PlexOps.watchdog_log, email new problems
    python watchdog.py --dry-run    # check and print only

Cloud Run job `plex-etl-watchdog` (ETL image), Cloud Scheduler every 30 min. Added
2026-11-10 after an audit found failures nobody was told about: the weekly backup
had never worked, the manual-data push had stopped, and Plex ODBC served frozen data
while every run reported success. Runbook: docs/OPERATIONS.md, "Watchdog and screen
reconciliation".

Each check returns problems; each problem is logged in PlexOps.watchdog_log and
emailed at most once per 24 h per check (one email lists every new problem). The
watchdog needs no Plex connection. It prints `watchdog heartbeat ok=<n> fail=<m>`
on every pass; a Cloud Monitoring alert (Terraform) emails through Google, not
SendGrid, when that line stops, so a dead watchdog or a dead SendGrid is caught too.
A check that errors is itself a problem ("check broken"), never a silent pass.
"""
import argparse
import datetime as dt
import os
import re
import sys
import traceback
import uuid
from zoneinfo import ZoneInfo

from google.cloud import bigquery

import plex_api_lag
import plex_api_releases

PROJECT = os.environ.get("GCP_PROJECT", "voxdatalake")
REGION = os.environ.get("GCP_REGION", "us-central1")
LOG_TABLE = f"{PROJECT}.PlexOps.watchdog_log"
DEN = ZoneInfo("America/Denver")
UTC = dt.timezone.utc
REPEAT_HOURS = 24

# Raw tables that legitimately stop changing (orphans).
# (No manual-data check: the live app, deploy/manual_data_app_v2, writes to BigQuery only
# when someone saves, so an old table is not a fault. Removed 2026-11-10, see D34.)
STALE_RAW_ALLOW = {"raw_materials_parts"}

# ODBC health (2026-11-11). That morning ODBC served data frozen at 11-10 16:10 MT until
# ~10:00 and refused 6 sessions, and nobody was mailed: the stale-data alert only looks
# 9-5 inside a run that connected, and the outage alert waits for 6 h of failures. These
# two checks measure from outside the ETL:
#   odbc_connect  - 3 of the last 4 Label Design runs (every 15 min, weekdays) could not
#                   connect ("ODBC connection failed").
#   odbc_vs_plex  - Plex's own REST API (connect.plex.com, read-only, ~1 s) has order
#                   changes our copy of ODBC lacked AT our last load, the oldest over
#                   ODBC_PLEX_LAG_MIN (6 h) old then (since 11-12: the 23:00 -> 04:00 gap
#                   between our loads no longer counts), two runs in a row before mailing.
#                   Plex quiet = 0. Measure: plex_api_lag.py. Docs: docs/ODBC_VS_SCREENS.md.
# 360 since 11-11 PM: ODBC refreshes about every 4 h, so up to ~5 h is normal; 6 h = a missed refresh.
ODBC_PLEX_LAG_MIN = int(os.environ.get("ODBC_PLEX_LAG_MIN", "360"))
# Schedulers that are paused on purpose. plex-label-design-sync-test since 11-12 (save money).
PAUSED_OK = {"monday-daily-sync", "plex-label-design-sync-test"}


def q(c, sql, **params):
    cfg = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ArrayQueryParameter(k, "STRING", list(v)) if isinstance(v, (list, tuple)) else
        bigquery.ScalarQueryParameter(k, "STRING" if isinstance(v, str) else "INT64", v)
        for k, v in params.items()])
    return list(c.query(sql, job_config=cfg).result())


def work_hours(now_mt, start=(5, 30), end=(17, 45)):
    t = (now_mt.hour, now_mt.minute)
    return now_mt.weekday() < 5 and start <= t < end


# ── Checks: each (c, now_mt) -> list of problem strings ──────────────────────

def check_dispatch_missed(c, now_mt):
    rows = q(c, f"""
        WITH s AS (
          SELECT job_name, TIMESTAMP(DATETIME(d, PARSE_TIME('%H:%M', run_time)), 'America/Denver') slot
          FROM `{PROJECT}.PlexOps.etl_schedule`,
               UNNEST([CURRENT_DATE('America/Denver'), DATE_SUB(CURRENT_DATE('America/Denver'), INTERVAL 1 DAY)]) d
          WHERE enabled
            -- `days` (since 11-12): all | weekdays | weekends; DAYOFWEEK 1 = Sunday, 7 = Saturday
            AND (IFNULL(days, 'all') = 'all' OR (days = 'weekends') = (EXTRACT(DAYOFWEEK FROM d) IN (1, 7))))
        SELECT s.job_name, s.slot FROM s
        LEFT JOIN `{PROJECT}.PlexOps.etl_dispatch_log` l
          ON l.job_name = s.job_name AND l.scheduled_for = s.slot
        WHERE s.slot BETWEEN TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
                         AND TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 35 MINUTE)
          AND l.dispatch_id IS NULL
        ORDER BY s.slot""")
    if not rows:
        return []
    first = rows[0]
    return [f"{len(rows)} scheduled prod run(s) never dispatched in 24 h (first: {first.job_name} at "
            f"{first.slot.astimezone(DEN):%m-%d %H:%M} MT). The etl-dispatcher function or its scheduler is not working."]


def check_dispatch_stuck(c, now_mt):
    rows = q(c, f"""
        SELECT job_name, dispatched_at FROM `{PROJECT}.PlexOps.etl_dispatch_log`
        WHERE outcome IS NULL AND dispatched_at < TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 150 MINUTE)
          AND dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 DAY)""")
    return [f"{len(rows)} dispatched run(s) still open after 150 min (e.g. {rows[0].job_name}); the dispatcher "
            f"should have closed them as lost at 120 min, so it is not ticking."] if rows else []


def check_label_design_running(c, now_mt):
    if not work_hours(now_mt):
        return []
    r = q(c, f"""
        SELECT MAX(logged_at) t FROM `{PROJECT}.PlexProd.job_run_log`
        WHERE report_name = 'label_design' AND job_name NOT LIKE '%test%'""")[0]
    if r.t is None or r.t < dt.datetime.now(UTC) - dt.timedelta(minutes=40):
        return [f"Label Design has not finished a run since {r.t.astimezone(DEN):%m-%d %H:%M} MT "
                f"(it runs every 15 min, Mon-Fri 5 AM-5:45 PM). Runs killed by the timeout leave no log row."
                if r.t else "Label Design has never logged a run."]
    return []


# BigQuery cost (2026-12-02): label_design_report is a large view, and reading it every 30 min
# billed ~36 GiB a week. Its lines can only appear when one of its inputs changes: a raw_* or
# live_* table in PlexProd (ETL extractions, screen reads) or the push log. So when the last pass
# found 0 lines and none of those tables changed since, the count is still 0 (screen lines only
# drop out with time) and the query is skipped. Pending lines are always re-checked.
LD_FINGERPRINT_SQL = f"""
    SELECT CAST(MAX(last_modified_time) AS STRING) fp FROM `{PROJECT}.PlexProd.__TABLES__`
    WHERE STARTS_WITH(table_id, 'raw_') OR STARTS_WITH(table_id, 'live_') OR table_id = 'label_design_push_log'"""


def ld_unchanged(last_detail, fp):
    """True when the previous pass logged 0 pending lines at this same input fingerprint."""
    return bool(fp) and (last_detail or "") == f"info: 0 lines, inputs at {fp}"


def check_label_design_pending(c, now_mt, prev):
    """Lines in label_design_report not on Monday, in two watchdog passes running."""
    if not work_hours(now_mt):
        return []
    fp = q(c, LD_FINGERPRINT_SQL)[0].fp
    if ld_unchanged((prev.get("_details") or {}).get("label_design_pending"), fp):
        return [f"info: 0 lines, inputs at {fp}"]
    n = q(c, f"""
        SELECT COUNT(*) n FROM (
          SELECT SUBSTR(TO_HEX(SHA256(v.dedupe_key)), 1, 12) lcr FROM `{PROJECT}.PlexProd.label_design_report` v) cand
        LEFT JOIN (SELECT DISTINCT a.lcr FROM `{PROJECT}.PlexProd.label_design_push_log` a
                   WHERE a.outcome IN ('created', 'partial')) seen ON seen.lcr = cand.lcr
        WHERE seen.lcr IS NULL""")[0].n
    if n and prev.get("label_design_pending"):
        return [f"{n} Label Design line(s) have been in the report but not on the Monday board for 30+ min."]
    return [f"pending:{n}"] if n else [f"info: 0 lines, inputs at {fp}"]


def check_screens_job(c, now_mt):
    r = q(c, f"SELECT MAX(run_started_at) t FROM `{PROJECT}.PlexOps.screen_recon`")[0]
    gap = 540 if weekend_window(now_mt) else 300   # weekends: 05:20, 13:20, 21:20 only (11-12)
    if r.t is None or r.t < dt.datetime.now(UTC) - dt.timedelta(minutes=gap):
        return [f"The Plex screens job (every 4 h) (plex-live-screens) has not recorded a run since "
                f"{r.t.astimezone(DEN):%m-%d %H:%M} MT. Without it nothing compares ODBC with the screens."
                if r.t else "The Plex screens job has never recorded a run."]
    bad = q(c, f"""
        SELECT screen, COUNTIF(NOT fetch_ok) failed, COUNT(*) n FROM (
          SELECT screen, fetch_ok, ROW_NUMBER() OVER (PARTITION BY screen ORDER BY run_started_at DESC) rn
          FROM `{PROJECT}.PlexOps.screen_recon`
          WHERE run_started_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY))
        WHERE rn <= 2 GROUP BY screen HAVING failed = n AND n >= 2""")
    return [f"Plex screen '{b.screen}' failed in its last {b.n} runs." for b in bad]


def connect_failures(rows):
    """rows: the last Label Design runs, newest first, each (status, detail, started_at).
    Returns (failed, looked_at, first_failed_at, error) for the newest 4."""
    last = rows[:4]
    bad = [r for r in last if r[0] == "failed" and (r[1] or "").startswith("ODBC connection failed")]
    first = min((r[2] for r in bad), default=None)
    return len(bad), len(last), first, (bad[0][1] if bad else "")


def check_odbc_connect(c, now_mt):
    if not work_hours(now_mt):
        return []
    rows = [(r.status, r.detail, r.started_at) for r in q(c, f"""
        SELECT status, detail, started_at FROM `{PROJECT}.PlexProd.job_run_log`
        WHERE report_name = 'label_design' AND job_name NOT LIKE '%test%'
          AND started_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 MINUTE)
        ORDER BY started_at DESC LIMIT 4""")]
    n, of, first, err = connect_failures(rows)
    if of >= 4 and n >= 3:
        return [f"Plex ODBC refused {n} of the last {of} Label Design runs (since "
                f"{first.astimezone(DEN):%H:%M} MT): {err[:160]}. The ETL cannot read Plex; Label Design "
                f"still gets new lines from the Plex screens. If it lasts, tell Plex support (OPEN_ITEMS D33)."]
    return []


# The measure itself lives in plex_api_lag.py (shared with main.py and the screens job).
odbc_plex_lag = plex_api_lag.odbc_plex_lag


def previous_failed(c, check_id):
    """Did the previous watchdog run fail this check? (2 in a row before mailing.)"""
    r = q(c, f"""SELECT ok, detail FROM `{PROJECT}.PlexOps.watchdog_log` WHERE check_id = '{check_id}'
                 AND checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 75 MINUTE)
                 ORDER BY checked_at DESC LIMIT 1""")
    return bool(r) and (not r[0].ok or (r[0].detail or "").startswith("pending:"))


API_UNREADABLE = "REST API could not be read"   # marker in the log detail, counted below


def api_unreadable_message(e):
    """(message, runs in a row before mailing) for a Plex API failure."""
    kind = getattr(e, "kind", "answer")
    what = f"{type(e).__name__}: {str(e)[:150]}" if kind == "answer" else str(e)[:150]
    if kind == "auth":
        return (f"Plex's {API_UNREADABLE} ({what}): Plex refused our key. Check the "
                f"plex-api-consumer-key/secret secrets (docs/PLEX_CREDENTIALS.md). The ODBC-vs-Plex "
                f"check is blind until then; ODBC itself may be fine.", 2)
    if kind in ("server", "network"):
        side = "Plex's server" if kind == "server" else "the network to connect.plex.com"
        return (f"Plex's {API_UNREADABLE} for 3 watchdog runs in a row ({what}). The error is on "
                f"{side}, not our keys; the ODBC-vs-Plex check is blind meanwhile, ODBC itself may be "
                f"fine. If it lasts, check status.plex.com or ask Plex support.", 3)
    return (f"Plex's {API_UNREADABLE} ({what}): its answer was not a full order list. The "
            f"ODBC-vs-Plex check is blind; ODBC itself may be fine.", 2)


def previous_api_failures(c, n):
    """How many of the last n odbc_vs_plex runs (30 min apart) failed to read Plex's API, in a row."""
    if n <= 0:
        return 0
    rows = q(c, f"""SELECT detail FROM `{PROJECT}.PlexOps.watchdog_log` WHERE check_id = 'odbc_vs_plex'
                    AND checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {45 * n} MINUTE)
                    ORDER BY checked_at DESC LIMIT {n}""")
    k = 0
    for r in rows:
        if API_UNREADABLE not in (r.detail or ""):
            break
        k += 1
    return k


def check_odbc_vs_plex(c, now_mt):
    """Plex changes our last load lacked, measured AT that load (since 11-12): the hours between
    our own loads (23:00 -> 04:00) never count, and a quiet Plex gives 0. Mails only when two
    runs in a row are over the line; the first is logged as pending."""
    # "as of" = the last time we asked ODBC: a load, or a Label Design probe that found nothing
    # new ("skipped": ODBC had nothing newer than our copy). Without the skipped runs a frozen
    # ODBC (11-10: every probe skipped) would never look behind.
    # The Label Design row of PlexOps.data_freshness, computed from its two sources directly
    # (2026-12-02): the view references ~15 tables and BigQuery bills 10 MiB minimum per table, so
    # every read cost ~150 MiB (45 GiB a week from this check). Same formulas as the view:
    # raw_Sales_v_PO's newest Update_Date (Plex wall clock, Mountain, capped at now + 10 min) and
    # the table's last rewrite from __TABLES__.
    r = q(c, f"""WITH o AS (SELECT MAX(SAFE_CAST(CAST(t.Update_Date AS STRING) AS INT64)) ns
                            FROM `{PROJECT}.PlexProd.raw_Sales_v_PO` t),
                      ld AS (SELECT TIMESTAMP_MILLIS(last_modified_time) loaded_at
                             FROM `{PROJECT}.PlexProd.__TABLES__` WHERE table_id = 'raw_Sales_v_PO')
                 SELECT IF(o.ns > 0, LEAST(TIMESTAMP(DATETIME(TIMESTAMP_MICROS(DIV(o.ns, 1000))), 'America/Denver'),
                                           TIMESTAMP_ADD(CURRENT_TIMESTAMP(), INTERVAL 10 MINUTE)), NULL) t,
                        GREATEST(ld.loaded_at, IFNULL(j.asked, ld.loaded_at)) l
                 FROM o CROSS JOIN ld
                 LEFT JOIN (SELECT MAX(started_at) asked FROM `{PROJECT}.PlexProd.job_run_log`
                            WHERE report_name = 'label_design' AND job_name NOT LIKE '%test%'
                              AND status IN ('success', 'skipped')
                              AND NOT STARTS_WITH(IFNULL(detail, ''), 'Held')   -- breaker-held: ODBC not read
                              AND started_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 DAY)) j ON TRUE""")
    odbc_newest, loaded = (r[0].t, r[0].l) if r else (None, None)
    try:
        changes = plex_api_lag.plex_order_changes()
    except Exception as e:
        # The API being down is not an ODBC problem, but it blinds this check (review 11-12).
        # Since 12-11: each fetch already retries 3 times; a Plex-side error (5xx, timeout) mails
        # only on the 3rd watchdog run in a row (12-11: a single hour of 500s mailed), a key
        # problem (401/403) on the 2nd, since it never fixes itself.
        msg, needed = api_unreadable_message(e)
        print(f"  odbc_vs_plex: {msg}")
        seen = previous_api_failures(c, needed - 1)
        if seen >= needed - 1:
            return [msg]
        return [f"pending: {msg} (run {seen + 1} of {needed} before mailing)"]
    lag, n, oldest = odbc_plex_lag(changes, odbc_newest, loaded)
    if lag is None or lag <= ODBC_PLEX_LAG_MIN:
        return []
    # Mail only in working hours (weekdays 06:00-18:00 MT, review 11-12): overnight, ODBC's refresh
    # times are known from one night only, and nobody acts before morning. A freeze that lasts into
    # the morning is caught from 06:00, when the Label Design probes start reading ODBC again.
    if not (now_mt.weekday() < 5 and 6 <= now_mt.hour < 18):
        return [f"pending: outside working hours, {lag / 60:.1f} h at {loaded.astimezone(DEN):%m-%d %H:%M} MT"]
    msg = (f"Our Plex order data was {lag / 60:.1f} h behind Plex when we last read ODBC "
           f"({loaded.astimezone(DEN):%m-%d %H:%M} MT): Plex's API shows {n} order change(s) since "
           f"{oldest.astimezone(DEN):%m-%d %H:%M} MT that ODBC did not have (its newest is "
           f"{odbc_newest.astimezone(DEN):%m-%d %H:%M} MT). Every report built on ODBC is that far behind; "
           f"Label Design takes new lines from the screens. If ODBC also connects fine, it is serving "
           f"frozen data: tell Plex support (OPEN_ITEMS D33).")
    return [msg] if previous_failed(c, "odbc_vs_plex") else [f"pending: {msg}"]


# Label Design coverage (2026-11-20): Plex's REST API is the third source. A Label Design line
# (release "Label Design" on a "Pending Fulfillment" order) that Plex has had for over
# COVERAGE_MIN minutes and that is in neither our ODBC copy nor the last releases screen read is
# a line Monday does not have. 75 min in weekday working hours (screens hourly + slack), 5 h
# otherwise (screens every 4 h). Two runs in a row before mailing. An unreadable API is
# reported by odbc_vs_plex, not here. plex_api_releases.py, docs/PLEX_API_THIRD_SOURCE.md.
COVERAGE_MIN, COVERAGE_OFF_HOURS_MIN = 75, 300


def check_label_design_coverage(c, now_mt):
    try:
        res = plex_api_releases.fetch(c)
    except Exception as e:
        print(f"  label_design_coverage: API not read ({type(e).__name__}: {str(e)[:150]})")
        return []
    lines = res["lines"]
    line_min = COVERAGE_MIN if (now_mt.weekday() < 5 and 6 <= now_mt.hour < 18) else COVERAGE_OFF_HOURS_MIN
    now = now_mt.astimezone(UTC)
    late = [x for x in plex_api_releases.missing(lines) if (now - x["changed_at"]).total_seconds() / 60 > line_min]
    print(f"  label_design_coverage: {len(lines)} Label Design lines in Plex, {sum(x['in_odbc'] for x in lines)} in "
          f"ODBC, {sum(x['in_screen'] for x in lines)} on the screen, {len(plex_api_releases.missing(lines))} in neither")
    if not late:
        return []
    msg = (f"{len(late)} Label Design line(s) Plex has had for over {line_min} min are in neither ODBC nor the "
           f"releases screen, so Monday does not have them: {plex_api_releases.describe(late, now)}. Check the "
           f"screens job (plex-live-screens) and ODBC; the runbook is docs/PLEX_API_THIRD_SOURCE.md.")
    return [msg] if previous_failed(c, "label_design_coverage") else [f"pending: {msg}"]


def weekend_window(now_mt):
    """Saturday, Sunday or Monday before 06:00 MT: only two probes a day run (since 11-12), so
    raw tables can rest from Friday's 04:xx full run to Monday's."""
    return now_mt.weekday() >= 5 or (now_mt.weekday() == 0 and now_mt.hour < 6)


# Raw tables only the Label Design pipeline extracts (2026-12-14). It runs no full extraction: every
# 15 min on weekdays its probe compares the Label Design queue with the last clean run and extracts
# only on a change, so on a quiet stretch these tables rest for days (alerts 11-26/27 and 12-14, both
# false). A clean probe ('skipped' or 'applied') inside the window means they still match the queue.
# The image has no reports/*.yaml; tests/test_watchdog_raw_freshness.py keeps this set in step.
LABEL_DESIGN_ONLY_RAW = {
    "raw_Part_v_Attribute", "raw_Part_v_Customer_Part", "raw_Part_v_Part_Attribute",
    "raw_Part_v_Priority", "raw_Sales_v_PO_Line_Note", "raw_Sales_v_Release_Status",
}


def stale_after_probe(rows, newest_probe, now_mt, hours):
    """Drop Label Design-only tables when its newest clean probe is inside the window. Pure."""
    cutoff = now_mt.astimezone(UTC) - dt.timedelta(hours=hours)
    if newest_probe is not None and newest_probe >= cutoff:
        return [r for r in rows if r.table_id not in LABEL_DESIGN_ONLY_RAW]
    return rows


def check_raw_freshness(c, now_mt):
    # 84 h: Friday 04:xx full -> Monday 04:xx full is 72 h, and since 11-12 probe runs keep
    # unchanged tables, so only full runs touch them (review: leave room for a slow Monday run).
    hours = 84 if weekend_window(now_mt) else 30
    rows = q(c, f"""
        SELECT table_id, TIMESTAMP_MILLIS(last_modified_time) m, row_count
        FROM `{PROJECT}.PlexProd.__TABLES__`
        WHERE STARTS_WITH(table_id, 'raw_') AND row_count > 0
          AND TIMESTAMP_MILLIS(last_modified_time) < TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {hours} HOUR)""")
    rows = [r for r in rows if r.table_id not in STALE_RAW_ALLOW]
    if any(r.table_id in LABEL_DESIGN_ONLY_RAW for r in rows):
        newest = q(c, f"""
            SELECT MAX(probed_at) t FROM `{PROJECT}.PlexProd.probe_log`
            WHERE report_name = 'label_design' AND outcome IN ('skipped', 'applied')""")
        rows = stale_after_probe(rows, newest[0].t if newest else None, now_mt, hours)
    if not rows:
        return []
    names = ", ".join(r.table_id for r in rows[:8]) + (" ..." if len(rows) > 8 else "")
    return [f"{len(rows)} raw table(s) not refreshed in {hours} h although they hold rows: {names}. "
            f"Plex returned 0 rows (the ETL keeps yesterday's) or the extraction stopped."]


def check_msl_daily(c, now_mt):
    if (now_mt.hour, now_mt.minute) < (7, 30):
        return []
    r = q(c, f"""
        SELECT COUNTIF(snapshot_date = CURRENT_DATE('America/Denver')) n
        FROM `{PROJECT}.PlexProd.msl_demand_daily`
        WHERE snapshot_date >= DATE_SUB(CURRENT_DATE('America/Denver'), INTERVAL 2 DAY)""")[0]
    return [] if r.n else ["PlexProd.msl_demand_daily has no row for today (scheduled query msl_demand_daily, 6 AM MT)."]


def check_usage_monthly(c, now_mt):
    """From the 2nd of each month, last month must be in part_usage_monthly (the
    scheduled query part_usage_monthly runs on the 1st, 13:30 UTC)."""
    if now_mt.day < 2:
        return []
    last_month = (now_mt.date().replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    n = q(c, f"SELECT COUNT(*) n FROM `{PROJECT}.PlexProd.part_usage_monthly` WHERE usage_month = DATE(@m)",
          m=last_month.isoformat())[0].n
    return [] if n else [f"Monthly part usage for {last_month:%Y-%m} was not recorded (scheduled query "
                         f"part_usage_monthly failed, or the month had no production records)."]


BACKUP_SQL_PATHS = [os.path.join(os.path.dirname(os.path.abspath(__file__)), p)
                    for p in ("backup_snapshots.sql", os.path.join("terraform", "backup_snapshots.sql"))]


def _backup_block(sql_text, name):
    start = sql_text.index(f"DECLARE {name} ")
    return sql_text[start:sql_text.index("];", start)]


def backup_list(sql_text):
    """The 'Dataset.table' names in backup_snapshots.sql's `required` array (since 2026-12-03 the
    other tables are found by the query itself; these must exist and be in every set)."""
    return re.findall(r"'([A-Za-z_]\w*\.\w+)'", _backup_block(sql_text, "required"))


def backup_datasets(sql_text):
    """The datasets backup_snapshots.sql searches for tables."""
    return re.findall(r"'([A-Za-z_]\w*)'", _backup_block(sql_text, "datasets"))


def backup_skipped(table_name):
    """Tables the weekly backup leaves out on purpose: they rebuild themselves (same rule as the SQL)."""
    return table_name.startswith(("raw_", "live_")) or table_name in ("data_freshness_facts",)


def backup_list_gaps(listed, newest_ids):
    """Listed tables ('Dataset.table') with no snapshot ('Dataset__table_YYYYMMDD') in the newest set."""
    have = {re.sub(r"_\d{8}$", "", t) for t in newest_ids}
    return [t for t in listed if t.replace(".", "__", 1) not in have]


def check_freshness_facts(c, now_mt):
    """Safety net for PlexOps.data_freshness_facts (since 2026-12-02): CALL the refresh for
    PlexProd. The writers (main.py after a raw write, screen_recon after a live load) call it
    too, so this normally finds nothing changed and returns after a metadata check; it catches
    a writer whose call failed and a hand load. PlexTest is refreshed by its own runs only."""
    try:
        c.query(f"CALL `{PROJECT}.PlexOps.refresh_data_freshness`('PlexProd')").result()
    except Exception as e:
        return [f"PlexOps.refresh_data_freshness('PlexProd') failed, so data_freshness (the Data Source "
                f"label on 16 reports and the ODBC alerts) may be stale: {str(e).splitlines()[0][:200]}"]
    return []


def check_backups(c, now_mt):
    """A full weekly snapshot set (20+ tables with the same _YYYYMMDD stamp, live_* backups
    not counted) dated within the last 8 days. A hand run on another day counts too.
    Since 2026-12-01 also: every table listed in backup_snapshots.sql (copied into the image)
    that still exists must be in the newest full set. A renamed table used to stop the loop,
    and the tables after it went unbacked for two weeks while 30 of 32 passed the count."""
    rows = q(c, f"""
        SELECT REGEXP_EXTRACT(table_id, r'_(\\d{{8}})$') AS stamp, COUNT(*) AS n
        FROM `{PROJECT}.Backups.__TABLES__`
        WHERE REGEXP_CONTAINS(table_id, r'_\\d{{8}}$') AND NOT STARTS_WITH(table_id, 'PlexProd__live_')
        GROUP BY stamp ORDER BY stamp DESC""")
    since = (now_mt.date() - dt.timedelta(days=8)).strftime("%Y%m%d")
    full = [r for r in rows if r.stamp and r.stamp >= since and r.n >= 20]
    if not full:
        last = rows[0] if rows else None
        return [f"No full weekly backup in Backups in the last 8 days (newest set: "
                f"{(last.stamp + ' with ' + str(last.n) + ' tables') if last else 'none'}; expect ~32). "
                f"The scheduled query backup_snapshots_weekly failed."]
    path = next((p for p in BACKUP_SQL_PATHS if os.path.exists(p)), None)
    if not path:
        return ["backup_snapshots.sql is not in the watchdog image, so the weekly backup cannot be "
                "checked table by table (Dockerfile copies it next to watchdog.py)."]
    with open(path) as f:
        sql_text = f.read()
    listed, datasets = backup_list(sql_text), backup_datasets(sql_text)
    stamp = full[0].stamp
    ids = [r.table_id for r in q(c, f"""
        SELECT table_id FROM `{PROJECT}.Backups.__TABLES__`
        WHERE ENDS_WITH(table_id, CONCAT('_', @s))""", s=stamp)]
    # Every ordinary table that existed before the set was taken (since 2026-12-03 the query
    # finds them itself), plus the required ones even if they are gone (renamed or deleted).
    existing = {} if not datasets else {f"{r.ds}.{r.t}": r.created for r in q(c, f"""
        SELECT table_schema AS ds, table_name AS t, creation_time AS created
        FROM `{PROJECT}.region-us.INFORMATION_SCHEMA.TABLES`
        WHERE table_schema IN UNNEST(@ds) AND table_type = 'BASE TABLE'""", ds=datasets)
        if not backup_skipped(r.t)}
    set_day = dt.datetime.strptime(stamp, "%Y%m%d").replace(tzinfo=dt.timezone.utc)
    wanted = sorted({n for n, created in existing.items() if created and created < set_day} | set(listed))
    gaps = backup_list_gaps(wanted, ids)
    gone = [n for n in gaps if n in existing]
    vanished = [n for n in gaps if n not in existing]
    probs = []
    if gone:
        probs.append(f"The weekly backup {stamp} is missing {len(gone)} table(s) that exist: "
                     f"{', '.join(gone[:15])}{' ...' if len(gone) > 15 else ''}. The scheduled query "
                     f"backup_snapshots_weekly skipped them (its run log names why); fix "
                     f"terraform/backup_snapshots.sql and deploy.")
    if vanished:
        probs.append(f"Required backup table(s) no longer exist (renamed or deleted?): {', '.join(vanished)}. "
                     f"Update the `required` list in terraform/backup_snapshots.sql and deploy.")
    # The daily copy of every view / function definition (terraform/backup_definitions.sql).
    try:
        last = q(c, f"SELECT MAX(checked_at) t FROM `{PROJECT}.Backups.object_definitions_runs`")[0].t
    except Exception:
        last = None
    if last is None or last < dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=50):
        probs.append(f"The daily copy of view and function definitions has not run since "
                     f"{last:%Y-%m-%d %H:%M} UTC" if last else
                     "The daily copy of view and function definitions (Backups.object_definitions) has never run")
        probs[-1] += " (scheduled query backup_definitions_daily)."
    return probs


DR_PROJECT = os.environ.get("DR_PROJECT", "")


def check_dr_copy(c, now_mt):
    """The weekly off-project copy (since 2026-12-03, scripts/dr/): its run log in the DR project
    must show a run in the last 9 days with nothing failed. Skipped until DR_PROJECT is set."""
    if not DR_PROJECT:
        return []
    try:
        rows = q(c, f"""SELECT run_at, tables, failed, detail FROM `{DR_PROJECT}.dr_meta.dr_copy_runs`
                        ORDER BY run_at DESC LIMIT 1""")
    except Exception as e:
        return [f"Cannot read the DR copy log {DR_PROJECT}.dr_meta.dr_copy_runs: {str(e).splitlines()[0][:160]}. "
                f"Off-project copies are unverified (docs/DISASTER_RECOVERY.md)."]
    if not rows:
        return [f"The weekly DR copy into {DR_PROJECT} has never run (scheduled query dr_copy_weekly there)."]
    r = rows[0]
    if r.run_at < dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=9):
        return [f"The weekly DR copy into {DR_PROJECT} last ran {r.run_at:%Y-%m-%d}: off-project copies are "
                f"going stale (scheduled query dr_copy_weekly in {DR_PROJECT})."]
    if r.failed:
        return [f"The DR copy of {r.run_at:%Y-%m-%d} into {DR_PROJECT} missed {r.failed} of {r.tables} table(s): "
                f"{(r.detail or '')[:300]}"]
    return []


def check_test_cascade(c, now_mt):
    # The test cascade runs Monday-Friday evenings only (since 11-12), so Sunday and Monday
    # mornings have no "last night" to check.
    if now_mt.hour < 7 or now_mt.weekday() in (6, 0):
        return []
    since = dt.datetime.combine(now_mt.date() - dt.timedelta(days=1), dt.time(19, 0), DEN)
    rows = q(c, f"""
        SELECT COUNT(DISTINCT job_name) n FROM `{PROJECT}.PlexTest.job_run_log`
        WHERE job_name LIKE '%-test' AND logged_at >= TIMESTAMP(@s)""", s=since.isoformat())
    return [] if rows[0].n >= 12 else [f"Only {rows[0].n} test job(s) logged a run since 7 PM yesterday (expect 14)."]


def _run_api(path):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    cred, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    r = AuthorizedSession(cred).get(path, timeout=60)
    r.raise_for_status()
    return r.json()


def check_schedulers(c, now_mt):
    data = _run_api(f"https://cloudscheduler.googleapis.com/v1/projects/{PROJECT}/locations/{REGION}/jobs?pageSize=500")
    out = []
    for j in data.get("jobs", []):
        name = j["name"].rsplit("/", 1)[-1]
        if j.get("state") != "ENABLED" and name not in PAUSED_OK:
            out.append(f"Cloud Scheduler job {name} is {j.get('state')}.")
        st = j.get("status") or {}
        last = j.get("lastAttemptTime")
        if st.get("code") and last and dt.datetime.fromisoformat(last.replace("Z", "+00:00")) > \
                dt.datetime.now(UTC) - dt.timedelta(hours=2):
            out.append(f"Cloud Scheduler job {name}: last attempt failed (code {st['code']}).")
    return out


def check_image_drift(c, now_mt):
    data = _run_api(f"https://run.googleapis.com/v2/projects/{PROJECT}/locations/{REGION}/jobs?pageSize=200")
    shas = {}
    for j in data.get("jobs", []):
        name = j["name"].rsplit("/", 1)[-1]
        img = j["template"]["template"]["containers"][0]["image"]
        if "/plex-pipeline/" in img:
            shas.setdefault(img.rsplit(":", 1)[-1], []).append(name)
    if len(shas) <= 1:
        return []
    main_sha = max(shas, key=lambda s: len(shas[s]))
    odd = [f"{n} ({s})" for s, ns in shas.items() if s != main_sha for n in ns]
    return [f"Jobs on a different build than {main_sha}: {', '.join(odd[:8])}."]


PICKING_APPS = ("picking-app", "picking-app-prod")     # test app, production app (docs/PICKING_TRACKER.md "Two apps")
PICKING_DRIFT_DAYS = 2


def picking_apps_drift(apps: dict, now: dt.datetime) -> list[str]:
    """apps: service -> (build, updated_at). The two picking apps should run the same build: a feature tried on the test
    app reaches production within PICKING_DRIFT_DAYS (`PLEX_ENV_FOR_APP=both`). Pure, for tests."""
    if len(apps) < 2:
        return []
    (ta, (tb, tu)), (pa, (pb, pu)) = sorted(apps.items())
    if tb == pb:
        return []
    newest = max(tu, pu)
    if now - newest < dt.timedelta(days=PICKING_DRIFT_DAYS):
        return []
    return [f"The picking apps run different builds for {(now - newest).days} days: {ta} on {tb}, {pa} on {pb}. "
            f"Deploy both: PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh (or note why test is ahead)."]


def check_picking_apps(c, now_mt):
    apps = {}
    for name in PICKING_APPS:
        try:
            d = _run_api(f"https://run.googleapis.com/v2/projects/{PROJECT}/locations/{REGION}/services/{name}")
        except Exception as e:  # noqa: BLE001
            if "404" in str(e):
                continue          # not created yet
            raise
        img = d["template"]["containers"][0]["image"]
        apps[name] = (img.rsplit(":", 1)[-1], dt.datetime.fromisoformat(d["updateTime"].replace("Z", "+00:00")))
    return picking_apps_drift(apps, dt.datetime.now(dt.timezone.utc))


CHECKS = [
    ("freshness_facts", check_freshness_facts),   # first: later readers see current facts
    ("dispatch_missed", check_dispatch_missed),
    ("dispatch_stuck", check_dispatch_stuck),
    ("label_design_running", check_label_design_running),
    ("label_design_pending", None),  # needs the previous pass
    ("screens_job", check_screens_job),
    ("odbc_connect", check_odbc_connect),
    ("odbc_vs_plex", check_odbc_vs_plex),
    ("label_design_coverage", check_label_design_coverage),
    ("raw_freshness", check_raw_freshness),
    ("msl_daily", check_msl_daily),
    ("usage_monthly", check_usage_monthly),
    ("backups", check_backups),
    ("dr_copy", check_dr_copy),
    ("picking_apps", check_picking_apps),
    ("test_cascade", check_test_cascade),
    ("schedulers", check_schedulers),
    ("image_drift", check_image_drift),
]


def previous_state(c):
    rows = q(c, f"""
        SELECT check_id, ARRAY_AGG(STRUCT(ok, detail) ORDER BY checked_at DESC LIMIT 1)[OFFSET(0)] last
        FROM `{LOG_TABLE}` WHERE checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 80 MINUTE)
        GROUP BY check_id""")
    out = {r.check_id: (not r.last["ok"]) or (r.last["detail"] or "").startswith("pending:") for r in rows}
    out["_details"] = {r.check_id: r.last["detail"] for r in rows}   # e.g. label_design_pending's fingerprint
    return out


def alerted_recently(c):
    rows = q(c, f"""
        SELECT DISTINCT check_id FROM `{LOG_TABLE}`
        WHERE alerted AND checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {REPEAT_HOURS} HOUR)""")
    return {r.check_id for r in rows}


# ── Morning digest (2026-12-01, Jennilyn via Emilio) ─────────────────────────────
# Jennilyn gets ONE email a day instead of every ETL email: at the first watchdog pass at or after
# DIGEST_HOUR_MT (7 AM), a summary of every email our jobs sent since the previous digest (or 24 h),
# read from PlexOps.email_log (written by email_utils._send). Sent to DIGEST_TO_EMAILS; a sent
# digest is a `morning_digest` row in watchdog_log, so it goes once a day and a missed pass catches up.
DIGEST_TO = os.environ.get("DIGEST_TO_EMAILS", "")
DIGEST_HOUR = int(os.environ.get("DIGEST_HOUR_MT", "7"))
EMAIL_LOG = f"{PROJECT}.PlexOps.email_log"
_SUBJECT_TAIL = re.compile(r"\s+—\s+\d{4}-\d{2}-\d{2}$")


def short_subject(subject):
    s = re.sub(r"^\[Plex ETL\] - ", "", subject or "")
    return _SUBJECT_TAIL.sub("", s).replace("ACTION NEEDED: ", "")


def email_excerpt(body):
    """The few lines that say what happened: a report's ERRORS, an alert's first facts."""
    lines = (body or "").splitlines()
    if lines and lines[0].startswith("Status:"):
        i = next((k for k, l in enumerate(lines) if l.strip() == "ERRORS"), None)
        picked = []
        for l in ([] if i is None else lines[i + 1:]):
            if not l.strip() or len(picked) == 3:
                break
            picked.append(l.strip())
    else:
        picked = []
        for l in lines[4:]:
            if not l.strip() or l.startswith("What to do"):
                break
            picked.append(l.strip())
            if len(picked) == 3:
                break
    return " | ".join(picked)[:300]


def build_digest(emails, monday_refreshed, since, now):
    """emails: dicts with sent_at (aware), environment, kind, subject, needs_action, error, body_text."""
    fmt = lambda t: t.astimezone(DEN).strftime("%m-%d %H:%M")
    prod = [e for e in emails if e["environment"] != "test"]
    test = [e for e in emails if e["environment"] == "test"]
    act = [e for e in prod if e["needs_action"]]
    facts = [(f"{fmt(e['sent_at'])} {short_subject(e['subject'])}", email_excerpt(e["body_text"]) or "-")
             for e in act]
    groups = {}
    for e in prod:
        if not e["needs_action"]:
            k = short_subject(e["subject"])
            groups[k] = groups.get(k, 0) + 1
    for k in sorted(groups):
        facts.append((k, f"{groups[k]} email(s), nothing to do"))
    test_act = sum(1 for e in test if e["needs_action"])
    if test:
        facts.append(("Test environment", f"{len(test)} email(s), {test_act} flagged (test only, no business impact)"))
    failed = [e for e in emails if e.get("error")]
    if failed:
        facts.append(("Emails that failed to send", f"{len(failed)}: " + "; ".join(
            short_subject(e["subject"]) for e in failed[:3])))
    if monday_refreshed is not None:
        age_h = (now - monday_refreshed).total_seconds() / 3600
        facts.append(("Monday scorecards sync", f"last refreshed {fmt(monday_refreshed)} MT"
                      + (" (over 26 h ago: check it)" if age_h > 26 else "")))
    headline = (f"Morning Digest: {len(act)} to check" if act else "Morning Digest: all clear")
    summary = (f"Every email the Plex ETL, the screens job, the watchdog and the Label Design push sent from "
               f"{fmt(since)} to {fmt(now)} MT: {len(prod)} in production, {len(test)} in test. "
               + ("Items that needed action come first; Emilio and BizOps received each one as it happened."
                  if act else "Nothing needed action."))
    return {"headline": headline, "severity": "action" if act else "info", "summary": summary,
            "facts": facts, "steps": [], "source": "plex-etl-watchdog (morning digest)",
            "kind": "morning_digest"}


def digest_since(c, now_utc):
    rows = q(c, f"""
        SELECT MAX(checked_at) t FROM `{LOG_TABLE}`
        WHERE check_id = 'morning_digest' AND ok AND checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 3 DAY)""")
    last = rows[0].t if rows else None
    return last or (now_utc - dt.timedelta(hours=24)), last


def maybe_send_digest(c, now_mt, dry_run=False):
    """(check_id, ok, detail) to log, or None when no digest is due."""
    if not DIGEST_TO.strip() or now_mt.hour < DIGEST_HOUR:
        return None
    now_utc = now_mt.astimezone(UTC)
    since, last = digest_since(c, now_utc)
    if last is not None and last.astimezone(DEN).date() == now_mt.date():
        return None
    emails = [dict(r.items()) for r in q(c, f"""
        SELECT sent_at, environment, kind, subject, needs_action, error, body_text FROM `{EMAIL_LOG}`
        WHERE sent_at >= TIMESTAMP('{since.isoformat()}') AND kind != 'morning_digest' ORDER BY sent_at""")]
    try:
        m = q(c, "SELECT TIMESTAMP_MILLIS(MAX(last_modified_time)) t FROM `voxdatalake.VoxScorecardsLive.__TABLES__`")
        monday = m[0].t if m else None
    except Exception:
        monday = None
    d = build_digest(emails, monday, since, now_utc)
    detail = f"{d['headline']}; {len(emails)} email(s) since {since.astimezone(DEN):%m-%d %H:%M} MT"
    if dry_run:
        print("  digest (dry run, not sent):", detail)
        for a, b in d["facts"]:
            print(f"    {a}: {b}")
        return None
    from email_utils import send_ops_alert
    to = [e.strip() for e in DIGEST_TO.split(",") if e.strip()]
    ok = bool(send_ops_alert(d, to=to))
    return ("morning_digest", ok, detail if ok else "digest not sent (SendGrid off or config incomplete)")


def run(dry_run=False):
    c = bigquery.Client(project=PROJECT)
    now_mt = dt.datetime.now(DEN)
    run_id = uuid.uuid4().hex[:12]
    prev = {} if dry_run else previous_state(c)
    results = []
    for cid, fn in CHECKS:
        try:
            probs = check_label_design_pending(c, now_mt, prev) if cid == "label_design_pending" else fn(c, now_mt)
            # "pending:" = watch, not yet a problem; "info:" = a note kept in the log (never pending)
            info = [p for p in probs if p.startswith(("pending:", "info:"))]
            probs = [p for p in probs if not p.startswith(("pending:", "info:"))]
            results.append((cid, not probs, "; ".join(probs) or (info[0] if info else "")))
        except Exception as e:
            results.append((cid, False, f"check broken: {str(e).splitlines()[0][:300]}"))
    failing = [(cid, d) for cid, ok, d in results if not ok]
    for cid, ok, d in results:
        print(f"  {'ok  ' if ok else 'FAIL'} {cid}: {d}")
    if dry_run:
        try:
            maybe_send_digest(c, now_mt, dry_run=True)
        except Exception:
            print("digest dry run failed:\n" + traceback.format_exc())
        print(f"watchdog dry run ok={len(results) - len(failing)} fail={len(failing)}")
        return 0
    already = alerted_recently(c)
    new = [(cid, d) for cid, d in failing if cid not in already]
    sent = False
    if new:
        try:
            from email_utils import send_ops_alert
            sent = send_ops_alert({
                "headline": (f"Watchdog: {new[0][1][:90]}" if len(new) == 1
                             else f"Watchdog: {len(new)} problems in the Plex ETL"),
                "summary": ("The watchdog checks every 30 minutes that each part of the ETL ran and that its "
                            "data is current. These problems are new in the last 24 hours:"),
                "facts": [(cid, d) for cid, d in new] + [("Still failing (already mailed)", cid)
                                                         for cid, _ in failing if cid in already],
                "steps": ["Each line names what stopped; the runbook lists the usual cause and fix per check.",
                          "History: SELECT * FROM `voxdatalake.PlexOps.watchdog_log` WHERE NOT ok "
                          "ORDER BY checked_at DESC LIMIT 50"],
                "source": "plex-etl-watchdog", "kind": "watchdog_alert"})
        except Exception:
            print("watchdog email failed:\n" + traceback.format_exc())
    now = dt.datetime.now(UTC).isoformat()
    newset = {cid for cid, _ in new}
    rows = [{"run_id": run_id, "checked_at": now, "check_id": cid, "ok": ok, "detail": d[:2000],
             "alerted": bool(sent and cid in newset)} for cid, ok, d in results]
    try:
        dg = maybe_send_digest(c, now_mt)
    except Exception as e:
        print("morning digest failed:\n" + traceback.format_exc())
        dg = ("morning_digest", False, f"digest broken: {str(e).splitlines()[0][:300]}")
    if dg:
        rows.append({"run_id": run_id, "checked_at": now, "check_id": dg[0], "ok": dg[1],
                     "detail": dg[2][:2000], "alerted": dg[1]})
    errs = c.insert_rows_json(LOG_TABLE, rows)
    if errs:
        print(f"watchdog_log insert errors: {errs}")
    print(f"watchdog heartbeat ok={len(results) - len(failing)} fail={len(failing)} "
          f"new={len(new)} email={'sent' if sent else 'none'}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    try:
        sys.exit(run(args.dry_run))
    except Exception:
        print("watchdog FAILED:\n" + traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
