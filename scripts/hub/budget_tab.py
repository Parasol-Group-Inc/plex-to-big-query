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
    ("BigQuery queries", 7.1, 8.5,
     "MEASURED 12-02: 2.1 TiB/month before 11-12, 3.4-4.0 TiB since (~$15-19). Cut 12-02 (hub builds, watchdog, "
     "dispatcher: ~260 GiB a week) -> ~2.2 TiB/month expected; Looker Studio kept as is. See the BigQuery section"),
    ("BigQuery storage", 0.0, 0.0, "2.0 GiB stored on 12-02 (10 GiB free); plex_mirror 1.1, PlexProd 0.3, PlexTest 0.3, Backups 0.2"),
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


# BigQuery cuts shipped 2026-12-02 (GiB a week before -> expected after).
BQ_DONE = [
    ("Hub build: views from metadata (not queried), figures daily in Prod, rule measures weekly, 2 GiB cap per query",
     174, 20, "measured: refresh 18.6 GiB, rebuild 0.02 GiB (was 50-62 GiB a build)"),
    ("Watchdog odbc_vs_plex: data_freshness's Label Design row from its 2 sources, not the ~15-table view", 45, 5,
     "same numbers (checked 12-02)"),
    ("Watchdog label_design_pending: skip the view while its inputs are unchanged and the last count was 0", 36, 10,
     "pending lines always re-checked"),
    ("Dispatcher: one dispatch-log read per tick instead of three", 80, 40, "the schedule read stays: 10 MiB minimum per table"),
    ("data_freshness: inputs stored in data_freshness_facts, rebuilt only when a raw/live input changes; "
     "every read of the 16 wrapped reports (Looker tiles included) pays 20 MiB instead of 150 MiB", 320, 60,
     "2,185 reads in 7 days; same 6 rows as the old view (checked 12-02); lowers Looker's bill without changing a tile"),
]
BQ_KEPT = ("Looker Studio scorecard (243 GiB a week, ~$6.5 a month): kept as is on 12-02 (Emilio): executives rely on it. "
           "Label Design push reads (42 GiB) and the screens job's hourly data_source check (21 GiB) are in the team's "
           "Label Design flow and were left alone.")

# BigQuery queries by system, 7 days to 2026-12-02 (scripts/bq_cost_audit.py --days 7), BEFORE the cuts.
# (system, GiB a week, jobs, share of jobs at the 10 MiB minimum %, biggest queries)
BQ_WEEK = [
    ("Looker Studio dashboards (bizops@ credentials)", 243.4, 1497, 13,
     "scorecard tiles on VoxScorecardsLive vw_sc_* views; each tile re-runs the views (~11 GiB a week per tile)"),
    ("Hub builds (snapshot_data.py, Emilio's login)", 173.5, 1326, 7,
     "50-62 GiB per build: SELECT * ... LIMIT 25 on every view and raw table in both datasets runs each view in full"),
    ("Watchdog, screens and alerts", 124.9, 2516, 79,
     "odbc_vs_plex on data_freshness 45 GiB; label_design_coverage dedupe counts 49 GiB"),
    ("Dispatcher (every 5 min, 24/7)", 80.3, 7940, 100,
     "4 small queries a tick on etl_dispatch_log / etl_schedule, each billed BigQuery's 10 MiB minimum"),
    ("Jennilyn (console, plex_mirror)", 47.7, 764, 31, "plex_mirror lookups"),
    ("Label Design push", 41.7, 178, 17, "label_design_report read in full several times per push"),
    ("ETL bookkeeping and other", 31.7, 2554, 99, "probe_log, job_run_log reads; each at the 10 MiB minimum"),
    ("Scheduled queries", 22.3, 62, 1, "vw_approaching_msl_with_held rebuild 17.6 GiB (Jennilyn's), msl_demand_daily, snapshots"),
    ("Claude and others", 7.2, 152, 50, ""),
]


def bq_block() -> str:
    total = sum(g for _, g, _, _, _ in BQ_WEEK)
    rows = [(esc(n), f"{g:,.1f}", f"{100 * g / total:.0f}%", f"${g * 4.35 / 1024 * 6.25:,.2f}", f"{j:,}", f"{m}%", esc(w))
            for n, g, j, m, w in BQ_WEEK]
    rows.append(("<b>Total</b>", f"<b>{total:,.1f}</b>", "100%", f"<b>${total * 4.35 / 1024 * 6.25:,.2f}</b>", "", "", esc("before the 1 TiB free tier")))
    t = table(["System", "GiB a week", "Share", "$ a month (marginal)", "Jobs", "At 10 MiB min", "Where it goes"], rows, num_cols=(1, 2, 3, 4, 5))
    saved = sum(b - a for _, b, a, _ in BQ_DONE)
    done = table(["Cut on 12-02", "GiB/week before", "Expected after", "Note"],
                 [(esc(n), f"{b}", f"~{a}", esc(x)) for n, b, a, x in BQ_DONE] +
                 [("<b>Total saved</b>", "", f"<b>~{saved} GiB a week (~${saved * 4.35 / 1024 * 6.25:.0f} a month)</b>", "")],
                 num_cols=(1, 2))
    return f"""<div class="block"><h2>BigQuery queries: who scans what (measured 12-02)</h2>
<p class="lede">Daily bytes billed (Cloud Monitoring) grew from about 10 GiB a day before go-live to 100-400 GiB a day: 2.1 TiB in the
30 days to 11-11, 4.0 TiB a month since. The first TiB each month is free; the rest costs $6.25 per TiB, so each GiB saved is worth
about $0.006. Storage (2.0 GiB) stays inside the free 10 GiB. Re-measure with <code>python scripts/bq_cost_audit.py --days 7</code>
(Monitoring and audit logs; BigQuery's own job history needs bigquery.jobs.listAll, which no account of ours has).
The table is the week BEFORE the 12-02 cuts; re-measure a week after they deploy.</p>{t}
<h3>Cut on 12-02</h3>{done}<p class="lede">{esc(BQ_KEPT)}</p></div>"""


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
