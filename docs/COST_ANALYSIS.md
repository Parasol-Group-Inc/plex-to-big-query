# What the Plex ETL costs, and what was cut (2026-11-12)

The numbers below are an **estimate from usage × list price.** There is no billing export, and Logging
ingestion is not readable with our accounts. Turning on the billing export to BigQuery is free and would
make this exact. **Update 2026-12-02: BigQuery queries are measured** (see "BigQuery queries", below):
they are about $15-19 a month, the largest line, not $0.
**Re-measured 2026-12-10, a week after the 12-02 cuts:** about $10 a month (expected $4-8), see
"Re-measured 2026-12-10" below.

## Where the money goes (per month, steady state 11-08 to 11-12)

| Service | Usage | About $/month |
|---|---|---|
| Cloud Run jobs | ~795k vCPU-s, ~676k GiB-s | ~$10.4 after the free tier (~$15.7 if the free tier is used elsewhere) |
| Cloud Build | 26 builds, 197 min on E2_HIGHCPU_8 (not in the free tier) | ~$3.2 |
| Cloud Scheduler | 33 jobs, 3 free | $3.0 |
| Artifact Registry | 11.6 GB plex-pipeline + 1.2 GB cloud-run-source-deploy, no cleanup policy | ~$1.2 |
| Secret Manager | ~15 secrets, ~40k accesses | ~$0.5-1 |
| BigQuery storage | 1.85 GiB (plex_mirror 1.14) | $0 (10 GiB free) |
| BigQuery queries | **measured 12-02:** 2.1 TiB in the 30 days to 11-11; **12-10:** ~2.6 TiB a month after the cuts | ~$7 then, ~$10 now (see below) |
| Cloud Functions, GCS, Logging | dispatcher every 5 min; screenshots 3 MB, already deleted after 365 days | ~$0 |
| Picking app (Cloud Run service, since 2026-11-20) | pay per use, working-hours keep-warm ping; ~20k vCPU-s, 1 scheduler job, ~1.5 GB image | ~$1 (estimate; `docs/PICKING_STAGING_APP.md`, "Cost") |
| **Total** | | **~$18-24** |

### Cloud Run, by job (wall seconds a month)

- **Prod ETL, 14 jobs:** ~218k s. Most of it is about 80 s of start-up per run (boot, ODBC driver,
  connect, probe).
- **Label Design:** ~117k s. It runs 40 times a weekday; 78% of runs are "skipped" but still pay the
  boot.
- **Watchdog:** ~122k s.
- **Test cascade:** ~107k s.
- **Label Design test:** ~27k s.
- **Push:** ~18k s.
- **Screens:** ~93k s, but at 2 vCPU / 4 GiB that is 186k vCPU-s.
- **About 55% of all Cloud Run seconds are start-up overhead.**

## Done on 11-12 (PR #147)

| Change | About $/month |
|---|---|
| Cloud Build on the default machine (free minutes), timeout 3600 s | 3.1 |
| The 12 `*_test_retry` schedulers removed (nightly no-op containers) | 1.75 |
| Label Design test scheduler paused | 0.6 |
| Test cascade Monday-Friday only | 0.6 |
| Weekends: prod probes only, 04:xx and 23:xx (`etl_schedule.days`) | 0.5 |
| Watchdog hourly on weekends | ~0.4 |
| Screens 3 runs a day on weekends (was 6) | 0.35 |
| **Total** | **~7.3** |

## Projected, by service (hub tab "Budget", `scripts/hub/budget_tab.py`)

| Service | Before 11-12 | Now (projected) |
|---|---|---|
| Cloud Run jobs | 10.4 | 6.9 (7.4 before the per-table probe) |
| Cloud Build | 3.2 | 0.1 |
| Cloud Scheduler (33 jobs to 23) | 3.0 | 2.0 |
| Artifact Registry | 1.2 | 1.2 |
| Secret Manager | 0.75 | 0.8 |
| Everything else | 0 | 0 |
| **Total (midpoints)** | **~19 (range 18-24)** | **~11.5 (range 10-16)** |

With the four cuts below, about $6-10 a month. Keep this table and `budget_tab.py` in step.

## Probe runs re-extract only changed tables (11-12, PR #149)

- **What it costs today:** probe runs spent ~28k s a week extracting. part_routing 10.9k, sales_orders
  6.4k and part_on_hand_inventory 6.2k, after the ~80 s start-up, from `job_run_log`, 7 days.
- **Tables changed per run that extracted** (a Sonnet measurement from `probe_log` snapshots, 14 days):

  | Pipeline | Tables changed |
  |---|---|
  | part_routing | 3.9 of 18 |
  | sales_orders | 14.2 of 29 |
  | part_lot | 7.7 of 22 |
  | work_orders | 6.3 of 15 |
  | part_on_hand_inventory | 1.0 of 4 (the changed one is Container, the big one) |
- **Saving:** a measured lower bound of ~$0.10/month (runs with unmatched durations counted as 0).
  Apportioning by the share of unchanged rows gives ~12k s a week, **~$1/month**. Its real value is
  less load on Plex and shorter runs (part_routing's probe runs take 576 s against 284 s for its full
  runs).
- **Flat_BOM:** it was never the only changed table (0 of 20 runs). Its content did not move over the
  weekend (time travel 11-07 to 11-09) and moves most weekdays. `SUM(Lead_Time_Days)` is always 0,
  so it adds no signal (harmless).

## Not done yet, ranked

1. **BigQuery queries** (~$8-13 together; detail in the next section): Looker Studio materialized
   views or longer freshness ($3-6), hub build sampling ($1.5-3), watchdog reading small tables
   ($1.5-2.5), dispatcher one query per tick ($1.5).
2. ~~Decide "skip" before starting a container~~ **Dropped 2026-12-02 after measuring:** Label Design's
   skipped runs (508 of 558 in 14 days, ~100 s each at 1 vCPU / 512 MiB) cost about $2 a month in all, and
   each still runs the Plex API trigger and feeds the watchdog's `odbc_connect` / `odbc_vs_plex` checks.
   A safe gate (API check, forced runs after each ODBC refresh and hourly) would save ~$1.
3. **Screens job at 1 vCPU / 2 GiB** (~$1.7). Watch for timeouts and running out of memory.
4. **Artifact Registry cleanup policy** (keep the last ~10 images) and delete the unused
   `cloud-run-source-deploy` repository (~$1.1).
5. **Watchdog hourly at night on weekdays too** (~$0.4).

## BigQuery queries (measured 2026-12-02)

Sources, both readable by claude-readonly: Cloud Monitoring `bigquery.googleapis.com/query/scanned_bytes_billed`
(daily totals) and the BigQuery data-access audit logs (every billed job, its principal and SQL).
`INFORMATION_SCHEMA.JOBS_BY_PROJECT` is not readable (needs `bigquery.jobs.listAll`; claude-operator lacks it
too). Re-run: `python scripts/bq_cost_audit.py --days 7`.

- **Volume:** about 10 GiB a day before go-live, 100-400 GiB a day since. 2.14 TiB in the 30 days to 11-11
  (~$7), 4.0 TiB a month for 11-12 to 12-01 (~$19); the 7 days to 12-02 were 773 GiB (3.4 TiB a month, ~$15).
  On-demand: the first TiB a month is free (per billing account), then $6.25 per TiB, so a GiB saved is
  worth ~$0.006.
- **Storage:** 2.03 GiB (plex_mirror 1.14, PlexProd 0.28, PlexTest 0.28, Backups 0.24): free.

| System (7 days to 12-02) | GiB a week | $ a month (marginal) | Jobs | Notes |
|---|---|---|---|---|
| Looker Studio (bizops@ credentials) | 243 | ~$6.5 | 1,497 | scorecard tiles on VoxScorecardsLive `vw_sc_*`; each tile re-runs the views, ~11 GiB a week per tile |
| Hub builds (`snapshot_data.py`, runs as Emilio) | 174 | ~$4.6 (3 builds that week) | 1,326 | 50-62 GiB per build: `SELECT * ... LIMIT 25` on every view runs it in full; raw tables too |
| Watchdog, screens and alerts | 125 | ~$3.3 | 2,516 | `odbc_vs_plex` on `data_freshness` 45 GiB; Label Design coverage dedupe counts 49 GiB |
| Dispatcher (every 5 min) | 80 | ~$2.1 | 7,940 | 4 queries a tick, all billed the 10 MiB minimum |
| Jennilyn (console, plex_mirror) | 48 | ~$1.3 | 764 | |
| Label Design push | 42 | ~$1.1 | 178 | `label_design_report` read in full several times a push |
| ETL bookkeeping | 32 | ~$0.8 | 2,554 | probe_log / job_run_log reads at the 10 MiB minimum |
| Scheduled queries | 22 | ~$0.6 | 62 | Jennilyn's `vw_approaching_msl_with_held` rebuild 17.6 GiB |

**Cut on 2026-12-02** (expected ~260 GiB a week, ~$7 a month; re-measure a week after deploy):
hub build no longer queries views (refresh 18.6 GiB, rebuild 0.02 GiB, was 50-62 GiB), watchdog
`odbc_vs_plex` reads the freshness row from its 2 sources, `label_design_pending` skips an unchanged report,
the dispatcher reads its log once per tick. **Kept as is:** the Looker Studio scorecard (executives rely on
it, Emilio 12-02), the Label Design push reads and the screens job's hourly check (team flow).

**Also cut on 2026-12-02 (second change, expected ~260 GiB a week more):** `PlexOps.data_freshness`
read 15 tables (150 MiB at the 10 MiB minimum each) on every read of the 16 reports that carry the
Data Source label, ~2,185 reads in 7 days (~320 GiB). Its inputs now sit in `data_freshness_facts`,
rebuilt by `refresh_data_freshness(ds)` only when an input table changed; a read costs 20 MiB. Part of
the saving lands on Looker's bill (its tiles read wrapped reports) with no change to any tile.
`docs/reports/data_freshness.md`.

### Re-measured 2026-12-10 (7 days to 12-10 02:10 UTC, all after the 12-03 ~01:00 UTC deploy)

**Total: 619 GiB a week** (Cloud Monitoring), ~2.6 TiB a month, **~$10 a month** after the free TiB.
Expected $4-8. Before: 773 GiB in the 7 days to 12-02 (~$15), ~1,000 GiB in a busy November week (~$20).
Weekdays fell from ~197 to ~113 GiB a day; weekends stayed at ~28. The audit log adds up to 666 GiB, of
which 21 GiB are script child jobs counted twice (each `refresh_data_freshness` CALL and its MERGE).

| Cut on 12-02 | GiB/week before | Expected | Measured | |
|---|---|---|---|---|
| Hub build | 174 | ~20 | 13.5 | delivered (one build, 12-09) |
| Watchdog `odbc_vs_plex` | 45 | ~5 | 8.4 | delivered: 288 runs x 30 MiB (3 tables at the 10 MiB minimum) |
| Watchdog `label_design_pending` | 36 | ~10 | 16.5 | **short:** 89 reads at 190 MiB; raw/live tables change almost every pass in work hours, so the skip rarely applies |
| Dispatcher | 80 | ~40 | 40.9 | delivered: 3,897 queries (was 7,940) |
| `data_freshness` facts | 320 | ~60 | ~44 | delivered: 1,306 reads x ~20 MiB (~26 GiB) + 305 refresh calls (18.6 GiB); the view itself scans 2 KB |
| **Total** | 655 | ~135 | ~123 | **~530 GiB a week saved, as designed** |

Why the total fell less than the cuts: **Looker Studio (bizops) rose from 243 to 327 GiB a week**:
2,231 tile queries (1,497 the week before), 150-200 MiB each, mostly `vw_sc_revenue_mtd_tile` (49 GiB),
`vw_shipping_daily_snapshot` (49), `vw_sc_sales_mtd_tile` (36), `vw_sc_labor_per_million` (29). They are
Jennilyn's VoxScorecardsLive views, kept as is (Emilio 12-02). Jennilyn's own console / plex_mirror work
rose 48 -> 64 GiB and Looker under her login 19 GiB. By system after: Looker bizops 327, watchdog/screens 82
(incl. the freshness refresh 18.6 and the coverage dedupe 12.6), Jennilyn 64, dispatcher 41, bookkeeping 35,
Label Design push 32, scheduled queries 28, others 23, hub 13.5. Storage: 4.7 GiB (Backups 2.7), still free.

If more is wanted: the Looker tiles are the lever (materialize the four views above, or longer data
freshness in the report: needs Jennilyn), then `label_design_pending` (fingerprint on the tables
`label_design_report` actually reads instead of every raw/live table).

Earlier list of levers: materialize the scorecard views Looker reads, or raise the report's data
freshness; sample raw tables in the hub build with the free table-read API (tables cost nothing to
list; only views need a query); have the watchdog read a small freshness table the ETL writes instead of
the `data_freshness` view; one dispatcher query per tick.

## Evidence (read-only)

- `gcloud run jobs describe` (limits) and `gcloud run jobs executions list` (durations).
- `PlexProd.job_run_log` / `PlexTest.job_run_log`, `PlexOps.watchdog_log`, `PlexOps.screen_recon`.
- Dataset sizes from `__TABLES__`; `gcloud artifacts repositories list`; `gcloud builds list`.
- `gcloud storage du` on the screenshots bucket.
