# Email & Schedule Reference

Last reviewed: 2026-09-25

Full inventory of every Cloud Run Job that emails a report, when it runs,
what it's actually made of, and who hears about it. Built 2026-08-13 while
standardizing report naming across the whole pipeline (see
[OPERATIONS.md](OPERATIONS.md) for the retry mechanism this depends on).
The schedule table below is derived from the `google_cloud_scheduler_job`
resources in `terraform/main.tf` — if they disagree, `main.tf` wins; fix this
page.

> **Three of these times are not in git.** 25 of the 27 daily schedules are
> hardcoded in `main.tf` and can be checked from any folder. The exceptions are
> **Sales Orders** (`scheduler_cron` / `scheduler_cron_test`) and **every
> retry** (`retry_scheduler_cron`), which read `terraform.tfvars` — a
> gitignored file that exists only in the primary folder. Sales Orders is the
> odd one out because it was the only pipeline when the repo was built; the
> twelve added since are hardcoded like normal.
>
> **Don't read the `variables.tf` defaults instead — they are wrong.** They say
> `0 2 * * *` and `0 6 * * *`; the live values are 7:00 PM and 9:45 PM
> Mountain. To check the real values from any folder, read the backup:
>
> ```bash
> gcloud storage cat >   gs://voxdatalake-terraform-state/plex-to-big-query/backups/latest/terraform__terraform.tfvars >   | grep cron
> ```
>
> That backup is written by `scripts/backup_to_bucket.ps1`, so it is only as
> fresh as the last backup — but these three values change about once a year.

## The short version

- **15 pipelines, 31 Cloud Run Jobs** (prod + test, plus the prod Label Design
  push job), 71 BigQuery views (2026-10-19).
- **Prod (13 pipelines), since probe phase 2 stage B, 2026-10-19:** started by
  the ETL dispatcher from `PlexOps.etl_schedule`.
  - At **1 PM, 6 PM and 11 PM** a probe runs first; when nothing changed it
    sends the short "Probe ran — nothing to update" email.
  - At **4 AM** it always runs in full.
  - The 13 jobs are 4 minutes apart: 13:00 … 13:48, 18:00 … 18:48, and so on.
  - Same subject per pipeline and day, so each pipeline's day is one Gmail
    thread.
  - **No prod retry scheduler:** a failed run gets one follow-up probe 15 min
    later.
  - Times are changed with SQL (docs/OPERATIONS.md § ETL schedule).
- **Test (15 pipelines):** once a day in the evening cascade, 7:10-11:10 PM, as
  before, with the 9:45 PM retry; **Label Design probes every 15 minutes, 5:00 AM - 5:45 PM Mountain, Mon-Fri**
  (test hourly at :05). A prod run that extracts starts the Monday push itself;
  the push scheduler is a 6:05 PM sweep (since 2026-10-22). The repair job
  (2026-10-22 to 10-27) is retired.
- **Every run sends one email:** prod up to 13 × 4 = **52 a day** (threaded per
  pipeline), test **13 a day**, plus whatever the 9:45 PM retries send (see the caution
  under the table). Label Design is the exception: it runs `EMAIL_MODE=on_error`,
  so its 15-minute runs mail only when partial or failed; a clean run is recorded
  in `job_run_log` and `probe_log` instead. Its Monday push sends its own
  **`[Plex ETL] - Sales: Label Design push — <date>`** only when something went
  wrong or it added a label to Design & QA, at most once a day per problem
  (since 2026-10-27).
- **Since 2026-12-01 every email goes to Emilio and BizOps only, prod and test alike** —
  `emilio.dominguez@parasolgroupinc.com`, `bizops@voxnutrition.com` (`report_to_emails` in
  `terraform.tfvars`; also `SENDGRID_RECIPIENTS` on `monday-to-bigquery-vox`, outside Terraform).
  Before: the same 3 people (Emilio, Jennilyn, marketing@parasolgroupinc.com).
- **Jennilyn gets one morning digest instead (since 2026-12-01, her request via Emilio).** Every
  email any job sends is a row in `PlexOps.email_log` (`email_utils._send`, inside Cloud Run jobs
  only). The watchdog's first pass at or after 7:00 AM MT, every day, sends
  "[Plex ETL] - Morning Digest: N to check" (or "all clear") to `digest_to_emails`
  (`terraform.tfvars`: Jennilyn, Emilio, BizOps). It lists the emails that needed action first
  (ACTION NEEDED alerts, FAILED / PARTIAL reports) with their key lines, then the rest grouped by
  subject, test-environment emails as one line, send failures, and when the Monday scorecards sync
  last refreshed. It covers everything since the previous digest; a sent digest is a
  `morning_digest` row in `watchdog_log`, so a missed 7:10 pass catches up at 7:40. Google
  Monitoring alerts (heartbeats, failed sends) go to Emilio only and are not in the log.
- **Sender: `bizops@voxnutrition.com`** for every ETL job since 2026-12-01 (`report_from_email`;
  set on 11-20 but held for the ETL until 12-01, D43) and for `monday-to-bigquery-vox` since 11-20.
  Both addresses are verified senders in SendGrid; voxnutrition.com has no SendGrid domain
  authentication (DMARC `p=none`, so mail is delivered, and Gmail may show "via sendgrid.net").
- **30 Cloud Scheduler jobs** back these jobs: the `plex-etl-dispatcher` (every
  5 minutes, starts all prod pipelines except Label Design), one nightly
  trigger per test pipeline plus a retry on 12 of them
  (`plex-<pipeline>-sync-test[-retry]`), and Label Design's `plex-label-design-sync`,
  `plex-label-design-sync-test` and `plex-label-design-push-sync` (live; the
  test push and its scheduler were removed 2026-10-27).
  Prod pipelines have no `plex-<pipeline>-sync` scheduler any more. (One *other* scheduler —
  `monday-daily-sync-VoxScorecardsLive` (the older `monday-daily-sync` was deleted 2026-11-19) — also lives in
  this GCP project but belongs to an unrelated Monday.com integration, not this
  pipeline.)

## Full schedule

All times are Mountain (`America/Denver`, handles MST/MDT automatically).
Prod times are the first probe of the day; every prod pipeline also runs at
6 PM and 11 PM (probe) and 4 AM (full), staggered 4 minutes apart. Each
**test** job's retry fires at **9:45 PM** and only does real work if that day's
scheduled run `failed` (a `success`/`partial` day makes it a silent no-op) —
but see the caution below the table.

| Category | Pipeline | Reports produced (email body lists each by this name) | Prod job | Prod time (`PlexOps.etl_schedule`) | Test job | Test time |
|---|---|---|---|---|---|---|
| **Sales** | `label_design` | Label Design Queue | `plex-etl-label-design` | every 15 min 5 AM - 5:45 PM, Mon-Fri | `plex-etl-label-design-test` | hourly :05, 5 AM - 5 PM, Mon-Fri |
| **Sales** | `sales_orders` | 27 reports — see `bq_view` in `reports/sales_orders.yaml` | `plex-etl-sales-orders` | 1:00 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-sales-orders-test` | 7:10 PM |
| **Production** | `work_orders` | 19 reports — see `bq_view` in `reports/work_orders.yaml` | `plex-etl-work-orders` | 1:04 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-work-orders-test` | 7:30 PM |
| **Supply Chain** | `purchasing_open_orders` | Vox \| Open Purchase Orders, Purchase Orders to Approve: Results | `plex-etl-purchasing-open-orders` | 1:08 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-purchasing-open-orders-test` | 7:50 PM |
| **Supply Chain** | `part_obsolescence` | Vox \| Products to be Discontinued | `plex-etl-part-obsolescence` | 1:12 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-part-obsolescence-test` | 8:10 PM |
| **Supply Chain** | `inventory_activity` | Inventory Activity Detail Usage Per Month, Vox Scorecard \| Avg Daily Usage | `plex-etl-inventory-activity` | 1:16 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-inventory-activity-test` | 8:30 PM |
| **Inventory** | `inventory_snapshot` | Current Inventory Snapshot, Vox \| Inventory Valuation Summary, Vox Scorecard \| Inventory Value Total | `plex-etl-inventory-snapshot` | 1:20 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-inventory-snapshot-test` | 8:50 PM |
| **Quality** | `quality_nonconformance` | Quality Nonconformance, Turn Around Time Report, Quality Deviations, Vox Scorecard \| NC Cost by Category, Vox Scorecard \| NC Cost by Disposition (Destruction/Rework) | `plex-etl-quality-nonconformance` | 1:24 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-quality-nonconformance-test` | 9:10 PM |
| **Supply Chain** | `part_on_hand_inventory` | Part On-Hand Inventory, Inventory Risk Analysis, MFG Job Schedule - Inventory Availability (partial), Vox Scorecard \| Top Quantity Ranking, Vox Scorecard \| Cycle Count Accuracy | `plex-etl-part-on-hand-inventory` | 1:28 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-part-on-hand-inventory-test` | 9:30 PM |
| **Supply Chain** | `purchasing_pending_requisitions` | Vox \| Purchasing \| Pending Order Requisitions | `plex-etl-purchasing-pending-requisitions` | 1:32 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-purchasing-pending-requisitions-test` | 9:50 PM |
| **Sales** | `sales_quotes` | Open Quotes | `plex-etl-sales-quotes` | 1:36 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-sales-quotes-test` | 10:10 PM |
| **Sales** | `sales_returns` | Open RMA's | `plex-etl-sales-returns` | 1:40 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-sales-returns-test` | 10:30 PM |
| **Supply Chain** | `quality_supplier_returns` | Approve Vendor Return Authorizations | `plex-etl-quality-supplier-returns` | 1:44 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-quality-supplier-returns-test` | 10:50 PM |
| **Production** | `part_routing` | Audit - Part Info and Routing, Audit - Part Info and Routing (Container Types), Vox Nutrition Item List with Shelf Life Details | `plex-etl-part-routing` | 1:48 PM probe (+ 6 PM, 11 PM probe, 4 AM full) | `plex-etl-part-routing-test` | 11:10 PM (no retry) |
| **Quality** | `part_lot` | Part Lot Attribute Specs, Part Lot Inheritance | `plex-etl-part-lot` | 1:52 PM probe (+ 6 PM, 11 PM probe, 4 AM full), once its `etl_schedule` rows are added | `plex-etl-part-lot-test` | 11:20 PM (no retry) |
| *all except `label_design`, `part_routing` and `part_lot`* | *retry* | — | none (removed 2026-10-19; the dispatcher sends one follow-up probe 15 min later) | — | `plex-<pipeline>-sync-test-retry` | 9:45 PM |

Prod/test pairs are staggered 10 minutes apart. `scorecard_goals_resolved` is
built by both `sales_orders` and `work_orders`, which is why the per-pipeline
view counts add up to 69 while there are 68 distinct views.

> **Caution — the 9:45 PM retry has produced no runs at all. Settled from
> the code, 2026-10-01.** The retry was set 15 minutes after the *last* job
> back when the cascade ended at 9:30 PM. It now fires before
> `plex-etl-purchasing-pending-requisitions-test` (9:50 PM) and the six
> sales-quotes / sales-returns / quality-supplier-returns jobs (10:00–10:50
> PM). And "today" in the retry check is the **UTC** date (`run_date` in
> `job_run_log`, `CURRENT_DATE()` in `main.py`), so when those seven jobs'
> retries fire, no scheduled run exists for the current UTC date and
> `main.py` proceeds with a full run and an email.
>
> **That code path is real, but it is not firing.** Every retry invocation
> writes exactly one `job_run_log` row with `run_mode='retry'` — a no-op logs
> `status='skipped'`, a real run logs its outcome, and no path returns without
> logging. There are **zero** such rows since 2026-07-21 (OPEN_ITEMS D2), so
> no retry is reaching the container. Check Cloud Scheduler's own execution
> history, not `job_run_log`:
>
> ```bash
> gcloud scheduler jobs describe plex-sales-orders-sync-test-retry --location=us-central1 --project=voxdatalake
> ```
>
> **Until that is answered, no pipeline has a working automatic retry** — a
> failed nightly run waits for a human. Label Design is the exception by
> design: no retry trigger, because its 15-minute probe re-runs a failed cycle
> within the hour.

**Changing a time:** a **prod** time is a row in `PlexOps.etl_schedule` —
change it with SQL (docs/OPERATIONS.md § ETL schedule), no deploy. A **test**
time: Sales Orders' is `scheduler_cron_test` in `terraform.tfvars`; every other
job's `schedule` is a literal in `terraform/main.tf`; the retry is
`retry_scheduler_cron`. Commit, merge to `main`, `./scripts/deploy.sh` — then
update this table in the same commit.

## What "category" actually controls

As of the 2026-08-12/13 naming cleanup, every report config
(`reports/*.yaml`) declares a `category` and each of its `bq_view` entries
a `display_name`. `email_utils.py` uses these to build the subject —
**one subject per pipeline, identical for prod and test**. Since 2026-09-04
the subject is `[Plex ETL] - {Category}: {Pipeline} — {date}` (the pipeline
name, with a leading category word dropped) and the list of reports moved to
the body under "REPORTS PRODUCED" — the old subject enumerated every
`display_name` and reached 810 characters on `sales_orders`. E.g.:

```
[Plex ETL] - Production: Work Orders — 2026-09-25
[Plex ETL] - Quality: Nonconformance — 2026-09-25
[Plex ETL] - Sales: Label Design — 2026-09-25
```

The rest of this section and the dated sections below are the history of how
it got here.

**Updated 2026-08-13, same day:** status (SUCCESS/PARTIAL/FAILED) was removed
from the subject entirely, not just environment. A pipeline can produce
several peer reports in one run, and one aggregate status in the subject
was misleading when only some of them failed — e.g. a labeling view
failing while work_orders/mfg_job_schedule succeeded would show "FAILED"
and read as "nothing worked." Status now lives in the body only (next to
the Events/Errors that explain it), same reasoning that already moved
PRODUCTION/TEST out of the subject. This also means the subject is now
100% identical between a category's prod and test run on the same day —
not just "one shape," literally the same string.

PRODUCTION vs TEST no longer appears in the subject at all — it shows as a
colored badge next to the status badge in the email body (blue
"PRODUCTION" / amber "TEST"), plus a plain `Environment: PRODUCTION`/`TEST`
line in the text version. Derived from `BQ_DATASET` (`PlexProd`/`PlexTest`),
not from the job's `report_name`, so it can't drift out of sync with which
dataset a run actually wrote to.

**Before this change:** subjects varied per report_name string (e.g.
`Work Orders` vs `Work Orders Test`), and a pipeline producing more than
one named report (work_orders, sales_orders, inventory_snapshot) only ever
showed its first/generic report in the subject — e.g. "Labeling | Open WO:
Results" was invisible behind a "Work Orders" subject even on runs that
produced it. Verified fixed via a mocked SendGrid send (rebuilt image,
patched `SendGridAPIClient.send`) across prod/test and multi/single-view
cases — subjects are byte-identical between a category's prod and test run.

## Real run history (job_run_log, as of 2026-08-13 — historical)

Queried directly against `PlexProd.job_run_log`/`PlexTest.job_run_log`
(excludes local-dev noise rows like `scratch_test_*.yaml` — those come from
`docker compose run` testing on this machine, never a real Cloud Run
execution, and use a different `job_name` key so they can't corrupt real
retry-skip logic):

- `plex-etl-sales-orders` / `plex-etl-sales-orders-test`: running since 2026-07-21, 23–26
  `success` rows each — the oldest, most stable jobs.
- `plex-etl-work-orders`: 23 `success` + **1 `failed`** (2026-07-21) — the
  one real example of the retry mechanism actually mattering in this
  dataset.
- The 6 newer NetSuite-parity jobs (purchasing, obsolescence, inventory
  activity/snapshot, quality nonconformance, part-on-hand): 1–4 rows each,
  all `success` — consistent with their 2026-08-10/11/12 deploy dates, not
  a sign of anything wrong.

## What changed 2026-08-13 (standardization — historical)

1. Added `category` + per-view `display_name` to all 8 report configs
   (prod + test = 16 files) — `work_orders`, `sales_orders`, and
   `inventory_snapshot` already had it from the previous round; added it to
   `purchasing_open_orders`, `part_obsolescence`, `inventory_activity`,
   `quality_nonconformance`, `part_on_hand_inventory` today.
2. Rewired `email_utils.py` so environment (prod/test) is derived from
   `BQ_DATASET`, shown only in the body, and never affects the subject.
3. Audited all 16 Cloud Run Jobs + 32 Cloud Scheduler jobs against
   Terraform — **zero orphans found**, nothing to delete. The 2
   `monday-daily-sync*` schedulers in the same project are a different
   system entirely.
4. (Historical — manual `gcloud storage cp` into the prod paths is no longer
   done; see `OPERATIONS.md`.) Pushed the 5 new config files to GCS via `gcloud storage cp` (a
   `terraform apply` attempt was blocked mid-session) — functionally
   correct (content confirmed live and matching), but `gcloud storage cp`
   with no `--content-type` flag reset those objects' remote content-type
   to `application/octet-stream`. Terraform's config had *already*
   correctly declared `content_type = "text/plain"` for all 16 report-config
   objects the whole time — this wasn't a missing Terraform setting, just
   `gcloud` overwriting metadata Terraform already wanted right.
   **Resolved same session**: `terraform apply -target=...` on the 10
   affected objects reconciled it (10 destroyed, 10 recreated with correct
   content-type, same content). `terraform plan` now shows 0 add/0 destroy
   — only the pre-existing image-tag cosmetic drift remains (see below).

## What changed 2026-08-19 (historical)

> Historical record. Counts here are as of that date (8 pipelines, 16 jobs,
> 32 schedulers); the current picture is at the top of this page. The
> `terraform apply` runs described below predate `./scripts/deploy.sh` and the
> deploy guard (2026-09-25), which are now the only way to apply.

1. **Full schedule cascade moved from UTC to Mountain time.** All 32
   Cloud Scheduler jobs (16 main + 16 retry) now fire between 7:00 PM and
   9:45 PM `America/Denver` instead of scattered across 2 AM-5 PM UTC (main
   jobs) and a fixed 6 AM Mountain (retry) — see "Full schedule" above for
   the new per-category times. `scheduler_time_zone` changed from `UTC` to
   `America/Denver` in `terraform.tfvars`; every per-category `schedule`
   literal in `main.tf` was recomputed for the new window; `retry_scheduler_cron`
   moved from `0 6 * * *` to `45 21 * * *`. Confirmed live via
   `gcloud scheduler jobs list` — all 32 `plex-*` jobs on the new times, the
   2 unrelated `monday-daily-sync*` jobs untouched.
2. **`quality_deviation_report` added** — 3rd `bq_view` on
   `plex-etl-quality-nonconformance(-test)`, correlating Quality Deviations
   to Jobs/Problems/Parts/Workcenters. See
   `catalog/plex_quality_views_catalog.md` "Deviations" section for the
   schema discovery and `reports/sql/quality_deviation_view.sql` for the SQL.
3. **12 previously-orphaned SQL files deployed for the first time.**
   Terraform only tracks a GCS bucket-object per SQL file it has an explicit
   resource for — it doesn't infer new files from a yaml's `bq_view` list.
   Several bq_views added to already-deployed categories over time (7 on
   `sales_orders`, 2 on `work_orders`, 1 each on `purchasing_open_orders`,
   `part_on_hand_inventory`, and `quality_nonconformance` itself) never got
   a matching `google_storage_bucket_object` resource, so their SQL sat in
   the repo but was never actually pushed to GCS — `quality_turnaround_time_report`
   had been silently broken this way since 2026-08-14. Fixed: uploaded all
   12 files, added the missing Terraform resources (12 to add, 0 changed),
   and verified every affected job's views build cleanly by executing each
   test job directly. Two more real bugs turned up during that verification
   (both fixed same session, not pre-existing-and-ignored):
   - `quality_deviation_view.sql` compared an `INT64`-cast key against a
     `STRING` key (both `raw_Part_v_Job` and `raw_Quality_v_Problem` are
     currently empty ahead of Monday's real data load, so BigQuery typed
     their key columns as STRING) — fixed with symmetric `SAFE_CAST` on
     both sides of every join.
   - `mfg_job_schedule_view.sql` broke from the opposite direction: real
     data just started landing in `Part_v_Lot_Shelf_Life`, revealing it's
     actually typed `DATETIME`, not the numeric duration originally
     guessed — `SAFE_CAST(... AS FLOAT64)` has no valid cast path from
     DATETIME at all, so it failed even with SAFE_CAST. Fixed by passing
     it through as a raw STRING instead (still unconfirmed what the value
     means business-wise — just no longer crashing the view).

## Worth deciding (not changed — needs a call, not a guess)

- ~~Test runs email the same 3 real people as prod~~ **Decided 2026-08-21:
  keep as-is.** Emilio confirmed no change needed — test emails continue
  going to all 3 recipients (`emilio.dominguez@`/`jennilyn.tockstein@`/
  `marketing@parasolgroupinc.com`). Revisit only if that inbox noise
  actually becomes a problem in practice.
- ~~Renaming the legacy `plex-etl`/`plex-etl-test`/`plex-daily-sync` Sales
  Orders names~~ **Done 2026-09-04** (first rejected as not worth the
  destroy/recreate on 2026-08-13). They are now `plex-etl-sales-orders`,
  `plex-etl-sales-orders-test`, `plex-sales-orders-sync` and
  `plex-sales-orders-sync-test` — see CLAUDE.md "Job naming".
- ~~The image-tag cosmetic drift...~~ **Resolved 2026-08-13.** Every
  `google_cloud_run_v2_job` now has `lifecycle { ignore_changes = [image,
  client, client_version] }` — Terraform no longer tracks the deployed
  image at all, so it can't drift *or* get silently reverted by an
  unrelated `terraform apply`. `image_url` in `terraform.tfvars` is now
  always a pinned commit SHA (never `:latest`) and only matters for
  first-time job creation; `deploy/cloudbuild.yaml`'s single `deploy-all`
  step (all 30 jobs today, one loop) — or a manual `gcloud run jobs update
  --image=...`— is the only thing that ever moves a job onto a new image.
  Verified live: `terraform plan` shows `No changes` immediately after a
  real `gcloud run jobs update`, both right after adding the lifecycle
  block and again after a full rebuild+redeploy to commit `2f235d2`.
