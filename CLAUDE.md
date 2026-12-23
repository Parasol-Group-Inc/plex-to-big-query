# plex-to-big-query — orientation

A Plex ERP → BigQuery ETL pipeline (Cloud Run Jobs + Cloud Scheduler +
Terraform), plus a parallel research effort mapping company reporting
(Google Sheets, NetSuite saved searches, a company-wide "Reports List")
onto what's actually buildable from Plex.

## Scope: Vox Nutrition only (since 2026-12-15)

This repo serves **Vox Nutrition**: Plex, Monday, the picking app, Label Design, MSL, scorecards. Other Parasol
companies (PCS, QSM, ODF, Ship Central, SC Logistics) have their own projects on this Mac; who works where is in
`~/.claude/company-roster.md`. Kaya and other brands appear here only as Vox **customers**. Jennilyn's meetings and
emails often cover several companies: the 12-01 "PCS Sync" meeting (`meetings-reference/dec-1/picking/`) is PCS
software until 37:37 and the Vox picking app after it, and the PCS project once filed the Vox half as its own. Take
only this company's part, and file a mixed meeting with a note on which minutes belong where. The pre-commit hook
(`scripts/scope_check.py`, rules in `.scope.json`) blocks other companies' staff, products and systems;
`SCOPE_OVERRIDE="<why>"` only when the user asks.

## Where live status actually lives

This repo tracks its own state obsessively — read these before assuming
anything is undocumented or before re-deriving status from scratch:

- **`docs/OPEN_ITEMS.md`** — every open item across all projects, with owner
  and next step. **Read it first when resuming.** Delete items as they close.
- **`CHANGELOG.md`** — top entries are the most recent, dated (not
  versioned). Every deploy/behavior change gets an entry here.
- **`reports-list/*.md`** — company-wide report inventory, one file per
  department (Production, Sales, Quality, Supply Chain, Warehouse). Each
  row has a status (✅ built, 🛠 scaffolded, 🔍 mapped, ❌ out of scope, etc.
  — legend in `reports-list/REPORTS_LIST_CATALOG.md`).
- **`spreadsheets/*.md`** — Google Sheets this project is mapping to
  Plex/BigQuery. Hub table: `spreadsheets/SPREADSHEET_CATALOG.md`.
  Multi-tab sheets get a per-tab tracker (see `mfg_job_schedule.md`).
- **`docs/*_BUILD_PLAN.md`** — detailed build logs for specific efforts
  (e.g. `NETSUITE_REPORT_BUILD_PLAN.md`, `MFG_JOB_SCHEDULE_BUILD_PLAN.md`).

**Don't trust "deployed to test" to mean prod is current too.** Historically,
`gcloud storage cp` pushes during iteration updated one GCS path and not the
other, and prod drifted from `main`. The truth is the plan. From the primary
folder, on a clean, pushed `main`:

```bash
cd terraform && terraform plan -var-file=terraform.tfvars
```

Anything it lists is GCS drifting from `main`. **Sync it with
`./scripts/deploy.sh`,** never a bare `terraform apply`. From a project folder,
the deploy guard refuses the plan unless you add
`TF_GUARD_OVERRIDE="read-only drift check"`, and that folder has no
`terraform.tfvars` anyway. **Never `gcloud storage cp` into the prod `reports/`
or `sql/` paths:** that is how prod diverged and a fix got rolled back
(Known friction, below).

## Folders, branches and the deploy locks (read before any git or terraform)

- **Each project has its own git worktree, bound to its branch:**

  | Folder | Branch | Use |
  |---|---|---|
  | `C:\F\Parasol\plex-to-big-query` | `main` | merge and deploy only |
  | `ptbq-scorecard` | `dev-scorecard` | Vox Scorecard |
  | `ptbq-sandbox` | `dev-sandbox` | Scorecard Sandbox |
  | `ptbq-label-design` | `dev-label-design` | Label Design |
  | `ptbq-part-lot` | `dev-part-lot` | Part Lot Attributes + inheritance |
  | `ptbq-picking` | `dev-picking` | Picking & staging app |
| `ptbq-picking-tracker` | `dev-picking-tracker` | Picking tracker (assign and track picks, no moves) |
  | `ptbq-dev` | `dev` | shared tooling |
  | `ptbq-ao` | `dev-ao` | A&O (Conperio) machine data ingest, OEE (since 12-23; `docs/AO_HANDOFF.md`) |

  Work in the folder of the project you were asked about. Never
  `git switch` a project folder onto another branch; the pre-commit hook
  blocks commits if you do.
- **The hooks** (`.githooks/`, installed by `scripts/install_hooks.sh`) block:
  - non-merge commits on `main`;
  - cross-project files;
  - deployable changes without a CHANGELOG entry;
  - prod/test YAML count mismatches;
  - pushing a dev branch into `main`;
  - another company's people or systems (`.scope.json`, since 2026-12-15).

  Every block names an override env var. Use it only when the user
  explicitly wants that exception, and say so. Never `--no-verify`.
- **Deploy = `./scripts/deploy.sh` from the primary folder.**
  `terraform/main.tf` runs `scripts/tf_guard.py` as a data source on every
  plan and apply. It fails unless the folder is the primary one, on a clean
  `main` equal to `origin/main`. `TF_GUARD_OVERRIDE="why"` is for read-only
  plans, e.g. checking drift from a dev folder.
- **Check for parallel sessions.** Before editing, check that no other
  session works in the same folder/branch: a Claude Code hook reports it on
  every prompt, and `ListAgents` shows peers. Stage by explicit path, never
  `git add -A`.

## Claude Code reads as a read-only account, writes only by impersonation

Claude's gcloud/bq calls use `claude-readonly@voxdatalake.iam.gserviceaccount.com`
(config `claude`), not your login. It can read BigQuery, Cloud Run and logs
and nothing else. **Writes go through `claude-operator`,** named in that one
command (`--impersonate-service-account=claude-operator@voxdatalake.iam.gserviceaccount.com`).
That covers running jobs, BigQuery and GCS writes, and secrets. A plain
command's PERMISSION_DENIED is expected; add the flag only for an intended
write. **Deploys:** `./scripts/deploy_as_claude.sh </dev/null` for the review,
then pipe the change count in only after the user approves it. If
`echo $CLOUDSDK_ACTIVE_CONFIG_NAME` is empty, Claude is running as the user's
own login: stop and fix the setup. Details and the per-laptop setup:
`docs/CLAUDE_CODE_IAM.md`.

## Quick health check after any repo move / long gap

```bash
docker compose build && docker compose up   # then: docker compose down
```

Uses `.env` (OUTPUT_MODE=local) — pulls `Part_v_Part` from the real Plex
test host and writes a CSV to `./output/`, no BigQuery write, no email.
Safe, read-only, and the fastest way to confirm Docker/ODBC/credentials
all still work.

## Each pipeline has TWO config files, and test is not generated from prod

`reports/<pipeline>.yaml` and `reports/test/<pipeline>.yaml` are **separate,
hand-maintained files** — Terraform's `*_config_prod` points at the first and
`*_config_test` at the second (`source = ".../reports/test/sales_orders.yaml"`).
The test copy is the same extraction/view list with `report_name` suffixed
`_test` and the comments stripped; nothing generates it.

**So any change to an `extractions:` or `bq_view:` list must be made in both
files.** Editing only the prod one and then running the *test* job looks like a
successful deploy and is not: on 2026-09-09 a run picked up the old test config,
logged `Report 'sales_orders_test' loaded: 22 extraction(s)` instead of 24,
created none of the new raw tables, and **still exited 0**. The tell is that
count line in the logs — check it against `grep -c 'plex_view:'` on the config
you think you deployed:

```bash
grep -c 'plex_view:' reports/sales_orders.yaml reports/test/sales_orders.yaml
```

## Verifying a report deploy actually worked

**`gcloud run jobs execute ... --wait` exiting 0 does NOT mean the report's
BigQuery view got created.** The container can finish successfully (raw
table extractions all succeeded) while the view-creation step fails and
the job still reports "PARTIAL" status/exit 0 — this bit two brand-new
reports on their first real run (2026-08-23): `purchasing_pending_requisitions_report`
sent a real "PARTIAL PRODUCTION" email, `quality_supplier_returns_pending_report`
a "PARTIAL TEST" one, both from the same root cause (see below). After any
`gcloud run jobs execute`, confirm the view itself, don't trust the exit
code alone:

```bash
bq query --use_legacy_sql=false --project_id=voxdatalake \
  "SELECT COUNT(*) FROM \`voxdatalake.PlexTest.<report_name>\`"
```

**Root cause — fixed at the source 2026-08-23, not just patched per-file.**
A raw table with 0 rows used to get BigQuery-autodetected as all-`STRING`
(hardcoded in `write_to_bigquery`); a sibling table with real rows gets
proper types (`INT64`, etc.). A JOIN between them without `SAFE_CAST` on
*both* sides failed view creation outright ("No matching signature for
operator ="). This hit `sales_order_allocation_view.sql`,
`purchasing_pending_requisitions_view.sql`,
`quality_supplier_returns_pending_view.sql`, `sales_quotes_open_view.sql`,
and `sales_returns_open_view.sql` before it was fixed properly: `query_plex()`
now reads each column's real ODBC type from `cursor.description` (the same
approach `extract_schema_catalog.py` already used successfully) and
`write_to_bigquery()` uses it to type an empty table correctly from the
start, instead of forcing STRING. Populated tables are untouched —
`autodetect=True` still infers types from real row values exactly as
before, so this doesn't change behavior for anything that already works.
**Still keep `SAFE_CAST(x AS INT64)` on both sides of every join in new
report SQL anyway** — cheap insurance for the case where BigQuery's own
type inference on a *populated* column doesn't match your assumption (e.g.
a nullable int column landing as `FLOAT64` via pandas, which already
happened once for `Product_Type_Key` in this repo).

## A hand edit to a live view lasts only until the next run

Every pipeline run that extracts recreates its views from the SQL in GCS,
which `./scripts/deploy.sh` syncs from `main`. A view changed by hand in the
BigQuery console is therefore reverted by the next such run, not just by the
next deploy. Jennilyn edits views directly: `approaching_msl_report_v2` (10-27),
`bottling_job_open_with_orders_report` (10-26), and `pipeline_plex_value_report`
(10-30, Deposit Review statuses). To keep such an edit: diff the live
definition (`INFORMATION_SCHEMA.VIEWS.view_definition`) against
`reports/sql/`, put the change in the repo, check the repo SQL returns exactly
what the live view returns, then merge and deploy before the next prod slot
(1 PM / 6 PM / 11 PM MT probe, 4 AM full). Recipe: `docs/OPERATIONS.md`,
"A view was edited by hand in BigQuery".

## Bottling 9-parts: the 5/9 rule (2026-11-13)

Bottling records on 9-parts were dropped as double credit for their 5-part job until 10-30 (bulk
cases exempt). Jennilyn then removed most 5-part BOMs and asked to count 9-parts "starting now", so
the blanket drop applies only before 2026-11-01. On 11-13 she asked to drop the parts still on the
5/9 setup: from November a Bottling 9-part record is dropped while its part has an **active 5-part
BOM line** (11,500 units on 3 parts by 11-13). This applies in `packaging_daily_report`,
`production_monthly_by_workcenter_group_report` and `weekly_production_update_report` (and so
`production_vs_goal_report`). `*_9part_with_5_bom_qty` is the quantity dropped. The rule reads
the current BOM: once she removes a part's 5-part BOM, that part's earlier records count again
(OPEN_ITEMS D27). Don't change either date or the rule without her.

**Production by department uses the record's own `Workcenter_Key`, never `Part_v_Job_Op`.** The
Job_Op path silently drops records whose operation is not extracted: the weekly report missed
283,763 Labeling units in November 2026 until 11-13.

## bq_view creation order and the retry-once safety net

A `bq_view` entry can be a thin alias over a sibling view in the same
config (`SELECT * FROM other_view`, e.g.
`sales_orders_pending_approval_by_rep_view.sql`). That only works if the
sibling is created first — `main()`'s view loop (`main.py`) now retries
any view that fails on its first pass exactly once, after every other
view in that run has had a chance to be created, so a YAML-list reorder
that breaks this ordering self-heals within the same run instead of
silently leaving a stale/missing view. Don't rely on this as a substitute
for reasonable ordering, though — it only helps within one run.

## Manual Cloud Build deploys (`deploy/cloudbuild.yaml`)

`gcloud builds submit --config deploy/cloudbuild.yaml --project=voxdatalake .`
needs `SHORT_SHA` supplied explicitly — it's only auto-populated when
Cloud Build is triggered from a connected git source, not a plain local
submit:

```bash
gcloud builds submit --config deploy/cloudbuild.yaml --project=voxdatalake \
  --substitutions=SHORT_SHA=$(git rev-parse --short HEAD) .
```

**Two real bugs in this file, found and fixed 2026-08-23 the first time it
was actually exercised end-to-end:** every custom substitution declared in
the `substitutions:` block must be referenced somewhere in the template or
the whole build is rejected at submit time (a vestigial unused `_CR_JOB`
broke this); and Cloud Build's substitution parser scans for *any*
`$WORD`/`${WORD}` pattern in every string field, including inside embedded
bash scripts — a script's own bash variables (`$job`, `$IMAGE` in the
`deploy-all` step) must be escaped as `$$job`/`$$IMAGE` or Cloud Build
tries to resolve them as (nonexistent) substitutions and fails. Also keep
`_ALL_JOBS` in sync with every `google_cloud_run_v2_job` resource name in
`terraform/main.tf` — a job missing from that list silently never gets a
new image from this pipeline again.

## Goals — two tables, one resolver, three views

Goals are typed by people, never pulled from Plex:
- **`scorecard_goals_app`** is written by the manual-data web app
  (`deploy/manual_data_app/`, via its Google Sheet). This is where goals are
  entered now.
- **`scorecard_goals`** is the legacy table. The Apps Script that used to
  fill it (`deploy/goals_sheet_to_bigquery.gs`) was deleted on 2026-09-22.
  Its 68 rows were imported into the app in PlexTest on 2026-09-24. **The old
  deployed Apps Script project still has to be disabled by hand,** or its
  trigger keeps truncating the table.
- **`scorecard_goals_resolved`** is a view: the app's newest row per
  (metric, month, scope), falling back to the legacy table.
  `revenue_vs_goal_report`, `sales_vs_goal_report` and
  `production_vs_goal_report` all read it.

Neither table is Terraform-managed or created by the ETL, and **the resolver
fails to create if either is missing.** That looks exactly like a broken view
rather than a missing dependency. DDL and columns:
`docs/reports/scorecard_goals.md`, `docs/reports/scorecard_goals_resolved.md`.

The join that bites: `scope` is an **exact string match**, and Plex disagrees
with the scorecard's own labels. The work centre group is `Encapsulating`,
but the tile says "Encapsulation". A mismatch yields a NULL goal, not an
error, so it reads as 0% forever. The views expose `goal_without_sales` /
`goal_without_production` flags so an unmatched row surfaces. In
`sales_vs_goal_report` the company-wide goal is **its own row with actual 0**,
so don't sum `goal_value` across rows.

## Component demand is NETTED down the BOM (since 2026-10-30)

`inventory_available_to_sell_report` computes component demand by MRP netting:
each part passes down only its shortfall (demand − its own available stock),
one BOM level at a time, in low-level-code order over the single-level
`Part_v_BOM`. Approaching MSL and Out of Stock read it. Full write-up, worked
example and check queries: `docs/BOM_DEMAND_NETTING.md`.
- **Both numbers are published on purpose.** `component_demand_qty` /
  MSL `demand_qty` are netted; `gross_component_demand_qty` / MSL
  `gross_demand_qty` are the old flat explosion. Jennilyn asked to keep both.
  Don't "simplify" one away.
- **The flat BOM (`Part_v_Flat_BOM`) now only feeds the gross column.**
  Multiplying orders down it ignores intermediate stock: that was the MSL
  double count (capsule 33312-00NUT46-0 read 12.05M instead of 2,182,496).
- **Netting is unrolled to 6 levels** (`net_0` … `net_6`), the deepest BOM in
  PlexProd. If `bom_depth_beyond_netting` is ever TRUE, add a `net_7` stage.
- **BigQuery does not store CTE results.** A CTE referenced twice runs
  twice; stacked stages that each read the previous one twice went
  exponential (past two minutes). Each stage must read the previous one
  once. Keep that in mind for any staged/iterative SQL here.
- **`PlexProd.msl_demand_daily`** is the daily history of both numbers (scheduled
  query `msl_demand_daily` in Terraform, SQL `terraform/msl_demand_daily.sql`). It
  is BigQuery-only data, in the backup list; the ETL never writes it.
- **MSL usage holds NetSuite for 6 months (since 2026-11-10, Jennilyn):** `usage_min_days` 183, and
  Plex usage is averaged over GREATEST(90, usage_min_days) days. Two defaults to keep in step: the view's
  `cfg` CTE and the manual-data app's `Code.gs` (an `msl_rules` row overrides both).
- **`PlexProd.part_usage_monthly`** (scheduled query on the 1st, `terraform/part_usage_monthly.sql`) and the
  view **`part_usage_month_to_date`** (current month through yesterday) both call the table function
  `part_usage_for_month(month)` (`terraform/part_usage_for_month.sql`): change the measurement there only.
  usage per part per month, the MSL method with production dated by its Mountain record date (the view's
  `DATE(Report_Date)` is a day early; harmless for its rolling sum, not for months). BigQuery-only data.
- The `reports/plex_sql/` copies of available-to-sell and out-of-stock carry
  the netting in T-SQL since 2026-10-30, untested in Plex (OPEN_ITEMS D13).

## Scorecard sandbox (`voxdatalake.ScorecardSandbox`)

A full simulated year under every scorecard tile, for designing Looker Studio
against: `python scripts/scorecard_sandbox/build.py` (about 7.5 min). The ETL
never writes it. Design and rules are in `scripts/scorecard_sandbox/README.md`;
what it found is in `docs/SCORECARD_SANDBOX_FINDINGS.md`. Three things to know
before touching it:

- **No random rows.** Every synthetic Plex row clones a real PlexTest row into
  the same `raw_*` table, and manual tiles read the app's tables. A shortcut
  that writes into a view's output, or invents a row from nothing, breaks the
  point of the thing.
- **It is built from a time-travel snapshot** (`build.SNAPSHOT`), because live
  PlexTest's tables stopped joining each other on 2026-09-24. BigQuery time
  travel reaches back only 7 days, so after 2026-09-30 the copy step fails
  until a new instant is picked with `snapshot_check.py`.
- **`proposed_sql/` overrides are NOT deployed.** The sandbox uses them for
  fixes found there (rep resolution, Deposit Review, scrap flag). Production
  still runs `reports/sql/`. When a fix lands there, delete its override.

## Prod ETL times live in a table, not Cloud Scheduler (since 2026-10-19)

Since probe phase 2 stage B (`docs/PROBE_BUILD_PLAN.md`), `PlexOps.etl_schedule` holds every
prod job's run times: 1 PM / 6 PM / 11 PM `probe`, plus a 4 AM `full` run. The
`etl-dispatcher` Cloud Function (called every 5 min by `plex-etl-dispatcher`)
starts what is due, and logs each start in `PlexOps.etl_dispatch_log`.
- **Change a time with SQL, not Terraform.**
- **A probe run re-extracts only the changed tables (since 2026-11-12).** Auto-probed pipelines
  keep unchanged raw tables, and the weekday 04:xx full run still refreshes everything
  (`tables_to_extract`, `PROBE_PER_TABLE=0` turns it off). Details: `docs/OPERATIONS.md`, "Change
  Probe".
- **No retries:** a failed run gets ONE follow-up probe 15 min later.
- **A Plex outage trips a breaker (since 2026-10-22).** After two runs fail
  to connect, due slots are logged `held-outage` instead of started, one
  canary probe tries every 10 min (its first failure is the only email), and
  once one connects each held job gets ONE `recovery` run. All derived from
  `etl_dispatch_log`; no state elsewhere. It matches the error prefix
  `ODBC connection failed`, so don't reword it in `main.py`.
- **Test jobs still use their own nightly schedulers,** Monday-Friday only since 2026-11-12.
- **Weekends run probes only (since 2026-11-12, to save money).** `etl_schedule.days` is `all`,
  `weekdays` or `weekends` (Mountain dates; NULL = all). Saturday and Sunday each run two probes
  per job: the 04:xx `weekends` rows and the 23:xx rows. The 4 AM full run and the 1 PM / 6 PM
  probes are weekdays only, so Monday 04:xx is a full run again. The watchdog honours `days` and
  allows raw tables 84 h over a weekend. On weekends the screens job runs at 05:20, 13:20 and 21:20,
  and the watchdog runs hourly.

To ask "did prod run?", read `etl_dispatch_log`, not the Cloud Scheduler list.
The function is deployed with `gcloud functions deploy` (command in
`terraform/main.tf`), not Cloud Build.

## Plex screen extraction while ODBC is down (since 2026-11-05)

Plex's ODBC (and SQL Development) froze on 2026-11-04 ~18:56 MT; its screens
did not. An hourly Windows task on Emilio's laptop, "Plex live screens", runs
`scripts/plex_live_screens.py --load` **from the primary folder** (so a change
reaches it only after merge **and** `git pull` there). It writes only
`PlexProd.live_*`, never a `raw_*` table. `label_design_report` reads
`live_order_releases` while it is under 3 h old (`data_source` = `live`) and
falls back to ODBC by itself; the task also starts the Monday push, gated so it
steps aside once the ETL runs again. One Plex web run at a time: an OS lock on
`etl-manual/plex_web.lock`, exit 75 if held. Runbook, retirement and restore:
`docs/PLEX_SCREEN_EXTRACTION.md`; OPEN_ITEMS D30.
**ODBC recovered 2026-11-08 ~04:45 MT;** revenue and production switched back by
themselves, Label Design matched ODBC on 11-09, and the task is disabled. On 11-10
the `live_*` tables were backed up (`Backups.PlexProd__live_*_20261110`) and emptied:
a shipper Plex deleted had kept revenue on the frozen screen copy. The live branches
stay; retiring the task again means emptying the tables too. **Next outage:** once ODBC has failed in every one
of 6 hours, a failing prod run emails "ACTION NEEDED: ... start the live screens"
(`maybe_send_screens_alert` in `main.py`; logged in `etl_dispatch_log` as
`reason = 'screens-alert'`, at most daily). **ODBC can also answer with stale data**
(11-10: frozen ~08:10-12:50 MT, logins fine): every prod run logs the lag of the newest
order update / production record / shipper, and on weekdays 9-5 MT a lag of 2 h+
emails "ACTION NEEDED: Plex ODBC data is N h old" (`check_odbc_freshness`,
`reason = 'stale-alert'`). Starting steps: the runbook's
"Starting it". To tell our side from Plex's, run `scripts/plex_odbc_probe.py`
(`docs/PLEX_ODBC_PROBE.md`).

## Screens vs ODBC every 4 h; watchdog every 30 min (since 2026-11-10)

All the rules in one page: `docs/ODBC_VS_SCREENS.md`.

**Since 2026-11-11 Label Design combines, it does not switch.** The releases screen is read:
- hourly on weekdays (`plex-live-screens-releases-sync`, `RECON_ONLY=releases`);
- every 4 h with the other two screens.

`label_design_view.sql` takes ODBC's lines **plus** the lines only the screens have. Those
rows have `data_source = 'live'` and a per-row `data_label`. The push later fills their items'
blank cells from ODBC (`fill.SCREEN_FIELDS`, empty cells only, once each). It rewrites Data
Source to "...; confirmed by ODBC". Revenue never switches (Jennilyn: not time critical) and
mails only past 12 h (`RECON_REVENUE_ALERT_LAG_MIN`). `live_source.use_live` means "takes
screen rows" (always label_design). `odbc_behind` is the old switch, which main.py's alert
silencer reads.

ODBC can be down **or answer with frozen data** (11-10: 08:10-12:50 MT, every run
"succeeded"). So two Cloud Run jobs now watch from outside the ETL:
- **`plex-live-screens`** (`scripts/screen_recon.py`, Dockerfile.screens, every 4 h at :20)
  reads three Plex screens (Label Design releases, revenue, shipments; not production), compares them with ODBC and the `raw_*` tables, and writes
  a verdict per screen to `PlexOps.screen_recon` (diffs in `screen_recon_diff`).
  `PlexOps.live_source` turns `use_live` on for a report group after one `behind` /
  `diverged` / `odbc_unreachable` run and off after 2 clean ones; the job then loads or
  empties `PlexProd.live_*`. Label Design and revenue read the screens only
  while `use_live` **and** their live table is under 5 h old. Every Plex login goes to
  `PlexOps.plex_login_log` with a screenshot in `gs://voxdatalake-plex-screenshots/plex-screens/YYYY/MM/DD/`;
  a failed login emails Emilio on its own (`LOGIN_ALERT_EMAILS`), diagnosed (cause + fix, one mail
  per cause per 24 h via `login-alert` rows). A rejected/unclear login is not retried and suspends
  logins for 24 h (no lockout by repetition); after fixing, run the job with `--force-login`. Tolerance:
  `RECON_LAG_TOLERANCE_MIN` (300 in Terraform; code default 120) switches to the screens; only a lag over `RECON_ALERT_LAG_MIN`
  (360) or a non-delay verdict mails or says ACTION NEEDED (since 11-11: ODBC runs hours behind
  in the afternoon and catches up overnight). The screens job queries ODBC **live** for its comparison
  (not our `raw_*` copy), so "ODBC behind" never reflects our extraction schedule; only
  `pipeline_behind` uses the raw tables. Don't load `live_*` by hand: the job
  empties them on its next clean pass. Runbook: `docs/PLEX_SCREEN_EXTRACTION.md`,
  "Reconciliation".
- **`plex-etl-watchdog`** (`watchdog.py`, every 30 min) checks ODBC itself (`odbc_connect`: 3 of 4 Label Design runs refused; `odbc_vs_plex`: Plex's REST API has order changes our copy lacks for 6 h+, since 11-11), dispatch, Label Design,
  the screens job, raw freshness, MSL history, monthly usage, backups, the test cascade,
  schedulers and image drift (`PlexOps.watchdog_log`). Google Monitoring (not SendGrid)
  mails if its heartbeat or the recon heartbeat stops, if any email fails to send, or if
  runs are killed by timeouts. `docs/OPERATIONS.md`, "Watchdog and screen reconciliation".
- Cloud Build builds the screens image FROM the same commit's ETL image and updates
  `plex-live-screens`; `plex-etl-watchdog` is in `_ALL_JOBS`.

## Plex's REST API is Label Design's third source (since 2026-11-20)

`plex_api_releases.py`: the API (`/sales/v1/orders?status=Pending%20Fulfillment`,
`/sales/v1/releases?status=Label%20Design`; the status filter works, `orderId` is ignored) is compared
with our ODBC copy and the last releases screen read. Its UUIDs are ODBC's `Resource_ID` (all matched).
- **Trigger:** each prod Label Design run (`API_SCREENS_TRIGGER=1`, before ODBC, weekdays 5:00-17:50 MT)
  starts a releases-only screen read when a Label Design line is in neither source and changed after
  the last read. Log: `PlexOps.api_trigger_log`.
- **Watchdog `label_design_coverage`:** a line in neither source for 75 min (5 h off-hours) emails.
- **The API never pushes a line:** Monday items are keyed `<order>|L<po_line_key>` and the API has no
  integer keys, so an API-made item would be a duplicate later. Rekeying was set aside (11-20).
All angles: `docs/PLEX_API_THIRD_SOURCE.md` (hub tab "API third source").

## Every report says where its data came from (since 2026-11-10)

`PlexOps.data_freshness` (Terraform view) gives, per dataset and report group, `data_source`
(odbc | live), `data_as_of` and `data_label`. 17 reports built on `label_design_report`,
`shipping_revenue_report` or `part_production_current` end with those columns: 16 SQL files wrap
its unchanged query (`SELECT __b.*, ... FROM (...) __b LEFT JOIN data_freshness ON TRUE`), marked
"DATA SOURCE LABEL (2026-11-10)". **A new view built on one of them needs the same wrapper**, unless
it is `SELECT *` over a wrapped view (it inherits; a second wrapper duplicates the columns).
**Since 2026-12-02 the view reads stored facts** (`PlexOps.data_freshness_facts`, 20 MiB a read instead of
150): `PlexOps.refresh_data_freshness(ds)` rebuilds them when an input changed. main.py calls it after
writing one of its 4 raw tables, screen_recon after a live load, the watchdog every pass. A new input to
the view goes in `terraform/refresh_data_freshness.sql` (both the change check and the MERGE) and in
`main.FRESHNESS_INPUTS`. `docs/reports/data_freshness.md`.
Monday's "Data Source" text column (both boards) gets `data_label` from the push. The screens job
sends a digest at 9:20/13:20/17:20 MT to REPORT_TO_EMAILS.

**Every "ODBC is behind" alert asks Plex's API since 2026-11-12** (`plex_api_lag.py`): is there a Plex
order change, older than the line, that ODBC lacks? The age of ODBC's newest change also grows when
nobody works (quiet nights, weekends), which caused the 11-12 false alarms. The watchdog measures at
the last time we asked ODBC, including Label Design probes that came back "skipped", so a frozen
ODBC still shows. It mails on two failing runs in a row and owns the incident: the stale-data email
stays quiet when the watchdog already mailed it. Replay tests: `tests/test_plex_api_lag.py`.
`docs/ODBC_VS_SCREENS.md`, "One measure for every alert".

**ODBC is a copy refreshed about every 4 h** (Plex's champion, via Jennilyn; our logs show jumps at
~09:00, 13:00, 17:00 MT to data ~1 h old). A lag of 1-5 h is normal, so every ODBC alert line is 6 h
(a missed refresh) and the full screens checks run at :20 just after each refresh (01, 05 ... 21).
`docs/ODBC_VS_SCREENS.md`.

## Business rules live in one file (since 2026-11-13)

`docs/hub/business_rules.json` holds every rule about what a number means: 92 rules, each with
who decided it and when, the reports that apply it, the SQL lines that enforce it, and a read-only
`measure` query. `snapshot_data.py` re-runs the measures when they are over 7 days old (`--refresh`
forces it), so the hub's **Business rules** tab (Scorecard group) shows recent numbers. `docs/BUSINESS_RULES.md` is generated
from it (`python scripts/hub/rules_tab.py --md`). **When a report's logic or a decision changes,
change its rule in the same commit**; the milestone to-do reminds you when `reports/sql/` changed.
Its "disagreements" list holds the docs-vs-code differences found on 11-13 that are still open.

## Hand-built datasets are backed up in `custom_views/` (since 2026-11-11)

Jennilyn's `VoxScorecardsLive` has 65 views and 28 tables (11-19), built in the console and not by the
ETL. Its SQL and docs are in `custom_views/VoxScorecardsLive/`, and its table data is in
`Backups.VoxScorecardsLive__*_20261111`. The hub's **Vox Scorecards** tab lists every object, its source
and the 51 PlexProd objects her views read: **check it before renaming or dropping anything in PlexProd.**
8 of her views read the `v2_*` views (D36), so those stay. Its Monday tables come from
`monday-daily-sync-VoxScorecardsLive` → Cloud Run `monday-to-bigquery-vox` (01:00 UTC); the older paused
`monday-daily-sync` and `monday-sync-flattened` were deleted 11-19.
- **Refresh:** `python scripts/backup_custom_views.py VoxScorecardsLive`, then read the git diff.
- **Since 2026-12-03 the cloud does it too, no laptop:** `Backups.object_definitions` keeps every view /
  routine DDL (daily, a row per change, `terraform/backup_definitions.sql`), and the weekly snapshot FINDS
  every ordinary table in the hand-built datasets (`plex_mirror`, `plex_fg_prices` included) instead of a list.

## Backups leave the project every week (since 2026-12-03)

`voxdatalake-dr` pulls weekly full copies of every hand-built table, every secret (`terraform-tfvars`
included, refreshed by `./scripts/deploy.sh`) and four buckets (`scripts/dr/setup_dr.sh`, run once by an
Owner). Both projects carry a deletion lien. Never push from voxdatalake into DR: the DR account pulls,
read-only, so nothing here can delete the copies. The vault (outside Google) is `docs/DR_VAULT.md`.
Every backup only READS Jennilyn's datasets. `docs/DISASTER_RECOVERY.md`, "Off-project copies"; D48.

## The manual-data app that is live is v2 (found 2026-11-10)

The deployed app ("Vox Goals", database-direct) is **not** `deploy/manual_data_app/` (the older
sheet-based version with `pushAll`). v2 writes to BigQuery on every save, append-only, with an access
list (`PlexProd.manual_data_access`); there is no hourly push, so an old table only means no saves.
Its code is in `deploy/manual_data_app_v2/` (Code.gs + Index.html; reads `scorecard_goals_resolved`, the
live copy still reads the orphan `v2_scorecard_goals_resolved` until redeployed, D36). **Never paste
`deploy/manual_data_app/` into the live project.** Update v2 by editing only what changed, then
Deploy > Manage deployments > edit > New version.

## Picking tracker replaces the move app on `picking-app` (2026-12-01)

`deploy/picking_tracker/` (`docs/PICKING_TRACKER.md`, OPEN_ITEMS D46). **The spec is Jennilyn's Claude Doc
"Vox Picking App · Requirements v1"**; the doc has a requirement-by-requirement table. **The app never moves,
allocates or changes anything in Plex:** pickers move on the handheld. Creators make a pick from a job number;
the tablet lists each picker's picks; "Recently picked" says what went to which line for which job.
- **Plex:** REST API GETs only, live (jobs: all ~5,700 in 1 s, the number filter is ignored; operations;
  `/engineering/v1/boms?partId=`; `/mdm/v1/employees` with position, where pickers are "Technician I/II,
  Warehouse" and "Lead, Warehouse"; locations; containers, `masterUnitNo` = pallet; lots). What the API lacks
  comes from our copy: workcenter groups, location groups and job sets (`part_routing` extracts
  `Common_v_Location_Group`, `Part_v_Job_Set`, `Part_v_Job_Set_Member` since 12-01).
- **Rules and approved creators are edited on `/admin`, not in code:** config events in `PlexOps.pick_events`
  (`pick_id` `_config`). Defaults = her doc (`tracker.DEFAULT_RULES`).
- **State = `PlexOps.pick_events`** (append-only), folded in memory by ONE instance (`--max-instances=1`); a write
  reaches BigQuery before memory changes (130 ms). More than one instance or slow writes means Firestore.
  View `PlexOps.picks_done` for reporting.
- **Deploy:** Terraform first, then `PLEX_ENV_FOR_APP=test ./deploy/picking_tracker/deploy.sh` (prod for the pilot,
  week of Dec 21). Company-wide access is one IAP grant to `domain:parasolgroupinc.com` by an admin. Rollback to
  the move app: revision `picking-app-00005-jc7`.
- **Rules decided by Jennilyn on 12-03** (`meetings-reference/dec-3/`): oldest lot first, an older lot that cannot cover
  is used up, then the smallest unit that covers; two-lot pallets per lot; no usual pallet; every short line needs Pick
  partial / Leave off; Sample Room + Quarantine groups out. Shift hours: schedulers `picking-app-shift-on/-off` set the
  service-level minimum of the PRODUCTION app (5:30 AM-3:30 PM MT weekdays).
- **Two apps, one build (since 12-03):** `picking-app` = test app (Plex TEST, experiments, the team's test address),
  `picking-app-prod` = production app (Plex PROD, started fresh 12-04). Deploy both with `PLEX_ENV_FOR_APP=both`; `=test`
  only for an experiment (watchdog `picking_apps` mails after 2 days of different builds). No switch inside an app.
  The app stays a branch of this repo (it shares the Plex client, the BigQuery copy, Terraform, backups, watchdog).
  PICKING_TRACKER.md "Two apps", "Where the code lives".
- **Fail-safe for us (not in the app):** every change is a `pick_events` row and a log line; undo a creator action with
  `scripts/picking_admin.py void|restore … --yes` then `restart --yes` (void events, nothing deleted); daily snapshot
  `Backups.PlexOps__pick_events_daily_*`; email "Picking app could not save a change". `--env prod` (default) or `test`.
- **The page for people is one artifact built from git:** `docs/picking_audit_site/` (tabs as markdown, `videos.json`,
  mp4s, `build.py`) → https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z. Change the markdown, build, publish; never
  edit the published page by hand. When the rules or a decision change, update `tabs/12_guide_rules.md` /
  `13_guide_exceptions.md` / `01_questions.md` in the same PR. The owner's course (operation + code) is
  `docs/picking_course/` → https://claude.ai/artifact/BZ1UcuYP8R2bw8JNhxSqzf: change its lesson in the same PR too.
- The tests import both app folders: the tracker's must come first on `sys.path` (the old `app.py` shadows it).
- **Audit 12-02** (`docs/PICKING_AUDIT_2026-12-02.md`): the first full-flow test on live TEST data found 12 bugs, now
  fixed. Keep the checks:
  - `held_elsewhere` on every path that brings containers back;
  - `bad_serials` / `not_yours` on tick and Done;
  - an empty container answer is never trusted from the cache.

  Six rule questions wait on Jennilyn.
- **Testing it locally on TEST:**
  - the Plex key comes from Secret Manager through claude-operator, passed as `PLEX_API_KEY` / `PLEX_API_SECRET`;
  - BigQuery is read with the claude-readonly key (`GOOGLE_APPLICATION_CREDENTIALS`);
  - set `PICK_STORE=file`;
  - send the header `X-Goog-Authenticated-User-Email` to act as another user.

## Picking & staging app: moves go through Plex's screen (2026-11-20, replaced 12-01)

`deploy/picking_app/` (Flask; `docs/PICKING_STAGING_APP.md`, OPEN_ITEMS D42) lists the job sets due soon (a blend
job + one Pre-Weigh job per ingredient), suggests containers live from the REST API, and moves them to a staging
location. **No API or ODBC route moves a container** (tested 11-20: the API has scrap and retire only; ODBC refuses
any write). The move is the Move Container screen's own request, `POST
/inventory/MoveContainer/ContainerMove?sourceActionKey=11984` with `{SerialNo, Location, Putaway, Confirmed}`, sent
with the cookies of one Playwright login (`plex_web.PlexWeb`). Job sets and per-job BOM come from the SQL
Development screen through the same session. Things that bite:
- **Plex moves a Hold container without asking**: the app moves only status OK.
- **An LP number moves the whole pallet; a container moved alone leaves its pallet** (LP-087265 in TEST lost all 4).
  The app moves an LP whole when all its containers are ticked.
- **Every move is recorded in Plex as gcp.odbc.vox**; `PlexOps.picking_move_log` is the only record of who asked.
- `PLEX_ENV=test` is the code default; deploy with `PLEX_ENV_FOR_APP=test` (required; =prod for production). Production moves need
  `PICKING_ALLOW_PROD_MOVES=1`, after a supervised first move (docs/PICKING_STAGING_APP.md, "Production, moves off").
- **Cloud Run `picking-app` (deployed 2026-11-20; production with moves off 11-23; back to Plex TEST with the audit fixes) comes from `deploy/picking_app/deploy.sh`, not
  Terraform** (IAP via `--iap` is not in the pinned provider). Pay per use, max 1 instance. **claude-operator
  cannot set its IAM**: the script prints the access commands for Emilio. **The keep-warm ping gets 401 from
  IAP** (the Google-managed OAuth client takes browsers, not service-account tokens) and is not running; it
  needs a custom OAuth client (`WARM_AUDIENCE`). Terraform owns only the IAP API and the log table. The saved
  Plex login (`gs://voxdatalake-plex-screenshots/picking-app/`) is a live gcp.odbc.vox session.
- Jennilyn's Google account is `jennilyn.tockstein@`; `jennilyntockstein@` is only a mail alias (IAM rejects it).
- Container lists are cached 60 s for display only; a move always reads them fresh.
- **Audit 11-23 (`docs/PICKING_AUDIT_2026-11-23.md`):** the floor stages per job through **Plex job allocations**
  (71% of moves into PW bins were Allocated containers): the app picks a job's allocated containers first and nets
  each ingredient's demand across job sets (earlier-due sets' containers are "reserved"). Pallets are sent whole only
  when exactly the reviewed containers are on them (read live); each move is logged when Plex answers (`sent`);
  only the reviewer can approve; CSRF tokens, IAP JWT check (`PICKING_IAP_REQUIRED`). `deploy.sh` needs
  `PLEX_ENV_FOR_APP=test|prod` and refuses until the log table has `batch_id` (Terraform first).
- **Targets come from Plex history, not the Staging locations (11-23):** where material used at each work center
  was last moved (`Part_v_Container_Change2`): PW bins for Pre-Weigh, the line itself for Bottling / Labeling.
- **Every move is reviewed** (dialog, Approve / Cancel) and logged in full (before/after record, Plex request and
  answer, batch). **Undo is on the Move log** for 30 min, only for containers untouched since (live record equal to
  right after the move, no Plex history since); otherwise it shows the activity. Evidence: a third to a half of
  containers moved to the lines change again within an hour. `restore_moves.py` is Claude's admin tool only.

## Customer Notes in Plex (2026-11-09)

Plex's customer **Note** (Customer Details, NOTES section) is not in ODBC. On 11-09 the REST API ignored
it on update (200, nothing saved); **since 11-19 a PUT saves it** (tested in TEST). It was written through the screen:
`scripts/plex_customer_note.py` for one customer, `scripts/plex_customer_notes_bulk.py` for a CSV
(plan, verified batches, stop file, full action log). 1,542 notes went in on 2026-11-09 from
`docs/reference/CustomerNotesResults9.csv`; 3,015 rows were flagged and not written (OPEN_ITEMS
D31). Runbook: `docs/CUSTOMER_NOTES_BULK.md`; hub tab "Customer notes". Keep the laptop lid
open while it runs: a sleep stops it (safely) mid-batch.

**Notes on sales orders (parked 11-19, for the Vox ERP team):** Plex never copies the customer Note onto
an order; a ship-to's Shipping Instructions pre-fill the order's Special Instructions, which print on
shippers. Tests, options and API quirks: `docs/CUSTOMER_NOTES_ON_ORDERS.md` (OPEN_ITEMS D41).

## Every Plex credential is the company user gcp.odbc.vox (since 2026-11-18)

All 31 ODBC jobs (prod and test) use `var.plex_odbc_user_gcp` = `gcp.odbc.vox` and secret
`plex-access-token-prod` (name historical; test reads it too). The screens login (`plex-portal-*`) and
the REST API key (`plex-api-consumer-*`, its own Developer Portal app) are `gcp.odbc.vox` too.
`plex-access-token` and `var.plex_odbc_user` are legacy, read by nothing. Local scripts prefer the
`.env` names `PLEX_GCP_*`, as pairs (`main.local_odbc_env()`). Rotation, rollback and the full map:
`docs/PLEX_CREDENTIALS.md`. Local Docker on the Mac runs Chromium emulated and times out on Plex
pages for any user: test screens in Cloud Run.

## Customer addresses: the type is five flags (since 2026-12-09)

`customer_addresses_report` (Sales Orders pipeline) has every Plex customer address, one row each. Plex has no
single address type: `is_ship_to` / `is_bill_to` / `is_remit_to` / `is_quote_to` / `is_sold_to`, and one address
can be several, so filter on a flag, never on the `address_types` label. `Last_Updated` lands as INT64 nanoseconds
in Mountain time (`last_updated_mt`); a plain cast to TIMESTAMP failed the first view create. Most addresses have
no country in Plex itself: `country_inferred` adds USA from a US state code, a split two-word state rebuilt from
the city, or a real US zip whose city matches (`bigquery-public-data.geo_us_boundaries.zip_codes`); never from the
zip alone (88 of 754 foreign addresses have a valid US zip). Raw columns stay as Plex has them; `*_repaired` sit
beside them. All angles: `docs/CUSTOMER_ADDRESSES.md`.

## Machine data / OEE (since 2026-12-14, draft)

Conperio's A&O (Mach2 screens, pre-weigh scales) keeps its data on its own server: Auto Record Production is
off, so it never reaches Plex. Two pieces, OPEN_ITEMS D50:
- **`workcenter_oee_daily_report`** (work_orders): OEE from Plex alone, built from status log hours with each
  status's Plex flags (`Part_v_Workcenter_Status`), production records and `Standard_Production_Rate`, which is
  **per hour**. It is only as good as the operators' status entries. Rule PROD-11.
- **`deploy/ao_ingest/` (v2, 12-16)**: the endpoint A&O POSTs to. Per Gerard Lucas (Conperio), A&O sends a work
  center's CURRENT state on a status or job change and on a timer (no start/end of past statuses), so messages go to
  `PlexOps.ao_messages` / `ao_metrics` and the view `ao_status_periods` rebuilds periods. **Every choice Conperio may
  change (auth, field names, status words, time zone, batch rules...) is a versioned setting on `/admin`, not code**:
  change it there, not in `settings.DEFAULTS`, once deployed. Built, tested and merged to `main` (PR #220, 12-17), **not
  deployed**: we wait for Gerard's answers to the 7 questions sent 12-17, then deploy, then send the URL and spec.
  The deploy needs a non-read-only gcloud account (claude-operator). Since 12-21 every open question has a setting, and
  `deploy.sh --test` runs a test copy (`ao-ingest-test`, tables in `voxdatalake.sandbox`, behind IAP for Emilio and Jennilyn,
  scaled to zero) fed by `scripts/ao_fake_sender.py` (blocked once IAP is on). Production stays without IAP. `docs/AO_INGEST.md`.

## Job naming

`plex-etl-<pipeline>` for Cloud Run jobs, `plex-<pipeline>-sync` for schedulers
(plus a `-retry` variant each). Sales Orders was renamed off the legacy generic
`plex-etl` / `plex-etl-test` / `plex-daily-sync` on 2026-09-04 — it was the only
pipeline when the repo was built and kept the generic name afterwards, so
`gcloud run jobs execute plex-etl-sales-orders-test` (the obvious guess) failed
with NOT_FOUND.

**Cloud Run job and scheduler names are immutable — Terraform destroys and
recreates to rename.** That's safe (neither holds state), but a recreated job
is a brand-new job. It used to come up on `image_url` in `terraform.tfvars`,
which nothing kept current (several deploys stale on 2026-09-04 and again on
2026-10-22). **Since 2026-10-22 a new job starts on `local.etl_image`**, the
image `plex-etl-sales-orders` runs live (`var.image_reference_job`). The plan
prints it as the `etl_image` output: check it before a rename. Every job run
also logs its build SHA in `job_run_log.build`, and the batch digest flags a
job on a different build.

## Email subjects

**Sender: `bizops@voxnutrition.com`** (`report_from_email` in `terraform.tfvars` since 12-01, and
`SENDGRID_FROM_EMAIL` on `monday-to-bigquery-vox`, outside Terraform). Verified in SendGrid.

**Who gets what (since 2026-12-01):** every email goes to Emilio and bizops@ only (`report_to_emails`;
`SENDGRID_RECIPIENTS` on the Monday service). **Jennilyn gets one Morning Digest a day** (7 AM MT, the
watchdog, `digest_to_emails`), built from `PlexOps.email_log`, which `email_utils._send` writes for every
email. A new sender must go through `_send` or it is missing from her digest. `docs/EMAIL_SCHEDULE.md`.

`[Plex ETL] - {Category}: {Pipeline} — {date}`, built in `email_utils.py` from
each config's `category` plus its pipeline name. Changed 2026-09-04 — the
subject used to enumerate every `display_name` a run produced and hit **810
characters** once `sales_orders` reached 22 views. The full report list lives in
the body under "REPORTS PRODUCED".

Prod and test deliberately share a subject (the `_test` suffix is stripped) so
the two environments thread together; PRODUCTION/TEST shows as a body badge.
**This is a code change, so it ships via Cloud Build, not `terraform apply`.**

**Batches mail only at their ends (since 2026-10-21).** In each prod dispatcher
batch (same mode and hour in `etl_schedule`) and in the nightly test cascade,
only the first job emails its report and the last sends one digest,
`[Plex ETL] - Digest — {date}`; a failed or partial job always emails. The
roles are `EMAIL_ROLE`: set by the dispatcher for prod, fixed per test job in
Terraform. Details: `docs/OPERATIONS.md` § "Batch emails".

## Known friction

- **GitHub push access**: resolved once (2026-08-24, repo access fixed on
  the GitHub side, 22 queued commits pushed cleanly) — **recurred
  2026-09-17**, same exact signature: `git push origin main` fails `403
  Permission ... denied to emiliodom` while `gh auth status` shows a valid
  token with `repo` scope. Confirms this is an org/repo permission setting
  on GitHub's side that can silently revert, not something local
  git/token config ever actually fixes for good. Needs a human with GitHub
  org admin access to check repo access for `emiliodom` again — don't
  spend time debugging git/gh config locally when this shows up.
- **gcloud reauth**: `gcloud storage`/`gcloud run` calls can fail with
  "Reauthentication failed. cannot prompt during non-interactive
  execution" even though `gcloud auth list` shows an active account — an
  org security policy requiring periodic interactive re-login. Needs a
  human to run `gcloud auth login` in their own terminal; can't be
  scripted around.
- **A `terraform apply` from a `dev*` branch rolls back the other
  workstream — it happened** (the deploy guard above now refuses it). `80c6431` shipped the Label Design pivot fix
  to prod on 2026-09-22 from `dev-label-design`; that evening an apply from
  `dev-scorecard`, which never had the commit, rewrote
  `sql/label_design_view.sql` in GCS (2026-09-23 00:18 UTC) with the old
  view, and nothing noticed for two days. **Deploy only with
  `./scripts/deploy.sh`.** The guard refuses any other folder or branch, and
  `plan_review.py` prints what each change is and which project owns it. A
  file you didn't touch in that list means stop.
- **Line endings used to fake plan changes.** `core.autocrlf=true` rewrote
  files as CRLF on checkout and GCS held a mix, so on 2026-09-24, 8 of 30
  planned changes were identical content. `.gitattributes` now pins LF on
  everything Terraform uploads, and `plan_review.py` still separates
  "line-ending only" from real content changes in case an old CRLF object
  remains in GCS.

## Milestones: every merge to main backs up and lists the docs to update (since 2026-11-12)

`.githooks/post-merge` starts `scripts/milestone_sync.sh` in the background when main moves (a `git pull`
of a merged PR). It does three things:
- makes a git bundle in `~/plex-monitor/backups/`;
- takes daily BigQuery copies of `etl_schedule` and `manual_data_access` in `Backups`;
- writes a to-do in `~/plex-monitor/milestones/<sha>.md`: CHANGELOG, Cloud Build / deploy.sh, hub
  re-inject + `refresh_live_data.py`, work log, DR/onboarding docs.

**After each milestone, read the newest to-do and close it.** Hub tabs since 11-12 also include
Budget, Disaster recovery and New developer.

**The hub builds in one command on any machine (since 2026-11-12):**

```
python scripts/hub/snapshot_data.py && python scripts/hub/build_hub.py
```

Then publish `docs/hub/index_live.html`. Never patch the published HTML by hand. **A build costs ~0 in
BigQuery since 12-02:** views are not queried (metadata only), figures refresh daily (Prod only) and
rule measures weekly; it used to scan 50-62 GiB (`docs/hub/README.md`, "What a build costs"). Machine-local tabs
(Audit, Screen extraction, Customer notes) come from `scripts/hub/tab_store.py`
(`gs://voxdatalake-plex-screenshots/hub-tabs/`) when their inputs are not on this machine.
`docs/hub/README.md`. **No other company's data on this hub** (since 12-16 the QuickBooks tab lives in
quickbooks-to-biquery, and the scope check covers `docs/hub/` and `scripts/hub/`).

## Convention

**Every answer also goes into the work log (Emilio, 2026-11-11).** Emilio finds the chat hard
to keep up with, so each answer, finding, change and decision is also appended to the Claude Doc
"Plex ETL work log" (https://claude.ai/artifact/2Shqehydk8GV7a9m4Fy4w2).
- **Log:** add a row on top of its Log table (When MT · What · Detail and evidence · Next).
- **Keep current:** "Waiting on you" and "Current state".
- **Plain-words findings:** add an "Explained:" section.
- **Full conversation:** the page https://claude.ai/artifact/G3WN5k2TEH1KTvvpxQrrk6, rebuilt by
  `~/plex-monitor/build_transcript.py`.
- **Daily check:** a scan confirms nothing is missing.

Every commit that changes behavior, infrastructure, or a deployed report
gets a matching `CHANGELOG.md` entry, added in the same commit, plus a
status-line update in whichever `reports-list/`/`spreadsheets/` doc tracks
that report. Doc-only typo fixes don't need one.

**Report docs (added 2026-08-23):** every deployed `bq_view` report also
gets a business-facing doc in `docs/reports/` (see
`docs/reports/REPORT_CATALOG.md` for the template and full list) — written
for the team/ClickUp, not engineers, since the code already has comments
and the full technical history lives in `reports-list/`/`spreadsheets/`.
Any change to a report's YAML/SQL needs a matching update to its
`docs/reports/*.md` doc, in the same commit.
