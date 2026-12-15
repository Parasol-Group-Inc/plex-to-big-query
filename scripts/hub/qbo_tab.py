#!/usr/bin/env python3
"""The "QuickBooks" tab of the Plex Data Hub: fleet health, the Kaya and ODF scorecards, the
project reference and the pipeline atlas.

Moved here from quickbooks-to-biquery/scripts/build_hub_qbo_tab.py on 2026-10-23, because a
hub published from this repo's build used to delete the tab (it happened on 2026-10-22).
`build_hub.py` now calls render_tab() and inject() itself whenever it writes the live page,
so there is one publish step and nothing to run afterwards.

Every scorecard component shows the BigQuery query behind it, and the figures on the page come
from running that same text, so a card and its query cannot disagree. Anything BigQuery does
not hold (Kaya's channel mix, ODF's deposits) has no component.

Standalone use (inject the tab into any hub page; idempotent, replaces the text between the two
marker comments):

    python scripts/hub/qbo_tab.py --hub hub.html --out hub_with_qbo.html

Reads each client's BigQuery project (jobs billed to parasoldatalake) through application-default
credentials, so it needs your own gcloud login (not the claude-readonly service account) and Python 3.12 or newer. The health
findings and reference tables are dated snapshots written into HEALTH_ASOF below; refresh them
by hand when the picture changes. The atlas view embeds docs/hub/qbo_atlas.html.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

from google.cloud import bigquery

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qbo_refresh  # noqa: E402  2026-12-14: Refresh monthly tables buttons (artifact mcp capability)

START, END = "<!--qbo-tab-start-->", "<!--qbo-tab-end-->"
HEALTH_ASOF = "2026-12-11"
BQ_PROJECT = "parasoldatalake"

# One set of table references per client: each client's data lives in its own project since
# 2026-11-19 (quickbooks-to-biquery docs/MIGRATION.md). Kaya is read through the views in Marketing
# Dashboard (one copy of the data, views over it); everyone else is read from the dataset directly.
# Times are Mountain Time, as in quickbooks-to-biquery deploy/schedules.json.
CLIENTS = {
    "kaya": {
        "key": "kaya", "short": "Kaya",
        "name": "Kaya Naturals",
        "title": "KAYA NATURALS MTD SCORECARD",
        "ds": "marketing-dashboard-506920.kaya_quickbooks_prod",
        "base": "kayadatalake.kaya_quickbooks_prod",
        "pnl": "kaya_qbo_ProfitAndLoss", "bs": "kaya_qbo_BalanceSheet", "ap": "kaya_qbo_apAging",
        "inv": "kaya_invoices",
        "service": "kaya-reports", "scheduler": "quickbooks-kaya-reports", "at": "21:00 MT",
        "inv_service": "kaya-invoices", "inv_scheduler": "quickbooks-kaya", "inv_at": "21:30 MT",
        "lede": "Read through the Marketing Dashboard views.",
        "revenue_note": "Kaya's revenue is marketplace settlements (SalesReceipts, mostly Amazon, eBay and TikTok). "
                        "The P&L total includes them, but the channel split is not in BigQuery.",
        "vendor_note": "One affiliate holds most of the payables - confirm whether that is intercompany.",
        "vendor_watch": "Several of the largest vendors look like affiliates. Confirm intercompany balances before "
                        "reading this as supplier risk.",
        "invoice_watch": "Invoices are a small side of Kaya's sales. Most revenue is marketplace SalesReceipts, "
                         "which are not in BigQuery, so don't read invoice totals as revenue.",
    },
    "odf": {
        "key": "odf", "short": "ODF",
        "name": "On Demand Fulfillment",
        "title": "ON DEMAND FULFILLMENT MTD SCORECARD",
        "ds": "odfdatalake.odf_quickbooks_prod",
        "base": "odfdatalake.odf_quickbooks_prod",
        "pnl": "odf_qbo_ProfitAndLoss", "bs": "odf_qbo_BalanceSheet", "ap": "odf_qbo_apAging",
        "service": "odf-reports", "scheduler": "quickbooks-odf-reports", "at": "20:00 MT",
        "lede": "Reports only: ODF has no invoices.",
        "revenue_note": "ODF's revenue arrives as bank Deposits. The P&L total includes them, but no invoice "
                        "or deposit detail is in BigQuery.",
        "vendor_note": "Top two vendors are over 80% of payables; several look like affiliates - confirm before reading it as supplier risk.",
        "vendor_watch": "Several of the largest vendors look like affiliates. Confirm intercompany balances before "
                        "reading this as supplier risk.",
    },
    "shipcentral": {
        "key": "shipcentral", "short": "Ship Central",
        "name": "Ship Central",
        "title": "SHIP CENTRAL MTD SCORECARD",
        "ds": "shipcdatalake.shipcentral_quickbooks_prod",
        "base": "shipcdatalake.shipcentral_quickbooks_prod",
        "pnl": "shipcentral_qbo_ProfitAndLoss", "bs": "shipcentral_qbo_BalanceSheet", "ap": "shipcentral_qbo_apAging",
        "inv": "shipcentral_invoices",
        "service": "shipcentral-reports", "scheduler": "quickbooks-shipcentral-reports", "at": "19:00 MT",
        "inv_service": "shipcentral-invoices", "inv_scheduler": "quickbooks-shipcentral", "inv_at": "19:30 MT",
        "lede": "Live since 2026-12-11: history starts that day, so trends fill in night by night.",
        "revenue_note": "Ship Central invoices its customers (4,501 invoices in 2026, collected as Payments), so the "
                        "invoice card is real revenue detail.",
        "vendor_note": "Payables by vendor from the A/P aging; check who the largest balances are before reading it as supplier risk.",
        "vendor_watch": "New client: nobody has reviewed which vendors are affiliates yet. Check before reading "
                        "concentration as supplier risk.",
        "invoice_watch": "Invoices are Ship Central's revenue. The mirror holds every invoice (DAYS_BACK=0), "
                         "so 'Billed, all time' covers its whole QuickBooks history.",
    },
    "sclogistics": {
        "key": "sclogistics", "short": "SC Logistics",
        "name": "SC Logistics",
        "title": "SC LOGISTICS MTD SCORECARD",
        "ds": "sclogisticsdatalake.sclogistics_quickbooks_prod",
        "base": "sclogisticsdatalake.sclogistics_quickbooks_prod",
        "pnl": "sclogistics_qbo_ProfitAndLoss", "bs": "sclogistics_qbo_BalanceSheet", "ap": "sclogistics_qbo_apAging",
        "inv": "sclogistics_invoices",
        "service": "sclogistics-reports", "scheduler": "quickbooks-sclogistics-reports", "at": "22:30 MT",
        "inv_service": "sclogistics-invoices", "inv_scheduler": "quickbooks-sclogistics", "inv_at": "17:30 MT",
        "lede": "Live since 2026-12-11 (in the ShipCentral Folder): history starts that day.",
        "revenue_note": "SC Logistics invoices its customers (1,417 invoices in 2026), so the invoice card is real "
                        "revenue detail.",
        "vendor_note": "Payables by vendor from the A/P aging; check who the largest balances are before reading it as supplier risk.",
        "vendor_watch": "New client: nobody has reviewed which vendors are affiliates (Ship Central may be one). "
                        "Check before reading concentration as supplier risk.",
        "invoice_watch": "Invoices are SC Logistics' revenue. The mirror holds every invoice (DAYS_BACK=0).",
    },
}

# Every pipeline in the fleet, for the Health view's live table: (label, audit table, service, job, MT).
FLEET = [
    ("PCS invoices", "pcsdatalake.pcs_quickbooks_prod.sync_runs_audit", "quickbooks-prod", "quickbooks-pcs-invoices", "22:00"),
    ("PCS reports", "pcsdatalake.pcs_quickbooks_prod.reports_runs_audit", "pcs-reports", "quickbooks-pcs", "18:00"),
    ("QSM invoices", "qsmdatalake.qsm_quickbooks_prod.sync_runs_audit", "qsm-reports", "quickbooks-qsm", "18:30"),
    ("QSM reports", "qsmdatalake.qsm_quickbooks_prod.reports_runs_audit", "qsm-financial-reports", "quickbooks-qsm-reports", "20:30"),
    ("Kaya invoices", "kayadatalake.kaya_quickbooks_prod.sync_runs_audit", "kaya-invoices", "quickbooks-kaya", "21:30"),
    ("Kaya reports", "kayadatalake.kaya_quickbooks_prod.reports_runs_audit", "kaya-reports", "quickbooks-kaya-reports", "21:00"),
    ("ODF reports", "odfdatalake.odf_quickbooks_prod.reports_runs_audit", "odf-reports", "quickbooks-odf-reports", "20:00"),
    ("Ship Central invoices", "shipcdatalake.shipcentral_quickbooks_prod.sync_runs_audit", "shipcentral-invoices", "quickbooks-shipcentral", "19:30"),
    ("Ship Central reports", "shipcdatalake.shipcentral_quickbooks_prod.reports_runs_audit", "shipcentral-reports", "quickbooks-shipcentral-reports", "19:00"),
    ("SC Logistics invoices", "sclogisticsdatalake.sclogistics_quickbooks_prod.sync_runs_audit", "sclogistics-invoices", "quickbooks-sclogistics", "17:30"),
    ("SC Logistics reports", "sclogisticsdatalake.sclogistics_quickbooks_prod.reports_runs_audit", "sclogistics-reports", "quickbooks-sclogistics-reports", "22:30"),
]

FLEET_SQL = """\
SELECT
  MAX(run_at)                 AS last_run,
  COUNT(*)                    AS runs,
  COUNTIF(status = 'SUCCESS') AS ok,
  COUNTIF(status = 'FAILED')  AS failed,
  COUNTIF(token_rotated)      AS rotated
FROM `@T@`
WHERE run_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)"""

# One query per scorecard component. The page shows each query under its card
# and gather() runs the very same text, so a card and its query cannot disagree.
REVENUE_SQL = """\
SELECT
  total_income_mtd                        AS income_mtd,
  total_income                            AS income_ytd,
  gross_profit                            AS gross_profit_ytd,
  SAFE_DIVIDE(gross_profit, total_income) AS gross_margin_ytd
FROM @PNL@
QUALIFY ROW_NUMBER() OVER (ORDER BY report_date DESC) = 1"""

PROFIT_SQL = """\
SELECT
  net_operating_income                                  AS noi_ytd,
  net_operating_income_mtd                              AS noi_mtd,
  SAFE_DIVIDE(net_operating_income, total_income)       AS noi_margin_ytd,
  SAFE_DIVIDE(gross_profit_mtd, total_income_mtd)       AS gross_margin_mtd
FROM @PNL@
QUALIFY ROW_NUMBER() OVER (ORDER BY report_date DESC) = 1"""

CASH_SQL = """\
SELECT
  total_bank_accounts                                           AS bank,
  total_accounts_payable                                        AS ap,
  total_accounts_receivable                                     AS ar,
  IFNULL(total_credit_cards, 0)                                 AS credit_cards,
  total_bank_accounts - total_accounts_payable - IFNULL(total_credit_cards, 0) AS cash_after_payables,
  SAFE_DIVIDE(total_bank_accounts, total_accounts_payable)      AS cash_to_ap
FROM @BS@
QUALIFY ROW_NUMBER() OVER (ORDER BY as_of_date DESC) = 1"""

VENDOR_SQL = """\
SELECT
  entity_name AS vendor,
  total       AS balance,
  SAFE_DIVIDE(total, SUM(total) OVER ()) AS share
FROM @AP@
WHERE report_date = (SELECT MAX(report_date) FROM @AP@)
  AND NOT is_grand_total
ORDER BY balance DESC"""

WEEKLY_SQL = """\
SELECT report_date, total_income AS income_ytd
FROM @PNL@
QUALIFY MOD(ROW_NUMBER() OVER (ORDER BY report_date DESC) - 1, 7) = 0
ORDER BY report_date DESC
LIMIT 6"""

FRESH_SQL = """\
SELECT
  MAX(run_at)               AS last_run,
  COUNT(*)                  AS runs,
  COUNTIF(status = 'SUCCESS') AS ok
FROM @AUD@
WHERE run_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)"""

INVOICE_SQL = """\
SELECT
  COUNT(*)           AS invoices,
  SUM(total_amount)  AS billed,
  SUM(balance)       AS open_balance,
  MAX(txn_date)      AS last_invoice
FROM @INV@"""

INVOICE_CUSTOMER_SQL = """\
SELECT
  customer_name,
  SUM(total_amount) AS billed,
  SAFE_DIVIDE(SUM(total_amount), SUM(SUM(total_amount)) OVER ()) AS share
FROM @INV@
GROUP BY customer_name
ORDER BY billed DESC
LIMIT 3"""

# Snapshot dates and depth of history, for the build sheets' "as of" and "history" lines.
HISTORY_SQL = """\
SELECT
  (SELECT AS STRUCT MIN(report_date) AS first, MAX(report_date) AS last, COUNT(*) AS n FROM @PNL@) AS pnl,
  (SELECT AS STRUCT MIN(as_of_date) AS first, MAX(as_of_date) AS last, COUNT(*) AS n FROM @BS@) AS bs,
  (SELECT AS STRUCT MIN(report_date) AS first, MAX(report_date) AS last, COUNT(DISTINCT report_date) AS n FROM @AP@) AS ap"""

# Looker Studio data sources, one custom query each, named <client>_<source> in Looker.
# A card's build sheet names the source it reads and the charts to put on it.
LOOKER_SNAPSHOT_SQL = """\
WITH p AS (
  SELECT * FROM @PNL@
  QUALIFY ROW_NUMBER() OVER (ORDER BY report_date DESC) = 1
), b AS (
  SELECT * FROM @BS@
  QUALIFY ROW_NUMBER() OVER (ORDER BY as_of_date DESC) = 1
)
SELECT
  p.report_date,
  p.total_income                 AS income_ytd,
  p.gross_profit                 AS gross_profit_ytd,
  p.net_operating_income         AS noi_ytd,
  p.total_income_mtd             AS income_mtd,
  p.gross_profit_mtd,
  p.net_operating_income_mtd     AS noi_mtd,
  SAFE_DIVIDE(p.gross_profit, p.total_income)                     AS gross_margin_ytd,
  SAFE_DIVIDE(p.net_operating_income, p.total_income)             AS noi_margin_ytd,
  SAFE_DIVIDE(p.gross_profit_mtd, p.total_income_mtd)             AS gross_margin_mtd,
  SAFE_DIVIDE(p.net_operating_income_mtd, p.total_income_mtd)     AS noi_margin_mtd,
  b.total_bank_accounts          AS bank,
  b.total_accounts_receivable    AS ar,
  b.total_accounts_payable       AS ap,
  IFNULL(b.total_credit_cards, 0) AS credit_cards,
  b.total_bank_accounts - b.total_accounts_payable - IFNULL(b.total_credit_cards, 0) AS cash_after_payables,
  SAFE_DIVIDE(b.total_bank_accounts, b.total_accounts_payable)    AS cash_to_ap
FROM p CROSS JOIN b"""

LOOKER_TREND_SQL = """\
SELECT
  p.report_date,
  p.total_income           AS income_ytd,
  p.gross_profit           AS gross_profit_ytd,
  p.net_operating_income   AS noi_ytd,
  p.total_income_mtd       AS income_mtd,
  b.total_bank_accounts    AS bank,
  b.total_accounts_payable AS ap
FROM @PNL@ AS p
LEFT JOIN @BS@ AS b ON b.as_of_date = p.report_date
ORDER BY p.report_date"""

LOOKER_RUNS_SQL = """\
SELECT run_at, status, token_rotated, error_message
FROM @AUD@
ORDER BY run_at DESC"""

LOOKER_INVOICES_SQL = """\
SELECT txn_date, customer_name, total_amount, balance
FROM @INV@"""


def sql_for(template: str, c: dict) -> str:
    refs = {"@PNL@": c["pnl"], "@BS@": c["bs"], "@AP@": c["ap"], "@AUD@": "reports_runs_audit"}
    if "inv" in c:
        refs["@INV@"] = c["inv"]
    for token, table in refs.items():
        template = template.replace(token, f"`{c['ds']}.{table}`")
    return template


# ---------------------------------------------------------------- data

def rows(client: bigquery.Client, template: str, c: dict) -> list[dict]:
    return [dict(r.items()) for r in client.query(sql_for(template, c)).result()]


def gather(client: bigquery.Client) -> dict:
    out = {}
    for key, c in CLIENTS.items():
        snap = {}
        for t in (REVENUE_SQL, PROFIT_SQL, CASH_SQL):
            snap.update(rows(client, t, c)[0])
        out[key] = {"snap": snap, "vendors": rows(client, VENDOR_SQL, c),
                    "weekly": rows(client, WEEKLY_SQL, c)[::-1], "fresh": rows(client, FRESH_SQL, c)[0]}
        out[key]["history"] = rows(client, HISTORY_SQL, c)[0]
        if "inv" in c:
            out[key]["invoices"] = rows(client, INVOICE_SQL, c)[0]
            out[key]["customers"] = rows(client, INVOICE_CUSTOMER_SQL, c)
    out["fleet"] = fleet_rows(client)
    return out


def fleet_rows(client: bigquery.Client) -> list[dict]:
    """One row per pipeline from its audit table. A table that does not exist yet means no run yet."""
    from google.api_core.exceptions import NotFound
    out = []
    for label, table_ref, service, job, at in FLEET:
        try:
            r = dict(next(iter(client.query(FLEET_SQL.replace("@T@", table_ref)).result())).items())
        except NotFound:
            r = {"last_run": None, "runs": 0, "ok": 0, "failed": 0, "rotated": 0}
        out.append({"label": label, "table": table_ref, "service": service, "job": job, "at": at, **r})
    return out


# ---------------------------------------------------------------- formatting

def money(x: float, short: bool = False) -> str:
    if x is None:
        return "n/a"
    sign = "−" if x < 0 else ""
    a = abs(x)
    if short:
        if a >= 1e6:
            return f"{sign}${a / 1e6:.2f}M"
        if a >= 1e3:
            return f"{sign}${a / 1e3:.0f}K"
    return f"{sign}${a:,.0f}"


def pct(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None else f"{x * 100:.{digits}f}%"


def esc(s) -> str:
    return html.escape(str(s))


def fig(value: str, key: str, big: bool = False, flag: bool = False, gap: bool = False) -> str:
    cls = "fig" + (" big" if big else "") + (" flag" if flag else "") + (" gap" if gap else "")
    return f'<div class="{cls}"><span class="v">{esc(value)}</span><span class="k">{esc(key)}</span></div>'


def card(title: str, body: str) -> str:
    return f'<div class="vb-card"><h3>{esc(title)}</h3>{body}</div>'


def hbar(label: str, share: float, shown: str) -> str:
    return (f'<div class="stage"><b>{esc(label)}</b><div class="hbar"><i style="width:{max(share, 0.02) * 100:.1f}%"></i>'
            f'<span>{esc(shown)}</span></div></div>')


def bars(points: list[tuple[str, float]], fmt) -> str:
    top = max(v for _, v in points) or 1
    cells = "".join(f'<i style="height:{max(v / top * 100, 8):.0f}%" title="{esc(l)}">{esc(fmt(v))}</i>' for l, v in points)
    labels = " · ".join(l for l, _ in points)
    return f'<div class="tat">{cells}</div><span class="k" style="text-transform:none;letter-spacing:0">{esc(labels)}</span>'


def code_block(sql: str, label: str) -> str:
    return (f'<div class="codebar"><span class="path">{esc(label)}</span>'
            f'<button class="btn" data-copy>Copy SQL</button></div><pre class="code">{esc(sql)}</pre>')


def pill(kind: str, text: str) -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


def table(head: list[str], rows: list[list[str]], raw_cols: set[int] = frozenset()) -> str:
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    body = "".join(
        "<tr>" + "".join(f"<td>{c if i in raw_cols else esc(c)}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f'<div class="tbl-wrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


# ---------------------------------------------------------------- boards

def how(sources: list[tuple[str, str]]) -> str:
    """The 'get it from BigQuery' drawer under a card: one labelled, copyable query each."""
    blocks = "".join(code_block(sql, label) for label, sql in sources)
    return f'<details class="how"><summary>Get it from BigQuery</summary>{blocks}</details>'


def comp(title: str, body: str, sources: list[tuple[str, str]], c: dict, sheet: str = "") -> str:
    """A scorecard component: the figures, the query (or queries) behind them, and its build sheet."""
    button = (f'<button class="lk" data-open="qbo:{esc(sheet)}">Build sheet: tables, SQL, reference amounts</button>'
              if sheet else "")
    return card(title, body + button + how([(label, sql_for(sql, c)) for label, sql in sources]))


def weekly_points(weekly: list[dict]) -> list[tuple[str, float]]:
    return [(r["report_date"].strftime("%b %d").replace(" 0", " "), r["income_ytd"]) for r in weekly]


def vendor_card(vendors: list[dict], note: str, c: dict) -> str:
    total = sum(v["balance"] for v in vendors)
    bars_ = "".join(hbar(v["vendor"], v["share"], f'{money(v["balance"])} · {pct(v["share"], 0)}') for v in vendors[:5])
    return comp(f"Payables by vendor ({len(vendors)} vendors · {money(total)})",
                bars_ + f'<span class="k" style="text-transform:none;letter-spacing:0">{esc(note)}</span>',
                [("Vendors, latest payables aging (the card shows the top 5)", VENDOR_SQL)], c, f"{c['key']}-vendors")


def trend_card(weekly: list[dict], c: dict) -> str:
    return comp("Income YTD by week",
                bars(weekly_points(weekly), lambda v: money(v, True)).replace(
                    'class="tat"', 'class="tat" style="height:110px"'),
                [("Every 7th daily snapshot, newest 6", WEEKLY_SQL)], c, f"{c['key']}-trend")


def freshness_card(f: dict, c: dict) -> str:
    last = f["last_run"].astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return comp("Data freshness",
                fig(last, "Last load", big=True) +
                f'<div class="figs">{fig(f"{f["ok"]}/{f["runs"]}", "Loads OK · 30 days")}'
                f'{fig("Daily", "Snapshot cadence")}</div>',
                [("Last load and 30-day success count", FRESH_SQL)], c, f"{c['key']}-fresh")


def invoice_card(d: dict, c: dict) -> str:
    i = d["invoices"]
    last = i["last_invoice"].isoformat() if i["last_invoice"] else "none"
    cust = "".join(hbar(r["customer_name"], r["share"], f'{money(r["billed"])} · {pct(r["share"], 0)}') for r in d["customers"])
    return comp("Invoices on file",
                fig(f'{i["invoices"]:,}', "Invoices, full mirror", big=True) +
                f'<div class="figs">{fig(money(i["billed"], True), "Billed, all time")}'
                f'{fig(money(i["open_balance"]), "Open balance", flag=(i["open_balance"] or 0) > 0)}'
                f'{fig(last, "Last invoice")}</div>' + cust,
                [("Invoice totals", INVOICE_SQL), ("Top 3 customers by amount billed", INVOICE_CUSTOMER_SQL)], c, f"{c['key']}-invoices")


def revenue_card(s: dict, c: dict) -> str:
    return comp("Revenue",
                fig(money(s["income_mtd"]), "Income MTD", big=True) +
                f'<div class="figs">{fig(money(s["income_ytd"], True), "Income YTD")}'
                f'{fig(pct(s["gross_margin_ytd"]), "Gross margin YTD")}'
                f'{fig(money(s["gross_profit_ytd"], True), "Gross profit YTD")}</div>',
                [("Latest profit and loss snapshot", REVENUE_SQL)], c, f"{c['key']}-revenue")


def profit_card(s: dict, c: dict) -> str:
    cogs_gap = (s["gross_margin_mtd"] or 0) >= 0.999
    note = ('<span class="k" style="text-transform:none;letter-spacing:0">A 100% month-to-date margin means '
            'no cost of goods is booked yet this month.</span>') if cogs_gap else ""
    return comp("Profitability",
                fig(money(s["noi_ytd"]), "Net operating income YTD", big=True) +
                f'<div class="figs">{fig(money(s["noi_mtd"]), "NOI MTD", flag=s["noi_mtd"] < 0)}'
                f'{fig(pct(s["noi_margin_ytd"]), "NOI margin YTD")}'
                f'{fig(pct(s["gross_margin_mtd"]), "Gross margin MTD", flag=cogs_gap)}</div>' + note,
                [("Latest profit and loss snapshot", PROFIT_SQL)], c, f"{c['key']}-profit")


def cash_card(s: dict, c: dict) -> str:
    ratio = s["cash_to_ap"]
    return comp("Cash & payables",
                fig(money(s["bank"]), "Bank balance", big=True) +
                f'<div class="figs">{fig(money(s["ap"]), "Payables")}'
                f'{fig(money(s["ar"]), "Receivables")}'
                f'{fig(money(s["cash_after_payables"]), "Cash after payables", flag=s["cash_after_payables"] < 0)}</div>'
                + (f'<span class="k" style="text-transform:none;letter-spacing:0">Cash covers payables {ratio:.2f}x.</span>'
                   if ratio is not None else ""),
                [("Latest balance sheet", CASH_SQL)], c, f"{c['key']}-cash")


def board(key: str, d: dict, vendor_note: str, extra: str) -> str:
    s, c = d["snap"], CLIENTS[key]
    row1 = revenue_card(s, c) + profit_card(s, c) + cash_card(s, c)
    row2 = vendor_card(d["vendors"], vendor_note, c) + trend_card(d["weekly"], c)
    row3 = extra + freshness_card(d["fresh"], c)
    cols = "" if extra else ' style="grid-template-columns:1fr"'
    return (f'<div class="vb"><div class="vb-title">{esc(c["title"])}</div>'
            f'<div class="vb-row">{row1}</div><div class="vb-row">{row2}</div><div class="vb-row"{cols}>{row3}</div></div>')


def client_board(key: str, d: dict) -> str:
    c = CLIENTS[key]
    return board(key, d, c["vendor_note"], invoice_card(d, c) if "inv" in c else "")


# ---------------------------------------------------------------- build sheets
# Each card's "Build sheet" opens in the hub's own modal (BUILDERS.qbo, registered by the
# JS below): where the figure comes from, its columns, the SQL, the reference amounts to
# check a rebuild against, and how to build the card in Looker Studio.

COLUMNS = {
    "pnl": [
        ("report_date", "DATE", "Snapshot date: the end of the year-to-date period. One row per day."),
        ("start_period", "DATE", "Start of the year-to-date period (1 January)."),
        ("end_period", "DATE", "End of the year-to-date period."),
        ("total_income", "FLOAT64", "Total Income, year to date."),
        ("gross_profit", "FLOAT64", "Gross Profit (income less cost of goods sold), year to date."),
        ("net_operating_income", "FLOAT64", "Net Operating Income (gross profit less expenses), year to date."),
        ("total_income_mtd", "FLOAT64", "Total Income, this month."),
        ("gross_profit_mtd", "FLOAT64", "Gross Profit, this month."),
        ("net_operating_income_mtd", "FLOAT64", "Net Operating Income, this month."),
        ("raw_json", "STRING", "The full QuickBooks report response, for anything not broken out."),
        ("ingested_at", "TIMESTAMP", "When the pipeline loaded the row (UTC)."),
    ],
    "bs": [
        ("report_date", "DATE", "Date the report was pulled (same as as_of_date)."),
        ("as_of_date", "DATE", "Balance sheet date. One row per day."),
        ("total_bank_accounts", "FLOAT64", "Total Bank Accounts (cash)."),
        ("total_accounts_receivable", "FLOAT64", "Total Accounts Receivable."),
        ("total_accounts_payable", "FLOAT64", "Total Accounts Payable."),
        ("total_credit_cards", "FLOAT64", "Total Credit Cards (a liability; negative means a credit balance). NULL when the company has no credit-card accounts; the cards read it as 0."),
        ("raw_json", "STRING", "The full QuickBooks report response."),
        ("ingested_at", "TIMESTAMP", "When the pipeline loaded the row (UTC)."),
    ],
    "ap": [
        ("report_date", "DATE", "Snapshot date. One row per vendor per day."),
        ("entity_id", "STRING", "QuickBooks vendor id."),
        ("entity_name", "STRING", "Vendor name, as on the A/P Aging Summary."),
        ("total", "FLOAT64", "What is owed to the vendor, all aging buckets."),
        ("is_grand_total", "BOOL", "Marks a summary row. None is written today; filter it anyway."),
        ("raw_json", "STRING", "The vendor's row as QuickBooks returned it, with the aging buckets."),
        ("ingested_at", "TIMESTAMP", "When the pipeline loaded the row (UTC)."),
    ],
    "aud": [
        ("run_id", "STRING", "Run id, shared with the report rows of the same run."),
        ("run_at", "TIMESTAMP", "Run start (UTC)."),
        ("status", "STRING", "SUCCESS, PARTIAL or FAILED."),
        ("reports_requested", "STRING", "JSON list of the reports asked for."),
        ("reports_completed", "STRING", "JSON list of the reports that loaded."),
        ("row_counts_json", "STRING", "Rows loaded per report."),
        ("token_rotated", "BOOL", "A new QuickBooks refresh token was saved."),
        ("error_message", "STRING", "Empty on SUCCESS."),
    ],
    "inv": [
        ("invoice_id", "STRING", "QuickBooks invoice id."),
        ("doc_number", "STRING", "Invoice number."),
        ("txn_date", "DATE", "Invoice date."),
        ("due_date", "DATE", "Due date."),
        ("customer_id", "STRING", "QuickBooks customer id."),
        ("customer_name", "STRING", "Customer name."),
        ("subtotal", "FLOAT", "Before tax."),
        ("tax_amount", "FLOAT", "Tax."),
        ("total_amount", "FLOAT", "Invoice total."),
        ("balance", "FLOAT", "Still unpaid."),
        ("updated_at", "TIMESTAMP", "Last change in QuickBooks."),
        ("ingested_at", "TIMESTAMP", "When the pipeline loaded the row (UTC)."),
    ],
}

# kind -> (QuickBooks report, grain, where to see the same numbers in QuickBooks)
TABLE_ROLE = {
    "pnl": ("Profit and Loss", "one row per day",
            "Reports › Profit and Loss, period <b>This Year-to-date</b> (and <b>This Month</b> for MTD), "
            "accounting method <b>Cash</b>"),
    "bs": ("Balance Sheet", "one row per day",
           "Reports › Balance Sheet, as of the snapshot date, accounting method <b>Accrual</b>"),
    "ap": ("A/P Aging Summary", "one row per vendor per day", "Reports › A/P Aging Summary, as of the snapshot date"),
    "aud": ("Run audit", "one row per run", "nothing: this is the pipeline's own log"),
    "inv": ("Invoices", "one row per invoice, full mirror rewritten each run",
            "Sales › Invoices, or Reports › Invoice List"),
}

LOOKER_SOURCES = {
    "snapshot": ("latest P&L and balance sheet, one row", LOOKER_SNAPSHOT_SQL),
    "vendors": ("latest payables by vendor", VENDOR_SQL),
    "trend": ("every daily snapshot, P&L with the same day's balance sheet", LOOKER_TREND_SQL),
    "runs": ("pipeline runs", LOOKER_RUNS_SQL),
    "invoices": ("invoice mirror", LOOKER_INVOICES_SQL),
}


def fq(c: dict, kind: str) -> tuple[str, str]:
    """(the table a card reads, the base table under it): the same for ODF, a view over a table for Kaya."""
    name = {"pnl": c["pnl"], "bs": c["bs"], "ap": c["ap"], "aud": "reports_runs_audit", "inv": c.get("inv", "")}[kind]
    return f'{c["ds"]}.{name}', f'{c["base"]}.{name}'


def kv_html(pairs: list[tuple[str, str]]) -> str:
    return '<dl class="kv">' + "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in pairs if v) + "</dl>"


def sheet(c: dict, d: dict, *, title: str, question: str, kinds: list[str], refs: list[tuple[str, str, str]],
          asof: str, card_sql: list[tuple[str, str]], looker: str, charts: list[str], watch: str = "",
          extra: str = "") -> dict:
    """One build sheet: tabs of HTML ("h") or SQL ("q", shown with the hub's code viewer)."""
    h = d["history"]
    kind = kinds[0]
    read_as, base = fq(c, kind)
    if kind == "inv":
        svc = (f'<code>{esc(c["inv_service"])}</code> (Cloud Run), scheduler <code>{esc(c["inv_scheduler"])}</code>, '
               f'daily {esc(c["inv_at"])}, <code>qbo_invoice_sync.py</code>')
    else:
        svc = (f'<code>{esc(c["service"])}</code> (Cloud Run), scheduler <code>{esc(c["scheduler"])}</code>, '
               f'daily {esc(c["at"])}, <code>qbo_reports.py</code>')
    history = (f'{h[kind]["n"]} daily snapshots, {h[kind]["first"]} to {h[kind]["last"]}'
               if kind in ("pnl", "bs", "ap") else "")
    via = (f'<code>{esc(read_as)}</code>, a <code>SELECT *</code> view over <code>{esc(base)}</code>'
           if read_as != base else f'<code>{esc(base)}</code> (base table, no view)')
    overview = (
        f'<p class="quote">{esc(question)}</p>'
        + (f'<div class="callout watch"><b class="l">Watch out</b>{watch}</div>' if watch else "")
        + f'<h3 style="margin:18px 0 10px">Reference amounts, as of {esc(asof)}</h3>'
        + '<p class="lede">A rebuilt card should show these numbers for the same snapshot date.</p>'
        + table(["Figure", "Value", "Column or expression"],
                [[a, b, f"<code>{esc(x)}</code>"] for a, b, x in refs], {2})
        + extra
        + '<h3 style="margin:22px 0 10px">Where it comes from</h3>'
        + kv_html([
            ("In QuickBooks", "<br>".join(f"{TABLE_ROLE[k][0]}: {TABLE_ROLE[k][2]}" for k in kinds)),
            ("Pipeline", svc),
            ("Read from", via),
            ("Also uses", "<br>".join(f'<code>{esc(fq(c, k)[0])}</code> ({TABLE_ROLE[k][1]})' for k in kinds[1:])),
            ("Grain", TABLE_ROLE[kind][1]),
            ("History", history),
            ("Company", esc(c["name"])),
        ]))
    columns = "".join(
        f'<h3 style="margin:{0 if i == 0 else 22}px 0 10px"><code>{esc(fq(c, k)[0])}</code></h3>'
        + table(["Column", "Type", "Meaning"], [[f"<code>{n}</code>", t, m] for n, t, m in COLUMNS[k]], {0})
        for i, k in enumerate(kinds))
    label, src_sql = LOOKER_SOURCES[looker]
    name = f'{c["key"]}_{looker}'
    access = (f'<code>{esc(c["ds"])}</code> and <code>{esc(c["base"])}</code> (a view reads its base table)'
              if c["ds"] != c["base"] else f'<code>{esc(c["base"])}</code>')
    steps = (
        '<ol class="steps">'
        '<li>Looker Studio › <b>Add data</b> › <b>BigQuery</b> › <b>Custom query</b>, billing project '
        '<code>parasoldatalake</code>.</li>'
        f'<li>Paste the query below and name the data source <code>{esc(name)}</code> ({esc(label)}). '
        'Every card that names this source can share it.</li>'
        f"<li>Data credentials: the owner's. That account needs read access to {access}.</li>"
        + "".join(f"<li>{x}</li>" for x in charts)
        + '<li>Data freshness: 12 hours. Snapshots land once a day.</li>'
        '<li>Check the card against the reference amounts on the Overview tab.</li>'
        '<li>Share with named viewers only: these are company financials.</li></ol>')
    return {
        "title": f'{c["name"]} · {title}',
        "sub": f'<span class="tag">{esc(c["name"])}</span><span class="pill ok">Daily</span>'
               f'<span class="tag">{esc(read_as)}</span>',
        "tabs": [
            ["Overview", [{"h": overview}]],
            ["Columns", [{"h": columns}]],
            ["BigQuery SQL", [{"q": sql_for(q, c), "p": lbl} for lbl, q in card_sql]],
            ["Looker build", [{"h": steps}, {"q": sql_for(src_sql, c), "p": f"Data source {name}"}]],
        ],
    }


def sheets(data: dict) -> dict:
    out = {}
    for key, c in CLIENTS.items():
        d = data[key]
        s, h, f = d["snap"], d["history"], d["fresh"]
        p_asof, b_asof, a_asof = str(h["pnl"]["last"]), str(h["bs"]["last"]), str(h["ap"]["last"])
        out[f"{key}-revenue"] = sheet(
            c, d, title="Revenue", question="How much did we sell this month and this year, and at what margin?",
            kinds=["pnl"], asof=p_asof, card_sql=[("Revenue card", REVENUE_SQL)], looker="snapshot",
            refs=[("Income MTD", money(s["income_mtd"]), "total_income_mtd"),
                  ("Income YTD", money(s["income_ytd"]), "total_income"),
                  ("Gross profit YTD", money(s["gross_profit_ytd"]), "gross_profit"),
                  ("Gross margin YTD", pct(s["gross_margin_ytd"]), "gross_profit / total_income")],
            charts=["Scorecard chart <code>income_mtd</code>, large (Currency).",
                    "Scorecard charts <code>income_ytd</code> and <code>gross_profit_ytd</code> (Currency), "
                    "<code>gross_margin_ytd</code> (Percent)."],
            watch=esc(c["revenue_note"]) + " The P&amp;L is on a <b>Cash</b> basis: income counts when it is received.")
        out[f"{key}-profit"] = sheet(
            c, d, title="Profitability", question="Are we making money after expenses, this month and this year?",
            kinds=["pnl"], asof=p_asof, card_sql=[("Profitability card", PROFIT_SQL)], looker="snapshot",
            refs=[("Net operating income YTD", money(s["noi_ytd"]), "net_operating_income"),
                  ("NOI MTD", money(s["noi_mtd"]), "net_operating_income_mtd"),
                  ("NOI margin YTD", pct(s["noi_margin_ytd"]), "net_operating_income / total_income"),
                  ("Gross margin MTD", pct(s["gross_margin_mtd"]), "gross_profit_mtd / total_income_mtd")],
            charts=["Scorecard chart <code>noi_ytd</code>, large (Currency).",
                    "Scorecard charts <code>noi_mtd</code> (Currency), <code>noi_margin_ytd</code> and "
                    "<code>gross_margin_mtd</code> (Percent). Colour <code>noi_mtd</code> red below 0."],
            watch="A 100% month-to-date gross margin means no cost of goods is booked yet this month, "
                  "not a real margin. The P&amp;L is on a <b>Cash</b> basis.")
        out[f"{key}-cash"] = sheet(
            c, d, title="Cash & payables", question="How much cash do we have against what we owe?",
            kinds=["bs"], asof=b_asof, card_sql=[("Cash & payables card", CASH_SQL)], looker="snapshot",
            refs=[("Bank balance", money(s["bank"]), "total_bank_accounts"),
                  ("Payables", money(s["ap"]), "total_accounts_payable"),
                  ("Receivables", money(s["ar"]), "total_accounts_receivable"),
                  ("Credit cards", ("−" if s["credit_cards"] < 0 else "") + f'${abs(s["credit_cards"]):,.2f}', "total_credit_cards"),
                  ("Cash after payables", money(s["cash_after_payables"]),
                   "total_bank_accounts - total_accounts_payable - total_credit_cards"),
                  ("Cash to payables", "n/a" if s["cash_to_ap"] is None else f'{s["cash_to_ap"]:.2f}x',
                   "total_bank_accounts / total_accounts_payable")],
            charts=["Scorecard chart <code>bank</code>, large (Currency).",
                    "Scorecard charts <code>ap</code>, <code>ar</code> and <code>cash_after_payables</code> "
                    "(Currency), <code>cash_to_ap</code> (Number, 2 decimals)."],
            watch="The balance sheet is <b>Accrual</b> and the P&amp;L is <b>Cash</b>, so don't divide one by "
                  "the other. Payables equal the A/P aging vendor total to the dollar.")
        vend = d["vendors"]
        out[f"{key}-vendors"] = sheet(
            c, d, title="Payables by vendor", question="Who do we owe, and how concentrated is it?",
            kinds=["ap", "bs"], asof=a_asof, card_sql=[("Payables by vendor card", VENDOR_SQL)], looker="vendors",
            refs=[("Vendors with a balance", f"{len(vend)}", "COUNT(*) at the latest report_date"),
                  ("Total payables", money(sum(v["balance"] for v in vend)), "SUM(total)"),
                  ("Balance sheet payables", money(s["ap"]), "total_accounts_payable, must match")],
            extra='<h3 style="margin:22px 0 10px">Every vendor</h3>' + table(
                ["Vendor", "Balance", "Share"], [[v["vendor"], money(v["balance"]), pct(v["share"])] for v in vend]),
            charts=["Bar chart, horizontal: dimension <code>vendor</code>, metric <code>balance</code>, "
                    "sorted by balance descending, 5 bars.",
                    "Optional table: <code>vendor</code>, <code>balance</code>, <code>share</code> (Percent)."],
            watch=esc(c["vendor_watch"]))
        out[f"{key}-trend"] = sheet(
            c, d, title="Income YTD by week", question="Is year-to-date income growing at the pace we expect?",
            kinds=["pnl", "bs"], asof=p_asof, card_sql=[("Income trend card", WEEKLY_SQL)], looker="trend",
            refs=[(r["report_date"].isoformat(), money(r["income_ytd"]), "total_income") for r in d["weekly"]],
            charts=["Time series: dimension <code>report_date</code> (Date), metric <code>income_ytd</code>. "
                    "The card samples every 7th day; Looker can plot every day.",
                    "Optional second series <code>bank</code> on the right axis."],
            watch=f'Year to date resets on 1 January, so the line drops to zero then. Snapshots start '
                  f'{h["pnl"]["first"]}; nothing earlier is in BigQuery.')
        last = f["last_run"].astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        out[f"{key}-fresh"] = sheet(
            c, d, title="Data freshness", question="Did last night's load run, and is it reliable?",
            kinds=["aud"], asof=last, card_sql=[("Freshness card", FRESH_SQL)], looker="runs",
            refs=[("Last load", last, "MAX(run_at)"),
                  ("Loads OK, 30 days", f'{f["ok"]}/{f["runs"]}', "COUNTIF(status = 'SUCCESS') / COUNT(*)")],
            charts=["Scorecard chart <code>run_at</code>, aggregation Max (Date hour).",
                    "Table: <code>run_at</code>, <code>status</code>, <code>error_message</code>, 10 rows."],
            watch=f'A last load older than about 26 hours means the {esc(c["at"])} run did not land.')
        if "inv" in c:
            i = d["invoices"]
            last_inv = i["last_invoice"].isoformat() if i["last_invoice"] else "none"
            out[f"{key}-invoices"] = sheet(
                c, d, title="Invoices on file", question="What have we invoiced, and what is still open?",
                kinds=["inv"], asof=last_inv, looker="invoices",
                card_sql=[("Invoice totals", INVOICE_SQL), ("Top 3 customers", INVOICE_CUSTOMER_SQL)],
                refs=[("Invoices", f'{i["invoices"]:,}', "COUNT(*)"),
                      ("Billed, all time", money(i["billed"]), "SUM(total_amount)"),
                      ("Open balance", money(i["open_balance"]), "SUM(balance)"),
                      ("Last invoice", last_inv, "MAX(txn_date)")]
                     + [(r["customer_name"], money(r["billed"]), "SUM(total_amount) for the customer")
                        for r in d["customers"]],
                charts=["Scorecard charts: Record Count, SUM <code>total_amount</code>, SUM <code>balance</code>.",
                        "Bar chart: dimension <code>customer_name</code>, metric SUM <code>total_amount</code>, 3 bars."],
                watch=esc(c["invoice_watch"]))
    return out


# ---------------------------------------------------------------- health + reference

def health_view(fleet: list[dict]) -> str:
    """Fleet health from the audit tables at build time; the prose panels are dated (HEALTH_ASOF)."""
    runs = sum(r["runs"] for r in fleet)
    ok = sum(r["ok"] for r in fleet)
    failed = sum(r["failed"] for r in fleet)
    stats = [(f"{runs}", "pipeline runs, last 30 days"),
             (f"{ok / runs:.1%}" if runs else "n/a", f"SUCCESS ({ok} of {runs})"),
             (f"{failed}", "FAILED runs"),
             (f"{runs - ok - failed}", "PARTIAL runs"),
             (f"{len(fleet)}", "pipelines, 6 companies"),
             (f"{sum(1 for r in fleet if r['runs'] == 0)}", "not run yet")]
    strip = "".join(f'<div class="stat"><b>{esc(b)}</b><span>{esc(s)}</span></div>' for b, s in stats)

    def last(r):
        return r["last_run"].astimezone(timezone.utc).strftime("%m-%d %H:%M UTC") if r["last_run"] else "no run yet"

    fleet_tbl = table(
        ["Pipeline", "Cloud Run service", "Scheduler job", "Nightly (MT)", "Last run", "30d OK", "Token rotated", "Audit table"],
        [[r["label"], f'<code>{esc(r["service"])}</code>', f'<code>{esc(r["job"])}</code>', r["at"], last(r),
          f'{r["ok"]}/{r["runs"]}', f'{r["rotated"]}', f'<code>{esc(r["table"])}</code>'] for r in fleet], {1, 2, 7})

    layout = f"""<div class="panel"><h3>Layout {pill("ok", "one project per client")}</h3><ul class="plain">
<li><b>Every client has its own Google Cloud project</b> (since 2026-11-19): <code>pcsdatalake</code>, <code>qsmdatalake</code>, <code>kayadatalake</code>, <code>odfdatalake</code>, <code>shipcdatalake</code>, <code>sclogisticsdatalake</code>; the monitor runs in <code>parasolpipelines</code>. Access to one client shows nothing of another.</li>
<li><b>Code reaches Cloud Run only through GitHub Actions</b> on merged PRs (since 2026-11-17), with a daily drift check against <code>deploy/services.json</code> and <code>deploy/schedules.json</code>.</li>
<li><b>The old copies in <code>parasoldatalake</code> stopped updating</b> when each client moved and are dropped from 2026-12-18. Anything still reading them shows stale numbers.</li>
</ul></div>"""

    new = f"""<div class="panel"><h3>New on 2026-12-11 {pill("warn", "first nights")}</h3><ul class="plain">
<li><b>Ship Central</b> (realm 1217016030) and <b>SC Logistics</b> (realm 9341453833942795) were added, both in the ShipCentral Folder, each with invoice sync and reports: both invoice their customers (4,501 and 1,417 invoices in 2026).</li>
<li><b>Their history starts on 2026-12-11.</b> QuickBooks reports are stored as one daily snapshot, so the trend cards fill in night by night; the invoice mirrors hold every invoice from day one.</li>
<li><b>Runbook used:</b> <code>docs/NEW_CLIENT.md</code> in quickbooks-to-biquery (<code>migrate.py setup</code>, <code>restore_qbo_token.py --store-client-pair</code>, the survey, a PR, then <code>migrate.py launch</code>).</li>
</ul></div>"""

    return f"""<div class="ref">
<div class="block"><h2>Project health</h2>
<p class="lede">Figures from each pipeline's audit table at build time; the panels are as of {esc(HEALTH_ASOF)}. The 23:00 MT <code>pipeline-monitor</code> emails if any pipeline is more than 26 hours stale.</p>
<div class="stats" style="margin:0">{strip}</div></div>
<div class="two">{layout}{new}</div>
<div class="block"><h2>Fleet</h2>{fleet_tbl}</div>
</div>"""


def reference_view() -> str:
    arch = """<div class="diagram"><pre class="mermaid">flowchart LR
  Intuit["Intuit QuickBooks Online&lt;br/&gt;6 companies, own app each"]
  GH["GitHub Actions&lt;br/&gt;deploy on merged PR, daily drift check"]
  subgraph P["One Google Cloud project per client"]
    SM["Secret Manager&lt;br/&gt;client id, secret, refresh token"]
    Sch["Cloud Scheduler&lt;br/&gt;Mountain Time, 30 min apart"]
    Svc["Cloud Run&lt;br/&gt;invoice sync + reports"]
    BQ[("BigQuery&lt;br/&gt;&lt;client&gt;_quickbooks_prod")]
  end
  MD[("Marketing Dashboard&lt;br/&gt;Kaya views")]
  Mon["pipeline-monitor&lt;br/&gt;parasolpipelines, 23:00 MT"]
  Mail["SendGrid emails"]
  Board["Scorecards: this tab, Looker Studio"]
  GH --&gt; Svc
  Sch --&gt; Svc
  Intuit --&gt; Svc
  SM &lt;--&gt;|"read token, write rotated token first"| Svc
  Svc --&gt; BQ
  BQ --&gt; MD
  BQ --&gt; Board
  MD --&gt; Board
  BQ --&gt;|"audit tables"| Mon
  Mon --&gt; Mail
  Svc --&gt; Mail</pre></div>"""

    facts = """<dl class="kv">
<dt>What it is</dt><dd>Nightly pipelines that copy six companies' QuickBooks Online data into BigQuery: invoices, plus profit and loss, balance sheet and aging reports.</dd>
<dt>Cloud projects</dt><dd>One per client (table below), region <code>us-central1</code>; datasets are multi-region <code>US</code>. The monitor is in <code>parasolpipelines</code>. <code>parasoldatalake</code> keeps only the CI identity and the backup bucket.</dd>
<dt>Repo</dt><dd>GitHub <code>Parasol-Group-Inc/quickbooks-to-biquery</code>. Changes go branch → PR → merge; the merge deploys. Nobody runs <code>gcloud run deploy</code>.</dd>
<dt>Config</dt><dd><code>deploy/services.json</code> (every service's env vars, account, memory, timeout) and <code>deploy/schedules.json</code> (every job). Both are in Git, checked by tests and the daily drift check.</dd>
<dt>Code</dt><dd>Two company-neutral modules serve every client: <code>qbo_invoice_sync.py</code> and <code>qbo_reports.py</code>, plus <code>pipeline_monitor.py</code>. A new client is configuration, never a forked module.</dd>
<dt>Email</dt><dd>SendGrid to emilio.dominguez@, jennilyn.tockstein@ and marketing@ parasolgroupinc.com, after every run.</dd>
<dt>Service defaults</dt><dd>512Mi, one instance, one request at a time (a retry can never refresh a token twice in parallel), runtime account <code>qbo-runtime@&lt;project&gt;</code>, invoked by <code>qbo-invoker@&lt;project&gt;</code>.</dd>
</dl>"""

    clients = table(
        ["Company", "Project", "Pipelines (MT)", "Revenue lives in", "DAYS_BACK", "Live since"],
        [
            ["PCS - Premium Container Supply", "pcsdatalake", "reports 18:00, invoices 22:00", "Invoice", "30 (Jennilyn)", "before 2026-07"],
            ["QSM - Quality Supplement Mfg", "qsmdatalake", "invoices 18:30, reports 20:30", "Invoice", "30 (Jennilyn)", "before 2026-07"],
            ["Kaya Naturals", "kayadatalake", "reports 21:00, invoices 21:30", "SalesReceipt", "0, full mirror", "2026-09-08"],
            ["On Demand Fulfillment", "odfdatalake", "reports 20:00", "Deposit", "n/a", "2026-09-10"],
            ["Ship Central", "shipcdatalake", "reports 19:00, invoices 19:30", "Invoice (4,501 in 2026)", "0, full mirror", "2026-12-11"],
            ["SC Logistics", "sclogisticsdatalake", "invoices 17:30, reports 22:30", "Invoice (1,417 in 2026)", "0, full mirror", "2026-12-11"],
        ])

    invariants = """<ul class="plain">
<li><b>Persist the rotated refresh token before anything else.</b> Intuit invalidates the old one the moment it issues the new one; a failure before the write is a permanent lockout (2026-09-02, six days down).</li>
<li><b>One token, one place.</b> A company's two services share one secret in its own project; their jobs are at least 30 minutes apart, and no secret is ever shared between projects.</li>
<li><b>Never "test" a refresh token.</b> Testing spends it. Only <code>scripts/restore_qbo_token.py</code> stores one, and it stores what Intuit hands back.</li>
<li><b>Survey before building for a new client:</b> <code>python scripts/qbo_entity_survey.py --company KEY --year 2026</code>. Two of six clients record no invoices.</li>
<li><b>The 30-day window and the invoice dedup are stakeholder requirements</b> from Jennilyn, not defaults.</li>
<li><b>Verify against the cloud, not the docs:</b> <code>python deploy/migrate.py status</code>.</li>
</ul>"""

    runbook = """<ol class="steps">
<li>Read the error <i>body</i> first. <code>invalid_client</code> (wrong pair, nothing spent) and <code>invalid_grant</code> (dead token) have different fixes.</li>
<li>Get a fresh authorization code in the Intuit OAuth Playground for that company's app.</li>
<li><code>python scripts/restore_qbo_token.py --secret NAME --realm ID --basic-auth BLOB --auth-code CODE</code>. It finds the client's project, checks the pair first, stores the token Intuit <i>returns</i> and confirms the company name.</li>
<li>Run the job once by hand (<code>gcloud scheduler jobs run JOB --project=PROJECT --location=us-central1</code>) and check its audit row.</li>
</ol>"""

    commands = """<div class="panel"><h3>Everyday commands</h3><pre class="struct">python deploy/migrate.py status            # where every client lives, jobs, tokens
python scripts/pipeline_health.py          # fleet status, flags failures and silence
python -m pytest                           # ~230 tests, no network needed
gh workflow run deploy.yml -f services=NAME -f reason=WHY   # redeploy without a code change</pre></div>"""

    docs = table(
        ["Need", "Document (quickbooks-to-biquery/docs)"],
        [
            ["How a change reaches production", "CICD.md"],
            ["Where each client lives", "MIGRATION.md"],
            ["Adding a client", "NEW_CLIENT.md"],
            ["New developer, access, house rules", "ONBOARDING.md"],
            ["Something lost", "DISASTER_RECOVERY.md"],
            ["Credentials, token mechanics", "CREDENTIAL_HANDOVER.md, TOKENS.md"],
            ["What each client's QBO holds", "CLIENT_REVENUE_PROFILES.md, KAYA_SCORECARD_FINDINGS.md"],
            ["Invoice sync / reports, DDL", "QBO_INVOICE_SYNC.md / QBO_REPORTS.md, TABLE_SCHEMA_*.md"],
            ["Scorecard components and their queries", "SCORECARDS.md"],
            ["Operating guide (page)", '<a href="https://claude.ai/artifact/JDd4bxzqiqx844fnrbx3pD">QuickBooks Pipeline Workflow</a>'],
        ], {1})

    secrets = table(
        ["Company", "Project", "Secrets"],
        [
            ["PCS", "pcsdatalake", "qbo-client-id, qbo-client-secret, qbo-refresh-token"],
            ["QSM", "qsmdatalake", "qsm-qbo-{client-id, client-secret, refresh-token}"],
            ["Kaya", "kayadatalake", "kaya-qbo-{...}"],
            ["ODF", "odfdatalake", "odf-qbo-{...}"],
            ["Ship Central", "shipcdatalake", "shipcentral-qbo-{...}"],
            ["SC Logistics", "sclogisticsdatalake", "sclogistics-qbo-{...}"],
        ])

    return f"""<div class="ref">
<div class="block"><h2>Project reference</h2><p class="lede">Everything needed to understand and operate the QuickBooks to BigQuery project in one place. As of {esc(HEALTH_ASOF)}.</p>{facts}</div>
<div class="block"><h2>Architecture</h2>{arch}</div>
<div class="block"><h2>Clients</h2>{clients}</div>
<div class="two"><div class="block"><h2>Rules that must hold</h2>{invariants}</div><div class="block"><h2>If a token fails: recovery</h2>{runbook}{commands}</div></div>
<div class="two"><div class="block"><h2>Secrets (each in its client's project)</h2>{secrets}</div><div class="block"><h2>Where to read more</h2>{docs}</div></div>
</div>"""


# ---------------------------------------------------------------- assembly

CSS = """
/* QuickBooks tab: reuses the hub's board classes; only the few additions live here */
#s-qbo .fig { cursor: default; } #s-qbo .fig:hover { border-color: var(--line); }
#s-qbo .hbar span { color: var(--ink); } #s-qbo .hbar i { opacity: .55; }
#s-qbo .stage { min-width: 0; } #s-qbo .stage b { overflow-wrap: anywhere; }
#s-qbo .tat i { min-width: 0; font-size: 10.5px; overflow: hidden; }
#s-qbo .panel ul.plain li { line-height: 1.5; }
#s-qbo .panel .btn { cursor: pointer; }
#s-qbo .qv[hidden] { display: none; }
#s-qbo details.how { margin-top: 12px; border-top: 1px solid var(--line); padding-top: 8px; }
#s-qbo details.how summary { cursor: pointer; font-size: 12px; color: var(--mut, inherit); }
#s-qbo details.how pre.code { max-height: 260px; overflow: auto; margin: 4px 0 10px; }
#s-qbo button.lk { margin-top: 12px; background: none; border: 1px solid var(--line); border-radius: 6px;
  padding: 5px 10px; font: inherit; font-size: 12px; color: inherit; cursor: pointer; }
#s-qbo button.lk:hover { border-color: currentColor; }
"""

JS = """
(() => {
  const root = document.getElementById("s-qbo"); if (!root) return;
  const show = k => {
    root.querySelectorAll(".qv").forEach(v => v.hidden = v.dataset.qv !== k);
    root.querySelectorAll("#qbo-seg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.qv === k));
  };
  root.querySelector("#qbo-seg").addEventListener("click", e => { const b = e.target.closest("button"); if (b) show(b.dataset.qv); });
  root.addEventListener("click", e => {
    const b = e.target.closest("[data-copy]"); if (!b) return;
    const pre = b.closest(".codebar").nextElementSibling;
    const done = () => { const t = b.textContent; b.textContent = "Copied"; setTimeout(() => b.textContent = t, 1200); };
    try { navigator.clipboard.writeText(pre.textContent).then(done, () => {}); } catch (err) {}
  });
  show("health");
})();
// Build sheets open in the hub's modal: BUILDERS, code() and the [data-open] handler
// are declared by the hub's main script, which runs after this one.
window.addEventListener("load", () => {
  const el = document.getElementById("qbo-sheets");
  if (!el || typeof BUILDERS === "undefined") return;
  const S = JSON.parse(el.textContent);
  const part = p => p.q ? code(p.q, "sql", p.p) : p.h;
  BUILDERS.qbo = id => S[id] && { title: S[id].title, sub: S[id].sub,
    tabs: S[id].tabs.map(([label, parts]) => [label, () => parts.map(part).join("")]) };
});
"""


ATLAS = Path(__file__).resolve().parents[2] / "docs" / "hub" / "qbo_atlas.html"


# Fit the iframe to the atlas once it is visible. It loads inside a hidden sub-tab, where it measures
# ~0 px, so a one-time fit on load collapsed it to a sliver (2026-12-11). Re-fit whenever its width
# changes (hidden -> shown, window resize); only width, since its own height change would loop.
ATLAS_FIT = ("var f=this,w=-1,fit=function(){try{var W=f.offsetWidth;if(!W||W===w)return;w=W;"
             "var h=f.contentDocument.documentElement.scrollHeight;if(h>200)f.style.height=(h+24)+'px'}"
             "catch(e){}};fit();if(window.ResizeObserver)new ResizeObserver(fit).observe(f)")


def atlas_view() -> str:
    """The six-diagram QBO Pipeline Atlas. It is a complete page with its own styles, so it goes in an
    iframe (srcdoc): its CSS cannot leak into the hub and the hub's cannot break it."""
    page = ATLAS.read_text(encoding="utf-8")
    return ('<div class="ref"><div class="block">'
            '<p class="lede">The whole QuickBooks system in six diagrams: fleet topology, credential boundaries, '
            'the token-rotation window, the 24-hour reuse timeline, truncate against MERGE, and Kaya\'s views. '
            'Source: <code>docs/hub/qbo_atlas.html</code>.</p>'
            f'<iframe title="QBO Pipeline Atlas" sandbox="allow-same-origin" srcdoc="{html.escape(page, quote=True)}" '
            'style="width:100%;height:900px;border:1px solid var(--line);border-radius:8px;background:#fff" '
            f'onload="{ATLAS_FIT}"></iframe>'
            '</div></div>')


def render_tab(data: dict) -> str:
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    legend = '<div class="legend"><span class="lf">Read with care</span></div>'
    boards = []
    for key, c in CLIENTS.items():
        lede = (f'Scorecard for {esc(c["name"])}. {esc(c["lede"])} Figures are live from BigQuery as of {built}. '
                'Every card has a <b>Build sheet</b> (tables, columns, SQL, reference amounts, Looker Studio steps) '
                'and a <b>Get it from BigQuery</b> drawer.')
        boards.append((key, f'{c["short"]} scorecard',
                       f'<div class="ref"><div class="block"><p class="lede">{lede}</p>{legend}{client_board(key, data[key])}</div></div>'))
    views = [("health", "Health", health_view(data["fleet"])),
             ("refresh", "Refresh monthly", qbo_refresh.view())] + boards + [
        ("ref", "Project reference", reference_view()),
        ("atlas", "Pipeline atlas", atlas_view()),
    ]
    seg = "".join(f'<button data-qv="{k}" aria-pressed="false">{esc(l)}</button>' for k, l, _ in views)
    body = "".join(f'<div class="qv" data-qv="{k}" hidden>{h}</div>' for k, _, h in views)
    sheets_json = json.dumps(sheets(data), default=str).replace("</", "<\\/")
    return (f'{START}<style>{CSS}{qbo_refresh.CSS}</style>'
            f'<section id="s-qbo" data-tab="qbo" hidden>'
            f'<div class="vb-tools" style="margin-bottom:16px"><div class="seg" id="qbo-seg">{seg}</div></div>'
            f'{body}</section>'
            f'<script type="application/json" id="qbo-sheets">{sheets_json}</script>'
            f'<script>{JS}</script><script>{qbo_refresh.js()}</script>{END}')


def inject(page: str, tab: str) -> str:
    if START in page:
        page = re.sub(re.escape(START) + ".*?" + re.escape(END) + "\n?", lambda m: "", page, flags=re.S)
        page = page.replace('["qbo", "QuickBooks", ""], ', "").replace(
            '  $("#stats").hidden = k === "qbo";\n', "")
    anchor = '  <section id="s-history"'
    for needle in (anchor, '["platform", "Schedules & probe", ""]', '  $("#q").disabled = '):
        if page.count(needle) != 1:
            sys.exit(f"hub page changed shape: expected exactly one {needle!r}, found {page.count(needle)}")
    page = page.replace(anchor, tab + "\n" + anchor)
    page = page.replace('["platform", "Schedules & probe", ""]', '["platform", "Schedules & probe", ""], ["qbo", "QuickBooks", ""]')
    page = page.replace('  $("#q").disabled = ', '  $("#stats").hidden = k === "qbo";\n  $("#q").disabled = ')
    return page


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", required=True, help="the hub page's HTML")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    client = bigquery.Client(project=BQ_PROJECT)
    data = gather(client)
    with open(args.hub, encoding="utf-8") as fh:
        page = fh.read()
    page = inject(page, render_tab(data))
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(f"wrote {args.out} ({len(page):,} bytes)")


if __name__ == "__main__":
    main()
