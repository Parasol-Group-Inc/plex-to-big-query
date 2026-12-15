# Report Catalog

Business-facing documentation for every deployed report in this pipeline — one file per `bq_view`. These are written for the team (product/ops/leadership on ClickUp), not engineers: the code already has comments, and the full technical trail (column-by-column mappings, live-data confirmations, decision history) lives in [`reports-list/`](../../reports-list/), [`spreadsheets/`](../../spreadsheets/), and `docs/*_BUILD_PLAN.md`. A doc here answers "what does this report do for the business, and what should I know before trusting it" — not "how does the SQL work."

**Convention: keep these in sync with the code.** Any change to a report's YAML/SQL gets a matching update to its doc here, in the same commit — same discipline as `CHANGELOG.md`.

**Change probe (2026-10-19).** Every nightly report's YAML gained `probe_mode: auto` and per-table `probe: [...]` columns. That changes *when* a report refreshes, not *what* it contains: a run can now check Plex first and skip when nothing changed. No report doc below needed an update for it. The schedule change itself, from one nightly run to 1 PM / 6 PM / 11 PM probes plus a 4 AM full run, landed in phase 2 stage B, and each doc's **Runs:** line was updated then. See [PROBE_BUILD_PLAN.md](../PROBE_BUILD_PLAN.md).

## Template for a new report doc

```markdown
# {Display Name}

> **Status:** {✅ Built and verified / 🔬 Built, awaiting real-data confirmation / etc.} · **Category:** {Sales/Production/Supply Chain/Quality/Inventory} · **Runs:** {schedule}

## What this tells you

{2-4 plain-language sentences — what business question this answers, who'd look at it}

## Where it fits

{Which reports-list/<dept>.md row or spreadsheets/<name>.md this fulfills — "replaces the manual X sheet," "NetSuite parity for Y saved search," etc.}

## How it's built (high level)

{1 short paragraph, no SQL — what Plex data it pulls and roughly how it's combined/filtered/aggregated, in plain language}

- **Pipeline:** `reports/{yaml}.yaml` → `{bq_view_name}`
- **SQL:** `reports/sql/{file}.sql`

## Flags and open questions

{Bullet list — best-criteria decisions, 0-row caveats, unconfirmed leads, anything a non-engineer reader should be skeptical of. "None known" if genuinely none.}

## More detail

{Link to the full technical doc(s) for anyone who wants the complete history}
```

## Catalog

| Report | Category | Status | Doc |
|---|---|---|---|
| Sales Orders | Sales | ✅ Built | [sales_orders_report.md](sales_orders_report.md) |
| Open Sales Orders | Sales | ✅ Built | [sales_orders_open_report.md](sales_orders_open_report.md) |
| Pending Approval Orders | Sales | ✅ Built | [sales_orders_pending_approval_report.md](sales_orders_pending_approval_report.md) |
| Orders Pending Approval by Sales Rep | Sales | ✅ Built | [sales_orders_pending_approval_by_rep_report.md](sales_orders_pending_approval_by_rep_report.md) |
| Orders Pending Approval by Accounting | Sales | ✅ Built | [sales_orders_pending_accounting_approval_report.md](sales_orders_pending_accounting_approval_report.md) |
| Orders Past 14 Days Old | Sales | ✅ Built | [sales_orders_aging_report.md](sales_orders_aging_report.md) |
| Orders Over $10k | Sales | ✅ Built | [sales_orders_over_10k_report.md](sales_orders_over_10k_report.md) |
| Orders Over 10k Bottles | Sales | ✅ Built | [sales_orders_over_10k_bottles_report.md](sales_orders_over_10k_bottles_report.md) |
| Customer List by Sales Rep | Sales | ✅ Built | [sales_customers_by_rep_report.md](sales_customers_by_rep_report.md) |
| Customer Addresses (ship-to / bill-to) | Sales | 🔬 Built 2026-12-09, awaiting first run | [customer_addresses_report.md](customer_addresses_report.md) |
| Revenue per Sales Rep | Sales | ✅ Built | [sales_revenue_by_rep_report.md](sales_revenue_by_rep_report.md) |
| RUSH Open Sales Orders | Sales | ✅ Built | [sales_orders_rush_open_report.md](sales_orders_rush_open_report.md) |
| Sales Order Allocation | Sales | ✅ Built | [sales_order_allocation_report.md](sales_order_allocation_report.md) |
| Open Quotes | Sales | ✅ Built and deployed 2026-08-23 | [sales_quotes_open_report.md](sales_quotes_open_report.md) |
| Open RMAs | Sales | ✅ Built and deployed 2026-08-23 | [sales_returns_open_report.md](sales_returns_open_report.md) |
| Part Usage by Month (usage per part per month, daily average; plus `part_usage_month_to_date`) | Supply Chain | ✅ Scheduled query + month-to-date view, 2026-11-10 (October backfilled) | [part_usage_monthly.md](part_usage_monthly.md) |
| Data Freshness (which source each report reads, how current) | Operations | ✅ Terraform view, 2026-11-10 | [data_freshness.md](data_freshness.md) |
| Label Design Queue | Sales | ✅ Deployed; Monday push live in prod since the 2026-10-19 cutover (test push paused) | [label_design_report.md](label_design_report.md) |
| Label Design Push Latency | Sales | 🛠 Built 2026-10-20, not deployed yet | [label_design_push_latency.md](label_design_push_latency.md) |
| Work Orders | Production | ✅ Built | [work_orders_report.md](work_orders_report.md) |
| MFG Job Schedule | Production | ✅ Built | [mfg_job_schedule_report.md](mfg_job_schedule_report.md) |
| Labeling \| Open WO: Results | Production | ✅ Built | [labeling_open_work_orders_report.md](labeling_open_work_orders_report.md) |
| Printing Open Work Orders | Production | ✅ Built | [printing_open_work_orders_report.md](printing_open_work_orders_report.md) |
| Encap Daily Report | Production | ✅ Built | [encap_daily_report.md](encap_daily_report.md) |
| Blending Daily Report | Production | ✅ Built | [blending_daily_report.md](blending_daily_report.md) |
| Work Center OEE (daily, Plex) | Production | 🛠 Draft 2026-12-14 | [workcenter_oee_daily_report.md](workcenter_oee_daily_report.md) |
| Labeling Daily Report | Production | ✅ Built | [labeling_daily_report.md](labeling_daily_report.md) |
| Packaging Daily Report | Production | ✅ Built | [packaging_daily_report.md](packaging_daily_report.md) |
| Bottling Job Schedule | Production | ✅ Built | [bottling_job_schedule_report.md](bottling_job_schedule_report.md) |
| Purchasing Open Orders | Supply Chain | ✅ Built | [purchasing_open_orders_report.md](purchasing_open_orders_report.md) |
| Purchase Orders to Approve | Supply Chain | ✅ Built | [purchasing_po_pending_approval_report.md](purchasing_po_pending_approval_report.md) |
| Purchasing Pending Requisitions | Supply Chain | ✅ Built | [purchasing_pending_requisitions_report.md](purchasing_pending_requisitions_report.md) |
| Part Obsolescence | Supply Chain | ✅ Built | [part_obsolescence_report.md](part_obsolescence_report.md) |
| Inventory Activity | Supply Chain | ✅ Built | [inventory_activity_report.md](inventory_activity_report.md) |
| Raw Material Container Status Changes | Quality | ✅ Live 2026-12-02 (18,835 status changes since 10-14) | [raw_material_container_status_changes_report.md](raw_material_container_status_changes_report.md) |
| Part On-Hand Inventory | Supply Chain | ✅ Built and verified against Plex’s Inventory Summary screen | [part_on_hand_inventory_report.md](part_on_hand_inventory_report.md) |
| Inventory Risk Analysis | Supply Chain | ✅ Built | [inventory_risk_analysis_report.md](inventory_risk_analysis_report.md) |
| MFG Job Schedule - Inventory Availability (partial) | Production | ✅ Built and deployed 2026-08-26 | [mfg_job_schedule_inventory_availability_report.md](mfg_job_schedule_inventory_availability_report.md) |
| MFG Job Schedule - Success Metrics (Done/YTD List, unified) | Production | ✅ Built and deployed 2026-08-26 | [mfg_job_schedule_success_metrics_report.md](mfg_job_schedule_success_metrics_report.md) |
| MFG Job Schedule - FG Testing Pending | Production | ✅ Built and deployed 2026-08-26 | [mfg_job_schedule_fg_testing_pending_report.md](mfg_job_schedule_fg_testing_pending_report.md) |
| MFG Job Schedule - YTD Gate Stats | Production | ✅ Built and deployed 2026-08-26 | [mfg_job_schedule_gate_stats_report.md](mfg_job_schedule_gate_stats_report.md) |
| Production records (current), `part_production_current` | Production | ✅ Built 2026-11-06: raw production plus Plex's screens while ODBC is frozen | [part_production_current.md](part_production_current.md) |
| Weekly Production Update | Production | ✅ Built and deployed 2026-08-26 (partial) | [weekly_production_update_report.md](weekly_production_update_report.md) |
| Quality Supplier Returns Pending | Supply Chain | ✅ Built and deployed 2026-08-23 | [quality_supplier_returns_pending_report.md](quality_supplier_returns_pending_report.md) |
| Inventory Snapshot | Inventory | ✅ Built | [inventory_snapshot_report.md](inventory_snapshot_report.md) |
| Inventory Valuation Summary | Inventory | ✅ Built | [inventory_valuation_summary_report.md](inventory_valuation_summary_report.md) |
| Quality Nonconformance | Quality | ✅ Built | [quality_nonconformance_report.md](quality_nonconformance_report.md) |
| Quality Turnaround Time | Quality | ✅ Built | [quality_turnaround_time_report.md](quality_turnaround_time_report.md) |
| Quality Deviation | Quality | ✅ Built | [quality_deviation_report.md](quality_deviation_report.md) |
| Vox Scorecard \| Shipping Revenue (detail) | Sales | ✅ Deployed and verified 2026-09-01 — real data ($25,500, 17,000 units) | [shipping_revenue_report.md](shipping_revenue_report.md) |
| Vox Scorecard \| Revenue Summary (MTD/YTD) | Sales | ✅ Rebuilt (corrected source) and verified 2026-09-01 — real data ($25,500) | [sales_revenue_summary_report.md](sales_revenue_summary_report.md) |
| Vox Scorecard \| WIP Order Value | Sales | ✅ Rebuilt (corrected definition) and verified 2026-09-01 — real data (32 lines, $875,475) | [sales_order_value_by_status_report.md](sales_order_value_by_status_report.md) |
| Vox Scorecard \| Total in Shipping (Pending Revenue) | Sales | ✅ Deployed and verified 2026-09-01 — real data ($115,800) | [shipping_pending_revenue_report.md](shipping_pending_revenue_report.md) |
| Vox Scorecard \| Shipping Daily (Packages/Orders/Revenue) | Sales | ✅ Deployed and verified 2026-09-01 — real data (17 packages, $25,500) | [shipping_daily_report.md](shipping_daily_report.md) |
| Inventory \| Available to Sell (On-Hand less Demand) | Supply Chain | ✅ Built and verified 2026-09-09 | [inventory_available_to_sell_report.md](inventory_available_to_sell_report.md) |
| Vox Scorecard \| Out of Stock (33-parts) | Supply Chain | ✅ Rebuilt 2026-09-09 on release-based demand — awaiting first run with BOM data | [inventory_out_of_stock_report.md](inventory_out_of_stock_report.md) |
| Vox Scorecard \| Sales MTD (by status change, detail) | Sales | ✅ Deployed and verified 2026-09-04 — 7 real orders, 35,201 units | [sales_mtd_by_status_change_report.md](sales_mtd_by_status_change_report.md) |
| Vox Scorecard \| Sales MTD/YTD by Rep | Sales | ✅ Deployed and verified 2026-09-04 | [sales_mtd_summary_report.md](sales_mtd_summary_report.md) |
| Vox Scorecard \| Revenue Run Rate & % Into Month | Sales | ✅ Deployed and verified 2026-09-04 — $65 MTD, $488 projected | [sales_revenue_run_rate_report.md](sales_revenue_run_rate_report.md) |
| Vox Scorecard \| Pipeline Value (Plex half only) | Sales | ✅ Deployed and verified 2026-09-04 — $900,975 across 15 quotes · Monday half unresolved | [pipeline_plex_value_report.md](pipeline_plex_value_report.md) |
| Vox Scorecard \| Production by Work Center Group & Month | Production | ✅ Deployed and verified 2026-09-04 — 3,429 units, 2 groups | [production_monthly_by_workcenter_group_report.md](production_monthly_by_workcenter_group_report.md) |
| Vox Scorecard \| Goals Table (`scorecard_goals`) | Reference data | 🗄 Legacy — created 2026-09-04, no longer pushed since 2026-09-22; its 68 goals imported into the Manual Data app (PlexTest, 2026-09-24); kept only as the resolver's fallback until retired | [scorecard_goals.md](scorecard_goals.md) |
| Turnaround standards (`turnaround_standards`) | Reference data | ✅ Created 2026-09-22 in both datasets — hand-maintained in BigQuery, **not** the ETL and **not** the web app. Empty in prod until the real figures are entered | [turnaround_standards.md](turnaround_standards.md) |
| Sales Reps (Inside Sales roster) | Sales | ✅ Deployed and verified 2026-09-22 — 13 reps, covering all 7 who carry a goal | [sales_reps_report.md](sales_reps_report.md) |
| Goals \| Resolved (app first, legacy fallback) | Reference data | ✅ Deployed — built 2026-09-09, renamed from `v2_scorecard_goals_resolved` 2026-09-22; the one goal list all three vs-goal reports read (Manual Data app first, legacy table as fallback) | [scorecard_goals_resolved.md](scorecard_goals_resolved.md) |
| Vox Scorecard \| Revenue vs Goal | Sales | ✅ Deployed and verified 2026-09-04 (both datasets); reads the goals resolver since 2026-09-22 | [revenue_vs_goal_report.md](revenue_vs_goal_report.md) |
| Vox Scorecard \| Sales vs Goal by Rep | Sales | ✅ Deployed and verified 2026-09-04 (both datasets); reads the goals resolver since 2026-09-22 | [sales_vs_goal_report.md](sales_vs_goal_report.md) |
| Vox Scorecard \| Production vs Goal | Production | ✅ Deployed and verified 2026-09-04 — 3,429 of 6,000 units (both datasets); reads the goals resolver since 2026-09-22 | [production_vs_goal_report.md](production_vs_goal_report.md) |
| Vox Scorecard \| NC Cost by Category | Quality | ✅ Deployed and verified 2026-09-01 — 0 rows (genuinely empty upstream) | [quality_cost_by_category_report.md](quality_cost_by_category_report.md) |
| Vox Scorecard \| NC Cost by Disposition (Destruction/Rework) | Quality | ✅ Deployed 2026-09-09 — 0 rows (quality tables empty), but the disposition value lists behind it are confirmed | [quality_disposition_cost_report.md](quality_disposition_cost_report.md) |
| Vox Scorecard \| FPY by Area & Month | Quality | ✅ Deployed and verified 2026-09-01 — real data (100% FPY, Bottling & Pre-Weigh) | [quality_fpy_by_area_month_report.md](quality_fpy_by_area_month_report.md) |
| Vox Scorecard \| Open Caps (Encapsulation) | Production | ✅ Deployed and verified 2026-09-01 — real data (2 jobs, 4.64M pending) | [mfg_job_open_caps_report.md](mfg_job_open_caps_report.md) |
| Vox Scorecard \| Open Bottles (Bottling) | Production | ✅ Deployed and verified 2026-09-01 — 0 rows (genuinely no open job) | [bottling_job_open_report.md](bottling_job_open_report.md) |
| Bottling \| Open Jobs with Sales Orders | Production | 🛠 In repo 2026-10-26, deploy pending | [bottling_job_open_with_orders_report.md](bottling_job_open_with_orders_report.md) |
| Inventory \| Approaching MSL | Supply Chain | ✅ Live in PlexProd 2026-10-27; unit and coverage fix 2026-10-28 | [approaching_msl_report.md](approaching_msl_report.md) |
| Vox Scorecard \| Inventory Value Total | Inventory | ✅ Deployed and verified 2026-09-01 — 0 rows (genuinely empty upstream) | [inventory_valuation_total_report.md](inventory_valuation_total_report.md) |
| Vox \| Inventory by Lot with Best By | Inventory | ✅ Live in PlexProd 2026-10-30 — reconciles to the valuation total | [inventory_lot_detail_report.md](inventory_lot_detail_report.md) |
| Vox Scorecard \| Avg Daily Usage | Supply Chain | 🔬 Deployed 2026-09-01, 0 rows, formula unverified against real data | [inventory_avg_daily_usage_report.md](inventory_avg_daily_usage_report.md) |
| Vox Scorecard \| Top Quantity Ranking | Supply Chain | ✅ Deployed and verified 2026-09-01 — 0 rows (genuinely empty upstream) | [inventory_top_quantity_report.md](inventory_top_quantity_report.md) |
| Vox Scorecard \| Cycle Count Accuracy | Supply Chain | ✅ Deployed 2026-09-11; date fix 2026-09-22; per-location accuracy fix deployed 2026-09-25 | [part_cycle_count_report.md](part_cycle_count_report.md) |
| Audit - Part Info and Routing | Production | 🔬 Built 2026-10-19 (stored-procedure rebuild), checked on PlexTest, not yet deployed | [part_info_routing_report.md](part_info_routing_report.md) |
| Audit - Part Info and Routing (Container Types) | Production | 🔬 Built 2026-10-19 (stored-procedure rebuild, 2nd view on `part_routing`), checked on PlexTest, not yet deployed | [part_info_routing_container_report.md](part_info_routing_container_report.md) |
| Vox Nutrition Item List with Shelf Life Details | Production | 🔬 Built 2026-10-19 (Plex SQL report rebuild, 3rd view on `part_routing`), checked on PlexTest, not yet deployed | [part_shelf_life_report.md](part_shelf_life_report.md) |
| Part Lot Attribute Specs | Quality | ✅ Live 2026-10-21 (Jennilyn; new `part_lot` pipeline) | [part_lot_attribute_specs_report.md](part_lot_attribute_specs_report.md) |
| Part Lot Inheritance | Quality | ✅ Live 2026-10-21 (Jennilyn; new `part_lot` pipeline) | [part_lot_inheritance_report.md](part_lot_inheritance_report.md) |

75 reports documented (`part_lot_attribute_specs_report` and `part_lot_inheritance_report` added 2026-10-21; `part_info_routing_report`, `part_info_routing_container_report` and `part_shelf_life_report` added 2026-10-19). 36 generated 2026-08-22/23 (34 of those in parallel by a multi-agent workflow, each agent independently reading its report's YAML/SQL and searching `reports-list/`/`spreadsheets/`/NetSuite build-plan docs for context — that process caught two real deployment gaps, see Open Quotes/Open RMA's above); `mfg_job_schedule_inventory_availability_report.md`, `mfg_job_schedule_success_metrics_report.md`, `mfg_job_schedule_fg_testing_pending_report.md`, `mfg_job_schedule_gate_stats_report.md`, and `weekly_production_update_report.md` added 2026-08-26; 13 Vox Nutrition Scorecard migration reports added, deployed, and verified against `PlexTest` 2026-09-01 (9 from the initial migration pass, 4 more — `shipping_revenue_report`, `shipping_pending_revenue_report`, `shipping_daily_report`, `inventory_out_of_stock_report` — plus 2 rewritten in place, `sales_revenue_summary_report`/`sales_order_value_by_status_report`, after an actual requirements meeting with the data scientist showed Revenue/WIP/"Total in Shipping" needed Plex's Shipping module, not the Sales module. 5 more scorecard reports added 2026-09-04 (Sales MTD detail + summary, Revenue Run Rate, Pipeline Value, Production by Work Center Group) — all built from already-extracted raw tables with no new ETL, and deployed and verified the same day. See [`score-card-reference/VOX_SCORECARD_PLEX_MIGRATION_MAP.md`](../../score-card-reference/VOX_SCORECARD_PLEX_MIGRATION_MAP.md) and the published migration board artifact linked there.

Later additions: `sales_reps_report.md` and `turnaround_standards.md` (2026-09-22); `part_cycle_count_report.md` (2026-09-25, closing a gap — the report had been deployed since 2026-09-11 without a doc). The three generated `v2_*` goal views were retired 2026-09-22 when the original vs-goal reports switched to [`scorecard_goals_resolved`](scorecard_goals_resolved.md), so their rows are gone from this table.
