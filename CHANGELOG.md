# Changelog

All notable changes to this project are documented here, most recent first.

This is a continuously-deployed internal data pipeline, not a versioned
library — there are no release tags, so entries are grouped by date
instead of a version number. Within each date, changes are grouped using
the [Keep a Changelog](https://keepachangelog.com/) categories (**Added**,
**Changed**, **Fixed**, **Deprecated**, **Removed**, **Security**) wherever
they cleanly apply.

**Convention going forward:** every commit that changes behavior,
infrastructure, or a deployed report gets a matching entry here, added in
the same commit. Pure doc-typo fixes and this file's own housekeeping
don't need an entry.

## 2026-12-23 — A&O settings page: downtime reasons can be saved; two guides

- **Fixed** (`deploy/ao_ingest/admin.html`): editing only the reason codes or "statuses that must carry a reason"
  left the page at "No changes" with Save disabled, so an answer to Conperio question 1 could not be saved by itself. A new test
  checks that the page compares every setting (31 tests). The test copy still runs the old page until it is redeployed.
- **Added** `docs/ao_guides/`: a plain-words walkthrough for Jennilyn and a study guide for the owner, built into two
  Claude artifacts by `build.py`. `.githooks/hooks.py` counts the folder as project `ao`.
- `docs/AO_INGEST.md`: known limits (same job loaded twice, `--new-key`, settings per service).

## 2026-12-23 — A&O gets its own worktree (`ptbq-ao`, branch `dev-ao`)

- `.githooks/hooks.py`: folder `ptbq-ao` is bound to `dev-ao`; A&O files (`deploy/ao_ingest/`,
  `tests/test_ao_ingest.py`, `scripts/ao_fake_sender.py`, `docs/AO_*.md`) are project `ao`, so a
  `dev-ao` commit carries only A&O files plus shared ones.
- `docs/AO_HANDOFF.md`: where A&O stands and what is next, for the session that starts in `ptbq-ao`.
- OPEN_ITEMS D50 and CLAUDE.md updated (PR #221 merged 12-22; new folder in the table).

## 2026-12-21 - A&O ingest: a setting for every open question to Conperio, and a test service with made-up data

**Added**
- `deploy/ao_ingest/settings.py`, `ingest.py`, `admin.html`: settings for the answers Gerard still owes.
  - `reasons.*` (question 1): reason code map, refuse unknown codes, statuses that need a reason, reason inside the status word.
  - `metrics.count_mode` (question 3): running totals or deltas.
  - `metrics.oee_source` (question 4): A&O's OEE, ours (A x P x Q), or A&O's else ours.
  - The admin page and the "Spec for Conperio" text follow them. Questions 2, 5 and 6 already had settings; 7 is Plex-side.
- `schema.sql`: columns `ao_messages.reason_code`, `ao_metrics.count_mode` and `oee_source` (with ALTER ... IF NOT EXISTS).
  `ao_status_periods` also splits on a reason change. `ao_metrics_latest` now handles both count modes: it sums deltas
  after a dedupe by `metric_id`, and gives each OEE part's newest value. It was checked in BigQuery on made-up rows.
- `deploy.sh --test`: service `ao-ingest-test`, tables in `voxdatalake.sandbox`, own keys, any branch. The production
  deploy is unchanged and still waits for Gerard.
- `scripts/ao_fake_sender.py`: a simulated shift of A&O traffic for four `SIM` machines, with switches for each setting.
- `tests/test_ao_ingest.py`: 4 tests for the new settings (30 in all).
- **Deployed `ao-ingest-test`** (claude-operator, 12-21), not public (claude-operator cannot grant allUsers).
  Made-up runs for 5 days, one per settings choice: all 898 messages were stored, and delta sums equal the simulator's
  totals. Results are in `docs/AO_INGEST.md`, "Test service". The sender also takes `AO_ID_TOKEN`, and its deltas
  now come from whole-unit totals.
- `deploy.sh --test` puts the test copy behind IAP (Google sign-in) for Emilio and Jennilyn (`AO_TEST_ACCESS`), so
  `/admin` opens in a browser; it still sleeps at zero instances. Production keeps the key check alone.

## 2026-12-17 - Docs: picking tracker in the DR runbook, BigQuery writes as claude-operator, three empty views explained

Docs only; nothing deployed changes.

**Changed**
- `docs/DISASTER_RECOVERY.md`: the picking app row described the retired move app. It now covers the two picking
  tracker services (`picking-app-prod`, `picking-app`), `PlexOps.pick_events` and its daily snapshot, the
  `PLEX_ENV_FOR_APP=both` deploy and `scripts/picking_admin.py`.
- `docs/ONBOARDING.md`: the folder table lists `ptbq-picking-tracker`.
- `docs/CLAUDE_CODE_IAM.md`: BigQuery writes as `claude-operator` work through
  `CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT` (bq has no impersonation flag).
- `docs/OPEN_ITEMS.md`: D32's three empty views explained (Vox does not use Plex cell genealogy; every PlexProd
  checksheet has no status, so the gate stats never get a month). D22 (1) checked: 47 releases sit on 2-3 jobs but
  no row of `sales_order_allocation_report` repeats today. D37 closed: order 1042's item, created from the
  12-16 13:21 screen read, was filled at 17:08 with Data Source "...; confirmed by ODBC 12-16 17:08 MT".

## 2026-12-17 - A&O ingest: merged to main, reply sent to Conperio, deploy waits on their answers

### Changed
- **`deploy/ao_ingest/` v2 merged to `main` (PR #220); not deployed.** `deploy.sh` stopped at its first step
  (BigQuery `PlexOps` table create denied for `claude-readonly@voxdatalake`), so nothing was created.
- **Reply to Gerard Lucas and Niklas Ahlgren (Conperio), 12-17:** the endpoint shape as scoped, and 7 open questions
  (reason codes, event time and zone, totals vs deltas, OEE method, machine names, outgoing IP, equipment line logs).
  Address and spec go out after the answers; the call follows with the endpoint deployed. `docs/AO_INGEST.md`,
  `docs/OPEN_ITEMS.md` D50.

## 2026-12-16 - A&O ingest endpoint v2: Conperio's real shape, and a settings page (built, not deployed)

### Changed
- **`deploy/ao_ingest/` rebuilt on Gerard Lucas's answers (Conperio, 12-16).** A&O has no start/end time of past
  statuses. It sends a work center's current state (status, job, part) on a status or job change and on a timer, with
  counts and OEE per hour, shift and day, and counts per setup. So one message = one work center at one moment:
  - `POST /v1/messages` (`/v1/events` still works) writes `PlexOps.ao_messages` and `PlexOps.ao_metrics`.
  - The view `ao_status_periods` rebuilds start/end from consecutive messages (checked on sample rows).
  - `ao_metrics_latest` keeps the newest running totals per period.
  - The never-deployed `ao_machine_events` table is replaced.
  - Every call, refused ones included, goes to `PlexOps.ao_ingest_calls`.
  - `?dry_run=1` shows what would be stored without storing it.

### Added
- **Settings, versioned in `PlexOps.ao_ingest_settings`, edited on `/admin`** (separate admin key, secret
  `ao-ingest-admin-keys`). Everything Conperio may ask for after the demo is a setting, live within 30 s with no
  redeploy:
  - auth (header key with any name, Bearer, Basic, URL key) and an IP allow list;
  - body shape, batch size, all-or-nothing or partial;
  - message id required or derived;
  - time zone for times without an offset, epoch, missing time;
  - status words, work center names, field names;
  - periods, OEE percent or fraction;
  - pause, late threshold.

  The page also has **Try a message** (dry run with draft settings), **Spec for Conperio** (the how-to-send text from
  the settings), **What arrived** and **Versions** (roll back). 26 tests. `docs/AO_INGEST.md`.

## 2026-12-16 - Screens check: a line that left the screen and came back is not a disagreement

### Fixed
- **False "ACTION NEEDED: Plex ODBC is behind or disagrees with the screens: Label Design" (12-16 10:20 MT).**
  Release 132612795 (order 627, JUIC3) showed Pending Fulfillment on the releases screen 12-14 12:22-13:22 MT,
  left it when the order went to Deposit Review (~15:00), and came back at 10:21 today after the order
  returned to Pending Fulfillment at 09:53 (Plex's API confirms). `current_run_start` ignored the 45 h
  absence and dated the value from 12-14, so ODBC's 12-14 Deposit Review update looked newer than the
  screen: "diverged". ODBC was only ~30 min behind its next refresh.
- `scripts/screen_recon.py`: a record missing from 2 reads in a row (`ABSENT_READS_BREAK`) now ends its
  run; one missing read (a screen hiccup) still does not. `first_seen_map` reads the snapshots and the
  screen's read times and applies the one Python rule (the SQL copy of it is gone). Dates can only move
  later, so the change removes false alarms and cannot add any.
- Tests: `tests/test_screen_recon.py` (one-read gap, two-read gap, replay of today's run). On the real
  snapshots the new rule dates the line 12-16 10:21 MT (old rule: 12-14 12:22).

## 2026-12-16 - Hub: no QuickBooks tab; the scope check now covers the hub

### Removed
- **The QuickBooks tab is out of the Plex Data Hub** (Emilio, 12-16: "no quickbooks on plex to big query"). It showed
  finance figures for six other Parasol companies on a hub shared with Vox [other company]. It now lives in
  quickbooks-to-biquery (`hub/build_page.py`) as its own private artifact. Deleted here: `scripts/hub/qbo_tab.py`,
  `qbo_refresh.py`, `docs/hub/qbo_atlas.html` and their tests; `build_hub.py` no longer adds or requires the tab
  (`--no-qbo` is gone), and the hub's `mcp` capability, which only its refresh buttons used, is dropped.

### Changed
- `.scope.json` no longer exempts `docs/hub/*`, `scripts/hub/*` or the QuickBooks tests, and lists QuickBooks and QBO as
  another project's terms. The History tab skips CHANGELOG entries that name another company (`.scope.json` terms).
- The Disaster recovery vault notes that the QuickBooks secrets mirrored from this project are not Vox's (pending sheet).

## 2026-12-14 - Picking app: CR4 and CR5 on in production; Drop off button no longer wraps

### Changed
- **CR4 grouped blend picks and CR5 Blend schedule are on in the production app** (Emilio, 12-14: "both now", ahead of
  the team's Tuesday test). `PICK_BLEND_PICKS` and `PICK_PLEX_WRITES` now default on in both apps (`=0` turns one off).
  CR5 writes to Plex PROD only for someone with the `blend_scheduler` role on `picking-app-prod`'s Admin page, and nobody
  has it yet. Ships with `PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh`.

### Fixed
- **The tablet's Drop off button (CR3) wrapped one letter per line** (owner's course recording, 1280 px, live in
  production): it shared a fixed 44 px column with the pallet button. The column now grows to fit its buttons.

## 2026-12-14 - Work center OEE from Plex (draft) and the A&O ingest endpoint (built, not deployed)

### Added
- **`workcenter_oee_daily_report` (Work Orders pipeline, draft):** OEE per work center per Mountain day from Plex
  alone. Availability = operating / planned hours, from the work center status log and each status's own Plex
  flags. Performance = ideal hours (quantity / `Standard_Production_Rate` per hour) / operating hours. Quality =
  good / all. It also splits the hours by kind and gives `flags_source` and `statuses`, so the first run can be
  checked. Run on 12-14 against PlexProd with a stand-in status list: Encapsulation 7 came to OEE 0.63-0.87 in the
  week of 12-07. Also new: business rule PROD-11, `docs/reports/workcenter_oee_daily_report.md` and OPEN_ITEMS D50.
- **`Part_v_Workcenter_Status` extracted** (work_orders, prod and test): the status names and their OEE flags.
- **A&O ingest endpoint `deploy/ao_ingest/` (NOT deployed):** a Cloud Run service for Conperio's A&O server to POST
  machine status, counts and OEE as JSON into `PlexOps.ao_machine_events`. It uses an API key from secret
  `ao-ingest-keys`, validates each batch all-or-nothing, and makes resends safe by `event_id`. 17 tests. Spec
  for Conperio and the going-live steps: `docs/AO_INGEST.md`. It is deployed only after Conperio confirms
  (Niklas offered "calling a web endpoint", 12-14). Ask first whether A&O can write statuses into Plex instead.

## 2026-12-15 - Hooks: a commit check keeps other companies' people and systems out (scope check)

### Added
- **`scripts/scope_check.py` + `.scope.json`, pre-commit check 7.** Jennilyn's 12-15 answers to the PCS costing decisions
  found Vox material in the PCS project: the 12-01 "PCS Sync" meeting was PCS software until 37:37 and the Vox picking app
  after it, and the PCS docs had filed the picking half as PCS requirements and named Diego (Vox) as a PCS owner. The same
  check now runs in every company repo on this Mac, each with its own `.scope.json`; the roster of who works where is
  `~/.claude/company-roster.md`. Here it blocks PCS, QSM, Ship Central and SC Logistics staff, products and systems
  (Kaya and other brands are Vox customers and pass). Deliberate mentions carry `[other company]`; the hub, CHANGELOG,
  meeting transcripts and mapping files are allowed. Override: `SCOPE_OVERRIDE="<why>"`. CLAUDE.md "Scope" section;
  `meetings-reference/dec-1/picking/README.md` says which minutes belong to which company.

## 2026-12-14 - Data Hub: "Refresh monthly" button for the QuickBooks monthly tables

### Added
- **QuickBooks tab → "Refresh monthly" view** (`scripts/hub/qbo_refresh.py`, Jennilyn 12-10). After finance changes
  something in QuickBooks Online, a button per company queues a re-pull of `ProfitAndLoss_monthly` and
  `BalanceSheet_monthly`. The page calls `parasolpipelines.qbo_control.request_refresh('<client>')` through the
  user's Google Cloud BigQuery connector (the hub now declares that `mcp` capability, `pending_tab.CAPABILITIES`).
  Safeguards: the button is disabled while a request is in flight (no double click), one refresh per company per
  15 minutes (enforced server-side by the procedure, mirrored by a countdown on the page), status polling only
  while the page is visible, an activity log, and plain-language errors (connector not connected, no permission,
  concurrent request). The queue is dispatched every 5 minutes (06:00-16:55 MT) by `qbo-refresh-dispatcher` in
  quickbooks-to-biquery (PR #23, `docs/MANUAL_REFRESH.md` there). Tests: `tests/test_qbo_refresh.py` and the jsdom
  harness `tests/js/qbo_refresh_page_test.js`.

## 2026-12-14 - Watchdog: no false "raw tables not refreshed" alert for Label Design's own tables

### Fixed
- **`raw_freshness` mailed about six tables that were current** (Morning Digest 12-14, also 11-26/27).
  `raw_Part_v_Attribute`, `raw_Part_v_Customer_Part`, `raw_Part_v_Part_Attribute`, `raw_Part_v_Priority`,
  `raw_Sales_v_PO_Line_Note` and `raw_Sales_v_Release_Status` are extracted only by Label Design, which never runs a
  full extraction: its probe re-extracts only when the Label Design queue changes. Over a quiet weekend they
  rested from Fri 12-11 17:03 MT, and at 06:12 Monday (weekend allowance over) the check fired although every
  probe that morning was clean. These tables (`watchdog.LABEL_DESIGN_ONLY_RAW`) now pass while Label Design's
  newest clean probe (`skipped` / `applied` in `PlexProd.probe_log`) is inside the same 30 h / 84 h window; a
  stopped Label Design job still alerts. `tests/test_watchdog_raw_freshness.py` keeps the set equal to the
  tables only `reports/label_design.yaml` extracts. Ships with the ETL image (Cloud Build).

## 2026-12-11 - Picking app: Jennilyn's change requests CR1-CR5 (12-10), on the test app

### Fixed
- **CR3: a pick could not be closed once its containers were moved.** A selected container at a line is "not
  eligible" in the live read, and the picker view dropped it: "0 selected", "Nothing in Plex stock passes", Mark done
  disabled (prod 12-11, job 2121: S036508/S036448/S036464 at Labeling 4; Isabel cancelled the pick). Selections are now
  snapshotted when planned or ticked; coverage uses the snapshot; a selected container is never unticked by a live
  read. At the destination it shows Delivered; somewhere unexpected, gone or a changed quantity is a warning that does
  not block. New Drop off per pallet / container and "Drop off all selected"; the material closes by itself when every
  selected container is dropped off or delivered and the need is covered (or approved short).
- **CR2: PW locations ("PW - B10", "PW-B9") are never a source** (rule `exclude_prefixes`, any case, spaces ignored,
  editable on Admin); they are destinations for Blending only (`area_destination_prefixes`).

### Changed
- **CR1: job set picks combine identical materials into one line** (need summed, each line keeps the jobs it covers;
  Recently picked lists them all). A blend job's lines are dropped when its own weighing jobs make them: in Plex PROD
  set 800 both list 12387-01VOXNU-1 (5.35 kg), so the old line-per-job pick asked for every material twice. Weighing
  jobs = part revision starting "Weigh" (WeighRaw, WeighGrm, WeighMg). `PICK_JOBSET` now defaults to on in production.

### Added
- **CR4: Make a blend pick** (`/new/blend`): find a blend, tick its open job sets (default: not picked, due in the
  window), sets whose materials differ or whose quantity is >10% off the median are flagged and left unticked; one line
  per raw material over all of them; split materials into up to 4 groups, one pick per group; cancelling one cancels
  the group. Tested on Plex TEST: 4 blends of 23049-00VOXNU-0, 44 jobs, 10 materials, in 11 s.
- **CR5: Blend schedule** (`/schedule`, role blend_scheduler on the Admin page): set the weighing and blend workcenters
  of chosen blends in one action, preview first, applied through Plex's REST API (`PUT
  /scheduling/v1/jobs/{id}/operations` with `jobOperationId` + `workcenterId` only), each change read back, a log of
  every change, Retry failed. The app's first write to Plex; `PICK_PLEX_WRITES` is on for TEST only. Found on TEST
  12-11: Plex accepts a workcenter not approved for the operation and answers 201 to an id it ignores, so the app keeps
  the approved list (Part_v_Approved_Workcenter) and trusts only the read-back. End to end on TEST: set 1054, 11 jobs
  moved and moved back, 6 s each.
- **What production gets (Emilio, 12-11):** CR1, CR2 and CR3. CR4 is hidden there (`PICK_BLEND_PICKS`, on for the test
  app, Tuesday 12-15) and CR5's Plex updates are off (`PICK_PLEX_WRITES`); nobody has the blend scheduler role there.

## 2026-12-11 - Watchdog: a Plex API outage mails on the 3rd failing run, reads retry

### Changed
- `plex_api_lag.plex_order_changes` retries a 5xx, 429 or network error twice (waits 2 s, 5 s) and
  raises `PlexApiError` with a `kind`: `auth` (401/403, not retried), `server`, `network` or
  `answer` (a short or odd body). Used by the watchdog, `main.py` and the screens job; the last two
  already fall back when it raises.
- Watchdog `odbc_vs_plex`: when Plex's API cannot be read, a Plex-side error (`server`/`network`)
  mails only on the 3rd watchdog run in a row (90 min); a key problem (`auth`) or an odd answer on the
  2nd. Pending runs say "run N of 3". The message now says whose side the error is on: 12-11 11:42 MT
  mailed "check the plex-api-consumer secrets" for an HTTP 500 that cleared by 12:12.
- Tests: `tests/test_plex_api_errors.py`.

## 2026-12-11 - QBO Pipeline Atlas brought up to date (six clients, one project each)

### Changed
- **`docs/hub/qbo_atlas.html` reflects the fleet as of 2026-12-11:** twelve services (6 reports, 5 invoice syncs,
  the monitor), six companies each in its own project, monitor at 23:00 MT in `parasolpipelines`, CI-only deploys,
  token hardening (pre-refresh write check, ~2 min save retries, end-of-run retry, version pruning). Fleet diagram
  redrawn with Ship Central and SC Logistics; their backfills and the 4Gi lesson added to Quirks. Old survey
  figures kept but labelled with their 2026-09 date.

### Fixed
- Atlas naming-trap line overlapped itself (fixed x positions); now one flowing text line.
- Hub README named the wrong Kaya views project (`marketing-dashboard-470415`; it is `-506920`).

## 2026-12-11 - Hub QuickBooks tab: Ship Central and SC Logistics scorecards, per-project reads

### Added
- **Ship Central and SC Logistics scorecards** in the QuickBooks tab, each with a Looker Studio build sheet
  (one per card), for the two QuickBooks companies onboarded today in `shipcdatalake` and
  `sclogisticsdatalake` (quickbooks-to-biquery PRs #11-#15).
- **Fleet health from live data:** `FLEET` lists the 11 pipelines with audit tables; the health view shows each
  one's last run and status, read from its client's own project (a missing table counts as no runs).

### Changed
- **The tab reads each client's own project** instead of the old `parasoldatalake` datasets, which stop updating
  after the 2026-11 move and are dropped from 2026-12-18. One `CLIENTS` entry per client and one
  `client_board()` replace the Kaya- and ODF-specific boards.
- **Reference view** rewritten for one project per client: six clients, CI deploys, Mountain Time schedules,
  secrets per project, the new-client runbook (`docs/NEW_CLIENT.md`) and a link to the workflow page.

### Fixed
- Cash and Looker snapshot queries use `IFNULL(total_credit_cards, 0)`: a company with no credit-card accounts
  returned NULL and broke the render.
- **Pipeline atlas no longer collapses to a sliver.** Its iframe fitted its height once on load, while its
  sub-tab was still hidden, so it measured ~0 px. It now re-fits when it becomes visible or its width changes
  (`ATLAS_FIT`); checked in headless Chromium: 11,915 px tall, full atlas shown.

## 2026-12-09 - BigQuery re-measured a week after the 12-02 cuts

### Changed
- **Hub Budget tab and `docs/COST_ANALYSIS.md` carry the measured after numbers** (`scripts/bq_cost_audit.py
  --days 7`, 7 days to 12-10 02:10 UTC): 619 GiB a week, ~$10 a month (expected $4-8; 773 GiB / ~$15 the week
  before). Measured per cut: hub 174 -> 13.5, `odbc_vs_plex` 45 -> 8.4, `label_design_pending` 36 -> 16.5 (short
  of ~10: its skip rarely applies in work hours), dispatcher 80 -> 41, `data_freshness` 320 -> ~44 (1,306 reads at
  ~20 MiB + 305 refreshes). Looker Studio rose 243 -> 327 GiB (2,231 tile queries, was 1,497), which is why the
  total fell less. No code or deployed behavior changed.

## 2026-12-09 - Customer addresses: inferred USA country and repaired address fields

### Added
- **`customer_addresses_report` gains `country_inferred` / `country_source`** (Emilio): USA where the address
  proves it, from a US state code, a two-word state the import split into the city ("Jamaica New" + York -> NY,
  zip-confirmed), or a real US zip whose city matches (`bigquery-public-data.geo_us_boundaries.zip_codes`). Never
  from the zip alone: 88 of 754 foreign addresses have a valid US zip, 1 also matches the city. On PlexProd
  12-09: 2,149 inferred from the state, 1,498 from zip and city, 1,005 from Plex, 3,549 none (2,479 placeholders).
- `state_repaired`, `city_repaired`, `zip_repaired` (leading zero restored), `address_repairs` (what changed),
  `is_placeholder_address`, `state_zip_mismatch`. The raw columns are unchanged; nothing is written to Plex.
  Rule CUST-05; CUST-04 gets its measure. `docs/CUSTOMER_ADDRESSES.md`, "Repaired and inferred columns".
- `reports/plex_sql/customer_addresses_view.sql`: the Plex SQL Developer version (flags, `address_types`, USA from
  the state; not the zip + city rule, which needs BigQuery's US zip table). Not yet run in Plex. Rules CUST-04/05
  measures fixed to the hub's one-row `value` + `detail` shape. Prod verified (`plex-etl-sales-orders-tccvc`):
  same counts as test.

## 2026-12-09 - Customer addresses report: fix the first run's view error

### Fixed
- **`customer_addresses_report` failed to create on its first TEST run** ("Invalid cast from INT64 to
  TIMESTAMP"; the job still exited 0). Plex's `Last_Updated` lands as nanoseconds since 1970 in Mountain local
  time, so the column is now `last_updated_mt` (DATETIME, Mountain), read like the other report SQL. The raw
  extractions were fine (8,201 addresses, 266 countries, `31 extraction(s)`). The fixed SQL was run against
  PlexTest and compared with Plex TEST's REST API: 303 addresses of 150 random customers identical.

## 2026-12-09 - Customer addresses report (ship-to / bill-to)

### Added
- **`customer_addresses_report`** (Sales Orders pipeline, Jennilyn): every customer address with its
  type. New extractions `Common_v_Customer_Address` and `Common_v_Country` in both `reports/sales_orders.yaml`
  and `reports/test/sales_orders.yaml` (29 → 31). Plex gives the type as five 0/1 flags (Ship To, Bill To,
  Remit To, Quote To, Sold To) and one address can carry several, so the view exposes them as booleans plus
  a readable `address_types` label. Doc: `docs/reports/customer_addresses_report.md`.

## 2026-12-07 - Picking app: connection fail-safes

### Added
- **Lost connection on the tablet:**
  - a red bar shows at once;
  - forms are held with "not sent, press it again" instead of the browser's error page;
  - an unsaved tick is re-sent every 10 s and when the network returns;
  - leaving the page with an unsaved tick asks first.
- **Plex slow or down:** a Plex read gives up after 20 s (`PLEX_API_TIMEOUT`; it was 120 s per try, with 3 tries,
  past Cloud Run's 120 s cut). Pages and tick saves say "Plex is not answering ... Nothing was lost" (503), not a
  bare error.
- The table "Connection fail-safes" in docs/PICKING_TRACKER.md lists every layer. Checked in WebKit offline/online.
  53 tests pass (1 new); test_picking_app 35 pass.
## 2026-12-07 - Picking test app: picks by job set (Blending / Pre-Weigh)

### Added
- **One pick per job set** (Jennilyn, 12-07; test app only, `PICK_JOBSET`, off in production). New pick takes a job set
  number and makes one pick with a line per member job's material, each with its job number. Closed jobs are left out,
  and one container is never suggested on two lines. Plex TEST, set 595: 17 jobs, 17 lines, 208 containers,
  0 duplicates, about 7 s. 52 tests pass (1 new, including that production has it off).
## 2026-12-07 - Picking app: Quality Released Staging picked from; safeguards from the first day of real use

### Changed
- **Quality Released Staging is picked from** (team, 12-07). Customer Returns stays excluded by name.
- **Safeguards from production use on 12-07** (22 picks, 151 tick saves, 8 lines done):
  - Reopen and Leave off take a second tap within 4 s. A picker reopened a line she had just finished, three times in
    three minutes.
  - A tap on a pallet row opens its containers instead of ticking or unticking the whole pallet. One picker flipped a
    9-container pallet about 12 times in a minute.
  - Every list shows "Job N · material" under the pick name. 17 of 22 picks shared one name.
- 51 tests pass.
## 2026-12-07 - Picking app: a double tap saves once; friendly errors; dark-mode contrast

### Fixed
- **A double tap saved twice** (audit with a Sonnet and a Haiku reviewer, reproduced on a local copy). Three taps on
  Create pick made three picks, and two devices marking a line done at once wrote two events. Fixes:
  - every POST form now sends a one-time token that the server keeps, and its buttons are disabled until the page
    answers;
  - checks for done, reopen, take, cancel and reopen run under the store's write lock (`store.add(guard=)`, `Refused`).

  Verified: 4 simultaneous taps gave 1 pick, and 3 devices at once gave 1 done. Production had no duplicates (the
  12-07 near-pairs were deliberate splits).
- **Errors:**
  - 400, 403, 404 and 500 show a page with a way back (they were bare server pages);
  - a failed save no longer shows the raw database error;
  - a tick save that gets a sign-in or error page says so, with a reload link;
  - New pick keeps Create pick off while a line is re-read, and says so if Plex does not answer;
  - a stuck submit gives up after 25 s with a "check before retrying" message;
  - the iPad home-screen icon requests (the only errors in production) answer 204.
- **Dark mode:** white text on buttons was 2.4:1 (accent) and 2.5:1 (green); it is now 5:1 or more. On phones, the
  Admin page no longer scrolls sideways, and New pick inputs fit.
- 50 tests pass (3 new).
## 2026-12-07 - Picking app: 201-204 locations back in; full iPad and workflow pass

### Fixed
- **201-204 locations were never suggested.** In Plex they are location group Quality Holding (567 locations), which the
  rules excluded, so the written rule "not 205*, 201-204 stay in" never took effect. The group is no longer excluded
  (team, 12-07: "we want 201-204 locations, just avoid 205"); its two other named locations, Customer Returns and
  Quality Released Staging, are excluded by name. 205 stays out (Quarantine group and the 205* pattern). Production has
  no Admin override, so the new default applies at deploy.
- **iPad pass** (two Haiku and two Sonnet reviewers, findings checked against the code and re-rendered in WebKit at
  810-1194 px):
  - on touch screens, inputs are 16 px (iOS no longer zooms the page) and controls are 44 px; board menu buttons 44 px;
  - the page bottom stays clear of the "tap to refresh" bar and the toast;
  - New pick under 1000 px shows each material as a block, so Suggested pick and Check are no longer off to the side;
    "+N not eligible" opens its breakdown (it was a tooltip, unreachable by touch);
  - the Destination list really drops other areas' lines on iOS (hidden optgroups showed anyway);
  - "Other" on Who's picking opens full width (names were cut off);
  - the picker rows also wrap on iPads older than iOS 16 (no container queries); Report a problem opens there too.
- **Picker workflow:**
  - another picker's pick says so at the top and cannot be ticked;
  - a line left off by a creator redirects with a message (was a 404);
  - a reported problem shows on the picker's line;
  - "Not covered yet" gives the numbers;
  - the sidebar says "in progress" instead of "not started";
  - save errors show in red;
  - a line with nothing eligible says to report a problem;
  - Recently picked marks cancelled picks.
- 47 tests pass.
## 2026-12-07 - Picking tablet: rows fit the iPad, the plan stays visible

### Fixed
- **Picker view rows on iPad** (Diego, production): fixed column widths cut off the quantity and the pallet button
  (▾) on wide screens and hid Lot / Best by under 900 px (Safari with the sidebar open). The row is now a grid sized
  to the card: one line when it fits, two lines when it does not (Lot and Best by on the second line); nothing hidden or
  cut. Checked in WebKit at 1194 and 810 px.
- **"Nothing planned" after unticking** (Gary, job 4966): unticking every container emptied Recommended although the
  pick had a plan. Planned units now stay in Recommended, unticked. Tests (44 pass; the plan test fails on the old code).
## 2026-12-03 - Picking test app: test banner

### Added
- The test app shows a striped banner under the navigation bar on every screen (tablet included): "THIS IS A TEST
  ENVIRONMENT CONNECTED TO PLEX TEST", practice picks only, with a link to the production app (`PICK_PROD_URL`).
  Not shown on production. Test `test_test_app_shows_the_test_banner_on_every_screen` (42 pass).
## 2026-12-03 - Picking: a test app and a production app, one build

### Added
- **Two Cloud Run services from one image:** `picking-app` stays the test app (Plex TEST: features and experiments
  first); `picking-app-prod` is the production app (Plex PROD, started fresh). `deploy.sh` takes
  `PLEX_ENV_FOR_APP=both` (build once, deploy both; the normal deploy), `test` or `prod`.
- Watchdog `picking_apps`: mails when the two run different builds for more than 2 days (`tests/test_watchdog_picking_apps.py`).
- Shift hours, the scaler's permission and the restart in `scripts/picking_admin.py` now target the production app;
  the write-failure alert covers both. `scripts/picking_copy_config.py` is kept but optional (production starts fresh).
- docs/PICKING_TRACKER.md "Two apps" and "Where the code lives" (stays a branch of this repo: it shares the Plex client,
  the BigQuery copy, Terraform, backups and the watchdog).
## 2026-12-03 - Picking: second audit, go-live tooling

### Added
- `docs/PICKING_AUDIT_2026-12-03.md`: the 12-03 decisions checked (84/84 lines against an independent version), the
  agent's workflow run (24/26, one bug fixed), real use on TEST, two new data questions (placeholder lot dates, many lots).
- `scripts/picking_copy_config.py`: copies the current TEST Admin settings (creators, pickers, rules) to production at
  go-live (9 today); dry run by default.
- Hub: second audit, new questions, go-live steps.
## 2026-12-03 - Picking tracker: fail-safe (logs, daily backup, undo)

### Added
- **Undo for us, not in the app:** `scripts/picking_admin.py` (history / show / void / restore / restart). A `void`
  event names earlier events; `tracker.active` makes the app (and `PlexOps.picks_done`) skip them; nothing is deleted.
  Tests `test_admin_void_undoes_a_creator_action_and_keeps_the_rows`, `test_void_also_undoes_admin_config` (41 pass);
  dry-run of `restore` on a real TEST pick (job 5777) shows the state before and after.
- **A log line per change** (`pick event <kind>` with event id, pick, actor, picker) and the tick path now logs write
  failures like the rest.
- Terraform: `backup_pick_events_daily` (snapshot 00:30 MT, 35 days); log metric `picking_app_write_failures` +
  alert "Picking app could not save a change" (ops email). `picks_done` skips voided events (same 13 rows today).
- docs/PICKING_TRACKER.md "Fail-safe".
## 2026-12-03 - Picking tracker: Plex PROD / TEST banner with the copy refresh time

### Added
- Header: "PLEX PROD" (green) or "PLEX TEST" (amber; the PROD badge used to be hidden), plus "Live from Plex · Copy
  refreshed <time>": when our BigQuery copy of the reference data (location groups, job sets, workcenter groups) was
  last rewritten (`copy_refreshed`, table metadata, cached 10 min). Tooltips say what is live and what comes from the
  copy. Test `test_header_says_which_plex_and_when_the_copy_was_refreshed` (39 pass).
## 2026-12-03 - Picking audit 12-03: fixes

### Fixed
- **A cancelled pick could still be ticked and marked done** on the tablet (audit agent, 12-03): tick, Done, Reopen and
  Take now refuse ("… was cancelled. Ask a creator to reopen it"); opening a cancelled pick on the tablet goes back to
  the picker's list instead of suggesting replacement containers. Test `test_audit_1203_nothing_changes_on_a_cancelled_pick`
  (fails on the old code; 38 pass).
- Hide on Admin says the person is still findable under Other.
## 2026-12-03 - Picking shift hours: scaler permission on the service

### Fixed
- `picking-scaler` was denied `run.services.update` on every run: the project-level binding's `resource.name`
  condition never matches for Cloud Run (no resource attributes reach the condition). The custom role is now granted on
  the picking-app service (`google_cloud_run_v2_service_iam_member`); applied by an Owner with `./scripts/deploy.sh`.
## 2026-12-03 - Picking tracker: Jennilyn's 12-03 decisions

### Changed
- **Suggestion order** (`tracker.suggest`, decisions 1, 3, 4): oldest lot first; a lot that cannot cover what is
  still needed is used up whole (her "use up that two kilos first"); in the lot that covers the rest, the smallest
  container or pallet that covers it, else the largest first. "Usual pallet" is gone (pallet sizes are not standard);
  a pallet holding two lots is one unit per lot. Live on Plex TEST: job 3240's product line 9,159 → 1,801; job 127 lids
  1,612 → 900.
- **Excluded location groups** (decision 6): + Sample Room (Component Sample Room, Sample Room, SR-A/B …) and
  Quarantine. Supply Crib, Subcontractor and Bottling Return stay.
- **Create pick** (decisions 2, 3, 5): a short line starts undecided and Create pick stays disabled until each has
  Pick partial or Leave off (the server refuses too); a line notes "No lot on N: expiry not checked" and warns "Uses N
  lots" at 3 or more; an unticked line says "Left off", not "Covered".
- **Shift hours** (decision 7, Terraform): `picking-app-shift-on` (weekdays 5:30-14:30 MT, hourly) and
  `picking-app-shift-off` (15:30) set picking-app's service-level minimum instances to 1 / 0 through the Cloud Run API,
  as the new `picking-scaler` account (custom role `pickingAppScaler`, conditional to picking-app, plus actAs on the
  runtime account). About $4 a month; no new revision (tested 12-03 with minInstanceCount 0).
- **Flagged items fixed:** the board's "…" menu opens over the table instead of being cut off; Leave off / put back
  on and picker Hide / Show confirm; a job with no BOM explains why there is nothing to pick and Create pick is off.
- Tests: the two tests of the old order replaced by `test_decision1/3/4/5/6_*`, plus `test_leave_off_and_hide_say_so`
  (37 pass).
## 2026-12-03 - Picking tracker: last-seen screens while the app starts

### Added
- `deploy/picking_tracker/sw.js` (service worker, served at `/sw.js`): during a cold start (app not answering within
  1.5 s, or unreachable) the pick board, Who's picking and Recently picked show this device's last copy at once, greyed
  out and read-only with an "as of" banner, and reload themselves when the app's warm-up is done. Working screens
  (picker view, Create pick, pick pages, Admin) are never cached. Tests: `tests/picking_sw_test.mjs` (7 cases in node)
  and 2 pytest tests (33 pass). Checked in Chrome against Plex TEST: copy shown while the app was down, live board
  again ~9 s after it came back.
## 2026-12-03 - Picking tracker: waking-up and loading messages

### Added
- `deploy/picking_tracker/`: a "waking up" toast while the background warm-up still loads Plex lists after a cold
  start (then "Ready."), a progress bar and loading toast on every page change ("Still working…" after 5 s), and
  "Can't reach the app" / "Back online" from the 10 s check. `/api/version` returns `warming`. Tests:
  `test_waking_up_shows_until_the_warm_up_is_done`, `test_every_page_has_the_loader_and_toast` (31 pass).
  Measured 12-03: a cold start is 6.3 s of blank page before the app can answer; only `--min-instances=1` removes it.
## 2026-12-03 - Picking audit: one page, built from git

### Added
- `docs/picking_audit_site/`: the picking audit for people as ONE artifact (Picking Tracker App Hub,
  https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z): Questions, Audit findings, Videos (player with full screen,
  0.25x-1.5x, step by step, keyboard), Flagged items, and a knowledge base (what it is, rules, exceptions). Tabs are
  markdown files, `build.py` makes the page. Replaces the Claude Doc "Picking tracker audit · 12-02" and the separate
  player page, which had to be kept in step by hand. Docs only; nothing deployed.
## 2026-12-03 - Backups survive losing the project

### Added
- **Off-project copies** (`scripts/dr/`): a DR project (`voxdatalake-dr`) pulls weekly full copies of every
  hand-built table (scheduled query `dr_copy_weekly`, run there as `dr-backup@`, read-only on voxdatalake),
  every secret (Cloud Function `dr-secret-mirror`) and four buckets (Storage Transfer). Deletion liens on
  both projects. One-time setup by an Owner: `./scripts/dr/setup_dr.sh`. Watchdog check `dr_copy`
  (Terraform variable `dr_project`, empty = skipped).
- **`backup_definitions_daily`** (`terraform/backup_definitions.sql`): `Backups.object_definitions` keeps every
  view / table / routine DDL in the project, a row each time it changes, no expiry. Replaces the laptop-only
  `scripts/backup_custom_views.py` as the record of Jennilyn's console views.
- **`terraform.tfvars` in Secret Manager** (secret `terraform-tfvars`): `./scripts/deploy.sh` copies it after
  every run when it changed (`scripts/sync_tfvars_secret.py`, never blocks a deploy). Nothing is laptop-only now.
- `docs/DR_VAULT.md`: what the recovery vault holds, outside Google.

### Changed
- **`backup_snapshots.sql` finds tables instead of listing them**: every BASE TABLE in 8 hand-built datasets
  except `raw_*`, `live_*` and `data_freshness_facts`. The hand-kept list (33) had missed 131 tables,
  `PlexOps.pick_events` (the picking tracker's only record) among them. The old list is now `required`
  (+ `pick_events`): a missing required table fails the run. Every snapshot only reads its source.
- Watchdog `backups`: checks every table that existed before the newest set, the required list, and the
  daily definitions run.

## 2026-12-03 - Label Design coverage: go-live orders are not missing

### Fixed
- **`plex_api_releases.label_design_lines`** skips orders dated before 2026-10-18 (`QUEUE_FLOOR`), the
  same floor as `label_design_view.sql`. On 12-02 the watchdog's `label_design_coverage` mailed that 4,
  then 1, lines of order 126 were in neither ODBC nor the screen. Order 126 was migrated at go-live (dated
  10-15); the team works those by hand and the queue excludes them on purpose, so they were never going to
  reach Monday. The API trigger also stops waiting for them. Test:
  `test_go_live_order_is_not_a_label_design_line`. Ships with the next Cloud Build (watchdog and ETL image).

## 2026-12-02 - Picking tracker audit: full flow on live Plex TEST, 12 fixes

### Fixed
- **Audit 12-02** (`docs/PICKING_AUDIT_2026-12-02.md`): three test agents ran the creator pages, the tablet and the
  rules against live Plex TEST data. The deployed app had never had a pick created (`pick_events` empty).
  Rules: 0 disagreements in 8,579 containers.
- **Fixes:**
  - One container on two open picks: reopen, put back on and reopen-a-line now check `reserved_serials`.
  - Tick / Done accept only a container of that material, not one held by another pick.
  - An empty Plex container answer is read again, not cached as "no stock" (two picks had been saved with an empty
    plan).
  - Only the assigned picker ticks or closes.
  - An approved-short line with nothing in stock can be closed.
  - 44 px touch targets; the whole row ticks.
  - Overage shown on Create pick.
  - Pallets kept on the pick page.
  - Destination and at least one material required.
  - Admin saves confirm.
  - A bad line index is a 404, not a 500.
- Tests: 9 `test_audit_*` (29 in all); each fails on the old code.
- Docs: `docs/PICKING_TRACKER.md`, OPEN_ITEMS D46 (six questions for Jennilyn).
- Deploy: `PLEX_ENV_FOR_APP=test ./deploy/picking_tracker/deploy.sh` (no Terraform).

## 2026-12-02 - data_freshness reads stored facts (150 MiB -> 20 MiB per read)

### Changed
- **`PlexOps.data_freshness`** worked out its inputs on every read: the newest change in 4 raw tables per
  dataset, their load times and the `live_*` read times, 15 tables at BigQuery's 10 MiB minimum = 150 MiB.
  The 16 reports with the Data Source label carry it, so every Looker tile, push and check on them paid it:
  2,185 reads in 7 days, ~320 GiB a week. The inputs now sit in **`PlexOps.data_freshness_facts`**, rebuilt by
  the new procedure **`PlexOps.refresh_data_freshness(ds)`** (`terraform/refresh_data_freshness.sql`), which
  returns after a metadata check when no input changed. The view reads facts + `live_source`: 20 MiB. Same
  columns and rules; the time-dependent parts stay in the view. Checked on 12-02: all 6 rows equal to the
  old view.
- Callers: `main.py` after a run rewrote one of the 4 raw tables (`FRESHNESS_INPUTS`, before its views and
  digest); `screen_recon.py` after a live load or empty, before it starts the push; the watchdog's new first
  check **`freshness_facts`** every pass (PlexProd), which mails if the refresh fails. None of them fail a run.
- `live_source.latest_verdicts` is ordered (it came back "history, revenue" or "revenue, history" at random).
- Docs: `docs/reports/data_freshness.md` ("How it is kept current"), `CLAUDE.md`, `docs/OPERATIONS.md`,
  `docs/COST_ANALYSIS.md`, Budget tab. Tests: `tests/test_freshness_facts.py`.
- Deploy: `./scripts/deploy.sh` (facts table, routine, view, live_source), then
  `CALL refresh_data_freshness` for PlexProd and PlexTest at once, then Cloud Build (main.py, screens, watchdog).

## 2026-12-02 - Budget tab: the 12-02 BigQuery cuts

### Changed
- Budget tab and `docs/COST_ANALYSIS.md`: hub build, watchdog and dispatcher cuts listed as shipped (~260 GiB a week,
  ~$7 a month expected; BigQuery now ~$8.5 a month projected); the Looker Studio scorecard kept as is by decision
  (executives); new candidate: materialize `data_freshness` facts (every wrapped report read pays ~150 MiB).

## 2026-12-02 - Watchdog: same checks, a fraction of the BigQuery bytes

### Changed
- **`odbc_vs_plex`** read the `PlexOps.data_freshness` view, which references ~15 tables (BigQuery bills 10 MiB
  minimum each), ~150 MiB a pass and 45 GiB a week. It now computes the view's Label Design row from its two
  sources (`raw_Sales_v_PO` newest `Update_Date`, its `__TABLES__` load time), same formulas; checked equal to
  the view on 12-02 (19:08:18 / 20:03:25).
- **`label_design_pending`** read `label_design_report` in full every 30 minutes (36 GiB a week). It now keeps an
  input fingerprint (newest change of PlexProd `raw_*` / `live_*` tables and the push log, from `__TABLES__`):
  when the last pass found 0 lines and the fingerprint is unchanged, the count cannot have risen, so the view
  is not read. Pending lines are always re-checked. Logged as `info: 0 lines, inputs at <ms>`; the run loop
  treats `info:` like `pending:` (kept in the detail) but never as pending. Two new tests.
- Needs Cloud Build (the watchdog runs from the ETL image).

## 2026-12-02 - Dispatcher reads its log once per tick (BigQuery minimum charges halved)

### Changed
- **`deploy/etl_dispatcher/main.py` `tick()`** read `PlexOps.etl_dispatch_log` three times every 5 minutes
  (open runs, the last day, logged slots) plus the schedule: 4 queries, each billed BigQuery's 10 MiB minimum,
  ~8,000 a week (80 GiB). It now reads the log once (two-day window) with SQL flags for the three windows and
  derives them in Python; settled outcomes are applied to the in-memory rows so the breaker, follow-ups and
  recovery see exactly what the old re-read returned. 2 queries a tick. New test
  `test_one_log_read_per_tick_uses_the_window_flags`; 33 dispatcher tests pass. Deployed with the
  `gcloud functions deploy etl-dispatcher` command in `terraform/main.tf`, not Cloud Build.

## 2026-12-02 - Hub build: ~0 GiB instead of 50-62 GiB per build

### Changed
- **`scripts/hub/snapshot_data.py` no longer queries views** (each `SELECT * ... LIMIT 25` and `COUNT(*)` ran the
  whole view, in both datasets): view columns come from table metadata, raw-table counts from `__TABLES__`.
  Scorecard figures are measured in PlexProd only and carried over for 24 h; business-rule measures for 7 days;
  every query is capped at 2 GiB billed; `--refresh` forces both. Measured: refresh run 18.6 GiB (was ~62), rebuild
  within the TTLs 0.02 GiB. The page's Data tab shows view columns and the query to run ("not sampled"); the
  Scorecard view offers only environments with figure values. Page 6.5 MB -> 5.7 MB.

## 2026-12-02 - Budget: BigQuery queries measured (~$15-19 a month, the largest line)

### Changed
- **Budget tab and `docs/COST_ANALYSIS.md`:** BigQuery queries were assumed $0; measured with Cloud Monitoring
  bytes billed and the BigQuery audit logs (new `scripts/bq_cost_audit.py`, read-only) they are 3.4-4.0 TiB a
  month since 11-12 (2.1 TiB before), about $15-19 after the free TiB. By system (7 days): Looker Studio 243
  GiB, hub builds 174 (50-62 GiB each), watchdog/screens 125, dispatcher 80 (all at the 10 MiB minimum),
  Jennilyn 48, Label Design push 42. Four BigQuery levers ranked first (~$8-13 together). The Label Design
  "skip before the container starts" item was dropped after measuring (~$2 a month in all; its skipped runs
  still run the API trigger and feed the watchdog).

## 2026-12-02 - Sales orders jobs get 1 GiB (headroom)

### Changed
- **`plex-etl-sales-orders` and `plex-etl-sales-orders-test` run with 1 GiB** (was the 512 MiB default). No
  out-of-memory in 30 days, but it is the largest pipeline (29 extractions, 28 views; `raw_Part_v_Flat_BOM`
  ~232K rows) and the inventory job was killed at 512 MiB today on a table of similar size. Full runs average
  ~3 min of a 30-min timeout; no split needed yet (triggers: runs past ~10 min, one table's failure holding
  back unrelated reports, or a report group needing another cadence).

## 2026-12-02 - Raw material status history live and verified

### Changed
- Docs only: `raw_material_container_status_changes_report` verified on its first prod load (2 GiB jobs,
  deploy `2026-12-02T1957Z`, execution `-sjd7c`): 251,471 raw rows, 35,104 containers, 567 parts; 18,835 status
  changes plus 35,104 first records; no missing dates. Report doc, catalog and quality list marked live.
- `reports/plex_sql/raw_material_container_status_changes_view.sql`: Plex SQL Developer copy (T-SQL `LAG`, which
  SQL Developer supports and ODBC does not); not yet run in Plex.

## 2026-12-02 - part_on_hand_inventory jobs get 2 GiB (out of memory on the new change history)

### Fixed
- **`plex-etl-part-on-hand-inventory` (and `-test`) now run with 2 GiB memory** (was the 512 MiB default). The
  first full run with `raw_Part_v_Container_Change2` read all 13 pages (250,405 rows) and was then killed for
  memory before the BigQuery write (execution `-2lm5v`, 18:59 UTC). No table was changed by the failed run.

## 2026-12-02 - Raw material container status history (Jennilyn: raw material testing TAT)

### Added
- **`raw_Part_v_Container_Change2`** in `part_on_hand_inventory` (prod and test): Plex's container change
  history, filtered in Plex to Raw Materials parts and `Change_Date >= 2026-10-14` (the conversion load), about
  250K rows on 12-02. Paged on `Change_Key` (20,000 a page, ~6 s each), probed on `Change_Key`, so it refreshes
  with the container extract, weekends included. `Part_v_Container_Change` is empty since go-live.
- **`raw_material_container_status_changes_report`**: one row per status change (old <> new) per container,
  plus each container's first row since 10-14 as its starting status; part, lot and user names joined. Old
  status comes from the container's previous change row in BigQuery, because Plex's ODBC rejects `LAG ... OVER`
  (tested 12-02) and has no old-status column. Doc: `docs/reports/raw_material_container_status_changes_report.md`.

## 2026-12-02 - Hub Pending tab: every open item, grouped by project

### Changed
- **Pending tab groups and filters by project** (`scripts/hub/pending_tab.py`): items carry `project` (and an
  optional `priority` tag); the tab shows a heading per project and a Project filter with open counts. The list
  now holds every row of `docs/OPEN_ITEMS.md` plus this week's picking, revenue and email follow-ups (86
  database documents); five items closed with evidence (API third source and trigger live since PR #159, meeting
  notes committed, revenue recon compares 716 lines, bizops@ sender live). `OPEN_ITEMS.md`: D38 closed, D46
  step 1 done, D47 added (revenue exception).

## 2026-12-02 - Revenue: two re-dated invoices count in November (manual deviation, Jennilyn)

### Changed
- **`shipping_revenue_report` gains a manual revenue-date exception** (`revenue_date_deviation` CTE, rule
  **REV-04**). Revenue stays dated by shipment (REV-02), but INV0000433 (SH00543, $107,530.00) and INV0000437
  (SH00553, $89,705.12) shipped 12-01 and were re-dated by accounting to 11-30; Jennilyn asked to count them in
  November while the team backdates the shippers. Their lines now carry `ship_date` 2026-11-30, and the new
  column `revenue_date_deviation` says "Shipped 2026-12-01, counted 2026-11-30 ...". An exception only moves a
  line earlier, so it goes inert once a shipper is backdated; then delete its entry. Flows into
  `sales_revenue_summary_report`, `sales_revenue_run_rate_report`, `revenue_vs_goal_report` and the
  VoxScorecardsLive revenue tile. Checked on PlexProd: December becomes 11 lines, $81,803.74, equal to Plex's
  Shipping Revenue screen; November 16-30 gains $197,235.12. `shipping_daily_report` (physical shipments) is
  unchanged.

## 2026-12-01 - Picking tracker brought to Jennilyn's "Requirements v1"; part_routing extracts job sets and location groups

Compared the first build with her requirements doc (15 gaps, 5 conflicts) and closed them. Traceability table:
`docs/PICKING_TRACKER.md`, "Requirements → where they are".

### Added
- **Approved creators only** create, reassign, edit or cancel picks; everyone else views and uses the tablet.
  The list is on the new **Admin page** (`/admin`), with the **pick rules** (no deploy to add a location) and
  the pickers. Config is stored as events (`pick_events`, `pick_id` `_config`). `PICK_BOOTSTRAP_CREATORS`
  (Emilio, Jennilyn) may always act.
- **Rules from her doc**: location groups Retains and Quality Holding; the named locations (Receiving ...,
  WIP - CSR, Pre-Weigh Returns); `R#-#`; expiry = the earlier of best-by and use-by; **lot lock** per line (a
  lot, or expiring on/after); **unit mismatch** flagged instead of suggested; **stay on one lot** when it covers
  the need after older partials; partial pallets first.
- Create pick: job set, error on a closed job, area and destinations from the Plex **workcenter group**
  (Blending gets Pre-Weigh Staging), needed-by today, include checkboxes, a kept short line is approved short in
  the creator's name.
- Picker view: mark done only when covered or approved short, then on to the next material; approved-short
  banner; problem reasons; **Refresh** flags a moved or gone container and ticks a replacement; back to
  "Who's picking" after 5 idle minutes. Tablet: area remembered, "Other" joins the picker list, Recently
  picked link.
- Board: priority-first sort, tiles follow the area and click through, area remembered, new pick highlighted,
  ··· menu (reassign, priority, edit, containers, cancel), refreshed in place every 60 s and on any change.
- Recently picked: every serial with quantity, lot and the location it came from.
- **`reports/part_routing.yaml` + test copy (21 extractions each):** `Common_v_Location_Group`,
  `Part_v_Job_Set`, `Part_v_Job_Set_Member` (raw tables only; no report view changes). The API has no location
  groups or job sets. The three views were checked in Plex TEST's SQL screen.

### Changed
- Removed the extra exclusions of the first build (shipping, Component Sample Room) and the Encapsulation area:
  not in her doc. Deploy against **Plex TEST** first (`PLEX_ENV_FOR_APP=test`), production for the pilot.
- Plex reads: lots and part names in parallel with containers; one read per key while many tablets refresh;
  containers cached 60 s.

## 2026-12-01 - Picking tracker: assign and track picks, no moves (replaces the move app on `picking-app`)

Jennilyn's wireframe ("Vox Picking App Wireframe", 5 screens) and the 12-01 meeting (second half,
`meetings-reference/dec-1/picking/`): Diego's team wants to make pick lists by job number, give them to
pickers, and see what was picked for which job. **Nobody wants moves in the app**: pickers move in Plex on
the handheld, where Plex stamps who and when. Full write-up: `docs/PICKING_TRACKER.md`.

### Added
- **`deploy/picking_tracker/`** (Flask): Pick board, New pick (job number looked up live), pick detail,
  Who's picking (shared tablet, no login), Picker view (pallets collapsed, running total, ticks saved as
  they happen), Recently picked (last 5 business days per line/job). Screens re-check every 8 s and
  refresh when a pick changed anywhere.
- **Every Plex read is live, through the REST API only** (no Plex web login, no SQL screen, no Playwright):
  jobs (all ~5,700 in 1 s), job operations, BOM by part (`/engineering/v1/boms?partId=`), parts,
  employees with position (`/mdm/v1/employees`: the pickers), locations, containers, lots. Probed 12-01
  in TEST and production, GET only.
- **Rules** (`tracker.py`): status OK or Released, not past use-by, not at a line (work-center locations)
  or in 205-*, R5-*, R and D, z**DO NOT USE**, Pre-Weigh Waste, shipping, the sample rooms
  (`PICK_EXCLUDE_LOCATIONS` until Jennilyn's list), not on another open pick; first-expiring lot first,
  partials first, whole pallets while the need is bigger than the pallet, then containers off a pallet.
- **`PlexOps.pick_events`** (Terraform, partitioned, append-only): every change to a pick. The app (one
  Cloud Run instance) folds it into state in memory and writes before applying. Measured 12-01: a write
  130 ms median (max 350), a full read about 1 s, so BigQuery stays; Firestore only if that changes.
- **`PlexOps.picks_done`** (view): one row per material marked done or short, with job, destination,
  picker and containers, for reporting (Data Studio).
- Tests: `tests/test_picking_tracker.py` (rules, suggestion, folding, the screens against a fake API).
- **Deploy:** `deploy/picking_tracker/deploy.sh` (+ `cloudbuild.yaml`, `Dockerfile`: slim Python, 307 MB, no
  browser) to the existing Cloud Run service `picking-app` (same URL and IAP access), one instance, 512 MiB.
  Rollback to the move app: revision `picking-app-00005-jc7`. Docs: `docs/PICKING_TRACKER.md`, OPEN_ITEMS D46
  (D42 superseded), CLAUDE.md.

## 2026-12-01 - Emails: Jennilyn gets one morning digest; everything else to Emilio and BizOps

### Changed
- **Recipients:** every ETL, screens, watchdog and Monday-sync email now goes to
  emilio.dominguez@ and bizops@voxnutrition.com only (`report_to_emails`; `SENDGRID_RECIPIENTS` on
  `monday-to-bigquery-vox`). Jennilyn and marketing@parasolgroupinc.com are off the stream.
- **Sender:** `report_from_email` is bizops@voxnutrition.com for all ETL jobs (held since 11-20, D43;
  Emilio decided 12-01 to flip without waiting for SendGrid domain authentication).

### Added
- **`PlexOps.email_log`** (Terraform, 180 days): one row per email any job sends (time, job, prod/test,
  kind, subject, needs-action flag, recipients, SendGrid status or error, plain-text body). Written by
  `email_utils._send` inside Cloud Run jobs only; best effort, never blocks a send.
- **Morning digest** (`watchdog.py`): the first watchdog pass at or after 7:00 AM MT sends one email
  to `digest_to_emails` (Jennilyn, Emilio, BizOps): emails that needed action first with their key
  lines, the rest grouped by subject, test emails as one line, send failures, and the Monday
  scorecards sync's last refresh. Once a day (a `morning_digest` row in `watchdog_log`); a missed pass
  catches up. Tests: `tests/test_morning_digest.py`.

## 2026-12-01 - Screens: Shipper History no longer fails at a month boundary

### Fixed
- **`plex-live-screens` history screen failed from 12-01 09:21 MT** ("Shipper History: line 35685436
  returned twice", watchdog `screens_job` and the screens digest mailed ACTION NEEDED). Plex treats
  the screen's `ShipDateEnd` as an inclusive date, so November's window (end 12-01) also returned
  12-01's shipments (512 -> 514 -> 531 lines through the day) and December's window returned them
  again. 11-01 was a Sunday with nothing shipped, so the first boundary passed unnoticed.
  `fetch_history` now keeps the first copy of a line that an earlier window already read (the rule
  Shipping Revenue has had since 11-13) and still fails on a line repeated inside one window.
  Nothing was loaded wrong: the read failed whole, and the history screen only feeds the
  reconciliation, not a report. Test: `tests/test_screen_history_windows.py`. Ships with Cloud Build.

### Deployed
- The 12-01 weekly-backup fix: `backup_snapshots_weekly` updated by `./scripts/deploy.sh`
  (tag `deploy/2026-12-01T2057Z`); watchdog image by Cloud Build from `2311895`.

## 2026-12-01 - Jobs audit; weekly backup no longer stops at a missing table

Audit of 11-23 to 12-01: `docs/JOBS_AUDIT_2026-12-01.md`. ETL healthy; all 28 failed prod runs were
Plex refusing ODBC logins (D20 windows), each recovered by the breaker. No Terraform drift.

### Fixed
- **`backup_snapshots_weekly` skipped its last 3 tables on 11-23 and 11-30**: the renamed Monday
  table `stalled_win_lost_18409621334` no longer exists and stopped the loop, so
  `stalled_won_lost_18409621334`, `part_usage_monthly` and `manual_data_access` were not backed up.
  `terraform/backup_snapshots.sql`: old name removed; each snapshot in its own `BEGIN ... EXCEPTION`, so
  a missing table is skipped, the rest are taken, and the run fails naming every skipped table (D44).
- **Watchdog `backups` check** also requires every listed table that exists to be in the newest full
  set (it only counted 20+ tables, and 30 of 32 passed). `backup_snapshots.sql` is copied into the
  ETL image (`Dockerfile`). Tests: `tests/test_watchdog_backups.py`.

### Found (no code change)
- `msl_demand_daily` has no row for 11-24 (Google failed to start the scheduled query; cannot be
  rebuilt). OPERATIONS: re-run the same day.
- Two people refused BigQuery queries since 11-02 (D45).

### Not deployed
- After merge: `./scripts/deploy.sh` (1 change: `google_bigquery_data_transfer_config.backup_snapshots_weekly`),
  then Cloud Build for the watchdog image (`watchdog.py`, `Dockerfile`).

## 2026-11-23 (late night) - Picking app: fixes for the three Opus audits

Findings and status: `docs/PICKING_AUDIT_2026-11-23.md` (evidence SQL and repro tests in `docs/picking_audit_2026-11-23/`).

### Fixed
- **Allocations** (audit 2 #1): containers Plex allocated to the line's job are picked first or count as there (any of
  the line's destinations); allocated to another job = reserved; Allocated with no row in Plex's copy = blocked. The
  default target is where the job's allocated containers already are. `Part_v_Job_Allocation` via the SQL screen.
- **Demand netting** (audit 2 #2): each ingredient's lines in sets due within 30 days are served in due order; what
  earlier sets use is "reserved" on later ones (sets 756-763 no longer share one receipt).
- **Pallets** (audit 1 #1, #2): a pallet is sent whole only when exactly the reviewed containers are on it (read live,
  any part); re-checked on Approve; undo sends a pallet back only when every container on it qualifies.
- **Logging** (audit 1 #3, #6): each move logged when Plex answers (`sent`), then after the read-back (`move`); a
  Plex-confirmed move stays undoable; file-log errors never cut a batch short; refused gate attempts logged.
- **Security** (audit 1 #4, audit 3): escaped 404 page, CSRF tokens on every POST, CSP and no framing, IAP JWT verified
  when `PICKING_IAP_REQUIRED=1`, only the reviewer approves, serial must belong to the part, encoded API paths,
  bounded parameters, locked plan store, capped result messages, our "Remove from Master Unit" not outside activity.
- **Ops**: `deploy.sh` requires `PLEX_ENV_FOR_APP` and refuses until the log table has `batch_id`; uses
  `picking-app-sa` / `picking-app-secret` once an admin creates them (commands printed); pinned dependencies; the
  container runs as `pwuser`; the move log joins the daily milestone backups.
- **Docs**: time saving recomputed from Plex's full history (17,631 screen moves / 30 days; ~147 h a month at 1 min,
  to be timed); the "PW bins are a stocked buffer / no per-job staging" conclusion withdrawn; counts corrected; the
  service's state after these fixes is **Plex TEST** (`PLEX_ENV_FOR_APP=test`).

### Not deployed
- After merge: `./scripts/deploy.sh` (the log columns, reviewed: 1 change), then `PLEX_ENV_FOR_APP=test ./deploy/picking_app/deploy.sh`.

## 2026-11-23 (night) - Picking app: undo on the Move log with a limit; new demo videos; old ones withdrawn

### Added
- Move log page: one row per batch with **Undo…** (30 min, `PICKING_UNDO_MINUTES`) or **Activity**. Undo reads Plex
  first and puts back only containers exactly as we left them (live record equal to right after the move, no Plex
  history since but our move); for the rest it shows the activity since the move from `Part_v_Container_Change2`
  (time, action, location, quantity, status, LP, who). Approve re-reads live. Logged as `undo-review` / `restore`.
  Evidence for the limit: after a move, 37% (Bottling) and 49% (Labeling) of containers change again within 1 h.
  `deploy/picking_app/undo.py`; `restore_moves.py` stays as Claude's admin tool.
- Second take of the demo videos (targets from history, review dialog, undo and its limit), on the hub tab, in
  GCS `picking-app/videos/2026-11-23-v2/` and Downloads. Recorder `record_demo.py` (local or deployed).

### Removed
- The first-take videos (moves to Staging locations) from the hub, GCS and Downloads (Trash), and the 11-20 demo.

### Changed
- Pick list labels: "there" (at the chosen target) and "other target" instead of "staged".

### Not deployed
- After merge: `./scripts/deploy.sh` (log columns from #166) and `./deploy/picking_app/deploy.sh` on Plex TEST.

## 2026-11-23 (late) - Picking app: real targets from Plex history, review dialog, full move log, restore tool

### Changed
- Targets: no longer the four "... Staging" locations. Each pick line offers where material used at its work
  center was moved before use in the last 45 days (Plex `Part_v_Container_Change2` via the SQL screen, cached 6 h):
  PW bins for Pre-Weigh, the line for Bottling / Labeling, machine or CSR rack for Encapsulation. Staging stays last.
  The server accepts only a listed target.
- Moving: "Review move…" opens a dialog with every container, from, to and what happens (pallet / single / not
  moved and why); Approve or Cancel. Approve re-reads live and skips anything changed since the review.

### Added
- `PlexOps.picking_move_log` columns (Terraform): event, batch_id, part, before/after records, the exact Plex
  request and raw response, status, timing, user agent, revision. Events: preview, cancelled, move, refused, restore.
- `deploy/picking_app/restore_moves.py`: puts a batch (or serials) back, dry run by default; tested on Plex TEST.

### Not deployed
- Needs `./scripts/deploy.sh` (Terraform: the new columns) and `./deploy/picking_app/deploy.sh` with
  `PLEX_ENV_FOR_APP=prod` (moves stay off) after merge.

## 2026-11-23 (evening) - Picking app on Plex production, moves off

### Deployed
- `picking-app-00004-29z` (71794da) with `PLEX_ENV=prod`; `PICKING_ALLOW_PROD_MOVES` not set. Checked through IAP:
  "PLEX PROD · moves off", 104 job sets, set 221 live in 5.4 s, Move buttons disabled, a forced move refused.
  Before moves go on: staging target per area, one supervised single move and one pallet move in production
  (`docs/PICKING_STAGING_APP.md`, "Production, moves off").

## 2026-11-23 (afternoon) - Picking app: demo videos, time-saved evidence, hub videos

### Added
- Three captioned demo videos of the deployed app (Plex TEST) plus a combined one, on the hub's Picking &
  staging tab (`scripts/hub/picking_tab.py`, files under `videos/`), in GCS
  (`picking-app/videos/2026-11-23/`) and Emilio's Downloads. Recorder: `deploy/picking_app/record_demo.py`.
- `docs/PICKING_STAGING_APP.md`: "Where the team's time goes" (production: 2,061 single-container moves and
  13,508 pallet-moved containers in 30 days, lower bounds; 7 containers in 5.8 s with one click in the app),
  "Demo videos", and the live tests on revision 00003.

### Deployed
- `picking-app-00003-qhl` (71794da, PR #164) by Emilio; live tests passed.

## 2026-11-23 - Picking app: live audit and tests; Move log page and queueing fixed

### Fixed
- `/log` read BigQuery with `ORDER BY at` (`at` is reserved), failed, and showed only the instance's own
  file. Now `` `at` `` (`LOG_SQL`).
- Cloud Run `--concurrency` 8 → 40 and gunicorn 40 threads: a page left mid-load no longer makes the next
  page wait about 10 s. Plex API calls stay capped at 16 per instance (`PICKING_API_PARALLEL`).
- `/favicon.ico` answers 204 instead of 404.

### Added
- `deploy/picking_app/live_test.py`: live tests of the deployed app through IAP in a real Chrome
  (`--login`, `--move` moves one TEST container and puts it back). Results of the 11-23 run:
  `docs/PICKING_STAGING_APP.md`, "Live audit and tests".

### Not deployed
- Needs `./deploy/picking_app/deploy.sh` after merge (the concurrency flag is in it).

## 2026-11-20 (evening) - Picking app: pick list opens at once with loaders; pooled API connections

### Changed
- `deploy/picking_app`: `/set/<no>` opens at once with a loader per ingredient; each ingredient's live
  containers load from the new `/set/<no>/line/<part_id>` fragment as Plex answers (`?all=1` = old one-go
  page). Live data only (Emilio: old data is not acceptable), so the SQL-screen shortcut was measured and
  set aside: in production it reads the ODBC copy.
- `plex_api.py`: one pooled `requests.Session` instead of urllib per call (about 20% faster).
- Dockerfile: gunicorn 12 threads (was 8).
- Measured, not used: 32 threads, API filters (all ignored), SQL screen. SQL screen writes refused (TEST).
  `docs/PICKING_STAGING_APP.md`, "Speed (third pass)".

### Not deployed
- Needs `./deploy/picking_app/deploy.sh` after merge.

## 2026-11-20 - Picking app deployed to Cloud Run (Plex TEST); keep-warm ping parked; sender stays marketing@

### Deployed
- Terraform (3 changes): `iap.googleapis.com`, `PlexOps.picking_move_log`, and Label Design's
  `API_SCREENS_TRIGGER=1` from #159. ETL image a339ae8 built (Cloud Build) for #159's code.
- `picking-app` revision 00001 (a339ae8): https://picking-app-651304971296.us-central1.run.app, open to Emilio and
  Jennilyn (IAP). Emilio's first page: 200 in 18 s (cold, fresh Plex login).

### Changed
- `deploy/picking_app/deploy.sh`: prints the IAM steps claude-operator may not do (IAP agent invoker, IAP
  access) for an admin, and creates the keep-warm scheduler only with `WARM_AUDIENCE` (a custom IAP OAuth
  client). The scheduler got HTTP 401 from IAP and was deleted the same evening.

### Not deployed
- #159's sender change to bizops@voxnutrition.com is held for the 32 ETL jobs (`report_from_email` stays
  marketing@ in terraform.tfvars): the SendGrid test was delivered to Google but not found in the mailbox. The
  same evening the Monday sync's "Vox Scorecards Live" mail from bizops@ did land in the inbox, so the test was
  likely filtered on its own. voxnutrition.com is not authenticated in SendGrid (no DKIM; SPF lacks SendGrid;
  DMARC p=none), so its mail fails DMARC (OPEN_ITEMS D43).

## 2026-11-20 - Picking app: faster, saved Plex login, Cloud Run behind IAP (pay per use)

Terraform (`./scripts/deploy.sh`): enables `iap.googleapis.com`, creates `PlexOps.picking_move_log`. The service
itself: `deploy/picking_app/deploy.sh` (gcloud: build, `run deploy --iap`, access, keep-warm scheduler).

### Added
- Cloud Run service `picking-app` (Plex TEST): company Google sign-in (IAP), runs as `plex-etl-sa`, Plex login
  and API key from Secret Manager, request-based billing, scaled to zero, max 1 instance; scheduler
  `picking-app-warm` calls `/warm` every 10 min on weekdays 6:00-17:50 MT. About $1 a month (options and numbers in
  `docs/PICKING_STAGING_APP.md`, "Cost").
- `PlexOps.picking_move_log` (Terraform): every move attempt with who asked; the app's `/log` reads it.
- `/warm`: checks the Plex session and refreshes the default job-set list.

### Changed
- A job set opens in 6-10 s cold (was 24-36 s) and in 0.02-0.05 s when cached: containers and lots for every
  ingredient fetched in parallel; job sets cached 10 min (found in any cached list), lots and location groups
  1 h, containers 60 s for display only.
- The Plex login is saved (GCS in Cloud Run, `etl-manual/` locally) and reused by the next instance after a
  `SELECT 1` check: about 1 s instead of about 10 s.
- Moves read the part's containers once before and once after (not per container): about 0.5 s per container.
- gunicorn 8 threads; moves stay one at a time.

## 2026-11-20 - Picking & staging app (draft): job sets, live containers, moves through Plex's screen

Nothing deploys: a new app under `deploy/picking_app/`, run locally against Plex TEST. Docs:
`docs/PICKING_STAGING_APP.md`; OPEN_ITEMS D42.

### Added
- `deploy/picking_app/` (Flask): job sets due in N days from Plex's SQL screen (blend job + one Pre-Weigh job per
  ingredient; per-job BOM), pick lines per set, live containers from the REST API with suggestions (status OK,
  Warehouse location group, not "R and D" or "DO NOT USE", first-expiring lot first), and "Move to staging".
- `plex_web.PlexWeb`: one Playwright login, then the Move Container screen's own request
  (`POST /inventory/MoveContainer/ContainerMove?sourceActionKey=11984`) and SQL reads with the same cookies; logs in
  again on HTTP 419. The REST API has no move (scrap and retire only) and ODBC refuses writes (tested 11-20).
- Moves read each container live first (only status OK; Plex itself moves Hold containers without asking), move an
  LP whole when all its containers are ticked (a container moved alone leaves its pallet), read it again after, and
  log who asked (`PICKING_LOG`, optional `PlexOps.picking_move_log`). `PLEX_ENV=test` by default; production moves
  need `PICKING_ALLOW_PROD_MOVES=1`.
- `deploy/picking_app/move_cli.py`: verified moves by serial or LP with an undo file.
- `tests/test_picking_app.py` (10 tests); hub tab "Picking & staging" (`scripts/hub/picking_tab.py`, Business tools);
  git hooks know the new project (`ptbq-picking` / `dev-picking`).

### Tested in Plex TEST (all moved back)
- Screen, direct request, app and CLI moves; bad serial and bad location answers; Hold container; LP-087265 and
  LP-079411 as pallets. LP-087265's containers, moved back one by one before the pallet rule existed, are no longer
  on the LP in TEST.
## 2026-11-20 - Plex's REST API is Label Design's third source; emails send from bizops@voxnutrition.com

Ships with Cloud Build (main.py, watchdog.py, plex_api_releases.py, Dockerfile) and
`./scripts/deploy.sh` (Terraform: `API_SCREENS_TRIGGER` on the prod Label Design job, and the new
`report_from_email` in `terraform.tfvars`).

### Added
- `plex_api_releases.py`: reads the Pending Fulfillment orders and Label Design releases from Plex's
  REST API (status filters, ~2 s each; retries a 5xx or cut-off answer twice) and compares them with
  our ODBC copy (via `Resource_ID`, which equals the API's UUIDs) and the last releases screen read.
- Trigger: every prod Label Design run (`API_SCREENS_TRIGGER=1`, weekdays 5:00 AM-5:50 PM MT, before
  ODBC is touched) starts `plex-live-screens` with `RECON_ONLY=releases` when a Label Design line is
  in neither ODBC nor the last screen read and changed after it. Not while a read runs (a screens login
  in the last 12 min), not from :08 to :19 (the hourly read is due), at most every 20 min. Decisions
  go to the new `PlexOps.api_trigger_log`. Never raises.
- Watchdog check `label_design_coverage`: a Label Design line Plex has had for over 75 min (5 h
  off-hours) that is in neither ODBC nor the screens; emails on two runs in a row.
- `docs/PLEX_API_THIRD_SOURCE.md` (all angles: endpoints, mapping, the rule, why no direct push,
  failure matrix, runbook) and the hub tab "API third source" that renders it
  (`scripts/hub/api_source_tab.py`). Tests: `tests/test_plex_api_releases.py` (12).

### Changed
- Every email's sender is `bizops@voxnutrition.com` (was `marketing@parasolgroupinc.com`): all 33 jobs
  through `report_from_email` in `terraform.tfvars`, and the Monday Scorecards service
  `monday-to-bigquery-vox` (`SENDGRID_FROM_EMAIL`, set by hand 2026-11-20, revision 00023). Verified
  sender in SendGrid; a test send was delivered.
- Business rule LBL-01 lists `plex_api_releases.py` as enforcing it too.

## 2026-11-18 - Every Plex credential is the company user gcp.odbc.vox (test ODBC, API, local scripts)

Ships with Cloud Build (main.py, screen_recon.py) and `./scripts/deploy.sh` (Terraform).

### Changed
- The 15 test jobs connect as `gcp.odbc.vox` too: all 31 ODBC jobs read `var.plex_odbc_user_gcp`
  and secret `plex-access-token-prod` (renamed in Terraform from `*_prod` to `*_gcp`; a `moved`
  block keeps the secret, whose ID is unchanged). The test host accepts the user since 11-18.
- REST API secrets `plex-api-consumer-key` / `-secret` hold the key of the `gcp.odbc.vox` Developer
  Portal app (version 2, 2026-11-18); no deploy needed.
- Local runs prefer the `.env` pairs `PLEX_GCP_ODBC_USER` + `_TOKEN` (ODBC: `main.local_odbc_env()`,
  `extract_schema_catalog.py`, `screen_recon.py`, `plex_odbc_probe.py`), `PLEX_GCP_ODBC_USER` +
  `_PASSWORD` (web login, `plex_web_export.creds`) and `PLEX_GCP_API_CONSUMER_*`
  (`plex_customer_notes_bulk.py`), falling back to the older names. `dev_setup.sh` writes
  `gcp.odbc.vox` and its token into a new laptop's `.env`.

### Deprecated
- Secret `plex-access-token` and `var.plex_odbc_user` / `var.secret_access_token` (edominguez.parasol):
  read by nothing, kept as a rollback. `docs/PLEX_CREDENTIALS.md` rewritten as the full map.

## 2026-11-17 - Prod runs on the company Plex user gcp.odbc.vox (ODBC and screens)

Ships with `./scripts/deploy.sh` (Terraform); the screens login is a secret version, no deploy.

### Changed
- The 16 prod ODBC jobs (every job on `var.plex_host`, including `plex-live-screens`' live ODBC
  comparison) connect as `gcp.odbc.vox` (`var.plex_odbc_user_prod`) with the token in the new
  secret `plex-access-token-prod`. The 15 test jobs keep `edominguez.parasol` and
  `plex-access-token`: `vox.test.odbc.plex.com` refuses `gcp.odbc.vox`.
- The screens job logs into Plex as `gcp.odbc.vox` (`plex-portal-username` / `-password` version
  2, added 2026-11-17 18:28 MT; verified in Cloud Run: login 5.9 s, all three screens read).
- The secret was created by hand with its first version before the deploy; an `import` block in
  `terraform/main.tf` adopts it.

### Added
- `docs/PLEX_CREDENTIALS.md`: which Plex login each part uses, rotation and rollback.

## 2026-11-16 - Part on-hand inventory: include Allocated and Released in on-hand status list

### Changed
- `part_on_hand_inventory_report` now treats container statuses `ALLOCATED` and `RELEASED` as on-hand, in addition to `OK`, `HOLD`, `INSPECTION REQUIRED`, and `HOLD FOR DESIGN ORDER`.
- Updated both SQL sources: `reports/sql/part_on_hand_inventory_view.sql` (deployed BigQuery view) and `reports/plex_sql/part_on_hand_inventory_view.sql` (Plex SQL mirror).

### Fixed
- Corrects downstream demand/availability math that depends on `PlexProd.part_on_hand_inventory_report` by including inventory in `ALLOCATED` and `RELEASED` containers.

## 2026-11-13 - Screens job: capped revenue windows split; a returning value no longer "diverges"

Ships with the screens image (Cloud Build), not `deploy.sh`.

### Fixed
- **Revenue screen failed at its row cap** (13:21 MT, `screens_failed`). Nov 1-14 came back at 520
  rows, the screen's cut-off; read whole, it was 558.
  - **Fix:** `plex_live_screens.read_windows` reads any window at the cap again in halves, down to
    one day, and never uses a capped answer. Only a single capped day fails the screen
    (`ScreenCapError`).
  - **Limits:** a runaway is bounded at 200 requests, and an answer without `Data.Rows` is an
    error, not 0 rows.
  - **Checked live** (dry run, nothing written): 458 lines, 14 s.
- **False `diverged` on Label Design releases** (15:21 and 16:21 MT; one "ODBC is behind or
  disagrees" email).
  - **Case:** release 132398307 showed status 3016 on 11-11, then 3020, then 3016 again on 11-13.
  - **Cause:** `first_seen_map` dated the current value from its first sighting in 3 days (11-11),
    so ODBC's 11-11 update looked newer than the screen. ODBC was only 3 h behind.
  - **Fix:** it now dates the value from when it last began (`current_run_start`: the first
    snapshot with the current hash after the last snapshot with another). Checked live: the line
    now dates from 11-13 22:21 UTC.
- **Tests:** `tests/test_screen_windows.py` (8) and 5 new in `tests/test_screen_recon.py`, including
  a replay of 132398307.

## 2026-11-13 - D27: Jennilyn's list of the 5/9 parts (docs only)

- **Her list (11-13):** 93323-10REDRO-0, 93323-11REDRO-0, 93325-10REDRO-0, 93334-01VOXNU-0 and
  93055-45VOXNU-0, each with a -1 replacement part. The old BOMs stay; the -0 parts go Obsolete.
- **No code change:** all 5 already have an active 5-part BOM line, so the rule drops them.
- **History stays put:** because the BOMs are not removed, past months do not move. Rule PROD-06 is
  no longer an open decision.
- **To confirm:** 93147-10VOXNU-0 (5,000 units on 11-05) is dropped but not on her list.
- OPEN_ITEMS D27, business rules PROD-03 and PROD-06, and `docs/BUSINESS_RULES.md` updated.

## 2026-11-13 - Hub: Business rules tab with live numbers; grouped tab bar

### Added
- **Business rules tab** (`scripts/hub/rules_tab.py`, data in `docs/hub/business_rules.json`,
  readable copy `docs/BUSINESS_RULES.md`). 92 rules across revenue, sales, production, inventory,
  Label Design, goals, operations, data sources and customers.
  - **How it was built:** two Sonnet agents collected the rules from the report docs, SQL headers,
    CLAUDE.md, OPEN_ITEMS, CHANGELOG and the Field Manual, and checked each against `reports/sql/`.
    A third wrote a read-only measure query for each. Claude reviewed and spot-checked them.
  - **Live numbers:** 88 rules have a number, re-run by `snapshot_data.py` on every hub build
    (`rule_measures` in the snapshot; a failing query is recorded, never fatal).
  - **Findings:** 14 findings and 11 docs-vs-code disagreements. Examples:
    - The MFG job success 84-day gate never passes (no job has a testing-released date).
    - Every job reads Stock (Plex's job distribution view is empty).
    - "Pending approval" has three definitions ($272,861 / $348,869 / $621,730).
    - FPY includes 9-part Bottling the production reports drop (323,904 units in October).
    - customers-by-rep differs from the rep chain for 31 of 282 customers.
- **Milestone to-do:** asks for a `business_rules.json` update when `reports/sql/` changed.

### Changed
- **Hub tab bar:** 19 tabs in one sideways-scrolling row became 5 groups (Data, Scorecard,
  Operations, Business tools, Project) with the chosen group's tabs below. Both rows wrap, and each
  group remembers its last tab. A new tab not in `TAB_GROUPS` lands in "More".
- **CLAUDE.md:** the screens tolerance is 300 min in Terraform (the text said 120, the code default).

## 2026-11-13 - Milestone backups work from a read-only shell

### Fixed
- **`scripts/milestone_sync.sh` skipped its daily BigQuery backups** (`etl_schedule`,
  `manual_data_access`) on the 11-13 merge: `bq` ignores `CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT`.
  It now falls back to a BigQuery REST copy job with an impersonated `claude-operator` token. The
  11-13 copies were taken by hand (70 and 26 rows).

## 2026-11-13 - Production: 5/9 parts dropped again; weekly report missed records; D40 and D32 decided

Jennilyn answered the 11-12 audit questions on 11-13.

### Changed
- **Bottling 9-parts that still have an active 5-part BOM line are dropped again, at any date**
  (Jennilyn: "if we can drop those it'd be great. There are only 5 active parts currently in the
  system that we are still using with this 5/9 double count setup"; OPEN_ITEMS D27).
  - **Reports:** `packaging_daily_report`, `production_monthly_by_workcenter_group_report`,
    `weekly_production_update_report`, and so `production_vs_goal_report`.
  - **Effect on 11-13:** Bottling November falls by 11,500 units (702,261 to 690,761 in the monthly
    report). They are on 3 parts: 93147-10VOXNU-0 (5,000), 93055-45VOXNU-0 (4,000) and
    93334-01VOXNU-0 (2,500). Each of their 5-parts was bottled the same week. October is unchanged.
  - **Columns:** `*_9part_with_5_bom_qty` now shows the quantity dropped, not possible double credit.
    `*_9part_qty` counts only the 9-part output that is kept. In `packaging_daily_report`, a day and
    line that ran only those parts no longer has a row.
  - **Caveat:** the rule reads the current BOM. When Jennilyn removes a part's 5-part BOM, that
    part's earlier records count again.
  - **Plex SQL copies:** the same rule is in the three `reports/plex_sql/` copies (untested in Plex).

### Fixed
- **`weekly_production_update_report` left out production records.** It found the department
  through `Part_v_Job_Op`, and that lookup misses records whose operation is not extracted.
  - **Missed:** 2,575 November records: Labeling 283,763 units (MTD read 41,093 instead of 324,206),
    Printing 12,701 and Bottling 2,501.
  - **Fix:** it now uses the record's own `Workcenter_Key`, as the monthly report has since
    2026-09-04. Its MTD equals the monthly report for all four departments. Also fixed in the
    `reports/plex_sql/` copy.

### Decided (no change)
- **D40, invoice date basis: closed.** October is closed, and revenue is reported by shipment, not by
  invoice, so the one invoice whose date basis differs does not move revenue.
- **D32, revenue valuation: closed.** Revenue stays shipped quantity × price; invoicing lags and is
  not the measure. The rest of D32 (the empty views) stays open.

## 2026-11-12 - Numbers audit: revenue, shipping, production (docs only)

### Added
- **`docs/ETL_AUDIT_2026-11-12.md`.** Two Sonnet agents (data rebuild and Plex screens) and Claude
  checked revenue, shipping and production.
  - **Result:** the reports match their raw data exactly, and Plex's screens through 11-11; ODBC lag
    explains today.
  - **New finding:** the revenue report dates invoices by `Shipper_AR_Invoice.Add_Date`. One invoice
    ($19,982.20) is in November in the report and in October in Plex (OPEN_ITEMS D40; fix proposed,
    not made).
  - **D32 gap:** $21.9K for November.
- **Hub Reliability tab:** a "Latest numbers audit" block.

## 2026-11-12 - Fix: a config change runs every table again

### Fixed
- **A config change now re-extracts every table.** `tables_to_extract` was handed the changed-sources
  list with the config entry already removed. So a probe run after a config or SQL change re-extracted
  only the changed tables instead of every table.
- **Seen:** 11-12 13:01, the first sales_orders run after its Flat_BOM probe change.
- **Harmless that time:** Flat_BOM's own value changed, so it was re-extracted, and views are always
  rebuilt.
- **Fix:** pass the full list. Test: `tests/test_probe.py`
  (`test_main_passes_the_config_entry_to_tables_to_extract`).
- **First per-table probe runs (11-12 13:00):**

  | Pipeline | Tables re-extracted | Time (avg this week) |
  |---|---|---|
  | part_on_hand_inventory | 1 of 4 | 38 s (404 s) |
  | inventory_snapshot | 1 of 4 | |
  | purchasing_open_orders | 3 of 6 | |
  | work_orders | 7 of 15 | |
  | sales_orders | 18 of 29 | 140 s (478 s) |

## 2026-11-12 - Hub builds in one command on any machine (tab store)

### Changed
- **`scripts/hub/tab_store.py`.** The four tabs whose inputs live on one machine save their render to
  `gs://voxdatalake-plex-screenshots/hub-tabs/` whenever a build can render them. A build without the
  inputs uses the stored copy instead of dropping the tab:
  - QuickBooks (Emilio's login);
  - Audit (`audit.json`);
  - Screen extraction (the Windows laptop's screenshots);
  - Customer notes (the primary folder's `etl-manual`).
- **`build_hub.py`:** uses the store for those tabs. A missing QuickBooks login now falls back to the
  stored tab instead of stopping the build, and a page with no QuickBooks tab at all is still
  refused.
- **The published page is the build output, never patched by hand.** Seeded from hub v53; the first
  full build from this Mac matched v53 outside the data, QuickBooks (fresh figures) and Customer notes
  (timestamps).
- Docs: `docs/hub/README.md` "One build, any machine"; CLAUDE.md; the milestone to-do points at the
  one command.

## 2026-11-12 - Milestone trigger (backups + docs to-do on every merge), hub refresh, DR and onboarding tabs

### Added
- **`.githooks/post-merge` + `scripts/milestone_sync.sh`.** When main moves in a folder (`git pull`
  of a merged PR), a background task:
  - makes a verified git bundle of every branch in `~/plex-monitor/backups/` (keeps 10);
  - takes dated BigQuery copies of the hand-edited ops tables (`etl_schedule`,
    `manual_data_access`) once a day;
  - writes a docs/deploy to-do for the range to `~/plex-monitor/milestones/<sha>.md` and
    `milestones.log`.
  It never deploys, merges or emails, and it never blocks the pull. Skip once with
  `SKIP_MILESTONE=1`.
- **`scripts/hub/refresh_live_data.py`:** splices fresh repo data and the BigQuery snapshot into the
  published hub page and leaves the hand-built tabs byte-identical.
- **Hub tabs "Disaster recovery" (`dr_tab.py`) and "New developer" (`onboarding_tab.py`),** built
  from `docs/DISASTER_RECOVERY.md` and `docs/ONBOARDING.md`. Both docs were reviewed and corrected on
  11-12 (backups table, Terraform state versioning, git bundles, the dispatcher, `etl_schedule.days`,
  six worktrees, first tasks).
- **Budget tab:** what a billing admin must enable or grant for actual costs. The Cloud Billing API
  is disabled and there is no export.
- **ODBC_VS_SCREENS.md:** the Order Line Manager cross-check (11-12).

### Changed
- **Hub text corrected after a fact-check** (Sonnet). `platform.json`, `reliability_tab.py`,
  `budget_tab.py` and `screens_tab.py` now reflect:
  - test runs Monday-Friday with no retry schedulers;
  - weekend probes;
  - Label Design every 15 min, with the test paused;
  - screens and watchdog weekend cadences;
  - costs before and after;
  - the laptop screens task disabled.
- **Hub data refreshed:** snapshot 11-05 to 11-12, 78 reports.

## 2026-11-12 - Probe runs re-extract only the tables that changed; Flat_BOM probe watches content

### Changed
- **Auto-probed pipelines re-extract only the tables whose probe value changed;** the rest are kept
  and the views rebuilt (`tables_to_extract` in `main.py`).
  - Full runs (04:xx weekdays), a changed config, a first run and the run after a failed or partial
    one still extract everything.
  - The run email marks kept tables "unchanged, kept".
  - Switch: job env `PROBE_PER_TABLE=0`.
  - Why: part_routing re-extracted 18 tables 28 times a week while its big tables changed ~0.1% a
    day (BigQuery time-travel comparison, 11-12).
- **sales_orders' `raw_Part_v_Flat_BOM` probe watches content** (`Component_Part_Key`, `Part_Key`, `BOM_Level`,
  `sum:Quantity`, `sum:BOM_Level`) instead of `Flat_BOM_Key`, which Plex regenerates daily. Both
  YAMLs. The config change makes the next probe run of sales_orders a full run once.
- **A Sonnet review found no blockers** (`docs/reviews/2026-11-12_alerts_weekend_cost.md`, part 2):
  - The Flat_BOM probe now also watches `Part_Key` and `sum:BOM_Level`. `Lead_Time_Days` is always 0
    and was dropped.
  - The watchdog allows raw tables 84 h over a weekend (was 80), since only full runs touch kept
    tables.
- Measured saving (Sonnet, from `probe_log`): ~$0.10-1.0/month. The main gain is less Plex load and
  shorter probe runs.
- Tests: `tests/test_probe.py` (5 new). Docs: OPERATIONS.md and PROBE_BUILD_PLAN.md, "Change Probe";
  CLAUDE.md.
- Backups: `Backups.PlexOps__etl_schedule_before_weekend_20261112` (56 rows),
  `Backups.PlexOps__etl_schedule_20261112` (70) and `Backups.PlexProd__probe_log_20261112` (2,006).

## 2026-11-12 - Review fixes (two independent reviews) and the hub "Budget" tab

### Fixed
- **A Plex API outage is visible.** The watchdog's `odbc_vs_plex` used to log "skipped" and pass.
  It now reports "API could not be read, the check is blind": pending first, then mailed.
  `plex_order_changes` treats a short answer (under 100 orders) as unreadable instead of "nothing
  missing".
- **No overnight `odbc_vs_plex` emails.** It mails only on weekdays 06:00-18:00 MT and logs
  `pending:` outside those hours. ODBC's overnight refresh time is known from one night only, and a
  freeze that lasts into the morning is caught at 06:10, once the Label Design probes read ODBC again.
- **Breaker-held runs no longer count as "we asked ODBC".** Label Design runs logged "Held — Plex
  outage breaker" never read ODBC.
- **The stale-data email calls Plex's API only inside its window** (weekdays 9-5), not on every prod
  run.
- The test-cascade message says "expect 14".
- The Terraform output `test_scheduler_job_name` prints the real Monday-Friday cron, not the tfvars value.

### Changed
- **Tests:** the freeze replay is honest about the threshold. A freeze past 6 h alerts. The real
  11-10 freeze of 4.5 h is quiet by design, because ODBC's normal lag is 1-5 h; Label Design is
  covered by the screens.
- **Docs:**
  - `plex_api_lag.py` and `docs/ODBC_VS_SCREENS.md` state the limits: the measure covers sales orders
    only, and freezes under 6 h are not mailed.
  - The test retry history in OPERATIONS.md is marked removed.
  - The cost doc gains a projection by service.

### Added
- **Hub tab "Budget"** (`scripts/hub/budget_tab.py`, chained in `build_hub.py`). It shows the monthly
  cost by service before and after the 11-12 cuts (~$19 to ~$12, estimate), the cuts, where Cloud
  Run time goes, and the next cuts (~$6-10).

## 2026-11-12 - Weekends: probes only, 4 AM and 11 PM; lighter weekend checks (Emilio: save money)

### Changed
- **`PlexOps.etl_schedule` gets a `days` column** (`all` | `weekdays` | `weekends`, Mountain dates,
  NULL = all; Terraform adds it). The dispatcher skips rows that do not run that day and counts the
  batch email roles among the rows that do.
- **`deploy/etl_dispatcher/weekend_schedule.sql`** (run once) changes the schedule:
  - the 04:xx full run and the 13:xx/18:xx probes become weekdays only;
  - the 23:xx probes run every day;
  - a new 04:xx probe runs per job on weekends.
  Saturday and Sunday therefore run 2 probes per job (was 3 probes and a full run), and Monday 04:xx
  is full again. Weekend prod job starts drop from 112 to 56.
- **The test cascade runs Monday-Friday only.** Terraform `local.test_cron_weekdays` keeps the tfvars
  minute and hour; the 13 hard-coded test crons now end in `1-5`. (The retries were removed; see below.)
- **Screens job on weekends: 05:20, 13:20, 21:20** (new scheduler `plex-live-screens-weekend-sync`);
  weekdays keep 6 runs a day.
- **Watchdog on weekends: hourly** (new `plex-etl-watchdog-weekend-sync`); weekdays every 30 min.
- **The watchdog follows the new schedule.** `dispatch_missed` honours `days`. `raw_freshness`
  allows 80 h over the weekend (Saturday, Sunday, Monday before 06:00). `screens_job` allows 9 h on
  weekends. `test_cascade` is not checked on Sunday and Monday mornings. `previous_state` looks back
  80 min.
- Tests: `tests/test_dispatcher.py` (7 new), `tests/test_watchdog_odbc.py` (weekend window).

### Removed (cost analysis 11-12: the project costs about $18-24 a month; these three save ~$5.5 of the ~$7.3 cut that day)
- **The 12 `*_test_retry` schedulers.** Each started a container every night that did nothing
  unless a test run had failed (~$1.75 a month).
- **Cloud Build's E2_HIGHCPU_8 machine.** Builds use the default machine, inside the 2,500 free
  minutes, and the timeout goes from 1800 s to 3600 s (~$3.1 a month).
- **`plex-label-design-sync-test` is paused.** It ran about 10 times a weekday against the prod
  view; run it by hand when testing (~$0.6). The watchdog lists it in `PAUSED_OK`.

## 2026-11-12 - Alerts: one measure (Plex changes ODBC lacks), no false positives

### Fixed
- **False "ODBC behind" alarms after quiet hours.** Three checks measured the age of ODBC's newest
  change, which also grows when nobody works in Plex:
  - the watchdog's `odbc_vs_plex` fired 6.1-7.6 h on 11-12 02:11-03:41, because we do not load
    between 23:00 and 04:00;
  - the screens job mailed a problem digest at 07:21, "554 min behind", for 4 Label Design lines
    under an hour old.
  New `plex_api_lag.py` asks Plex's REST API for every order's `modifiedDate` and counts only
  changes ODBC lacks. The watchdog measures at the last time we asked ODBC (a load or a "skipped"
  Label Design probe). The stale-data email (`main.py`) and the screens `behind` verdict compare
  with ODBC read live. Each falls back to the old age if the API cannot be read.

### Changed
- **Watchdog `odbc_vs_plex` mails only on two failing runs in a row**; the first is logged `pending:`.
- **The stale-data email is skipped when the watchdog mailed `odbc_vs_plex` in the last 24 h**
  (one owner per incident).
- Dockerfile copies `plex_api_lag.py`. Tests: `tests/test_plex_api_lag.py` replays 11-10 to 11-12;
  `tests/test_stale_alert.py` never calls Plex. Docs: `docs/ODBC_VS_SCREENS.md`, "One measure for
  every alert".

## 2026-11-11 - Wrap-up: record page, hub tabs, meeting notes, where customer notes show

### Added
- **`scripts/build_record.py`** builds "Plex ETL Record", one page for every CHANGELOG entry since
  2026-05-15. It has a calendar of active days and a searchable list, and is published as a private
  artifact.
- **Hub "Label Design API" tab:** `scripts/hub/label_api_tab.py` and `docs/hub/label_api_survey.json`, a
  GET-only survey with contact examples hidden. It covers the architecture, the three sources, every
  Monday column against the API, the measured calls, and fields by endpoint.
- **Hub "Customer notes" tab: "Where the note shows in Plex",** with screenshots. The note is on the
  customer profile only, not on any order screen (`docs/CUSTOMER_NOTES_BULK.md`).
- **`meetings-reference/nov-11/`:** the Otter and Gemini transcripts, a Whisper transcript of the audio,
  and `analysis.md`.

## 2026-11-11 - Jennilyn's VoxScorecardsLive views backed up into the repo

### Added
- **`custom_views/VoxScorecardsLive/`:** all 85 objects of Jennilyn's hand-built dataset, which
  was never in git before.
  - 60 views: their SQL exactly as BigQuery stores it.
  - 14 tables: the statement that last built each one, from job history.
  - 11 tables: columns only (`.schema.json`), because another process loads them or they predate
    the 180 days of job history.

  The README lists every object with its rows, last change, author, the tables it reads and its
  columns. Re-run with `scripts/backup_custom_views.py <dataset>`. The 25 tables' data is copied to
  `Backups.VoxScorecardsLive__<table>_20261111`, with no expiry.

### Fixed
- **`deploy/manual_data_app_v2/Code.gs`:** the CSV upload strips a byte-order mark written as
  `\uFEFF`, not as the invisible character. The copy of the live editor code taken on 11-11 had
  lost that character, which turns CSVs saved by Excel into "Need a part_no column".

## 2026-11-11 - ODBC refreshes about every 4 h: alert lines and screen times follow

Plex's champion told Jennilyn that ODBC runs up to 4 h behind. Our 114 prod-run freshness lines
show its newest data jumping forward at about 09:00, 13:00 and 17:00 MT, each time to data about
1 h old, and not moving in between. A 1-5 h lag is therefore normal.

### Changed
- **Stale-data email (`main.py` `STALE_ALERT_MINUTES`):** 120 → 360. The threshold is now passed
  at call time.
- **Watchdog `odbc_vs_plex` (`ODBC_PLEX_LAG_MIN`):** 120 → 360. 6 h means a missed refresh.
- **Screens `RECON_LAG_TOLERANCE_MIN`:** 120 → 300 (Terraform). A normal pre-refresh lag is no
  longer `behind`.
- **Full screens check:** `20 1,5,9,13,17,21`, just after each refresh (was `20 */4`, just before
  one). The weekday hourly releases read moves to `20 6,7,8,10,11,12,14,15,16`.
- **Screens digest hours:** 9, 13, 17 (were 8, 12, 16).
- **False `diverged` from hourly reads (fixed):** records ODBC has and the screen lacks now count
  as disagreement only if an earlier run at least `RECON_LAG_TOLERANCE_MIN` ago had them too. It
  used to be the previous run, which is one hour back since the hourly reads (11-11 14:21: two
  releases ODBC still showed in Label Design were a normal pre-refresh lag).

## 2026-11-11 - Test MSL tables get prod's schema; OPEN_ITEMS cleanup

### Fixed
- **`PlexTest.msl_rules` and `PlexTest.msl_item_inputs`:** both existed since 10-27 with no columns,
  so the nightly `approaching_msl_report` in the test sales-orders run failed ("does not have a
  schema") and every night ended PARTIAL (D29). Both now carry prod's schema (6 and 11 columns),
  empty. A dry run of the view against PlexTest passes.

### Closed (OPEN_ITEMS)
- **D12 and D16:** deployed long ago. Batch digests have run since 10-22 (107 batches). The probe
  retry is in the image, and the dispatcher is covered by the watchdog's `dispatch_missed` and
  `dispatch_stuck` checks.
- **D23:** the Mac's operator access is used daily (builds, job runs, BigQuery writes).
- **D29:** fixed above.

## 2026-11-11 - ODBC alerts that would have caught this morning

Evidence (11-11): ODBC served data frozen at 11-10 16:10 MT from 05:01 until ~10:00. Every Label
Design run logged "lag 760-985 min", but those runs were before 9 AM. From 06:46 to 10:16 ODBC
also refused 7 sessions ("Session refused by service"). Meanwhile Plex's REST API showed 7 order
changes at 06:xx and more every hour. **No email went out:**
- the stale-data alert only looks 9-5, inside a run that connected;
- the outage alert waits for 6 h of failures;
- since this morning, Label Design's always-on screens also silenced both.

### Added
- **Watchdog `odbc_connect`:** on weekdays, 3 of the last 4 Label Design runs could not connect.
  On today's runs it would have mailed at about 9:40.
- **Watchdog `odbc_vs_plex`:** Plex's REST API (`GET connect.plex.com/sales/v1/orders`, ~1 s,
  read-only, the existing `plex-api-consumer-*` secrets) shows order changes our ODBC copy lacks,
  the oldest over 2 h (`ODBC_PLEX_LAG_MIN`). It runs at any hour; Plex is quiet at night, so it
  fires only when work happened. On today's data it would have mailed at about 8:30. An API
  outage skips the check instead of failing it.

### Fixed
- `main.py` `_screens_in_use`: Label Design's screens no longer silence the stale-data and
  outage alerts, since every other report still reads ODBC.

## 2026-11-11 - `scripts/ops_snapshot.py`: one read-only snapshot of the ETL and the screens

### Added
- `python scripts/ops_snapshot.py [--log DIR]` prints the big picture and the details in one place.
  - **Prod and ODBC:** today's prod runs; failed runs and outage holds in the last 2 h; the Label
    Design ETL's last 3 h (ODBC health); each report group's source label.
  - **Screens:** the screens checks of the last 5 h; `live_source`; Plex web logins in 24 h.
  - **Label Design:** the queue by source and what is not on Monday yet.
  - **Watchdog:** the latest run.

  It ends with a FLAGS line. BigQuery reads only. Claude runs it hourly in a session, logging to
  `~/plex-monitor/YYYY-MM-DD.log`.

## 2026-11-11 - Label Design: screens and ODBC work together; revenue stays on ODBC

The switch between ODBC and the screens is replaced with a combination
(docs/ODBC_VS_SCREENS.md, the rules in one page).

### Changed
- **`label_design_report`**: ODBC's Label Design lines **plus** the lines only the releases
  screen has, while a screen read is under 3 h old (PlexProd only). Each row says its source:
  `data_source` `live` with `data_label` "Plex screens, read ...", or the ODBC label. Checked
  against the live view: identical 64 rows today. A simulated screen-only line resolved its
  customer, BDM, email, label part, bottle and priority from the ODBC copy.
- **`plex-live-screens`** reads the releases screen hourly on weekdays 6:20 AM-5:20 PM MT. The
  new scheduler is `plex-live-screens-releases-sync` with `RECON_ONLY=releases`; the 4-hourly
  run of all three screens stays. Every read loads `live_order_releases`. The job starts the
  push when the view has a screen line.
- **Label Design push**: items created from a screen line get their empty cells filled once
  ODBC has the line: Customer Name, Description, Customer PO, Email, Phone, Sales Rep, Inside
  Sales Rep, Priority, Bottle Material, plus the label fields as before. Their Data Source
  becomes "...; confirmed by ODBC <time> MT". The rules:
  - empty cells only, once per item and field, never over the team's values;
  - one write per cell;
  - a column Monday refuses for our account is logged as refused and settled, not retried
    every run.
- **Revenue and shipments never switch** (Jennilyn: not time critical, the data comes daily).
  `live_source.use_live` is FALSE for revenue, and its live tables are kept empty.
  `live_source` gains `odbc_behind`, the old switch, which main.py's alert silencer now reads.
- **Emails**: "Plex ODBC is behind or disagrees with the screens" per group, once a day. It
  fires when releases are over 6 h behind, shipments/revenue over 12 h (new
  `RECON_REVENUE_ALERT_LAG_MIN`: ODBC missed its overnight catch-up), or a verdict is not a
  delay. "Caught up" goes once, only after such a mail; this replaces the live-on/live-off
  mails. Problem digests outside 8:20/12:20/16:20 go out at most once per 4 h. The digest
  lists the Label Design lines only the screens have.
- `data_freshness`: Label Design is `odbc`, with "; new lines from Plex screens, read ..."
  while such a read exists (`screens_fill_in`).

## 2026-11-11 - Screens alerts: a delay under 6 h switches quietly

Measured on 11-10/11: ODBC ran 2.5 to 5.5 h behind the screens all afternoon and was
current again at the 00:20 and 04:20 MT checks (after the 4 AM full run), so the 20:21
"ACTION NEEDED: 3 to check" digest was a normal delay plus two false "diverged" verdicts.

### Changed
- **`plex-live-screens`**: a lag over `RECON_LAG_TOLERANCE_MIN` (120) still switches the
  reports to the screens, but mails nothing. Only a lag over the new `RECON_ALERT_LAG_MIN`
  (360, Terraform env) or a non-delay verdict (diverged, odbc_unreachable, pipeline_behind,
  screens_failed) sends the live-on mail, makes the digest say ACTION NEEDED, or sends a
  digest outside 8:20/12:20/16:20. The "back on ODBC" mail goes only after a live-on mail.
  A quiet lag shows in the digest as "ODBC catching up" (info).

### Fixed
- **False `diverged` (history):** a screen record at the same minute as ODBC's newest was a
  "hole"; it is lag (ODBC stopped there). Same-minute now counts as `missing_tail`.
- **False `diverged` (releases):** records ODBC has and the screen lacks in two runs no
  longer count while ODBC's own newest change is older than the tolerance (11-10's five
  "Pending Fulfillment" releases were ODBC lagging, and cleared overnight).
- The daytime stale-data alert (`STALE_ALERT_MINUTES`, newest record age) is unchanged.

## 2026-11-10 - The live manual-data app is v2; D34 was a false alarm

- **Audit of the live app (Code.gs + Index.html from the editor):** every table it writes has the columns
  its INSERTs use. It read `v2_scorecard_goals_resolved`, an orphan of the 09-22 rename that still exists
  in BigQuery (with three `v2_*_vs_goal_report` views); its rows equal `scorecard_goals_resolved` (0
  differences). The repo copy now reads `scorecard_goals_resolved`, so the orphans can be dropped after
  the app is redeployed. `manual_data_access` (26 rows, BigQuery-only) added to the weekly backup. The Part
  usage tab's text now says entered usage holds until Plex has 6 months of history (it said "ahead of Plex"
  for ever; Jennilyn's own description of the rule is the hand-off the report does).

- **Found:** the deployed manual-data app is v2 ("Vox Goals", database-direct): saves write to BigQuery
  directly, append-only, with an access list (`PlexProd.manual_data_access`) and no hourly push. Its
  `Code.gs` is now in `deploy/manual_data_app_v2/` (with the 183-day MSL rule applied);
  `deploy/manual_data_app/` is marked superseded. OPEN_ITEMS D36 tracks Index.html, the `v2_*` views
  and `manual_data_access` DDL, and a wording question for Jennilyn.
- **Fixed:** D34 ("hourly push broken") was wrong: v2 has no hourly push, and its tables change only on
  saves. The watchdog's `manual_data` check is removed (12 checks), D34 closed, hub corrected.

## 2026-11-10 - MSL: NetSuite usage held for 6 months; monthly usage table (Jennilyn)

- **Fixed (watchdog `backups`):** it looked only for last Monday's stamp, so the hand-run backup of 11-10
  (32 tables) still read as "2 snapshots" until 11-16. It now accepts any full set (20+ tables) dated in
  the last 8 days. Cloud Build bb31644d put every job on 63d5b30 (login hardening, `usage_monthly` check);
  a watchdog run then passed 11 of 13 checks (`manual_data`, D34, is real).

- **Deployed 2026-11-10 22:24 UTC** (tag `deploy/2026-11-10T2224Z`): routine `part_usage_for_month`, view
  `part_usage_month_to_date` (335 parts, Nov 1-9, checked), scheduled query `part_usage_monthly`.
  `approaching_msl_report` rebuilt with `usage_min_days` 183 by a hand run of plex-etl-sales-orders
  (22:26 UTC, success; view definition checked).
- **Docs:** PLEX_SCREEN_EXTRACTION.md "What ODBC is behind is measured against": the screens job queries
  ODBC live, so its verdict does not depend on our extraction schedule.

- **Added: month-to-date usage** `PlexProd.part_usage_month_to_date` (view): the current month so far,
  through yesterday. The measurement moved into one table function, `PlexProd.part_usage_for_month(month)`
  (`terraform/part_usage_for_month.sql`), used by both the view and the monthly scheduled query, so they
  cannot drift (checked: October from the function equals the stored month on all 265 parts).

- **Audited (two Sonnet agents):** the monthly query now refuses to record a month with no production
  records (ASSERT; the watchdog's new 13th check, `usage_monthly`, reports a month not recorded by the
  2nd); join, unit and month-to-date notes in the doc; the table is last in the backup list.

- **Changed (`approaching_msl_report`):** `usage_min_days` default 30 → 183 (about 6 months), and Plex
  usage is averaged over `GREATEST(90, usage_min_days)` days (it was capped at 90, so 183 could never be
  met). Plex takes over from NetSuite around 2027-04-18 instead of ~11-16, when 240 parts would have
  switched on 3 weeks of production (182 of them more than 25% away from NetSuite). Today's figures
  are unchanged (Plex has 23 days). The manual-data app's "MSL rules" default and help text say 183
  (needs a clasp push of deploy/manual_data_app).
- **Added: `PlexProd.part_usage_monthly`**, scheduled query `part_usage_monthly` (1st of the month,
  13:30 UTC, previous month; `terraform/part_usage_monthly.sql`): usage per part per month with the
  daily average, by the MSL report's own method (reconciles on 506/506 parts), production dated by its
  Mountain record date. October 2026 backfilled (265 parts, 13 of 31 days). In the weekly backup list.
  Doc: `docs/reports/part_usage_monthly.md`. Designed by an Opus agent, impact checked by a Sonnet agent.

## 2026-11-10 - Plex login failures diagnosed; manual-data push flagged broken

- **Changed:** a failed Plex web login is classified (wrong credentials, password change, MFA,
  locked, Plex down, network, timeout, timeout on the sign-in page, unknown): credential causes from
  the page text, transport causes from the error, with word boundaries. Only Plex-down, network and a
  timeout off the sign-in page are retried (once, 60 s); anything else is not, and suspends logins for
  24 h so repetition can never lock the user (`--force-login` after fixing). The password is masked out
  of every error and page text; non-retryable failures raise `LoginFailed`, so the fetchers' own
  retries stop too. The email to Emilio alone names the cause, quotes what Plex showed, gives the fix,
  the streak and the last good login, once per cause per 24 h (`login-alert: sent` rows). Two Sonnet
  audits; tests added (171).
- **Flagged:** OPEN_ITEMS D34: the manual-data app's hourly push trigger is not running (form saves
  still push; the hourly retry is missing), also on the hub's Reliability tab.

## 2026-11-10 - Fourth pass after deploy (two Sonnet audits)

- **Fixed:** `pipeline_behind` fired during normal ODBC lag (a record ODBC delivered after our load);
  it now needs the record to predate our load by more than the lag tolerance. A screen whose row count
  drops for real no longer fails "short read" for 3 days: a second short read of the same size is
  accepted. The digest's failure line matches the "emails failing" Google alert. `docs/reference/`
  is now in `.gitignore` (it was only excluded locally).
- **Docs:** leftover "hourly / four screens / 3 h" wording from the first design corrected (report
  docs, OPEN_ITEMS D35, OPERATIONS screens-alert rule, runbook dry-run command, Terraform comments,
  part_production_current header); the first reconciliation entry below is marked superseded.
- **Seen live:** the stale-data alert fired at 14:16 MT (ODBC frozen again since ~12:09 MT).

## 2026-11-10 - Every report says where its data came from; screens digest

- **Fixed before deploy (two audits, Opus and Sonnet):** `live_source` used the reserved word `groups`
  (the apply would have failed); `Dockerfile.screens` did not copy `screen_recon.py`; the portal secrets
  are now read at run time (a secret with no version blocked job creation); `data_freshness` casts via
  STRING (a TIMESTAMP-typed raw table could not stop every report compiling) and its label shows both
  "loaded" and "newest change"; a release/revenue record first seen that ODBC lacks counts at once when
  ODBC's newest change is already 2 h+ old; the "ODBC has it, screen lacks it twice" check now looks back
  9 h; switch alerts deduped 8 h; login URLs stored without query strings; Monday items keep their order
  (the push sorts); `approaching_msl_report` left unlabeled; Cloud Build timeout 1800 s.

- **Added: `PlexOps.data_freshness`** (Terraform view): per dataset and report group, `data_source`
  (odbc | live), `data_as_of` (ODBC: newest change delivered; live: when the screens were read) and
  `data_label` ("ODBC, loaded 11-10 13:01, newest change 11-10 11:56 MT"). Same rule as the views' switch.
- **Changed: 16 report views** built on `label_design_report`, `shipping_revenue_report` or
  `part_production_current` (and those three) now end with `data_source`, `data_as_of`, `data_label`
  from that view (a wrapper around each unchanged query; `mfg_job_schedule_fg_testing_pending_report`
  inherits them; `approaching_msl_report` is not labeled: its inputs are inventory and orders, so the
  production group's time would mislead). Dry-run against PlexProd: all valid, no duplicate columns. Row order from a view's
  `ORDER BY` is no longer guaranteed.
- **Added: Monday "Data Source"** text column on Plex Import Test (`text_mm8z1nze`) and Design & QA
  (`text_mm8z55hw`); the push fills it with `data_label`.
- **Added: screens digest** (`send_screens_digest`): the screens job mails REPORT_TO_EMAILS (Emilio,
  Jennilyn, marketing) at its 8:20 / 12:20 / 16:20 MT runs (`RECON_DIGEST_HOURS`) and on any run with a
  problem. The ETL batch digest's health section now lists a report group on the screens, or on ODBC
  data 2 h+ old in work hours.
- Docs: each of the 17 reports' docs ("Where the data came from"), `docs/reports/data_freshness.md`.

## 2026-11-10 - Screens vs ODBC reconciliation (cloud job) and a watchdog

> Superseded in part the same day: every 4 h (not hourly), three screens (production dropped), back
> to ODBC after 2 clean runs, 5-hour view backstop. See the "Scope and cadence" bullet below and the
> entries above.

- **Added: `plex-live-screens`** (Cloud Run, hourly, `scripts/screen_recon.py`, `Dockerfile.screens`).
  Reads the four Plex screens, compares them with ODBC and the raw tables, records a verdict per
  screen (`PlexOps.screen_recon`, `screen_recon_diff`, `screen_snapshot`), and switches Label Design,
  revenue and production to the screens only while ODBC is behind (> 120 min) or disagrees
  (`PlexOps.live_source`), emptying the live tables after 3 clean runs. Replaces the laptop task.
  Design by an Opus audit tested on 11-10's dumps. Emails on each switch and on divergence.
- **Changed:** the three views' `live_switch` now follow `PlexOps.live_source` (plus the 3-hour
  freshness backstop) instead of "live table fresh" / `odbc_health` + completeness, which a shipper
  deleted in Plex could never satisfy (D30). `main.py`'s screens and stale alerts stand down while
  `live_source` has a group live. The Label Design push skips its "ETL reached Plex" gate in live mode
  (on 11-10 a successful run on frozen data blocked it). Revenue screen read in half-month windows
  (the 500-row cap would be reached mid-November).
- **Scope and cadence (Emilio, same day):** every 4 h, three screens only (Label Design releases, revenue,
  shipments); production stays on ODBC. Back to ODBC after 2 clean runs; views' freshness backstop 5 h.
  Every Plex login is logged to `PlexOps.plex_login_log` (ok/failed, seconds, page, screenshot) and a
  failed one is emailed to Emilio alone; screenshots of each login and screen read go to
  `gs://voxdatalake-plex-screenshots/plex-screens/YYYY/MM/DD/HHMM-MT_<run>/` (365 days).
- **Added: `plex-etl-watchdog`** (`watchdog.py`, every 30 min, `PlexOps.watchdog_log`): 12 checks
  from a second Opus audit (missed/stuck dispatches, Label Design running and reaching Monday, the
  screens job, raw freshness, MSL history, backups, manual data, test cascade, schedulers, image drift).
- **Added: Google Cloud Monitoring** alerts mailed by Google, not SendGrid: watchdog or recon heartbeat
  missing, email send failures, more than 3 task-timeout kills an hour.
- **Fixed:** `backup_snapshots_weekly` had failed every week since 10-27 (no `bigquery.tables.deleteSnapshot`
  on `Backups`); the ETL service account now owns that dataset. It also gets `cloudscheduler.viewer` and
  `run.viewer` for the watchdog.
- **Found, not fixed here:** the manual-data app's hourly push has not loaded `safety_incidents` since
  10-19 or `scorecard_goals_app` since 11-05 (OPEN_ITEMS D34).
- Tests: `tests/test_screen_recon.py`. Docs: PLEX_SCREEN_EXTRACTION.md "Reconciliation (cloud job)",
  OPERATIONS.md "Watchdog and screen reconciliation", CLAUDE.md, label_design_report.md.

## 2026-11-10 - Stale ODBC data alert (Label Design missed order 675)

- **Found:** Kelli reported Monday had received nothing. Plex's prod ODBC answered normally but
  its data froze at ~08:10 MT and caught up at ~12:50 (then stalled again at 12:09 data). Order
  675 (SALU1, Pending Fulfillment at 09:35) was invisible to ODBC, the Label Design probe reported
  "unchanged" for 4.5 h, and every run succeeded. A hand run at 12:58 MT pushed its 4 lines to
  "Plex Import Test"; the board then held all 63 Label Design lines on the screen. Nothing new had
  entered Label Design between 11-06 and 11-10 otherwise.
- **Added:** `check_odbc_freshness` in `main.py`. Every prod run logs how old the newest order
  update, production record and shipper in ODBC are. On weekdays from 09:00 to 17:00 MT, 2 h or
  more sends `[Plex ETL] - ACTION NEEDED: Plex ODBC data is N h old` (once per 24 h, `reason =
  'stale-alert'` in `etl_dispatch_log`, not while the screens load). Template
  `templates/odbc_stale_alert.html`, tests `tests/test_stale_alert.py`. Backtest: the longest normal
  weekday gap is 48 min. Docs: OPERATIONS.md, PLEX_SCREEN_EXTRACTION.md, CLAUDE.md.

## 2026-11-10 (docs) - ETL audit after the ODBC recovery

- **Docs:** `docs/ETL_AUDIT_2026-11-10.md`. Runs, logs and data were checked by two independent
  agents and against Plex's live screens. Healthy: 112/112 prod dispatches, 0 prod errors, every
  rebuilt figure equals its view, and shippers, production, releases and invoiced revenue equal
  Plex's screens. One divergence: the revenue report (quantity × price) is $1,898.08 above Plex's
  invoiced November revenue. Proposed fixes in OPEN_ITEMS D32; nothing changed.

## 2026-11-10 - D30 closed: live screen tables backed up and emptied

- **Fixed (data, no code):** `shipping_revenue_report` (and the scorecard Revenue tile) had gone back
  to the frozen screen copy from 11-06: shipper SH00206 was removed in Plex, so the rule "ODBC holds
  every screen shipper" could not pass with the task disabled. `part_production_current` still merged
  5,788 screen records. The four `PlexProd.live_*` tables were copied to
  `Backups.PlexProd__live_*_20261110` and truncated; all three reports read `odbc` (revenue through
  11-09). Screens read live the same evening matched ODBC apart from timing and SH00206.
- **Docs:** incident doc "Check, 2026-11-10", screen runbook (empty the tables when retiring),
  CLAUDE.md, OPEN_ITEMS D30 removed.

## 2026-11-09 (dev) - Bulk customer Notes from CustomerNotesResults9.csv, verified in batches

- **Added** `scripts/plex_customer_notes_bulk.py` (plan / run / verify / log / resume / status):
  writes each matched customer's comment to the Note on the Customer Details screen, in
  batches. Exact matches only (code and name identical); Inactive, name-differs, not-in-Plex and
  no-code rows are flagged, not written; a customer that already has a note gets the comment
  appended on a new line (also flagged). Backup of all customers first. Per write: the screen's
  Name and Code must be the planned customer and its Note the backed-up one; after Apply the
  screen is reloaded and must hold the planned text. Per batch: `verify` reads all customers
  through the API (written ones hold their note, no other note changed); Claude reviews and logs
  before the next batch. Anything odd writes BULK_STOPPED.txt and stops until `resume --reason`.
  Every step goes to bulk_actions.jsonl.
- **Added** the hub's **Customer notes** tab (`scripts/hub/customer_notes_tab.py`, live page
  only): every row with a state pill and its log history, the run log, the four checks.
- **Pilot 2026-11-09:** 5 customers written and verified (SUPP7, NUT67, ADRI2, ALLNA, ASQU1). The
  first run stopped at ADRI2 on a false alarm (title parsing cut "… - rotulo-hgcg"); the guard
  now compares the screen's Name and Code fields.
- **Standalone `loop`:** batches of 50 back to back, each verified through the API; transient
  errors retried (3 tries per customer with a fresh login, 4 for API reads); guards still stop at
  once. Started 2026-11-09 after the pilot, detached on the Mac.
- **Result:** 1,542 notes written (1,532 new, 10 appended), 34 batches all verified; final check
  of all 4,110 customers through the API and 13 on screen: exact. Flagged rows not written.
- **Docs:** `docs/CUSTOMER_NOTES_BULK.md` (new). Not deployed; runs by hand on the Mac.
- **Backups:** `scripts/backup_to_bucket.ps1` now zips `etl-manual/` (customer-notes backup, plan,
  log). The customer-notes folder is already in
  `gs://voxdatalake-terraform-state/plex-to-big-query/backups/customer-notes/2026-11-10T032245Z/`.
  The Mac's `.env` gained `PLEX_PORTAL_USERNAME` / `PLEX_PORTAL_PASSWORD`; the backup script
  uploads `.env` as before. OPEN_ITEMS D31 tracks the flagged rows.

## 2026-11-09 (dev) - Write a customer's Note through the Plex screen

- **Added** `scripts/plex_customer_note.py`: reads or sets a customer's Note on the
  Customer Details screen with the screen task's Playwright login and lock, reloads and
  reads the value back, and refuses to replace a non-empty note without `--overwrite`.
  The REST Customers API ignores `note` on update (test tenant, AEREL: 200, note still
  empty). First use: production, 101 Via Imports (808258), `PLACEHOLDER`, verified.
  Not deployed; run by hand. Docs: PLEX_SCREEN_EXTRACTION.md, "Related: writing a
  customer note".

## 2026-11-09 - "Start the live screens" alert after 6 h of failing ODBC

- **Added** a distinct email, `[Plex ETL] - ACTION NEEDED: Plex ODBC failing for 6 h,
  start the live screens — <date>` (`maybe_send_screens_alert` in `main.py`,
  `render_screens_alert` in `email_utils.py`, `templates/odbc_screens_alert.html`).
  A prod run that fails to connect reads `PlexOps.etl_dispatch_log`: when ODBC failed in
  every one of the last 6 hours (`odbc_health`'s bad: held, lost, failed connect, killed
  run) and fewer than a quarter of runs reached Plex, it mails the steps to start the
  laptop task, with the counts, the last good run and when the screens last loaded.
  At most once per 24 h, recorded as an inert log row (`reason = 'screens-alert'`,
  `outcome = 'alert'`); not sent while the screens already load (under 2 h), from test,
  or for failures of another kind. Never raises. Backtest on the log: 10-25 18:05 MT and
  11-04 17:20 MT, no normal day. Tunable: `SCREENS_ALERT_HOURS`,
  `SCREENS_ALERT_MAX_UP_SHARE`, `SCREENS_ALERT_REPEAT_HOURS`.
- **Changed** `scripts/plex_live_screens.py`: gate 2's decision is `etl_reached_plex()`,
  now tested.
- **Tests:** `tests/test_screens_alert.py` (14). Full suite 134 passed.
- **Docs:** OPERATIONS.md (breaker section), PLEX_SCREEN_EXTRACTION.md ("Starting it for
  an outage", disabling from PowerShell, status: retired), incident doc, CLAUDE.md,
  OPEN_ITEMS D30. Ships with Cloud Build (code), no Terraform change.

## 2026-11-09 (dev) - ODBC recovered; screen stopgap retiring; probe documented

- **Fixed** `scripts/plex_live_screens.py`, push gate 2: a `skipped` Label Design run
  (its change probe found nothing new) now counts as the ETL reaching Plex, unless its
  detail starts "Held" (held by the outage breaker). Before, only `success`/`partial`
  counted, so after ODBC recovered the laptop task kept starting
  `plex-etl-label-design-push` every hour (05:02, 06:04, 07:04 MT on 11-09; all found
  nothing new). Reaches the laptop only after merge and `git pull` in the primary folder.
- **Docs:** `docs/PLEX_ODBC_PROBE.md` (new) explains the ODBC probe: steps, deadlines,
  why each runs on a thread, how to read and run it, and the two SQL Development checks.
  The incident doc has a "Recovery" section (prod back 11-08 ~04:45 MT; Label Design
  identical on ODBC and the screens). Runbook, OPEN_ITEMS D20/D30 and CLAUDE.md updated.

## 2026-11-06 (dev) - Plex ODBC probe for the D20 case

- **Added** `scripts/plex_odbc_probe.py`: per host (prod, test) it times DNS, a bare
  TCP handshake to port 19995, the ODBC login and two tiny reads, each under its own
  deadline, and prints a table for the Plex case. Read-only; runs in the ETL image or,
  with `scripts/plex_odbc_probe_run.sh` and the driver, on plain Amazon Linux (AWS
  CloudShell). First results (Mac, 11-06): TCP to prod 0.2 s, ODBC login 52 s or no
  answer in 90 s. Write-up in `docs/PLEX_PROD_ODBC_INCIDENT_2026-11-04.md`. Nothing deployed.

## 2026-11-06 (dev) - Production reports count Plex's screens while ODBC is frozen

- **Added** a `production` screen to `scripts/plex_live_screens.py` (the hourly laptop task):
  Plex's Job Production report (VisionPlex 6571) plus Production History for full employee
  names, into `PlexProd.live_production`, every record since 2026-11-01. Days capped at
  1,000 rows are re-read per workcenter; days are read with overlap and kept by each record's
  own date. Full reload on the first run of each day, last 3 days after. Also `--dump DIR`.
  First load 4,828 records; on the 2,100 ODBC also holds, every record matched.
- **Added** view `part_production_current` (first `bq_view` in `work_orders.yaml`, test and
  prod; SQL uploaded by Terraform): `raw_Part_v_Production`'s columns, plus in PlexProd the
  live records with keys resolved from the raw master tables, until `PlexOps.odbc_health` is
  stable and ODBC holds every live record over 3 h old. Part_Operation_Key falls back to the
  part routing for jobs made after the freeze (agreed on all 4,596 records with both).
- **Changed** the 9 reports that read `raw_Part_v_Production` to read the view: blending,
  encap, labeling and packaging daily, weekly production update, production by work center
  group, FPY by area, MFG job schedule success metrics, approaching MSL. Checked against the
  deployed views: earlier rows unchanged (float rounding aside), November rows added.
  Known gap: records on jobs created after the freeze (232) have no Job_Op_Key.
- View definitions in PlexProd and PlexTest backed up first (`etl-manual/view_backups/2026-11-06/`).

## 2026-11-06 (dev) - Revenue switches back to ODBC only after 6 h of stable runs

- **Added** `PlexOps.odbc_health` (Terraform view over `etl_dispatch_log`): one row,
  `odbc_stable` = 2+ clean runs (success/skipped) since the last connect failure, held
  slot, dead or 2 h-open run, the first of them 6+ h ago. Backtested: false every hour
  since 11-04 13:00 MT.
- **Changed** `shipping_revenue_report`'s `live_switch`: live (when loaded) until
  `odbc_stable` AND ODBC holds every screen shipper. Checked against prod with the
  health query inlined: live 281 / $1,801,612.62 now; forced stable alone, still live
  (32 shippers missing); stable and caught up, `odbc`; PlexTest always `odbc`.

## 2026-11-06 (dev) - Revenue stays on the live screens until ODBC catches up

- **Changed** the `live_switch` in `shipping_revenue_report`: live while
  `live_shipper_history` holds a shipper missing from `raw_Sales_v_Shipper`, instead of
  while the screens loaded within 3 h. A frozen ODBC run still succeeds, so the test is
  the data, not the run status. Closes the nightly fallback to the frozen numbers after
  the 7 PM load; the report returns to ODBC by itself once a `sales_orders` run brings
  the missing shippers. Checked on 11-06: 32 live shippers missing from ODBC (newest
  SH00225 vs SH00188), output identical to the deployed view (281 lines,
  $1,801,612.62); PlexTest stays `odbc`. `label_design_report` keeps its 3 h rule.

## 2026-11-05 (dev) - Revenue from live Plex screens; duplicate invoice link fixed

- **Changed** `shipping_revenue_report` (and so `sales_revenue_summary_report` and the
  scorecard Revenue tile) to read `PlexProd.live_shipper_history` +
  `live_shipping_revenue` while the screens loaded within 3 h, the same `live_switch`
  as `label_design_report` (D30). New last column `data_source` (`live`/`odbc`).
  PlexTest is unchanged. Live price/revenue are the invoiced net price/amount.
  Checked as a query on 11-05: prod live 281 lines, Oct $1,157,609.45, Nov
  $644,003.17 (frozen ODBC: Nov $302,158.49), all lines with invoice, part name and
  customer; PlexTest stays `odbc`.
- **Fixed** a doubled line: `raw_Sales_v_Shipper_AR_Invoice` holds the
  (Shipper_Line_Key 35546883, Invoice_Link 6218089) row twice (SH00105), which
  doubled that line in the ODBC branch. One row per line and link is kept now.
  The remaining October gap to the screens ($189.75) is that line's price:
  `Shipper_Line.Price` 2.53, invoiced at 1.265.
- Deploys like any report SQL (`./scripts/deploy.sh`). While the breaker holds
  `sales_orders`, no run recreates views, so the view must be created once by hand
  from the deployed SQL, as for Label Design.

## 2026-11-05 (dev) - Run emails say when Plex returned no new data

- **Added** a "no new data" check to every probed run (`main.no_new_data_info`).
  During the ODBC outage some runs got through (Supplier Returns at 14:26 MT) and
  emailed a plain SUCCESS, which read as "Plex is back" while Plex was serving the
  copy frozen at 11-04 ~18:56 MT. Now, when the probe sees exactly the Plex data of
  the probes before it, the email's "why it ran" line says since when. If 2+ runs
  also failed to connect in the last 6 h, the badge reads **SUCCESS · NO NEW DATA**
  (yellow) and says the run does not show Plex is current. The run's
  `job_run_log.detail` starts with `No new data:`, and the digest marks the row NO NEW
  DATA and counts it in its headline. Status stays `success` (breaker and dispatcher
  untouched); any BigQuery trouble in the check is logged and skipped. Replayed on the
  real 14:26 run: flagged (15 connect failures in the 6 h before; data unchanged
  since 2026-10-19). New `tests/test_no_new_data.py`; suite 120 passed. Ships with
  the next image build (Cloud Build), not `terraform apply`. Docs: `docs/OPERATIONS.md`
  § Email Status Levels.

## 2026-11-05 (dev) - Label Design from live Plex screens; screen loader hardened

- **Deployed** 2026-11-05 as tag `deploy/2026-11-05T2156Z` (main `14aa601`, 1 change:
  `sql/label_design_view.sql`). The breaker holds `label_design`, so no run creates
  views; `PlexProd.label_design_report` was created by hand from the deployed GCS SQL
  (~22:15 UTC, as claude-operator; the old definition is backed up in
  `etl-manual/view_backups/`). It returned 72 rows, all `data_source = live`. A releases
  reload then started `plex-etl-label-design-push-mgwnl`, which created 10 Monday items
  and filled 10 (orders 399, 404, 559, 561, 570, 587, 604, 615, 616). The 16:00 task run
  before the view existed exited 1 with `Unrecognized name: data_source`; expected once.
  `deploy.sh` then hung on its final `git push` of the tag (hidden credential prompt);
  the apply was already done and the tag was pushed separately.

- **Added** a third screen to `scripts/plex_live_screens.py`: `releases` ->
  `PlexProd.live_order_releases`, one row per release of every Pending Fulfillment
  order dated 2026-10-18 or later. It runs the Sales Orders (Order Entry) search one
  month at a time, then reads each order's Rapid Entry line page, whose embedded grid
  holds the release status key, priority key, due date, part, customer part and Job
  Note (the Line Items page has no Job Note). Status names come from
  `raw_Sales_v_Release_Status`; an unknown key fails the screen. First load
  2026-11-05: 160 orders, 362 releases, 71 in Label Design, about 3 min. Checked against
  Jennilyn's screenshot (587, 604 lines 2-3, 615, 616 in Label Design; 610 Open) and
  against the frozen `label_design_report`: 65 lines in both, 64 with the same Job
  Note (16668960 was edited 5 -> 4 after the freeze), 6 new since the freeze, 1 since
  moved off Label Design. The Line Items page agreed with Rapid Entry on all 362.
- **Changed** `plex_live_screens.py` safety: each screen loads or fails on its own (a
  failed screen keeps its previous table, the run exits 1); requests retry 3 times and
  log in again when Plex returns the login page; a table that would shrink under 90%
  (revenue, history) or 50% (releases) is not replaced without `--force`; the first
  load of each Denver day copies the table to `Backups.PlexProd__<table>_<yyyymmdd>`
  (7 days); `--only` runs a subset. **Added** `run_lock()` in `plex_web_export.py`, a
  lock both scripts share, so the hourly task never starts a second browser. It is an
  operating-system lock (msvcrt on Windows, flock elsewhere) on
  `etl-manual/plex_web.lock` **in the primary folder**, so a manual run from a project
  worktree and the task wait for each other. A killed run releases it with its process
  (no stale-lock timeout); a held lock exits 75 and logs the holder's pid. Tested: a
  second run while held exits 75, the next run after the holder is killed starts.
- **Fixed** `releases`: an order whose Rapid Entry grid is empty (a line with no
  release yet) now contributes nothing instead of failing the screen after 3 retries;
  only a page with no grid model at all is retried and then fails.
- **Changed** the Windows task "Plex live screens": runs on battery, starts a missed run
  when the laptop wakes, never runs two at once, and is killed after 50 min.
- **Changed** `reports/sql/label_design_view.sql`: the release rows now come from one
  of two sources. `odbc_lines` is the old query, unchanged. `live_lines` builds the
  same columns from `PlexProd.live_order_releases`, using the raw tables only for
  lookups by key (customer, users, part, customer part, BOM, attributes), with the
  screen's own text as fallback. `live_switch` picks live when the dataset is PlexProd
  AND the live table loaded in the last 3 hours, else ODBC, so PlexTest never changes
  and prod falls back by itself if the laptop task stops. New column `data_source`
  (`live` / `odbc`); the push ignores it. Tested before merge: with ODBC forced, the
  new SQL equals the deployed prod view (66 rows, 0 differences both ways), and the
  PlexTest build equals the deployed PlexTest view. The live build gives 71 lines:
  65 shared with ODBC, 6 new since the freeze, 1 gone (341). The shared lines differ
  only where Plex changed after the freeze (10 customer POs "N/A" -> a number, 1 Job
  Note and due date). 9 lines are not in the push log yet, so a push would create at
  most 9 items. That is 6 new lines plus 570, 561 and 399, which reached the frozen
  copy after the last push ran.
- **Added** to `plex_live_screens.py`: after a good releases load, start
  `plex-etl-label-design-push`. The ETL normally starts it, but it is held by the
  outage breaker. The start is gated:
  - Mon-Fri 05:00-17:50 MT only; the 6:05 PM sweep is separate.
  - The newest `label_design` ETL run in the last 40 min must not be success/partial,
    so the ETL pushes once it is back.
  - The view's `data_source` must be `live`.
  - No push execution may still be running.

  `--no-push` turns it off.
- **Deploy note:** while the breaker holds the `label_design` job, it creates no
  views. The new view is created once by hand from the deployed SQL (the same
  substitution `main.py` does); the job recreates it identically once ODBC is back.
- Runbook: `docs/PLEX_SCREEN_EXTRACTION.md`.
- **Added** the hub tab "Screen extraction" (`scripts/hub/screens_tab.py`, live page only):
  why and how the screens are read, a screenshot of each screen, safeguards, why it
  cannot collide with the ETL, live status (table sizes and freshness, releases by
  status, which source Label Design reads, today's push outcomes, the ETL's newest
  Label Design runs, the task log's recent runs) and how to retire it.
  `python scripts/hub/screens_tab.py --refresh` writes the status; screenshots and
  status live in `docs/hub/screens/` (gitignored, customer data). **Fixed** the hub's
  summary row, which stayed visible on the QuickBooks, Audit and new tab because
  `.stats { display: grid }` overrode `hidden`.

## 2026-11-05 (dev) - Live Plex screens: shipping revenue and shipper history

- **Added** `scripts/plex_live_screens.py` (+ `plex_live_screens.cmd` for Windows Task
  Scheduler). ODBC and the SQL Development Environment are frozen at 2026-11-04 ~18:56,
  but Plex's own screens are live. It logs into Plex headless and calls each screen's
  Search request, then replaces two BigQuery tables (go-live 2026-10-01 to today, one
  month per request; the ETL never touches them):
  - `PlexProd.live_shipping_revenue` from Shipping Revenue by Part Group, one row per
    invoiced line. The screen returns a row per line per GL account with Revenue
    repeated (October lines also post $0 to 41000-01-01), so rows are collapsed and the
    account amounts kept in `gl_amounts`. A long date range is capped at 500 rows and
    repeats lines, so a month at the cap fails the run.
  - `PlexProd.live_shipper_history` from Shipper History, one row per shipped line.
- First load: 250 lines each, through INV0000158 / SH00208. October $1,157,609.45 vs
  `shipping_revenue_report` $1,158,178.69: the only difference is INV0000068
  (93105-00KAYAN-0), which the report counts twice ($379.50 x 2) because Plex links it
  to the invoice twice; Plex books it at net $189.75 (40200 $379.50, 41000 -$189.75).
  November MTD $490,911.02 (report on the frozen data: $302,158.49).
- Found: Bookings by Day is empty for Sep-Nov (Vox does not use Plex bookings), and
  Customer Shipping's open shipper lines carry quantities but no prices.

## 2026-11-05 (dev) - Plex web export: raw tables via the SQL Development Environment

- **Added** `scripts/plex_web_export.py`: logs into Plex with headless Chromium
  (Playwright, `PLEX_PORTAL_USERNAME` / `PLEX_PORTAL_PASSWORD` from `.env`) and posts
  `SELECT x.* FROM <view> AS x` to the page's own "Download Results As CSV" request
  for the 21 raw tables the revenue, shipping, sales-MTD and AR invoice reports read.
  Each file must match a `COUNT(*)` run the same way. Without `--swap` it only stages
  and compares; with `--swap` it backs each raw table up (7-day expiry), skips any
  table the ETL wrote during the run or a file under 90% of current rows, and
  replaces the rest. First run: 21/21 exported and matched, 3 min.
- **Changed** `scripts/load_plex_csv_dump.py`: the per-file work is now
  `load_file()`, shared by both scripts; the CLI behaves as before.
- **Found:** that page reads the same stale copy as ODBC. On 2026-11-05 its newest
  rows were from 2026-11-04 ~18:56 Plex time (last shipper SH00188), while the live
  Shipping Revenue by Part Group screen already showed SH00189-SH00208. So the
  script cannot get newer data than the ETL would until Plex's copy catches up.

## 2026-11-05 - D28 paged reads deployed

- PR #113 shipped: Cloud Build `a50baee9` put `etl:d1901eb` on all 31 Cloud Run jobs
  (run as `claude-operator`); `./scripts/deploy_as_claude.sh` applied the six
  `sales_orders` / `part_on_hand_inventory` / `part_routing` YAMLs (prod + test), tag
  `deploy/2026-11-05T1813Z`. GCS checked: 29 / 4 / 18 `page_key` lines in each, as in git.
- The manually loaded raw tables (entries below) need nothing when Plex returns:
  every `sales_orders` extraction is unfiltered and written with `WRITE_TRUNCATE`,
  so the first clean run replaces them whole with live rows, and the YAML change
  alone moves the probe fingerprint, so that first run is a full one.

## 2026-11-05 (dev) - Sales MTD, AR GL lines and shipper containers loaded from exports

The first manual load (below) left Sales MTD flat, because the sale date comes from
`Sales_v_PO_Change`. Emilio exported three more views from Plex SQL Developer
(`etl-manual/nov-5/`, now gitignored) and they were loaded ~17:54 UTC.

### Changed
- `scripts/load_plex_csv_dump.py`: `DATETIME` columns (e.g.
  `Sales_v_Shipper_Container.Loaded_Date`) get the same wall-time + UTC-offset shift
  as integer dates, stored as a naive datetime (checked on `6EE8GC-0001`: CSV
  4:38:22 PM, table 10:38:22); keys can be several columns; keys added for
  `Sales_v_Shipper_Container` and `Accounting_v_AR_Invoice_Dist`
  (`Invoice_Link`, `Line_Item_No`).

### Changed (data only, PlexProd)
- Backed up `raw_Sales_v_PO_Change`, `raw_Sales_v_Shipper_Container` and
  `raw_Accounting_v_AR_Invoice_Dist` to `Backups.PlexProd__raw_<view>_20261105b`
  (90-day expiry, verified row for row), then replaced them: `Sales_v_PO_Change`
  1,984 → 2,035, `Sales_v_Shipper_Container` 6,914 → 7,313,
  `Accounting_v_AR_Invoice_Dist` 358 → 371. Every existing row matched exactly,
  except that AR GL line dates lose their milliseconds.
- Sales November to date (`sales_vs_goal_report`): $530,147 / 47 orders →
  $759,519 / 58 orders; October unchanged. `ar_invoice_lines_report` 223 → 230 rows.
  All 87 PlexProd views still query.
- The next successful ETL run overwrites these tables with live Plex data.

## 2026-11-05 (dev) - LF pin for terraform/*.sql; etl-manual/ ignored

- `.gitattributes`: `terraform/*.sql text eol=lf`. A Windows checkout wrote
  `backup_snapshots.sql` and `msl_demand_daily.sql` as CRLF, so a plan from this
  laptop showed both scheduled queries as "update" with identical text (the Mac
  deploy had uploaded LF). Same fix as the 2026-09-24 one for `reports/**`.
- `.gitignore`: `etl-manual/` (Plex SQL Developer exports hold customer data),
  next to `manual-dumps/`.
- `docs/CLAUDE_CODE_IAM.md`: `gcloud builds submit` works as `claude-operator`;
  PR #113 shipped as `etl:d1901eb` on all 31 jobs.

## 2026-11-05 (dev) - Revenue and shipping refreshed from Plex SQL Developer exports

Plex prod ODBC is still down (incident doc). Ad-hoc reruns of sales-orders
(16:17 UTC) and part-on-hand-inventory (16:48 UTC) each connected on the third
attempt and then hung until Cloud Run killed them (`Sales_v_PO`, `Part_v_Container`).
Revenue and shipping were the most-asked reports, so Emilio exported the 9 raw
views they read from Plex SQL Developer, and they were loaded by hand.

### Added
- `scripts/load_plex_csv_dump.py`: loads `SELECT * FROM <view>` CSV exports into
  `Backups.stage_raw_<view>_<tag>` with the raw table's exact schema, compares
  every matched row with the current table, and with `--swap` replaces
  `PlexProd.raw_<view>`. Measured format rules: `NULL` → NULL, `True`/`False` → 1/0,
  dates are Plex local wall time and are stored as that time plus its UTC offset
  (-6 h MDT, -7 h MST), in integer nanoseconds. 14,834 dates checked; the CSV drops
  milliseconds (under 1 s).
- `.gitignore`: `manual-dumps/` (the exports hold customer data).

### Changed (data only, PlexProd, ~17:20 UTC)
- Backed up 13 raw tables to `Backups.PlexProd__raw_<view>_20261105` (plain copies,
  90-day expiry; the operator account cannot create snapshots there), every one
  verified row for row.
- Replaced 9 raw tables from the `manual-dumps/nov-5` exports: `Sales_v_PO` (570),
  `Sales_v_PO_Line`, `Sales_v_Release`, `Sales_v_Price` (1,182 each), `Sales_v_Shipper`
  (143), `Sales_v_Shipper_Line`, `Sales_v_Shipper_Line_Release` (233 each),
  `Sales_v_Shipper_AR_Invoice` (231), `Accounting_v_AR_Invoice` (140). Every column
  matched by name and count. Rows unchanged in Plex came out identical cell for cell,
  except sub-second date precision. The differences were real Plex edits: 11 order and
  13 release status changes, and 7 releases newly fully shipped.
- All 87 PlexProd views still query. Revenue MTD $291,553 → $302,158 (4 Nov
  shipments); Total in Shipping $8.79 → $149,877; WIP $5.81M → $6.03M; pipeline
  $934K → $805K. **Sales MTD did not move:** the sale date comes from
  `Sales_v_PO_Change`, which was not exported.
- The next successful ETL run overwrites these tables with live Plex data; nothing to undo.

## 2026-11-05 (dev) - Plex reads in bounded, retried pages (D28)

Plex prod ODBC has been degraded since 2026-11-02 and down since 11-04 19:19 UTC
(`docs/PLEX_PROD_ODBC_INCIDENT_2026-11-04.md`). Reads hung on views of every
size (`Sales_v_PO`, ~500 rows, 18 times), so paging alone could not help: each
page had to be bounded and survivable. Not deployed.

### Changed
- `main.py`: every read of an extraction with `page_key` (count, pages, boundary groups, NULL keys, and the single pull of a view that fits one page) goes through `guarded_read()`. A read is abandoned after 150 s (`PLEX_QUERY_TIMEOUT_SECONDS` 120 + `PLEX_QUERY_GRACE_SECONDS` 30) on a wall clock, its cursor cancelled and its connection dropped in the background. A hang, a driver timeout (`HYTxx`) or a connection error (`08xxx`) gets a new connection and the same page again, up to `PLEX_PAGE_ATTEMPTS` (3) sends, 10 s then 20 s apart, resuming from the last key. After `PLEX_MAX_HUNG_QUERIES` (4) hangs in a run, the remaining paged extractions fail at once (`PlexUnresponsive`), so the run ends partial with its outcome written instead of being killed. A table whose page still fails keeps yesterday's rows; the others carry on. Retries and hangs show as warnings in the run email. The run's connection lives in a `PlexSession`; unpaged extractions keep their old behaviour (unbounded, one reconnect on `08S01`).
- `validate_extraction()` accepts `date_col` with `page_key`; `date_col` then only sets the `max_modified_at` watermark (kept for `Sales_v_PO_Change`).
- `reports/sales_orders.yaml`, `reports/part_on_hand_inventory.yaml`, `reports/part_routing.yaml` and their `reports/test/` twins: every extraction sets `page_key` (its integer key from `catalog/full_schema_catalog.csv`) and a `page_size` (500 for lookups and sales tables; 1,000-5,000 mid-size; 10,000 `Part_v_Container`; 25,000 `Part_v_Flat_BOM`). Counts unchanged: 29 / 4 / 18 in both files.
- Docs: `docs/TECHNICAL_REFERENCE.md` (new "Every paged read is bounded and retried"), `docs/OPERATIONS.md`, OPEN_ITEMS D28.

### Verified
- On the Plex **test** host from local Docker (2026-11-05): the OpenAccess driver ignores `SQL_ATTR_QUERY_TIMEOUT` (pyodbc `conn.timeout` of 1-2 s; a 40-52 s query ran to completion). The wall clock abandoned the same query at 5.0 s and a new connection read normally. The three test pipelines ran clean with paging (OUTPUT_MODE=local, CSV only): every count matched, no page notes.
- Tests: `tests/test_paged_retry.py` (new: hang, reset and driver-timeout retries, resume not restart, bad query not retried, run-wide stop, failed reconnect, prod/test YAML parity). Whole suite in the ETL image: 112 passed.

## 2026-11-04 (dev) - Health check, Plex prod ODBC incident, hub refresh

### Added
- `docs/HEALTH_CHECK_2026-11-04.md`: read-only check of the prod/test ETL, the Label Design push (healthy: 41 items since 10-28, no duplicates or misses) and every scorecard figure on PlexProd. No double counting found; October is distorted by the go-live (2026-10-16 order load, production from 10-19), so November is the first clean month. Tests: 98/98 inside the ETL image; local Docker against the test host passes (amd64 image required on Apple Silicon).
- `docs/PLEX_PROD_ODBC_INCIDENT_2026-11-04.md`: Plex prod ODBC degraded from 2026-11-02 12:32 UTC (connect no-answers, `08S01` resets, reads hanging until the Cloud Run timeout) and down from 11-04 19:19 UTC; the test host was unaffected. Timeline, evidence, what to send Plex, how to tell it is over.
- OPEN_ITEMS: D20 updated with the recurrence; new D28 (no Plex query timeout, so hung reads are killed with no outcome), D29 (PlexTest `msl_rules` missing), S18 (October not comparable), L17 (push follow-ups); D27 note.

### Changed
- Data Hub rebuilt from a fresh snapshot (2026-11-04 15:45 UTC) and republished (v33); `docs/hub/index.html` and `docs/hub/label_design_colours.json` regenerated. No code, SQL or infrastructure change.

## 2026-10-30 (dev-label-design) - Label Design → Monday signed off

### Changed
- Jennilyn accepted the integration: "the label -> monday.com integration is g2g at this point." `label-design/STATUS.md` records the sign-off; L8 and L13 stay open as follow-ups.

### Removed
- OPEN_ITEMS L13 closed as archived (Emilio, 2026-10-30). The Plex REST API push (`deploy/plex_api_function/push.py`, `plex_api_label_design_report`) was merged in PR #42 but never deployed, and stays parked: a review found it would duplicate items on the team's live board and push orders that are not Pending Fulfillment. `deploy/plex_api_function/ARCHIVED.md` lists every fix needed before any deploy; point a revived push at a sandbox board, never the team's boards. The test extractor `plex-api-extract-test` is unchanged and still lands PlexTest `plex_api_*` tables; PlexProd has none. Revisit if the API replaces ODBC (Jennilyn's near-real-time labeling report, parked until November, needs the API). L8 stays open.

## 2026-10-30 (dev) - Pipeline counts Deposit Review as pending approval

### Changed
- `pipeline_plex_value_report` includes both Deposit Review statuses (2587 Initiate Payment Request, 2656 Bypass Payment Request) beside Pending Sales Approval (2585). Jennilyn: "orders in Deposit Review haven't been approved yet, so they belong in the Pending Approval pipeline number. Without them, the scorecard misses about $350K." She had changed the live PlexProd view by hand (20:08 UTC); every pipeline run recreates views from the repo's SQL, so the next extracting run would have reverted it. The repo version returns exactly her live view (218 rows, 0 differences, $1,310,506). Deposit Review adds 104 lines, $351,057, under the `Pending Sales Approval` stage. Plex SQL copy updated. Doc: `docs/reports/pipeline_plex_value_report.md`.

### Deployed
- PR #111, `deploy/2026-10-30T2026Z`. Prod adhoc `plex-etl-sales-orders` (29 extractions) recreated the view from the repo; its live definition reads `IN (2585, 2587, 2656)` and it returns the same 218 rows (Deposit Review $351,057 under Pending Sales Approval). Her hand edit is now permanent.

### Documented
- New: a hand edit to a live view lasts only until the next extracting run, not the next deploy. Recipe in `docs/OPERATIONS.md` "A view was edited by hand in BigQuery"; sections in CLAUDE.md (also one on the 9-part cutover); hub traps in `docs/hub/platform.json` and `docs/hub/field_manual.json` (plus "Deposit Review is still pending approval"); hub index rebuilt.

## 2026-10-30 (dev) - Bottling 9-parts count from 1 Nov, with a double-credit flag

### Changed
- Jennilyn, 2026-10-30: "we want to track bottling/packaging totals for parts that start with 9 starting now." She removed the 5-part BOM from those 9-parts so the output is made once; about 14 in-use 9-parts still carry one, and finishing them is hers. Her suggestion: keep dropping 9s for October, count them from November. `packaging_daily_report`, `production_monthly_by_workcenter_group_report` and `weekly_production_update_report` now drop Bottling records on 9-parts (bulk cases exempt, as before) only when dated before 2026-11-01. `production_vs_goal_report` inherits it from the monthly view.

### Added
- Visibility, not a filter: `bottling_9part_qty` and `bottling_9part_with_5_bom_qty` on the daily and monthly views, `mtd_bottling_9part_qty` and `mtd_bottling_9part_with_5_bom_qty` on the weekly one. The second is 9-part Bottling output whose part still has an active 5-part BOM line (`raw_Part_v_BOM`): possible double credit, which should read 0 once her BOM changes are complete.
- Checked on PlexProd before deploy: all three views return exactly the deployed rows and quantities (no November data yet). A simulation with the cutover at 1 Oct added 303,354 to October Bottling (480,543 → 783,897), all flagged, because the BOM extract (15:58 UTC 10-30) still showed 6,370 of 6,589 9-parts with a 5-part line. Plex SQL copies carry the cutover; the visibility columns are not ported. Docs: the four report docs, `reports-list/production.md`, `spreadsheets/weekly_production_update.md`, `spreadsheets/packaging_daily_report.md`.

### Deployed
- PR #107, `deploy/2026-10-30T1714Z`. Prod adhoc `plex-etl-sales-orders` (29 extractions, fresh BOM) then `plex-etl-work-orders` (15 extractions) recreated the four production views. On the same fresh data the live views equal the old rule exactly (monthly 6/6, packaging daily 56/56, weekly 4/4 rows, 0 differences); October Bottling 493,856, flag columns 0. **Her BOM change is not visible yet:** after the 17:17 UTC BOM load, 6,168 of 6,387 active 9-parts still have an active 5-part BOM line, e.g. 93035-09VOXNU-0 → 53035-09VOXNU-0 on its only operation. D27.

## 2026-10-30 (dev) - Daily history of gross vs netted demand

### Added
- `PlexProd.msl_demand_daily`, filled by a new scheduled query `msl_demand_daily` (Terraform `google_bigquery_data_transfer_config`, every day 13:00 UTC, after the 4 AM MT full prod run, as the ETL service account). One row per stocked part per day from `inventory_available_to_sell_report`: stock, order demand, gross and netted component demand, `covered_by_stock_qty` (gross − netted), availability, and MSL's reorder point and flag where the part is in MSL. Jennilyn asked to track both numbers; the views only show today. The query creates the table if missing and replaces today's rows, so a re-run is safe. Checked read-only on PlexProd: 2,849 rows, one per part, 1,010 in MSL; capsule 33312-00NUT46-0 reads 12,050,000 / 2,182,496 / 9,867,504. Added to `terraform/backup_snapshots.sql` (BigQuery-only data). Docs: `docs/BOM_DEMAND_NETTING.md` "Tracking it over time", `docs/OPERATIONS.md` Backups, `approaching_msl_report.md`, CLAUDE.md.

### Deployed
- Same day: PR #106, `deploy/2026-10-30T1637Z` (created the transfer config, updated the backup query). A manual run of the scheduled query as the ETL account SUCCEEDED and wrote the first day: 2026-10-30, 2,849 rows, one per part, 1,010 in MSL; capsule 33312-00NUT46-0 12,050,000 / 2,182,496 / 9,867,504. Next run: 13:00 UTC daily.

## 2026-10-30 (dev) - Plex SQL copies: netting ported, lot detail added; fast follows tracked

### Changed
- `reports/plex_sql/inventory_available_to_sell_view.sql` carries the level-by-level netting in T-SQL (recursive CTE for low-level codes, seven stages, `CROSS APPLY (VALUES)` for BigQuery's `UNNEST`), with `gross_component_demand_qty`, `bom_low_level_code` and `bom_depth_beyond_netting`. `inventory_out_of_stock_view.sql` is rebuilt from it, which also brings the 10-28 wrapper fix it had missed. Both back to medium confidence; untested in Plex SQL Developer (D13). `approaching_msl_view.sql`'s "stale" flag was wrong (that copy never computed demand) and is removed; its notes point at the available-to-sell copy.

### Added
- `reports/plex_sql/inventory_lot_detail_view.sql`: Plex SQL copy of the lot detail view, with the valuation summary inlined for unit cost. The hub listed it as missing.
- OPEN_ITEMS D26: netting and lot detail fast follows (open jobs, due dates, two questions for Jennilyn, depth check).

## 2026-10-30 (dev) - BOM demand netted level by level (Approaching MSL double count)

### Fixed
- Component demand counted stock already made. `inventory_available_to_sell_view.sql` multiplied every open order down the flat BOM, ignoring stock at the levels in between. Jennilyn's example: 50,000 bottles of 93312-00NUT46-0 ordered, 40,944 in stock. Bright bottle 53312 showed 50,000 and capsule 33312-00NUT46-0 showed 50,000 × 241 = 12.05M. Netted (her rule: one BOM level at a time, pass down only what is not stocked), they are 9,056 and 2,182,496. The view now walks the single-level `Part_v_BOM` in low-level-code order (recursive walk for depth, then seven unrolled netting stages for levels 0 to 6; each stage reads the previous once). A wrapper key passes its demand to the stocked key, which nets it against pooled stock. `component_demand_qty`, `total_demand_qty` and `available_vs_total_demand` are netted. New columns: `gross_component_demand_qty` (the old flat figure), `bom_low_level_code`, `bom_depth_beyond_netting` (a part deeper than 6 keeps gross). Checked on PlexProd: same 2,882 rows; netted never exceeds gross; 737 parts reduced; parts short 997 → 786; about 12 s.
- `approaching_msl_report` reads the netted demand and gains `gross_demand_qty`, equal to the old `demand_qty` on all 1,445 parts. Jennilyn wants both. 585 parts' demand went down; 85 are no longer at reorder point (848 → 763), none newly. `inventory_out_of_stock_report` reads the netted figure too. Docs: the full write-up is `docs/BOM_DEMAND_NETTING.md` (worked example, rule, SQL design, columns, effect, check queries, limits), linked from the README and a new CLAUDE.md section; report docs `inventory_available_to_sell_report.md`, `approaching_msl_report.md`, `inventory_out_of_stock_report.md`; `reports-list/supply-chain.md`; hub field manual (teardowns + a "Gross vs netted demand" trap) and `docs/hub/index.html` rebuilt.

### Deployed
- PRs #103/#104, `deploy/2026-10-30T1555Z`. Prod adhoc `plex-etl-sales-orders` loaded 29 extractions and recreated the three views. Jennilyn's chain reads 9,056 / 9,056 / 2,182,496 (gross 50,000 / 50,000 / 12.05M); MSL 763 of 1,445 at reorder point; available-to-sell: 0 parts netted above gross, 0 beyond depth, 786 short.

## 2026-10-30 (dev) - Inventory by lot with Best By

### Added
- `inventory_lot_detail_report` (new view on the `inventory_snapshot` pipeline, prod and test configs, Terraform SQL object): active stock by part, lot and container status, with quantity, Go-Live value, the lot's Best By date and `days_to_best_by`, and flags `is_expired_status`, `is_available`, `in_valuation_total`. Asked for by Jennilyn: drill into Lot Hold / Expired / Quarantine, and list lots reaching Best By within X days. Best By is the `Part_v_Lot_Shelf_Life` date whose type `Part_v_Shelf_Life_Type` flags `Best_By = 1` (key 327; 329 Use By, 333 Sell By, 364 Retest). PlexProd 10-29: 5,030 rows, all distinct (part, lot, status); valuation-scope value $15,180,711.53 and available $11,900,013.15, both equal to `inventory_valuation_total_report`; Expired $1,035,247.19; 125 rows reach Best By within 90 days; 25 are past Best By but not marked Expired. PlexTest: 5,066 rows. Fills the Quality "Expired or Expiring Materials" and "Experation Status" rows. Doc: `docs/reports/inventory_lot_detail_report.md`.

### Deployed
- PR #102, `deploy/2026-10-30T1555Z` (with #103/#104). Prod adhoc `plex-etl-inventory-snapshot` created the view: 5,030 rows, valuation scope $15,180,711.53, available $11,900,013.15, Expired $1,035,247.19, 125 rows within 90 days of Best By, 25 past Best By and not Expired. PlexTest gets it on the nightly run.

## 2026-10-30 (dev) - Available (usable) inventory value alongside the total

### Added
- `inventory_valuation_total_report.available_inventory_value`: the part of the total in available stock (OK / Hold / Inspection Required / Hold for Design Order, `part_on_hand_inventory_report`'s rule, read from that view so the rule stays in one place). The summary gains `available_on_hand_qty` and `available_inventory_value` per part. Columns only: same grain (PlexProd 10-29: 2,015,264 rows, all distinct keys), `total_inventory_value` and the part counts unchanged. 10-29 prod: $11,900,013.15 available of $15,180,711.53. Plex SQL copies updated. D25 (d).

### Deployed
- Same day: PR #101, `deploy/2026-10-30T1508Z`. A prod adhoc `plex-etl-inventory-snapshot` run recreated the three views; `inventory_valuation_total_report` reads $15,180,711.53 total, $11,900,013.15 available, 1,143 valued and 1,079 uncosted parts.

## 2026-10-30 (dev) - Inventory valuation part counts match the total's stock

### Fixed
- `inventory_valuation_total_report.uncosted_on_hand_part_count` still read `part_on_hand_inventory_report` (available stock only) after the total moved to every active container except Receiving, so it counted different stock than the total. It now counts the same containers. `valued_part_count` also counted parts costed at $0, which the uncosted count includes too; it now needs a positive cost. Against PlexProd 10-29: 2,222 parts in stock = 1,143 valued + 1,079 uncosted (were 2,102 and 1,056, overlapping). The total is unchanged, $15,180,711.53. The view header's stale $11.87M is replaced. D25 (a) and (e).

### Changed
- The Plex SQL Developer copies in `reports/plex_sql/` caught up with the BigQuery views: the summary gains `cost_model_name` and `is_primary_cost_model` (`Part_v_Cost_Model`); the total reads the primary model only, the new stock scope and the new counts. Still not run in Plex SQL Developer (D13).

### Deployed
- Same day: PR #100, `deploy/2026-10-30T1450Z`. A prod adhoc `plex-etl-inventory-snapshot` run recreated the three views; `inventory_valuation_total_report` reads $15,180,711.53, 1,143 valued and 1,079 uncosted parts.

## 2026-10-30 (dev) - Inventory value matches Plex's Inventory Valuation screen

### Fixed
- `inventory_valuation_total_report` read **$11,900,013** in PlexProd against Plex's Inventory Valuation screen at **$15,180,711.53**, both on Go-Live costing (Jennilyn: Plex's figure is correct). The cost per part was right. The quantity was not: `inventory_valuation_summary_view.sql` took it from `part_on_hand_inventory_report`, which counts only available stock (OK / Hold / Inspection Required / Hold for Design Order). That left out Lot Hold ($1.12M), Expired ($1.04M), Quarantine ($0.70M), Allocated ($0.41M) and Released/Rework/Defective (about $19K). The summary view now sums `raw_Part_v_Container` itself, every active container except Receiving. Run against the 10-29 prod load, the Go-Live total is $15,180,711.53, Plex's figure to the cent. The Receiving exclusion rests on one $699 container. `part_on_hand_inventory_report` is unchanged. The Plex SQL copy (`reports/plex_sql/`) has the same filter change. Fast follows: D25. Docs: `docs/reports/inventory_valuation_total_report.md`, `docs/reports/inventory_valuation_summary_report.md`.

### Deployed
- Same day: PR #99, `deploy/2026-10-30T1420Z` (the plan also rewrote `backup_snapshots_weekly`'s query with LF line endings; same text). A prod adhoc `plex-etl-inventory-snapshot` run loaded 4 extractions and recreated the three views; `inventory_valuation_total_report` reads $15,180,711.53 for 2026-10-29.

## 2026-10-29 (dev) - Data Hub History tab reads CHANGELOG.md and OPEN_ITEMS.md

### Fixed
- The hub's History tab came from hand-kept lists in `docs/hub/platform.json`, last edited 10-22, so it still showed L7/L9/L11/L18 open and nothing after 10-27. `scripts/hub/build_hub.py` now builds "Recent changes" from the 40 newest `CHANGELOG.md` entries and "Open items" from the `docs/OPEN_ITEMS.md` tables on every build. The copies in platform.json are only a fallback.

## 2026-10-29 (dev) - approaching_msl_report_v2 retired

### Removed
- `voxdatalake.PlexProd.approaching_msl_report_v2`, Jennilyn's hand-made copy of the Approaching MSL view (2026-10-27). She moved her dashboard pages to `approaching_msl_report`, which has the same filter columns plus the 10-28 fixes v2 missed (double-counted wrapper stock, zero-stock parts left out). No view or config referenced it; its definition was backed up before the drop. Docs: D21, `docs/reports/approaching_msl_report.md`, `reports-list/supply-chain.md`.

### Deployed
- The AR invoice distribution entry below shipped the same day: PR #94, `deploy/2026-10-29T2215Z`. A prod adhoc run loaded 29 extractions and wrote 222 rows (90 invoices) to `raw_Accounting_v_AR_Invoice_Dist`; `shipping_revenue_report` recreated with 132 rows, $840,683.65.

## 2026-10-29 (dev) - AR invoice distribution extracted

### Added
- `raw_Accounting_v_AR_Invoice_Dist` in the Sales Orders pipeline (prod and test configs, 29 extractions each): one row per GL line per AR invoice (`Account_No` 12200 AR / 40200 revenue, `Debit`, `Credit`, `Shipper_Line_Key`, `Part_Key`). Jennilyn asked for both Accounting tables behind `shipping_revenue_report`'s invoice number; `Accounting_v_AR_Invoice` already landed with `invoice_no`. Raw table only, no view reads it yet. Confirmed in Plex SQL Developer before adding.

## 2026-10-29 (dev) - Cloud Build's image check read an empty field

### Fixed
- `deploy/cloudbuild.yaml` deploy-all: the image check added this morning (audit A3) read `template.template.containers[0].image`, which `gcloud run jobs describe` always returns empty. Build f55f527b (SHORT_SHA=800785e) updated all 31 jobs to `etl:800785e`, then reported every job as "image:unknown" and failed before the smoke test. It now reads `spec.template.spec.template.spec.containers[0].image`, checked against `plex-etl-label-design`. Found by the Label Design session.
- `docs/reports/inventory_valuation_summary_report.md`: Plex's Cost Models screen confirms Go-Live (primary) is material only and Standard Cost 2026 includes labor/overhead.

## 2026-10-29 (dev) - Fixes from the post-release audit (prod data since 10-19)

**Deployed 2026-10-29:** image `etl:800785e` on all 31 jobs (build f55f527b), Terraform (tag `deploy/2026-10-29T1914Z`), `etl-dispatcher` revision 00008. Adhoc prod runs at 20:38 UTC succeeded (inventory_snapshot, sales_orders, work_orders, purchasing_open_orders) and all 15 changed views were recreated with rows. `raw_Part_v_Cost_Model` has 6 models, primary 4402; inventory value on the primary model is $11,867,250.

Two audits of what prod ran and produced since the 10-19 release found 23 issues (hub "Audit" tab). This entry fixes the ones code can fix. Numbers below are from PlexProd on 29 Oct.

### Fixed
- **B2, sales rep:** the rep came from `Sales_v_Order_Salesperson` with `Sort_Order = 1` / `= 2`, which Plex often leaves blank or numbers otherwise. The nine rep views now take the first and second rep by `Sort_Order` (`QUALIFY ROW_NUMBER()`). `sales_orders`, `sales_orders_open`, `sales_orders_aging`, `sales_orders_pending_approval`, `sales_orders_rush_open` and `sales_revenue_by_rep` also resolve the order's Inside Salesperson, then the customer's Assigned To, then Order Salesperson, with a new `sales_rep_source` column. `sales_orders`: rep on 853 of 924 rows (was none).
- **B4, `sales_orders.order_total`:** the sum of the order's line totals instead of `Master_Price`, which is 0 on every prod order. 874 of 924 rows now have a total.
- **B5, work orders:** `qty` reads `Part_v_Job.Quantity` before the operation's (blank in prod) in `work_orders`, `labeling_open_work_orders` and `printing_open_work_orders`. `work_orders.run_time_planned` falls back to job quantity / operation rate when the fixed run time is 0. `mfg_job_schedule` and `bottling_job_schedule` are unchanged: there the operation quantity means completed output.
- **B1, inventory value counted once per cost model:** `Part_v_Cost_Model` is extracted (Inventory Snapshot pipeline, prod and test: 3 -> 4 extractions). `inventory_valuation_summary` gains `cost_model_name` and `is_primary_cost_model`; `inventory_valuation_total` values the primary model only: $11.87M over 1,940 parts.
- **B8, `uncosted_on_hand_part_count`:** counts on-hand parts with no positive cost (anti-join), not only parts with no cost row. Was always 0; now 1,048.
- **A1, dispatcher:** a recovery Cloud Run refused (`dispatch-failed`) no longer counts as done. `start_job` retries a 5xx 3 times with backoff.
- **A2, dispatcher:** a run killed by its timeout that was the last of its batch hands the digest role to its follow-up, so the batch digest still goes out.
- **A5, Label Design during an outage:** `main.py` writes a dispatcher-less run's connect failures to `etl_dispatch_log` as `reason = 'external'` (and a good run that ends a failure streak), so the breaker opens in the morning gap too. `plex-etl-label-design` `max_retries` 1 -> 0.
- **A3, Cloud Build:** the deploy-all step no longer stops at the first failed `gcloud run jobs update`; it updates every job, then checks each job's image and fails if any differ.

### Added
- **B11:** `line_no` on `sales_orders` (dense rank of `PO_Line_Key` within the order; Plex's `Line_No` is one value on every line) and on `purchasing_open_orders` (`Line_Item_No`).
- **A6, A7, dispatcher recovery:** one recovery run at a time until one succeeds, then `RECOVERY_PER_TICK`; `RECOVERY_PRIORITY` (default sales-orders, work-orders) first.
- **A4:** `scripts/check_sql_uploads.py`: every `sql_file` in `reports/*.yaml` and `reports/test/*.yaml` must have its `google_storage_bucket_object`. Run by the pre-commit hook (override `ALLOW_MISSING_SQL_UPLOAD`) and by `scripts/deploy.sh`.
- Tests: `tests/test_breaker_evidence.py`; `tests/test_dispatcher.py` covers A1, A2, A6, A7 and the start retry.

### Changed
- Docs: the 14 affected `docs/reports/*.md`; `docs/OPERATIONS.md` (the `external` reason, hand runs with `RUN_MODE=adhoc` (A9), start retries, timeout digest, recovery order and throttle, Label Design feeding the breaker).

### Not changed
- A8 (partial run counts as Plex up): a partial run did connect, and the breaker is about connect refusals. B9 (history rows blank): already in the doc. B14 (column types differ): the SAFE_CAST rule covers it. B3, B6, B7, B10, B13 need people or Plex, not code.

## 2026-10-29 (dev) - Claude Code can deploy and run jobs via a `claude-operator` account

### Added
- `claude-operator@voxdatalake.iam.gserviceaccount.com` (created by hand, not Terraform). Roles: editor, projectIamAdmin, iam.roleAdmin, secretAccessor. It has no key; only `claude-readonly` may impersonate it, so Claude stays read-only unless a command names the operator. Cloud Resource Manager API enabled on `voxdatalake`, which Terraform needs when it runs as a service account.
- `scripts/deploy_as_claude.sh`: runs `scripts/deploy.sh` with a one-hour operator token (`GOOGLE_OAUTH_ACCESS_TOKEN`). The guard, review and typed confirmation are unchanged. First plan as the operator: No changes.
- `scripts/claude/auto-merge-pr.sh`: copy of the Claude Code hook that merges a PR right after `gh pr create`. Parasol PRs merge as `emiliodparasol` with a per-command token. The old version switched to `emiliodom`, which can't merge here, and never ran on Windows because `jq` is missing.

### Changed
- `docs/CLAUDE_CODE_IAM.md` rewritten around the two accounts, with a per-laptop checklist (gcloud, Claude settings, checks, Terraform, GitHub) for setting up the Mac. `CLAUDE.md`, `docs/AI_WORKFLOW_HANDOVER.md` §4 and §5, and OPEN_ITEMS D17/D23 match it.

## 2026-10-29 (dev) - Shipping Revenue: order, PO and invoice numbers

Jennilyn asked for the invoice number and the Plex order number on the shipping revenue report.

### Added
- `Accounting_v_AR_Invoice` extracted into `raw_Accounting_v_AR_Invoice` (Sales Orders pipeline, prod and test configs: 27 -> 28 extractions). It is the only place Plex keeps the invoice number; `Sales_v_Shipper_AR_Invoice` has just the `Invoice_Link` key.
- `shipping_revenue_report`: `order_no` (`Sales_v_PO.Order_No`), `po_no` (`Sales_v_PO.PO_No`) and `invoice_no` (`Accounting_v_AR_Invoice.Invoice_No`), after `shipper_no`. The order chain joins on `Shipper_Line.Release_Key`, which matched `Sales_v_Shipper_Line_Release` on every line in test and prod. Checked on PlexProd (invoice table stubbed): 123 rows and $840,402.92, same as the live view; every line has one order (73 orders).
- Docs: `docs/reports/shipping_revenue_report.md`; Plex SQL Developer copy updated to match.

## 2026-10-28 (dev) - Approaching MSL: at reorder point needs a reorder point (or negative stock)

### Changed
- `approaching_msl_report.at_reorder_point` is `quantity_available <= reorder_point` only when the part has a reorder point; with none, it is true only when `quantity_available` is negative. Before, `0 <= 0` flagged 23 parts with no reorder point and nothing available or due. Kept `<=` (the usual reorder rule; the sheet's `<` differs on 4 parts). Tested on PlexProd: 854 of 1,435 at reorder point (was 877).

## 2026-10-28 (dev) - Approaching MSL: demand_qty column; reorder point from Plex only

Jennilyn's answers (2026-10-28): the reorder point is Plex's only; at reorder point stays after open-order demand; no capsules-only default (the dashboard splits by part type); average daily usage stays NetSuite's until Plex has the history. Her "Vox Inventory Demand" dashboard showed `open_job_qty` (jobs making the part, i.e. incoming supply) as "Demand", so On Hand − Demand never matched Qty Avail.

### Added
- `approaching_msl_report.demand_qty` (last column): the demand `quantity_available` subtracts, sold plus BOM-exploded demand of the stocked key. `on_hand_qty - demand_qty = quantity_available` on all 1,435 rows (checked against PlexProd before deploy).

### Changed
- `reorder_point` is `plex_reorder_point` (Part.Minimum_Inventory_Quantity). The `reorder_source` rule is no longer read; `ns_reorder_point` stays as a reference column. Tested on PlexProd: 62 parts had a NetSuite reorder point, 15 flip `at_reorder_point` (9 off, 6 on), so 877 of 1,435 parts are at reorder point instead of 880.
- Docs: `docs/reports/approaching_msl_report.md`, `reports-list/supply-chain.md`, OPEN_ITEMS D21.

## 2026-10-28 (dev) - Approaching MSL: part type, group and source columns (replaces Jennilyn's v2 view)

Jennilyn built `approaching_msl_report_v2` in PlexProd on 2026-10-27: the 10-27 view plus three filter columns. It predates the 10-28 fixes, and now counts stock on wrapper keys twice (e.g. 12277-01VOXNU-1 shows 3,996 available against 3,701 on hand) and leaves out the 440 zero-stock parts. The columns move into the main report so v2 can be retired.

### Added
- `approaching_msl_report`: `part_type`, `part_group_key`, `part_group` (name, e.g. Capsule, Label, Raw Ingredient) and `part_source_key`, taken from the part's stocked key. Wrapper keys are all Part_Type `WIP`, so this is the same rule as v2's "non-WIP key wins". Appended at the end; no existing column moves. Checked against PlexProd: still 1,435 rows and 880 at reorder point; the three v2 columns match v2 on all 995 parts the two share.
- Plex SQL Developer copy updated to match.

## 2026-10-28 (dev) - Inventory and purchasing reports: wrapper keys, received releases, one row per part (code review)

A review of every report that sums part quantities, after the Approaching MSL fix, found the same wrapper-key problem in two more views, plus two purchasing gaps. Checked against PlexProd before merging.

### Fixed
- `inventory_available_to_sell_report`: BOM (component) demand is now counted on the stocked key only. Flat_BOM lists both a wrapper key and its stocked key, and the stocked key's line already carries the wrapper's demand, so 387 wrapper rows showed as short and any sum by part number doubled. Stock held on wrapper keys (18 parts) is converted into the stocked key's availability: 12665-01VOXNU-1 goes from -113 to +401, 12277-01VOXNU-1 from -3,310 to -769. Rows: 3,192 to 2,824 (wrapper rows that only carried the duplicate demand). New columns `wrapper_on_hand_qty`, `is_unit_wrapper`; `on_hand_qty` is unchanged, so `approaching_msl_report` is unaffected. `inventory_out_of_stock_report` inherits the fix (still 18 rows today).
- `purchasing_open_orders_report`: releases already marked Received on an open PO are left out (9 releases, 35,602 units). New column `release_status`; a Partial release still counts in full, because Plex's Release view has no received quantity. Every join now SAFE_CASTs both sides.
- `mfg_job_schedule_inventory_availability_report`: really one row per part number. On order was joined by part number to one row per Part_Key, so every key repeated the full PO quantity. Wrapper keys are converted, and parts on order with no stock are listed (27 were missing). On order is read from the raw Purchasing tables by Part_Key, with the same open rule, so the view no longer depends on another pipeline's view. 2,024 to 2,032 rows.
- Plex SQL Developer copies of all three updated to match.

## 2026-10-28 (label-design) - Label fields filled in Plex after the push reach the board

**Not deployed yet** (push image: Cloud Build, then `./scripts/deploy.sh` for the latency view SQL).

### Added
- **`label_design_service/fill.py`: late label fields fill into pushed items.** Sales should enter a label part's attributes when the SO is made, so the designer knows what the label needs (Kelli Gooch), but they often reach Plex after the order is on Monday. Every push run now writes `Label Part #`, `Label Size`, `Printing Material` and `Allergen` into the EMPTY cells of items it created that are still in the view, on whichever board they sit, once per (item, field), never over a value already there. Each write, or a field found already set, is an `outcome = 'filled'` row in `label_design_push_log`. Status labels go through `labels.align()` first. Prod dry run: SO 435 and SO 388's three items get their Label Part #; SO 355 gets Label Size, Printing Material and Allergen. Tests: `tests/test_label_fill.py`.

### Changed
- `push.py`: the "nothing new" gate still runs the fill step when there are fields to fill; creation problems no longer skip it.
- `label_design_push_latency_view.sql` leaves out `filled` rows (not pushes).

## 2026-10-28 (label-design) - Label-only order lines get their own Label Part #; trigger app removed

**Not deployed yet** (SQL-only: `./scripts/deploy.sh` after merge, no Cloud Build).

### Changed
- **`label_design_view.sql`: a line that orders the label itself is its own label.** SO 435 (`73066-10KAYAN-0`) and SO 388 ordered label parts, not finished goods, so Label Part # and the label attributes were blank. The `labels` CTE now unions each label part (name starts `LABEL`, Part_Type not `Service`) as its own label at BOM level 0. Checked as a query: PlexProd 42 rows, 42 unique keys, 0 blank Label Part #; PlexTest 37/37/0. Bottle Material stays blank on these lines. The push never rewrites items, so the 4 already on Monday keep a blank Label Part #.

### Removed
- **`deploy/label_design_trigger/`**, the on-demand Apps Script app. It was never deployed; the push runs after every ETL and the 15-min probe brings an approval to the board in about 2 h. References removed from README, CONTRIBUTING, the cheat sheet, `label-design/README.md` and the Data Hub.

## 2026-10-28 (dev) - Approaching MSL: demand counted once, wrapper units converted, zero-stock parts listed

### Fixed
- `approaching_msl_view.sql` summed every Part_Key of a part number. The 2026-10-26 roll-up assumed "stock on one key, demand on the other"; that is wrong. The second key is a **wrapper** whose own BOM is one line pointing at the stocked key, with a conversion factor (1, 0.001 for a gram key, 0.000001 for a milligram key; 615 wrappers in PlexProd). Flat_BOM explodes demand through the wrapper, so the stocked key already holds the wrapper's demand converted (checked on all 383 stocked keys), and the sum counted it twice, in mixed units for gram keys. 352 parts had availability understated and 39 showed at their reorder point wrongly. Demand now comes from the stocked key only; stock, minimum, usage, jobs and orders on a wrapper are converted by its factor.
- Plex usage for gram wrappers was in grams against stock in kilos (riboflavin 11,045 a day vs NetSuite 2.6). Production recorded into a wrapper (1,607 rows) is now skipped and the wrapper's own consumption counted, converted, so each kilo counts once. Plex/NetSuite usage agreement: median ratio 2.1 to 1.1, parts off by 10x or more 38 to 16. This had to land before Plex usage takes over at `usage_min_days` (about 2026-11-16).
- The view was driven from `inventory_available_to_sell_report`, which lists only parts with stock or open demand, so a part with a reorder point and nothing in stock or on order was missing. It is now driven from `Part_v_Part`: 1,435 parts (was 997), the 438 added are all at their reorder point (217 Product Labels, 131 Stock Labeled Bottles, mostly bottles otherwise; scope question for Jennilyn, D21).
- `on_order_qty` counted a PO release already marked `Received` while its PO stayed open (9 releases on 7 parts). It now reads the raw `Purchasing_v_*` tables and skips those; a `Partial` release still counts in full (Plex holds no received quantity per release) and is flagged in `data_flag`.

### Added
- `approaching_msl_report` columns `unit` (the stocked key's) and `product_type`, at the end.
- `reports/plex_sql/approaching_msl_view.sql` follows the same roll-up, adds on order, and counts only active containers in on-hand statuses.

PlexProd dry run against the live view: the 615 single-key parts are unchanged except one on-order figure (the received release).

## 2026-10-27 (dev) - BigQuery loads get a deadline; slow 6 PM batch no longer cuts jobs off

### Fixed
- `write_to_bigquery()` called `load_table_from_dataframe()` and `job.result()` with no timeout (the client default is None), so one stuck upload held a job until Cloud Run killed it. In the 6 PM Mountain batch of 2026-10-27 a 461-row load that normally takes 3 s took 8m43s, and `plex-etl-sales-orders` hit its 1200 s limit on the scheduled run and the follow-up, with Plex answering normally. The BigQuery audit log shows each load job inserted only at the end of the wait, so the time went on the upload, not the load. Each upload request now has a (30 s connect, 120 s read) deadline (`BQ_UPLOAD_TIMEOUT_SECONDS`) and the load job a 300 s wait (`BQ_LOAD_JOB_TIMEOUT_SECONDS`); a miss goes to the existing one retry. Test: `tests/test_bq_write_deadline.py`.

### Changed
- Prod task timeouts raised for the jobs the 6 PM batch was cutting off: `plex-etl-sales-orders` 1200 to 1800 s, `purchasing-open-orders` 600 to 1200 s, `part-on-hand-inventory` 600 to 1200 s, `part-routing` 900 to 1200 s, `part-lot` 1800 to 2400 s. The 00:00 UTC run of sales-orders took 416, 715, 741, 926, 1117 and 1241 s on successive nights against about 250 s in every other slot: some nights Plex reads are slow (`Part_v_Flat_BOM` 390 s against 8 s on 10-27), other nights BigQuery uploads are. Test jobs unchanged. The dispatcher's `LOST_AFTER_MINUTES` (120) still exceeds every limit.

### Deploy
- Code change: needs an image build (Cloud Build) as well as `./scripts/deploy.sh` for the timeouts.

## 2026-10-27 (label-design) - Push moves to "Plex Import Test", keeps label colours aligned; repair and test push retired

**Deployed 2026-10-27:** image `38860dd` (Cloud Build), then `deploy/2026-10-27T2010Z` (4 changed, 4 destroyed). The prod push now runs against board 18437236736 with `MOVE_TO_BOARD_ID` and the email settings; the old "Plex Import" board (18432111755) is archived. The 43 values a move had changed are listed for the team to review at https://claude.ai/artifact/DfQdKpWZLJ8wFyxZPUy1W5.

### Added
- **`label_design_service/labels.py`: the push aligns status label colours before it creates anything.** For every status label a run writes, the push board's label gets the colour the same label has on Design & QA (`MOVE_TO_BOARD_ID`, new env var, default `18395121955`); a deactivated one is reactivated. A label Design & QA lacks is added to both boards with one colour neither uses. If Design & QA refuses (restricted column, e.g. Priority), the push board's label gets a colour Design & QA does not use, so a move leaves the field blank rather than showing another label; the run continues and exits non-zero. Monday is re-read afterwards to check. **Anything that could make a move show a different label (push board write refused, read failed, check failed, no free colour) stops the run before any item is created**; the next run retries. Items are now created with `create_labels_if_missing: false`, so Monday never invents a label with a random colour. Uses Monday API 2025-10 for these calls only (`Monday(..., version=)`). Tests: `tests/test_label_colours.py`, 16 cases (no Monday or BigQuery needed). Reviewed by a second agent; its findings (blocking on push-board failures, duplicate names, deactivated labels, no free colour, network errors) are fixed and tested.
- **The push emails its problems** (`email_utils.send_push_alert`, template `templates/label_push_alert.html`, subject `[Plex ETL] - Sales: Label Design push — <date>`, same recipients as the ETL). Before, a failed push showed only in Cloud Run logs. Sent when a label check stops the run (nothing created), Design & QA refuses a new label (field will arrive blank), items fail or end partial, the 60-row alarm trips, or the push crashes; and, as information, when it adds a label to Design & QA. The body says what happened, what to do per problem, the labels changed and the affected items with links. At most once a day per problem: each emailed problem is an `outcome = 'alert'` row in `label_design_push_log`; a problem already emailed today (Mountain) is not emailed again, and nothing is recorded when email is off. The prod push job gets the ETL's `SENDGRID_ENABLED`, `REPORT_FROM_EMAIL`, `REPORT_TO_EMAILS`, `SECRET_SENDGRID_KEY`. Tests: `tests/test_push_alert.py` (needs the image's libraries).
- `label_design_push_latency_view.sql` now leaves out `alert` rows as well as `repaired` ones.
- **Data Hub: a Label Design tab** (`scripts/hub/template.html`, text in `platform.json` → `label_design`, diagram `mermaid.label_design_flow`): how the queue works end to end, the colour rule and its evidence, every job/table/board/secret, the push's steps and emails, a runbook, traps and the L open items (L16 added to the hub's copy). Its **colour catalog** (`docs/hub/label_design_colours.json`, written by the new read-only `scripts/hub/label_colours.py`; `--check` exits 1 when a label Plex sends would move wrong) lists all 87 labels of the 6 pushed status columns on both boards: 82 same colour, 4 only on Design & QA, 1 only on Plex Import Test (`RUSH ⚠️️`, never sent). Tooling and docs; nothing deployed by it. Checked read-only against the live boards for all 32 status values ever pushed: nothing to change.

### Changed
- **Both Label Design push jobs now create items on "Plex Import Test" (`18437236736`)**; `MONDAY_BOARD_ID` in `terraform/main.tf` (prod live, test still paused). "Plex Import" (`18432111755`) is sunset. **A Monday board move carries a status value across by the label's colour, not its name** (proven 2026-10-27 with 10 test items moved into a structure-only duplicate of Design & QA: 12 of 48 status values lost or swapped; after recolouring Plex Import Test's 27 mismatched labels to Design & QA's colours, 1 of 48, a label Plex never sends). The old board's colours never matched: Bottle Material arrived blank, Priority `Medium` as `Normal` (all 31 moved items) and 8 Reason Codes as another code. Same group ("New from Plex"), same columns by title and type; a dry run against PlexProd mapped 22/22 columns and found 34 rows in the view, 0 new.
- **`push.py` dedupes against the push log for every board**, not just `MONDAY_BOARD_ID` (`pending_count`, `audited_lcrs`). Pointed at the new board, the old code would have re-created all 34 rows in the view (all already pushed to the old board), and 34 is under the 60-item alarm.

### Removed
- **`plex-etl-label-design-push-test` and `plex-label-design-push-sync-test`** (paused since the 2026-10-19 cutover; they pointed at the team's live board). Test a push with `DRY_RUN=1` instead. Removed from `_ALL_JOBS` too.
- **`plex-etl-label-design-repair`, `plex-label-design-repair-sync` and `label_design_service/repair.py`** (added 2026-10-22), and the job from `_ALL_JOBS` in `deploy/cloudbuild.yaml`. Its 35 `repaired` rows stay in `label_design_push_log`; `label_design_push_latency` still ignores them. The docs now state 15 pipelines, 31 Cloud Run jobs and 30 Cloud Scheduler jobs, matching Terraform (they had said 14 pipelines since part-lot was added). Hub rebuilt.
- **Monday (done by hand/API 2026-10-27, not code):** Plex Import Test's 27 mismatched status labels recoloured to Design & QA's; Design & QA gained `White BOPP - Matte Lamination` (Printing Material) and `Julianni Pacheco` (Sales Rep); the test board "Duplicate of Design & QA Test" and the test text columns `Bottle Material (Plex)` were deleted.

### Deploy order (matters)
1. **Cloud Build first** (image with the new `push.py`). With the old board still configured it changes nothing.
2. **Then `./scripts/deploy.sh`** (board and `MOVE_TO_BOARD_ID` env vars; destroys the repair job, the test push and their schedulers). Between the two, the new image runs against the old board with the default `MOVE_TO_BOARD_ID`: it keeps pushing there and aligns the old board's colours (a read-only plan shows PET, HDPE, all Priorities, 2 Inside Sales Reps, Reason Codes and Julianni Pacheco would be recoloured), so items moved from it in that window keep their values. In the other order, the live image (`etl:27bc4ea`, board-filtered dedupe) would re-push the 34 rows to the new board on the next ETL run that extracts.

## 2026-10-27 (dev) - Label Design honours the Plex outage breaker

### Fixed
- `plex-etl-label-design` (prod) is started by its own 15-minute Cloud Scheduler, not the dispatcher, so the outage breaker never held it: it failed to connect 18 times between 2026-10-22 and 2026-10-27 while the dispatcher was holding every other job, and each failure mailed. `main.py` gains `OUTAGE_BREAKER_TABLE`: when set and the run was not dispatched, it reads `PlexOps.etl_dispatch_log` with the dispatcher's own rule (2+ newest connect-evidence runs failed `ODBC connection failed`) and, while the breaker is open, ends as a silent `skipped` with `detail = "Held — Plex outage breaker open since ..."` instead of calling Plex. A failed read connects anyway. Set on the prod job only in Terraform; the test job and every dispatched run are unchanged. Code change: needs an image build (Cloud Build) as well as `./scripts/deploy.sh`.

## 2026-10-27 (dev) - Bottling open jobs with orders: upload its view SQL

### Fixed
- `terraform/main.tf` had no `google_storage_bucket_object` for `sql/bottling_job_open_with_orders_view.sql`, so the file never reached GCS while `work_orders.yaml` (prod and test, live since 2026-10-26 21:54 UTC) pointed at it. Every `plex-etl-work-orders` run since then ended PARTIAL with a 404 on that SQL, and the probe logged it `inconclusive`. Added the upload; a check of every `sql_file:` in `reports/*.yaml` and `reports/test/*.yaml` against Terraform found no other gap.

## 2026-10-27 (dev) - Weekly snapshots of the BigQuery-only tables

### Added
- Scheduled query `backup_snapshots_weekly` (Terraform `google_bigquery_data_transfer_config`, runs as the ETL service account, Mondays 06:00 UTC). It snapshots the 31 tables listed in `terraform/backup_snapshots.sql` into `voxdatalake.Backups` as `<Dataset>__<table>_<YYYYMMDD>`, expiring after 90 days; a snapshot that already exists for the day is skipped. Add a table to the list in that file to cover it. The SQL was run once by hand and works. `docs/OPERATIONS.md` "Backups" updated.

## 2026-10-27 (dev) - Backups: Terraform state versioned, BigQuery-only tables snapshotted

### Added
- Object versioning is ON for `gs://voxdatalake-terraform-state` (set once with `gcloud storage buckets update --versioning`; the bucket is not Terraform-managed, so a plan shows nothing). Before, a bad overwrite of the state file was recoverable only inside the 7-day soft-delete window.
- Dataset `voxdatalake.Backups` holds 31 table snapshots dated 20261027, each expiring after 90 days: the Label Design push log, safety incidents, both goals tables, MSL inputs and rules, turnaround standards, `job_run_log`, `PlexOps.etl_schedule` and `etl_dispatch_log`, all 18 `VoxScorecardsLive` tables and the three `PlexTest.plex_api_*` tables. They are one-time copies; nothing refreshes them yet. Restore steps: `docs/OPERATIONS.md` section "Backups".
## 2026-10-27 (dev) - Approaching MSL: NetSuite items that share a Plex part add up

### Changed
- `approaching_msl_view.sql`: when two NetSuite items map to one Plex part (7 parts, e.g. two Inositol codes), their usage now adds instead of one being dropped; the reorder point takes the larger and the as-of date the older. PlexProd dry run with the corrected 10-27 seed (75 mappings fixed): 990 parts, 585 on NetSuite usage (was 523), 331 with no usage (was 370).

## 2026-10-26 (dev) - Approaching MSL: one row per part number

### Fixed
- `approaching_msl_view.sql` returned 1,330 rows for 981 parts: Plex holds two Part_Keys per part number (stock and minimum on one, BOM demand and usage on the other), and each got its own row. A new `inv` CTE rolls them up (quantities add, reorder point takes the larger). PlexProd dry run: 987 rows, 987 distinct parts. Docs updated.

## 2026-10-26 (dev) - Approaching MSL: Terraform now uploads the view SQL

### Fixed
- `approaching_msl_view.sql` had no `google_storage_bucket_object` in `terraform/main.tf`, so deploy never put it in GCS and the first run of `plex-etl-sales-orders` logged `Could not load view SQL for approaching_msl_report` (404). Added the resource. Removed a duplicate `reports/plex_sql/approaching_msl_report.sql` (the hub reads `approaching_msl_view.sql`).

## 2026-10-26 (dev) - Approaching MSL: NetSuite fallback, MSL tabs in the Manual Data app

### Fixed
- Added `reports/plex_sql/approaching_msl_view.sql`, the Plex SQL Developer equivalent (Plex-side figures only; NetSuite inputs and demand are BigQuery-only).
- `reports/work_orders.yaml` and `reports/sql/bottling_job_open_with_orders_view.sql` each held one Windows-1252 dash (a byte that is not valid UTF-8) in a comment; both are UTF-8 now. Nothing in the views changes, but `build_hub.py` could not read them. Hub rebuilt with both new reports.

### Added
- **Manual Data app: `MSL inputs` and `MSL rules` tabs** (`deploy/manual_data_app/`): NetSuite average daily usage and reorder point per Plex part (`msl_item_inputs`), and four thresholds (`msl_rules`, shown as four prefilled inputs with one Save; only changed rules are recorded; defaults: `usage_min_days` 30, `reorder_source` ns, `disagree_pct` 25, `stale_days` 45). First dataset with a **CSV upload** (`saveBulk`, all-or-nothing, part numbers checked against Plex). Each tab shows a panel of what is flagged. **Not live until `Code.gs` and `Index.html` are pasted into Apps Script and a New version is deployed.**
- `approaching_msl_report` columns: `usage_source`, `plex_avg_daily_usage`, `ns_avg_daily_usage`, `plex_reorder_point`, `ns_reorder_point`, `ns_as_of`, `data_flag`.

### Changed
- `approaching_msl_report`: `avg_daily_usage` is Plex's figure once it rests on `usage_min_days`, otherwise NetSuite's; `reorder_point` follows `reorder_source`. **The view reads the two app tables and fails to create if either is missing**: create them empty first (DDL in `docs/reports/approaching_msl_report.md`). Validated on PlexProd with stand-in rows.

## 2026-10-26 (dev) - Approaching MSL report (Jennilyn)

### Added
- **`approaching_msl_report`** on `sales_orders.yaml` (prod and test), listed after `inventory_available_to_sell_report`: reorder point, on hand, available (negative when demand exceeds stock), derived average daily usage (production x BOM), days on hand / to reorder, on order, open jobs. View SQL only, no new extraction. Average usage rests on ~8 days of Plex production history (since 2026-10-18). Doc: `docs/reports/approaching_msl_report.md`.

## 2026-10-26 (dev) - Bottling open jobs with sales orders (Jennilyn's view, now in the repo)

### Added
- **`bottling_job_open_with_orders_report`** on `work_orders.yaml` (prod and test): open Bottling jobs with their sales order, direct via `Sales_v_Release_Job` or suggested via BOM. Jennilyn built it by hand in PlexProd because `Part_v_Job_Distribution` returns 0 rows. View SQL only, no new extraction. Reads `sales_orders_report`. Doc: `docs/reports/bottling_job_open_with_orders_report.md`. First pipeline run overwrites her hand-made view with the same SQL.

## 2026-10-26 (dev) - order_no on every sales order view (Jennilyn)

### Added
- **`order_no` (`Sales_v_PO.Order_No`) is now the first column, ahead of `document_so`, in 12 more views:** `sales_orders_open`, `sales_orders_pending_approval` (and, as a `SELECT *` alias, `sales_orders_pending_approval_by_rep`), `sales_orders_pending_accounting_approval`, `sales_orders_aging`, `sales_orders_over_10k`, `sales_orders_over_10k_bottles`, `sales_orders_rush_open`, `sales_order_allocation`, `sales_order_value_by_status`, `sales_mtd_by_status_change`, `pipeline_plex_value` and `sales_revenue_by_rep`. Together with `sales_orders_report` that is every view that carried `document_so`. View SQL only: no extraction change, no new raw table. `reports/sql/` and `reports/plex_sql/` both updated, every query dry-run validated against PlexProd, and each report's doc has a line on it.
- **Not changed:** `sales_mtd_summary` (it only counts `document_so`, one row per rep) and the shipping, goals and inventory views, which have no order-level rows. `sales_quotes_open` and `sales_returns_open` were not touched.

## 2026-10-26 (dev) - Sales Orders report: order_no moved before document_so

### Changed
- **`sales_orders_report`: `order_no` is now the first column, ahead of `document_so`.** Column order only; names and values are unchanged. `reports/sql/` and `reports/plex_sql/` both updated.

## 2026-10-26 (dev) - Sales Orders report gains Order_No

### Added
- **`sales_orders_report` now has an `order_no` column** (`Sales_v_PO.Order_No`), next to `document_so` (which is `PO_No`). The raw table already held it, so no extraction change; the view picks it up on the next full run. `reports/sql/` and `reports/plex_sql/` both updated. Siblings (`sales_orders_open_report` etc.) are unchanged.

## 2026-10-24 (dev) - A dropped Plex session is retried once, per table

### Fixed
- **`main.py`: an extraction that fails with SQLSTATE 08S01 reconnects to Plex and pulls that table again, once.** Plex kills a session that sits idle, and a run is idle on Plex for as long as each BigQuery write takes. From 2026-10-24 00:00 UTC BigQuery load jobs waited 3-6 minutes in `default-pipeline` (the shared load pool; no reservations exist) before starting. On the 6 PM Work Orders run one 997-row write took 7 min 54 s, Plex killed the session (`2251 session kill`), and the other 14 tables failed in the same millisecond (`2208 session aborted`), which read as "network errors". The run now logs `Plex dropped the session before <view>; reconnected and retried` and carries on. Any other error is handled as before.
- New `connection_lost()` and `tests/test_connection_lost.py`. Runs inside the ETL image: `docker run --rm -v "$PWD":/src -w /src --entrypoint python <image> tests/test_connection_lost.py`.
- **Not fixed:** the BigQuery load queue itself, which is on Google's side, and a slow queue still lengthens a run. This change stops it losing extractions. Ships via Cloud Build (`deploy/cloudbuild.yaml`), not `terraform apply`.

## 2026-10-23 (dev) - The Data Hub builds its own QuickBooks tab

### Changed
- **`scripts/hub/build_hub.py` now injects the QuickBooks tab into `index_live.html`.** The tab (fleet health, Kaya and ODF scorecards, project reference, and the QBO Pipeline Atlas as a new "Pipeline atlas" view) used to be added by a separate script in `quickbooks-to-biquery`, and publishing this repo's page without that second step deleted it from the artifact on 2026-10-22. The script moved here as `scripts/hub/qbo_tab.py`; the atlas is `docs/hub/qbo_atlas.html`. A live page that can't get the tab is now an error (`--no-qbo` skips it with a warning).
- Tooling and docs only; nothing deployed. See `docs/hub/README.md`.

## 2026-10-23 (dev) - Sales Orders and Work Orders get a 20-minute timeout

### Changed
- **`plex-etl-sales-orders` and `plex-etl-work-orders` (prod and test) time
  out at 1200s instead of 600s.** On 2026-10-22 both 6 PM Sales Orders runs
  were killed at the 600s limit before logging a result: the first because
  Plex took 4.5 min to return `Part_v_Part` (normally seconds), the follow-up
  because BigQuery queued its load jobs for up to 281 s each (normally about
  1 s). Sales Orders normally takes about 2 min; Work Orders peaked at 377 s,
  the closest of any job to its limit. Every other job's worst run is under a
  quarter of 600s, so they stay as they are. The dispatcher's lost-run window
  (120 min) is far above the new limit. Terraform only: `./scripts/deploy.sh`.

## 2026-10-22 (label-design) - Repair job refills columns a board move drops

### Added
- **`plex-etl-label-design-repair`** (prod Cloud Run job,
  `label_design_service/repair.py`) and **`plex-label-design-repair-sync`**
  (every 15 min, 5:00 AM - 6:45 PM Mountain, Mon-Fri). Moving an item from
  "Plex Import" to "Design & QA" blanked Bottle Material every time. Monday
  reuses the column matching saved on the first move between two boards. For
  each item the push created in the last 30 days (`REPAIR_DAYS`), the job
  asks Monday where it is now. The first time it finds it on Design & QA
  (`REPAIR_BOARD_ID`), it fills every pushed column that is blank there from
  the push log's values, never overwrites, and logs `outcome = 'repaired'`
  in `label_design_push_log`. Once per item, so a field the team clears later
  stays cleared. It never creates items and sends no email. Deleted and
  archived items (still returned by `items(ids)`) are skipped by `state`. A
  title that repeats on the board (Design & QA has two "Sales Rep" status
  columns) counts as filled if any copy has a value.
- `deploy/cloudbuild.yaml` `_ALL_JOBS` lists the new job.

### Changed
- **`label_design_push_latency` ignores `repaired` rows**: they refill an
  item already counted, and are not pushes.
- Job and scheduler counts are now 31 (README, OPERATIONS, CHEATSHEET,
  EMAIL_SCHEDULE). Docs: `docs/reports/label_design_report.md`,
  `docs/reports/label_design_push_latency.md`, `label-design/README.md`,
  `label-design/STATUS.md`, OPEN_ITEMS L15.

### Fixed
- **One-off:** Bottle Material filled by hand (API) on the 7 moved items that
  had it blank.

Ships via Cloud Build first (the image must contain `repair.py`), then
`./scripts/deploy.sh` creates the job and scheduler.

## 2026-10-22 (dev) - BigQuery loads retry once

### Fixed
- **A failed BigQuery load now retries once, 30 s later** (`write_to_bigquery`
  in `main.py`). The 1 PM prod Label Design run went PARTIAL on
  `raw_Sales_v_PO_Line`: `400 ... Failed to expand table ... matched no
  files`, a Google-side error where the staged upload goes missing. Sales
  Orders' 1 PM probe loaded the same table in the same minute (13:00:49 vs
  13:02:43), and Label Design runs on the hour 5 AM-5 PM, so this can recur
  at 1 PM on weekdays. No data was lost: Sales Orders' load landed (715 rows,
  same unfiltered pull). `WRITE_TRUNCATE` makes the retry safe. A real error
  (schema, permissions) fails twice and is reported as before, 30 s later.
  Code change: ships via Cloud Build.

## 2026-10-22 (label-design) - Label Design probes every 15 minutes and pushes straight after

### Changed
- **`plex-label-design-sync` fires every 15 minutes**, 5:00 AM - 5:45 PM
  Mountain, Mon-Fri (was hourly 5 AM - 5 PM). The change probe keeps a quiet
  check to seconds; only a new order, line, release or approval extracts.
- **A prod Label Design run that extracts starts the Monday push itself.**
  New `POST_RUN_JOB` env var (`main.py`, `start_post_run_job()`): after a
  success or partial run, the job calls Cloud Run's `:run` on
  `plex-etl-label-design-push` (no overrides, so `roles/run.invoker` is
  enough). A start that fails turns the run partial, so the probe
  fingerprint is not applied and the next probe re-runs and retries. Set
  only on the prod Label Design job; every other job leaves it unset.
- **`plex-label-design-push-sync` is a 6:05 PM sweep** (was hourly at :35),
  after the last run, so two pushes never overlap.
- Expected approval-to-board time drops from about 2 h to about 1 h (most of
  it is the ~50 min prod ODBC lag). Docs: `docs/reports/label_design_report.md`,
  `label_design_push_latency.md`, `EMAIL_SCHEDULE.md`, `OPERATIONS.md`,
  `CHEATSHEET.md`, `TECHNICAL_REFERENCE.md`, `label-design/STATUS.md`, README.
- Ships in two parts: Terraform (schedules, env vars) via `./scripts/deploy.sh`,
  and the `main.py` code via Cloud Build. **Cloud Build first:** with the old
  code the job ignores `POST_RUN_JOB`, and the board would update only at 6:05 PM.

## 2026-10-22 (scorecard) - Bottling bulk cases (9xxxx-BK) stay counted; Plex SQL equivalents

### Changed
- **Bulk cases are exempt from the Bottling 9-part rule** (Jennilyn, same
  day): a part matching `^9[0-9]{4}-BK` (all 95 "BULK CASE" parts in Plex,
  e.g. `93336-BKVOXNU-1`) has no 5-part job, so it still counts. Views:
  `production_monthly_by_workcenter_group_report` (and through it
  `production_vs_goal_report`), `packaging_daily_report`,
  `weekly_production_update_report`. SQL only.
- **Plex SQL Developer equivalents** (`reports/plex_sql/`) now apply the rule
  and the exemption: `production_monthly_by_workcenter_group_view`,
  `production_vs_goal_view`, `packaging_daily_report_view`,
  `weekly_production_update_view`.

### Verified
- PR #55's rule was live in prod after its deploy: October Bottling read
  126,601 with 14,210 left out, 155 of them the Omega 3 bulk case
  `93336-BKVOXNU-1` (no 5-part job). With the exemption, run against
  PlexProd before deploy: **126,756**. Only the Slim Complex FG
  `93323-10REDRO-0` (14,055, recorded 10-22) stays out, a true double credit
  of its 5 part `53323-10REDRO-0` (10-19 to 10-20). No other group moved.

## 2026-10-22 (scorecard) - Bottling 9-parts no longer count as production

### Changed
- **Bottling production on a part starting with 9 is left out of production
  totals** (Jennilyn: the job for the 5 part is what counts; the 9 version of
  the same part is double credit). Bottling only: Labeling's output is all
  9-parts and still counts. Matched on the production record's own
  `Part_Key`, good and scrap alike.
  - Views: `production_monthly_by_workcenter_group_report` (and through it
    `production_vs_goal_report`), `packaging_daily_report`,
    `weekly_production_update_report`. SQL only, no new extraction:
    `raw_Part_v_Part` is already in the dataset (sales_orders pipeline).
  - Prod on 2026-10-22: Bottling 112,120 → 111,965 (one part,
    `93336-BKVOXNU-1`, bulk case, 155 units). No other group moved.
## 2026-10-22 - Plex outages: breaker, canary, recovery; hard connect deadline

A Plex prod ODBC outage (21 Oct, 11 PM to 4:30 AM, `08S01`) failed every
scheduled run, mailed a failure per job plus a follow-up per job, and left
the 4 AM full run undone until the next day.

### Added
- **Outage breaker in the dispatcher.** Two consecutive finished runs that
  failed with `ODBC connection failed` (and no run that reached Plex since)
  open it. While open, scheduled slots are logged `held-outage` and not
  started, follow-ups stop, and one **canary** probe runs every 10 minutes
  (`reason = 'canary'`; sales-quotes, quality-supplier-returns or
  part-obsolescence, the fastest prod probes). The **first canary's failure
  is the outage's one email**; later canaries are silent. The first run that
  reaches Plex closes it.
- **Recovery after an outage.** Each job with a held slot in the last 24 h
  gets ONE run (`reason = 'recovery'`), full if any held slot was full, four
  per tick, as one batch (`recovery-<id>`) with first/last roles and a
  digest. A recovery run is the job's one try; a later run of the same job
  (full covers anything, a probe covers a probe) makes it unnecessary, and
  the same rule now replaces a follow-up that a later run already covered.
- **Hard connect deadline.** The DataDirect driver ignores pyodbc's
  `timeout`, so a dead host could hang a job until Cloud Run killed it. Each
  connect now runs on a thread with a 60 s wall-clock deadline, three
  attempts with 20 s / 40 s backoff (`CONNECT_DEADLINE_SECONDS`,
  `CONNECT_ATTEMPTS`, `CONNECT_BACKOFF_SECONDS`). A refused login (`28xxx`)
  is not retried.
- **Digest health checks.** The batch digest now lists: jobs with no clean
  run in 12 h (30 h in test), jobs whose last run was on a different build
  than the digest's, and dispatcher outcomes in the last 24 h that need a
  look (`succeeded-unrecorded`, `lost`, `dispatch-failed`, `held-outage`).
  An all-OK batch with warnings is labelled so.
- **`job_run_log.build`:** the image's git SHA (`GIT_SHA` build arg, set by
  Cloud Build). Images built before this log `unknown`.

### Changed
- **New jobs start on the live image.** Terraform's `local.etl_image` reads
  the image `plex-etl-sales-orders` runs now (`var.image_reference_job`)
  instead of the hand-kept `var.image_url`, which was stale again
  (`etl:6c33c51`). Existing jobs still ignore the field; a plan shows no job
  change. `var.image_url` remains the fallback when `image_reference_job = ""`.

Ships in three parts: Cloud Build for the image, `gcloud functions deploy
etl-dispatcher` (command in `terraform/main.tf`) for the breaker, and
`./scripts/deploy.sh` for the Terraform image local. Any order works: an old
image fails outages with the same prefix the breaker reads, and an old
dispatcher ignores the new columns.

## 2026-10-21 - Batch emails: first job, then one digest

### Changed
- **Batches now mail only at their ends.** The prod dispatcher's four daily
  batches (1 PM, 6 PM, 11 PM probe; 4 AM full) and the nightly test cascade
  used to send one email per job: up to 56 a day in prod. Now the first job of
  a batch sends its own report, the jobs in between stay silent, and the last
  job sends one digest of every job's result (`templates/digest.html`, subject
  `[Plex ETL] - Digest — <date>`). **A failed or partial job still emails its
  own report**, wherever it sits. Follow-up probes, test retries and Label
  Design keep their own rules.
- **Roles:** the dispatcher sends `EMAIL_ROLE`, `BATCH_ID` and `BATCH_KIND`
  on every start (`batch_for`: same mode and hour = one batch, ordered by
  `run_time`). The 14 test jobs carry a fixed `EMAIL_ROLE` in Terraform
  (`first` on sales-orders-test, `last` on part-lot-test).

### Added
- **`job_run_log` audit columns:** `report_name`, `batch_id`, `batch_kind`,
  `email_role`, `started_at`, `duration_seconds`, `rows_fetched`,
  `rows_written`, `tables_total`, `tables_failed`, `tables_changed`, `detail`,
  `execution_name`. Added as NULLABLE by the job itself on its first run; the
  digest reads them. Docs: `docs/OPERATIONS.md` § "Batch emails".

Ships in three parts, in any order (an older image ignores the new env, and a
job with no role mails as before): Cloud Build for the image, the
`gcloud functions deploy etl-dispatcher` command in `terraform/main.tf`, and
`./scripts/deploy.sh` for the test jobs' env.

## 2026-10-21 - Part Lot inheritance: lot format reads as its name

### Fixed
- **`part_lot_inheritance_report.lot_format` showed raw XML**
  (`<ArrayOfLotFormatToken ...>`). `Part_v_Lot_Format.Lot_Format` holds the
  format's token definition; the readable format (`AABYYMMDD`, `PreWeigh`) is
  `Lot_Format_Description`, which the view and its Plex SQL equivalent now
  use. Found by a column profile of the first prod load (PlexProd: 151,070
  spec rows, 15,788 parts). The same profile confirmed that `target_value`,
  `test_method_reference`, `test_method_required` and `note` are constant
  because Plex stores them that way, not because of a mapping error.

## 2026-10-21 - Part Lot specs view: cast Reference before TRIM

### Fixed
- **`part_lot_attribute_specs_report` failed to create on its first test run**
  (`No matching signature for function TRIM ... INT64`).
  `Part_v_Part_Lot_Attribute_Test_Method.Reference` lands as INT64, so it is
  now cast to STRING first. Dry run and counts checked on PlexTest: 150,027
  rows, 7,431 parts. The inheritance view was created on that run: 15,694
  rows, not the ~7.4k estimated (nearly every part is Active). Docs updated.
  Ships with `./scripts/deploy.sh`; no image change.

## 2026-10-21 - Part Lot Attributes and lot inheritance

### Added
- **New pipeline `part_lot`** (`plex-etl-part-lot`, test `plex-etl-part-lot-test`),
  asked for by Jennilyn on 2026-10-21. 22 Plex views; the six large ones (part
  lot attributes, their list, numeric, text, test-method and COA tables, and
  attribute inheritance) are pulled in 25k keyset pages. Probe mode `auto`.
  Two views:
  - `part_lot_attribute_specs_report`: the Part Lot Attributes screen for
    every active part, one row per part x active attribute. The attribute name
    comes through the template (`Lot_Attribute_Template.Attribute_Key` ->
    `Common_v_Attribute.Attribute_Code`). Checked against the screen for
    12149-01VOXNU-1 Rev 00 (34 attributes).
  - `part_lot_inheritance_report`: the Lot Management box, one row per active
    part: lot required, lot format, and the Lot No / Best By / attribute
    inheritance sources, with a `lot_no_matches_best_by` check.
- Terraform: both jobs, the four GCS objects and the test scheduler (11:20 PM).
  Prod runs need four `PlexOps.etl_schedule` rows after deploy (SQL in
  `docs/reports/part_lot_inheritance_report.md`). `_ALL_JOBS` in
  `deploy/cloudbuild.yaml` lists both jobs.
- Worktree `ptbq-part-lot` on `dev-part-lot`: a row in `CLAUDE.md` and the
  project's paths in `.githooks/hooks.py`.
- Plex SQL Developer equivalents of both views in `reports/plex_sql/`.

## 2026-10-21 - Probe coverage audit

### Changed
- **Probe columns hardened on six pipelines, after a runtime and static audit
  of every probe** (both prod and test YAMLs). The runtime audit found no
  wrong skip in prod: 65 of 65 dispatch slots ran, every skip was followed by
  an identical snapshot, and every 4 AM run was full. The static audit found
  edits the probe could not see; these now move the fingerprint:
  - `sales_orders`: shipper line quantity/price, container `Loaded_Date`,
    allocation quantities and `Add_Date`, customer price `Price_Updated_Date`.
  - `work_orders`: job distribution and production quantities; checksheets
    now probe `Checksheet_No`, `Inspection_Date` (count only before).
  - `inventory_activity`: cell production and depletion quantities.
  - `quality_nonconformance`: problem `Closed_Date`, `Entered_Date`.
  - `purchasing_pending_requisitions`: quantity, unit price, `Requested_Date`.
  Every column was checked against `catalog/full_schema_catalog.csv`; every
  summed column is a float. Ships with `./scripts/deploy.sh`; no image change.
  The first run after the deploy runs in full (the YAML is in the fingerprint).

## 2026-10-20 - Label Design probe watches order approval

### Fixed
- **The Label Design change probe now covers the view's whole filter**
  (OPEN_ITEMS L14). Two queries were added to `probe:` in both
  `label_design.yaml` files. One binds the `Pending Fulfillment` status key.
  The other fingerprints the orders that hold a Label Design release, are
  Pending Fulfillment and are dated on or after 2026-10-18. Before, an order
  approved while its release status stayed put was invisible: order 373 waited
  4 h for an unrelated change. A renamed status still fails open (full run).
  Test: `test_label_design_probe_watches_order_status`. Ships with
  `./scripts/deploy.sh`; no image change.
- `docs/reports/label_design_report.md`: the "10:20 on the board by 10:35"
  claim ignored the ~50 min ODBC lag; it now says about 2 hours.

## 2026-10-20 - Label Design Push Latency: Plex times read as Mountain

### Fixed
- **`label_design_push_latency_view.sql` read Plex times as UTC-7, one hour
  off.** `SELECT GETDATE()` in Plex SQL Developer shows Plex runs on Mountain
  time; the hour seen in the probe log is prod ODBC lagging Plex by about
  50 minutes. The view now uses `America/Denver`. Every Plex time moves one
  hour earlier, so "our side" grows by an hour (373: 5.3 h; 355, 363 and 340:
  about 1.5 h). Ships with `./scripts/deploy.sh`.

## 2026-10-20 - Label Design Push Latency view

### Added
- **`label_design_push_latency`** (new `bq_view` in both Label Design configs,
  `reports/sql/label_design_push_latency_view.sql`, Terraform object
  `label_design_push_latency_view_sql`). One row per item the push service
  created, joined back to Plex: when the line was entered, when the order was
  last edited (the stand-in for approval; Plex keeps no status history) and
  when the item reached the board, split into a sales side and our side. Reads
  `label_design_push_log`, so the Monday board needs no new column. Plex times
  are pinned to a UTC-7 clock (OPEN_ITEMS L14). Doc:
  `docs/reports/label_design_push_latency.md`. Ships with
  `./scripts/deploy.sh`; the view is created on the next Label Design run.

### Found
- The Label Design probe watches release status only, so order 373's approval
  waited 4.3 h for an unrelated change before the push picked it up. Fix
  proposed in OPEN_ITEMS L14, not built. The 2026-10-20 15:02/15:04 MT run
  failures were Plex ODBC connection resets at login (`08S01`), transient.

## 2026-10-20 - Label Design 14-day window removed; Plex API push archived; probe, dispatcher and paging hardening

Fixes from a review of every commit from 2026-10-16 to 2026-10-20. Nothing
below is deployed yet. The SQL and YAML ship with `./scripts/deploy.sh`. The
`main.py` changes need a new ETL image (Cloud Build). The dispatcher is
redeployed with the `gcloud functions deploy etl-dispatcher` command in
`terraform/main.tf`.

### Changed
- **`label_design_view.sql`: the 14-day rolling window on the order date is
  removed.** An order that reached Pending Fulfillment more than 14 days after
  its order date was dropped for good. Prod has Quote and Pending Sales Approval
  orders 25+ days old. The 2026-10-18 go-live floor stays, permanently. Dedupe
  (board LCRs plus `label_design_push_log`) still stops a repeat push. On
  2026-10-20 the board was empty because none of the 14 orders dated since the
  floor was Pending Fulfillment yet. Docs: `docs/reports/label_design_report.md`,
  `label-design/STATUS.md`.

### Fixed
- **The probe no longer skips the retry after a failed run on unchanged data**
  (`main.py`, `last_run_unclean`). A full run that failed or ended partial while
  Plex was quiet left the fingerprint unchanged, so the next probe skipped and
  the failure stood until the 4 AM full run. A run whose latest non-skipped
  `job_run_log` row is `failed` or `partial` now may not skip.
  **Side effect:** a failure that persists (Plex down, a broken view) now makes
  every probe a full run, each with its failure email, until it is fixed:
  three a day for prod pipelines, hourly for Label Design.
  The probe reads and writes under one job identity (`run_identity()`).
- **ETL dispatcher: one failed BigQuery write no longer ends the tick**
  (`deploy/etl_dispatcher/main.py`). The reconcile UPDATE, the dispatch-log
  INSERT and the dispatch-failed UPDATE are each caught and reported in the
  tick's `errors`. A failed INSERT starts nothing, because a run with no row
  would be started again, and the slot is retried on the next tick. The
  tick summary lists a job only once its row is written, and marks a refused
  start `dispatch-failed`.
- **Paged pulls** (`query_plex_paged`, used by `part_routing`):
  - **A count mismatch is pulled once more, then keeps the previous table.**
    If the second pull does not add up either, the table is not written and
    the run ends partial. Before, it was only a warning, and a pull that
    could hold a key twice or miss one was written.
  - **`page_key` is matched case-insensitively.**
  - **The key's integer type is checked on every page,** before the value goes
    into SQL.
- **The `sum:` overflow guard covers every identifier-like column**
  (`…_Key`, `…_No`, `…_Id`, `…_Number`, a bare `Key`), not only `_key`/`_no`.
- **`reports/part_routing.yaml`:** the approved-container comment said 24,937
  rows ("under one page"). There are 48,398. Comment only, though it changes
  the config fingerprint, so the next run is a full one.

### Deprecated
- **The Plex REST API → Monday push is ARCHIVED** (`deploy/plex_api_function/push.py`,
  view `plex_api_label_design_report`). It was merged in PR #42 and never
  deployed. It lacks the order-status and go-live filters, would create
  duplicate items, and would write to the team's live board under a second
  dedupe key. The list is in `deploy/plex_api_function/ARCHIVED.md`. The
  extractor `plex-api-extract-test` is unaffected. OPEN_ITEMS L13.

### Docs
- **Live vs paused, aligned:**
  - Prod ETL runs from the dispatcher (`PlexOps.etl_schedule`), not per-job
    schedulers. The exception is Label Design, which keeps its hourly `plex-label-design-sync`.
    Test keeps `-sync-test` and `-test-retry`. Files: `OPERATIONS`, `API_REFERENCE`, `DEPLOYMENT_GUIDE`,
    `QUICKSTART`, `CHEATSHEET`, `EMAIL_SCHEDULE`, `TEARDOWN`, `TECHNICAL_REFERENCE`,
    `FRONTEND_GUIDE`, `TROUBLESHOOTING`.
  - Label Design: the prod push is live, the test push is paused.
  - The Plex API push is archived.
  - The three part-routing reports are live in prod
    (`docs/reports/part_*`, `reports-list/production.md`).
- `part_shelf_life_report.md`: `shelf_life_missing` is also true on a record
  with a blank value; `shelf_life_type` tells the two apart.
- `docs/TECHNICAL_REFERENCE.md`: the retry rule and the paging changes.
- `scripts/backup_to_bucket.ps1` now also backs up:
  - the two Plex API secrets;
  - `ptbq-label-design/.env` and `ptbq-sandbox/.env.clickup`;
  - a copy of the remote Terraform state.
- Job and pipeline counts corrected everywhere: 14 pipelines, 30 Cloud Run
  jobs (prod + test each, plus the two Label Design push jobs).
- OPEN_ITEMS: D12 is new (deploy, alerting, dispatch cap). L3 and L13 are
  rewritten.

## 2026-10-20 - Plex Data Hub and Plex SQL Developer equivalents

Nothing here deploys. Terraform uploads `reports/` files one by one, so the
new `reports/plex_sql/` folder never reaches GCS.

### Added

- **`reports/plex_sql/`** holds one Plex SQL Developer query per BigQuery report
  view, with the same file name as its `reports/sql/` source. Each one is T-SQL
  over the Plex ODBC views, aliases every table as Plex requires, and inlines any
  report view it reads so it runs standalone. A parsed header gives
  `plex_equivalent_of`, `confidence` (high/medium/low), `plex_views` and `notes`.
  These were translated from the BigQuery SQL and **have not been run in Plex SQL
  Developer yet.** Goal inputs (`scorecard_goals*`) have no Plex source, so those
  queries return NULL goals from a placeholder.
  All 71 report views are covered (`scorecard_goals_resolved` is shared by two
  pipelines): 56 high confidence, 10 medium, 5 low. Verifying them in Plex is
  D13 in `docs/OPEN_ITEMS.md`.
- **`scripts/hub/build_hub.py`** generates `docs/hub/index.html` from the YAML
  configs, both SQL folders, `docs/reports/`, `catalog/full_schema_catalog.csv`
  and `docs/hub/platform.json`. Re-run it after any report change. The page has
  report, raw-table and pipeline cards, each opening a modal with lineage, Plex SQL,
  BigQuery SQL, columns and docs, plus schedules, probe and dispatcher diagrams,
  jobs, datasets, deploy guards, recent changes and open items. Published at
  https://claude.ai/artifact/UYTn9LfVwgZe9MLgBAVeAt; see `docs/hub/README.md`.
- **`docs/hub/platform.json`**: jobs, schedules, probe logic, functions, ops
  tables and Mermaid diagrams, compiled by hand from the docs and Terraform. It
  does not update itself.
- **Scorecard tab in the hub.** The hub absorbs the Vox Migration Board and the
  Scorecard Field Manual: 34 tile cards, each opening a modal with today's source,
  the replacing view (linked to its report, raw tables and SQL) and the Field
  Manual's teardown, plus open decisions, manual forms, traps, risks and both
  glossaries. Report modals list the tiles that read them. The board's content is
  imported from `scripts/board/board_data.py` (unchanged, still owned by the
  scorecard project); the Field Manual has no generator, so it is snapshotted to
  `docs/hub/field_manual.json`. Both original artifacts stay published.
- **Scorecard view tab in the hub.** A replica of the Looker Studio board (31 Jul
  2026 values, not live) where each of the 32 figures opens the Lineage
  Navigator's chart-level audit and then the board tile that replaces it, with its
  Plex and BigQuery SQL. Figures the audit flagged, and figures with no built Plex
  view behind them, are marked. The audit is read from
  `score-card-reference/vox_scorecard_navigator.html` (unchanged).
- **Expected/Current toggle on the Scorecard view.** Expected is the Looker value
  on 31 Jul 2026. Current recomputes each figure from our report views in Prod or
  Test. `scripts/hub/figure_queries.py` holds one BigQuery query per figure, and a
  figure with no Plex source shows "n/a" along with the reason. The figure modal
  puts the expected and current values side by side and shows the query.
- **Live data in the hub's modals.** `scripts/hub/snapshot_data.py` (read-only)
  saves `docs/hub/data_snapshot.json` with the following:
  - every report view's row count, columns and first 25 rows, in PlexProd and
    PlexTest;
  - every raw table's row count and last change;
  - the newest rows of `etl_dispatch_log`, `job_run_log` and `probe_log`.

  Report, tile and raw-table modals get a Data tab. Pipeline modals list Prod and
  Test row counts and recent runs. The Schedules tab gains a "Recent runs" table.
  It is a snapshot with a timestamp, not live data: re-run the script, then the
  build. **The snapshot holds real PlexProd rows, so it never goes into git.**
  `data_snapshot.json` is gitignored. The build writes the committed
  `index.html` without data and a gitignored `index_live.html` with it, and the
  artifact is published from `index_live.html`.
- **Prod vs Test, made explicit in the hub.** There is a side-by-side table (who
  starts the jobs, when, RUN_MODE, probe, failures, run record), a Mermaid
  diagram of both run paths, a "How it runs" column on the test schedulers, and
  architecture drawn as two lanes. The rule it documents: prod uses the probe to
  skip unchanged runs. Test computes and logs the probe on its nightly run
  (RUN_MODE `scheduled`), but `probe_may_skip` never lets it skip. Label Design's
  explicit probe is the one exception, in both environments.

## 2026-10-20 - Probe rollout live in prod; first rounds and production reports checked

### Verified, the first three prod rounds (`PlexOps.etl_dispatch_log`)

| Round (Mountain) | Mode | Jobs | Ran in full | Skipped (probe: no change) | Problems | Follow-ups |
|---|---|---|---|---|---|---|
| Oct 19, 6 PM | probe | 13 | 12 | 1 | 0 | 0 |
| Oct 19, 11 PM | probe | 13 | 4 | 9 | 0 | 0 |
| Oct 20, 4 AM | full | 13 | 13 | n/a | 0 | 0 |

- **First round.** Stage B was enabled at 18:20, so the 6 PM slots already due
  started together at 18:25. Only part_routing skipped: it was the one job
  with a stored fingerprint.
- **By 11 PM, 9 of 13 pipelines skipped.** The busiest (sales orders, work
  orders, purchasing open orders, plus one other) ran in full.
- **The 4 AM full round refreshed all 13.**
- **No failures, follow-ups or stuck runs, and no dispatcher errors in 24
  hours.** The tick summary now reaches Cloud Logging as `jsonPayload`.
- **Monitoring interruption.** Session-side monitoring was blind from midnight
  to ~08:30, because gcloud reauthentication is required by org policy. The
  dispatcher was unaffected; it runs as the ETL service account.

### Verified, the production reports now that prod has production (Oct 19)
- **`encap_daily_report`, `packaging_daily_report` and
  `labeling_daily_report` reconcile exactly with `raw_Part_v_Production`:**
  - Encapsulating: 29 records, 1,888,086 good + 854,684 scrap = 2,742,770.
  - Bottling: 71 records, 9,000.
  - Labeling: 14 records, 1,471.
- **The work-centre groups match,** and every group finds its goal in
  `production_vs_goal_report` (no `goal_without_production` /
  `production_without_goal` flags).
- **Two data findings for the production team** (OPEN_ITEMS S16):
  - **Encapsulation 2:** all 11 records from 03:34 to 08:19 on Oct 19 are
    flagged `Rejected` in Plex (normal ~92-100k runs). That's 854,684 counted
    as scrap, putting Encapsulating's October scrap rate at 31%. The report
    rule (`Rejected != 0` = scrap) is correct; the data needs confirming.
  - **No production recorded after 08:24 Oct 19.** The 4 AM full run found
    nothing newer.

### Report 3 in prod
- **`PlexProd.part_shelf_life_report`:** 35,382 rows; 28 parts have no shelf
  life, the same as test.

## 2026-10-19 (dev) - Change probe phase 2, stage B: prod runs move to the dispatcher

### Verified first: stage A end to end, on test jobs (17:26-17:41 MT)
- **Scheduled slots:** two temporary schedule rows (`part-routing-test` probe,
  `sales-quotes-test` full, both at 17:26) were each dispatched **once**, at
  the 17:30 tick. Each job received `RUN_MODE` / `DISPATCH_ID` and wrote its
  own outcome (`success`) to `PlexOps.etl_dispatch_log`.
- **Failure handling:** a simulated failure got **exactly one** follow-up
  probe at the first tick past 15 minutes (17:35). It correctly logged
  `skipped`, since nothing had changed since the full run. The 17:40 tick sent
  no second one.
- `part_routing_test` built `part_shelf_life_report` on that run: 35,370 rows,
  28 parts without shelf life.

### Changed
- **The 13 prod nightly schedulers and 12 prod `-retry` schedulers are
  removed** (25 resources). Prod runs only when the dispatcher starts it from
  `PlexOps.etl_schedule`: 1 / 6 / 11 PM probe, 4 AM full, 4-minute stagger.
  Test jobs keep their nightly scheduler and retry.
- **Prod jobs: `max_retries = 0`** (12 jobs; part_routing already was). A
  failure gets the dispatcher's one follow-up probe instead.
- **`deploy/etl_dispatcher/enable_prod_schedule.sql`** enables the prod rows
  and deletes the E2E test rows. Run it right after the apply.
- **Dispatcher logging.** The tick summary is printed as one JSON line, with
  severity ERROR when it has errors. The Functions Framework had swallowed the
  INFO log line on the first deploy. Redeploy the function.
- **`outputs.tf`:** the prod scheduler output now points at the dispatcher.
- **Docs:**
  - CLAUDE.md, OPERATIONS (the ETL schedule is live; the 9:45 PM retry
    section is now test-only) and TECHNICAL_REFERENCE (retry mechanism is
    test-only).
  - EMAIL_SCHEDULE (prod 4 runs a day, up to 52 emails threaded per pipeline;
    test 13).
  - PROBE_BUILD_PLAN status and REPORT_CATALOG.
  - **40 report docs' `Runs:` lines** now read "prod 1 PM / 6 PM / 11 PM
    probe + 4 AM full, test nightly". Label Design is unchanged.

## 2026-10-19 (dev) - Change probe phase 2, stage A: schedule table + ETL dispatcher

Design and decisions: `docs/PROBE_BUILD_PLAN.md` § "The dispatcher". **Stage A
changes no prod run:** the prod schedule rows are seeded disabled, and the
nightly prod schedulers stay until stage B.

### Added
- **`PlexOps` dataset** (Terraform):
  - **`etl_schedule`:** a job's run times (America/Denver), `probe`/`full`,
    and `enabled`. Edited with SQL.
  - **`etl_dispatch_log`:** one row per start and its outcome.
- **`etl-dispatcher`, a Gen 2 Cloud Function** (`deploy/etl_dispatcher/`,
  deployed with gcloud), called every 5 min by the new `plex-etl-dispatcher`
  scheduler. Each tick:
  - **Reconciles** open runs from their Cloud Run execution status, so a crash
    is never mistaken for a running job.
  - **Dispatches** due slots, idempotent on (job, slot); a slot is due if it
    came within the last 30 minutes, and it still runs across midnight; a
    busy job's slot is logged `skipped-busy`.
  - **Follows up** a failed, partial or lost run with ONE probe 15 minutes
    later, and never chains follow-ups.
  - Runs are started with `RUN_MODE`, `DISPATCH_ID` and `DISPATCH_LOG_TABLE`
    as env overrides. `?dry_run=1` shows a tick without acting.
- **`deploy/etl_dispatcher/seed_schedule.sql`:** 13 prod jobs × (1 PM, 6 PM,
  11 PM probe; 4 AM full), staggered 4 min (13:00 … 13:48), seeded disabled.
  It refuses to run on a non-empty table.
- **`tests/test_dispatcher.py`:** 12 tests (DST-safe slots, the window,
  idempotency, busy jobs, invalid rows, the single follow-up, execution-status
  reconcile, the seed's stagger staying inside each hour).
- **`plexEtlRunWithOverrides` custom role:** gains `run.executions.get`, so
  the dispatcher can read a run's status. Read-only.
- **The Cloud Functions API** is now in Terraform's required services.

### Changed
- **`main.py`:** `DISPATCH_LOG_TABLE` accepts `dataset.table`, so a run writes
  its outcome to `PlexOps.etl_dispatch_log` whatever its own dataset. A bare
  name still means the job's dataset. One test added; `tests/test_probe.py`
  now has 24.
- **CLAUDE.md:** a section saying prod run times now live in
  `PlexOps.etl_schedule`.
- **OPERATIONS:** a new "ETL schedule (prod)" section (change a time, pause a
  job, read the log, outcome meanings, dry run).

## 2026-10-19 (dev) - Vox Nutrition Item List with Shelf Life Details: third view on part_routing

### Added
- **`part_shelf_life_report`** rebuilds the Plex SQL Development Environment
  report *Vox Nutrition Item List with Shelf Life Details* (2025-04-02). It
  answers whether shelf life is configured on every item.
  - **Pipeline:** the third view on `part_routing`. `Part_v_Part` is already
    pulled there, so it adds two extractions:
    - `Part_v_Part_Shelf_Life`: 35,342 rows, paged by `Part_Shelf_Life_Key`;
      its probe SUMs the shelf-life values.
    - `Part_v_Shelf_Life_Type`: 4 rows.
  - **Matches Plex:** the same LEFT JOINs and columns. The query's
    commented-out "missing shelf life" filter is exposed as
    `shelf_life_missing`.
  - **On PlexTest:** 35,370 rows over all 15,701 parts (Best By 15,667, Use By
    9,839, Sell By 9,836). **28 parts have no shelf life configured.**
- **Terraform:** one GCS object (the SQL).
- **Docs:** new `docs/reports/part_shelf_life_report.md`; REPORT_CATALOG (73),
  EMAIL_SCHEDULE (71 views), `reports-list/production.md`, OPEN_ITEMS D10.

## 2026-10-19 (scorecard) - Open orders exclude quotes; audit decisions recorded

### Changed
- **`sales_orders_open_report` excludes quote-stage orders** (Jennilyn: "quote-stage
  orders don't account for open orders"). It now also drops any PO whose status
  Plex flags `Is_Quote = 1`, which is "Quote" (2653) in prod and test. That's
  Plex's own flag, not a hard-coded key.
  - Prod: 600 → 464 lines (the 136 quote lines, 78 POs).
  - Test: 592 → 459 lines.
  - This closes audit fast follow FF1. It reverses the earlier "keep them"
    answer, which had been recorded on the same day.

### Docs
- **Brought the audit decisions to `main`.** That commit landed on the
  `scorecard-prod-views` branch just after PR #37 was merged.
  - `docs/PROD_VIEWS_AUDIT_2026-10-19.md` records the decisions.
  - OPEN_ITEMS **S15** holds the remaining fast follows: FF2, sunset the
    `v2_*` views; FF3, customer prices not loaded in Plex prod. It's numbered
    S15 because S14 was taken by the goal-seed item.
- **OPEN_ITEMS S2** merges both sessions' goals notes into one process: the
  app is the only writer of prod goals. Retract the 2 Oct test safety incident
  before switching, then set `BQ_DATASET=PlexProd` and run `pushAll()`.

## 2026-10-19 (scorecard) - Goals reseeded from the originals; the app's import is "newest edit wins"

### Fixed
- **The scorecard's rep goals had fallen behind Jennilyn's.** She edits
  `VoxScorecardsLive.sales_goals` directly with SQL (12 Oct: October Tyler Hall
  $1,325,000, Kami Butcher $1,800,000). The app imported that table once, on
  24 Sep, and its old import skipped every key it already had, so the stale
  $1.8M / $2.0M stayed, as did a December Tyler Hall "Test" edit ($1.8M against
  $1.6M) in PlexTest.

### Changed
- **`scorecard_goals` reseeded in PlexTest and PlexProd (data, not code):**
  56 rep goals from `VoxScorecardsLive.sales_goals`, 12 company-wide sales goals
  from the live Looker view `vw_sales_mtd_vs_goal`, and the existing labelled
  revenue/production placeholders, 116 rows. Old contents kept in
  `scorecard_goals_backup_20261019`. PlexProd's app table is empty, so its
  resolver serves the corrected goals now. PlexTest corrects once the app runs.
- **`importLegacyGoals()` now applies the resolver's rule, newest edit wins.**
  A seed row is appended when the app has no row for the key, or when its
  newest row is older and differs; the row keeps the seed's `updated_at`, so a
  later edit in the app still wins and re-runs are harmless. Tested against a
  mock sheet: stale, missing, identical, newer-in-app and re-run cases.
- **`pushAll()` runs the seed first** (`seedGoals_()`), once per new seed per
  `BQ_DATASET`, so a reseed lands within the hour and the first push after
  switching to PlexProd seeds there.

**Ships by hand:** paste `deploy/manual_data_app/Code.gs` and `Push.gs` into the
Apps Script project, then Deploy → Manage deployments → New version. Nothing
in Terraform or the ETL changes.

## 2026-10-19 (scorecard) - Prod views audit: sales order values and inventory snapshot fixed

All 80 PlexProd views were audited on go-live day, by five read-only agents
plus checks by hand. The full results are in
`docs/PROD_VIEWS_AUDIT_2026-10-19.md`.

### Fixed
- **Order values were blank in 8 sales views in prod** (`sales_orders`,
  `_open`, `_aging`, `_pending_approval`, `_pending_accounting_approval`,
  `_rush_open`, `_over_10k`, `sales_revenue_by_rep`). They priced only from
  the customer price list, which is empty in Plex prod (and matches no current
  part in test). They now use the order line's agreed price (`Sales_v_Price`)
  first, then the list, as `sales_order_value_by_status_view.sql` already did.
  - Row counts are unchanged.
  - Priced rows in prod went from 0 to 583, 574, 305, 40, 308 and 2 (one
    figure per view).
  - `sales_orders_over_10k_report` went from 0 to 81 orders, in both prod and
    test.
- **`inventory_snapshot_report` was empty in prod and test.** It INNER JOINed
  Plex's snapshot pointer table, which real Plex never fills. It now uses the
  valuation summary's "cost rows in force" steps, copied verbatim: pointer
  rows when present, otherwise the latest history row on or before the
  snapshot date. It returns about 1.49M rows over 35 snapshots.
  - Columns are kept. `cost_model_key` falls back to the history row's model.
  - `cost_source` and `part_operation_key` are added at the end.

### Docs
- The nine report docs note the fix. The snapshot doc's stale "join confirmed
  live" claim is corrected.
- OPEN_ITEMS: S2 gets the current goals state; new S14 holds four decisions
  (Quote status in open orders, the orphan `v2_*` views, the labeling filter,
  and the empty customer price list).

## 2026-10-19 (dev) - Audit - Part Info and Routing (Container Types): second view on part_routing

### Added
- **`part_info_routing_container_report`** rebuilds the Plex stored procedure
  *Audit - Part_Info_and_Routing_wContainerType* (Shannon Hadley). It is a
  **second view on the `part_routing` pipeline**, not a new pipeline: every
  table it reads is already pulled for report 1, except two that are new:
  - **`Part_v_Part_Operation_Approved_Container`:** 24,937 rows. It's set to
    page by `Approved_Container_Key` once it passes 25,000 (one call today).
    Its probe SUMs the pack quantities.
  - **`Part_v_Container_Type`:** 15 rows.

  Same job, schedule, probe and email. Terraform adds one GCS object, the SQL
  file.
  - **The procedure's `CROSS APPLY` / `OUTER APPLY` counts** become two
    pre-aggregated CTEs.
  - **Same inner joins, `MATL` exclusion and `Shippable = 1` filter.**
  - **`Part_Op_Type` and `Location` are left out:** the procedure LEFT JOINs
    them but never selects them. Both keys were checked unique on PlexTest
    (0 duplicates), so leaving them out can't change a row.
  - **Two added columns,** `standard_pack_quantity` and
    `containers_per_master`, because the request asked for quantities per
    container.
  - **Checked on PlexTest:** 32,482 rows over 15,676 shippable operations;
    8,131 primary containers, the same count Plex returns. `is_primary`
    never disagrees with `primary`. A sampled bottling part shows its four
    boxes, with the 12x12x20 box as primary, as in Plex.
- **Found on Plex while building it:**
  - **`SUM()` on a bit column is refused** (they land in BigQuery as 0/1 INT64) ("Operand data type bit is invalid
    for sum"), so `Primary` / `Shippable` can't be probe sums. A
    primary-flag flip alone waits for the 4 AM full run.
  - **`Primary` is a reserved word** in Plex SQL.

  Both are in TECHNICAL_REFERENCE.
- Docs:
  - new `docs/reports/part_info_routing_container_report.md`;
  - rows in REPORT_CATALOG (72), EMAIL_SCHEDULE (70 views) and
    `reports-list/production.md`;
  - OPEN_ITEMS D10, PROBE_BUILD_PLAN.

## 2026-10-19 (dev) - Audit - Part Info and Routing (stored procedure rebuild); paging and sum: probes

### Added
- **New pipeline `part_routing`, view `part_info_routing_report`.** It rebuilds
  the Plex stored procedure *Audit - Part_Info_and_Routing* (Shannon Hadley).
  - The procedure's 14-table join runs in BigQuery
    (`reports/sql/part_info_routing_view.sql`), with the same join types,
    `MATL` filter and column order. Each table is pulled on its own: about
    110k rows in all, the largest about 65k. The `@PCN_Keys` parameter isn't
    needed (one PCN on this connection), and `@Building_Codes` becomes a
    Looker filter on `main_building`.
  - Checked on PlexTest: 66,768 rows over 15,676 parts. A sampled bottling
    part matches Plex's routing screen (SCHED - Bottling, Bottling 1-6, Bulk
    Room Bottling, with their rates).
  - Jobs `plex-etl-part-routing` / `-test` run nightly at 11:00 / 11:10 PM
    Mountain, with **no `-retry` scheduler and `max_retries = 0`** (the probe
    is the retry), and a 900 s timeout. Prod moves to the dispatcher in
    phase 2.
  - Both jobs are added to Cloud Build's `_ALL_JOBS` (30 jobs, checked
    against Terraform).
- **`page_key` / `page_size` on an extraction** (`query_plex_paged`): count
  first, then `SELECT TOP n … WHERE key > last ORDER BY key` pages.
  - A full page's boundary key is re-fetched as one group, so a non-unique
    key is never split across pages.
  - Rows with a NULL key are fetched at the end; a count mismatch (rows added
    or removed mid-pull) is a WARNING, not a failure.
  - The filter must start with `WHERE` and carry no `ORDER BY`/`GROUP BY`;
    `date_col` is refused with `page_key`.
  - Plex accepts `TOP` and rejects `LIMIT`; equal key ranges were rejected
    because the keys cluster (pages of 4 and 15,624 rows).
  - On Plex test, `Part_v_Approved_Workcenter` came back as 64,942 rows in 3
    pages, 12.4 s, every row once.
- **`sum:<col>` probe columns** make edits visible on views with no change
  date (rates, crew size, lead time). A `sum:` on a `*_Key`/`*_No` column is
  refused: `SUM(Workcenter_Key)` overflows Plex's 32-bit integer (about 5.6
  billion) and fails the query, as measured. Float sums are rounded to 4
  places in the snapshot, so they can't flap between runs.
- **Text joins and filters normalised for Plex's collation:**
  `UPPER(RTRIM())` on the Part_Status join and the `MATL` filter, since SQL
  Server ignores case and trailing spaces. The `BIT` casts became `<> 0`.
- Tests: 23 in `tests/test_probe.py` (paging, the boundary group, the
  mismatch warning, validation, `sum:` and the key-sum guard).
- Docs:
  - new `docs/reports/part_info_routing_report.md`;
  - rows in REPORT_CATALOG, EMAIL_SCHEDULE and `reports-list/production.md`;
  - TECHNICAL_REFERENCE (paging, `sum:`), OPERATIONS (extraction keys) and
    PROBE_BUILD_PLAN.

## 2026-10-19 (label-design) - Go-live cutoff: no order before 18 Oct reaches BigQuery or Monday

### Changed
- **`label_design_view.sql`: `AND po.order_date_resolved >= DATE '2026-10-18'`**,
  next to the 14-day window (Emilio). Prod Plex holds cutover-migrated orders
  dated back to 5 Oct, and the team handles those by hand.
  - Checked against PlexProd before shipping: the live view's 38 rows (all
    dated 5-15 Oct) drop to 0. Orders dated 18 Oct or later pass as before.
  - The view SQL is shared, so test and prod both get the cutoff.
- **Not changed:** the 38 items already pushed to "Plex Import" on 2026-10-19
  stay there. The cutoff only stops new items.
- **The line becomes a no-op from 2026-11-01,** when the 14-day window is the
  stricter of the two. Delete it then.
- Docs: `docs/reports/label_design_report.md` and `label-design/STATUS.md`.

## 2026-10-19 (dev) - Change probe for every pipeline, phase 1: engine, emails, probe columns

Plan, decisions and measurements: [docs/PROBE_BUILD_PLAN.md](docs/PROBE_BUILD_PLAN.md).
This phase changes **no schedule**. Prod keeps its one nightly run until phase 2
(the dispatcher) starts jobs in `probe` and `full` mode.

### Added
- **`probe_mode: auto`** (`main.py`). One aggregate per extraction,
  `SELECT COUNT(*), MAX(<cols>) FROM <view> <filter>`, using the same view and
  filter as the pull. All 12 nightly pipelines (prod + test YAMLs) now have it,
  with each extraction's `probe: [...]` columns picked from the catalog by the
  new `scripts/generate_probe_columns.py` (idempotent, line-based, keeps
  comments). Per environment, 71 of 82 extractions have a list; the 11 small
  lookup tables without one probe by `COUNT(*)` only. **The report-level key
  is `probe_mode: auto`, not `probe: auto`**, because images from before this
  change crash on a string `probe:`. Either deploy order, and an image
  rollback, stay safe.
- **Run modes `probe` and `full`** next to `scheduled` and `retry`
  (`probe_may_skip`). A plain scheduled or hand-started run of a nightly
  pipeline stays a full run. The probe only skips when the dispatcher asks for
  it. Label Design's explicit probe behaves as before.
- **Per-table probe snapshot**, stored in new `probe_log` columns `snapshot`
  and `run_mode`, which are added in place to existing tables. The email names
  the tables that changed.
- **`record_dispatch_outcome()`**. A dispatcher-started run (`DISPATCH_ID`)
  writes its outcome back for the 15-minute follow-up probe in phase 2.
- **`templates/probe_nochange.html`**: "Probe ran — nothing to update", with
  the same subject as a full run.
- **`tests/test_probe.py`**: 16 tests covering the probe rules and SQL, the
  fingerprint, fail-open, the explicit probe, all three email shapes, and a
  real mid-run crash keeping its subject.
- **`tzdata` pinned** in `requirements.txt`, so email dates can never silently
  fall back to UTC.

### Changed
- **Run emails** (`templates/report.html`, `email_utils.py`):
  - Times show in Mountain (`REPORT_TIME_ZONE`), and the subject's date is
    the Mountain date, so an 11 PM run no longer files under tomorrow's
    thread. The subject format itself is unchanged.
  - A "why it ran" line sits under the stats, and errors come first.
  - Only WARNING/ERROR events are listed; the per-table fetch/write lines
    became a compact extraction table at the bottom.

### Fixed
- **OPEN_ITEMS L10: a SQL-only deploy no longer sits unapplied.** The probe
  fingerprint now includes the report YAML and every view's SQL, so any
  deployed config change runs in full. On the first run after this deploy,
  Label Design will run in full once even if no release moved. That is
  expected.
- **A BigQuery error while reading `probe_log` failed the whole run.** It now
  counts as an inconclusive probe and runs the full extraction (fail open).
  So does any unexpected error in the probe block, including a cursor error or
  a stray brace in a filter. `log_probe` no longer raises on an insert API
  error.
- **A run that crashed after loading its config emailed under the config
  filename** (`Sales Orders` rather than `Sales: Orders`), which started a
  Gmail thread of its own. It now keeps the pipeline's category and name, and
  its "why it ran" line no longer claims every table was extracted.
- **Explicit probe queries on the same view and columns** are now numbered in
  the snapshot, so they cannot overwrite each other.

### Measured
- On Plex test: 82 generated probe queries, 0 failed, 12.4 s in total. Sales
  Orders, the largest at 27 tables, took 4.0 s. A 235,550-row table counts in
  0.27 s against 6.5 s to pull it.

## 2026-10-19 - Label Design cutover: the prod push to Monday is live

### Changed
- **`plex-label-design-push-sync` (PlexProd → "Plex Import" `18432111755`)
  resumed; `plex-label-design-push-sync-test` paused.** Done live with
  `gcloud scheduler jobs resume/pause` ahead of the 9:35 MT run, so test items
  would not land on the team's freshly cleared board. `terraform/main.tf`
  records the same states, so the next `deploy.sh` keeps them (the
  plan shows only the description changes).
- **Before releasing:**
  - The prod ETL (`plex-etl-label-design`, hourly 5:00–17:00 weekdays,
    PlexProd) succeeded on every run that morning.
  - A prod push dry run read 38 rows (orders dated 5–15 Oct), found 22/22
    board columns and would create 38 items, under the 60-item alarm.
  - The board held 0 items (cleared 2026-10-19 14:23 UTC), so nothing could
    be pushed twice. The planned dedupe fallback for hand-typed items is moot.
- **Not yet done:** the first real prod push. A manual run was declined at
  the permission prompt, so it happens on the 9:35 MT schedule.

### Note
- The next `deploy.sh` also **destroys `plex-etl-plex-api-test`** (Cloud Run
  job). That is already on `main` from the 2026-10-13 move of the API
  extractor to a Cloud Function; it is not part of this change.

## 2026-10-16 (scorecard) - Looker Studio setup for every scorecard tile

### Added
- **`docs/SCORECARD_LOOKER_SETUP.md`**: the Looker Studio settings for each of
  the 32 scorecard tiles against `voxdatalake.ScorecardSandbox`: chart, data
  source, metric and aggregation, date range dimension, and filter. Field
  names were checked against the sandbox views' BigQuery schemas and filter
  values against the data. Percentages are calculated `SUM(a) / SUM(b)` fields,
  and the company sales goal is filtered to `(company-wide)` because reps also
  carry goal rows. Linked from the findings doc, the sandbox README and open
  item S11. The Lineage Navigator artifact shows the same setups with copy
  buttons. Docs only; nothing deployed.

## 2026-10-13 (label-design) - Plex API: Monday push function + BOM + report view

### Added

- **`deploy/plex_api_function/push.py` — Monday push Cloud Function (Gen 2).**
  Reads `plex_api_label_design_report` (BigQuery view), creates items on
  board 18432111755 group "API_Test". LCR hash dedupe (same pattern as the
  ODBC push), audit table `plex_api_push_log`, partial-create fallback.
  Columns pushed: Customer Name, Date, Sales Order, Customer PO, Email,
  Phone, Bottle Material, Label Part #, Description, Item, LCR.

- **`deploy/plex_api_function/views.sql` — `plex_api_label_design_report`
  view.** Joins releases (status='Label Design') → lines → orders →
  customers → parts → BOM label parts (73*) and bottle parts (53*).
  Bottle material parsed from FG part name. Dedupe key =
  `order_number|Lline_id`.

- **BOM resource in the extractor** (`main.py`): fetches
  `/engineering/v1/boms?PartId=<uuid>` per unique `partId` from order lines.
  Typed fields for all resources (orders, releases, lines, boms, customers)
  so `_latest` views have proper columns instead of raw JSON only.

## 2026-10-13 (label-design) - Plex API extractor: Cloud Run job -> Cloud Function

### Changed

- **Pivoted the Plex REST API extractor from a Cloud Run job (riding the ODBC
  Docker image) to a standalone Cloud Function (Gen 2).** The extractor needs
  only stdlib HTTP + `google-cloud-bigquery` + `google-cloud-secret-manager`;
  it had no business carrying the ODBC driver, pyodbc, ksh, or 32-bit libs.
  Source moves from `plex_api_service/` (deleted) to
  `deploy/plex_api_function/` (main.py + requirements.txt). Deployed with
  `gcloud functions deploy`, not Cloud Build. This is the pioneer pattern for
  future API-based reports: the ODBC ETL stays for heavy processes.

### Removed

- `plex_api_service/` directory (replaced by `deploy/plex_api_function/`).
- `plex-etl-plex-api-test` Cloud Run job from Terraform and `_ALL_JOBS`.
- `COPY plex_api_service/*.py` from Dockerfile.

## 2026-10-12 (label-design) - Plex REST API landing job (BigQuery only)

### Added

- **`plex_api_service/extract.py` + Cloud Run job `plex-etl-plex-api-test`.**
  The ODBC database is up to 4 hours behind Plex; the REST API
  (`connect.plex.com`, key + secret headers) is live. The job lands Sales
  Orders, order lines and Sales Releases in new tables in the dataset
  (PlexTest): `plex_api_payloads` (append-only raw JSON, one row per
  changed record, hash-deduped), `plex_api_audit` (one row per resource per
  run) and `plex_api_<resource>_latest` views (`plex_api_orders_latest` is
  typed). **BigQuery only; nothing is pushed to Monday and no existing table
  or view is touched.** No scheduler: run by hand. Secrets
  `plex-api-consumer-key` / `plex-api-consumer-secret` are created empty by
  Terraform and filled by hand (commands in the `main.tf` comment).
  Probed 2026-10-12: `connect.plex.com` (production) has 3 orders, 0 lines,
  0 releases; `test.connect.plex.com` has 16 orders, 12 lines, 12 releases, live.
  The test job sets `PLEX_API_BASE` to the test host; calls are spaced 0.35 s
  (Plex throttles at 200/min); optional tenant headers via
  `PLEX_API_TENANT_ID` / `PLEX_API_CUSTOMER_ID`; audit `detail` records the host. A local run
  wrote the 3 orders and a rerun inserted 0. Deployed and verified
  2026-10-12: the Cloud Run job wrote 3 `ok` audit rows (orders 3 fetched,
  lines 0, releases 0).

## 2026-10-08 (label-design) - Sales roles (AM vs BDM), part-number fallbacks

### Fixed

- **"Sales Rep" was the AM, not the BDM — now split into two columns, with the
  BDM sourced from the field it actually replicates into.** The view resolved
  `bdm` from `Sales_v_PO.Inside_Sales` → `Common_v_Customer.Assigned_To` → the
  primary salesperson — but per Vox's glossary those are all the **AM** (Account
  Manager / Inside Salesperson), never the BDM. The BDM (Outside Salesperson)
  does **not** land in `Sales_v_PO.Outside_Sales` — that replicates as `0` even
  when the Plex UI shows a BDM (order 16 / PO_Key 5021015 shows Janet Pacheco on
  screen; `Outside_Sales = 0` in BigQuery). It lands in
  **`Sales_v_Order_Salesperson`** instead (same "the field the picker writes
  isn't the field that replicates" trap `Sales_v_Priority` sprang). `Sort_Order`
  is `0` on every row there, so it can't rank reps; an order can carry more than
  one outside rep, so the lowest `Plexus_User_No` is taken for a deterministic
  single BDM. The Order_Salesperson rep is never the order's `Inside_Sales` AM
  (confirmed across every populated order), so it is unambiguously the BDM.
  `label_design_view.sql` now resolves both: `am` =
  `COALESCE(Inside_Sales, customer Assigned_To)`, `bdm` =
  `COALESCE(Order_Salesperson rep, Outside_Sales, Assigned_To2)` (the last two
  are empty-today fallbacks). Validated on PlexTest: order 16 → am Ashley
  Quintana, bdm Janet Pacheco; order 17 → am Camilo Montano, bdm Kami Butcher.
  `push.py` maps **Sales Rep → `bdm`** and adds a new **Inside Sales Rep → `am`**
  column. **The board needs an "Inside Sales Rep" status column** or that field
  is logged and skipped.
- **Component lines no longer lose their part info on Monday.** Lines with no
  customer part number (POWDER/SUPPLY components) were pushed as `(no part #) 16`
  with a blank **Item** column. The Monday item is now named from the full part
  line (`line_description`, e.g. `12014-01VOXNU-1 Rev 00 | POWDER | Bacopa…`) when
  there is no customer part, and the **Item** column falls back from
  `customer_part_no` to the Plex `part_no`. Both match how the historical
  Sheet/NetSuite items looked.

### Documentation

- Synced the docs to the AM/BDM split and the (paused) prod push job:
  `docs/OPEN_ITEMS.md` (prod push job now exists; new L12 to verify both
  sales-role columns on the next real order), `docs/reports/REPORT_CATALOG.md`,
  `docs/reports/label_design_report.md` (both push jobs described), and the
  stale header comment in `reports/sql/label_design_view.sql` (comment only, no
  SQL change).

## 2026-10-08 (label-design) - Build the production push path (dormant until cutover)

### Added

- **Production Label Design push infrastructure, stood up but deliberately not
  released.** `terraform/main.tf` now defines `plex-etl-label-design-push` (prod
  Cloud Run job) and `plex-label-design-push-sync` (prod scheduler). The job
  mirrors the test push exactly except it reads the **prod** dataset
  (`var.bq_dataset`); it writes to the **same** "Plex Import" Monday board
  (`18432111755`) the test push already targets — the board the team moved to for
  good on 2026-09-26. The scheduler carries **`paused = true`**, so the whole prod
  path exists and receives container images, but nothing fires on its own. At
  cutover, pause the test push scheduler and un-pause this one.
- **`plex-etl-label-design-push` added to `_ALL_JOBS`** in
  `deploy/cloudbuild.yaml`, so the new prod job gets the current image (with the
  Priority fix) from every Cloud Build deploy. A job missing from that list
  silently never gets a new image.

## 2026-10-07 (label-design) - Push the line Priority to Monday

### Added

- **The sales-order line's Priority now reaches Monday's Priority column.** Each
  line in the Plex sales-order screen carries a Priority dropdown; it lives on
  the **release** (`Sales_v_Release.Priority_Key`), not the PO line, and resolves
  to a word through the `Sales_v_Priority` lookup — a new extraction in both
  `reports/label_design.yaml` and `reports/test/label_design.yaml`
  (`raw_Sales_v_Priority`, bringing the list to 15). `label_design_view.sql`
  LEFT JOINs the lookup on the release's `Priority_Key` and surfaces `priority`,
  carried from the same earliest-due release the row already collapses to, so it
  matches the Due Date shown. `label_design_service/push.py` maps `priority` to
  the board's **Priority** status column, pushed verbatim. Plex's five options
  (confirmed from the `PriorityKey` dropdown on the order-line form) are
  **RUSH / High / Medium / Low / Blanket**; the board's Priority column is set up
  to carry those same five labels, so values land on the right label with the
  right colour. `create_labels_if_missing` remains a safety net.
- **Test note:** in PlexTest every release currently sits on one priority key
  (`1602`), so only one of the five words is exercised on test until production
  data varies.

### Fixed

- **Priority now resolves against `Part_v_Priority`, not `Sales_v_Priority`.**
  The first wiring joined `Sales_v_Priority`, which replicates **empty** (0 rows)
  on this tenant — so `Priority_Key = 1602` had nothing to resolve against and
  `priority` came back NULL for every row despite the release carrying a real
  key. The correct lookup is `Part_v_Priority` (`1601 High`, `1602 Medium`,
  `1603 Low`, `1912 RUSH`, `1915 Blanket`). The word is that view's
  **`Description`** column — its own `Priority` column is a sort number
  (10/20/30/1/40), not the label. Extraction swapped to `Part_v_Priority`
  (`raw_Part_v_Priority`) in both yamls; the view's LEFT JOIN and `pr.Description`
  updated to match. Key `1602` now surfaces as **Medium**.
## 2026-10-07b (sandbox) - Sandbox rebuilt; seven live views found pricing off a dead table

### Found — affects PRODUCTION, not just the sandbox

- **The 2026-09-04 switch to the order-line price was only ever applied to
  three of the ten sales views.** `sales_mtd_by_status_change`,
  `sales_order_value_by_status` and `pipeline_plex_value` use
  `COALESCE(lp.Price, bp.Price)` and price 80–90% of their rows. The other
  seven — `sales_orders`, `_open`, `_aging`, `_over_10k`,
  `_pending_accounting_approval`, `_pending_approval`, `_rush_open` — still
  price solely off `base_price` (`Part_v_Customer_Part_Price`). Since that
  table froze, **every `price_ea` and `price_total` in those seven views is
  NULL in PlexTest**, and `sales_orders_over_10k_report` returns **0 rows**
  purely because nothing can exceed $10k when every value is null.
- Extending the existing CTE to all seven, measured against live PlexTest:
  `sales_orders` 0 → **22/33** priced ($190,775), `_open` 0 → **21/31**
  ($189,010), `_over_10k` 0 rows → **7 rows** ($163,122).
  `_pending_accounting_approval` stays 0/5 — those five orders have no
  `Sales_v_Price` row either, which is missing data rather than a bug.
- **Not deployed.** The seven live in `scripts/scorecard_sandbox/proposed_sql/`
  per the sandbox convention. Only the `_pending_accounting_approval` one is
  exercised by the build (the other six are not scorecard tiles); all seven
  were verified by querying PlexTest directly.

### Changed

- **The sandbox prices through the same path production does.**
  `sales.py` seeded from `Part_v_Customer_Part_Price` and aborted once that
  table went stale. It now takes customer parts unpriced and assigns each a
  real `Sales_v_Price` value (21 distinct, $2.32–$59.00), chosen
  deterministically from the key so rebuilds are stable. The generator
  already wrote `raw_Sales_v_Price` rows, so nothing else changed. The frozen
  table held only **2** distinct prices, so this is better data as well.

### Fixed

- **Two Labeling lines are renamed in Plex, not missing.**
  `production.py` matched work centres by exact name and died on
  `Labeling Line 3` / `Labeling Line 5`; Plex now calls them
  `Labeling Line 3 (End of Bottling Line 3)` and `... (End of Bottling
  Line 4)`. The lookup falls back to a `"<name> ("` prefix match, and only
  when exactly one candidate matches, so a real rename still fails loudly.

### Result

- **`ScorecardSandbox` is rebuilt — 35 views, a full year under every tile.**
  Revenue $45.2M over 11 months, WIP $4.5M, pipeline $966K. Tiles that are
  empty in PlexTest now carry a year of data: `encap_daily_report` 1,434
  rows, `part_cycle_count_report` 9 months, `labeling_daily_report` 1,081.
  SC-00 is cleared; the Looker build can start.

## 2026-10-07 (sandbox) - Sandbox snapshot re-pinned; rebuild blocked on a frozen price table

### Fixed

- **`scripts/scorecard_sandbox/build.py` could not be rebuilt at all.** The
  pinned `SNAPSHOT` (`2026-09-23 12:00:00+00`) fell out of BigQuery's 7-day
  time-travel window on 2026-09-30. Re-pinned to `2026-10-07 00:00:00+00`.
- **The injector-row cleanup crashed the build on a type change.**
  `LEGACY_INJECTOR_ROWS` matched two keys with a bare `LIKE '99%'`.
  `Cell_Depletion_Key` is autodetected from row values and has since become
  `INT64` (`Cell_Production_Key` is still `STRING`), so the DELETE failed with
  *No matching signature for operator LIKE* and took the whole build down.
  Both predicates now `CAST(... AS STRING)` first, so either type works.

### Changed

- **The snapshot is no longer pre-collapse, and cannot be again.** The old
  instant was chosen to sit before the 2026-09-24 tenant cut-back; no
  pre-collapse instant is reachable any more. This is an improvement, not a
  loss: after the 2026-10-05 refresh a current instant scores better than the
  old one on every relation that matters — 6,179/6,179 customer parts to parts
  and to customers, 3,479/3,479 customers to reps, 50,094 flat-BOM rows.

### Found

- **`raw_Part_v_Customer_Part_Price` is frozen, and it blocks the rebuild.**
  It joins **0 of 2,119** rows to `raw_Part_v_Customer_Part`. Last written
  2026-10-02 while its parent was refreshed 2026-10-06 21:06 — the
  keep-yesterday-on-zero-rows guard (SC-B9) holding keys from the pre-collapse
  generation. The tile views survive this (all ten reach it through a
  `LEFT JOIN`, and real pricing moved to `Sales_v_Price` on 2026-09-04), but
  the sandbox's sales generator seeds from it and aborts: *no priced customer
  parts that join to a real part*. `Sales_v_Price` cannot substitute — it
  resolves to 1 distinct customer part. No current table carries a price.
  **Settled the same day: Plex itself returns nothing.** The Cloud Run logs
  for both 2026-10-06 runs show `Fetched 0 rows from Plex
  [Part_v_Customer_Part_Price]` against an unfiltered `SELECT *`, so the ETL
  is healthy and the guard is correct — the test tenant has no price records.
  `Part_v_Part_Product_Group` and `Sales_v_Release_Allocation` are empty the
  same way. Re-running the pipeline cannot help. Open as S14 / SC-B15: check
  the Plex test tenant before falling back to a sandbox-only price pairing.

## 2026-10-06 (sandbox) - Scorecard ticket set, and two fixes confirmed on real data

### Added
- **`docs/SCORECARD_CLICKUP_TICKETS.md`** - one ClickUp-ready ticket per
  scorecard element: 35 tile tickets (SC-00 .. SC-34) and 14 blocker tickets
  (SC-B1 .. SC-B14) owned by people outside this team, each cross-referenced
  to the tiles it blocks. Row counts in it are real, from the 2026-10-05
  PlexTest refresh.

### Confirmed
A full PlexTest refresh (all six scorecard pipelines, 2026-10-05) verified two
fixes that were deployed 2026-09-25 but had never been seen working on real
data:
- **Finding 1, sales rep resolution.** 7 of 8 October rows in
  `sales_mtd_summary_report` now carry real rep names instead of every row
  reading "(no rep assigned)". The one remaining unassigned row is a genuine
  Plex gap.
- **Finding 7, part group.** `sales_revenue_summary_report.part_group` resolves
  to "Capsule" instead of a single "(no group)" bar. This needed the new
  `raw_Part_v_Part_Group` extraction, so it could not be proven until this run.

All 37 checked views exist - **0 missing, 2 empty**.

### Found
- **Cycle count accuracy is empty for an unidentified reason.**
  `raw_Part_v_Cycle_Inventory` holds 17 records and **all 17 have a NULL
  `Cycle_Inventory_Date`**, so the view's `IS NOT NULL` filter drops
  everything. This is not the "counting is lumpy" case the view was designed
  around. Warehouse owns it (SC-B12).
- **Pre-Weigh is producing with no goal** - 250 units in October,
  `production_without_goal = true`. It was never in the seeded placeholder set,
  which covered only Encapsulating / Bottling / Labeling (SC-B6).
- **Encapsulating has produced 0 units in any month** in PlexTest, so
  `encap_daily_report` is legitimately empty despite 3 open cap jobs
  (1,542,000 caps).
- **`sales_revenue_run_rate_report` counts `days_elapsed` in UTC.** It returned
  6 of 31 on 2026-10-05, because the job completed 00:07 UTC / 18:07 Mountain.
  After ~6pm Mountain the denominator advances a day early and the projection
  drops.
- **`safety_incidents` holds one row dated 2026-10-02**, not the 7/23
  recordable that `docs/OPEN_ITEMS.md` S6 describes. Safe Days would read ~4,
  not ~75. Unconfirmed whether it is real or an app test entry (SC-B13).

## 2026-10-05 (sandbox) - Tile status check was blind to five tiles

### Fixed
- **`scripts/scorecard_status.ps1` counted 30 of the 35 views the scorecard
  reads.** Its list had drifted from `reports/*.yaml`, so a clean run
  reported nothing at all about five tiles - and reported it as success,
  which is the same failure mode the script exists to catch. Added:
  - `sales_orders_pending_accounting_approval_report` (Sales | Orders
    pending accounting approval) - the tile
    `SCORECARD_SANDBOX_FINDINGS.md` finding 3 covers;
  - `encap_daily_report`, `packaging_daily_report`,
    `labeling_daily_report` (Production | Encap / Bottling / Labeling
    daily);
  - `safety_incidents` (Operations | Safe days). It has no view - Looker
    computes Safe Days from the table's latest date - so it is counted
    alongside the goal tables, like `scorecard_goals_app`.

## 2026-10-02 - The retry path is verified end to end (OPEN_ITEMS D2 closed)

### Fixed
- Deployed the `plexEtlRunWithOverrides` role (below) and **proved the retry
  path works, rather than trusting the clean apply.** Before: the live
  `plex-sales-orders-sync-test-retry` read `state: ENABLED` with
  `status: {code: 7}` and `lastAttemptTime 2026-10-02T03:45:05Z` — tonight's
  9:45 PM firing, rejected like every one before it. After a forced firing:
  `status: {}`, execution `plex-etl-sales-orders-test-tlgnd` started and
  carried `RUN_MODE=retry` in its container env, and `PlexTest.job_run_log`
  gained its **first-ever `run_mode='retry'` row** (`skipped`, 05:43:42 — the
  daily run had succeeded, so there was nothing to re-run, which is the
  correct outcome). That table had 0 such rows since 2026-07-21.
- The binding is project-level on the ETL service account, so prod inherits it;
  tonight's 9:45 PM prod firing is the confirmation, with nothing left to change.

## 2026-10-02 (sandbox) - Goal tables seeded so every goal tile has a number

Found by querying both datasets rather than trusting the Migration Board:
**`PlexProd` held no manual data at all** — 0 goals in either table, 0
turnaround standards — and `PlexProd.safety_incidents` **did not exist**.
In `PlexTest`, the 12 revenue goals the board still advertises were gone
(the app table is `WRITE_TRUNCATE` from its sheet, and the 2026-09-24
legacy import rebuilt it with sales rows only).

### Added
- **The 68 real sales goals copied `PlexTest` -> `PlexProd`**
  (`scorecard_goals`), provenance columns preserved.
- **Reference placeholders, clearly labelled**, so the tiles render a number
  before the real targets are negotiated:
  - revenue, 12 months of 2026, both datasets - a copy of the company-wide
    sales goal (12 rows each);
  - production, 12 months x `Encapsulating` / `Bottling` / `Labeling`, both
    datasets - the live scorecard board's 100M / 1.5M / 700K (36 rows each);
  - `PlexProd.turnaround_standards` - the same three labelled placeholder
    rows `PlexTest` already had.
  - Every placeholder row carries `updated_by = 'PLACEHOLDER (not a real
    goal)'` and a `note` saying so, which is what the Manual Data app shows
    above the entry fields.
- **`PlexProd.safety_incidents` created** with `PlexTest`'s schema. Open item
  S2 (pointing the app at `PlexProd`) would have failed without it.

**They are in the legacy `scorecard_goals` table on purpose, not
`scorecard_goals_app`.** `scorecard_goals_resolved` prefers the app, so a
real goal entered in the form overrides its placeholder automatically, and
the app's truncate-and-push cannot wipe them meanwhile.

### Verified
Through the views, not the tables: `PlexProd.scorecard_goals_resolved` now
returns 68 sales / 12 revenue / 36 production; `production_vs_goal_report`
36 rows and `sales_vs_goal_report` 68 in test; 28 nonconformances now match
a turnaround standard instead of `none set`.

**`revenue_vs_goal_report` is still 0 rows, and the fill cannot change
that** - it is driven `FROM actual LEFT JOIN goal`, and
`sales_revenue_summary_report` has 0 rows in *both* datasets. A month with a
goal and no revenue does not appear at all. Worth deciding whether that
should be a FULL JOIN, so a missed month reads 0% rather than vanishing.

## 2026-10-02 (label-design) - Part attributes come off the LABEL part

### Fixed

- **The ten `part_*` columns were looking at the wrong part, and every one of
  them read NULL.** `part_attributes_pivoted` was joined to the order line's
  part - the finished good, `93001-00KAYAN-0`. QA records label attributes
  against the **label** part, `73001-00KAYAN-0`, which reaches the order line
  only through the bill of materials. The two keys never met.

  `reports/sql/label_design_view.sql` gains a `labels` CTE over
  `raw_Part_v_Flat_BOM`, mechanically identical to the `bottles` CTE added
  2026-09-29: the component whose `Name` starts "LABEL", collapsed to one row
  **before** the join so a second label could never duplicate a queue row. Of
  the 169 parts with a BOM in PlexTest, 54 have a label component and none has
  two. The attribute pivot now joins on that key.

  Verified end to end against PlexTest the same day: `93001-00KAYAN-0` now
  resolves `Label Size = 2.4 x 6.8 in`, `Printing Material = White BOPP`,
  `Allergen = Tree Nuts`, `Trademark = N/A`. A part with no label component
  gets NULLs, which is what every row got before.

- **The pivot asked for `'Size'`; the populated attribute is `'Label Size'`.**
  Both exist in Plex - `Size` (key 2383) is assigned to nothing, `Label Size`
  (key 7436) carries the values. A new `part_label_size` column reads the
  latter; `part_size` is kept, still reading the former.

### Added

- **`label_part_key`, `label_part_no`, `label_part_name`** on
  `label_design_report`, and `part_label_size`. 49 columns, up from 45.

- **Four Monday columns in `label_design_service/push.py`:** `Label Part #`
  (text), `Label Size` (text), `Printing Material` (status) and `Allergen`
  (text), created on the Plex Import board ahead of this commit. Size and
  Allergen are text on purpose - sizes multiply and allergens arrive as
  combinations, either of which would fill a status column with one-off
  labels. 20 mapped columns, up from 16.

  The **item name is unchanged** (still `customer_part_no`). Whether it should
  become the label code instead is Ashley's call, not a side effect of this
  fix; the label part number gets its own column so both can be seen side by
  side first.

### Changed

- **Three attribute names in the pivot no longer exist in Plex.** The catalog
  on 2026-10-02 holds exactly eight attributes: Allergen, Certifications,
  Hazardous, Label Size, Material Classification, Printing Material, Size,
  Trademark. `Bottle Material`, `California PDP` and `Prop 65 Requirement`
  were all present on 2026-09-21 and are gone. Their columns are **kept**,
  emitting NULL, pending Jennilyn confirming whether they were removed or
  renamed - dropping a column that turns out to have been renamed loses the
  mapping work twice over. This is the same trap that caught the original
  build, which guessed at two attribute names and got both wrong.

- **PlexTest and PlexProd carry identical attribute data** (40 assignments
  across 10 label parts, same values, verified 2026-10-02), so this is
  verifiable on test rather than needing a prod run. The report doc's
  "every value is currently blank" note was stale and is corrected.

## 2026-10-02 (label-design) - The Sheet-based Apps Script is archived

### Removed

- **`deploy/label_design_sync/` moves to `deploy/archive/label_design_sync/`.**
  The Sheet -> Monday Apps Script was superseded by `label_design_service/push.py`
  on 2026-09-24 and has been marked "being retired" since 2026-09-25.

  **It was safe to retire because its triggers could not reach Monday.com.**
  `installTriggers()` only ever scheduled `checkForNewOrdersAuto` (reads
  BigQuery, appends to the sheet's MONDAY tab, never touches Monday.com) and
  `sendDailySummary`. The push, `pushToMondayAndArchiveManual`, was menu-only
  by design. So unlike `deploy/goals_sheet_to_bigquery.gs` - deleted while its
  trigger kept truncating a table - a forgotten trigger here could only have
  refreshed a spreadsheet and sent email. No `[Label Design] Summary` email has
  reached the recipient list since the changeover, so the triggers are gone.

- **`scripts/build_logo_gs.py` -> `scripts/build_logo.py`**, and its `build_gs()`
  half is removed. It wrote two things: `assets/vox-logo.png`, still attached
  inline by `email_utils.py`, and `label_design_sync/Logo.gs`, the same bytes
  as base64 for Apps Script. The second consumer is archived, so the frozen
  `Logo.gs` in the archive is the last generated copy and nothing regenerates
  it. The PNG half is untouched.

### Changed

- References re-pointed at the new path across `.githooks/hooks.py` (the
  project-ownership regex), `.gitignore`, `CONTRIBUTING.md`, `README.md`,
  `docs/CHEATSHEET.md`, `docs/reports/label_design_report.md`,
  `label-design/README.md`, `label-design/monday_board_catalog.md`,
  `label_design_service/push.py` and `terraform/main.tf`. The archived
  documents' own banners now say archived rather than "being retired", and
  their links out are corrected for the extra directory level.

- New `deploy/archive/README.md`, modelled on `docs/archive/README.md`, with
  the warning that archiving deployed code does not switch it off.

## 2026-10-02 (label-design) - Label Design runs Monday to Friday

### Changed

- **The three Label Design schedules narrow to weekdays** (`* * 1-5`):
  `plex-label-design-sync` (:00), `plex-label-design-sync-test` (:05) and
  `plex-label-design-push-sync-test` (:35), all still hourly 5 AM - 5 PM
  Mountain. Closes OPEN_ITEMS L9, which had been half-answered since
  2026-10-01 - Jennilyn gave the hours, not the days.

  The block comment above these resources used to argue the opposite, that
  Saturday and Sunday had to be included or the team would find a two-day-stale
  queue on Monday morning. The 5 AM start retired that argument: Monday's first
  run sweeps up the weekend before anyone arrives. Weekend orders now reach the
  board Monday at 5 AM, which is intended while nobody works the queue then.

  Schedule-only - no image rebuild. Ships with `./scripts/deploy.sh`.
## 2026-10-01 (scorecard) - Manual Data app: the "already saved" panel stacked

### Fixed
- **The "what is already saved" panel was added again on every render.** It
  sits above `#form` rather than inside it, so `renderForm()`'s
  `form.innerHTML = ''` never cleared it, while `wireCurrentView()` inserted a
  fresh copy each time. Every tab click, Save and Clear therefore left another
  copy behind — most visible on **Safety incidents**, where re-clicking the
  tab piled up "No incidents logged yet…" messages (and duplicate
  `#currentview` ids with them). `wireCurrentView()` now removes the previous
  panel before inserting its own.
- **Out-of-order lookups could paint a stale answer.** `getCurrentValue` and
  `getRepGoalSum` fire on every driver-field change and `google.script.run`
  gives no ordering guarantee, so changing the month twice quickly could leave
  the first answer on screen. Both now carry a sequence token and only the
  newest response paints.

### Changed
- **Tabs are now real tabs.** The tab bar already used `role="tablist"` /
  `role="tab"` without the rest of the pattern: the card is now the
  `role="tabpanel"` it labels, tabs carry `aria-controls` plus a roving
  `tabindex`, and ←/→ move between them.
- `wireCurrentView()` resolves the card by `#panel` instead of
  `querySelector('.card')` — the setup screen renders a `.card` of its own.
- `say()` no longer emits `class="msg "` with a trailing space for the
  neutral "Saving…" state.

## 2026-10-01 (dev) - The retry schedulers could never have run

### Fixed
- **Every `*-retry` scheduler has been rejected with `PERMISSION_DENIED`
  (code=7) on every firing since the retries were introduced** — none has ever
  started a job. The retry schedulers POST to the job's `:run` endpoint with an
  `overrides` body (to set `RUN_MODE=retry`), and Cloud Run gates a request
  carrying overrides on **`run.jobs.runWithOverrides`**, a separate permission
  from the `run.jobs.run` that `roles/run.invoker` grants. The daily schedulers
  send a bare `{}`, so they never needed it and always worked. The schedulers
  report `ENABLED` the whole time — the refusal shows only in their `status` —
  which is why this went unnoticed through 23 failed and 39 partial runs
  (`job_run_log` has 0 `run_mode='retry'` rows since 2026-07-21).
- **The fix** (`terraform/main.tf`): a custom project role
  `plexEtlRunWithOverrides` holding `run.jobs.runWithOverrides` and nothing
  else, bound to the ETL service account. `roles/run.developer` also carries
  the permission but allows deploying and modifying Cloud Run services, which
  the ETL account has no business doing. `roles/run.invoker` stays — this is
  additive.
- **Not yet deployed, and applying cleanly is not evidence it works.** The
  first post-deploy retry must be checked for an actual `run_mode='retry'` row
  in `job_run_log` (OPEN_ITEMS D2).

## 2026-10-01 (label-design, later) - The hourly window moves to 5 AM - 5 PM

Jennilyn: the labeling team starts at 5 AM. The window shipped this morning
(7 AM - 6 PM) missed their first two hours entirely — an order sitting in Label
Design at 5 AM waited until 7:35 to reach the board.

### Changed
- **`plex-label-design-sync` `0 5-17`, `-sync-test` `5 5-17`,
  `plex-label-design-push-sync-test` `35 5-17`** (Mountain). Two hours earlier,
  one hour shorter at the end; 13 runs a day instead of 12. Last board update
  of the day is 5:35 PM — the push keeps its 30-minute offset behind the ETL,
  so "ends at 5 PM" means the 5 PM cycle still completes.
- `docs/reports/label_design_report.md` says 5 AM - 5 PM.

Still **seven days a week** — nobody has said yet whether the queue is worked
at weekends (OPEN_ITEMS L9). Cheap to leave running: a weekend probe that finds
nothing costs seconds and no Monday API calls.

Schedule-only. No code change, so **no image rebuild** — `./scripts/deploy.sh`
is the whole deploy.

## 2026-10-01 (label-design) - Hourly, behind a change probe

The queue now refreshes within the hour instead of at 9:30 and 1:30, without
costing 6x the Plex load: each run first asks Plex one small question and stops
if the answer hasn't moved. **Deployed 2026-10-01** (image `etl:6ef09f5`,
`./scripts/deploy.sh`). Verified in `PlexTest.probe_log`: one `applied` on
the first run, then `skipped` on every hourly run since, same fingerprint,
no `inconclusive` rows.

### Added
- **A `probe:` block in a report config** (`main.py`: `run_probe`,
  `validate_probe_query`, `probe_log`). Tiny aliased `SELECT`s whose combined
  result is fingerprinted; when the fingerprint matches the last clean run's,
  the whole extraction is skipped. A query may `bind:` its single column into a
  later query's filter as a comma-separated list of integers. Opt-in per
  report — a config without a `probe:` block behaves exactly as before.
- **`<dataset>.probe_log`** (created on first run): one row per probe —
  `skipped`, `applied`, `failed` or `inconclusive`, with the fingerprint.
- **Label Design's probe**: the set of `Sales_v_Release` lines sitting on the
  `Label Design` release status — the only thing that can produce a new Monday
  item, since the push only ever creates items and never updates them. The key
  SET, not a count (a count misses one-in-one-out) and not `Update_Date`
  (nothing guarantees Plex stamps it on a status change).
- **A BigQuery gate in the push** (`push.py`: `pending_count`). Counts the view
  rows whose LCR the audit table has never recorded — `lcr_hash()` as SQL — and
  returns before reading the Monday API key or paging the board when that is 0.
  It can over-count (a hand-typed item has no audit row), never under-count.
- **`EMAIL_MODE=on_error`** (`main.py`), set on both Label Design ETL jobs: a
  clean run is recorded in `job_run_log` / `probe_log` and sends no mail. A
  partial or failed run still mails.

### Changed
- **Hourly schedules, 7 AM - 6 PM Mountain**: `plex-label-design-sync` at :00,
  `-test` at :05, `plex-label-design-push-sync-test` at :35 (the push keeps its
  30-minute offset — the ETL's worst case is two 600s attempts).

### Removed
- **`plex-label-design-sync-retry` and `plex-label-design-sync-test-retry`.**
  The fingerprint is stored as `applied` only after a clean run, so a failed or
  partial run leaves the reference untouched and the next hourly probe sees a
  difference and re-runs — a retry within the hour instead of at 9:45 PM, and
  one that also covers a run that never started. (That trigger had never
  produced a run: OPEN_ITEMS D2.) Every other pipeline keeps its `-retry`
  scheduler and the `RUN_MODE=retry` path, which is untouched.

### Fail-open, by design
A probe that can't be evaluated — the status renamed, a query erroring, a bind
resolving to nothing — logs `inconclusive` and runs the full extraction. A
probe may slow things down; it may never be the reason a change is missed.
Worth a look now and then:
`SELECT * FROM PlexTest.probe_log WHERE outcome = 'inconclusive' ORDER BY probed_at DESC`
## 2026-09-30 (dev) - New-developer setup, backup coverage, onboarding guide

### Added
- **`scripts/dev_setup.sh`:** one command from a fresh clone to a working
  machine. It checks the tools and the Google login, downloads the licensed
  ODBC driver from `gs://voxdatalake-build-assets`, writes `.env` from Secret
  Manager (Plex token, ODBC user, Monday key; nothing is printed), and
  installs the hooks. `--worktrees` creates the four project folders;
  `--deploy-machine` restores `terraform.tfvars` from its bucket backup. It
  never overwrites `.env` / tfvars without `--force`, and it names the
  missing access when a step fails.
- **`docs/ONBOARDING.md`:** a new developer's first day. It covers the access
  to ask for (read-only by default; deploy rights are a separate grant),
  tools, setup, folders and branches, how a change goes live, where status
  lives, known friction, and the never-dos.

### Changed
- **`scripts/backup_to_bucket.ps1`** also writes the six Secret Manager
  **values** to `secrets.env` in each backup, read with `gcloud secrets
  versions access`. Nothing is printed, and the temporary file is deleted after
  upload. Emilio's call: the bucket is company-only. It sits in the same
  project, so it covers a destroyed secret version or a lost laptop, not a
  deleted project.
  - Only **three of the six secrets hold values**: `plex-access-token`,
    `sendgrid-api-key` and `monday-api-key`. `plex-odbc-user`,
    `plex-odbc-password` and `plex-company-code` have **no versions**; they
    are placeholders for username/password auth, which the pipeline never
    uses (it authenticates with the token). The backup now says "unused
    placeholder" for those, and "NOT READABLE" only for a real access
    problem. Found on the first real backup, 2026-09-30.
  - `dev_setup.sh` therefore reads `PLEX_ODBC_USER` from the tfvars backup
    (`plex_odbc_user`, not a secret), not from the empty secret.
- **`scripts/restore_secrets.sh`:** puts those values back into Secret
  Manager from the latest backup (or `--file`, `--project`). Dry run by
  default; it skips a secret whose value already matches. DR runbook step 5
  now uses it instead of pasting values.
- **`scripts/backup_to_bucket.ps1`** also zips and uploads `driver/` (the
  licensed ODBC driver) and `zipfiles/` (the vendor packages and licence
  serials, which existed only on one laptop). Run it from the primary folder.
- **`docs/DISASTER_RECOVERY.md`:** six secrets, not five (`monday-api-key`
  was missing from the restore runbook). Also records the personal-token risk
  on the Monday key and the stale local `terraform.tfstate` files in the
  primary folder.
- **README:** a "The branches hold different files" section, with the live
  numbers (dev-scorecard / dev-sandbox had 16 files differing from main),
  how to check, and which gitignored files each folder needs. "First run"
  now uses `dev_setup.sh`, and "Read next" starts with the onboarding guide.
- **`.env.example`** gains `PLEX_HOST` / `PLEX_PORT` / `PLEX_SERVER_DATASOURCE`
  (the driver-direct settings the real `.env` has used for months) and
  `MONDAY_API_KEY`.

## 2026-09-30 (label-design) - One Monday item per order line

Ashley's rule: an order with several lines gives one item per line. **Not
deployed** (OPEN_ITEMS L5).

### Changed
- **`label_design_report` collapses per order LINE** (`po_line_key`, new
  column), not per order + customer part. Two lines carrying the same part
  are now two items; a line split into several releases is still one.
- **`dedupe_key` is `<order>|L<PO_Line_Key>`.** It was `<order>|<customer
  part>`. The line key survives edits to a line's part or quantity.

### Migration (done 2026-09-30, PlexTest / Plex Import)
- The 13 items already on the board were re-keyed: the new hash was written
  to their LCR, and a push-log row was ADDED for it (`run_id =
  rekey-20260930`), keeping the old rows. The deployed code (old key) and
  this code (new key) both report "13 already on the board, 0 new" (verified
  with a dry run of each).
- No prod items exist yet, so there is nothing to migrate there.

### Test data
- `label_design_test_data.py` reads the Monday key from Secret Manager
  (`monday-api-key`) when neither the environment nor `.env` has one, so no
  more `export MONDAY_API_KEY=…` before `--delete` / `--status`.
- New case 1104: the same customer part on two lines of one order gives two
  rows. `--check` matches rows by `(order, po_line_key)`.

## 2026-09-29 (label-design, later) - Part line in Description; Bottle Material from the BOM

Ashley's review of the first real Plex test orders (#4-#7). **Deployed**
2026-09-30 (`deploy/2026-09-30T1551Z`); end-to-end confirmation is OPEN_ITEMS L5.

### Added
- **`label_design_report`:** `part_name`, `line_description` ("93001-00KAYAN-0
  Rev 00 | FG | Max Detox 60ct 175cc White Bottle/White Lid +Standard Label
  (s3832)", the text under the part on the Plex order screen),
  `bottle_part_no`, `bottle_name` and `bottle_material`.
  - The bottle is the finished good's `BOTTLE | …` component in
    `Part_v_Flat_BOM`, usually two levels down. It is picked once per part
    before the join, so it can never duplicate a row.
  - The material is read from the bottle's name: HDPE, PET or Glass only, the
    board's own labels. Coverage: 93 of 104 bottle parts in PlexTest, and all
    13 real queue lines (7 HDPE, 6 PET). A name with no material gives NULL.
- **Extraction:** `Part_v_Flat_BOM` in both Label Design configs (14
  extractions). Until now only the overnight `sales_orders` job pulled it.
- **Push:** Description comes from `line_description`; it was
  `customer_part_description`, which is empty in Plex. Bottle Material
  (status) comes from `bottle_material`.
- **Test data:** fake parts carry a Plex Name and an optional fake BOTTLE
  component. New case 1403 is a bottle with no material in its name. Real
  parts are graded on their real bottle; the material is re-derived in
  Python, not copied from the SQL.

### Not changed, answered from the data
- **Customer phone** is already pulled (`Common_v_Customer.Phone`) and written
  to Phone Number on every order.
- **WO column:** the push never wrote it, so deleting it on the board is safe.

## 2026-09-29 (label-design) - Reason Code, Memo and Plex links in the view; edge-case test data

**Deployed** 2026-09-30 (`deploy/2026-09-30T1551Z`), with a rebuilt push image
since `push.py` changed too; end-to-end confirmation is OPEN_ITEMS L5. Merged
with the 2026-09-25/26 entries below, which added the keys and `Part_v_Part`
first.

### Added
- **`label_design_report`:** `reason_code`,
  `reason_code_label`, `memo`, `part_url`, `customer_po_url` and
  `sales_order_url`. The links use `vox.on.plex.com` on PlexProd and
  `vox.test.on.plex.com` otherwise.
- **Push:** Customer PO (text), Part URL, Customer PO URL and Sales Order URL
  (link), all from the view. They **replace** "Plex Part URL" / "PO URL"
  (2026-09-25), whose columns Emilio deleted from Plex Import on 2026-09-29.
  `PLEX_WEB_HOST` is removed from `push.py` and from the test job in
  `terraform/main.tf`, because the view picks the host by dataset.
- **`scripts/label_design_test_data.py --check`:** runs the LOCAL view SQL
  against PlexTest and grades 31 injected edge cases (Reason Code rules,
  release collapse, NULL customer parts, messy statuses, 14-day boundary,
  URL encoding), PASS/FAIL each. Later: five Sales Rep fallback cases using
  real Plexus users (no fake user injected), and test lines point at real
  93… parts again (as on 2026-09-26), except the URL-encoding case. 36/36
  passed.

### Changed
- **Reason Code / Memo rule moved into the view**, and is now the only copy of
  it. A note starting with a quantity or decimal ("12ct", "3.5 oz") no longer
  yields a code. `label_design_service/reason_code.py` and its test are
  removed; their cases live in the injector now.
  Reason Code catalog: 1 Customer Initiated: Label Edit · 2 Customer initiated:
  Label review · 3 New label design (Vox design) · 4 New label review (Customer
  design) · 5 Vox Initiated: Label Edit/Review · 6 3D Rendering. First note char
  1–6 = code, rest = Memo; a leading quantity ("12ct", "3.5 oz") is not a code.
- **Status filters** trim and ignore case, matching Emilio's hand-checked Plex
  version of the query.
- **A NULL customer part number falls back to `Part_Key`** for the collapse
  and for `dedupe_key` (`ORDER|PK<key>`). Before, two such parts on one order
  were merged into one row. Rows that have a customer part number keep their
  old key, so nothing already on Monday is pushed again.
## 2026-09-26 - Plex links deployed; Label Design test push live; review items on the board

### Deployed
- **`deploy/2026-09-26T2119Z`** (from `main` @ `e4436b9`, run from a Mac):
  `0 to add, 4 to change, 0 to destroy`. Covered the prod and test
  `label_design` configs, `label_design_view.sql`, and `PLEX_WEB_HOST` on
  `plex-etl-label-design-push-test`.
- **Image `etl:1b4e00e`** (Cloud Build `b4f28a13`, all 6 steps SUCCESS).
- **Verified:** `Report 'label_design_test' loaded: 13 extraction(s)`, the
  view recreated, and the push logged `13/13 mapped columns found`.

### Changed
- **`scripts/label_design_test_data.py`: test lines point at real Plex test
  parts** (the newest 93… parts with a revision). The Plex Part URL now opens
  a real page. `--delete` still matches only the 991… keys and the
  `ZZTEST-LD-` order prefix, never `Part_Key`.

### Test data
- Replaced the 2026-09-24 `ZZTEST-LD-` Monday items, which had no links, with
  7 new ones (13142802946 … 13142802950). Read back from Monday, the link
  values are right, e.g. `93111-00VOXNU-1 Rev 00` →
  `…/ViewForm?…PartKey=10658234&PartNo=93111-00VOXNU-1&Revision=Rev%2000`.
- **Open items:** D1 and L1 closed. L1 is now the review of these items.
- **Prod web host confirmed: `vox.on.plex.com`** (Emilio). The 2026-09-25
  entry below called it unverified; `push.py`'s `PlexProd` default was
  already correct.
- **Label Design decisions:** the team uses "Plex Import" permanently, so the
  Design & QA board and Monday licence item are closed. The prod push will
  target "Plex Import", with test repointed to a sandbox board before 19 Oct.
  Part attributes won't be sent to Monday; they stay on the part in Plex.

## 2026-09-25 (dev-label-design) - Deploying from a second machine

### Added
- **macOS checksums in `terraform/.terraform.lock.hcl`** (`darwin_arm64`,
  2 lines). The provider versions are unchanged. Without them a Mac's first
  `terraform init` dirties the tree, and the deploy guard refuses.
- **CONTRIBUTING.md / README: how to deploy from another machine.** Restore
  tfvars from `gs://voxdatalake-terraform-state/plex-to-big-query/terraform.tfvars.backup`,
  check it isn't stale, and set up ADC and a `python` on `PATH` for the
  guard. Done for the first time today: the backup (2026-09-22) matched
  every value checked in the live state.

### Fixed
- **`scripts/deploy_preflight.sh` was committed without its executable bit**
  (mode `100644`, probably from Windows, which has no such bit). On macOS and
  Linux, `deploy.sh` stopped at `Permission denied`. It is now `100755`, like
  the other scripts.

## 2026-09-25 (dev-label-design) - Plex Part URL and PO URL on the Monday push

### Added
- **Two Monday link columns from the Label Design push:** "Plex Part URL"
  (`/Engineering/Part/ViewForm?…PartKey=&PartNo=&Revision=`) and "PO URL"
  (`/SalesAndCRM/OrderEntry/ViewOrderForm?POKey=`).
  - `label_design_view.sql` now outputs `po_key`, `part_key`, `part_no`,
    `part_revision`. The last two come from a new `raw_Part_v_Part` join.
  - `Part_v_Part` is now extracted by `label_design` (prod + test configs,
    13 extractions each). That keeps parts created the same morning
    linkable, rather than waiting for the overnight `sales_orders` refresh.
  - `push.py` builds the URLs, with the host taken from `PLEX_WEB_HOST`
    (set to `vox.test.on.plex.com` on the test job; defaults to
    `vox.on.plex.com` for `PlexProd` — unverified).
  - The columns are matched by title and type `link`. They must be added
    to "Plex Import" (18432111755) by hand; until then the push logs them
    as missing and carries on.

## 2026-09-25 (dev) - One open-items list; deploy.sh cleans up after itself

### Added
- **`docs/OPEN_ITEMS.md`:** every open item across Deploy, Scorecard and
  Label Design, with owner and next step. Linked from the README and
  CLAUDE.md. Items are deleted when they close; the history stays in this
  file.

### Fixed
- **`scripts/deploy.sh` left `deploy.tfplan` / `deploy.plan.json` behind**
  when it was stopped at the confirmation prompt. The tree then stayed dirty,
  so the deploy guard refused every later plan (seen 2026-09-25, when a run
  was declined).
  - A `trap … EXIT` now removes both however the script ends.
  - Both files are gitignored.
  - Nothing had been applied by that run: no `deploy/` tag exists.

### Found - what the next deploy proposes
PR #3 brought `2eff172` into `main`, so a plan now shows **3 to add, 3 to
change**:
- **added:** the `monday-api-key` secret, plus the
  `plex-etl-label-design-push-test` job and scheduler;
- **changed:** `label_design_view.sql` (the BDM sales-rep fields), plus two
  comment-only SQL files.

The scheduled push job fails until its secret version and a new image
exist. That decision is `docs/OPEN_ITEMS.md` D1 / L1.

## 2026-09-25 (dev) - Terraform lock file records the deploy guard's provider

`terraform/.terraform.lock.hcl` gains `hashicorp/external` 2.4.2, the
provider behind `data "external" "deploy_guard"`. `hashicorp/google` is
unchanged at 5.45.2.

The file had been tracked since the first apply, but `.gitignore` also
listed it. That made it look disposable, so any `terraform init` left the
primary folder dirty and the deploy guard refused. It is now committed on
purpose, and the misleading ignore line is replaced with a note.

## 2026-09-25 (docs) - Documentation reviewed end to end for the new workflow

A read-only audit of every doc in the repo (verdicts per file) drove the
fixes.

### Changed
- **The deploy docs no longer teach the mechanism behind the 2026-09-22
  rollback.**
  - **What they used to say:** CHEATSHEET, OPERATIONS and a comment in
    `terraform/main.tf` told people to `gcloud storage cp` YAML/SQL straight
    into the prod GCS paths "with no deployment".
  - **What they say now:** iterate on YAML in `test/` only. SQL objects are
    shared by prod and test, so iterate on SQL with dry-run queries or the
    ScorecardSandbox. Everything lands through a dev branch → `main` →
    `./scripts/deploy.sh`.
  - The `main.tf` comment also wrongly claimed Terraform manages only the
    initial copy of each object.
- **Every engineering guide:**
  - Counts corrected: 13 pipelines / 26 jobs / 52 schedulers / 68 views, not
    8/16 or 12/24.
  - Legacy `plex-etl` / `plex-daily-sync` names replaced.
  - Bare `terraform apply` replaced by `deploy.sh`, except in genuine
    bootstrap and recovery steps, which now explain the guard.
  - `-auto-approve` advice removed.
  - `SHORT_SHA` stated as manual for local builds.
  - EMAIL_SCHEDULE rebuilt from `main.tf`, including Label Design.
  - Incremental sync documented as not implemented (no `WRITE_APPEND` /
    `get_last_sync` exists).
  - Each reviewed doc carries "Last reviewed: 2026-09-25".
- **`terraform/terraform.tfvars.example`** still set the pre-2026-09-04 job
  and scheduler names. Cloud Run names are immutable, so a fresh setup copied
  from it would have **destroyed and recreated** the Sales Orders jobs under
  the old names. It now matches `variables.tf`; the live `terraform.tfvars`
  was already correct.
- **Archived to `docs/archive/`** (history, with banners):
  `CODE_REVIEW_2026-07-14.md`, `APPLY_DRIVER_LICENSE.md` (licensed
  2026-08-24) and `NETSUITE_PARITY_OPEN_ITEMS.md`. Links in 21 files are
  repointed; none are broken. Two of those links sit in comments in
  `sales_orders_pending_approval_by_rep_view.sql` and
  `sales_orders_rush_open_view.sql`, so the next deploy re-uploads them with
  comment-only changes.
- CHEATSHEET, README, CONTRIBUTING and the report docs were committed
  separately today (see `git log`).

### Found - the 9:45 PM retry has never produced a run
`job_run_log` holds **zero** `run_mode = 'retry'` rows since logging began
(2026-07-21). Over the same period there were 1 failed and 9 partial prod
runs, and 22 failed and 30 partial test runs. So either:
- the retry schedulers never fire; or
- the retry path exits without logging; or
- retries always find "already ran today".

Separately, the retry's "today" is the UTC date while the schedules are
Mountain. That could make it misjudge jobs that run after 9:50 PM, but the
empty log shows it is not re-running them.

**Not diagnosed yet:** checking the retry schedulers and executions needs
`gcloud`, which was behind the reauthentication wall. It's a real gap: the
failure-retry safety net described in OPERATIONS may not be doing anything.
## 2026-09-25 (label design) - Run the Label Design sync on demand from a web app

### Added - `deploy/label_design_trigger/` (Apps Script web app)
A one-button page that starts the Label Design Cloud Run job, so the team can
refresh `label_design_report` without waiting for 09:30 / 13:30. It also
shows the last five executions with log links, and who started what.

- **Test job first.** `JOB_NAME=plex-etl-label-design-test`. Promoting to
  prod is one Script Property change, and the page badge turns red.
- **Runs as the deployer, gated by an `ALLOWED_EMAILS` allowlist.** Nobody
  else needs GCP permissions; everyone else gets view-only.
- **It refuses** while an execution is running, and within
  `COOLDOWN_MINUTES` (default 10) of the last start. A script lock
  serialises simultaneous clicks.
- **Every start, refusal and error** is kept in `RUN_LOG` and shown on the
  page.
- **Checked against the live Cloud Run v2 API before commit:**
  - The executions list returns `startTime` / `completionTime` /
    `succeededCount`, as read.
  - `POST …/jobs/plex-etl-label-design-test:run` returns the new execution
    in `metadata.name` (`plex-etl-label-design-test-w5kvn`, an ordinary test
    sync).
- **It only starts the existing job.** Nothing Terraform-managed changes.
  Setup and promotion steps are in its README.

First feature built through the new flow: made in `ptbq-label-design` on
`dev-label-design`, committed past the hooks, and merged to `main` by PR.

## 2026-09-25 (dev) - Locks: a folder per project, commit/push hooks, a deploy guard inside Terraform

Three things went wrong on 2026-09-24:
- two sessions shared one working tree;
- a whole day of Label Design work sat uncommitted on `dev-scorecard`;
- an apply from `dev-scorecard` had already rolled back a Label Design fix
  in prod (2026-09-22) without anyone noticing for two days.

The 2026-09-17 setup relied on people remembering a preflight script. These
locks don't.

### Added
- **A git worktree per project.**
  - The folders are `ptbq-scorecard`, `ptbq-sandbox`, `ptbq-label-design`
    and `ptbq-dev`, next to the primary `plex-to-big-query` folder, which
    stays on `main`.
  - Git refuses to check one branch out twice.
  - Five `*.code-workspace` files open these folders, one per project plus
    main (deploy) and dev (shared), each with a coloured title bar.
  - Replaces the two workspace files that both opened `"."`, which is how
    two sessions ended up in one tree.
- **`.githooks/`** (pre-commit, pre-push, logic in `hooks.py`), installed by
  `scripts/install_hooks.sh` via `core.hooksPath` (covers every worktree).
  Each block has a named, printed, one-command override. They block:
  - a commit in a folder whose branch was switched;
  - non-merge commits on `main`;
  - another project's files on a project branch, or one commit mixing
    projects;
  - `reports/` or `terraform/` changes without `CHANGELOG.md`;
  - prod/test YAML `plex_view:` counts that differ (the 2026-09-09
    incident);
  - pushing a dev branch into `main`, or a non-fast-forward push to it.

  Which file belongs to which project is defined once, in `hooks.py`.
  All blocks and the pass case were exercised against staged dummy changes
  in each folder before commit.
- **Deploy guard inside Terraform:** `data "external" "deploy_guard"` runs
  `scripts/tf_guard.py` on every plan and apply.
  - **It refuses** unless the run is in the primary folder, on `main`, with a
    clean tree, and `HEAD == origin/main`. It cannot be forgotten.
  - `TF_GUARD_OVERRIDE="why"` allows a read-only plan elsewhere.
  - Needs the `hashicorp/external` provider (`terraform init -upgrade` once).
  - Tested: it refuses from `ptbq-dev` on all three counts, passes from
    `main`, and passes with the override.
- **`scripts/deploy.sh`**, the one way to apply:
  1. preflight, then fetch, and require equality with `origin/main`;
  2. `plan -out`;
  3. `scripts/plan_review.py`, which downloads every changed GCS object and
     separates real content changes from line-ending re-uploads, listed by
     project, and flags destroys;
  4. type the change count to confirm;
  5. apply exactly that plan;
  6. tag `deploy/<UTC time>` and push the tag.
- **`.gitattributes`:** LF for `reports/**`, `deploy/**`, `terraform/*.tf`
  and scripts. Checkouts become byte-identical to commits, so plans stop
  listing phantom changes (2026-09-24: 8 of 30). GCS objects uploaded as
  CRLF re-upload once, then settle.

### Changed
- `CONTRIBUTING.md`: the branch section is rewritten as folders, locks and
  the change → main → deploy → re-sync flow.
- `README.md` and `docs/OPERATIONS.md` Step 5 point at `deploy.sh`.
- `CLAUDE.md` gains a folders/locks section for sessions.

## 2026-09-25 (label design) - Restored the part-attribute pivot fix that a scorecard apply rolled back

### Fixed - `label_design_view.sql` in prod is the shipped version again
- **What was lost:** `80c6431` added `NULLIF(TRIM(pa.Value), '')` on every
  attribute, plus five new attribute columns. It was applied 2026-09-22 and
  overwritten about an hour later by an apply from `dev-scorecard` (GCS
  update 2026-09-23 00:18 UTC; see the 2026-09-24 (deploy) entry).
- **Merge:** `dev-label-design` up to `588fd2b` into `main` as `7563821`. The
  view is byte-identical to `588fd2b` and has all 10 `NULLIF` branches.
- **Dry-run before the apply**, against PlexTest (6 rows, `part_allergen`
  NULL rather than `''`) and PlexProd (0 rows):
  - It compiles on both.
  - Row counts match the live view and no column is dropped.
  - It adds `part_bottle_material`, `part_california_pdp`,
    `part_prop_65_requirement`, `part_trademark` and
    `part_material_classification`.
- **Plan:** 0 add / 1 change / 0 destroy, `label_design_view_sql` only.
- **Not included:** `2eff172`. Its push-job terraform needs the Monday API
  key secret version and a rebuilt image first.

## 2026-09-25 (deploy) - Scorecard view fixes applied and verified

### Deployed - `terraform apply` from `main` (`65eefcb`), 2026-09-25 01:10 UTC
The plan was 0 add / 30 change / 0 destroy: 22 content changes and 8
line-ending-only. A re-plan afterwards shows **No changes**.

**Verified on real PlexTest data after the test runs**, one view at a time:
all six test jobs succeeded and the logs show no failed view.
- **Sales rep:** 16 of 21 sale lines now resolve a rep (9 from the order,
  7 from the customer). All 21 were "(no rep assigned)" before.
- **Part group:** `Part_v_Part_Group` loaded 13 rows. The `sales_orders_test`
  job loaded 27 extractions, which matches `grep -c plex_view`. All 21 sale
  lines read "Capsule", where every one was NULL before.
- **Scrap:** the real rejected records (1,000 units) now count as scrap and
  rejects in production monthly, FPY and the packaging daily report. They
  read 0 before.
- **Open caps:** 2 jobs and 1,542,000 caps, up from 200,000. The job on
  Schedule Encapsulation now counts.
- **Disposition cost:** blanks split 26 open / 1 closed with the disposition
  missing / 1 closed with no material. **TAT** has work-day columns (2
  closed NCs). **Average daily usage:** the month in progress uses its 25
  days elapsed.
- **Returning 0, and correctly so:**
  - Deposit Review: no PlexTest order is in either Deposit Review status.
  - Inventory value: $0, because none of the 5 costed parts is on hand.
  - Deviation → NC: the only link row belongs to a deviation Plex has since
    deleted.

**Prod** switches as each pipeline next runs:
- Work Orders already did, at 01:20 UTC: the PlexProd views were recreated
  at 01:22 from the new SQL.
- Quality and Inventory run from 02:20 UTC the same night.
- Sales Orders ran at 01:00, just before the apply, so its fixes, and the
  new extraction, land at the next 01:00 UTC run.

Still not fixed in prod: the Label Design view rollback (2026-09-24
(deploy) entry). It needs `dev-label-design` merged to `main`.

## 2026-09-24 (deploy) - dev-sandbox merged to main; a Label Design rollback found in prod

### Found - prod has been running the pre-fix Label Design view since 2026-09-23 00:18 UTC
- **What was supposed to be live:** `80c6431` shipped the part-attribute
  pivot fix (`NULLIF(TRIM(pa.Value), '')` on all ten attributes) to prod on
  2026-09-22 from `dev-label-design`.
- **What happened:** an apply from `dev-scorecard` that evening, a branch
  that never had the commit, rewrote `gs://…/sql/label_design_view.sql` with
  the old view.
- **Evidence:** the object's update time is 2026-09-23 00:18 UTC. It matches
  `dev-scorecard`'s copy byte for byte, and has 0 of the fix's 10 `NULLIF`
  branches.
- **Why nothing caught it:** the view still builds; it just emits `''`
  instead of NULL again.
- **NOT fixed by this deploy.** Merging the Label Design commits into `main`
  is a decision for that workstream. Until it happens, every apply from
  `main` keeps the old view. `2eff172` (the push job) must not go with it
  until its secret version and image exist.

### Deploy - `main` = `dev-sandbox` (merge `3de2121`)
`terraform plan` from `main`: 0 to add, 30 to change, 0 to destroy.
- **22 are real content changes:** the view fixes dated 2026-09-24 above,
  plus both `sales_orders` configs, which gain the `Part_v_Part_Group`
  extraction.
- **8 are line-ending only:** the Label Design, Part On-Hand and Quality NC
  configs, and two views. GCS holds a mix of LF and CRLF uploads. Each
  object was verified by downloading it and comparing with `\r\n`
  normalised; the check is a short Python loop over `terraform plan`'s
  object list, comparing `gcloud storage cp` output with each resource's
  `source`.

### Docs
Status notes added to `reports-list/{production,sales,quality}.md` and the
four `spreadsheets/*_daily_report.md` trackers. CLAUDE.md "Known friction"
now records the cross-branch rollback and the line-ending plan noise.

## 2026-09-24 (scorecard) - Fixed: inventory value, part groups, daily usage, cycle count, open caps

### Fixed - found by the scorecard sandbox (not deployed; reaches prod on the next apply after merge)
- **Inventory value read about $77 for the whole building.**
  - **Before:** `inventory_valuation_summary_view.sql` summed per-unit
    standard costs with no quantity, added every operation's cost for a part,
    and took the cost model from the snapshot (NULL on real rows).
  - **Now:** value = on-hand quantity (`part_on_hand_inventory_report`) ×
    unit cost. The unit cost is the part's latest cost rows at its
    highest-costed operation (costs are cumulative through the routing),
    summed across the cost sub-types. The cost model comes from the history
    rows. Plex's snapshot pointer table is used when populated, otherwise the
    cost history on or before the snapshot date.
  - **In the sandbox:** $76.65 → $2,760,901.76, matching an independent
    on-hand × latest-cost query to the cent.
  - **Limitation:** `Part_v_Snapshot` has no quantity, so only the current
    snapshot is valued. There is no month-end trend yet.
- **Revenue by part group was always one "(no group)" bar.**
  - **Before:** four views joined `Part_Group_Key` to
    `Part_v_Part_Product_Group`, which is empty in test and prod.
  - **Now:** the real lookup, `Part_v_Part_Group` (13 groups: Capsule,
    Label, Powder, …), is extracted in both `sales_orders` YAMLs (27
    `plex_view:` each). `shipping_revenue_report`, `sales_mtd_by_status_change`,
    `sales_orders` and `sales_orders_open` join it.
  - Every group key on the parts resolves. Sandbox August revenue: Capsule
    $3.8M, Label $0.45M, Powder $0.37M.
  - **Group names appear in PlexTest/PlexProd only after the next apply +
    Sales Orders run.**
- **Average daily usage understated the month in progress.**
  - **Before:** it divided by all the month's days.
  - **Now:** it divides by days elapsed, and adds `days_in_period`,
    `is_month_in_progress` and `unit`.
- **Cycle count accuracy was weighted per count.**
  - **Now:** each location is judged once a month, on its latest count;
    `locations_counted` is the denominator; `recounted_locations` is added.
- **Open caps missed "Schedule Encapsulation".**
  - **Before:** it filtered by work-centre name. A real open job (1.34M caps)
    sits on that work centre.
  - **Now:** it filters by `Workcenter_Group = 'Encapsulating'`, like Open
    Bottles.

Report docs updated for each view. `docs/reports/part_cycle_count_report.md`
has never existed, which is a gap against the report-doc convention.

### Changed - `scripts/scorecard_sandbox/build.py`
A table first extracted after `build.SNAPSHOT` (`raw_Part_v_Part_Group`) has
no time-travel version, so it is now copied as it is now, and the build says
so. The sandbox's copy holds the 13 real rows pulled from the Plex test host.

## 2026-09-24 (scorecard) - Fixed: deviations' linked NC, TAT in work days, disposition-cost flags

### Fixed - found by the scorecard sandbox (not deployed; reaches prod on the next apply after merge)
- **`quality_deviation_view.sql`: the linked NC never showed.**
  - **Before:** `problem_links` joined the classic `Quality_v_Problem`, which
    is permanently empty; this join was missed when the Quality reports
    moved to `Quality_v_Problem_2` on 2026-09-22.
  - **Now:** it reads `Problem_2`. Verified: the real link row (problem key
    117294) is Problem_2's NC #21. Sandbox: 49 of 151 deviations now show
    their NC, up from 0.
  - **Added** `deviation_month`, by add date, so the tile needn't choose
    between add date and effective date.
- **`quality_turnaround_time_view.sql`: TAT is counted in work days.**
  - **Before:** turnaround was `DATE_DIFF(DAY)` (calendar days), judged
    against Performance/Bonus standards that are work days.
  - **Now:** it adds `turnaround_work_days` (Mon–Fri) for both clocks, and
    the met/missed flags use it. The calendar columns are unchanged.
  - There is no holiday table, so holidays count as work days.
- **`quality_disposition_cost_view.sql`:**
  - **`records_missing_cost`** only counted NULL, but an unfilled Plex Cost
    is 0.00 on every real record. It now counts NULL or 0 on Scrap/Rework.
  - **"(not yet dispositioned)"** was open and closed-without-material
    records together. It is now split into open / closed with no material /
    closed with the disposition missing (sandbox: 91 became 32 / 58 / 1).

Report docs updated for all three views.

## 2026-09-24 (scorecard) - Fixed: sales rep, scrap flag and Deposit Review in nine views

### Fixed - found by the scorecard sandbox, verified against real Plex rows
Each fix was proven in `ScorecardSandbox`, then compiled and run against real
PlexTest data. None of them is deployed yet: they reach prod on the next
`terraform apply` after `dev-sandbox` is merged.

- **Sales rep.** Affects `sales_mtd_by_status_change_view.sql`,
  `pipeline_plex_value_view.sql` and
  `sales_orders_pending_accounting_approval_view.sql`.
  - **Before:** they read the rep from `Sales_v_Order_Salesperson`, which Vox
    barely uses (one row in all of test, none in prod), so every sale read
    "(no rep assigned)".
  - **Now:** the rep resolves order `Inside_Sales` → customer `Assigned_To` →
    `Order_Salesperson`, the same as the Label Design view's `bdm`. The sales
    view adds `sales_rep_source`.
  - **In the sandbox:** 2,704 of 2,720 sale lines resolve a rep (2,559 from
    the order, 145 from the customer).
- **Scrap is `Rejected != 0`.** Affects the production monthly, FPY and encap,
  packaging, labeling and blending daily views.
  - **Before:** the views tested `= -1`, a change made 2026-08-23 on an
    assumed convention. The only real rejected record has `Rejected = 1`, so
    scrap, rejected quantity and DPMO read 0 from then until now. FPY was
    unaffected.
  - **Now:** `!= 0`, which holds for either value.
  - `docs/CHEATSHEET.md`'s boolean table no longer lists any column as
    confirmed `-1 = true`.
- **Deposit Review.** Affects
  `sales_orders_pending_accounting_approval_view.sql`.
  - **Before:** it matched `= 'DEPOSIT REVIEW'`, but Plex now has two
    "Deposit Review (…)" statuses (2587, 2656), so the tile was empty.
  - **Now:** `LIKE 'DEPOSIT REVIEW%'`.

Report docs updated for all nine views. The sandbox's `proposed_sql/`
overrides for these fixes are deleted now that the fixes live in
`reports/sql/`.

## 2026-09-24 (scorecard) - What the sandbox found: six view bugs and a stale-data trap

### Found - `docs/SCORECARD_SANDBOX_FINDINGS.md`
The sandbox built above found these problems. Each one was checked against
the real Plex record before it was written down. Tile-by-tile status and the
manual-input list for Jennilyn are in the doc.

1. **Every sale reads "(no rep assigned)".** The sales, pipeline and
   deposit-review views take the rep from `Sales_v_Order_Salesperson`: one
   row in all of test, none in prod. Vox records it on the order
   (`Inside_Sales`) and the customer (`Assigned_To`), as the Label Design view
   found today.
2. **Scrap, rejected qty and DPMO are always 0.** The views count
   `Rejected = -1` (an assumed convention, 2026-08-23); the only real rejected
   record has `Rejected = 1`. FPY is unaffected.
3. **Orders pending accounting approval is empty.** It matches
   `= 'DEPOSIT REVIEW'`, and Plex now has two "Deposit Review (…)" statuses.
4. **Inventory value reads about $77.** The valuation view sums per-unit
   standard costs with no quantity.
5. **Deviations never show their linked NC.** The view joins the classic
   Problem table, which is always empty.
6. **Revenue by part group is a single "(no group)" bar.** The group lookup
   table is empty in test and prod, though parts carry a group key.

Also:
- TAT counts calendar days against work-day standards.
- Average daily usage understates the current month.
- The ETL keeps yesterday's rows whenever Plex returns 0, so a tile whose
  data genuinely empties shows stale figures silently.

### Added - `scripts/scorecard_sandbox/proposed_sql/` (sandbox only, NOT deployed)
Fixes for 1–3, used by the sandbox build only, which prints a ⚠ line for
each so nobody mistakes them for production behaviour:
- rep resolution: order, then customer, then salesperson;
- `LIKE 'DEPOSIT REVIEW%'`;
- scrap counted as `Rejected != 0`.

Editing `reports/sql/` was deliberately left for Emilio's decision, since it
deploys to prod on the next `terraform apply`. 4–6 have no fix written yet.

## 2026-09-24 (scorecard) - Scorecard sandbox: a full simulated year to design Looker Studio against

### Added - `scripts/scorecard_sandbox/` and dataset `voxdatalake.ScorecardSandbox`
PlexProd is empty until cutover, and PlexTest had one thin month and is
overwritten nightly, so no scorecard tile could be designed against real
shapes. `python scripts/scorecard_sandbox/build.py` (about 7.5 min) builds a
dataset the ETL never writes:
- all 35 tile views, created from the same `reports/sql/` files;
- the 53 base tables under them;
- a coherent history from 1 Jan 2026 to the build day.

All 35 views plus `safety_incidents` return data, most spanning 9–11 months.
**Not real business data:** document numbers are `SBX`-prefixed.

The rule it keeps (Emilio's): no random rows.
- Every synthetic Plex row is a clone of a real PlexTest row, going into the
  same `raw_*` table the ETL writes.
- Manual tiles read the manual-data app's own tables.
- Scale comes from the live scorecard (`scale.py`, cited):
  - sales $3.7–5.3M a month against real rep goals;
  - WIP $5.6M; In Shipping $0.95M;
  - production against the live goals (Encap 100M, Bottling 1.5M,
    Labeling 700K);
  - FPY 90.6% / 99.88% / 99.2%;
  - open caps 219.7M; out of stock 6; cycle count accuracy 98.7%.
- Costs exist only in the sandbox, derived from real prices and cost ratios.

Built from PlexTest **as of 2026-09-23 12:00 UTC via time travel**
(`build.SNAPSHOT`). Live PlexTest joined nothing: 0 of 2,119 customer part
prices matched a customer part after the tenant was cut back from 182
customers to 24. `snapshot_check.py` scores any instant by the joins the
views depend on.

Five generators, each owning disjoint tables:
- `manual`: goals, safety;
- `sales`: orders through invoices;
- `production`: jobs, ops, production log;
- `quality`: NCs, deviations;
- `inventory`: containers, movements, cycle counts, standard costs.

Full design in `scripts/scorecard_sandbox/README.md`, including the few
tables with no real row to clone and how each was handled. Supersedes
`scripts/scorecard_test_data.py` for design work (the build strips that
injector's rows).

## 2026-09-24 (label design) - Sales Rep from Plex's BDM fields; part number to "Item"

### Changed - `label_design_view.sql`: three new columns, `bdm` feeds Monday
All of Ashley's test orders arrived with a blank Sales Rep. The view read it
from `Sales_v_Order_Salesperson`, which Plex barely uses (**one row in all of
test**, and with `Sort_Order = 0`, which the view's `= 1` filter skips as
well). The rep actually sits in Plex's "BDM" field group:
- `sales_rep_inside` ← `Sales_v_PO.Inside_Sales` ("Inside Salesperson"),
  set on every order she entered from SO 4 on.
- `customer_account_rep` ← `Common_v_Customer.Assigned_To` ("Assigned To"),
  set on 16 of 24 test customers, but not Meo Nutrition or Nature's Therapeia.
- `bdm` = COALESCE(order, customer, `sales_rep_primary`).

Both source columns come from tables the pipeline already extracts, so no
new extraction is needed. All 6 of her rows now resolve (Janet Pacheco,
Landen Epperson, Ashley Quintana). **The view was recreated directly in
PlexTest for testing. Prod and the GCS copy update on `terraform apply`**
(`label_design_view_sql`). Until then, a scheduled ETL run puts the old SQL
back.

### Changed - push: Sales Rep ← `bdm`; new mapping Item ← `customer_part_no`
"Item" is the text column next to Design File, where Design & QA keeps the
product. It is not the item name column, which there holds the team-assigned
label code (`CL3822`, `s6191`). The 13 items already on `18432111755` were
backfilled in place (Item on all 13; Sales Rep on Ashley's 6). A follow-up
dry run showed 0 new rows.

## 2026-09-24 (label design) - Plex → Monday push job, with tracked test data

### Added - `label_design_service/push.py` + `monday.py`
The standalone push decided on 2026-09-15, replacing the Sheet + Apps Script
hop. It reads `label_design_report` and creates one Monday item per new order
+ part in a "New from Plex" group (created if missing). Items are named after
the label SKU and fill Customer Name, Date, Description, Sales Order, Memo,
Reason Code, Email, Phone Number, Sales Rep (status) and LCR. Columns are
found by **title and type at runtime**, not id, so the same code works on any
board shaped like Design & QA.
- **Dedupe:** LCR = first 12 hex chars of SHA-256(`dedupe_key`), written
  inside `create_item`, so a run that crashes right after creating an item
  still leaves the mark behind. The audit table is checked too.
- **Audit:** every attempt goes into `<dataset>.label_design_push_log` (created
  on first run, written with DML so test rows are deletable at once).
- **Alarm:** more than `MAX_NEW_ITEMS` (60) new rows means the keys broke.
  Nothing is pushed and the job exits 2.
- Reason Codes are written by **label text** (`REASON_CODE_LABELS`, added to
  `reason_code.py`), not index, since index numbers are per-board.

### Added - `scripts/label_design_test_data.py` (`--inject` / `--status` / `--delete`)
Plex test has no release in Label Design, so the view is empty. This injects 7
marked lines (6 orders; one per Reason Code, one note with no code, one order
with two parts) into the PlexTest raw tables. The marks: keys in
[991000000, 992000000), clear of the scorecard injector's 990000000 range, and
order numbers starting `ZZTEST-LD-`. `--delete` removes the BigQuery rows, the
Monday items (found by Sales Order text) and their audit rows. PlexTest only.

### Verified
Injected 7 lines → all 7 visible in `PlexTest.label_design_report` → push
created 7 items on `18432111755`, read back column by column, with no new
status labels created → **an immediate second run created 0** (7 already on
the board). The test items are still on the board for Ashley.

**Then on Ashley's own Plex-test orders**, entered 10:12–11:06 MT after the
9:40 ETL: re-ran `plex-etl-label-design-test` and the view returned 6 rows
(SO 9 ×2, SO 11 ×3, SO 13). The push created 6 items with the right Reason
Code from each bare-digit note. Worth raising with her:
- SO 11 has part 93005-04VOXNU-0 on 3 lines with notes 2/4/1. The view
  collapses order + part to one row (`release_count = 3`), so only code 2
  reached Monday.
- SO 6 and SO 14 are Label Design releases on **Quote** orders, so the view
  leaves them out.
- None of her orders has a sales rep, and no test part has a description.
- She also added a new release status, **Blanket** (3639), which the view
  ignores.

### Added - Terraform (plan: 3 to add, 0 to change) — NOT YET APPLIED
`google_secret_manager_secret.monday_api_key`, Cloud Run job
`plex-etl-label-design-push-test` (same image, `args = python -m
label_design_service.push`, PlexTest → 18432111755, `max_retries = 0`) and
scheduler `plex-label-design-push-sync-test` at 10:10 / 14:10, 30 min after
the test ETL. No prod job yet: prod has no Label Design releases before the
19 Oct cutover, and the prod target board isn't decided.
`Dockerfile` now copies `label_design_service/`; the job was added to
`_ALL_JOBS` in `deploy/cloudbuild.yaml`.

### Found - Design & QA's "Waiting on Customer" is Monday's default slot
Design Status uses index 5 for "Waiting on Customer". Index 5 is where Monday
puts any new item with no status, so every item created without one (the
push, CSV imports, hand-made items) starts as "Waiting on Customer". This is
a board setting, not something the push writes.

## 2026-09-24 (label design) - Design & QA history copied onto the new "Plex Import" board for Ashley

### Added - `scripts/copy_monday_board.py`
Copies a Monday board's columns, groups **and items** onto another board
(`replicate_board_columns.py` copies structure only). `--wipe-target` clears
the target first. Status labels keep their source index numbers so colours
match; labels beyond Monday's ~20-per-`create_column` cap are added as items
are written (`create_labels_if_missing`). Formula columns are recreated with
their `{column_id}` references remapped. If one value makes Monday reject an
item, the item is created bare and its values are set one column at a time,
so only the bad value is lost.

### Changed - board `18432111755` ("Plex Import", workspace "blank landing page")
Wiped (5 placeholder items, 3 default columns, 2 default groups), then filled
from Design & QA (`18395121955`): 59 columns, 16 groups, 183 items. Checked
cell by cell against the source afterwards (~9,800 cells). Two gaps and one
caveat:
- **Files not copied**: 1,071 attachments (~3 GB) on 176 items. The API
  can't copy files by value; they'd need to be downloaded and re-uploaded.
- **One value lost**: CL3698's Sales Rep (Tanner Wach). Monday refuses to
  assign that user, who is no longer visible to the account and is most
  likely deactivated.
- **Point-in-time copy**: Design & QA was being edited during the run
  (CL2669, S3855 changed and s7209 deleted after the copy). Nothing syncs
  the two boards.

`MONDAY_API_KEY` (Jennette Boone) **can write to this board**, unlike the
old Plex Import Board `18430735110`, which still 403s on a seat-type
restriction. Added to `.env` as `MONDAY_BOARD_PLEX_IMPORT_V2`.
## 2026-09-22 (board) - the Migration Board rebuilt for someone who has never opened BigQuery

### Changed - the board is generated from `scripts/board/`, not hand-edited
`board_data.py` holds the content, `build_board.py` the layout. The split is
the point: the content changes weekly, the design does not, and every previous
update was a patch script in a scratchpad that nobody else could re-run.

Published to the **same URL** as always (v25). Jennilyn and others hold that
link.

### Changed - written in plain English, front to back
Emilio's ask, and a fair one: the jargon had become a barrier to reading our
own status page. Every tile now leads with **the question it answers** rather
than the view that answers it, and each card shows the whole migration in one
line - **the source feeding it today, then the Plex view replacing it**.

Three things are new:

- **A 30-term glossary with search**, each entry saying what a term means and
  then *why it matters here* - which is where the traps actually live.
  `Encapsulating` vs "Encapsulation", Scrap vs Destroy, Sales vs Revenue, why
  no goal can come out of an ERP.
- **Today's source, with the audit's own verdict on it.** Taken from
  `score-card-reference/Vox_Scorecard_Data_Catalog.md`: of 26 sources, five are
  **broken** and ten **flagged** today. `Production_Daily` feeds 21 charts;
  `vw_shipping_daily_snapshot` feeds 7 and is broken. Knowing what we are
  replacing is half the argument for replacing it.
- **Real vs test data, marked per tile.** After the injector ran, several tiles
  carry rows that are ours, not Vox's. A test figure presented as a business
  figure is worse than a blank tile, so each card says which it is.

### Removed - the progress bar and the andon board
Both counted views rather than readiness, and both encouraged reading a number
instead of the question under it. What replaced them: three "start here" cards
that say what is happening, how to read a tile, and what real-vs-test means.

## 2026-09-22 (test data) - prove the tiles, and one view that was never empty

### Added - `scripts/scorecard_test_data.py`, inject and delete on demand
A blank tile has two causes that look identical from a dashboard: the view is
wrong, or the tenant has nothing of that kind. This puts rows underneath so the
two can be told apart. `--inject`, `--delete`, `--status`, `--recipes`,
`--days`; five recipes (production, shipping, cycle_count, activity, safety).

**The rows are deliberately not realistic** - shaped to satisfy the views, not
to resemble the business - and the script says so in its own output.

**Removal is guaranteed twice over**, because a cleanup that depends on a
record of what was written fails exactly when it matters: every row carries a
marker (integer keys from 990000000, text keys prefixed `ZZTEST`) and
`--delete` runs those predicates rather than reading the manifest, so it works
from a machine that has never injected anything. The manifest backs `--status`
only. The nightly tenant wipe is a third net. **It refuses to run against
PlexProd** - not a flag, not an override.

Two bugs in its own first run, both fixed and both worth the note: the manifest
INSERT was built by f-string and broke on a predicate containing `LIKE '99%'`
(quotes now escaped like any other literal), and the production recipe took
*every* work centre in the tenant - 836 rows to prove what 171 proves.

### Fixed - `part_cycle_count_report` was UNQUERYABLE, not empty
It cast `Cycle_Inventory_Date` - INT64 nanoseconds - straight to TIMESTAMP.
BigQuery rejects that cast pair outright, and SAFE_CAST does not rescue an
illegal cast, only a failed parse, so **the view failed to parse and every
query against it errored**. It was written while the raw table was still
all-STRING (autodetected at 0 rows) and broke silently the moment real typed
rows landed - the same 2026-08-23 typing change that fixed other things.

It had been recorded as "0 rows - nothing counted yet on the tenant". A status
check that reports row counts cannot tell those apart, which is exactly why the
injector earns its keep. Now returns real figures: **9 locations, 56 items,
82.1% accuracy** on injected counts.

### Verified after injection
`shipping_daily` 1 to 14 - `shipping_revenue` 5 to 19 -
`shipping_pending_revenue` **0 to 4** - `production_monthly_by_workcenter_group`
1 to 9 - `production_vs_goal` 1 to 9 - `quality_fpy_by_area_month` 1 to 9 -
`inventory_avg_daily_usage` **0 to 1** - `part_cycle_count` **ERROR to 1**.

Left uncovered on purpose: `inventory_valuation_total_report` (needs three
joined cost tables, and a fabricated cost is the one number here that would
mislead rather than prove) and Quality (22 real records already).

## 2026-09-22 (goals) — one goals pipeline, not two

### Changed — the three vs-goal reports read the resolver; the `v2_` copies are gone
There were two of everything: `revenue_vs_goal_report` read the legacy
`scorecard_goals` table, and a generated `v2_revenue_vs_goal_report` read the
resolver — same for sales and production. Six views, two goal sources, one
resolver, and an Apps Script feeding each table. That shape was right while
Looker Studio migrated one tile at a time, and stopped being right once there
was nothing left to migrate.

Now: the three original reports read `scorecard_goals_resolved` (renamed from
`v2_scorecard_goals_resolved`), the three `v2_` copies are deleted from every
config, and **nothing reads a goal table directly** — the "newest edit wins"
dedupe lives in exactly one place.

**This is a fix as well as a simplification.** `sales_vs_goal_report` and
`revenue_vs_goal_report` had been reading the legacy table only, so a goal
entered in the web app did not reach them at all — you had to know to look at
the `v2_` copy instead. Verified after the change in PlexTest: the resolver
returns **80 goals — 12 from the app, 68 from the legacy table**, and
`revenue_vs_goal_report` now shows the app's revenue goal where it previously
showed none.

### Removed — `deploy/goals_sheet_to_bigquery.gs` and `scripts/gen_v2_goal_views.py`
The legacy sheet-to-BigQuery writer and the generator that produced the `v2_`
copies. Neither has a job any more.

⚠ **Deleting the file does not stop the deployed Apps Script.** The old
project still has to be disabled by hand, or it will keep truncating
`scorecard_goals` on its schedule.

### Added — `importLegacyGoals()` in the manual-data app
The one manual step that finishes this. `scorecard_goals` still holds **68 real
sales rep-month goals — the only copy** — and they cannot be moved by writing
to BigQuery, because `scorecard_goals_app` is rebuilt from its sheet on every
push. So the import goes through the sheet: it reads the legacy table, appends
every row to the app's goals tab marked with its origin, **skips keys the app
already has** so a since-edited goal is never overwritten, and pushes once at
the end rather than per row.

Afterwards: confirm `goal_source = 'sheet'` returns 0 rows, then the legacy
branch can be deleted from the resolver and `scorecard_goals` dropped. Until
then that table stays.

### Still to do by hand
- **Drop the four orphaned `v2_*` views** in both datasets — they are out of
  every config so nothing refreshes them, but they still exist. The local
  permission classifier blocked the DROP.
- Run `importLegacyGoals()`, then disable the old Apps Script project.

## 2026-09-22 (last) — turnaround standards get a table, sales reps get a roster

### Added — `turnaround_standards`, in both datasets
Created by hand in `PlexTest` and `PlexProd`; **not** Terraform-managed and
**not** written by the ETL, the same arrangement as `scorecard_goals` and for
the same reason. Jennilyn edits it directly in BigQuery.

This is the other half of dropping the web-app tab earlier today: the
standards needed a home, and a form was the wrong one for numbers that change
about never. A table she can edit is the right shape.

⚠ **It must exist or `quality_turnaround_time_report` fails to create**, which
looks like a broken report rather than a missing dependency — the exact trap
`scorecard_goals` sets for the three vs-goal views. An EMPTY table is fine and
reads as `none set`. Rebuild DDL, how to add a standard, and the two things to
get right: `docs/reports/turnaround_standards.md`.

### Changed — turnaround time measures each record against its standard
`quality_turnaround_time_report` gains `stock_type`,
`performance_standard_days`, `bonus_standard_days`, `standard_source`,
`met_performance_standard` and `met_bonus_standard`.

Three decisions worth keeping:
- **A standard is chosen by WHEN the problem happened**, not by which row is
  newest. A change is made by adding a row, and the newest row effective on or
  before that record's month wins — so a standard starting in December is
  correctly not applied to a September problem.
- **There is a catch-all.** 12 of 22 live NC records have no part, and
  therefore no stock type; without a blank-stock_type row they would get no
  standard at all. `standard_source` says `stock type` or `catch-all`, so a
  fallback number is never mistaken for a type-specific one.
- **Met/missed is NULL, not false**, while a record is open or no standard is
  set. "We don't know yet" and "missed it" are different answers.

Proven end to end in `PlexTest` with three PLACEHOLDER rows (clearly labelled,
to be deleted when the real figures arrive): record 9 takes the catch-all
30/15 and meets both; record 2 takes the `Raw Materials` 7/3, meets
performance at 5 days and **misses bonus** — so the flags discriminate rather
than always agreeing. `PlexProd` left empty on purpose.

⚠ **`stock_type` assumes the sheet's "Item Stock Type" means Plex's
`Part_Type`** (Components, Raw Materials, Semi-Finished Goods, Finished Goods,
WIP, Supply, Inspection). Closest thing on the part master — there is no
`Stock_Type` column — but unconfirmed against the sheet.

### Added — `sales_reps_report`, and the goals dropdown now reads it
The manual-data app built its sales-rep list from `DISTINCT sales_rep FROM
sales_mtd_summary_report` — reps who already sold something **this month**. A
new or quiet rep never appeared, so they could not be given a goal, which is
exactly where a goal matters most.

Now reads Plex's `Inside Sales` role roster (`Plexus_Control_v_Role` +
`Plexus_Control_v_User_Role`, added to both `sales_orders` configs — 26
extractions, 29 views each). Matched on the role **name**, not its key.

**Verified after deploying:** 13 reps, and **all 7 who carry a real goal today
are among them** — nobody is lost, six become reachable. Two findings fell out
of it: `Inside Sales` has `Commissionable = FALSE`, so that flag is NOT how Vox
marks a sales role and filtering on it would have returned nobody (it is
published rather than used); and one existing goal is scoped to the literal
string **"Sales Representative"**, which is not a person and matches nothing —
invisible while the dropdown only listed reps with sales, and somebody's to
clean up.

The loader falls back to the old source if the new view is not in the dataset
yet: an empty dropdown is worse than a short one.

### Deployed
`terraform apply` — 3 added, 3 changed, 2 destroyed; `plan` after it reports no
changes. Test jobs for both pipelines run and **every view verified by
querying it**, not by exit code. Prod views pick the new SQL up on tonight's
scheduled runs. The web app still needs Deploy > Manage deployments > New
version — nothing in Apps Script has shipped yet.

## 2026-09-22 (later) — Manual Data app reworked from the Sep-21 call

### Fixed — the app would have broken the goal views on its first real push
`COMMON_FIELDS` stamped every row with `submitted_by` / `submitted_at`. The
live `scorecard_goals_app` table carries **`updated_by` / `updated_at`**, and
`v2_scorecard_goals_resolved` both selects them and dedupes on
`ORDER BY updated_at DESC` — the "newest edit wins" rule the whole
append-only design rests on. Pushes are `WRITE_TRUNCATE` with an explicit
schema, so the first real save from this app would have replaced that table
with columns the resolver does not have, taking out `revenue_vs_goal`,
`sales_vs_goal` and `production_vs_goal` together.

Nothing had hit it yet only because nobody has entered a goal through the app.
Jennilyn's plan on the 2026-09-21 call was to start doing exactly that —
*"if we can get it connected in writing, we can put in our current goals and
then just go ahead and start using this"* — so this was about a week from
being discovered as three broken tiles. Renamed to match the table. Verified
against PlexTest 2026-09-22.

**If the sheet tabs already carry the old headers, re-run `setupSheets()` or
rename those two cells** — `appendToSheet_` maps values onto header names, so
a stale header writes blanks rather than failing.

### Removed — the Turnaround standards tab
Asked directly on the call: *"should we keep the tab for turnaround
standards?"* — *"I don't think we need it… they don't change those standards
very much."* This **reverses the 2026-09-11 decision** to move them into the
app with restricted edit access, so the reasoning is recorded rather than just
the outcome: a form earns its keep on numbers that change often enough that
chasing someone to edit a table is worse than giving them a form. These change
about never, and the edit-access worry that came with them — they are
bonus-bearing — is a cost rather than a benefit.

⚠ **Consequence, stated because it is easy to miss:** the standards now have
no home in BigQuery at all. `quality_turnaround_time_report` publishes
turnaround actuals with nothing to measure them against; the comparison stays
wherever the Monthly TAT Analysis sheet lives. The open "who may edit the
form" decision narrows to goals.

### Changed — goals split into three tabs, storage untouched
*"Maybe instead split out the production goals and the sales goals into two
separate tabs."* Done as **Sales goals / Production goals / Revenue goal**,
each pinning `metric` so the goal-type dropdown disappears — the tab is the
choice. Revenue keeps its own tab because it is company-wide by definition and
deliberately a different number from Sales; folding it into Sales would imply
they are the same thing.

**A presentation split only.** A dataset here is 1:1 with a sheet tab and a
BigQuery table, and pushes are `WRITE_TRUNCATE`, so three real datasets would
mean either three tables — breaking every view that reads
`scorecard_goals_app` — or three tabs racing to truncate one. "Recently
entered" filters to the pinned metric so each tab lists only its own rows.

### Added — each form shows what is already saved, above the fields
Pick a goal type, month and scope and the current value appears with who last
changed it; the incidents tab shows the most recent incident. Jennilyn's
reasoning is the design: *"if they're editing say a December goal, they're not
really going to have visibility into seeing what December's goal is in
BigQuery to know that it's right or wrong without asking me."*

Read-only, and it **never blocks a save** — a failed lookup hides the panel and
the form still works. "Nothing saved yet" is its own message rather than a
blank, because on a safety log an empty answer means something specific.

### Still open from the same call
- **Which roster defines "sales rep"** for the goals dropdown. It reads
  `DISTINCT sales_rep` from `sales_mtd_summary_report`, so a rep with no
  qualifying sale this month never appears. Plex's `Inside Sales` role
  (Role_Key 55369) holds all 7 reps who currently carry a goal plus several who
  don't — still waiting on Jennilyn before wiring it.
- **Deploying it.** Apps Script has no version control and saving the code does
  not update the live app: Deploy > Manage deployments > New version. The part
  costs removal from 2026-09-16 is still not live either.

**Not a code change to the pipeline** — nothing here ships via Terraform or
Cloud Build.

## 2026-09-22 — the Quality reports were reading the wrong Plex table

### Fixed — `Quality_v_Problem` is the classic table; Vox writes `Quality_v_Problem_2`
Jason and Sheldon's Problem Control session produced 22 real records. None of
them reached BigQuery, and the reason was not the tenant: **Plex has two
problem tables and Vox records on the UX screen, which writes
`Quality_v_Problem_2`.** Every Quality report here had been built on the
classic `Quality_v_Problem`.

Verified live 2026-09-22 against `vox.test.odbc.plex.com`: **19 records in the
Problem Control UI, 22 rows in `Quality_v_Problem_2`, 0 rows in
`Quality_v_Problem`.**

**Nothing ever said so.** The extraction genuinely succeeded — it asked the
right question of the wrong table — so the job exited 0, the run email said
success, and the zero-row guard logged `0 rows for raw_Quality_v_Problem →
existing table left untouched`. Four reports had therefore returned 0 rows
since the day each was built, which read exactly like "the tenant has no
quality data yet", and was written down as that more than once.

Repointed `quality_nonconformance_view.sql` and
`quality_turnaround_time_view.sql` at the UX table; `quality_cost_by_category`
and `quality_disposition_cost` follow automatically, being thin views over the
nonconformance report. Row counts in `PlexTest` after the fix: **nc 22, tat 22,
cost-by-category 9, disposition-cost 1, deviations 2** — verified by querying
each view, not by trusting the exit code.

The classic table stays extracted on purpose, so anything ever recorded on the
classic screen still lands somewhere and the contrast between the two raw
tables stays visible.

### Added — `Quality_v_Problem_2` + `Quality_v_Problem_Form` extractions
Both configs (`reports/quality_nonconformance.yaml` and its `reports/test/`
twin, 13 extractions each). The form lookup is what makes **Problem Form**
readable — and Problem Form turns out to be the dimension Quality actually
classifies by: Material Destruction (3), Non-Conformance Form (3), Risk
Assessment (4), System Audit CAR (4), 8D (3), Complaint Form (2), Initial
Problem Report (2), 5P (1).

New columns on `quality_nonconformance_report`: `problem_form`,
`problem_form_key`, `recorded_date`, `due_date`, `quantity_scrapped`,
`champion_key`, `department_no`, `building_key`, `workcenter_key`, `job_key`,
`job_op_key`, `recurrence`, `root_cause_response`, `response_action`, and
`brief_description_html` beside a tag-stripped `brief_description` (the UX form
is rich text — records arrive as `<p>**TEST**&nbsp;…</p>`).

**`corrective_action` is gone**, and that is a real difference rather than an
omission: Problem_2 has no such column. Corrective and preventive actions are
their own records in the Problem Action family, one row per action, which is
what lets an 8D carry several. Not extracted yet — add when action-level
reporting is actually wanted.

### Changed — turnaround time ships BOTH clocks instead of choosing one
The Problem-Date-vs-Entered-Date decision has been open since 2026-09-11 and
stayed theoretical while the table was empty. `Problem_2` carries both, both
populated, genuinely different (Problem_Date is usually date-only,
Recorded_Date a precise timestamp). `turnaround_days` keeps its existing
meaning so nothing downstream shifts, and `turnaround_days_from_recorded`,
`reporting_lag_days` and `closed_on_time` (against Plex's own due date, a
column the classic table did not have) sit beside it. **The decision is still
needed** — it picks which column the scorecard reads — but the report is
usable either way in the meantime.

### Found — three things that block the Quality $ tiles, none of them ours
- **`Cost` is 0.0 on all 22 records.** The value is being typed into the
  description instead: records 6, 11 and 17 read `1.5`, `600` and `$2305.57`
  and nothing else. Destruction $ / Rework $ / Deviation $ read $0 until that
  changes. Not papered over — a fabricated cost is worse than a visible zero.
- **`Final_Disposition` is blank on all 22**, including the one Closed record.
  Destruction is recorded by choosing the Material Destruction *form*, not by
  dispositioning material as Scrap. `quality_disposition_cost_report` is
  deliberately **not** repointed at the form: which of the two Vox means is
  Quality's to answer, and switching it quietly is how the accounting-approval
  tile went silently dead in the first place.
- **Deviations are linked to nothing.** Sheldon created 2 in Plex's built-in
  deviation module (both "machine damaged", 585 pieces) and all four junction
  tables — Job, Part, Problem, Workcenter — are still empty. Linking them to a
  job is his next test, from the 2026-09-22 meeting.

Also worth recording from that meeting (`meetings-reference/sep-22/`): the
custom **CAPA Report** and **Deviation Form** both fail to submit, and Material
Destruction / Risk Assessment lose data when heavily filled in. Sheldon meets
Justina Thursday about the forms and will ask his manager whether the custom
deviation form can be retired in favour of Plex's built-in module.

### Deployed
SQL and the test config pushed to GCS and the test job run twice (the first
run caught `Corrective_Action` not existing on Problem_2 — the view-retry
safety net reported it cleanly instead of failing the run silently).
**`terraform apply` still needed for prod** — `reports/quality_nonconformance.yaml`
and both SQL objects are Terraform-managed.

## 2026-09-21 — Label Design part attributes: NULLIF fix, five new attributes

### Fixed — empty-string attribute values leaking as `''` instead of `NULL`
`reports/sql/label_design_view.sql` pivoted `pa.Value` raw. Verified against
live BigQuery: all 28 rows in `raw_Part_v_Part_Attribute` (14 parts ×
Allergen + Hazardous) carry an **empty string**, not NULL — so every
`part_*` column emitted `''`. Downstream that reads as "filled in, but
blank", and would have let the not-yet-built Monday push service overwrite a
hand-entered value with an empty one. Every branch is now
`NULLIF(TRIM(pa.Value), '')`; re-verified against live BigQuery to return
`NULL`.

### Added — five more part-attribute columns
Jennilyn added five attributes in Plex since 2026-09-16, present in **both**
PlexProd and PlexTest with identical catalogs (so: real production config,
not test-tenant scratch): `California PDP`, `Prop 65 Requirement`,
`Trademark`, `Bottle Material`, `Material Classification`. All ten are now
pivoted — new columns `part_bottle_material`, `part_california_pdp`,
`part_prop_65_requirement`, `part_trademark`,
`part_material_classification`. All values are blank today, so all ten read
NULL; they are exposed rather than pre-selected because this build has
already been burned once guessing attribute names.

`Bottle Material` existing Plex-side resolves the one mapping there was a
confident answer for — Ashley confirmed 2026-09-16 that Monday's Bottle
Material (container: HDPE/PET/Glass) and Plex's Printing Material (label
stock) are different concepts, and Plex now carries both separately.

### Changed — attribute keys are not stable; the doc said otherwise
`Printing Material` moved from `Attribute_Key 7427` to `7432`, and `7427` is
now `California PDP`. The pivot was unaffected **only** because it joins on
`Attribute_Name` — a key-based pivot would have silently reported California
PDP as the printing material. Noted in the SQL comments as a rule, not an
observation. `label-design/STATUS.md` and
`docs/reports/label_design_report.md` updated; the previously documented
proof example (`part_allergen = "Yes"` on `Part_Key 11003458`) is gone, that
part is no longer in the table at all.

SQL-only change — ships via `terraform apply`, not Cloud Build. Dry-run
validated; **not yet applied.**

## 2026-09-17 (later) — dev/dev-label-design/dev-scorecard branches, deploy preflight check

### Added — `scripts/deploy_preflight.sh`
Neither `terraform apply` nor `gcloud builds submit` (`docs/OPERATIONS.md`
Step 5) checks git branch or working-tree cleanliness before deploying —
each one deploys exactly whatever's on local disk. With work now split
across `dev`/`dev-label-design`/`dev-scorecard` branches (see below), that
gap became a real risk: running either deploy command from a feature
branch would silently ship the feature branch to prod. This script exits
1 with an explanation unless the current branch is `main` and the working
tree is clean; `docs/OPERATIONS.md` and `CONTRIBUTING.md` both now say to
run it first, every time.

### Added — `dev`, `dev-label-design`, `dev-scorecard` branches
Per Emilio: separate branches per project for clearer, filterable commit
history (Label Design and Vox Scorecard work had been landing
interleaved on `main`, same root problem as the status-doc tangle fixed
earlier today). `main` stays the only branch anything deploys from — see
`CONTRIBUTING.md` for the full breakdown of what lives on each branch and
why they're long-running rather than short-lived topic branches.

## 2026-09-17 — Label Design status file moved out of repo root; two VS Code workspace files added

### Changed — `sep-14-brief-and-pending-items.md` → `label-design/STATUS.md`
Moved with `git mv` (history preserved). The old repo-root location didn't
self-label as Label Design-specific, unlike the Scorecard side's
`score-card-reference/` — this is exactly how a Claude session nearly wrote
Scorecard content into it mid-session before catching itself. All
cross-references updated (`label-design/README.md`,
`label-design/monday_board_catalog_tablero_nuevo.md`, this repo's `README.md`).
Explicitly **not** fixed with a new repo or a new git branch: the code was
never actually tangled (every pipeline, Label Design included, shares one
`main.py` ETL engine, one Terraform config, one Docker setup — splitting
would mean forking that shared engine for no benefit), and a branch just
relocates the same confusion from "which file do I update" to "which
branch am I on," which is worse for two efforts meant to coexist
indefinitely rather than merge back together.

### Added — `label-design.code-workspace`, `scorecard.code-workspace`
Two VS Code multi-root workspace files, both pointing at this same single
repo (no code or git split — it's a display/search filter only), each
hiding the other project's exclusive folders (`label-design/`,
`label_design_service/`, `deploy/label_design_sync/` vs.
`score-card-reference/`, `deploy/manual_data_app/`,
`deploy/goals_sheet_to_bigquery.gs`) via `files.exclude`/`search.exclude`.
Shared infra (`main.py`, `terraform/`, `reports/`, `docs/`) stays visible in
both, since both genuinely depend on it. Lets the two projects be worked on
in separate VS Code windows without one cluttering the other's
explorer/search.

## 2026-09-16 (evening) — Manual Data app: part costs removed, two dropdown bugs

### Fixed — `Code.gs`'s `partNumbers` option loader queried a table that never existed
`part_v_part.Part_Number` was never a real table/column — the extracted
part master is `raw_Part_v_Part.Part_No` (confirmed against both PlexTest
and PlexProd). This was the cause of the Part Costs tab's "Could not read
the list for this field" error. Moot now — see Removed, below — but the
same wrong-name bug pattern is worth remembering if another dropdown reads
Part_v_Part again.

### Removed — the `part_costs` manual dataset
Never a real requirement — Emilio's own words in the 2026-09-16 Emilio/
Jennilyn meeting (`meetings-reference/sep-16/`) framed it as "just a
fallback, the cost will still be handled by Plex." Jennilyn's actual plan,
from that same meeting: inventory valuation is unit cost × on-hand
quantity across roughly 5,500 customer finished goods + a few hundred
products + under ~2,000 purchased parts holding a $ value; Plex's own
costing (`Part_v_Snapshot` / inventory valuation) is expected to populate
via a NetSuite-Celigo integration, on some schedule — mechanism (one-time
upload vs. periodic sync) still undecided, pending Accounting. For
scorecard reporting specifically, Revenue and Inventory Value are pulled
from NetSuite **for now, as an interim measure** while Plex costing stays
empty — not framed as a permanent replacement for Plex, and NOT a decision
that resolves Deviation $/Rework $ costing (a separate, still-open
question — those come from a `Cost` field on Quality's nonconformance
records, untouched by this meeting). A human retyping cost numbers into a
fourth manual-entry table would only drift from both of those real
sources. Removed from `Code.gs`'s `DATASETS` registry, along with the
now-unused `partNumbers` option loader.

## 2026-09-16 (later) — Monday test board built for the standalone push service; two API bugs found

### Added — `scripts/replicate_board_columns.py`
Copies column title+type+status-labels from one Monday board to another via
the API, so a test board can structurally mirror prod ("Design & QA",
`18395121955`) without touching prod itself. Built to prep "Tablero nuevo"
(`18430931138`, Emilio's personal dev-sandbox board) as a realistic target
for testing the new standalone Label Design push service, since permissions
on the originally-intended "Plex Import Board" (`18430735110`, in the real
Voxnutrition workspace) turned out to be write-restricted for the token
available today. Full writeup, including the fix for a "Reason Code" /
"Bottle Material" title-collision-with-wrong-type gap, in
`label-design/monday_board_catalog_tablero_nuevo.md`.

### Fixed — two real Monday API bugs, neither documented anywhere obvious
1. `create_column`'s `defaults` for a `status` column needs `{"labels":
   {"0": "A", ...}}` (dict), not `{"labels": ["A", ...]}` (array) — the
   array form is silently accepted (returns a valid column id, no error)
   but produces a column with a single **null**-labeled option. 39 columns
   were created looking successful before this was caught by reading
   `settings_str` back and finding every label null.
2. `create_column` cannot set more than ~20 labels in one call (confirmed
   by bisection; individually every label text was valid). No API path
   exists to add more afterward — `change_column_metadata`'s
   `ColumnProperty` enum is only `title`/`description`, and
   `change_column_value` with a not-yet-existing label errors
   `missingLabel` rather than auto-creating it. Prod's real 33-option
   "Reason Code" column can't be mirrored byte-for-byte via the API; the
   test board's version deliberately holds only the 6 options
   `label_design_service/reason_code.py` actually needs.

### Changed — `.env`
Removed a duplicate `MONDAY_API_KEY` line (two different tokens under the
same name — the env loader was silently using whichever came last). Split
into named vars: `MONDAY_API_KEY` (Voxnutrition company workspace — but
Jennette Boone's *personal* token, not a service account; flagged as a
follow-up risk for anything scheduled) and `MONDAY_API_KEY_PERSONAL_DEV`
(Emilio's own dev sandbox, used for the Tablero nuevo work above). Also
corrected/renamed the three `MONDAY_BOARD_ID_*` vars after discovering the
catalog doc's board id and an earlier `.env` version disagreed — verified
against the live API which board is actually which.

## 2026-09-16 — Part Attributes, and a syntax bug the last dry run never actually caught

### Fixed — `label_design_view.sql` had an orphaned `),` since the 2026-09-15 release-collapse edit
Found while adding new CTEs, before building on top of it: an extra closing
paren + comma sat right after the `dates` CTE, with nothing open left to
close. That edit's own dry run never actually completed (blocked by the
`gcloud auth login` wall) — it was only read through by eye afterward, which
missed it. Confirmed as a real defect (not a misreading) with a local
paren-balance check, then fixed. Live BigQuery verification is still blocked
on the same auth wall as of this writing; every new column name below was
cross-checked against `catalog/full_schema_catalog.csv` by hand instead.

### Added — `part_bottle_material` and `part_regulatory` to `label_design_view.sql`
Per Jennilyn: read from Plex's generic Part Attribute system
(`Part_v_Attribute` + `Part_v_Part_Attribute`, both extracted here for the
first time — added to both `reports/label_design.yaml` and its test twin)
instead of a human typing Bottle Material into Monday by hand every single
order, which is what happens today (checked a live 2-week board pull: **113
of 113 orders** had it manually filled in).

Joined on `Part_Key` — Plex's own internal part identifier, present directly
on `Sales_v_PO_Line` — not `Customer_Part_Key`/`Customer_Part_No`. This
sidesteps the "seven part number vs. nine" ambiguity Jennilyn herself
raised in the 2026-09-14 meeting; `Part_Key` is Plex's stable internal key
regardless of which customer-facing numbering format is in play.

**Confirmed with Jennilyn, both in the meeting and again explicitly this
session: one value per attribute per part.** A part needing more than one
regulatory flag at once (Prop 65 *and* Organic) is handled by Plex's own
dropdown carrying pre-defined COMBINED entries ("Prop 65 + Organic", "Prop
65 + Organic + GMO-Free") as their own single selectable value — not by
multiple attribute rows. That combined string is passed through completely
untouched, deliberately not parsed or split on `" + "`: a new combination she
adds tomorrow is a new string this has never seen, not a new format to
handle.

**Not yet real data.** Jennilyn: *"we haven't made any [part attributes] to
apply to labels yet."* Both new columns read NULL until she uploads test
values — the extraction and join are built ahead of that on purpose, so
there's nothing left to do the moment she does. The attribute names matched
on (`'Bottle Material'`, `'Regulatory'`) are our best guess, flagged
in-line in the SQL for confirmation against her real setup.

**Deliberately deferred, not decided:** which Monday column
`part_regulatory` eventually feeds. Monday's own "Regulatory Status" is a
fixed-option dropdown with no compound entries — a string like "Prop 65 +
Organic" won't fit it. The plain-text "Prop 65" column (currently blank on
every order) is the likely home instead, but that's a push-side decision for
later, not something the extraction needed settled today.

### Fixed (same day) — the two guessed attribute names were both wrong; corrected against real data
`gcloud auth login` unblocked verification a few hours after the above was
written. Running the (fixed) view against real BigQuery — not just a local
paren check — turned up something the guess couldn't have caught: Jennilyn
had **already uploaded real test data** (`Part_v_Attribute`: 5 rows,
`Part_v_Part_Attribute`: 28 rows) linked to real test order Part_Keys. The
view created successfully, but `'Bottle Material'` and `'Regulatory'` — the
two names guessed at, in the entry above, before any real data existed —
**matched nothing**, because neither attribute exists. The real five:
**Size, Allergen, Hazardous, Certifications, Printing Material.**

Rather than re-guess a mapping onto two buckets, all five real names are now
exposed as their own columns — `part_size`, `part_allergen`,
`part_hazardous`, `part_certifications`, `part_printing_material` — since
naming them is just reading a fact from Plex, not a business decision. Which
of the five (if any) feeds which *Monday* column stays open, same as the
Prop 65 question above; most of her 28 rows still carry a blank `Value`, so
there isn't enough populated data yet to infer that mapping from content.

**Verified with a standalone proof query, not just "the view compiled"**:
`part_allergen = "Yes"` on `Part_Key 11003458` — the one value she's
actually populated so far — comes through the pivot correctly.

### Fixed — the orphaned `),` from the entry above, confirmed against live BigQuery
The local paren-balance check said it was fixed; today's re-run against real
BigQuery is what actually proves it — the view now creates without error,
twice, across both the wrong-name and corrected-name versions of this SQL.

## 2026-09-15 — dropping the Sheet, a Job-Note parser, and a catalog correction

### Decided — Label Design's next phase: no more Google Sheet middleman
The team wants the Sheet gone entirely from the Plex → Monday flow. Settled
so far, nothing built yet beyond the two pieces below:
- **A new standalone service** (Cloud Run Job + Cloud Scheduler, matching
  every other pipeline component here), not an extension of the existing
  Apps Script.
- **A new BigQuery audit table** replaces the Sheet's role as the visible
  record of what happened, once nobody can just open a tab and look.
- **Dedupe moves to a hash-based LCR.** Going forward, the Monday `LCR`
  column itself holds a SHA-256 hash (first 12 lowercase hex chars) of
  `order_number + customer_part_no` — reusing the existing column rather
  than adding a new one. A run recognizes "already on Monday" by finding a
  matching hash there. Verified safe against all 4,500 real historical LCR
  values first: none are lowercase hex, so a hash can never collide with an
  old hand-assigned code (`LCR A00980`, date-suffixed codes, etc.). Cutover
  date **10/19** (Jennilyn) — items already on the board before then are
  left alone, never reconciled. Open edge case, not yet resolved: the
  view's 14-day rolling window means an order dated just before 10/19 could
  still appear in BigQuery's output well after the cutover, added to Monday
  the old way (no hash) — the new hash-only check wouldn't recognize it and
  could create a duplicate.

### Added — `label_design_service/reason_code.py`
Job Note → (Reason Code, Memo) split, confirmed against a real example
(Emilio): a Job Note's **first character** is the reason code (1-6, mapped
to real Monday option indices — several near-duplicates on the Reason Code
dropdown made hand-confirming each one necessary rather than text-matching);
everything after it, separator stripped, is the Memo. An unrecognized first
character (not 1-6, or no leading digit at all) consumes nothing — the whole
note goes to Memo untouched and no Reason Code is set. That last part matters
in practice: checked all 164 real non-blank Memo values from a live board
pull and **none** currently start with a digit, confirming this is a
going-forward convention, not something already in the data.
21 checks in `test_reason_code.py`, including the real confirmed example
(`"3 Update to current V code. Standard Label."` → New label design (Vox
design) + memo `"Update to current V code. Standard Label."`).

### Added — `scripts/pull_monday_board_snapshot.py`
Pages through every item on the Design & QA board (206 total, 113 in the
last 14 days by the `Date` column), writes a CSV for review. Read-only,
one paginated GraphQL query. Output is gitignored, same PII treatment as
the historical Label Design export — real customer names/emails/phones.

### Fixed — `label-design/monday_board_catalog.md` said "43 columns"; it's 61
Found while re-verifying for accuracy: a fresh pull structurally diffed
against the committed catalog — every title, id, type, and status/dropdown
option value — came back identical. The board was never stale; "43" was a
wrong count in the prose, most likely confused with Reason Code's own ~40
options. Content was correct the whole time; only the summary number was
wrong. Corrected in place with a dated note rather than silently rewritten,
per this file's own convention of not editing history quietly.

## 2026-09-14 — non-technical team guide, and a written working agreement on patch size

Added [deploy/label_design_sync/TEAM_GUIDE.md](deploy/label_design_sync/TEAM_GUIDE.md)
— a plain-English "how do I use the two buttons" doc for the design/sales
team, separate from the technical README (which stays for engineers), plus
instructions for optionally wiring an on-sheet Drawing button to
`checkForNewOrdersManual` / `pushToMondayAndArchiveManual` (the menu built by
`onOpen()` remains the primary, always-available mechanism; a Drawing is
optional and can go stale if copied without its script assignment).

Added root [CONTRIBUTING.md](CONTRIBUTING.md): a short working agreement to
keep future changes as small, targeted patches rather than large rewrites,
and to ask before large speculative investigations — token/compute
efficiency as an explicit, first-class project concern going forward.

## 2026-09-13 — Label Design sync split into two manual/auto steps, with a lock + ledger to make the Push-and-archive step safe

The team asked for two buttons on the sheet — one to check for new orders,
one to push to Monday — but pushing also has to move rows into `historical`,
and the previous single-step `syncNow()` pushed to Monday automatically from
the raw BigQuery snapshot, before Reason Code/Label/Bottle Material/Prop
65/LCR could ever be filled in by a reviewer. Splitting the step properly
meant designing real concurrency and failure-recovery safety, not just adding
a second function.

**Changed** (`deploy/label_design_sync/Code.gs`)
- `syncNow()` split into `checkForNewOrders_()` (core) + `checkForNewOrdersAuto()`
  (still bound to the 10:00/14:00 daily trigger) + `checkForNewOrdersManual()`
  (new menu item). **Check no longer pushes to Monday under any circumstance.**
- New `pushToMondayAndArchive_()` / `pushToMondayAndArchiveManual()` — manual
  only, no trigger. Reads the `MONDAY` tab's *current* values (so hand-typed
  review columns finally reach Monday and `historical`, which they never did
  under the old design), pushes each row to Monday one at a time, then
  archives pushed rows into `historical` and deletes them from `MONDAY`.
- Added a script-wide lock (`withLock_()`, `LockService.getScriptLock()`) around
  every entry point, so Check, Push, and the scheduled trigger can never
  interleave writes to the sheet.
- Added a hidden `_PUSH_STATE` tab acting as a write-ahead ledger: a row is
  recorded there the instant its Monday item is created — the single commit
  point that makes the whole push+archive sequence resumable and idempotent
  after any interruption, without ever re-pushing an already-created Monday
  item or re-archiving an already-archived row. Worst-case failure mode is a
  visible duplicate (row on both `MONDAY` and `historical` briefly), never a
  silent loss.
- `historical` tab write rule relaxed from "never written" to "append-only,
  exactly once per row, only via `appendToHistory_()`, only for
  ledger-confirmed pushed rows, only from `pushToMondayAndArchive_()`" — every
  other write path is still blocked by the pre-existing `assertNotHistory_()`.
- `SHEET_MAP`'s five 'team' columns (`Reason Code`, `Label`, `Bottle Material`,
  `Prop 65`, `LCR`) gained a `field:` so both the Monday push and the archive
  write can read a reviewer's hand-typed values by the same key.
- Added `onOpen()` — builds a "Label Design Sync" menu (Check / Push & Archive
  / Dry run) automatically every time the sheet is opened; no setup step.
- Split run-log entries by `kind` ('check' vs 'push') and updated
  `sendDailySummary()` to aggregate both; Check's technical email no longer
  claims a "pushed to Monday" count (it never pushes); added a separate
  `sendPushEmail_()` for Push & Archive runs.
- `installTriggers()` now binds the daily trigger to `checkForNewOrdersAuto`
  — **existing installed triggers referencing the old `syncNow` name will
  silently stop firing**; `installTriggers()` must be re-run once after this
  deploy.

**Docs** (`deploy/label_design_sync/README.md`) — rewritten to document the
two-button workflow, the lock/ledger safety design, the revised `historical`
rule, and the accepted risk of a rare duplicate Monday item if our own HTTP
call times out after Monday's side already succeeded (no idempotency-key
support on Monday's `create_item`). Added four Mermaid diagrams: system
overview, Check sequence, Push two-phase-commit sequence with a
failure/resume table, and a per-row lifecycle state diagram.

Verified: `node deploy/label_design_sync/test_logic.js` — all 25 pure-logic
checks still pass (the `SHEET_MAP` addition is additive and doesn't change
what's queried or how headers resolve); `node --check` on the full file.

## 2026-09-14 — a `/label-design` hub, and the Monday board's real columns

### Added — `label-design/`
A dedicated top-level folder for this mini-project, requested so it stops
blending into the Vox scorecard reference material the rest of the repo is
about. **A map, not a copy** — nothing was relocated here: `reports/*.yaml`
and `reports/sql/*.sql` are wired into Terraform's GCS `source` paths, and
`deploy/label_design_sync/` isn't referenced by any build tooling but already
had its own working subfolder, so moving either would cost real risk for no
benefit. `label-design/README.md` is the index; everything else links out to
where the working files already live.

### Added — `label-design/monday_board_catalog.md` and `monday_board_guide.md`
The "Design & QA" Monday board (`18395121955`) was read via a read-only
GraphQL call — nothing written, nothing created — and its full column list
captured before anything gets wired up against it: **43 columns**, with every
status/dropdown column's complete option list (`Reason Code` alone carries
40+, several near-duplicates of each other from what reads as organic growth
rather than a single design pass). The catalog doc has ids and types for
`pushToMonday_()`; the guide doc is the plain-language companion, following
this repo's `docs/reports/` convention of writing for the team, not engineers.

**Three real decisions surfaced that block finishing the Monday push,** none
of them guessed at:
- **Two "Sales Rep" columns** — a fixed-name status dropdown and a genuine
  Monday people-assignment column. `label_design_report`'s
  `sales_rep_primary`/`sales_rep_secondary` are plain text from Plex, so they
  map onto the status column's labels, not the people column (which needs a
  Monday user id). Whoever owns the board should say which is current.
- **Two phone columns** — `Phone` (numbers) and `Phone Number` (text).
  `customer_phone` is a formatted string (`"864-616-8885"`), which only the
  text column can hold without Monday trying to parse it as a number.
- **`Label SKU` is the item's own name**, not a separate column — so a
  created item's title should be the SKU, not `customer — part` as
  `pushToMonday_()` currently builds it.

### Fixed — `label_design_view.sql`: one row per order + customer part
A 2026-09-14 test pull showed order 11 / part 93081-00CHAR2-1 twice, every
column identical except `Due_Date` (9/24 vs 9/25). Traced by elimination
rather than assumed: every other join in the view is a single-row lookup by
key or is already pre-aggregated (`job_notes`), so `Sales_v_Release` is the
only table that can fan a line out into more than one row — and it is
*supposed to*, since it is one row per scheduled release (a split shipment),
not one row per line.

The design queue doesn't track shipment-level scheduling, so the view now
collapses to one row per `order_number + customer_part_no`, keeping the
**earliest** `due_date` across a part's releases (the soonest real deadline)
and a new `release_count` column flagging when a part had more than one, so
the team can go check Plex if the shipment detail ever matters for a specific
row. Implemented as a window-function collapse (`MIN() OVER`, `COUNT() OVER`,
`QUALIFY ROW_NUMBER() ... = 1`) rather than a `GROUP BY`, since every other
column needs to survive the collapse unaggregated.

**Not yet pushed to GCS or re-run** — `gcloud`/`bq` hit the documented reauth
wall (`gcloud auth login` needed, interactively, by a human) when this was
attempted.

### Added — the same fix, in Plex-native SQL
A T-SQL version of the same collapse, matching the dialect and full table
aliasing of the hand-written draft used for direct test pulls against Plex —
`QUALIFY` doesn't exist in T-SQL, so this uses the standard
`ROW_NUMBER() ... WHERE rn = 1` CTE pattern instead. Verified `Terms`,
`Inside_Sales` (`Sales_v_PO`), and `Common_v_Department`/`Department_No`
(`Plexus_Control_v_Plexus_User`) all exist in the schema catalog before
writing it, rather than assuming the draft's column references were correct.

## 2026-09-12 (later) — four latent bugs in `label_design_view.sql`, and the view finally exists

`terraform apply` landed and `plex-etl-label-design-test` ran: all 10
extractions succeeded, and **view creation failed anyway** — the exact
"PARTIAL, exit 0, no view" shape this repo keeps warning about.

The first error named one bad column. Rather than fix-redeploy-repeat, the
whole view was validated at once with `bq query --dry_run` against the live
`PlexTest` tables. That found **four** independent bugs, every one of them
present since the 2026-09-11 build and invisible until now for a single
reason: **no job existed, so the view had never once been created.** Nothing
else in the pipeline reads this SQL, so nothing else could have caught them.

1. **`u.Name` does not exist.** `Plexus_Control_v_Plexus_User` holds
   `First_Name` / `Last_Name` / `Middle_Name`. Now
   `CONCAT(First_Name, ' ', Last_Name)` — the idiom the other five rep-name
   views here already use, and which happens to produce exactly the
   "Tyler Hall" shape the Label Design sheet's own Sales Rep column has always
   carried, so new rows match the 5,000 already archived instead of
   introducing a second spelling of the same person.
2. **`n.Note_Key` does not exist** on `Sales_v_PO_Line_Note` — it is
   `PO_Line_Note_Key`.
3. **`ps.Status` does not exist** on `Sales_v_PO_Status` — it is `PO_Status`.
   Both the SELECT and the `Pending Fulfillment` filter used it. The output
   column stays `order_status`, which is what the Apps Script reads.
4. **The dates were a compile error, not just wrong.** `PO_Date` and
   `Due_Date` land as **INT64 nanoseconds** since the epoch
   (`1750118400000000000` = 2025-06-17) because pandas holds them as
   `datetime64[ns]` and the raw int64 is what gets written —
   `SAFE_CAST(... AS TIMESTAMP)` from INT64 is rejected outright. Replaced with
   this repo's existing three-way `COALESCE` idiom (copied from
   `sales_orders_aging_view.sql`, not reinvented), which reads the value
   whether the column landed as int64 nanoseconds, a date, or a timestamp
   string. That robustness is not theoretical: **an extraction that fetches 0
   rows leaves the column typed from a previous run**, so the same column can
   be INT64 in test and STRING in prod. `ORDER BY` now sorts on the resolved
   date too — sorting the raw int64 works only while it stays nanoseconds.

**Verified, not assumed**: SQL pushed to GCS, `plex-etl-label-design-test`
re-run, and the view queried directly —
`voxdatalake.PlexTest.label_design_report` **exists and is queryable**, for the
first time since it was written. `COUNT(*) = 0`, which is a fact about the test
tenant (3 orders, none of them in Label Design *and* Pending Fulfillment) and
not a defect; the same benign-zero reading this repo has recorded before.

Still to do: `terraform apply` once more so state matches the hand-pushed SQL
object, the Cloud Build for the Vox email branding, and the prod job.

## 2026-09-12 — Label Design: a job to run in, the real sheet, and Vox branding

### Added — the `label_design` infrastructure that was never there
The pipeline shipped 2026-09-11 as configs and SQL with **nothing behind them**
— no Cloud Run job, no scheduler, no GCS config objects. Confirmed against the
live project before building anything: 24 Cloud Run jobs exist and **not one of
them is `plex-etl-label-design`**. So `label_design_report` has never existed,
and the answer to "has the pipeline run yet" is no, not once.

`terraform/main.tf` now carries the missing half — prod and test jobs, both
schedulers each, and the three GCS objects — derived from the
`quality_supplier_returns` block so the env-var list is identical rather than
retyped. Both jobs added to `_ALL_JOBS` in `deploy/cloudbuild.yaml`, without
which they would silently never receive a new image again.

**Twice a day, every day: 9:30 AM and 1:30 PM Mountain** (test :40). Not the
single overnight run every other pipeline uses — this is an operational queue
the sales and design teams work from. The times sit **30 minutes ahead of the
Apps Script's 10:00/14:00 triggers** on purpose, because Apps Script only
guarantees the hour, not the minute; move one side and you must move the other.
Weekends included: orders are entered then, and a weekday-only refresh hands the
team a two-day-stale queue on Monday morning.

`terraform plan`: **9 to add, 0 to change, 0 to destroy** — which also confirms
no other pipeline's prod config had drifted. `terraform validate` and
`terraform fmt -check` clean. Checked `image_url` against a live job first, per
this repo's own rule: `:6c33c51` on both, no drift, so the new jobs come up on
the same image the rest of the fleet runs.

**NOT YET APPLIED** — the local permission classifier blocks `terraform apply`,
so it needs a human. Until then the jobs do not exist and the view cannot be
created.

### Changed — the Apps Script writes the sheet's columns, not its own
`deploy/label_design_sync/Code.gs` wrote 11 snake_case columns of its own
invention. The sheet it writes to has 15 human ones. `SHEET_MAP` is now the
MONDAY tab's real header row, in its real order, and rows are positioned by the
**tab's** header index rather than ours — so someone reordering columns gets
their order respected instead of a scrambled sheet. Real quirks in that export
are handled and tested: the trailing space in `"Label "`, `Phone` on one tab and
`Phone Number` on the other, and six blank trailing headers that are the sheet's
unused columns rather than columns anyone added.

**Unfilled columns are flagged to the team, split by why.** Only one kind is a
to-do: *Reason Code / Label / Bottle Material / LCR* are filled in by a person
during review and blank is permanently correct; *WO Number* and *Item* are ones
Plex could plausibly supply and does not. Reporting both as "blank" every run
would train everyone to skip the section that also carries the real gaps.

**Never writing `historical` is now enforced rather than remembered** — every
write path goes through `assertNotHistory_()`. If the MONDAY tab's layout is
unreadable, rows go to a dated `REVIEW <date>` tab. A new tab, never the
archive, and nothing is discarded.

### Added — a guard on the thing that would quietly cost the most
The sheet says `Sales Order #SO0110212` and Plex says `SO0110212`, so both are
reduced to a token before comparison. **That reduction is the single point of
failure for the whole queue**: if it ever stops matching, every row looks new at
once and the entire archive gets re-imported onto the sheet and onto the Monday
board. `assessKeys_()` watches for exactly that shape — many new rows, *zero*
matches against a non-empty archive — and holds the run back to a review tab
instead of pushing. Rows are kept, not dropped; a person looks first.

### Changed — schedules and recipients
Sync **every day**, summary **Monday to Friday**. Monday's summary covers
Saturday and Sunday too: the window is "since the last summary was sent" rather
than "today", or two days of weekend activity would be reported to nobody.

- **Technical**, every run: Jennilyn, Emilio, `marketing@parasolgroupinc.com`.
- **Summary**, weekdays: Ashley, Kelli, Jennilyn, Emilio, marketing.

### Changed — Vox Nutrition branding on every email
`templates/report.html` rebuilt from Parasol's dark-header layout to the Vox
theme in `assets/css-theme.css` — Leaf Blue bar, Slate Navy Georgia headings,
the Vox wordmark. The Apps Script emails now match, so the pipeline's own emails
and the queue's emails read as one system.

Three things that are easy to get wrong, and were got right deliberately:

- **The logo is an inline CID attachment.** Gmail strips `data:` URIs, and a
  hosted URL would mean making a bucket object publicly readable. Converted
  webp → PNG because **Outlook renders no WebP at all**. A missing logo file
  degrades to alt text and never blocks a send — a failure report still has to
  reach an inbox.
- **Styles are inline attributes, not a `<style>` block** — Gmail strips
  `<style>` from a received message body.
- **The stats row is a table, not flexbox** — Outlook renders `display:flex` as
  a vertical stack, which would break the layout for exactly the desktop readers
  most likely to open it.

`scripts/build_logo_gs.py` regenerates both the PNG and the base64 in `Logo.gs`
(Apps Script cannot read a repo file), so the "generated file" header is true.
The Dockerfile copies **only** `assets/vox-logo.png`, not all of `assets/` —
that directory also holds the 5,000-row sheet exports.

**This is a code change, so it ships via Cloud Build, not `terraform apply`** —
and it has to wait until *after* the apply, because the build's `deploy-all`
step updates every job in `_ALL_JOBS` and the two new ones do not exist yet.

### Added — contact details on `label_design_view.sql`
`customer_email`, `customer_phone`, `customer_part_description`, so the sheet's
Email / Phone Number / Description columns fill from Plex instead of shipping
blank. **Zero new extractions** — both source tables were already joined. These
are account-level details; Plex also holds a per-line contact, and which one the
label team wants has never been asked, so the choice is left visible in the SQL
rather than made silently downstream.

### Added — `deploy/label_design_sync/test_logic.js`
25 checks of the pure logic against the **real** exports in `assets/`, including
all 5,182 historical rows. Verifies that an already-archived order is recognised
across both spellings, that team and gap columns land blank, that rows are
placed by the tab's own column order, and that the alarm trips on a key mismatch
while staying quiet on a busy day and on an empty archive. Needs no credentials
and touches nothing. All pass.

Worth running after any change to `SHEET_MAP`, the tokenisers, or header
resolution — a broken dedupe does not throw, it re-imports the archive.

### Added — `scripts/backup_to_bucket.ps1`
Backs up the repo and, more to the point, the **gitignored files that exist on
exactly one laptop**: `terraform.tfvars`, `.env`, the `assets/` sheet exports,
and any stray local tfstate. A timestamped folder per run plus a `latest/`, with
a manifest naming the commit and listing what was and was not present.

The archive is `git archive HEAD`, not a zip of the working directory, so it can
never smuggle in the very credentials that are gitignored for a reason.

**Run and verified**: 16 objects up, 8 in `latest/`, sizes confirmed by listing
the bucket rather than trusted from the script's own output —
`gs://voxdatalake-terraform-state/plex-to-big-query/backups/`.

One Windows-specific bug found in the first real run and fixed: `gcloud` writes
progress to **stderr even on success**, and PowerShell 5.1 wraps native stderr
in an ErrorRecord, so under `$ErrorActionPreference = 'Stop'` a *successful*
upload killed the script. The preference is now relaxed across each native call
and the outcome judged by `$LASTEXITCODE`, which is the only reliable signal for
a native exe here.

## 2026-09-11 (housekeeping) — audio and the raw glossary out of git

Two files went in with the day's first commit that should not have: the **5.5 MB
meeting recording** and Plex's **6.4 MB glossary export**.

The recording is the one that matters. It is a conversation between named
people, and the transcript and summary sitting beside it carry everything we
act on — there is no reason for the audio itself to travel with a repo that
gets shared.

**Removed from history, not just untracked.** Nothing had been pushed
(`origin/main` was five commits behind), so `git filter-branch` over the three
new commits strips the blobs outright rather than leaving them retrievable.
Commit messages and structure are unchanged; only the hashes moved.

Both files stay on disk and are now gitignored, so the distiller still runs —
verified: same 93 terms, byte-identical output.

`catalog/Glossary-*.csv` being absent from the repo is worth knowing before
someone tries to re-run `distill_glossary.py` on a fresh clone. Noted in
`docs/CHEATSHEET.md`: re-export it from Plex, and the result is deterministic.

## 2026-09-11 (final) — board closed out at 7 open items

Two open actions from the Sep-11 call were living inside tile notes rather than
being tracked as decisions. Both have an owner and neither has an answer, which
is exactly what the decisions list is for:

- **Where the dollar value of all inventory comes from.** The *meaning* of
  "Inventory Balance" is now settled; the source is not. Jennilyn is asking
  Justin. Same underlying blocker as the part-cost question — if Plex costing
  gets populated, both resolve at once.
- **The Monday holding board does not exist yet.** Everything on our side of
  the Label Design queue is built. Monday's column IDs are per-board and are
  not the column titles, so the push cannot be finished by guessing them.

The board now links to the Field Manual for how each tile is built, so the two
artifacts have one job each: **status** on the board, **understanding** in the
manual.

## 2026-09-11 (docs) — study material, and Plex's glossary made usable

### Added — `scripts/distill_glossary.py` and `docs/PLEX_GLOSSARY.md`
Plex's glossary export is **61,022 entries / 6.4 MB**. Reading it is not the
problem; carrying it is. The script reads it once, locally, and keeps only the
terms matching vocabulary found in `reports/` — **93 of them**, 12 KB.

Matching normalises case and underscores so `Minimum_Inventory_Quantity` finds
Plex's "Minimum Inventory Quantity", and deliberately does **not**
substring-match: a first pass that also scanned `catalog/` pulled in ~1,000
fields from HR and claims modules nobody here touches, which is exactly the
problem the script exists to solve.

Two findings worth more than the definitions:

- **Plex defines none of the 100 views we extract.** Its glossary covers
  business terms, not database views. When one comes up in a meeting there is
  no authority to appeal to — the answer comes from the data or from Vox.
- **A missing field is either undefined by Plex or named by us.** Worth
  knowing before saying "Plex calls it that".

### Added — the Scorecard Field Manual
A study artifact: all 22 tile families taken apart into *what question it
answers*, *which Plex tables it comes from*, *why it is built that way*, and
*what might not be true*. Plus the vocabulary traps that have each cost real
time here (Encapsulating vs "Encapsulation", Scrap vs Destroy, Part vs
Warehouse, status names vs keys), a consolidated list of every assumption and
placeholder currently in production, and the distilled glossary with search.

Written for the case where someone asks *"where is that used?"* or *"why do we
need that at all?"* — questions the existing docs answer only by implication,
scattered across a changelog and a dozen report files.

### Changed — README and CHEATSHEET
The README now opens with where to learn this project rather than assuming the
reader already knows. The cheatsheet gains the glossary workflow and the two
mistakes that have cost the most time: look under `Part` before believing Plex
cannot do something, and filter on status **names**, never numeric keys.

## 2026-09-11 (deployed) — Out of Stock fired for the first time

Credentials refreshed, so everything queued up today actually ran.

### Verified — `inventory_out_of_stock_report` returned FOUR rows
The tile has been empty for its entire life. At 16:40 it held four real
shortages — `33102-00VOXNU-0` short **2,964,559** against a 2,086,325 minimum,
`33125-00VOXNU-0` short **12,002,000**, `33147-00VOXNU-0` short **4,527,800**,
`33190-00VOXNU-0` short **20,877,000**. Real minimums, real BOM-exploded demand,
end to end.

**An hour later it read 0 again, and that is the view being right rather than
flaky.** The minimums are still set; demand on those parts fell to zero because
orders moved into **Quote** status in Plex between the two reads. Demand counts
only what Plex flags `Include_In_MRP` — Pending Fulfillment and Hold — so a
quote is correctly not demand. The same event is visible from the other side:
quote lines in `pipeline_plex_value_report` jumped **3 → 35** over that hour.

Recorded here because the four-row reading is now the only evidence that exists
— the tenant has already moved on, and "it has never returned a row" would
otherwise still be the story.

### Deployed — `part_cycle_count_report`
Created and answering. Returns 0 rows because nothing has been cycle counted on
the test tenant; `raw_Part_v_Cycle_Inventory` is empty too, so this is an
upstream absence rather than a broken view — exactly the distinction the
`-Quality` switch was added to make. Counting is lumpy by design, so an empty
month is expected.

### Ran — sales_orders, part_on_hand, work_orders, quality, inventory_snapshot
All test. Views verified directly, not trusted from exit codes. Now carrying
data that was empty this morning: **Open Bottles** (3 open jobs), **Open Caps**
(4), **pipeline** (35 quote lines), **Quantity Available** (112 parts).

**The first real Quality deviation landed** — one record with its part linked,
ahead of Sheldon's Thursday session.

**Every revenue view reads 0 together**, which is the signature of a tenant with
no shipments rather than of a view problem.

### Fixed — `scorecard_status.ps1` could not run at all
Written as UTF-8 **without** a BOM, and PowerShell 5.1 reads `.ps1` as ANSI, so
every em-dash became mojibake and the parse failed on the first string. Re-saved
as UTF-8 with BOM.

Worth recording because the syntax check that was supposed to catch this
**reported success without checking anything**: the `[ref]$e` in it errored
before `ParseFile` ever ran, and the `else` branch printed "PS1 parses OK".
A validation step that cannot fail is worse than none.

### Still blocked
`terraform apply` — the local permission classifier stops it, so it needs a
human. Pending in it: the `part_cycle_count_view.sql` GCS object (the file is in
the bucket via `gcloud storage cp`, but Terraform's state does not know), and
the whole `label_design` job, which has configs and SQL but **no Cloud Run job
or scheduler resources yet**. `label_design_report` is the one view still
MISSING, and it cannot be created until that job exists.

## 2026-09-11 (night) — Label Design notifications, and getting ready for Quality

### Added — `deploy/label_design_sync/`
The Apps Script half of the Label Design queue: reads `label_design_report`,
decides which rows are new, writes them to the sheet and pushes them to the
Monday holding board.

**The notifications live here, not in the pipeline**, and that placement is the
point: the Cloud Run job knows a query succeeded; only this knows what reached
Monday.

| When | Who | What |
|---|---|---|
| Every run (10:00, 14:00) | Emilio, marketing@ | Counts, the new rows, any problems |
| Nightly (18:00) | Ashley, Kelli, Jennilyn | One digest |

**The "errors only" filter was dropped on request, and it was the right call.**
A silent success and a job that never fired look identical from outside, and
the reason this was automated is that nobody notices when a manual step stops
happening. The nightly summary therefore treats **no sync ran at all** as its
own loud case, separate from "problems occurred" and from "nothing new today"
— the last being normal, and said plainly so a quiet day doesn't read as a
broken one.

**Dedupe is order number + customer part number against BOTH tabs.** The
`historical` tab is read and never written, because notes and reason codes are
hand-edited there and re-writing a row would overwrite that work. If either tab
lacks those columns the run **stops** rather than continuing — without them
nothing can be deduplicated, and the failure mode is writing the whole queue
again.

Two Monday-specific traps handled: items are created **one at a time** (a batch
failing halfway leaves the sheet written with no way to tell which half landed),
and the API answers **`200` with an `errors` array** rather than an HTTP error,
so the status code alone would report success on a rejected mutation.

A failed push deliberately does **not** undo the sheet write: the row stays, the
key is recorded, and the next run won't repeat it. "On the sheet, not on the
board" is a state the email names, and fixing it is a manual re-push rather than
a re-run.

**Not finished:** the Monday column IDs in `pushToMonday_` are placeholders
until the holding board exists — they are per-board and are not the column
titles.

### Fixed — `scorecard_status.ps1` was already out of date
It shipped this morning without `label_design_report`, which did not exist yet
when it was written. Added, under a new Operational group.

### Added — `-Quality` switch, for Thursday
Sheldon is creating destruction, deviation and rework records this week, and
**the test tenant resets**, so the evidence has to be inspected the same day it
is made. The switch counts the **raw** Quality tables alongside the views,
because a view returning 0 rows cannot distinguish the two failures that matter
that day:

- **raw table has rows, view has none** → the view is wrong, and that is ours
  to fix while the data still exists.
- **both empty** → the record never left Plex; check the extraction ran at all.

Without the raw counts, both look like "the report is broken" and a day of
someone else's test data gets wasted on the wrong diagnosis.

## 2026-09-11 (evening) — the Sep-11 meeting, and one artifact instead of two

### Added — `label_design` pipeline, replacing a twice-daily manual loop
Jennilyn's Plex stored procedure `sproc338756_18319605_1407579` ("Label Design
Report"), rebuilt as `reports/label_design.yaml` + `label_design_view.sql`
(both configs, 10 extractions each). It replaces: download from NetSuite, paste
into a sheet, check duplicates by hand, upload to Monday.

**The three additions asked for on the call:**
- **The outside sales rep / BDM name**, so a designer with a question knows who
  to ask. **Not guessed at** — Plex holds a primary and a secondary rep and
  which one Vox calls the BDM has never been stated, so *both* ship and the
  consumer picks.
- **Order status = Pending Fulfillment.** The procedure filtered only the
  *release* status being Label Design, so it also returned lines on orders
  nobody had approved.
- **A 14-day rolling window** on the order date.

Matched on the status **name**, not the key — the vanished-key failure that
killed the accounting-approval report is the reason.

**Dedupe is order number + customer part number**, her rule, and it lives in
the Apps Script rather than the view: dates change and an order can be
cancelled and reopened, while the same customer part on a *different* order
legitimately repeats. Three tables were new to the repo
(`Sales_v_Release_Status`, `Sales_v_PO_Line_Note`, `Part_v_Customer_Part`).

Seven tables are extracted here **again** despite `sales_orders` owning them:
this runs at 10:00 and 14:00, hours after that pipeline ran overnight, and a
label-design queue built on a 14-hour-old order list would miss exactly the new
orders it exists to surface.

Still to build: the Apps Script on the duplicate sheet, and the push to the
Monday holding board.

### Fixed — cycle-count accuracy was the wrong kind of average
The view computed accuracy **weighted by quantity**, reasoning that averaging
per-count percentages lets a one-container location count the same as a full
rack. That is defensible arithmetic and it is **not what Vox means**.

Their definition: each assigned location is judged accurate or not — it held
what it was supposed to or it didn't — and those yes/nos are averaged. A
per-location hit rate, deliberately blind to how much sat in each location.
Corrected, with the quantity-weighted figure kept beside it as
`accuracy_pct_qty_weighted`, because the two diverging means the misses are
concentrated in the big locations.

Also regrouped to one row per **month** rather than per location per month,
matching the three numbers the warehouse actually tracks: locations counted,
items counted, accuracy. Counting is lumpy by design, so `locations_counted`
must be checked before showing a percentage — an empty month would otherwise
read as 0% accurate.

### Answered — six decisions closed in one meeting
- **Deposit Review IS the accounting approval**, and the chain is on record:
  Quote and Pending Sales Approval are internal *sales* stages; Deposit Review
  is the accounting review; a payment applied moves the order to Pending
  Fulfillment. Repointing was right.
- **The field is `Minimum_Inventory_Quantity`** — not "minimum stock level",
  which is the phrase everyone says and no field is named. The `33` parts exist
  only in test, but **plenty of `12` parts already carry real minimums**, so the
  Out of Stock wiring is testable today rather than blocked on data entry.
- **Cutover is 19 October**, with the pre-Plex source used through the 16th.
  Fallback if the Plex figure doesn't arrive: payments are applied in NetSuite,
  so the same number can still be pulled from there post-cutover.
- **Cycle count is in scope**, with its three metrics defined (above).
- **The TAT standards were never missing.** They sit in a table on the Monthly
  TAT Analysis sheet, keyed by Item Stock Type, in days — agreed they move into
  the manual-data app, *with restricted edit access*.
- **"Inventory Balance" is the dollar value of all inventory**, raw materials
  through finished goods. Definition settled; source is not — Jennilyn is
  asking Justin, most likely a costing report.

### Added — three decisions nobody had put to anyone
- **The TAT clock start** (`Problem_Date` vs `Entered_Date`), decided in code
  and flagged only in the SQL. Now that the standards are known to exist, this
  matters: if they were set against Entered Date, our figure runs consistently
  larger and will look like performance dropped on cutover day.
- **DPMO's `Opportunities_Per_Unit = 1`** placeholder, feeding the second
  heaviest-used source on the scorecard.
- **Who may edit the manual-data form.** Raised about the TAT standards and
  then broadened to all of it. The app is currently open to anyone in Parasol
  Group Inc — right for a daily activity log, wrong for bonus-bearing
  standards.

### Changed — one board, not two
The sign-off artifact **should not have been created**: it and the Migration
Board tracked the same work from two directions, so a question could be
answered in one and still look open in the other. Decisions now live on the
Migration Board next to the tiles they block, and the sign-off URL is a
retirement notice pointing at it. Both links still resolve; neither was
recreated.

Also closed there: **deviation and destruction test data has an owner and a
date** — Sheldon from Quality, session on Thursday. The tenant resets, so the
data has to be inspected the same day it is made.

## 2026-09-11 (last) — a repeatable way to prove the scorecard has data

### Added — `scripts/scorecard_status.ps1` and `docs/SCORECARD_DATA_LOAD.md`
Preparing the scorecard for a demo kept meaning "run things and hope". The
script checks all **31 views the scorecard reads** in one pass and reports each
as one of three states that look identical on a dashboard tile and mean
completely different things:

- **`MISSING`** — the view was never created. This is the one to act on, and
  it is invisible to the thing people check: a `gcloud run jobs execute --wait`
  exits 0 even when view creation failed, because the extractions succeeded.
- **`0 rows`** — the view exists and the Plex tenant simply has nothing of that
  kind. Almost always Vox's side, not ours.
- **`n rows`** — real data.

The runbook orders the pipeline runs by a dependency that is easy to get wrong:
**`sales_orders` owns `raw_Part_v_Part`**, which the inventory, parts and work-
order pipelines read rather than re-extracting, so it has to run first.

It also states plainly which tiles **cannot** be filled from this side —
production, quality, inventory valuation and Out of Stock are all waiting on
data entry or costing in the Plex test tenant, not on a deploy. Writing that
down is the point: it stops a demo being spent debugging an empty tile that was
never ours to fill.

### Added — Terraform resource for `part_cycle_count_view.sql`
The new view's SQL had no `google_storage_bucket_object`, so it would never
have reached GCS and the view would have failed to create with a missing-file
error on the next run. `terraform validate` passes.

### Blocked — the data load itself
`bq` and `gcloud` fail with *"Reauthentication failed. cannot prompt during
non-interactive execution"* despite `gcloud auth list` showing an active
account — the org policy documented in `CLAUDE.md`. **Needs `gcloud auth login`
in an interactive terminal**, along with `terraform apply`, which this
machine's permission classifier blocks. Everything up to that point is
prepared and validated.

## 2026-09-11 (later) — six sign-off items closed, and two nobody had asked

### Added — company-wide goals and month frontloading
- **Company-wide is now a scope on every metric, not just revenue.** `(company-wide)`
  sits at the top of the rep and work-centre-group lists and stores a **blank**
  scope, which is what the reports emit. **Production had no way in at all**
  before this, so the production tile could only ever be compared against
  per-group targets that may not exist.
- **One entry fills a run of months.** Goals are set once at the start of a
  year and changed occasionally, so entering twelve one at a time was the
  common case. Each month is written as **its own row**, so a later edit to one
  month leaves the rest alone; capped at 24 so a typo can't write years of rows.
- `repeat_months` is a **transient** field — it shapes what gets written and is
  not itself a column. `allFields_()` excludes transient fields from both the
  sheet and the table.

### Added — cycle count extracted, not just catalogued
`Part_v_Cycle_Inventory` and `Part_v_Cycle_Frequency` now extract on the
`part_on_hand_inventory` pipeline (**both configs**, 4 extractions each), with
`part_cycle_count_report` reporting accuracy and coverage per location per
month.

- **Accuracy is reported twice on purpose.** Plex's own `Accuracy` column is
  per-count and can't be averaged into a period figure without weighting, so
  `accuracy_pct` is recomputed from accounted-for / unaccounted-for quantities
  and `avg_plex_accuracy` sits beside it — a disagreement surfaces rather than
  one quietly standing in for the other.
- `no_quantity_counted` is explicit, because a month where nothing was counted
  would otherwise read as **100% accurate**.
- `Part_v_Cycle_Frequency` is extracted but **not yet joined** — the join key
  is unconfirmed until there are real rows, and extracting it now means review
  needs no second deploy.

### Fixed — the part-cost question was the wrong question
`Product_Cost` being unusable was treated as "we have no cost source". Wrong:
**Plex costs parts itself** through `Part_v_Snapshot`, and
`inventory_valuation_summary_report` is already built on it — it returns 0 rows
because **nothing has been costed on this tenant**, not because the source is
missing. That turns an open-ended sourcing question into a Plex operations one,
and unblocks three tiles at once whenever costing runs: Deviation $, Inventory
Balance, Rework $.

### Fixed — two placeholders that had never been put to the business
Re-reading `VOX_SCORECARD_PLEX_MIGRATION_MAP.md` surfaced two numbers decided
in code and flagged only in a file nobody outside this repo reads:

- **DPMO's `Opportunities_Per_Unit = 1`** — with 1, DPMO and defect rate are
  the same number wearing different labels. Feeds YTD FPY, the second
  heaviest-used source on the scorecard (9 charts).
- **The TAT clock starts at `Problem_Date`, not `Entered_Date`** — the gap is
  reporting lag, and if the existing standards were measured from Entered Date
  our figure runs consistently larger and will look like performance dropped on
  cutover day.

Both are now on the sign-off board as questions rather than as SQL comments.

### Changed — "Inventory Balance" and the TAT standards stopped being mysteries
- **Inventory Balance** sits on the `Rev_MTD` source beside MTD Revenue,
  Revenue in Shipping and Revenue in WIP — all dollar values. Read with the
  Sep-9 on-hand definition, a valued inventory balance is the only reading that
  fits, which makes it a yes/no rather than "nobody knows what this is".
- **The TAT standards already exist.** Both TAT tiles are fed by sheets
  carrying `Item Stock Type` / `Performance Standard` / `Bonus Standard` /
  `Average Work Days`. The ask changed from "dictate the standards to us" to
  "share the sheet" — access beats a dictated list, and can't be typed wrong.

### Changed — sign-off board v10
Down to **6 open from 10**. Four closed on the Sep-9 answers (revenue target,
production goals, minimum stock levels, deviation test data), two by building
rather than asking (cycle count, pre-Plex history parked). Every remaining item
names the **tile** it blocks.

**One correction worth recording:** the call's *"on question two, it's no"* was
answering the **demand** question, not "Orders Pending Approval by Accounting".
Reading it as the latter would have repointed a live report on an answer that
was never given, so that item stays open — with Deposit Review named as the
leading candidate and the reasoning shown.

## 2026-09-11 — one app for every manual number, with the sheet back in the middle

### Changed — `deploy/goals_web_app/` → `deploy/manual_data_app/`
The goals app covered **one** of the manual inputs the Sep-9 call actually
named. Re-read against the transcript, the ask was broader: *record an
incident*, production goals, rep sales goals — and the sign-off board adds
turnaround standards and (conditionally) part costs. Rebuilt as **one app with
a dataset registry** rather than four near-identical forms.

- **Adding a manual dataset is now a registry entry plus `setupSheets()`** —
  no new form code. `Index.html` generates itself from the registry; if adding
  a dataset needs an edit there, the registry is missing a field type.
- **Four datasets ship:** `goals` → `scorecard_goals_app` (unchanged contract,
  so `v2_scorecard_goals_resolved` and the three `v2_*_vs_goal` views keep
  working untouched), `incidents` → `safety_incidents`, `turnaround_standards`,
  `part_costs` → `part_cost_manual`. The last is gated on sign-off item 04 and
  is inert until something reads it.
- The old directory is **deleted, not deprecated** — it was never deployed, so
  there is nothing to migrate and leaving it would give two plausible apps to
  paste into Apps Script.

### Fixed — the script's Cloud project is not the data's Cloud project
`GCP_PROJECT` was doing two jobs: naming the project that runs the BigQuery
jobs *and* qualifying every table reference. The Apps Script project lives in
**`parasoldatalake`** while the data lake is **`voxdatalake`**, so every query
would have gone looking for `parasoldatalake.PlexTest.*` — a not-found error
that reads like a missing view rather than a misrouted project.

Split into `GCP_PROJECT` (runs and bills the jobs) and a new optional
`BQ_DATA_PROJECT` (where the tables are), the latter defaulting to the former
so a single-project setup needs no extra property. The load job now writes to
the data project while still running in the script's own.

### Fixed — a fresh deployment now explains itself
The first real deploy hit `Could not load: ScriptError: Script property
GCP_PROJECT is not set`, which is accurate and tells you nothing about where to
go. `getFormData()` now returns unset properties as a **state** rather than
throwing, and the form renders a setup panel naming each missing property, its
value, and whether the BigQuery advanced service is enabled — both are editor
settings rather than code, so a new project always needs them once. It also
says that properties are read per request, so fixing them needs a **reload**
rather than a new deployment version.

### Changed — the sheet is back, as a log nobody types into
`web app → Google Sheet (one tab per dataset) → BigQuery`, replacing the
previous direct `tabledata.insertAll`.

- **The sheet is the record of truth**; the BigQuery table is a mirror that
  `pushAll()` rebuilds from it. It survives a dropped table or a test→prod
  dataset swap, and it is readable by someone with no BigQuery access.
- **Nobody types into it** — the app is the only writer, and each tab says so
  in its header row. That keeps the break-the-sheet failure mode away while
  still getting a human-readable log.
- **The push is a load job, not a streaming insert**, which removes the one
  piece of user-visible weirdness the old design had to document: a saved row
  is queryable *immediately* instead of sitting in a streaming buffer for a
  few seconds looking like it hadn't worked.
- **A failed push does not fail the save.** The row is in the sheet; the form
  says the push lagged, and an hourly `pushAll()` trigger repairs it. Losing
  what someone typed for a reason unrelated to them is the worse outcome.
- **The load job is waited on** (`waitForJob_`). A load job is asynchronous —
  without this a failure is invisible and the form reports success for a push
  that never happened.
- Tabs stay **append-only**, so `WRITE_TRUNCATE` carries the full history
  across on every push and the newest-row-per-key semantics are unchanged.

### Changed — sign-off board rewritten so every item is answerable
`reference_vox_signoff_board` artifact, v8. Several items were addressed to
the data rather than to Jennilyn — *"what does `Product_Cost.part` key to?"*
is a question for whoever owns that table, and she could not have closed it.

- Every item is now **pick an option, name a person, confirm a date, or supply
  a number**, grouped by which.
- **Each carries a stated default** (*"if we don't hear"*), so silence closes
  an item instead of parking it — which is what makes the list clearable in
  one meeting.
- The three genuinely blocked on Plex data entry are grouped under a heading
  that admits they can't be defaulted, so it is obvious those are the only
  real carry-over.
- Options trimmed where a third was a variant rather than a real branch
  (revenue target, accounting status, production goals); kept where the
  branches are genuinely different (cost source, cycle count metric).

### Removed — transcript quotes from anything that gets pasted into Apps Script
`Code.gs` / `README.md` quoted the Sep-9 call verbatim with attribution. Those
files are pasted into a project Jennilyn may be added to, the way she added us
to hers. The reasoning is kept; the quotes and names are gone. The full
transcript record stays in `meetings-reference/` and `CHANGELOG.md`, which
don't leave the repo.

## 2026-09-09 (last) — three open questions closed from data

None of these needed a meeting. Each was answered by querying something.

### Answered — where destructions are logged. Plex calls it `Scrap`.
- Jennilyn's open question: *"destructions is like a disposition, but I'm not
  sure where we would find that... I actually need to ask because I'm not sure
  where they note that they destroyed something."*
- Extracted **`Quality_v_Final_Disposition`**, **`Quality_v_Initial_Disposition`**
  and **`Quality_v_Disposition_Type`** and read the value lists in full:

  | List | Values |
  |---|---|
  | `Final_Disposition` | *(blank)* · Re-introduce · Return · Rework · **Scrap** · Use as is |
  | `Initial_Disposition` | *(blank)* · Hold · Return · Rework · Scrap · Sort & Rework · Sort & Scrap · Use as is |

- **There is no "Destroy" value. Plex calls destruction `Scrap`** — which is
  why searching for a destruction field found nothing. Destroyed material is a
  nonconformance record whose **final** disposition is `Scrap`.
  `Quality_v_Disposition_Type` came back with **0 rows**, so the other
  candidate home for the concept is eliminated rather than left open.
- **New `quality_disposition_cost_report`** groups nonconformance cost and
  quantity by what was *done* with the material rather than by problem
  category. Destruction $ is now a filter (`disposition_class = 'Destruction'`).
  0 rows today because the quality tables are empty — but the value lists are
  real, which is what made this answerable now.
- **⚠ Rework deliberately NOT settled.** It exists both as a disposition here
  and as a container inventory status, and Jennilyn named the **container**
  one: *"rework should have the inventory status of rework."* Those are
  different populations that will not agree. This report exposes the
  disposition view; the container-status version is not built, because it
  needs a per-container cost. Documented rather than silently picked.
- The dollar figure is Plex's own `Quality_v_Problem.Cost`, so it needs no
  external cost table — but it may be patchy, so **`records_missing_cost`**
  ships beside it rather than letting a half-populated total read as a small
  number.

### Answered — revenue goals existed all along, as the company-wide sales goal
- **All 12 monthly revenue goals loaded**, and `v2_revenue_vs_goal_report` now
  returns a real goal and variance (Sept: **$65 actual against $5,040,000**)
  while the untouched original still returns `NULL` — the migration seam
  working exactly as designed.
- **Loaded into `scorecard_goals_app`, not `scorecard_goals`.** The latter is
  replaced `WRITE_TRUNCATE` on every spreadsheet push, so a hand-loaded row
  there would vanish the next time somebody saved the sheet. This is what the
  append-only override layer is for.
- **⚠ It rests on a stated assumption.** The figures are copied from the
  **company-wide sales goal**, the only company-wide monthly target that
  exists anywhere in BigQuery — it was hardcoded as a 12-row `UNION ALL`
  inside `VoxScorecardsLive.vw_sales_mtd_vs_goal`, which measures it against
  `vw_sales.amount` by `date_approved`, i.e. **ordered, not shipped.** Revenue
  and Sales are deliberately different metrics here, so using one target for
  both is a business call, not an equivalence the data proves. Every loaded
  row carries a `note` saying so, and retracting them is one tombstone away.
- Confirmed there is **no revenue-goal or production-goal table** anywhere in
  `VoxScorecardsLive` (all 39 tables and views listed), which matches
  Jennilyn's *"revenue goals exist and we could frontload... the production
  ones usually don't."*

### Answered — cycle counting is under Part, not Warehouse
- `reports-list/warehouse.md` and `catalog/plex_warehouse_views_catalog.md`
  had `Warehouse_v_Cycle_Count` / `_Line` marked ❓ estimated-only. They are
  now **confirmed absent** — the ODBC driver returns "Base table … not found".
- But cycle counting is alive under the **Part** module:
  **`Part_v_Cycle_Inventory`** (`Location`, `Accuracy`, `Accounted_For`,
  `Moved`, `Unaccounted_For`, `Cycle_Inventory_Date`, `Cycle_Inventory_By`,
  `Accuracy_Quantity`), plus `Part_v_Cycle_Count_Type`,
  `Part_v_Cycle_Frequency` (`Accuracy_Threshold`) and
  `Part_v_Container.Cycle_Inventory_Status`.
- **The same Part-not-Warehouse trap as on-hand inventory**, where
  `Warehouse_v_Part_Quantity` was the intuitive guess and `Part_v_Container`
  was the real carrier. Now in `docs/CHEATSHEET.md` as a general rule: when a
  warehouse-shaped concept comes back missing, look under Part before
  concluding Plex can't do it.
- Cycle Count moves from 🔍 *candidate* to 🎯 *buildable, awaiting a scope
  decision*. Nothing is extracted yet and row counts are unknown.

### Fixed — a cost source that looks right and is not
- **`VoxScorecardsLive.Product_Cost` is not usable**, and it is the obvious
  thing to reach for whenever a report needs a part cost and Plex's cost
  tables are empty. Tested: 199 rows of `part` + `cost_ea` joining to **5 of
  6,221** Plex parts and **none** of the `33` parts. Its `part` values are
  bare stems (`12335`) against Plex's full numbers (`12335-01VOXNU-1`), and it
  contains duplicate rows. Even stem-matching fails almost everywhere.
- Recorded in `docs/CHEATSHEET.md` and on
  `inventory_valuation_total_report.md`, because this nearly went the other
  way: it was about to be reported as unblocking deviation value and Rework $,
  and only the join test caught it. **Ask what its `part` column keys to
  before building on it.**
- Consequence: **deviation value and container-based Rework $ are still
  blocked** on a cost source, but the question is now specific rather than
  open-ended.

## 2026-09-09 (later still) — two goal sources, side by side

Goals can now be edited in a **web app** instead of a spreadsheet, without
cutting over: both sources run in parallel and the scorecard picks per goal.

### Added — `scorecard_goals_app` and `v2_scorecard_goals_resolved`
- **A second goal table**, `scorecard_goals_app`, created by hand in
  `PlexTest` and `PlexProd`. Same columns as `scorecard_goals` plus
  `is_deleted`. **Append-only**: every save inserts a row and the newest per
  `(metric, period_month, scope)` wins, so two people editing the same goal
  minutes apart cannot lose each other's write, and every edit stays as
  history.
- **`v2_scorecard_goals_resolved`** is the seam: **app first, sheet as
  fallback.** A goal entered in the form wins; a goal absent there falls
  through to the spreadsheet, so nothing goes blank mid-migration.
- **Deleting is a tombstone, not a delete.** `is_deleted = TRUE` means "the
  app has nothing to say about this key", which restores the *spreadsheet*
  value rather than blanking the tile — the only sensible reading while both
  sources are live.
- Exposes **`goal_source`** (`app` / `sheet`) so it is always visible which
  source fed a given goal.

### Added — `v2_*_vs_goal` views, generated rather than copied
- `v2_revenue_vs_goal_report`, `v2_sales_vs_goal_report` and
  `v2_production_vs_goal_report` are **generated** by
  `scripts/gen_v2_goal_views.py` from the three originals, with the single
  goal-source `FROM` swapped to the resolver. Edit the original and re-run
  the generator; never hand-edit them.
- **The originals stay deployed and unchanged**, so Looker Studio migrates
  **one tile at a time** rather than in a cutover. Verified: each v2 view
  returns *exactly* what its original returns while the app table is empty
  (sales 69 = 69, production 2 = 2, revenue 1 row) — so adopting them changes
  nothing until someone uses the form.
- The generator **refuses to run** if an original stops referencing the goal
  table exactly once, rather than silently producing a wrong copy. It caught
  the revenue view naming the table in a header comment on the first run.
- `goal_source` is deliberately **not** surfaced on the v2 report views —
  that keeps each generated file a minimal diff from its original. Query the
  resolver directly to see provenance.
- The resolver is listed in **both** the sales_orders and work_orders configs
  on purpose: goal views live in both pipelines and each must be able to
  create its own dependency without waiting on the other's run. The SQL is
  identical, so whichever runs second replaces an identical view.

### Added — `deploy/goals_web_app/`
An Apps Script web app (`Code.gs` + `Index.html` + README), modelled on
Jennilyn's existing sales-KPI form. *"I don't want to do it in a sheet
because people tend to break the Google Sheets all the time."*

- **Scope dropdowns are read from the reports, never typed.** `scope` is an
  exact string join, so a typo produces a NULL goal that reads as 0% forever
  with no error — the live example being Plex's `Encapsulating` against the
  tile's "Encapsulation". Options come from `sales_mtd_summary_report` and
  `production_monthly_by_workcenter_group_report`, which makes that class of
  mistake impossible.
- **Shows the running sum of rep goals against the company-wide target as you
  type** — Emilio's ask on the call. The two are allowed to differ (turnover;
  $5,040,000 team vs $4,690,000 across eight reps), so it reports the gap
  rather than blocking on it.
- Enforces the month being the **1st** (reports group by month, so a
  mid-month goal would form its own bucket and never match), rejects negative
  and non-numeric values, and stores company-wide as a blank scope to match
  what the reports emit.
- Writes via `tabledata.insertAll` rather than DML, because BigQuery limits
  concurrent DML on a table and a shared form can hit it. The cost is a few
  seconds before a saved row is queryable — documented, with a warning not to
  save twice.
- `skipInvalidRows: false` on purpose: schema drift should fail loudly rather
  than quietly write a goal no report will match.
- The README carries the trap that bit Jennilyn: **saving Apps Script code
  does not update a live web app** — it needs a new version deployed, and the
  URL can change.

### Verified
Precedence and fallback tested against the 68 real goal rows on `PlexTest`:
an app row for a key the sheet already had flipped that key to `app` **with
the row count unchanged at 68** (the override displaced its twin rather than
duplicating it), and a tombstone for the same key fell back to the sheet's
**60,000** exactly. Test rows removed; the app table is empty until the form
is used.

**Not yet in `PlexProd`** — the four views arrive there on tonight's
scheduled production run. Not forced manually, since a prod run emails the
team.

### Sunset plan
When the spreadsheet ETL goes: delete the three original views, drop the
`v2_` prefix, delete the `sheet` branch from the resolver (it becomes a thin
read of the app table), and delete the generator. No consumer of the `v2_`
views has to change.

## 2026-09-09 (later) — the Sep-9 meeting

`meetings-reference/sep-9/`. Four open questions answered, and Jennilyn fixed
one of them **in Plex** rather than in our SQL, which changed live numbers.

### Changed — WIP is Pending Fulfillment + Hold. The broad/strict ambiguity is closed.
- Open since 2026-09-04, when she had defined WIP two incompatible ways in one
  conversation. Her ruling: *"really, it should just be pending fulfillment. I
  guess hold as well would be WIP because it was sold but it hasn't shipped
  yet. So it just be those two statuses"*, and *"we don't want to count
  pending sales approval because that's not considered an order yet."*
- The old filter was "not a quote, not cancelled", which under Vox's status set
  also swept in **Pending Sales Approval, Deposit Review and Closed**.
  **WIP fell from $43,723 to $17,950** once corrected — the old figure was
  inflated by roughly 2.4x.
- Also nets `Quantity_Shipped` off the release, per *"if partials have
  shipped, we only want the WIP as the value of all of the order lines that
  haven't shipped yet."*
- **The Pipeline double-count is eliminated, not just measured.** Quote and
  Pending Sales Approval can no longer appear in WIP at all, so
  `also_counts_in_pipeline` is now a hardcoded FALSE (kept by name for
  downstream consumers) and `is_on_hold` replaces it as a real flag.

### Changed — demand now excludes unapproved orders, because Plex says so
- *"I did change it in Plex because I saw that it was showing demand for
  deposit review and pending sales approval. We don't count those as demand
  until they're pending fulfillment."* Confirmed live the same day:
  **`Include_In_MRP` is now 1 on exactly Pending Fulfillment and Hold**, and 0
  on Quote, Pending Sales Approval, Deposit Review, Closed and Cancelled.
- **This needed no code change**, because the demand gate was already Plex's
  own flag rather than a hardcoded status list. Order demand in
  `inventory_available_to_sell_report` dropped from **508,807 units to 5,000**
  on its own. That design choice paid for itself within a day.
- **The `_firm_` columns are deleted rather than kept.** Their definition
  (`Hold = 0`) would now wrongly drop the `Hold` status she explicitly wants
  counted, and a stale second reading is worse than none. Availability is down
  from four columns to two — `available_vs_orders` and
  `available_vs_total_demand` — the only remaining choice being whether
  BOM-exploded demand counts, which for `33` parts it must.
  `order_demand_from_held_orders_qty` keeps the Hold portion visible.

### Fixed — a report had been silently dead, and nobody could have noticed
- **Vox cut the sales-order status list from 10 to 7** in the same pass:
  **Pending Payment Review (2638), Pending Shipment (2639) and Quote Lost
  (2655) no longer exist.**
- `sales_orders_pending_accounting_approval_view.sql` filtered
  `PO_Status_Key = 2638`. It returned 0 rows and would have returned 0 rows
  forever, reading as "no orders pending approval" rather than "this filter
  can never match". A repo-wide sweep for the three dead keys found this as
  the only view filtering on one (the other hits were comments).
- Repointed to **Deposit Review**, matched on the status **name rather than
  the key** — a vanished key is what broke it. **It now returns 2 real rows.**
  This is the second inference about what "by Accounting" means, and the first
  was already flagged unconfirmed, so it still needs Jennilyn; the `status`
  column is in the output so a reader can see what produced each row.

### Confirmed — decisions that needed no code change
- **The `33` part rule stays name-based.** *"The 33 is the most reliable
  way"* — she explicitly rejected switching to a part-type dropdown because it
  would break the rule. Worth recording, since scanning a part number looks
  like the fragile choice and isn't.
- **Container statuses: exclude rework, lab analysis, defective and expired.**
  *"Once the container is reworked, it won't be in a rework status anymore. And
  at that point it will be inventory."* The current on-hand list (OK, Hold,
  Inspection Required, Hold for Design Order) already does exactly this, so
  the open question closes with no change — and the earlier suggestion to
  *include* Rework as available supply was **rejected**.
- **The goal discrepancy is accepted, not a bug to fix.** *"We'll have both.
  So we'll have the total month goal like for the team and then we'll have
  their individual goals... even if their individual goals don't add up to this
  goal, we're just going to sum everything for the team."* The
  $5,040,000-vs-$4,690,000 gap is by design, caused by rep turnover.
- **Revenue goals exist and can be front-loaded; production goals usually
  don't exist.**

### Still open after this meeting
- **Where destructions are logged.** *"I'm actually not totally sure...
  I actually need to ask because I'm not sure where they note that they
  destroyed something."* Assigned to Jennilyn.
- **Deviation value** = pieces affected x part value, dated by effective
  date — but *"I need them to test this more"* before building.
- **Rework $ should come from the container `Rework` inventory status**, not
  the quality nonconformance category. Not built: the quantity is reachable
  today, the dollar value needs a cost source, and inventory valuation is
  still empty.

## 2026-09-09

### Added — `inventory_available_to_sell_report`, and the real reason OOS was empty
Jennilyn asked directly (email, 2026-09-04) where to see **Quantity
Available**: *"Traditionally, we use Quantity on Hand − Quantity (Sold,
Demand, Allocated, etc)."* Amber answered with two Plex screens, and the
screenshots of them settled a question this repo had been guessing at for
weeks.

- **`Sales_v_Release_Allocation` was never going to work, and that is why
  `inventory_out_of_stock_report` returned 0 rows for its entire life**
  against a count of 5 on Jennilyn's own sheet. It has 0 rows in `PlexTest`
  and `PlexProd` and always has. Allocation is a **picking/staging** concept
  — which container is committed to which shipment — not demand. The docs
  had been recording this as "genuinely empty upstream," which is true and
  entirely beside the point.
- **Demand lives on sales-order releases.** Plex's own "Sales Order Line
  Inventory Check" screen splits it into **Orders** (the part is on an order
  line), **Order Reqd** (a parent finished good is on order and this part is
  a component) and **Job Reqd**. `Sales_v_Release` — already extracted —
  carries `Quantity`, `Order_Quantity` and `Quantity_Shipped`. Note
  `Sales_v_PO_Line` has **no quantity column at all**; the quantity is on the
  release.
- **Which statuses count as demand is now Plex's answer, not ours:**
  `Sales_v_PO_Status.Include_In_MRP`. Read live across all 10 statuses — it
  is 1 on Pending Sales Approval, Deposit Review, Pending Fulfillment,
  Pending Payment Review, Pending Shipment and Hold, and 0 on Quote, Quote
  Lost, Closed and Cancelled. So quotes and cancellations drop out for free,
  and a status added later keeps tracking. It deliberately does **not** gate
  on `Open_Status`: the `Hold` status carries `Open_Status = 0` but
  `Include_In_MRP = 1`, because held goods are still owed to a customer.
- **`Part_v_Flat_BOM` and `Part_v_BOM` extracted**, for BOM-exploded
  component demand. This is not optional decoration: verified 2026-09-09
  that **not one `33` part appears in the availability calculation without
  it** — they have neither containers nor direct sales orders, so their
  demand arrives entirely through the finished goods that consume them,
  which is exactly the population the OOS tile is about. Flat_BOM is
  pre-flattened (per-unit quantity already extended through intermediate
  levels), so this is a multiply-and-sum, not a recursive CTE.
- **Four availability columns published, not one.** `available_vs_orders`,
  `available_vs_total_demand` and the two `_firm_` variants, matching the
  four boxes in the screen's own "Available to Sell" panel — because which
  one is "Quantity Available" is a business definition. Same for the
  approval question: `PO_Status.Hold` separates orders that have cleared
  approval/deposit from those that haven't, and **the gap is material** — on
  `PlexTest`, part `93127-00MAXW1-1` carries 10,000 units of Pending Sales
  Approval demand against 1,500 of Pending Fulfillment. Both are exposed and
  flagged rather than silently resolved.
- **"Job Reqd" is deliberately absent.** It needs `Part_v_Job`/`Part_v_Job_Op`,
  0 rows on this tenant every time they have been checked; the column would
  be a confidently-wrong zero. First thing to add when jobs carry real rows.
- Verified live on `PlexTest`: **71 parts, 41 with inventory, 30 with real
  open demand totalling 508,807 units** (454,800 of it firm).

### Changed — `part_on_hand_inventory_report` matches Plex's Inventory Summary screen
- Adds **`revision`, `on_hand_weight`, `container_locations`, `unit` and
  `part_key`**, giving column-for-column parity with the VisionPlex
  "Inventory Summary" screen Amber named as the place to see on-hand
  (Part Number / Revision / Description / Containers / Quantity / Weight).
  Weight is `Net_Weight`, **not** `Gross_Weight` (which includes the
  container's own tare) nor `Part_Operation_Weight` (a per-operation
  standard, not what is physically in the container).
- **`part_key` exists so the container filter stops being copy-pasted.**
  `inventory_available_to_sell_view` reads this report instead of
  re-deriving on-hand for a third time — three copies of that filter is
  precisely how the `Active = -1` bug survived in all three at once.

### Changed — `inventory_out_of_stock_report` is now a filter, not a calculation
- Rewritten to `SELECT` from `inventory_available_to_sell_report` with
  Jennilyn's three conditions unchanged (`33%`, minimum quantity > 0,
  availability negative, excluding Custom). It uses the widest availability
  reading on purpose: for an out-of-stock **alert**, surfacing a part that a
  soon-to-be-approved order will exhaust beats finding out afterwards. The
  narrow figure ships beside it as `quantity_available_firm_only`.
- **Still expected to return 0 rows until the BOM extraction has run** —
  documented as such rather than presented as verified.

### Fixed — docs that were confidently wrong
- **`docs/CHEATSHEET.md`** — the out-of-stock rule said availability was
  "on-hand − allocated". Corrected, with the release-based demand model, the
  full `Include_In_MRP`/`Hold` status table, and the `Sales_v_PO_Line` has
  no quantity column trap added.
- **`docs/reports/part_on_hand_inventory_report.md`** — dropped two stale
  flags: "not yet verified against real quantities" (it reconciles exactly
  with Plex's Inventory Status Summary) and the open "Current QTY Available
  is on-hand minus something we can't find" question, which is now answered
  and has its own report.
- **`reports-list/supply-chain.md`** — the 2026-08-21 "Scheduled Job
  Requirements" lead (BOM explosion vs on-hand) is now half-built; recorded
  what differs, namely that this explodes sales-order demand rather than
  scheduled-job demand.

### Verified after deploy (same day, real run)
`terraform apply` + `plex-etl-sales-orders-test`, then every view queried
directly:

- **The Sep-4 price fix is finally verified.** `raw_Sales_v_Price` landed (4
  rows) and the two tiles that had read **$0 across 35,201 units** now carry
  real money: **WIP $43,723, Sales MTD $17,950.** That fix had been sitting
  unverified since Sep-4 purely because the extraction had never run.
- **BOM extraction works and was decisive.** 431 `Flat_BOM` rows, 137
  `Part_v_BOM` rows, **635,362 units of BOM-exploded component demand across
  11 parts.** Before it, no `33` part appeared in the availability view at
  all; after it, `33127-01VOXNU-1` shows **305,000 units of demand and
  −305,000 availability.**
- **The flat-BOM quantity assumption checked out as far as this tenant
  allows:** 81 (parent, component) pairs exist in both the flat and
  single-level BOM and the quantities are **identical on all 81**, with
  **max BOM_Level = 1**. The multi-level case remains unproven because no Vox
  BOM is deeper than one level yet — noted in the SQL header rather than
  claimed as verified.
- **`inventory_out_of_stock_report` still returns 0, and now for a precise
  reason that is not a bug:** both `33` parts on the tenant have
  `Minimum_Inventory_Quantity = 0`, which the rule treats as "not assigned".
  The part short by 305,000 units is therefore correctly excluded. **The
  report cannot fire for anything until minimum inventory quantities are
  entered in Plex** — data entry, not code. An earlier count of "7 parts, 5
  with a minimum above zero" predates a `PlexTest` reset and cannot be
  reconciled against current data.

### Fixed — the test pipeline has its own config file, which the first deploy missed
- `reports/test/sales_orders.yaml` is a **separate file** from
  `reports/sales_orders.yaml` (Terraform's `sales_orders_config_test` points
  at it), so the first apply + run loaded **22 extractions, not 24** and
  silently produced no BOM tables at all while still exiting 0. Both files now
  carry the two BOM extractions and the new `bq_view`, in the same order.
  **Any change to a pipeline's extraction or view list has to be made in both
  files** — the test config is not generated from the prod one.

### Notes
- **Finished goods have no on-hand stock at Vox**, confirmed in both the live
  Plex screens and BigQuery — everything sits as components, packaging and
  WIP, because Vox builds to order. So an FG part with an open order shows
  negative availability, correctly. Worth knowing before anyone reports it
  as a bug.
- `Part_v_Flat_BOM` was created in both datasets with its real ODBC-declared
  schema ahead of the first extraction, so the new view could be dry-run and
  queried before deploy rather than "checked against a stub". The ETL
  overwrites it on the next run.

## 2026-09-04 (later)

### Fixed — inventory reported 0 rows for weeks because two filters were inverted
- **`Part_v_Container.Active` and `Part_v_Container_Status.OK_Status` hold
  `1/0`, not `-1`.** Three views — `part_on_hand_inventory_view`,
  `inventory_out_of_stock_view`, `inventory_risk_analysis_view` — filtered
  `= -1` and therefore matched **nothing**. `raw_Part_v_Container` had **122
  real rows** the entire time. Every doc, including this changelog and
  `docs/CHEATSHEET.md`, had been repeating "upstream extract still empty" as
  the explanation. It never was.
- **`docs/CHEATSHEET.md`'s boolean table was the source of the error** and is
  now corrected, with a warning that the `Part_v_*` / `Sales_v_*` split is not
  a reliable guide — the column has to be checked. The original entry cited a
  2026-08-11 "confirmed live" note, which is exactly how a wrong fact survives.
- **The status test is no longer `OK_Status`,** because it cannot express Vox's
  rule (Jennilyn, Sep-4): on-hand = **Hold + Inspection Required + OK + Hold
  for Design Order**, excluding **Defective and Expired**. Against the real
  lookup `OK_Status` is **0 on Hold and Inspection Required** (which must be
  included) and **1 on Allocated, Loaded, Shipped and Staged** (which must not
  be, or shipped goods count as on-hand). The four statuses are now named
  explicitly.
- **Dropped the `Container_Status` lookup join.** Nothing selected from it, and
  the extracted copy is **stale**: Plex has 16 statuses including
  `HOLD FOR DESIGN ORDER` (key 10281); the raw table has 15 and is missing
  exactly that one. An INNER join would silently drop containers in any status
  the stale lookup hasn't caught up with — the same failure already fixed in
  the 4 Daily Reports. Filtering on the container's own status string avoids it.
- **Verified against Plex's own UI.** The corrected view returns
  **1,164 OK + 2 Hold = 1,166 active containers**, matching Vox's "Inventory
  Status Summary" screen exactly (OK 99.83%, Hold 0.17%, total 1,166). 91
  inactive Hold containers are correctly excluded.

### Added — sales order LINE price, fixing the $0 tiles
- **`Sales_v_Price` extracted** (keyed on `PO_Line_Key`) and wired into
  `sales_mtd_by_status_change_view`, `sales_order_value_by_status_view` and
  `pipeline_plex_value_view` as the **primary** price, with
  `Part_v_Customer_Part_Price` demoted to fallback.
  Jennilyn, Sep-4: *"No, it'll always have a price in there. So it needs to be
  the line item price."* The customer price list matched nothing for the 7 real
  Pending Fulfillment orders, which is why WIP and Sales MTD both read **$0
  across 35,201 real units** — not a broken join, since quote-stage orders
  priced fine through it ($900,975); those parts simply have no list row.
- Each view now exposes **`price_from_fallback_list`** so a row priced off the
  generic list rather than its own order line is visible, not silently mixed in.
- Tier rule: prefer `Primary_Price`, then lowest `Breakpoint_Quantity`, then
  most recent `Effective_Date`; inactive rows dropped.

### Added — real goals loaded, and they already existed
- **`VoxScorecardsLive.sales_goals` is a real maintained table** — 8 reps x 7
  months (Jun-Dec 2026) — and the company-wide monthly figures were sitting
  hardcoded as a 12-row `UNION ALL` inside `vw_sales_mtd_vs_goal`'s SQL. Both
  were loaded into `scorecard_goals` **by query, not retyped**, so there is no
  transcription risk. 4 placeholder rows deleted; 68 real rows in.
- **Nothing was fabricated to fill the gaps.** Revenue and production goals
  stay EMPTY because no real source exists for either — both live in Google
  Sheets nobody has exported. Entering the scorecard's rounded display values
  ($4.7M, 100.00M) would have made every "% to Goal" subtly wrong forever with
  nothing recording where the numbers came from.
- **A discrepancy worth surfacing:** the company-wide September goal is
  **$5,040,000**, but the eight per-rep goals sum to **$4,690,000**. Two
  different numbers, both currently driving the live scorecard. Loaded both,
  distinguished by `scope`, and flagged rather than reconciled.
- Verified end to end: `sales_vs_goal_report` now returns all 8 reps plus
  `(company-wide)` with real targets at 0% (the test tenant has no rep-assigned
  sales), and `(no rep assigned)` — the test data — correctly flagged
  `sales_without_goal`. The FULL OUTER JOIN is doing exactly what it was built
  for.

### Changed — ready-to-ship is no longer priced off a guess
- `shipping_pending_revenue_view` now prefers **shipper price → sales ORDER
  LINE price → customer list**, and exposes **`price_source`** naming which was
  used. The Shipper_Line → Release → PO_Line bridge was already in the view, so
  the order-line key was sitting there unused. This substantially answers the
  open "estimate or units only?" question: the order line's own agreed price is
  neither a guess nor unavailable before shipment.

### Research — three open questions answered from data, not opinion
- **Work centre groups confirmed:** Blending, Bottling, Encapsulating,
  Labeling, Pre-Weigh, Preparation, Printing, Rework. Bottling and Labeling
  match the tile names exactly; only "Encapsulation" differs (`Encapsulating`).
- **Two-rep orders don't exist yet** — 0 of the orders carrying a rep have more
  than one, so the credit-split question is currently moot.
- **Ship date vs invoice date is currently moot too** — on the one shipped line
  they are identical, and no shipped line lacks an invoice date.
- **The out-of-stock count lines up:** Plex has **7 parts starting with 33 and
  exactly 5 with a minimum quantity above zero** — matching the count of 5 on
  Jennilyn's own sheet. On-hand is fixed; the only missing piece is the
  sold/demand figure, and `raw_Sales_v_Release_Allocation` has **0 rows in both
  environments**.
- **Container statuses:** `Rework` carries `Include_In_MRP = 1` (Plex treats it
  as available supply) while `Lab Analysis - Sample (Shipped)` carries `0` and
  its name says the sample has gone. Recommended include/exclude respectively —
  neither currently holds a container, so the stakes are low.

### Notes
- All six modified views dry-run clean. `terraform plan`: **0 to add, 8 to
  change, 0 to destroy.** Not applied — apply is blocked by the local
  permission classifier.
- The price fix **cannot be verified until the extraction runs**, since
  `raw_Sales_v_Price` does not exist yet. Syntax was checked against a stubbed
  table. Re-verify after the next `plex-etl-sales-orders-test` run.

## 2026-09-04

### Added — goals now have a home, and every "% to Goal" tile is buildable
The biggest open item on the scorecard is closed. Goals live in a Google Sheet
(where people can actually edit them) and reach BigQuery via an Apps Script.

- **`scorecard_goals` table created by hand in `PlexTest` and `PlexProd`.**
  **Not managed by Terraform, not created by the ETL** — the pipeline only
  reads it. Long format, one row per `(metric, period_month, scope)`, because
  the three grains genuinely differ: revenue is company-wide, sales goals are
  per rep, production goals are per work centre group. A wide table couldn't
  hold all three without NULL-padding or three tables to keep in sync, and
  long format makes a new metric a new row rather than a schema migration plus
  an Apps Script edit. Full column list and rebuild DDL in
  `docs/reports/scorecard_goals.md`.
- **`deploy/goals_sheet_to_bigquery.gs`** — the Apps Script. `WRITE_TRUNCATE`
  so the sheet is the single source of truth (an append-only load would
  accumulate duplicate goals for a month and quietly double every tile);
  **refuses to push an empty sheet**, which would otherwise blank every goal
  tile; declares its schema rather than autodetecting, since autodetect on a
  month of round numbers lands `goal_value` as INTEGER and breaks the next
  push containing a decimal; skips and logs bad rows instead of failing the
  whole load.
- **Three new `bq_view`s**, each kept inside a single pipeline so neither
  depends on a view the other creates:
  - `revenue_vs_goal_report` (`sales_orders.yaml`) — LEFT JOIN on purpose, so
    a month with revenue but no goal yet still shows rather than the tile
    vanishing because somebody hasn't filled in next month.
  - `sales_vs_goal_report` (`sales_orders.yaml`) — FULL OUTER JOIN, so a rep
    with a target and no sales yet shows at 0%. That's the case someone is
    actually checking at the start of a month; an inner join hides it.
  - `production_vs_goal_report` (`work_orders.yaml`) — same reasoning.
- **All three deployed and verified in BOTH datasets**, by querying each view
  directly rather than trusting job exit codes. `PlexTest`: Bottling **3,000 of
  5,000 (60%)**, Pre-Weigh **429 of 1,000 (43%)**, September revenue $65 against
  a $200,000 placeholder, and **0 unmatched scope names** on either the rep or
  work-centre-group join — the exact-string-match trap is not currently biting.
  `PlexProd`: all three exist and return 0 rows, correct on both counts since it
  has neither actuals nor goals yet.
- 4 placeholder rows seeded in `PlexTest` only, every one noted `PLACEHOLDER —
  replace from the sheet`; the first real Apps Script push replaces them.
  `PlexProd.scorecard_goals` left empty.

### Found — the scope join is an exact string match, and Plex disagrees with the tile names
- **Plex's work centre group is `Encapsulating`; the scorecard tile says
  "Encapsulation".** A mismatch produces a NULL goal, not an error, so it
  would read as 0% forever with nothing indicating why. All three views
  therefore expose `goal_without_sales` / `goal_without_production` flags to
  surface an unmatched goal row rather than letting it sit invisible. Same
  trap applies to rep names, including the literal `(no rep assigned)` bucket
  that unassigned orders collapse into.

### Changed — email subjects cut from 810 characters to ~45
- **`[Plex ETL] - {Category}: {Pipeline} — {date}`**, e.g.
  `[Plex ETL] - Sales: Orders — 2026-09-04`.
  The subject used to enumerate every `display_name` the run produced. That was
  fine at 2-3 reports per pipeline and became unusable once the scorecard work
  pushed `sales_orders` to 22 views: the real subject line hit **810
  characters**, wrapped over four lines in Gmail, and buried the one word that
  identifies the email. Longest subject is now **71 characters**, most are
  under 60. The full report list still ships in the body under "REPORTS
  PRODUCED", where it can actually be scanned. Removed the now-unused
  `display_names` local in `email_utils.py`.
- **Category alone was not enough, so the pipeline name is included.** An
  intermediate version used category only and was rejected on inspection:
  "Supply Chain" is shared by six pipelines (`inventory_activity`,
  `part_obsolescence`, `part_on_hand_inventory`, `purchasing_open_orders`,
  `purchasing_pending_requisitions`, `quality_supplier_returns`) and "Sales" by
  three, so six jobs would have arrived looking identical with the body's
  report list the only way to tell which had run. **Verified all 12 pipelines
  now produce distinct subjects.**
- **A leading category word is stripped from the pipeline name** so the common
  cases don't stutter: `Quality: Nonconformance` rather than "Quality: Quality
  Nonconformance", `Sales: Orders` rather than "Sales: Sales Orders". Exact
  leading-word match only, and never trimmed to nothing — a pipeline named
  exactly after its category keeps its full name instead of becoming
  "Quality: ".
- **Prod and test still share a subject, unchanged and deliberate.** The
  `_test` suffix is stripped so the two environments thread together rather
  than forking into separate-looking emails; PRODUCTION/TEST shows as a badge
  in the body. That's why 24 jobs produce 12 distinct subjects, not 24.
- **`run_date` deliberately kept.** Without it, every day's run for a pipeline
  collapses into one ever-growing Gmail thread, making a specific day's email
  materially harder to find. One line to remove if that's actually wanted.
- **⚠ Ships via Cloud Build, not `terraform apply`** — this is a code change to
  `email_utils.py`, baked into the container image. A Terraform apply will not
  pick it up.
- **DEPLOYED 2026-09-04.** Cloud Build `0113e1f1` succeeded and its `deploy-all`
  step moved **all 24 Cloud Run jobs** to `etl:6c33c51`. Confirmed the final
  code is in that image: `email_utils.py` was last written 22:58 UTC, the build
  was created 23:09 UTC, and there is no `.gcloudignore`, so the whole working
  tree was uploaded.
- **Provenance wrinkle, recorded not hidden:** the image is tagged `6c33c51`
  but contains changes that were still uncommitted when it was built (they are
  now in `15cded9`). The tag is a `git rev-parse` label taken at submit time,
  not a guarantee of what went in. **The next build from a clean tree makes the
  tag truthful again** — no action needed unless you're tracing which commit
  produced a running image, in which case treat `6c33c51` as "at least
  6c33c51".

### Changed — `terraform.tfvars` housekeeping (gitignored, not in this commit)
- **`image_url` bumped again, `:8ba5717` → `:6c33c51`**, matching what the
  Cloud Build run actually left on the jobs. This variable drifted **twice in
  one day**, which is the point: `lifecycle.ignore_changes` on `image` lets the
  live jobs run ahead of it by design, and it only matters when a rename
  destroys and recreates a job — that job comes up on this value. The comment
  block now says how to re-check it rather than narrating one past bump.
- Corrected the stale `report_subject` comment, which still described the old
  enumerate-every-report subject format.
- **Backed up to `gs://voxdatalake-terraform-state/plex-to-big-query/terraform.tfvars.backup`**,
  the path the file's own header documents. Bucket versioning confirmed
  enabled, so earlier copies stay recoverable. Contains no secrets — only
  Secret Manager *identifiers* (`plex-access-token` etc.), never values.

### Changed — renamed the Sales Orders job off its legacy generic name
- **`plex-etl` → `plex-etl-sales-orders`** and **`plex-etl-test` →
  `plex-etl-sales-orders-test`**; schedulers **`plex-daily-sync` →
  `plex-sales-orders-sync`** (`-test`/`-retry` variants follow automatically,
  since they derive from `var.scheduler_job`).
  Sales Orders was the *only* pipeline when it was built, so it took the
  generic name and kept it after the repo went multi-report. Every other
  pipeline is `plex-etl-<pipeline>` / `plex-<pipeline>-sync`, so
  `gcloud run jobs execute plex-etl-sales-orders-test` — the obvious guess —
  failed with `NOT_FOUND`. Same for `plex-daily-sync`, which sounds global but
  only ever triggered sales orders. This rename was already logged as a TODO
  in `docs/EMAIL_SCHEDULE.md`.
  Touched: `terraform/terraform.tfvars`, `terraform/variables.tf`,
  `deploy/cloudbuild.yaml` (**both** `_CR_JOB_TEST` and `_ALL_JOBS` — a job
  missing from that list silently never gets a new image again),
  `deploy/setup.sh`, `reports/test/sales_orders.yaml`, and 11 operational
  docs. `CHANGELOG.md` and the dated `CODE_REVIEW_*` docs were deliberately
  left alone — they're a historical record of names that were real at the time.
  Plan is exactly **6 to add, 1 to change, 6 to destroy**: the 2 Cloud Run
  jobs + 4 schedulers, all replacements. Both resource types have immutable
  names, and neither holds state.

### Fixed — `image_url` had silently gone stale, and the rename would have shipped it
- **`image_url` bumped `:2f235d2` → `:8ba5717`.** Every job's
  `lifecycle.ignore_changes` on `image` lets the live jobs drift ahead of this
  value by design, so it had fallen several deploys behind — all live jobs
  were verified running `:8ba5717` while tfvars still said `:2f235d2`.
  Normally that's harmless. **It is not harmless during a rename**: Terraform
  destroys and recreates the renamed jobs, and a recreated job is a brand-new
  job, so it comes up on whatever `image_url` says. Applying the rename
  without this bump would have quietly rolled the Sales Orders pipeline back
  to an older image, with nothing in the plan output indicating it. Caught by
  diffing `gcloud run jobs describe` against tfvars before applying.

### Added — buildable-now scorecard items from the Sep 1 requirements meeting
Everything the Emilio/Jennilyn meeting (`meetings-reference/Sep-1/`) asked for
that nothing was actually blocking. **Five new `bq_view`s, zero new
extractions, zero new Plex ODBC calls** — every one reuses raw tables this
pipeline was already pulling. Not yet deployed (`gcloud` reauth is expired,
see Known friction in `CLAUDE.md`).

- **`sales_mtd_by_status_change_report`** + **`sales_mtd_summary_report`**
  (`reports/sales_orders.yaml`) — "Sales MTD" as Jennilyn actually defined it:
  every order line whose order first entered **Pending Fulfillment** in a
  given month, dated by the status change, with the sales rep retained.
  *"Anything that moved into pending fulfillment status during that month is
  our sales month to date... it's the date of that status change, not the date
  of the order."*
  **This turned out to need no investigation at all.** `Sales_v_PO_Change` was
  already being extracted, and `sales_orders_report` has been computing
  exactly this ("Date Approved" = `MIN(Change_Date)` where
  `PO_Status_Key = 2073`) in production since long before the scorecard
  effort started. Status key 2073 = "Pending Fulfillment" is confirmed live on
  this tenant, not inferred — the full workflow is documented in
  `catalog/plex_catalog_index.md`.
  Deliberately a **different number from Revenue**, which is shipped units out
  of the Shipping module. Jennilyn was explicit these are not interchangeable.
- **`sales_revenue_run_rate_report`** — MTD revenue against days elapsed, plus
  the straight-line projection to month end. Serves the "94% into month"
  sub-metric and the MTD Run Rate tile. Pure calendar arithmetic over
  `sales_revenue_summary_report`; no new data. Uses calendar days, matching
  the existing scorecard's own `pct_into_month` field — flagged in case Vox
  means business days.
- **`pipeline_plex_value_report`** — the Plex half of Total Pipeline: orders in
  a Quote status or Pending Sales Approval, with dollar value.
  **Reading Jennilyn's words literally avoided a whole extraction.** She said
  *"the sales **orders** that have the status quote"* — an order status
  (`Sales_v_PO_Status.Is_Quote`), not `Sales_v_Quote`, which is a separate
  object with its own workflow. Building on the Quote module instead would
  have meant extracting Plex's automotive quote-pricing tables
  (`Sales_v_Quote_Price`, with `Escalation_Year`/`IRR`/`NPV`/`EBITDA` and
  `Sales_v_Quote_Part.Die_Cavity_Count`) that a supplement manufacturer almost
  certainly never populates. Confirmed by reading the schema catalog before
  writing any SQL.
- **`production_monthly_by_workcenter_group_report`**
  (`reports/work_orders.yaml`) — *"production by work center group by month,"*
  every group at once. Complements rather than replaces the 4 Daily Reports,
  which are per-day/per-workcenter and each hardcode one group. Also
  structurally immune to the `Part_v_Job_Op` join bug fixed on 2026-09-01:
  it needs neither Job nor Part, so it never makes that join.

### Changed — WIP ambiguity resolved into data instead of a debate
- **`sales_order_value_by_status_report`** gained `status_key`,
  `is_pending_fulfillment` and `also_counts_in_pipeline` columns. Jennilyn
  defined WIP two different ways in the same conversation — the broad *"not a
  quote, not cancelled, not shipped"* and the strict *"anything that is
  pending fulfillment"* — and they do not produce the same number, because the
  broad reading also sweeps in Pending Sales Approval and Deposit Review.
  Rather than pick one and hope, the view keeps the broad reading and exposes
  a flag so the strict figure is one filter away. `also_counts_in_pipeline`
  marks the rows that **double-count against Total Pipeline**, which counts
  the same Pending Sales Approval orders — surfaced in both reports rather
  than silently netted, since which tile owns those dollars is a business
  call.

### Added — `docs/CHEATSHEET.md` reference section
- New **"Reference — Status Codes, Conventions & Business Rules"** section,
  written because the same facts had been re-derived from scratch in three
  separate sessions. Covers: the **`-1` vs `1` boolean split** (the single
  most expensive gotcha here — `Part_v_*` uses `-1 = true`, `Sales_v_*`
  status lookups use `1 = true`, and guessing wrong yields a permanently
  empty view that never errors), the full Sales Order and Quote status key
  tables, the four **distinct** Vox scorecard metric definitions (Revenue vs
  Sales MTD vs WIP vs Total in Shipping — not interchangeable), the
  out-of-stock rule, the mandatory date-conversion pattern, the
  `SAFE_CAST`-both-sides rule, and the list of things Plex genuinely cannot
  produce.

### Notes
- All 5 new views **dry-run clean against `PlexTest`** (`bq query --dry_run`).
  `sales_mtd_summary_report` correctly fails dry-run only because its source
  view doesn't exist yet — it resolves once deployed in list order.
- Real data confirmed present for the new Sales MTD path before building:
  `raw_Sales_v_PO_Change` has 39 rows, 3 of them at `PO_Status_Key = 2073`
  across **2 distinct orders** — so this returns real rows, not zero.
- `terraform validate` passes; `terraform fmt` clean. `terraform plan` shows
  **18 to add, 2 to change, 9 to destroy** — every one of those 9 is a GCS
  object *replacement* (destroy + recreate with new content), not a real
  deletion. The plan also picks up the 2026-09-01 shipping views, which were
  pushed manually and never tracked in Terraform state, so applying syncs
  **prod** as well and fixes the Daily Reports still broken there.
- **Applied.** All 5 new SQL files confirmed in
  `gs://voxdatalake-report-configs/sql/`, and the 2026-09-01 shipping views
  are now properly tracked in Terraform state rather than existing only as
  manual `gcloud storage cp` pushes.
- **`plex-etl-work-orders-test` ran; `production_monthly_by_workcenter_group_report`
  confirmed created** by querying `INFORMATION_SCHEMA.VIEWS` directly.
- **All 4 new `sales_orders` views deployed and verified.** The rename was
  applied, `plex-etl-sales-orders-test` executed successfully, and every view
  was queried directly rather than trusting the exit code:
  - `sales_mtd_by_status_change_report` — 10 lines, **7 real orders**, 35,201
    units, September 2026. The status-change mechanism works as designed.
  - `sales_mtd_summary_report` — 1 rep, September 2026.
  - `sales_revenue_run_rate_report` — September at **$65**, straight-line
    projection **$488**.
  - `pipeline_plex_value_report` — **$900,975 across 15 orders, 32 lines**,
    every one in Quote status (nothing sits in Pending Sales Approval on this
    tenant right now).
  - `sales_order_value_by_status_report` — `is_pending_fulfillment` and
    `also_counts_in_pipeline` are live. **All 10 WIP rows are Pending
    Fulfillment and 0 overlap with Pipeline**, so the broad and narrow WIP
    readings currently return identical rows — the ambiguity is real but
    costs nothing today.

### Found — the missing prices are specific to Pending Fulfillment orders
- **WIP and Sales MTD both read $0** despite 7 real orders and 35,201 units,
  because not one of those order lines has a matching row in
  `Part_v_Customer_Part_Price`. This is **not** a broken join or a wrong tier
  rule: quote-stage orders price correctly through the same code path
  (`pipeline_plex_value_report` returns $900,975, with only 2 of 32 lines
  missing a price). Whatever is absent is specific to the parts on these
  particular orders. Two scorecard tiles read $0 until a price source is
  agreed — raised with the data scientist rather than papered over with a
  guessed fallback.

### Note — `PlexTest` figures churn; don't quote them as business numbers
- **The 2026-09-01 test figures are gone.** The tenant's practice data was
  rebuilt between then and 2026-09-04: shipping revenue $25,500 → **$65**,
  ready-to-ship $115,800 → **$413**, open caps 4,643,140 → **2,226,500**, and
  `bottling_job_open_report` 0 rows → **4 open jobs**. Nothing regressed; the
  views are unchanged. Treat any earlier session's test numbers as stale.
- **`PlexProd` is still effectively empty** — checked 2026-09-04, every
  production view returns 0 rows except `sales_order_value_by_status_report`
  and `sales_orders_pending_approval_report` (2 orders each, no prices). Prod
  fills at go-live; the 4 new views land there on its next scheduled run.

## 2026-09-01

### Changed — corrected per the Emilio/Jennilyn scorecard-requirements meeting
- **Discovered this morning's Revenue/WIP/"Total in Shipping" builds were on the wrong Plex module entirely**, by reviewing `meetings-reference/Sep-1/` (Otter + Gemini transcripts of the actual requirements meeting with Jennilyn Tockstein, the data scientist). Jennilyn was explicit and repeated: "the shipping revenue should just be the units that went out the door... I think we want to pull it from the shipping [module]... the sales one I think will be less reliable since it will not count in when we like close things short or ship partials." Everything built earlier today against `Sales_v_PO`/`Sales_v_Release` order value was the wrong source for these three tiles specifically (Sales MTD-by-status-change logic and the 4 Daily Report fixes were unaffected — those matched the meeting exactly).
- **Found the real Plex module — tree-confirmed via `catalog/full_schema_catalog.csv`, then live-confirmed the same session**: `Sales_v_Shipper`/`_Line`/`_Status`/`_Container`/`_AR_Invoice`/`_Line_Release`, none ever extracted by this pipeline before. Independently corroborated by `mapping/enabled-reports.md`: "Customer Shipping History Summary" and "Shipper History Summary by Part Group" are literally enabled Plex UI reports on this tenant, under Sales and CRM — Plex ships a canned report for almost exactly what Jennilyn described. Added all 6 views plus `Sales_v_Release_Allocation` (for the Out-of-Stock rule) as new extractions on `reports/sales_orders.yaml`, deployed, and verified with real data: 2 real shipments, one actually Shipped (17,000 units × $1.50 = $25,500, reconciling exactly against 17 real `Sales_v_Shipper_Container` rows), one still Open with 20,000 ready units. Real bug caught by checking live data instead of assuming: `Sales_v_Shipper_Status.Shipped` and `Sales_v_PO_Status.Is_Quote`/`Cancelled_Status` all use `1` = true, **not** the `-1` = true convention already confirmed elsewhere in this pipeline (`Part_v_Container.Active`, etc.) — booleans aren't universal across Plex views; would have been a silent bug if reused from memory.
- **`sales_revenue_summary_report` and `sales_order_value_by_status_report` rewritten in place** (same view names, per Emilio's call — no dead views left from the wrong turn):
  - `sales_revenue_summary_report` now rolls up the new `shipping_revenue_report` (shipped-unit revenue, `Sales_v_Shipper_Line.Quantity × Price`) by month and part group, instead of Sales-module order value. Verified: September 2026, $25,500 shipping revenue, 17,000 units.
  - `sales_order_value_by_status_report`'s WIP definition dropped `Job_Status` entirely, per Jennilyn: "we don't need the production status... if the order line isn't a quote, isn't cancelled, and isn't shipped, it's WIP." Now keys off `Sales_v_PO_Status.Is_Quote`/`Cancelled_Status` plus absence of a `Shipped` `Sales_v_Shipper_Line_Release` link. Verified: 32 real WIP lines across 15 orders, $875,475 total (a far richer real picture than the Job_Status version ever produced).
- **4 new views**, all live-verified with real data:
  - `shipping_revenue_report` — shipped-unit revenue detail, sorted by invoice date, part-group breakdown.
  - `shipping_pending_revenue_report` — "Total in Shipping": ready-but-unshipped unit value. Decided 2026-09-01: falls back to the customer price list when `Shipper_Line.Price` is 0 (Plex doesn't finalize price until actual shipment, confirmed on the one real pending shipment) — verified $115,800 ready value on 20,000 ready units, vs. $0 without the fallback. Also carries the "blanket order" flag Jennilyn asked for (`Sales_v_PO_Type.Blanket`, already confirmed live).
  - `shipping_daily_report` — packages/cartons shipped, orders shipped, revenue shipped, per day. Verified: 17 packages, 1 order, $25,500 for 2026-09-01.
  - `inventory_out_of_stock_report` — Vox's exact Out-of-Stock rule (Part_No LIKE `33%`, `Minimum_Inventory_Quantity > 0` — decided a literal 0 doesn't count as "assigned" — `quantity_available < 0`, excluding parts whose `Part_v_Part_Product_Type` indicates Custom). Reuses `part_on_hand_inventory_view.sql`'s already-confirmed on-hand pattern. 0 rows today — `Sales_v_Release_Allocation` (needed for the allocated-quantity half) is genuinely empty on this tenant, not a bug.

### Added
- **9 new `bq_view`s built for the Vox Nutrition Scorecard migration** — `sales_revenue_summary_report`, `sales_order_value_by_status_report` (both `reports/sales_orders.yaml`); `quality_cost_by_category_report` (`reports/quality_nonconformance.yaml`); `quality_fpy_by_area_month_report`, `mfg_job_open_caps_report`, `bottling_job_open_report` (all `reports/work_orders.yaml`); `inventory_valuation_total_report` (`reports/inventory_snapshot.yaml`); `inventory_avg_daily_usage_report` (`reports/inventory_activity.yaml`, converted its `bq_view` from a single mapping to a list to support this — safe against the currently-deployed `main.py`, which already normalizes both forms); `inventory_top_quantity_report` (`reports/part_on_hand_inventory.yaml`). All 6 touched `reports/*.yaml` updated in both prod and `test/` copies, plus 9 new `google_storage_bucket_object` Terraform resources (`terraform fmt -check` clean). **Zero new Plex extractions** — every view reuses already-extracted, already-confirmed-live raw tables or an already-deployed sibling report view (the "thin alias" pattern this repo already uses, e.g. `sales_orders_pending_approval_by_rep_report`). Business-rule calls made 2026-09-01 with Emilio, all matching this repo's existing conventions rather than inventing new ones: MFG_Job/Bottling_Job "open" = inverse of Completed/Cancelled/Hold status flags (same as `labeling_open_work_orders_report`); YTD FPY ships now with DPMO on a documented `Opportunities_Per_Unit = 1` placeholder, Sigma deliberately left uncomputed (a hand-rolled DPMO→Sigma approximation risked being subtly wrong in cGMP-adjacent reporting); Quality_Rework/MatDestr's `$` fields get a category+month rollup (`quality_cost_by_category_report`) rather than a guessed `Problem_Category` string match, since — a real correction to the 2026-09-01 migration-map doc's first pass — `Quality_v_Problem.Cost` already exists and is already exposed by `quality_nonconformance_report`, so this was never actually a "no Plex path" item. **Deployed and verified same day**: `terraform apply` (9 added, 12 changed, 0 destroyed) pushed all 6 configs + 9 SQL files to GCS, then all 6 affected test Cloud Run jobs were manually triggered and every new view queried directly against `PlexTest` — this repo's own house rule, since a clean job exit code has caused false confidence before (see 2026-08-23/24). 8 of 9 views created cleanly on the first pass; `sales_revenue_summary_report` failed with a real bug (below), fixed and re-verified same session.

### Fixed
- **`sales_revenue_summary_report` naming collision.** A subquery selected `DATE_TRUNC(date_approved, MONTH) AS date_approved FROM date_approved` — the bare column reference resolved to the enclosing CTE's own name (`date_approved`) instead of its column of the same name, so BigQuery tried to pass a whole `STRUCT<PO_Key, date_approved>` into `DATE_TRUNC` and rejected the view outright. Fixed by aliasing the inner `FROM date_approved` as `da_inner` and qualifying the reference. Caught by dry-running the view via the BigQuery REST API before redeploying — `bq` itself was unusable in this environment (`python3.12: command not found` from its wrapper script), so verification for this whole session went through direct `bigquery.googleapis.com/bigquery/v2/.../queries` calls instead.
- **`quality_fpy_by_area_month_report` returned 0 rows against real data, same day it was written.** Copied the Daily Reports' `Part_v_Production → Part_v_Job_Op → Part_v_Workcenter` join pattern to reach `Workcenter_Group`, but this view already keyed its `Workcenter_Group` join off `Part_v_Production.Workcenter_Key` directly — the `Job_Op` join was dead weight, and being an `INNER JOIN` it silently dropped every production row once real data landed, because this tenant's real `Job_Op_Key` values in `Part_v_Production` have since aged out of the current `Part_v_Job_Op` extract (Job_Op only reflects current/open operations; the production log is permanent). Fixed by removing the unused join entirely.
- **The same root cause was live in 4 already-deployed reports** (`encap_daily_report`, `blending_daily_report`, `labeling_daily_report`, `packaging_daily_report`) — previously invisible because `Part_v_Production` had zero rows on this tenant since they were built 2026-08-21, so "0 rows, benign" was the correct read at the time. It stopped being benign the moment real production data appeared. These 4 don't have the FPY view's luxury of dropping the join entirely (they still need `Job_Op → Job → Part` for `job_count`/`parts_run`), so each was changed from `JOIN raw_Part_v_Job_Op` to `LEFT JOIN` instead — a production row is never dropped just because its operation has since closed/archived; `job_count`/`parts_run` just go `NULL`-safe for those specific rows. Redeployed and reverified against `PlexTest`: `packaging_daily_report`/`blending_daily_report` now show real rows (Bottling Line 1 and Preweigh 1, both 2026-08-31/09-01, matching `quality_fpy_by_area_month_report`'s own real 100%-FPY read for the same production); `encap_daily_report`/`labeling_daily_report` correctly still show 0 — no real production has been logged against those workcenters yet, a genuine business fact now, not a join bug.

### Verified (real data, not just clean deploys)
- `sales_revenue_summary_report`: September 2026, 9 orders, $695,355 computed revenue.
- `sales_order_value_by_status_report`: 26 real (PO, Job) rows, $695,355 total order value — 0 currently flagged WIP/Ready-to-Ship, because every linked job is still "Scheduled" on this tenant, not Production or Completed.
- `mfg_job_open_caps_report`: 2 real open Encapsulation jobs (Job 83, Job 84), 4,643,140 combined caps pending.
- `quality_fpy_by_area_month_report` (post-fix): Bottling and Pre-Weigh both show real 100% FPY for August 2026 (3,000/3,000 and 429.185/429.185 good/total respectively), 0 rejected, DPMO 0 under the provisional Opportunities_Per_Unit=1 placeholder.
- Everything else (`quality_cost_by_category_report`, `inventory_valuation_total_report`, `inventory_avg_daily_usage_report`, `inventory_top_quantity_report`, `bottling_job_open_report`) creates cleanly but returns 0 rows — confirmed to be genuinely empty upstream extracts (`Quality_v_Problem`, `Part_v_Snapshot`, `Part_v_Cell_Production`/`_Depletion`, `Part_v_Container` all still 0 rows on this tenant), not a query bug.

### Added
- **`score-card-reference/vox_migration_board.html`** (published as a Claude Artifact, shared with Jennilyn) — an interactive tile-by-tile map of the live Looker Studio scorecard against its Plex-native replacement, built from the migration-map doc plus every real number verified above. Click-through detail drawer per tile (old source, new Plex view, verified data, rationale, SQL location), an Andon-style tally strip, and a dedicated section for the 4 genuinely non-Plex items (Goals, CRM pipeline stages, Safety, Cycle Count) with a Sheet/Form-to-BigQuery suggestion for each. Gets redeployed to the same link as more views ship or more real data lands.
- **`score-card-reference/VOX_SCORECARD_PLEX_MIGRATION_MAP.md`** — readiness map cross-referencing the Vox Nutrition MTD Scorecard audit docs (dropped into the new `score-card-reference/` folder: a Looker Studio data-source catalog, a chart-by-chart mapping workbook, an interactive navigator, and a field guide) against this repo's actual build state, answering the data scientist's concrete question: what's ready now, and what could feed the scorecard with more work. Scope note: Plex is replacing the Monday.com sync that currently backs 6 of the scorecard's BigQuery sources (`vw_sales`, `vw_pipeline` ×2, `vw_sales_mtd_vs_goal`, `vw_shipping_daily_snapshot`, `shipping_revenue_daily` — confirmed fed by the unrelated `monday-daily-sync-VoxScorecardsLive` scheduler in `docs/EMAIL_SCHEDULE.md`, zero Terraform resources in this repo), so those are in scope as migration targets, not waved off. Biggest finding on re-read of the actual SQL: `sales_orders_report`/`sales_orders_open_report`/`sales_orders_pending_approval_report`/`sales_revenue_by_rep_report` (all deployed on `reports/sales_orders.yaml`) already expose a computed per-order dollar value (`price_total` = price × quantity; `order_total` = `Sales_v_PO.Master_Price`, sparsely populated) — revenue/pipeline-value tiles are largely 🎯 buildable from already-extracted tables, not a NetSuite-only concept as the first pass concluded. Also upgraded the Inventory "Avg. Daily" gap from "no confirmed source" to 🎯 buildable-but-unverified: the already-deployed `inventory_activity_report` (`Part_v_Cell_Production`/`Part_v_Cell_Depletion`) computes monthly depletion per part, a direct lead for a daily-average figure, previously overlooked because earlier notes were about a narrower reorder-point/MSL search. Genuine remaining ❌ no-Plex-path items, unaffected by the Monday retirement: negotiated Goal figures (planning input, not a transaction), CRM Opportunity/Forecast pipeline stages (pre-quote, no Plex object), OSHA Safety tracking, and Rework/Material-Destruction `$` cost fields (no cost column found on any Quality table in any catalog to date).

## 2026-08-26

### Fixed
- **`PlexProd` Daily Reports incident closed.** The 2026-08-24 SAFE_CAST fix (`5897a2c`) had only been verified on `PlexTest` as of 2026-08-25 — `PlexProd` still had no views at all for `encap`/`blending`/`labeling`/`packaging_daily_report` because the prod job hadn't run again. Manually executed `plex-etl-work-orders` in prod and, per this repo's own rule of never trusting a clean exit code, queried all 4 views directly: all exist and are queryable (`COUNT(*) = 0`, still benign — `raw_Part_v_Job`/`raw_Part_v_Job_Op`/`raw_Part_v_Production` confirmed still 0 rows on the real Plex prod host, no real production data has landed yet).

### Added
- **`mfg_job_schedule_inventory_availability_report`** — partial build of the MFG Job Schedule spreadsheet's "Inventory Availability" sub-tab (previously 🔍 Mapped, unbuilt). Covers the 3 columns with a confirmed Plex source (Description, Quantity On Hand, On Order) as a 3rd `bq_view` on the existing `part_on_hand_inventory.yaml` pipeline — no new extraction, just a query joining the already-deployed `part_on_hand_inventory_report` and `purchasing_open_orders_report` views by part number. The tab's other columns (Reorder Point, Avg Daily usage rate, Current QTY Available's allocation-netting logic, % Left, Days on/to Reorder Point) stay deliberately unbuilt — both remaining inputs were checked live against every plausible Plex candidate across two research passes and are either the wrong shape or confirmed empty on this tenant, a data-architect question, not a coding one. Deployed to both `PlexProd`/`PlexTest` via `terraform apply`, verified live. See `docs/reports/mfg_job_schedule_inventory_availability_report.md` and `spreadsheets/mfg_job_schedule_inventory_availability.md`.
- **`mfg_job_schedule_success_metrics_report` / `_fg_testing_pending_report` / `_gate_stats_report`** — builds the remaining 6 MFG Job Schedule sub-tabs (Done YTD, Done 2025, YTD List, 2025 List, FG Testing Pending, YTD Gate Stats), collapsed into 3 views: one continuous job-grain metrics view (no year-archive split — a spreadsheet needs that, a BigQuery view doesn't), a thin filter over it, and a monthly rollup on top. Implements the now-confirmed formulas (Total Days = FG Testing Released − Date Entered, TAT goal ≤84 days, Yield = Caps Made ÷ Capsule Count, Success Rating = gates-passed/3) plus 2 business-rule decisions from Emilio: "Successful" = 100% (all 3 gates, not partial credit), and rework rows are included with a computed `is_rework` flag rather than dropped. 3 new `bq_view`s on the existing `work_orders.yaml` pipeline, deployed via `terraform apply` and verified live against `PlexTest` — this tenant went from 0 real jobs to 25 sometime this week, giving the first real (non-trivial) data to validate against; job 4 already shows a real, non-zero Yield (429/2000 = 21.5%) from actual logged production. Hit and fixed one real bug before shipping: a missing comma between two CTEs caused a `BadRequest: Syntax error: Unexpected keyword METRICS` on the first deploy attempt, caught by querying the view directly rather than trusting the job's exit code. Still open, unconfirmed by this build: whether the Yield formula holds for Blending-only jobs, the Stock-vs-Custom proxy, and whether "latest approved checksheet" really means "FG Testing Released" specifically. See `docs/reports/mfg_job_schedule_success_metrics_report.md` and `spreadsheets/mfg_job_schedule_ytd_list.md`'s "Built 2026-08-26" section.
- **`weekly_production_update_report`** — the last remaining Production tab, previously ⏳ Pending with no sheet content at all until Emilio provided both real tabs (Capacity, Goals) this session. Built the Actual WTD/MTD quantity by department (Encap/Bottling/Labeling/Printing — the first report to cover Printing) plus a pure-date-math "% of month complete," reusing the same non-rejected-`Part_v_Production` pattern as the 4 Daily Reports. Deliberately left unbuilt, per Emilio's calls: Goal/`% of Goal` (no Plex source for business-set targets — decided to keep these manual in the sheet rather than add a reference table), and the entire Capacity tab (no confirmed formula, only Encap has real values on the sheet itself). 4th new `bq_view` on `work_orders.yaml`, deployed via `terraform apply`, verified live against `PlexTest`. See `docs/reports/weekly_production_update_report.md` and `spreadsheets/weekly_production_update.md`.

## 2026-08-25

### Verified
- **Confirmed the 2026-08-24 SAFE_CAST fix on `plex-etl-work-orders-test`**, per this repo's own rule of never trusting a clean exit code — queried all 4 views directly. `PlexTest.encap_daily_report`/`blending_daily_report`/`labeling_daily_report`/`packaging_daily_report` all exist and are queryable (`COUNT(*) = 0`, expected/benign — `raw_Part_v_Production` is still empty). **`PlexProd` is a different story: all 4 views still don't exist at all** (`Not found: Table ... was not found`) — only the test job has been re-run since the fix landed; the prod job (`plex-etl-work-orders`) hasn't run again yet, so prod is still in the broken state the 2026-08-24 "PARTIAL PRODUCTION" email left it in until its next run (scheduled 7:20 PM Mountain, or trigger manually with `gcloud run jobs execute plex-etl-work-orders --region=us-central1 --project=voxdatalake --wait`).

## 2026-08-24

### Fixed
- **Real "PARTIAL PRODUCTION" view-creation failure on all 4 Daily Reports** (`encap`/`blending`/`labeling`/`packaging_daily_report`), caught by the scheduled 7:20 PM Mountain prod run (`plex-etl-work-orders-jgpxv`, 2026-08-25 01:21 UTC). The 4 views' `raw_Part_v_Job_Op -> raw_Part_v_Job` join (`ON jo.Job_Key = j.Job_Key`) and `raw_Part_v_Job -> raw_Part_v_Part` join (`ON j.Part_Key = part.Part_Key`) had no `SAFE_CAST`, from the original 2026-08-21 build. This had been benign as long as every table involved was empty, but `raw_Part_v_Job`/`raw_Part_v_Job_Op` fetched 0 rows again this run — `write_to_bigquery` deliberately leaves an existing empty table's schema untouched on a 0-row fetch (to avoid wiping real data on a transient miss), so those tables never picked up the 2026-08-23 STRING/INT64 root-cause fix, while `raw_Part_v_Part` (populated) autodetects `INT64`. Fixed with `SAFE_CAST(... AS INT64)` on both sides of both joins in all 4 SQL files, pushed via `terraform apply` (0 add / 4 change / 0 destroy). Confirms real prod Plex data (`Part_v_Job`/`Part_v_Job_Op`/`Part_v_Production`) is still 0 rows as of this run — only reference/lookup tables (Workcenter, Job_Status, Employee, etc., 60 rows total) have real data so far.
- **DataDirect ODBC driver license applied for real** — no longer running on the 15-day trial flagged since 2026-07-14. Closed out in `docs/CLICKUP_TEAM_GUIDE.md` §9 and `docs/CODE_REVIEW_2026-07-14.md`'s open items (both had gone stale after the SendGrid item was already resolved 2026-08-21).
- **22 local commits pushed to `origin/main`**, resolving the `git push` permission issue noted in `CLAUDE.md` "Known friction" — repo access was fixed on the GitHub side. Local and remote `main` are now in sync.

## 2026-08-23

### Added
- **`docs/reports/` — business-facing documentation for all 36 deployed reports.** New convention: every report gets a team/ClickUp-facing doc (what it tells the business, where it fits in the company's reporting, how it's built at a high level, open flags/questions) separate from the engineering trail in `reports-list/`/`spreadsheets/`. `docs/reports/REPORT_CATALOG.md` has the template and full index. 34 of the 36 were generated by a parallel multi-agent workflow, each agent independently researching its own report — this caught two real deployment gaps the existing docs had missed (see Fixed below). Going forward, any change to a report's YAML/SQL needs a matching update to its `docs/reports/*.md` doc, same discipline as this file.

### Fixed
- **Code review of the last ~20 commits caught 4 real correctness bugs, fixed and deployed same day:**
  - **Scrap was silently always zero on all 4 Daily Reports** (`encap`/`blending`/`labeling`/`packaging_daily_report_view.sql`) — the scrap check compared Plex's `Rejected` flag to `1`, but this repo's own confirmed convention is that Plex represents boolean true as `-1`. Real rejected units would have vanished from both the actual and scrap totals instead of being counted as scrap. Fixed before any real production data existed to be affected.
  - **`raw_Part_v_Cell_Production` was being written by two independent daily pipelines** (`work_orders` and `inventory_activity`, different schedules) — nothing in `work_orders` read it, and it's already owned by `inventory_activity`. Exactly the WRITE_TRUNCATE race this same YAML file already warns against for another table. Removed from `reports/work_orders.yaml` and its test twin.
  - **The recurring STRING/INT64 view-creation bug is now fixed at its actual root cause, not just patched per-file.** `write_to_bigquery()` used to force every column of an empty raw table to `STRING`; `query_plex()` now reads each column's real type from the ODBC cursor (`extract_schema_catalog.py` already proved this works reliably against this driver) and types the empty table correctly from the start. Verified live: deleted `raw_Purchasing_v_Requisition` on PlexTest and re-ran the job — it came back with real `INTEGER`/`TIMESTAMP`/`FLOAT` types instead of blanket `STRING`. Populated tables are untouched (`autodetect=True` unchanged) — zero behavior change for anything that already worked. Rolled out via `gcloud builds submit --config deploy/cloudbuild.yaml` to all 24 Cloud Run jobs.
  - **A thin alias view's correctness depended on YAML list ordering enforced only by a comment** (`sales_orders_pending_approval_by_rep_view.sql`). The view-creation loop now retries any view that fails on its first pass once, after every other view in that run has been created, so a future reorder self-heals within the same run instead of silently leaving a stale view.
  - Also completed `SAFE_CAST` coverage on the 5 remaining un-cast joins in `sales_order_allocation_view.sql` (only 2 of 7 had been fixed after its earlier production failure), deduplicated a `DATE_DIFF` computed twice in `inventory_risk_analysis_view.sql`, narrowed an unnecessary `SELECT *` before a window function in `sales_orders_rush_open_view.sql`, and fixed inconsistent markdown-cell escaping in `mapping/build_netsuite_saved_searches_catalog.py`.
  - **Found and fixed 2 real bugs in `deploy/cloudbuild.yaml` itself**, surfaced by actually running it for the first time this session: a vestigial unused `_CR_JOB` substitution that Cloud Build rejects at submit time, and the `deploy-all` step's own bash variables (`$job`, `$IMAGE`) colliding with Cloud Build's substitution parser (fixed by escaping to `$$job`/`$$IMAGE`). Also discovered and fixed `_ALL_JOBS` had silently fallen 8 jobs behind the actual Cloud Run job list — those jobs would never have received a new image from this pipeline again. See `CLAUDE.md` for the full gotcha list.
- **Fixed a real STRING/INT64 view-creation failure on all four reports deployed today, caught by their first real runs.** `purchasing_pending_requisitions_report`'s first scheduled prod run sent a real "PARTIAL PRODUCTION" email; `quality_supplier_returns_pending_report`'s first test run sent a "PARTIAL TEST" one. My own initial "clean test run" claims for all four (including Open Quotes/Open RMA's below) were wrong — a Cloud Run job can exit 0 while the view creation inside it still fails silently; direct verification (`bq query ... SELECT COUNT(*)`) showed `sales_quotes_open_report`/`sales_returns_open_report` had never actually been created ("table not found"), not just left stale. Same root cause all four times: the base table (`raw_Purchasing_v_Requisition`, `raw_Quality_v_Supplier_Return`, `raw_Sales_v_Quote`, `raw_Sales_v_Return`) had 0 rows and got autodetected all-`STRING`, while its status/type/customer lookup tables have real data and are properly typed (`INT64`) — joining without a cast breaks view creation outright. Fixed with `SAFE_CAST` on both sides of every join (and every status-exclusion `WHERE` filter) in all four SQL files, pushed via `terraform apply`, re-verified this time by directly querying each BigQuery view rather than trusting the job's exit code. Added a permanent note to `CLAUDE.md` on both the verification gap and the recurring STRING/INT64 pattern.
- **Deployed Approve Vendor Return Authorizations for real.** A systematic sweep (every SQL file and every report YAML checked against Terraform tracking, prompted by the Open Quotes/Open RMA's gap below) found `quality_supplier_returns.yaml`/`quality_supplier_returns_pending_report` also had zero Terraform/GCS footprint — correctly marked "scaffolded" in `reports-list/supply-chain.md` (not falsely claimed deployed like the two below), but still just as unbuilt in practice. Added its own Cloud Run job + scheduler pair (`plex-etl-quality-supplier-returns`/`-test`, 10:40/10:50 PM Mountain) via `terraform apply` — 9 resources added, 0 changed/destroyed. Same sweep confirmed every other report YAML/SQL file in the repo now has Terraform tracking — no more silent gaps.
- **Deployed Open Quotes and Open RMA's for real.** `reports-list/sales.md` and `docs/reports/REPORT_CATALOG.md` both called these "Deployed," but neither `sales_quotes.yaml` nor `sales_returns.yaml` had ever had a Cloud Run job, scheduler, or Terraform resource, and nothing under their names existed in the GCS config bucket — the SQL and business logic were finished and schema-confirmed, but the pipelines themselves were never wired up to run. Added a dedicated Cloud Run job + scheduler pair for each (`plex-etl-sales-quotes`/`-test` at 10:00/10:10 PM Mountain, `plex-etl-sales-returns`/`-test` at 10:20/10:30 PM Mountain) via `terraform apply` — 18 resources added, 0 changed/destroyed. Both jobs' first runs exited cleanly but their views had actually failed to build — see the STRING/INT64 fix above.

## 2026-08-22

### Added
- **`bottling_job_schedule_report`** — Bottling Job Schedule Google Sheet, one row per job operation on a Bottling workcenter (`Workcenter_Group = 'Bottling'`, same confirmed roster as `packaging_daily_report`). 9th `bq_view` on the existing `reports/work_orders.yaml` pipeline — no new extractions or Cloud Run job needed. Built the sheet's confirmed-buildable columns (job/part identity, workcenter, planned qty, lot, operator name, job status) plus its most-promising unconfirmed lead: a Run Time/# Completed reconstruction from `Job_Op` timestamps, exposed with full `TIMESTAMP` precision (every other view in this repo truncates straight to `DATE`, since none of them needed time-of-day). Not attempted: splitting into the sheet's 4 sub-tabs (Liquids/Powders/Gummies/Capsules_Softgels) — no confirmed Plex-side split exists per tab. `terraform apply`: 7 added (including backfilling terraform tracking for 6 already-live SQL files from the 2026-08-21 batch that had the same gap — see Fixed below), 2 changed (`work_orders.yaml` prod+test), 0 destroyed. Verified with a clean `plex-etl-work-orders-test` run.
- **`purchasing_pending_requisitions_report`** — "Vox | Purchasing | Pending Order Requisitions" (NetSuite parity, `customsearch2935`), scaffolded 2026-08-13, deployed today rather than continuing to wait on the real-data recheck. Own Cloud Run job + scheduler pair (`plex-etl-purchasing-pending-requisitions` / `-test`, 9:40 PM / 9:50 PM Mountain) added via `terraform apply` (9 resources: 2 jobs, 4 schedulers, 3 GCS config objects). Business rule: `Requisition_Status.Approved=1 AND Allow_PO=1` and no matching `Purchasing_v_Req_PO_Release` row. Test run (`plex-etl-purchasing-pending-requisitions-test`) completed clean. **Known gap:** the test tenant has zero real Requisition rows, so the `Item_Key` vs `Part_Key` join is unverified against real data — recheck once real requisitions exist.

### Fixed
- **Backfilled missing `terraform` tracking for 6 bq_view SQL files** (`encap_daily_report_view.sql`, `blending_daily_report_view.sql`, `labeling_daily_report_view.sql`, `packaging_daily_report_view.sql`, `sales_orders_rush_open_view.sql`, `sales_order_allocation_view.sql`) — pushed to GCS manually during the 2026-08-21 build (per that day's commit messages) but never given a `google_storage_bucket_object` resource, the same 404-on-first-load gap the 2026-08-19 catch-up batch fixed for a different 12 files. Found while adding the resource for `bottling_job_schedule_view.sql`. No content drift — `terraform plan` showed these 6 as pure adds, not changes, confirming GCS already matched local files.

### Changed
- **Promoted `sales_orders.yaml` and `work_orders.yaml` from test-only to production GCS config.** `terraform plan` (after moving the repo to a new local path) showed `reports/sales_orders.yaml` and `reports/work_orders.yaml` in `gs://voxdatalake-report-configs` were still on pre-2026-08-21 content — every report built that day (4 rebuilt Daily Reports, RUSH Open SOs, Allocation Report, Orders Pending Approval by Sales Rep alias, and the rest of the 2026-08-14/21 NetSuite-parity batch) had only ever been pushed to the `test/` path, not `reports/`. `terraform apply` synced both prod objects in place (plus a content-type metadata fix on the two test objects from an earlier manual `gcloud storage cp`). Verified with a manual run of both `plex-etl-test` and `plex-etl-work-orders-test` — both completed successfully against the new config. These reports go out for real on the next scheduled prod run (7:00 PM / 7:20 PM Mountain) instead of test-only.
- Confirmed the repo move to `c:\F\Parasol\plex-to-big-query` didn't break anything: `docker compose build` succeeds, a live `docker compose up` pulled 73 real rows from `Part_v_Part` against `vox.test.odbc.plex.com` and wrote them locally, and no file in the repo references the old path.

## 2026-08-21

### Added
- **`part_product_type` column** on `mfg_job_schedule_report`,
  `part_on_hand_inventory_report`, and `inventory_risk_analysis_report` —
  joins `Part_v_Part.Product_Type_Key` to `Part_v_Part_Product_Type`
  (already extracted, never previously used by any report). This is a
  real, already-populated (64/80 live parts) classification with 49
  configured values — Vitamin, Mineral, Botanical Extract, Stock vs Custom
  Formula Blend/Capsules, Blank/Custom/Labeled Bottle, Product/Fancy/
  Outsourced Label, etc. — far more useful than `Part_v_Part.Part_Type`
  (inline text, generically "Raw Materials" for nearly everything).
  Directly resolves the Stock-vs-Custom question that `mfg_job_schedule_report`
  had only speculative proxies for — confirmed live: two "White Bottle"
  parts classify as "Blank Stock Bottle," the "Black Bottle" variant of the
  same product classifies as "Custom Blank Bottle."
- `sales_orders_pending_approval_by_rep_report` — "Orders Pending Approval
  by Sales Rep," built as a thin alias view over
  `sales_orders_pending_approval_report` (decided to be the same
  underlying data under NetSuite's alternate label, not a genuinely
  distinct search — see `docs/NETSUITE_PARITY_OPEN_ITEMS.md`).
- `is_at_risk` boolean on `inventory_risk_analysis_report` — 90+ days
  since last container activity (or no activity at all). First real aging
  threshold on this report; `days_since_activity` stays exposed so the
  cutoff can change with zero recomputation if 90 is wrong for this
  business.
- `sales_orders_rush_open_report` — "Vox | RUSH Open Sos" / "One for Rush
  orders," unblocked by screenshots of the real NetSuite search. The
  `Sales_v_Priority` lead (0 rows live) was a dead end because it was the
  wrong lead: the actual criterion is `Memo (Main) contains RUSH`, a
  free-text convention confirmed on a real order. Built as
  `UPPER(Sales_v_PO.Note) LIKE '%RUSH%'` plus a status exclusion (Closed/
  Cancelled/Pending Sales Approval) — see `sales_orders_rush_open_view.sql`
  for the "Billed" status gap (no Plex equivalent) and the unconfirmed
  Note-field-convention caveat.
- `encap_daily_report`, `blending_daily_report`, `labeling_daily_report`,
  `packaging_daily_report` — the "Actual produced quantity" half of the 4
  Daily Reports Google Sheets, unblocked by a screenshot of Plex's own
  "Daily Shifts" UI report confirming this per-date/per-workcenter rollup
  exists natively. Built on `Part_v_Cell_Production` (new extraction) ×
  `Part_v_Job_Op`/`Part_v_Job`/`Part_v_Part`, filtered by each report's
  `Part_v_Workcenter.Workcenter_Group` (also newly used — already extracted
  but unused until now). Packaging has no matching workcenter group of its
  own (it's a Department code and a Part_Group value instead) — decided to
  map it onto `Workcenter_Group = 'Bottling'`, whose roster matches the
  sheet's line names almost exactly. Deliberately NOT built: Planned
  Production Hours, Start-Up/Stop times, shift checkpoints, and the
  employee Call Outs/OFF attendance roster — no Plex analog identified,
  same treatment as MFG Job Schedule's manual-only columns. Unconfirmed
  against real (non-template) data, same caveat every one of these 4
  reports' docs already flagged.
- `sales_order_allocation_report` — "Vox | Allocation Report," unblocked
  by a screenshot of the real search after being "no match found." Joins
  `Sales_v_PO -> Sales_v_PO_Line -> Sales_v_Release -> Sales_v_Release_Job
  -> Part_v_Job` (new extraction: `Sales_v_Release_Job`; `Part_v_Job`/
  `Part_v_Job_Status` read as shared tables already extracted by the
  `work_orders` pipeline, same cross-pipeline pattern as `Part_v_Part`).
  Of NetSuite's 4 sales-order statuses in the filter, only "Pending
  Fulfillment" is confirmed live on this tenant — decided to use the same
  "not Closed/Cancelled" open-status proxy already used for Open Quotes/
  RMAs rather than build on the one narrow match. Job side uses the same
  Completed/Cancelled/Hold-inverse pattern as the Labeling/Printing Open
  WO reports.

### Changed
- **Resolved the entire "needs data-scientist input" backlog** in
  `docs/NETSUITE_PARITY_OPEN_ITEMS.md` Part 1 (11 reports) — Emilio's call
  to pick best-criteria answers now rather than wait, adjustable later if
  real data (starting 2026-08-24) shows a report is wrong. Only one real
  code change beyond the two above: `sales_quotes_open_report` now treats
  "Approved" as closed, not open (a quote past approval is moving toward
  becoming an order, not still awaiting a decision) — every other item
  kept its existing best-guess default, now documented as a decision
  instead of an open question. `Vox | RUSH Open Sos` was the one exception
  still blocked at the time — resolved later the same day once real search
  criteria surfaced (see the Added entry above).
- Test emails **decided to stay as-is** — all 3 recipients
  (`emilio.dominguez@`/`jennilyn.tockstein@`/`marketing@parasolgroupinc.com`)
  continue getting test-environment emails; the "worth deciding" item in
  `docs/EMAIL_SCHEDULE.md` is closed.
- SendGrid domain authentication confirmed working — the "couldn't verify"
  Gmail warning is no longer a live concern.

### Fixed
- 4 more stale "runs at 2/3 AM" schedule comments in `work_orders.yaml`/
  `part_on_hand_inventory.yaml`/`quality_nonconformance.yaml` (prod + test)
  that the 2026-08-19 doc sweep didn't catch, since they're code comments
  inside yaml files, not doc files.
- `sales_order_allocation_report` failed to create at all on first test
  deploy — `Sales_v_Release_Job`'s first-ever extraction returned 0 rows,
  so BigQuery typed all 3 columns STRING, breaking the join against the
  already-INT64 `Sales_v_Release`/`Part_v_Job`. Fixed with `SAFE_CAST` on
  both join conditions.
- `reports/test/sales_orders.yaml` and `reports/test/work_orders.yaml` were
  missing the `Sales_v_Release_Job` extraction and all 6 new bq_views added
  earlier today (Rush, Allocation, 4 Daily Reports) — the prod configs got
  updated but the test mirrors didn't, which would have made `PlexTest`
  silently diverge from `PlexProd`. Caught before deploying test, not after.

### Verified (test deploy, 2026-08-21)
- All 6 new `bq_view`s (`sales_orders_rush_open_report`,
  `sales_order_allocation_report`, `encap_daily_report`,
  `blending_daily_report`, `labeling_daily_report`,
  `packaging_daily_report`) deploy cleanly to `PlexTest` — no errors after
  the `SAFE_CAST` fix above.
- All 6 currently return **0 rows** against real test-tenant data — not a
  code failure, a real data-signal finding: `raw_Sales_v_PO` has 9 real
  orders, none match `RUSH` in `Note` (inconclusive on a sample this
  small); `raw_Sales_v_Release_Job` is empty despite `Sales_v_Release` (8
  rows) and `Part_v_Job` (16 rows) both having real data; and
  `raw_Part_v_Cell_Production` is empty despite 16 real jobs and 38 real
  workcenters existing — the last one raises a real open question (not
  answered here) about whether this tenant uses Plex's Cell Production
  tracking mode at all. See `reports-list/sales.md`,
  `reports-list/production.md`, and `docs/NETSUITE_PARITY_OPEN_ITEMS.md`
  for the full per-report detail.

### Fixed (correction, same day)
- The "Cell Production tracking mode" open question above turned out to be
  the wrong question. Live Plex screenshots (Job Manager, Job Detail, Job
  Routing, Job Production report) showed the real cause of the 0-row
  result was benign: all 16 real jobs on this tenant were created that
  same morning with 0 actual hours logged anywhere — nothing had run yet,
  full stop. But the investigation also caught a real correction: Plex's
  own "Job Production" UI report (confirmed columns Job No/Part No/Rev/Op
  No/Tracking No/Last Operation Completed/Workcenter/**Employee**/Record
  Date/**Shift**/Quantity) matches `Part_v_Production` field-for-field, not
  `Part_v_Cell_Production` (no Employee/Shift/Rejected columns at all).
  Rebuilt all 4 Daily Report views on `Part_v_Production` (new extraction,
  `Part_v_Cell_Production` kept extracted but unused going forward) —
  redeployed to `PlexTest`, all 4 create cleanly, still 0 rows for the
  now-understood benign reason. This also resolves 2 of the 3 "no Plex
  analog" gaps flagged at build time: `employee_count`/`employees`
  (`Record_By` → `Personnel_v_Employee`, same INFERRED-join pattern already
  used for `Job_Op.Started_By`/`Completed_By`) and `scrap_qty` (a genuine
  `Rejected` flag) are now exposed on all 4 reports.

### Flagged, not resolved
- NetSuite's "Sample Order" custom body field — confirmed manual/
  NetSuite-only (Field Help: "custom field created for your account," no
  source formula; `Sales_v_PO_Type` has no "Sample" type configured; real
  order pricing is inconsistent, ruling out a price-based proxy). Logged
  in `reports-list/sales.md` with options if this becomes a priority
  (Google Sheet bridge, a real Plex "Sample" order type going forward, or
  a NetSuite-native SuiteAnalytics Connect data source if this pattern
  recurs across other reports).

## 2026-08-19

### Added
- `quality_deviation_report` — 3rd `bq_view` on the existing
  `plex-etl-quality-nonconformance(-test)` job. Correlates Quality
  Deviations to Jobs/Problems/Parts/Workcenters via `Quality_v_Deviation`
  and 4 junction tables (`_Job`/`_Problem`/`_Part`/`_Workcenter`) plus 2
  lookups (`_Type`/`_Status`) — the resolution to the long-standing
  "NC-to-job correlation has no FK" gap flagged since 2026-08-11/12. See
  `catalog/plex_quality_views_catalog.md` "Deviations" section for the
  schema discovery.
- `CHANGELOG.md` (this file).

### Changed
- **All 32 Cloud Scheduler jobs** (16 main + 16 retry, across all 8 report
  categories) moved from scattered UTC times (2 AM–5 PM UTC for main jobs,
  a fixed 6 AM Mountain for every retry) to a single 7:00 PM–9:45 PM
  Mountain (`America/Denver`) cascade, 10 minutes apart — specifically so
  nothing lands as an early-morning/odd-hour email. `scheduler_time_zone`
  changed from `"UTC"` to `"America/Denver"`; every per-category `schedule`
  literal in `terraform/main.tf` recomputed; `retry_scheduler_cron` moved
  from `"0 6 * * *"` to `"45 21 * * *"`. Full new schedule documented in
  `docs/EMAIL_SCHEDULE.md`.
- 12 documentation files updated to match the new schedule (`CHEATSHEET.md`,
  `OPERATIONS.md`, `DEPLOYMENT_GUIDE.md`, `TECHNICAL_REFERENCE.md`,
  `QUICKSTART.md`, `FRONTEND_GUIDE.md`, `TEARDOWN.md`, `API_REFERENCE.md`,
  `CLICKUP_TEAM_GUIDE.md`, `README.md`, plus dated addenda — not rewrites —
  on the historical `NETSUITE_REPORT_BUILD_PLAN.md` and
  `MFG_JOB_SCHEDULE_BUILD_PLAN.md`).
- 10 reports-list catalog rows (`reports-list/sales.md` ×6,
  `supply-chain.md` ×2, `production.md` ×2) flipped from "scaffolded, not
  yet deployed" to "✅ Deployed" now that their SQL is confirmed live —
  the caveats about unconfirmed business-rule criteria were kept, since
  deployment status and business-rule correctness are separate questions.

### Fixed
- **12 previously-written `bq_view` SQL files were silently never
  deployed.** Terraform only pushes a GCS bucket-object for a SQL file if
  an explicit `google_storage_bucket_object` resource exists for it — it
  does not infer new files from a yaml's `bq_view` list. Every time a new
  view got added to an already-deployed report's yaml without a matching
  Terraform resource, the SQL sat in the repo but never reached GCS.
  `quality_turnaround_time_report` had been broken this way since
  2026-08-14, unnoticed until now. Fixed: uploaded all 12 files, added the
  12 missing Terraform resources (`terraform apply`: 12 added, 0 changed).
- `quality_deviation_view.sql` compared an `INT64`-cast join key against a
  bare `STRING` key — `raw_Part_v_Job` and `raw_Quality_v_Problem` are
  currently empty (real data starts loading 2026-08-24), so BigQuery typed
  their key columns as STRING. Fixed with symmetric `SAFE_CAST` on both
  sides of every join, not just one.
- `mfg_job_schedule_view.sql`: real data just started landing in
  `Part_v_Lot_Shelf_Life`, revealing the column is actually typed
  `DATETIME`, not the numeric duration originally guessed —
  `SAFE_CAST(... AS FLOAT64)` has no defined cast path from DATETIME at
  all, so it failed even with SAFE_CAST (same "no valid cast pair" class
  of bug as the `SAFE_CAST(INT64 AS DATE)` gotcha from 2026-07-15, a
  different type pair). Fixed by passing the value through as raw STRING
  instead — its business meaning is still unconfirmed, this only stops
  the crash.
- Verified end-to-end, not just planned: every one of the 8 categories'
  test jobs was actually executed post-fix and its views confirmed
  building with no errors.

## 2026-08-11 to 2026-08-13 — NetSuite parity build-out, naming standardization

### Added
- 4 new NetSuite-parity Cloud Run jobs: purchasing open orders, part
  obsolescence, inventory activity, inventory snapshot (+ inventory
  valuation summary as a 2nd `bq_view`).
- `quality_nonconformance_report` (`Quality_v_Problem`) and
  `part_on_hand_inventory_report` (`Part_v_Container`) — 2 more new jobs.
- `mfg_job_schedule_report` and `labeling_open_work_orders_report` — added
  as sibling `bq_view`s on the existing work_orders job, requiring no new
  Cloud Run resources. All 10 tabs of the source "MFG Job Schedule" Google
  Sheet mapped to Plex ODBC views (see `spreadsheets/mfg_job_schedule.md`).
- Full column-level schema catalog extracted for all 2,828 live Plex ODBC
  views (`catalog/full_schema_catalog.csv`).
- `reports-list/` — company-wide report inventory catalog (NetSuite,
  DataNinja, Monday.com, Excel, Google Sheets), cross-referenced against
  what this pipeline can actually build from Plex.
- Every `bq_view` entry can now carry a `display_name`, and every report
  config a `category` — used to build accurate, per-report email subjects
  instead of a generic pipeline-level one.

### Changed
- Environment (PRODUCTION/TEST) moved out of the email subject entirely
  (derived from `BQ_DATASET`, shown only as a body badge) so a category's
  prod/test subjects are byte-identical.
- Total Cloud Run jobs: 4 → 15 over this stretch.

## 2026-07-19 to 2026-07-21 — Production stabilization

### Added
- Plain-English error hints for known Plex/ODBC error codes in failure
  emails.
- Failure-retry mechanism: every job gets a second Cloud Scheduler trigger
  (`*-retry`) that re-invokes it with `RUN_MODE=retry`, checking a new
  `job_run_log` BigQuery table so only a genuinely FAILED run gets retried
  (fired daily at 6 AM Mountain at the time — see 2026-08-19 above for
  where this moved to).

### Fixed
- Production ODBC outage (error 2404, "Session refused by service")
  resolved by Plex Support — an account-level session restriction, not a
  network/driver/code issue (two-network reproduction ruled out network
  causes first).
- Migrated off `gsutil` to `gcloud storage` ahead of Google's deprecation.
- Terraform state migrated from local-only (`terraform.tfstate`, gitignored
  — a single point of failure) to a versioned GCS backend.
- Stale project ID / dataset / table names and inverted prod↔test ODBC
  host labels corrected across the docs a new teammate would read first.

## 2026-07-13 to 2026-07-14 — Multi-report architecture, code review

### Added
- `work_orders_report` pipeline (job/op/workcenter/hours), the first
  report alongside the original `sales_orders_report`.
- Partial-failure tracking and 0-row warnings in the ETL pipeline.

### Fixed
- All critical/high findings from a full code review
  (`docs/CODE_REVIEW_2026-07-14.md`).
- Plex nanosecond INT64 date columns now convert to real BigQuery DATE
  values in both view SQLs, with zero-sentinels (`1970-01-01`) mapped to
  NULL — discovered `SAFE_CAST(INT64 AS DATE)` is an invalid cast *pair*
  (a compile-time error, not a runtime one), so every date conversion now
  routes through `CAST(col AS STRING)` first, which is legal from any type.
- Email subject/context now correctly distinguishes which pipeline/report
  produced a given run.

## 2026-06-29 — GCS-backed multi-report pipeline

### Added
- Report configuration (Plex view, filter, JOIN SQL) moved out of hardcoded
  Python into per-report YAML + SQL files loaded from a GCS bucket at
  runtime — editable without a container rebuild or `terraform apply`.

## 2026-05-15 to 2026-06-18 — Initial build

### Added
- Original Plex → BigQuery ETL pipeline: ODBC extraction, Terraform
  infrastructure (Cloud Run, Cloud Scheduler, Secret Manager, Artifact
  Registry), SendGrid email reporting, and the initial documentation set
  (README, QUICKSTART, DEPLOYMENT_GUIDE, OPERATIONS, TECHNICAL_REFERENCE,
  FRONTEND_GUIDE, API_REFERENCE, TEARDOWN, CHEATSHEET).
