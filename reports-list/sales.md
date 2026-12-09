# Reports List — Sales

Source file: `Reports List - Sales.csv`. Columns: Report Name, Source,
Function, Users, Link, Priority.

**Almost every row here is a native NetSuite saved search** (`searchid=`
URLs) — ❌ out of scope for this Plex→BigQuery pipeline in the sense that
NetSuite itself isn't a data source this pipeline reads. A 2026-08-14 pass
went through each name individually looking for a real Plex equivalent
(same treatment already given to Supply Chain's rows) — several turned out
to be buildable. See `docs/NETSUITE_REPORT_BUILD_PLAN.md` for the full
confirmation log.

> **2026-08-23:** while generating business-facing docs in `docs/reports/`, found that **Open Quotes** and **Open RMA's** — both listed "Deployed" in this table — had no Cloud Run job, scheduler, or Terraform resource anywhere in the repo, and nothing under their names in the GCS config bucket, despite finished/schema-confirmed SQL. **Fixed same day** — both now have their own Cloud Run job + scheduler pair, deployed via `terraform apply` (18 resources added), and both test runs completed clean. See [`docs/reports/sales_quotes_open_report.md`](../docs/reports/sales_quotes_open_report.md) and [`docs/reports/sales_returns_open_report.md`](../docs/reports/sales_returns_open_report.md).

> **2026-08-22:** `reports/sales_orders.yaml` — the report config backing
> every "Built"/"Deployed" row below — was promoted from test-only to the
> production GCS path (`terraform apply`; prod config had been stale since
> 2026-08-21). All of these reports go out for real on the next scheduled
> prod run, not just PlexTest.

## Built or scaffolded

| Report | Status | Notes |
|---|---|---|
| Pending Approval Orders | ✅ Built | `sales_orders_pending_approval_report` — 2nd/3rd `bq_view` on the live `sales_orders.yaml`, filtered to the confirmed "Pending Sales Approval" status (key 2585). No business-rule guess needed. |
| Orders Pending Approval by Sales Rep | ✅ Built 2026-08-21, decided best-criteria | `sales_orders_pending_approval_by_rep_report` — thin alias view over `sales_orders_pending_approval_report`, decided to be the same underlying data under NetSuite's alternate label rather than a genuinely distinct search. See `docs/archive/NETSUITE_PARITY_OPEN_ITEMS.md`. |
| Printing Open Work Orders | ✅ Built (qty filled 2026-10-29) | `printing_open_work_orders_report` — 4th `bq_view` on `work_orders.yaml`, mirrors the already-deployed `labeling_open_work_orders_report` with workcenter `'Printing%'` instead of `'Labeling Line%'`. Confirmed live workcenter. Conceptually a Production report despite appearing on this tab. |
| Orders Pending Approval by Accounting | ⚠ Deployed, repointed 2026-09-09 — status choice needs confirming · **2026-09-24: dead again, fixed** — Plex split Deposit Review into two statuses; now `LIKE 'DEPOSIT REVIEW%'`, and the rep comes from the order/customer | `sales_orders_pending_accounting_approval_report`. Was filtered to "Pending Payment Review" (key 2638), decided best-criteria 2026-08-21. **Vox deleted that status on 2026-09-09** when they cut the sales-order list from 10 statuses to 7 (2638, 2639 Pending Shipment and 2655 Quote Lost are gone), so the report silently returned 0 rows and would have forever — indistinguishable from "nothing is pending". Repointed to **Deposit Review**, the only accounting-flavoured stage in the new list, matched on the status **name** rather than the key. Now returns 2 real rows. This is the second inference about what "by Accounting" means and the first was wrong within three weeks — **needs Jennilyn to confirm**. |
| Report for orders past 14 days old | ✅ Deployed, decided best-criteria | `sales_orders_aging_report` — open orders with `PO_Date` 14+ days ago. Kept 2026-08-21; revisit with `Sales_v_PO_Change` if this looks wrong once real orders age. |
| Orders over $10k | ✅ Deployed, decided best-criteria | `sales_orders_over_10k_report` — no dollar column exists on the order/line records at all (confirmed live); computed from the same price-join `sales_orders_report` already uses (base-tier price × quantity, summed per order). Excludes tax/freight. Kept 2026-08-21 — the only basis with real data behind it. |
| Orders over 10k bottles | ✅ Deployed, decided best-criteria | `sales_orders_over_10k_bottles_report` — sums total quantity per order regardless of unit. Kept 2026-08-21; revisit once real `Quantity_Unit` values populate and it's clear whether non-bottle units mix into these orders. |
| Open Quotes | ✅ Deployed 2026-08-23, decided 2026-08-21 | `sales_quotes_open_report` (own Cloud Run job + scheduler, 10:00/10:10 PM Mountain prod/test — added via `terraform apply` after the gap below was found). `Open_Quote` confirmed dead (0 on all 8 statuses); built with a status-exclusion proxy. **Decided: Approved now counts as closed** (moving toward becoming an order, not still awaiting a decision) — New/Estimating/Quoted are the only "open" statuses. **First real run failed view creation** (`raw_Sales_v_Quote` empty → all-`STRING`, `_Status`/`Common_v_Customer` real → `INT64`) — fixed with `SAFE_CAST` on both sides of every join/filter, re-verified by directly querying the view. |
| Open RMA's | ✅ Deployed 2026-08-23, decided best-criteria | `sales_returns_open_report` (own Cloud Run job + scheduler, 10:20/10:30 PM Mountain prod/test — added via `terraform apply` after the gap below was found) — clean status-exclusion (not Closed/Cancelled). Kept 2026-08-21 — no live-data conflict to resolve. **First real run failed view creation**, same `STRING`/`INT64` cause as Open Quotes — fixed the same way, re-verified by directly querying the view. |
| Customer List by Sales Rep | ✅ Deployed, decided best-criteria | `sales_customers_by_rep_report` — derives "which customers a rep covers" from per-order rep assignment (`Sales_v_Order_Salesperson`), since Plex has no standing customer→rep assignment field. Kept 2026-08-21. |
| Customer Addresses (ship-to / bill-to) | 🛠 Built 2026-12-09 (Jennilyn's ask), awaiting first run | `customer_addresses_report` — one row per Plex customer address (`Common_v_Customer_Address`, new extraction with `Common_v_Country`). Type = five flags (`is_ship_to`, `is_bill_to`, `is_remit_to`, `is_quote_to`, `is_sold_to`); one address can be several. |
| Revenue per sales rep | ✅ Deployed, decided best-criteria (rep resolution fixed 2026-10-29) | `sales_revenue_by_rep_report` — same price-join computed revenue as the $10k report, grouped by primary rep. Same decision applies. |
| Vox \| RUSH Open Sos / One for Rush orders | ✅ Deployed (prod+test) 2026-08-21, unblocked by screenshots | `sales_orders_rush_open_report` — the earlier `Sales_v_Priority` lead was a dead end (0 rows live); the real NetSuite search ("ATL \| RUSH Open SOs") filters on `Memo (Main) contains RUSH`, a free-text convention, confirmed by a real order (SO0117746, Memo starting "RUSH \| New label review..."). Built as `UPPER(Sales_v_PO.Note) LIKE '%RUSH%'` plus a status exclusion (Closed/Cancelled/Pending Sales Approval). **Test result:** view deploys cleanly, 0 rows on this tenant's 9 real live sales orders — none currently match `RUSH` in `Note`. Inconclusive on a sample this small, not disproven; see the SQL file header for the "Billed" status gap and the unconfirmed Note-field convention caveat. |
| Allocation reports | ✅ Deployed (prod+test) 2026-08-21, decided open-status proxy | `sales_order_allocation_report` — unblocked by a screenshot of the real search ("Vox \| Allocation Report"). Joins `Sales_v_PO → Sales_v_PO_Line → Sales_v_Release → Sales_v_Release_Job → Part_v_Job`. Of NetSuite's 4 sales-order statuses in the filter, only "Pending Fulfillment" is confirmed live — **decided: use the same "not Closed/Cancelled" open-status proxy already used for Open Quotes/RMAs** rather than build on the one narrow match or wait for a data-scientist call. Job side uses the same Completed/Cancelled/Hold-inverse pattern as the Labeling/Printing Open WO reports. **Test deploy caught a real bug:** the view initially failed to create at all — `Sales_v_Release_Job`'s first-ever extraction returned 0 rows, so BigQuery typed all 3 columns as STRING, breaking the join against the already-INT64-typed `Sales_v_Release`/`Part_v_Job`. Fixed with `SAFE_CAST` on both join conditions, redeployed, now creates cleanly. **Still 0 rows** — `raw_Sales_v_Release_Job` itself is empty on this tenant (0 rows) even though `Sales_v_Release` (8 rows) and `Part_v_Job` (16 rows) both have real data, meaning no job is currently linked to a release here. Needs a data-scientist/Vox answer: does this tenant actually populate job-to-release links in Plex? See the SQL file header for the full mapping and the fix note. |

## Still genuinely open (not a criteria question — missing data)

Everything in the table above was decided 2026-08-21 on Emilio's call not
to wait for a data-scientist review — see `docs/archive/NETSUITE_PARITY_OPEN_ITEMS.md`
for the full reasoning per report. Nothing is currently blocked on missing
data on this tab as of 2026-08-21 (the last blocker, Rush orders, was
resolved above).

## No match found — needs the actual NetSuite report or data-scientist input

| Report | What was checked |
|---|---|
| SO's with discounts | `Discount`/`Discount_Rate` columns exist only on `Sales_v_Quote_Part`/`Sales_v_Quote_Price_Cost` (the Quote side) — confirmed live there is no discount column anywhere on `Sales_v_PO`/`Sales_v_PO_Line`, and no `Quote_Key` field links an order back to its originating quote. No reliable join path exists. |
| Inventory consumption | No view or stored procedure matching "consumption" found anywhere in the schema or the 14,350-row stored-procedure catalog. Best unconfirmed lead: aggregating `Part_v_Job_Op` quantities, same lead already used for MFG Job Schedule — not built here since it's speculative, not a real match. |
| Revenue for Vox | Same issue as mapping-doc #21/#54 — too generic to pin to one report or view. |

## Out of scope, no further action

| Report | Notes |
|---|---|
| Work Orders partial buildable (labeling), Orders in Design | Native NetSuite saved searches, not individually investigated this pass (lower priority / no screenshot available) |
| Orders waiting to be completed | **Confirmed unreachable 2026-08-27** — the saved search itself has expired/been removed in NetSuite (Emilio checked live, searchid=3862 no longer resolves). Nothing to investigate — genuinely closed, not a missing-screenshot problem. |
| Available Inventory | NetSuite's own "real-time view of inventory... committed, on hand and in order" — same concept name as `part_on_hand_inventory_report`, already built. Not a gap. |
| Sample Orders (`Sales \| Open Sample Orders (Pending Fulfillment)`) | **Confirmed out of scope 2026-08-26** — Emilio provided the real saved-search criteria screenshot: `Sample Order (Custom Body) = true` AND `Status IN (Partially Fulfilled, Pending Billing/Partially Fulfilled, Pending Fulfillment)` AND `Main Line = true` AND `Type = Sales Order`. `Sample Order` is a raw custom checkbox a person ticks in NetSuite — no formula, no derivation, no Plex analog at all (confirmed: `Sales_v_PO_Type` only has "Blanket"/"Spot Buy", no "Sample"). The 8 real result rows rule out the last plausible proxy too: amounts (`$39.11, $77.42, $54.32, $154.65, $105.25, $0, $0`) aren't a clean "always $0" or fixed-threshold pattern. The Status half of this search *is* Plex-buildable (`Sales_v_PO_Status` key 2073 = "Pending Fulfillment," live-confirmed) — just not paired with the Sample flag, so building "orders pending fulfillment" alone would misrepresent a different, broader report as this one. Genuinely closed, not a missing-screenshot problem. |
| Pending Certificates (`Sales \| Pending Certificates`) | **Confirmed out of scope 2026-08-26** — real saved-search criteria (screenshot): `Main Line = false` (a line-level search, not order-level) AND `Type = Sales Order` AND `Item IN (Certificate of Origin, Certificate of Free Sale)` AND `Admin Task (Custom Body) = false` AND `SO Date Released >= 11/14/2025`. Checked live against the 792 real parts already extracted in `raw_Part_v_Part` (`sales_orders` pipeline) — **zero** named or coded "Certificate": these are NetSuite-only line items, not physical parts Plex tracks at all. `Admin Task` is the same kind of raw manually-ticked custom checkbox as `Sample Order` above — no formula, no Plex correlate. Neither half of this search (the certificate line item, or the task-completion flag) has anywhere to come from in Plex. |
| One for customers who are top/strategic, reports for orders with oos skus, One for SO's with credits applied, One for international customers, One for FBA sellers, Report that lets us type in a product and see all open orders | 💡 Idea, no source yet — marked "Nice to have" with no backing system |
| Design in Monday - NEW | Google Sheet that imports data *from* NetSuite into Monday.com — still fundamentally NetSuite-sourced |
