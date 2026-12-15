# Reports List — Production

> **2026-11-06:** every production report here (blending, encap, labeling, packaging daily, weekly update, monthly by workcenter group, FPY, job schedule metrics, approaching MSL) now reads `part_production_current` instead of `raw_Part_v_Production`: the same records, plus Plex's production screens while ODBC is frozen (OPEN_ITEMS D30, `docs/reports/part_production_current.md`).

Source file: `Reports List - Production.csv`. Columns: Report Name,
Source, Function, Users, Link, Priority, Plex Report Equiv.

> **2026-08-22:** `reports/work_orders.yaml` — the report config backing
> every "Built"/"Deployed" row below — was promoted from test-only to the
> production GCS path (`terraform apply`; prod config had been stale since
> 2026-08-21). All of these reports go out for real on the next scheduled
> prod run, not just PlexTest.

This tab has the heaviest overlap with [`spreadsheets/`](../spreadsheets/) —
most rows here already have (or now have) their own detail doc there.

| Report | Source | Status | Notes |
|---|---|---|---|
| MFG Job Schedule | Google Sheet | ✅ Already built | See `spreadsheets/mfg_job_schedule.md` |
| Encap Daily Report | Google Sheet | ✅ Deployed (prod+test) 2026-08-21 (Actual + Employee + Scrap), 0 rows (benign) · **2026-09-24: scrap was always 0** (views tested `Rejected = -1`; real Plex writes 1) — fixed to `!= 0`, see `docs/SCORECARD_SANDBOX_FINDINGS.md` | Built as `encap_daily_report` (`work_orders.yaml`) on `Part_v_Production`, filtered `Workcenter_Group = 'Encapsulating'`. Rebuilt same day from an initial `Part_v_Cell_Production` attempt — see verdict below. 0 rows because no real job on this tenant has run yet, confirmed via Plex UI, not a schema problem. Planned Hours/Start-Up-Stop/true attendance not built — no Plex analog found. See `spreadsheets/encap_daily_report.md`. |
| Packaging Daily Report | Google Sheet | ✅ Deployed (prod+test) 2026-08-21 (Actual + Employee + Scrap), 0 rows (benign), decided Bottling mapping · **2026-09-24: scrap was always 0** (views tested `Rejected = -1`; real Plex writes 1) — fixed to `!= 0`, see `docs/SCORECARD_SANDBOX_FINDINGS.md` · **2026-10-22: Bottling 9-parts excluded** (double credit for the 5 part, Jennilyn; bulk cases 9xxxx-BK still count) · **2026-10-30:** from 1 Nov Bottling 9-parts count (Jennilyn removed their 5-part BOMs); earlier dates keep the drop; `*_9part_with_5_bom_qty` shows possible double credit · **2026-11-13: Bottling 9-parts with an active 5-part BOM line dropped again at any date** (Jennilyn, D27; 11,500 units in November) | Built as `packaging_daily_report`, filtered `Workcenter_Group = 'Bottling'` — "Packaging" isn't a Plex workcenter group at all (it's a Department code and a separate Part_Group), but the sheet's own lines match the Bottling roster almost exactly. See `spreadsheets/packaging_daily_report.md`. |
| Labeling Daily Report | Google Sheet | ✅ Deployed (prod+test) 2026-08-21 (Actual + Employee + Scrap), 0 rows (benign) · **2026-09-24: scrap was always 0** (views tested `Rejected = -1`; real Plex writes 1) — fixed to `!= 0`, see `docs/SCORECARD_SANDBOX_FINDINGS.md` | Built as `labeling_daily_report`, filtered `Workcenter_Group = 'Labeling'` — direct match to the sheet's own Line 1-6 numbering. See `spreadsheets/labeling_daily_report.md`. |
| Blending Daily Report | Google Sheet | ✅ Deployed (prod+test) 2026-08-21 (Actual + Employee + Scrap), 0 rows (benign) · **2026-09-24: scrap was always 0** (views tested `Rejected = -1`; real Plex writes 1) — fixed to `!= 0`, see `docs/SCORECARD_SANDBOX_FINDINGS.md` | Built as `blending_daily_report`, filtered `Workcenter_Group IN ('Blending', 'Pre-Weigh')` (the sheet's grid needs both). See `spreadsheets/blending_daily_report.md`. |
| Work Center OEE (daily) | Request (Jennilyn to Conperio, 12-02 / 12-07) | 🛠 Scaffolded 2026-12-14 (draft): Plex-only OEE from status log hours, production and standard rates; `Part_v_Workcenter_Status` extracted | Built as `workcenter_oee_daily_report` (work_orders). A&O machine data would make the hours automatic: `deploy/ao_ingest/` (not deployed). See `docs/reports/workcenter_oee_daily_report.md`. |
| Bottling Job Schedule | Google Sheet | ✅ Built 2026-08-22 | Sibling of MFG Job Schedule, bottling-specific. Built as `bottling_job_schedule_report`, 9th `bq_view` on `work_orders.yaml`, filtered `Workcenter_Group = 'Bottling'`. See `spreadsheets/bottling_job_schedule.md` |
| Bottling open jobs with orders | Jennilyn (hand-made view) | 🛠 Scaffolded 2026-10-26 as `bottling_job_open_with_orders_report`; view SQL was never uploaded (Terraform object missing, runs PARTIAL), fixed on `dev` 2026-10-27, deploy pending | Job_Distribution is empty in Plex; links via Sales_v_Release_Job (direct) and BOM (suggested). See `docs/reports/bottling_job_open_with_orders_report.md` |
| Weekly Production Update | Google Sheet | 🚧 Partially built 2026-08-26 · **2026-10-22: Bottling 9-parts excluded** (double credit; bulk cases 9xxxx-BK still count) · **2026-11-13: fixed missing records** (department via Job_Op missed 2,575 November records; now the record's own workcenter) and 5/9 parts dropped again (D27) | Real content received (Capacity + Goals tabs). Built `weekly_production_update_report`: Actual WTD/MTD quantity by department (Encap/Bottling/Labeling/Printing — first report to cover Printing) + % of month complete. Goal/% of Goal and the Capacity tab deliberately unbuilt (no Plex source / no confirmed formula) — see `spreadsheets/weekly_production_update.md`. Users: "Mark, Nick, Chris" |
| Rolling TAT Report | NetSuite + GSheet | ✅ Deployed — **repointed 2026-09-22, now carrying real records** · **2026-09-24: work-day TAT added** — met/missed now judged in work days, matching the standards | Same underlying concept as mapping-doc #70 "Turn Around Time Report - Rolling". Built as `quality_turnaround_time_report` (bq_view on `quality_nonconformance.yaml`). It read the classic `Quality_v_Problem` table until 2026-09-22 and was empty the whole time — Vox records on the UX screen, which writes `Quality_v_Problem_2`; repointed, and returning 22 records. It now publishes **both** clocks (`turnaround_days` from Problem_Date and `turnaround_days_from_recorded` from Recorded_Date) plus `reporting_lag_days` and `closed_on_time`, so the Problem-vs-Entered question no longer has to be answered before the report is usable — but somebody still has to say which one Vox's Performance/Bonus standards were set against. Only 2 of 22 records are closed, and both closed dates are in the future, so there is no trustworthy average yet. |
| Monthly TAT Report | NetSuite + GSheet | ✅ Deployed, best-criteria — needs data-scientist input | Same build as Rolling TAT above — the view also exposes a `closed_month` column for calendar-month grouping. Same GSheet-coverage caveat applies. |
| Audit - Part Info and Routing | Plex stored procedure (SQL Dev Environment, Shannon Hadley) | ✅ Live in prod 2026-10-19 (`part_routing` pipeline, PlexProd) | Rebuilt as `part_info_routing_report` on its own pipeline `reports/part_routing.yaml`. The procedure's 14-table join runs in BigQuery, and `Part_v_Approved_Workcenter` (~65k rows) is pulled in keyset pages. See `docs/reports/part_info_routing_report.md`. Next of three: the `wContainerType` variant, then Item List with Shelf Life. |
| Audit - Part Info and Routing (Container Types) | Plex stored procedure `Audit - Part_Info_and_Routing_wContainerType` (Shannon Hadley) | ✅ Live in prod 2026-10-19 (`part_routing` pipeline, PlexProd) | Second view on the `part_routing` pipeline, `part_info_routing_container_report`. It reuses every raw table report 1 pulls, plus `Part_v_Part_Operation_Approved_Container` (paged) and `Part_v_Container_Type`. On PlexTest: 32,482 rows over 15,676 shippable operations, and 8,131 primary containers, matching Plex's own count. Adds pack quantity per container. See `docs/reports/part_info_routing_container_report.md`. |
| Vox Nutrition Item List with Shelf Life Details | Plex SQL Development Environment query (azancolli, 2025-04-02) | ✅ Live in prod 2026-10-19 (`part_routing` pipeline, PlexProd) | Third view on `part_routing`, `part_shelf_life_report`. It adds `Part_v_Part_Shelf_Life` (35,342 rows, paged) and `Part_v_Shelf_Life_Type`. On PlexTest it covers all 15,701 parts, and **28 have no shelf life**; flag column `shelf_life_missing`. See `docs/reports/part_shelf_life_report.md`. |
| Vox \| RUSH Open Sos | NetSuite | ✅ Built 2026-08-21, unblocked by screenshots | Reconsidered after seeing the real search criteria ("ATL \| RUSH Open SOs"): not a `Sales_v_Priority` lookup (that lead was a dead end, 0 rows live) — it's a `Memo (Main) contains RUSH` text filter, confirmed by a real order's Memo. Built as `sales_orders_rush_open_report` (`sales_orders.yaml`), filtering `UPPER(Sales_v_PO.Note) LIKE '%RUSH%'`. See `reports-list/sales.md` (same report, listed there as "One for Rush orders") and the SQL file header for the remaining "Billed" status gap and unconfirmed Note-field convention caveat. |
| **Labeling l Open WO: Results** | NetSuite | ✅ **Rebuilt Plex-native** (qty filled 2026-10-29) | Reconsidered 2026-08-11 after seeing its actual NetSuite criteria (Type=Work Order, Status IN Released/In Process, Item:Class=Labeling) — the underlying question ("which jobs are open and need labeling") maps directly to Plex's own Job/Job_Op + Workcenter data. Built as `labeling_open_work_orders_report`, a 3rd `bq_view` on the existing `work_orders` pipeline — no NetSuite access needed at all. See below and `reports/sql/labeling_open_work_orders_view.sql`. |
| Printing Open Work Orders | NetSuite | ✅ Built (qty filled 2026-10-29) | Listed on `reports-list/sales.md` (not this tab), but conceptually a Production report — same pattern as Labeling above, workcenter `'Printing%'`. Built as `printing_open_work_orders_report`, 4th `bq_view` on `work_orders.yaml`. |

## "Labeling | Open WO: Results" — reconsidered, not out of scope

Initially marked NetSuite-native and out of scope. A screenshot of the
actual saved-search criteria changed that: `Type = Work Order`,
`Status IN (Released, In Process)`, `Main Line = true`, `Item:Name NOT
CONTAINS 'lot traced'`, `Item:Class = Labeling`. The business question
underneath — "which jobs are open and need labeling" — doesn't require
NetSuite at all; Plex already tracks job status and workcenter assignment
independently.

**What made this buildable:** querying the `raw_Part_v_Workcenter` and
`raw_Part_v_Job_Status` tables already sitting in BigQuery from earlier
test runs (no new Plex query needed) surfaced the **full live workcenter
roster** for this tenant — confirming names that were previously only
tree-guessed or partially seen:

`Blend 2-5` (Batch), `Bottling Line 1-6` (Primary), `Bulk Room` (Primary),
`Encapsulation 1-10` (Primary), `First 48 #1` (Primary), `Label Approval` /
`Label Design` (Simplified — artwork approval, a *different* step from
physical labeling), `Labeling Line 1-6` (Primary), `Liquid Line`
(Primary), `Manufacture Rework` (Batch), `Powder Line` (Simplified),
`Pre-Weigh Planning` / `Preweigh 1-3` (Batch), `Printing` (Primary), `Roll
Compaction` (Batch).

And confirmed `Job_Status` values: `New`, `Production`, `Completed`,
`Hold`, `Cancelled`, `Scheduled` — each with proper
`Completed_Status`/`Cancelled_Status`/`Hold_Status` boolean flags, so
"open" can be expressed as the inverse of those three rather than a
brittle text match.

**This resolves the previously-flagged gap** in
`spreadsheets/mfg_job_schedule.md` and `spreadsheets/plex_production_yield_reference.md`
("Encap-style workcenter naming has zero live evidence") — see those docs'
updated notes.

**What's still an open gap, not guessed:** NetSuite's `Item:Name NOT
CONTAINS 'lot traced'` exclusion has no confirmed Plex equivalent and was
deliberately left out of the SQL rather than approximated. The
Released/In-Process → Scheduled/Production status mapping is inferred by
concept, not NetSuite-confirmed.

## Overall Production Yield verdict

See `spreadsheets/plex_production_yield_reference.md` for the full
analysis. Short version: the "Plex Report Equiv" column's claim that
Production Yield (ActionKey 7346) covers these 4 Daily Reports doesn't
hold up once the real templates are compared — Production Yield is a
per-container weighing/variance report, these are daily per-line
goal-vs-actual output logs with operator/attendance tracking that
Production Yield has no analog for at all. A better (still unconfirmed)
lead for the "Actual" output number is aggregating `Part_v_Job_Op`/
`Part_v_Cell_Production.Quantity` by date + workcenter.

**Update 2026-08-21 — that lead is now much stronger, not just
unconfirmed.** A screenshot of Plex's own "Daily Shifts" UI report shows
exactly this rollup already exists natively: grouped by
Manager/Department/Workcenter/Part/date, with **Planned Production Hours,
Parts Produced, Parts Scrapped, Scrap Rate, Earned/Actual Machine Hours,
Efficiency, Utilization, OEE, Earned/Actual Labor Hours, Labor
Efficiency** — i.e. exactly the goal-vs-actual-output-plus-attendance shape
these 4 reports need, that Production Yield never had. Structural
evidence this is buildable from confirmed-live views: `Part_v_Job_Op` +
`Part_v_Cell_Production` (Quantity, Production_Date, Job_Op_Key — schema
confirmed) + `Part_v_Workcenter` (`Workcenter_Group`/`Department_No`,
already extracted but unused) + `Common_v_Department` (not yet extracted).
`Workcenter_Group` also gives a cleaner per-report filter than the
`wc.Name LIKE 'Labeling Line%'` text pattern already used elsewhere:
confirmed live groups are Blending, Bottling, Encapsulating, Labeling,
Pre-Weigh, Preparation, Printing, Rework, Scheduling — which maps cleanly
to Blending/Labeling/Bottling Daily Reports; Packaging has no matching
workcenter group of its own (it's a Department code `PACK` and a separate
`Part_Group` value instead) — **decided** to map it onto `Workcenter_Group
= 'Bottling'` since the sheet's own line names match that roster almost
exactly. See `catalog/plex_catalog_index.md`'s 2026-08-21 confirmed-values
section for the full column/value detail.

**Built 2026-08-21** — all 4 reports now have an `Actual`-quantity bq_view
(`encap_daily_report`, `blending_daily_report`, `labeling_daily_report`,
`packaging_daily_report`, all in `work_orders.yaml`), aggregating
production quantity by production date + workcenter within each report's
`Workcenter_Group` filter.

**Corrected same day: rebuilt on `Part_v_Production`, not
`Part_v_Cell_Production`.** First deploy to test came back 0 rows on all 4;
investigating via live Plex screenshots (Job Manager, Job Detail, Job
Routing, Job Production report) showed the real cause was benign — all 16
real jobs on this tenant were freshly created that same morning with 0
actual hours logged, so of course any production-log table was empty, not
a schema/tracking-mode problem. But that investigation also surfaced a
real correction: Plex's own **"Job Production" UI report** (columns Job
No/Part No/Rev/Op No/Tracking No/Last Operation Completed/Workcenter/
**Employee**/Record Date/**Shift**/Quantity, confirmed live by Emilio)
matches `Part_v_Production` field-for-field (`Record_By`, `Report_Shift`,
`Record_Date`, `Workcenter_Key`, `Job_Op_Key`, `Quantity`, `Rejected`) —
`Part_v_Cell_Production` has no Employee/Shift/Rejected columns at all and
was the wrong table. Rebuilt all 4 views on `Part_v_Production`, which
also resolves 2 of the 3 "no Plex analog" gaps from this morning:
`employee_count`/`employees` (Record_By → Personnel_v_Employee, same
INFERRED-join pattern already used for Job_Op.Started_By/Completed_By) and
`scrap_qty` (a genuine `Rejected` flag). Still not built: Planned
Production Hours, Start-Up/Stop times, and a true Call-Outs/OFF roster —
`employee_count` shows who logged production, not who was scheduled/absent,
so it doesn't answer attendance on its own.

**Deployed to test 2026-08-21 (post-correction) — all 4 views create
cleanly, still 0 rows**, for the same benign reason: `raw_Part_v_Production`
also came back 0 rows, because none of the 16 real jobs have run yet. This
is now well-understood, not an open question — recheck once this tenant's
jobs actually move past `Scheduled`.

**2026-08-24/25 incident, resolved 2026-08-26.** A missing `SAFE_CAST` on
the `Job_Op -> Job -> Part` joins (present in test but missed in the
original build) broke view creation in `PlexProd` for all 4 reports —
caught by a real "PARTIAL PRODUCTION" email. Fixed and pushed 2026-08-24
(`5897a2c`), verified fixed on `PlexTest` 2026-08-25, but `PlexProd` still
had no views at all since the prod job hadn't re-run. Manually ran
`plex-etl-work-orders` in prod 2026-08-26 and confirmed all 4 views now
exist and are queryable in `PlexProd` — incident closed. Still 0 rows
everywhere: `raw_Part_v_Job`/`raw_Part_v_Job_Op`/`raw_Part_v_Production`
are all confirmed still empty on the real Plex prod host as of this check.

**2026-08-26 — MFG Job Schedule's "Inventory Availability" sub-tab
partially built.** The 3 columns with a confirmed Plex source
(Description, Quantity On Hand, On Order) are now deployed as
`mfg_job_schedule_inventory_availability_report`, a 3rd `bq_view` on the
existing `part_on_hand_inventory.yaml` pipeline — no new extraction,
reuses the already-deployed on-hand and open-PO reports. The tab's
remaining columns (Reorder Point, Avg Daily, Current QTY Available, % Left,
Days on/to Reorder Point) stay unbuilt — their inputs have no confirmed
Plex source after two full research passes; see
`spreadsheets/mfg_job_schedule_inventory_availability.md`. The other 6
MFG Job Schedule sub-tabs (YTD Gate Stats, FG Testing Pending, YTD List,
Done YTD, Done 2025, 2025 List) remained 🔍 Mapped, not built — their
headline metrics (Yield, Deviation/NC correlation, the "Successful"
composite) were structurally blocked on either a missing Plex FK, a
business-rule definition only Emilio could give, or real (non-empty)
`Part_v_Job`/`Part_v_Job_Op` data to test against.

**2026-08-26 (cont.) — all 6 remaining sub-tabs built, same day.** Two
business-rule calls from Emilio (Successful = 100%/all 3 gates, not
partial credit; rework rows included with an `is_rework` flag, never
dropped) unblocked the business-rule side. The data side turned out to
have moved too: `PlexTest` went from 0 real jobs to 25 sometime this week
— real, non-trivial data to validate against for the first time. Built
`mfg_job_schedule_success_metrics_report` (one continuous view covering
Done YTD/Done 2025/YTD List/2025 List at once — a spreadsheet needs that
4-way split to stay readable, a BigQuery view doesn't), plus
`mfg_job_schedule_fg_testing_pending_report` (thin filter over it) and
`mfg_job_schedule_gate_stats_report` (monthly rollup on top). All 3
deployed via `terraform apply` and verified live against `PlexTest` — job
4 already shows a real, non-zero Yield calculation (429/2000 = 21.5%)
from actual logged production, the first real Yield number this
spreadsheet effort has seen. Still open, unconfirmed by this build:
whether the Yield formula holds for Blending-only jobs (Q2), the
Stock-vs-Custom proxy, and whether "latest approved checksheet" is really
"FG Testing Released" specifically vs. some other QC stage — see
`spreadsheets/mfg_job_schedule_ytd_list.md`'s "Built 2026-08-26" section
for the full caveat list. Not yet re-verified in `PlexProd` — rides the
same `work_orders.yaml` pipeline, will create there on the next scheduled
run rather than a manual trigger (no urgency, unlike the Daily Reports
incident above).
