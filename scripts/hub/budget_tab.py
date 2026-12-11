#!/usr/bin/env python3
"""The "Budget" tab of the Plex Data Hub (2026-11-12): what the project costs a month, before
and after the 11-12 cuts, and what the next cuts would bring.

The figures are an ESTIMATE (usage x list price, steady state 11-08 to 11-12): there is no
billing export. BigQuery queries are MEASURED since 12-02 (Cloud Monitoring bytes billed + the
BigQuery audit logs, scripts/bq_cost_audit.py); Logging ingestion is still not readable. Source and method: docs/COST_ANALYSIS.md. build_hub.py injects the tab like
reliability_tab.py and label_api_tab.py; update the numbers here and in that doc together.
"""
from __future__ import annotations

import html
import re
import sys

START, END = "<!--budget-tab-start-->", "<!--budget-tab-end-->"
NAV = '["platform", "Schedules & probe", ""]'
STATS = '  $("#q").disabled = '
KEY, LABEL = "budget", "Budget"

# (service, before 11-12, after 11-12, what changed)   $/month, midpoints
SERVICES = [
    ("Cloud Run jobs", 10.4, 6.9,
     "weekend probes only; test cascade Mon-Fri; test retries removed; Label Design test paused; "
     "screens 3x and watchdog hourly on weekends; probe runs re-extract only changed tables"),
    ("Cloud Build", 3.2, 0.1, "default machine, inside the 2,500 free minutes"),
    ("Cloud Scheduler", 3.0, 2.0, "33 jobs to 23 (12 retries removed, 2 weekend schedulers added; 3 free)"),
    ("Artifact Registry", 1.2, 1.2, "no change yet (cleanup policy is next)"),
    ("Secret Manager", 0.75, 0.8, "a few more reads: the alerts now ask Plex's API"),
    ("BigQuery queries", 7.1, 10.2,
     "MEASURED: 2.1 TiB/month before 11-12, 3.4-4.0 TiB in November (~$15-19). After the 12-02 cuts (re-measured 12-10): "
     "619 GiB a week, ~2.6 TiB/month, ~$10 (expected $4-8: Looker Studio rose). See the BigQuery section"),
    ("BigQuery storage", 0.0, 0.0, "4.7 GiB stored on 12-10 (10 GiB free); Backups 2.7, plex_mirror 1.1, PlexProd 0.4, PlexTest 0.4"),
    ("Cloud Functions, GCS, Logging", 0.0, 0.0, "within free tiers"),
]

DONE = [
    ("Cloud Build on the default machine (timeout 3600 s)", 3.1),
    ("12 nightly test retry schedulers removed", 1.75),
    ("Label Design test scheduler paused (run by hand)", 0.6),
    ("Test cascade Monday-Friday only", 0.6),
    ("Weekends: prod probes only at 04:xx and 23:xx", 0.5),
    ("Watchdog hourly on weekends", 0.4),
    ("Screens 3 times a day on weekends (was 6)", 0.35),
    ("Probe runs re-extract only changed tables (PR #149; measured $0.10-1.0, mostly less Plex load)", 0.5),
]

NEXT = [
    ("Screens job at 1 vCPU / 2 GiB (now 2 / 4)", "1.7", "1 Terraform line", "medium: watch timeouts"),
    ("Artifact Registry cleanup policy (keep ~10 images); delete the unused cloud-run-source-deploy repository", "1.1", "policy JSON", "low"),
    ("Watchdog hourly at night on weekdays too", "0.4", "cron", "low"),
]


def esc(s) -> str:
    return html.escape(str(s))


def table(head, rows, num_cols=()):
    h = "".join(f'<th{" class=num" if i in num_cols else ""}>{esc(x)}</th>' for i, x in enumerate(head))
    b = "".join("<tr>" + "".join(f'<td{" class=num" if i in num_cols else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>"
                for r in rows)
    return f'<div class="tbl-wrap"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


def money(v) -> str:
    return f"${v:,.2f}" if v else "$0"


def bar(v, top):
    w = 0 if not top else max(0.0, min(100.0, 100 * v / top))
    return f'<div class="hbar"><i style="width:{w:.0f}%"></i><span>{money(v)}</span></div>'


# BigQuery cuts shipped 2026-12-02, deployed 12-03 ~00:40-01:00 UTC (PRs #178, #179).
# (cut, GiB a week before, expected after, MEASURED after (7 days to 12-10 02:10 UTC), note)
BQ_DONE = [
    ("Hub build: views from metadata (not queried), figures daily in Prod, rule measures weekly, 2 GiB cap per query",
     174, 20, 13.5, "one build that week (12-09), 13.5 GiB; was 50-62 GiB a build"),
    ("Watchdog odbc_vs_plex: data_freshness's Label Design row from its 2 sources, not the ~15-table view", 45, 5, 8.4,
     "288 runs x 30 MiB: 3 tables at the 10 MiB minimum each"),
    ("Watchdog label_design_pending: skip the view while its inputs are unchanged and the last count was 0", 36, 10, 16.5,
     "skips only ~1 pass in 5 in work hours: raw_* / live_* tables change almost every 30 min (89 reads at 190 MiB)"),
    ("Dispatcher: one dispatch-log read per tick instead of three", 80, 40, 40.9,
     "3,897 queries, all at the 10 MiB minimum (was 7,940)"),
    ("data_freshness: inputs stored in data_freshness_facts, rebuilt only when a raw/live input changes; "
     "every read of the 16 wrapped reports (Looker tiles included) pays 20 MiB instead of 150 MiB", 320, 60, 44,
     "1,306 reads x ~20 MiB = ~26 GiB, plus 305 refresh calls = 18.6 GiB; the view itself scans 2 KB"),
]
BQ_KEPT = ("Looker Studio scorecard (327 GiB a week after the cuts, up from 243; ~$8.7 a month): kept as is on 12-02 "
           "(Emilio): executives rely on it. It ran 2,231 tile queries in the week to 12-10 (1,497 the week before), "
           "150-200 MiB each, because its VoxScorecardsLive views read many raw tables at the 10 MiB minimum each. "
           "Label Design push reads (32 GiB) and the screens job's hourly data_source check (13 GiB) are in the team's "
           "Label Design flow and were left alone.")

# BigQuery queries by system (scripts/bq_cost_audit.py --days 7).
# (system, GiB a week BEFORE (7 days to 12-02), GiB a week AFTER (7 days to 12-10), jobs after,
#  share of jobs at the 10 MiB minimum after %, biggest queries after)
# Hub builds run under the person's login, so after the cut they sit in "People" (Emilio 13.5 GiB of it).
# The after column leaves out 21 GiB of script child jobs the audit log counts twice (CALL + its MERGE).
BQ_WEEK = [
    ("Looker Studio dashboards (bizops@ credentials)", 243.4, 326.8, 2231, 9,
     "scorecard tiles on VoxScorecardsLive views (vw_sc_revenue_mtd_tile 49 GiB, vw_shipping_daily_snapshot 49 GiB)"),
    ("Hub builds (snapshot_data.py)", 173.5, 13.5, 131, 17, "one build that week; was 50-62 GiB per build"),
    ("Watchdog, screens and alerts", 124.9, 82.0, 2937, 82,
     "label_design_pending 16.5, coverage dedupe 12.6, data_freshness refresh 18.6, odbc_vs_plex 8.4 GiB"),
    ("Dispatcher (every 5 min, 24/7)", 80.3, 40.9, 3897, 100, "one dispatch-log read a tick, 10 MiB minimum each"),
    ("Jennilyn (console, plex_mirror)", 47.7, 63.7, 1086, 34, "plex_mirror lookups (her own work)"),
    ("Label Design push", 41.7, 32.1, 239, 25, "label_design_report read in full several times per push"),
    ("ETL bookkeeping and other", 31.7, 34.9, 3033, 87, "probe_log, job_run_log reads; each at the 10 MiB minimum"),
    ("Scheduled queries", 22.3, 28.2, 94, 1, "Jennilyn's vw_approaching_msl_with_held / vw_oos_report rebuilds"),
    ("Looker Studio (Jennilyn) and others", 7.2, 22.5, 469, 20, ""),
]
# Cloud Monitoring (bytes billed, no double count): 619 GiB in the 7 days to 12-10 = ~2.6 TiB a month, ~$10 a month
# after the free TiB. Weekdays ~113 GiB a day (was ~197 on the weekdays of 11-20 to 12-03); weekends ~28 (unchanged).
BQ_MEASURED = ("Measured 12-10 (7 days, all after the cuts): 619 GiB a week (Cloud Monitoring), about 2.6 TiB a month, "
               "about $10 a month after the free TiB. Expected $4-8. Before: 773 GiB in the 7 days to 12-02 (~$15), "
               "~1,000 GiB in a busy week of November (~$20). Weekdays fell from ~197 to ~113 GiB a day. "
               "The cuts saved ~390 GiB a week as designed; the total fell less because Looker Studio rose 84 GiB "
               "(1.5 times the tile queries) and label_design_pending skips less often than planned.")


def bq_block() -> str:
    tb = sum(r[1] for r in BQ_WEEK)
    ta = sum(r[2] for r in BQ_WEEK)
    rows = [(esc(n), f"{g:,.1f}", f"{a:,.1f}", f"${a * 4.35 / 1024 * 6.25:,.2f}", f"{j:,}", f"{m}%", esc(w))
            for n, g, a, j, m, w in BQ_WEEK]
    rows.append(("<b>Total</b>", f"<b>{tb:,.1f}</b>", f"<b>{ta:,.1f}</b>", f"<b>${ta * 4.35 / 1024 * 6.25:,.2f}</b>", "", "",
                 esc("before the 1 TiB free tier")))
    t = table(["System", "GiB a week before (to 12-02)", "GiB a week after (to 12-10)", "$ a month after (marginal)",
               "Jobs after", "At 10 MiB min", "Where it goes"], rows, num_cols=(1, 2, 3, 4, 5))
    exp = sum(b - a for _, b, a, _, _ in BQ_DONE)
    got = sum(b - m for _, b, _, m, _ in BQ_DONE)
    done = table(["Cut on 12-02", "GiB/week before", "Expected after", "Measured after", "Note"],
                 [(esc(n), f"{b}", f"~{a}", f"{m:g}" + (" (short)" if m > a * 1.3 else ""), esc(x))
                  for n, b, a, m, x in BQ_DONE] +
                 [("<b>Total saved</b>", "", f"<b>~{exp} GiB a week</b>",
                   f"<b>~{got:,.0f} GiB a week (~${got * 4.35 / 1024 * 6.25:.0f} a month)</b>", "")],
                 num_cols=(1, 2, 3))
    return f"""<div class="block"><h2>BigQuery queries: who scans what (re-measured 12-10)</h2>
<p class="lede">Daily bytes billed (Cloud Monitoring) grew from about 10 GiB a day before go-live to 100-400 GiB a day: 2.1 TiB in the
30 days to 11-11, 4.0 TiB a month in November. The first TiB each month is free; the rest costs $6.25 per TiB, so each GiB saved is worth
about $0.006. Storage (5 GiB) stays inside the free 10 GiB. Re-measure with <code>python scripts/bq_cost_audit.py --days 7</code>
(Monitoring and audit logs; BigQuery's own job history needs bigquery.jobs.listAll, which no account of ours has).</p>
<p class="lede"><b>{esc(BQ_MEASURED)}</b></p>{t}
<h3>Cut on 12-02: expected and measured</h3>{done}<p class="lede">{esc(BQ_KEPT)}</p></div>"""


def render_tab() -> str:
    before = sum(b for _, b, _, _ in SERVICES)
    after = sum(a for _, _, a, _ in SERVICES)
    done = sum(v for _, v in DONE)
    stats = [(f"${before:,.0f}", "a month before 11-12 (estimate; BigQuery queries measured)"),
             (f"${after:,.0f}", "a month now (range $24-31; BigQuery queries are the largest line)"),
             (f"${done:,.1f}", "a month cut on 11-12 (all shipped: PRs #147 and #149)"),
             ("$15-21", "a month if the next cuts are made"),
             ("~55%", "of Cloud Run time is container start-up")]
    stats_html = "".join(f'<div class="stat"><b>{esc(v)}</b><span>{esc(l)}</span></div>' for v, l in stats)
    top = max(b for _, b, _, _ in SERVICES)
    svc = table(["Service", "Before 11-12", "Now (projected)", "What changed"], [
        (esc(n), bar(b, top), bar(a, top), esc(w)) for n, b, a, w in SERVICES
    ] + [("<b>Total</b>", f"<b>{money(before)}</b>", f"<b>{money(after)}</b>", esc("midpoints; see the ranges above"))])
    done_t = table(["Cut on 11-12 (PR #147)", "About $/month"],
                   [(esc(n), f"{v:.2f}") for n, v in DONE] + [("<b>Total</b>", f"<b>{done:.2f}</b>")], num_cols=(1,))
    next_t = table(["Next cut (not done)", "About $/month", "Effort", "Risk"],
                   [tuple(esc(x) for x in r) for r in NEXT])
    runs = table(["Cloud Run job", "Wall seconds a month", "Note"], [
        (esc("Prod ETL (14 dispatcher jobs)"), "~218k", esc("about 80 s of start-up per run (boot, ODBC driver, connect, probe)")),
        (esc("Watchdog"), "~122k", esc("48 runs a weekday x 85 s; 24 a weekend day since 11-12")),
        (esc("Label Design"), "~117k", esc("52 runs a weekday x ~100 s; 91% skip (12-02). Measured ~$2/month in all: skipped runs still run the API trigger and feed the watchdog's ODBC checks, so gating them is not worth it")),
        (esc("Test cascade"), "~107k", esc("weekdays only since 11-12; retries removed")),
        (esc("Plex screens"), "~93k", esc("2 vCPU / 4 GiB, so 186k vCPU-s: the most expensive per second")),
        (esc("Label Design test"), "~27k", esc("paused since 11-12")),
        (esc("Label Design push"), "~18k", ""),
    ])
    return f"""{START}<section id="s-{KEY}" data-tab="{KEY}" hidden><div class="ref">
<div class="block"><h2>What the Plex ETL costs</h2>
<p class="lede">An <b>estimate</b> from usage x Google's list prices, steady state 11-08 to 11-12. There is no billing export, and BigQuery
job history and log volume are not readable with our accounts, so BigQuery queries (Looker Studio) are the one unknown. Turning on the
billing export to BigQuery is free and would make these exact. Method and evidence: <code>docs/COST_ANALYSIS.md</code>.</p>
<div class="stats" style="margin:0">{stats_html}</div></div>
<div class="block"><h2>Before and after, by service ($ a month)</h2>{svc}</div>
<div class="two"><div class="panel"><h3>Cut on 11-12</h3>{done_t}</div>
<div class="panel"><h3>Where Cloud Run time goes</h3>{runs}</div></div>
<div class="block"><h2>Next cuts, ranked</h2>{next_t}
<p class="lede">The 12-02 BigQuery cuts (hub, watchdog, dispatcher) are in the BigQuery section below. Gating Label Design before its container
starts was measured on 12-02 and dropped: all its skipped runs cost about $2 a month, and each still runs the Plex API trigger (new
lines reach Monday in 15-25 min) and gives the watchdog its ODBC checks.</p></div>
{bq_block()}
<div class="block"><h2>Getting actual costs instead of estimates</h2>
<p class="lede">Checked 11-12 (read-only): no billing data is readable. The Cloud Billing API is disabled on voxdatalake, there is
no billing export, and the billing account is not visible to our accounts. To turn this tab into actual figures, a billing admin can:</p>
<ol class="steps">
<li>Enable the APIs: <code>gcloud services enable cloudbilling.googleapis.com billingbudgets.googleapis.com --project=voxdatalake</code>.</li>
<li>Grant <code>roles/billing.viewer</code> on the billing account to <code>claude-readonly@voxdatalake.iam.gserviceaccount.com</code> and share the billing account id (budgets and account totals).</li>
<li>Turn on Billing export to BigQuery (Standard usage cost, and Detailed if offered) into a new dataset <code>voxdatalake.billing_export</code> (US), with <code>roles/bigquery.dataViewer</code> for claude-readonly. It starts from the day it is enabled.</li>
<li>Meanwhile: a CSV from Billing &gt; Reports, grouped by SKU, last 3 months, project voxdatalake (Date, Service, SKU, Cost, Credits, Subtotal), plus a Group-by-Project view, which shows whether other projects use the free tier (Cloud Run $10.4 vs $15.7 before the cuts).</li>
</ol></div>
<div class="block"><h2>What is not counted</h2><ul class="plain">
<li>BigQuery queries are measured since 12-02 (Monitoring + audit logs), not billed figures; the billing export would confirm them.</li>
<li>Cloud Logging ingestion: not readable; likely inside 50 GiB free.</li>
<li>Free tiers are per billing account: if other projects use them, Cloud Run is nearer $15.7 before and $11 now.</li>
</ul></div>
</div></section>{END}"""


def inject(page: str, tab: str) -> str:
    if START in page:
        page = re.sub(re.escape(START) + ".*?" + re.escape(END) + "\n?", lambda m: "", page, flags=re.S)
        page = page.replace(f', ["{KEY}", "{LABEL}", ""]', "").replace(f'  if (k === "{KEY}") $("#stats").hidden = true;\n', "")
    anchor = '  <section id="s-history"'
    for needle in (anchor, NAV, STATS):
        if page.count(needle) != 1:
            sys.exit(f"hub page changed shape: expected exactly one {needle!r}, found {page.count(needle)}")
    page = page.replace(anchor, tab + "\n" + anchor)
    page = page.replace(NAV, NAV + f', ["{KEY}", "{LABEL}", ""]')
    page = page.replace(STATS, f'  if (k === "{KEY}") $("#stats").hidden = true;\n' + STATS)
    return page


def add(live: str) -> str:
    return inject(live, render_tab())


if __name__ == "__main__":
    sys.exit(__doc__)
