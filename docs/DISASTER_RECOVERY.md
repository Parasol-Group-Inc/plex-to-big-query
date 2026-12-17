# Disaster Recovery — "the GCP account is lost, now what?"

Last reviewed: 2026-12-03 (off-project copies, backups found not listed, the vault)

> Two very different scenarios hide behind that question. Read the first
> paragraph of each section to figure out which one you're in.

## What breaks, and the quick fix (added 2026-11-12)

| What went wrong | Where the copy is | How to get it back |
|---|---|---|
| A table or view was deleted or overwritten in BigQuery | **Time travel**: 7 days, automatic | `bq cp voxdatalake:PlexProd.<t>@<ms-epoch> voxdatalake:PlexProd.<t>_restored` |
| A BigQuery-only table is damaged (no Plex source: every ordinary table in PlexOps, PlexProd, PlexTest, VoxScorecardsLive, plex_fg_prices, plex_mirror, sandbox, QuickBooksSandbox except `raw_*` / `live_*`; since 12-03 found by the query, not listed) | **`Backups` dataset**: dated copies `<Dataset>__<table>_<YYYYMMDD>`; weekly snapshots, 90 days (the 11-11 `VoxScorecardsLive__*` copies never expire) | `bq cp -f voxdatalake:Backups.<name> voxdatalake:<Dataset>.<table>_restored`, compare, then swap. List: `bq ls --max_results=500 voxdatalake:Backups` |
| A view's SQL was changed or dropped (Jennilyn's console views included) | **`Backups.object_definitions`** (since 12-03): every view / table / routine DDL, a row each time it changed, daily, no expiry | `SELECT ddl FROM voxdatalake.Backups.object_definitions WHERE dataset='<ds>' AND name='<view>' ORDER BY captured_at DESC LIMIT 1`, then run that CREATE statement |
| The whole voxdatalake project is deleted or unreachable | **DR project `voxdatalake-dr`** (since 12-03, once `scripts/dr/setup_dr.sh` ran): weekly full table copies (`dr_backup`, 120 days), secrets (`dr-secret-mirror`), bucket copies (`gs://voxdatalake-dr-backup`). Both projects carry a deletion lien | Section "Off-project copies" below, then Scenario B |
| Google access itself is gone (accounts, folder, billing) | **The vault** (`docs/DR_VAULT.md`): credentials, licence, tfvars, who to call | `docs/DR_VAULT.md` |
| A `raw_*` table or a report view is wrong | Plex and git | Re-run the job; the views are rebuilt from `reports/sql/` |
| Terraform state is damaged or rolled back | `gs://voxdatalake-terraform-state` is **versioned** (on since 2026-10-27; 471 versions on 11-12) | `gcloud storage ls -a gs://voxdatalake-terraform-state/plex-to-big-query/`, copy the good generation back over the live object, then `terraform init` |
| Code, Terraform or docs lost | GitHub (every branch pushed). Also git bundles in `~/plex-monitor/backups/` on Emilio's Mac (`plex-to-big-query_<date>.bundle`) | `git clone <bundle> restore-dir` |
| The dispatcher stopped (no prod runs) | Code in `deploy/etl_dispatcher/`; times in `PlexOps.etl_schedule` | Redeploy the function with the `gcloud functions deploy etl-dispatcher` command in `terraform/main.tf` (keep `--max-instances=1`, `--timeout=300`) |
| A prod run time is wrong | `PlexOps.etl_schedule` (a `days` column since 11-12 says which weekdays) | Change it with SQL, not Terraform. Backups: `Backups.PlexOps__etl_schedule_20261112`, `_before_weekend_20261112` |
| The picking app (Cloud Run `picking-app-prod` = production on Plex PROD, `picking-app` = test on Plex TEST; the picking tracker since 12-01) is gone or broken | Code in `deploy/picking_tracker/`; NOT in Terraform (Terraform owns `PlexOps.pick_events`, its daily snapshot and the "could not save" alert). State, rules, creators, pickers and schedulers: `PlexOps.pick_events` (append-only, `pick_id` `_config` for the Admin settings), snapshot daily as `Backups.PlexOps__pick_events_daily_<date>` | From the primary folder on a clean `main`: `PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh` (one build, both apps; keep `--max-instances=1`). A broken build: route traffic back to the previous revision (`gcloud run services update-traffic`). A bad change by a person: `scripts/picking_admin.py void\|restore ... --yes`, then `restart --yes` (`--env prod` or `test`). Damaged events: restore the latest daily snapshot, then `restart`. `docs/PICKING_TRACKER.md`, "Two apps" and "Fail-safe". The older move app (`deploy/picking_app/`, `PlexOps.picking_move_log`, rollback revision `picking-app-00005-jc7`) is retired: `docs/PICKING_STAGING_APP.md` |
| The laptop is lost | Nothing is laptop-only since 12-03: `terraform.tfvars` is secret `terraform-tfvars` (every `./scripts/deploy.sh` refreshes it), the driver is in `gs://voxdatalake-build-assets`, `.env` is rebuilt from Secret Manager | `scripts/dev_setup.sh` rebuilds `.env` and `driver/`; `gcloud secrets versions access latest --secret=terraform-tfvars --project=voxdatalake > terraform/terraform.tfvars`. `scripts/backup_to_bucket.ps1` (Windows) is no longer needed |

**In plain words.** Data lost: at most a day for anything the ETL reloads
(next run); for BigQuery-only tables, up to a week (the weekly snapshot; since 12-01 the watchdog's `backups` check fails
when a listed table is missing from the newest set, as three were on 11-23 and 11-30),
unless it is inside the 7-day time-travel window, when it is minutes.
Time to restore one table: about 15 minutes. Time to rebuild the whole
project from nothing: a working day (Scenario B), most of it waiting on
Plex support if the driver licence is lost.

**Who to call.** The two project Owners: Emilio Dominguez and Jennilyn
Tockstein. Plex support for the ODBC driver licence; SendGrid and Monday
admins for their keys.

**Not infrastructure.** The hourly Windows and Mac monitors (Plex live
screens task, the `~/plex-monitor` scripts) run on laptops. If a laptop is
lost, nothing in production stops; the Cloud Run watchdog and screens jobs
carry on.

---

## Off-project copies (since 2026-12-03)

Until 12-03 every backup (the `Backups` dataset, Terraform state, the laptop backup with the
secrets) lived inside `voxdatalake`, so deleting that one project lost the data **and** its
copies. Now a second project, **`voxdatalake-dr`**, pulls a copy every week. It is set up once by
an Owner: `./scripts/dr/setup_dr.sh` (safe to re-run; reads only, never changes voxdatalake data).

| What | How it gets there | When | Kept |
|---|---|---|---|
| Every hand-built BigQuery table (same list as the weekly snapshots) + `Backups.object_definitions` | Scheduled query `dr_copy_weekly` **in the DR project**, as `dr-backup@voxdatalake-dr` (read-only on voxdatalake): full `COPY`, not snapshots | Tuesday 08:00 UTC | 120 days, `dr_backup.<Dataset>__<table>_<YYYYMMDD>`; log `dr_meta.dr_copy_runs` |
| Every Secret Manager secret, `terraform-tfvars` included | Cloud Function `dr-secret-mirror` + Scheduler `dr-secret-mirror-weekly`: a new version only when the value changed | Wednesday 09:00 UTC | every version |
| Buckets: Terraform state (+ old laptop backups), build-assets (ODBC driver + licence), report-configs, monday-sync-backups | Storage Transfer jobs `dr-copy-<bucket>` | every 7 days | versioned bucket `gs://voxdatalake-dr-backup` |

**Why pull, not push:** the DR jobs run as the DR project's own account. Nothing in voxdatalake
(and no key from it) can write to or delete the copies.

**Deletion liens** on both projects: `gcloud projects delete` fails until an Owner removes the lien
(list: `curl -H "Authorization: Bearer $(gcloud auth print-access-token)" "https://cloudresourcemanager.googleapis.com/v1/liens?parent=projects/<id>"`). An accidental or malicious project
delete is the scenario this whole section exists for.

**Watched:** the watchdog's `dr_copy` check (needs `dr_project = "voxdatalake-dr"` in tfvars) mails
when the copy has not run for 9 days or missed tables.

**Restore a table** into a rebuilt project:
`bq cp voxdatalake-dr:dr_backup.<Dataset>__<table>_<YYYYMMDD> <NEW>:<Dataset>.<table>`.
**Restore a secret:** `gcloud secrets versions access latest --secret=NAME --project=voxdatalake-dr | gcloud secrets versions add NAME --data-file=- --project=<NEW>`.

**What it still does not cover:** the company folder, billing account or Google accounts (the
vault, `docs/DR_VAULT.md`); Looker Studio reports (owned by a person, not exportable here);
Monday boards (Monday's own retention).

---

## Scenario A — Emilio's personal Google account is lost/inaccessible

(Forgotten password, disabled 2FA device, account compromised, offboarded,
etc. — but the **GCP project `voxdatalake` itself still exists**.)

**This is fully recoverable — confirmed 2026-07-20.** A second human already
holds `roles/owner` on the project:

```
roles/owner   user:emilio.dominguez@parasolgroupinc.com
roles/owner   user:jennilyn.tockstein@parasolgroupinc.com
```

If Emilio's account is ever lost, Jennilyn can grant a replacement person
Owner/Editor access immediately in IAM & Admin → IAM — no Google Workspace
Super Admin or org-level recovery needed. Re-check this periodically
(people leave, roles get cleaned up):

```bash
gcloud projects get-iam-policy voxdatalake --format="table(bindings.role,bindings.members)" --flatten="bindings[]" | grep -i "owner\|editor"
```

If this ever comes back showing only one Owner, add a second one before it
becomes urgent.

---

## Scenario B — the entire GCP project is deleted or unrecoverable

(Billing lapses and Google deletes the project after the grace period,
accidental `gcloud projects delete`, or Scenario A above with no org
backstop.) This is the "truly start from zero" case, and it's where the
gaps actually are. Here's what's recoverable vs. not, as of 2026-07-20:

| Asset | Recoverable? | From where |
|---|---|---|
| All application code, Terraform config, docs | ✅ Yes | git (GitHub) |
| Terraform state | ⚠ Partially | Was in `gs://voxdatalake-terraform-state` — gone if the project is deleted. But the state file mainly records *what exists*, not secret values, so losing it just means re-`import`-ing or re-`apply`-ing into a fresh project (see Step 3 below) |
| `terraform.tfvars` (real values: emails, view names, etc.) | ⚠ Partially | Gitignored by design (correct — never commit it). The **only** other copy is on Emilio's machine. **Gap: back this up somewhere durable** (password manager, encrypted note) since it's not secret material but is needed to reconstruct config quickly |
| Plex IAM access token (`plex-access-token-prod`, company user gcp.odbc.vox since 2026-11-18), screens login (`plex-portal-*`), REST API pair, ODBC user/password, company code, SendGrid API key, **Monday API key** (the secret **values**; `backup_to_bucket.ps1` lists them) | ❌ Not from GCP | Only in Secret Manager, gone with the project. The Plex token can be regenerated from the Plex portal if Plex account access still exists. SendGrid key can be regenerated from the SendGrid account. **Gap: no backup of the current values outside GCP** |
| Plex ODBC driver + applied license (`OAODBC64.LIC`) | ⚠ Partially | Currently in `gs://voxdatalake-build-assets` (gone with the project) AND locally in Emilio's `driver/`+`zipfiles/` folders (gitignored, this machine only). **Gap: no off-GCP, off-laptop backup** of the licensed driver or the original vendor packages. Re-obtaining requires re-running the full `docs/archive/APPLY_DRIVER_LICENSE.md` process from a fresh Plex-support-provided driver package plus the license serial/key (`004193623`/`35057920` — also only recorded in this repo's docs and Emilio's local `zipfiles/`) |

### Update 2026-09-30 — what changed since the table above

- **Six secrets, not five.** `monday-api-key` (Label Design push) was added
  on 2026-09-25. It is **Jennette Boone's personal Monday token**: if she
  resets it or leaves, the push fails at credential fetch. A dedicated
  Monday account/token before the prod push goes live removes that risk.
- **`zipfiles/` and `driver/` are now in the backup.**
  `scripts/backup_to_bucket.ps1` zips both. Run it from the **primary
  folder** (`plex-to-big-query`), the only one that has them, along with
  `.env` and tfvars. The backup still lives in this same GCP project, so it
  protects against losing the laptop, not the project. Gap 2 below still
  stands for that.
- **Local state files are leftovers.** The primary folder still holds
  `terraform/terraform.tfstate` (0 bytes) and `.tfstate.backup` from
  2026-07-20, from before the move to the `gcs` backend. The real state is in
  the bucket. They are safe to delete once the bucket's state is confirmed
  (`terraform state list` from the primary folder).
- **New developers** get the secret values and the driver through
  `scripts/dev_setup.sh`, once an Owner has granted the read access listed in
  `docs/ONBOARDING.md`.

### Closing the gaps (recommended, doesn't require an emergency to do now)

1. Add a second GCP Owner (Scenario A, above).
2. Put a copy of `terraform.tfvars`, the actual secret values, and the
   driver license serial/key into a shared password manager or secure vault
   the whole team can access — not just this laptop.
3. Upload the vendor driver packages (`zipfiles/*.tar`) and the licensed
   `driver/` folder (with `OAODBC64.LIC`) to that same durable location, or
   at minimum to a second GCS bucket in a *different* GCP project so a
   single project deletion can't take out both copies.

### Bootstrap runbook (once the gaps above are closed, or you're doing this proactively to test the process)

**The deploy guard still applies in a disaster.** Terraform runs
`scripts/tf_guard.py` on every plan and apply, and refuses unless you are in a
primary clone (not a `git worktree`) on `main`, with a clean tree equal to
`origin/main`. So the `main.tf` backend edit in step 4 is a commit that is
pushed to GitHub's `main` *before* `terraform init` — that keeps GitHub the
record of what the new project was built from, which is the whole point of the
guard. Only if GitHub itself is unreachable, run the Terraform steps with
`TF_GUARD_OVERRIDE="disaster recovery: <what happened, who>"` in front of each
command (the reason is echoed into the plan and recorded in the
`deployed_from` output), and push the commit as soon as GitHub is back.

```bash
# 1. Create the project
gcloud projects create NEW-PROJECT-ID --name="Plex to BigQuery"
gcloud config set project NEW-PROJECT-ID
# Link billing in Console: Billing → link a billing account

# 2. Recreate the Terraform state bucket (outside Terraform's own management)
gcloud storage buckets create gs://NEW-PROJECT-ID-terraform-state \
  --project=NEW-PROJECT-ID --location=us-central1 --uniform-bucket-level-access
gcloud storage buckets update gs://NEW-PROJECT-ID-terraform-state --versioning

# 3. Recreate the build-assets bucket and restore the driver+license
gcloud storage buckets create gs://NEW-PROJECT-ID-build-assets --project=NEW-PROJECT-ID
gcloud storage cp -r <your backed-up driver/ folder>/* \
  gs://NEW-PROJECT-ID-build-assets/plex-odbc-driver/
# If you don't have a backed-up driver/, see docs/archive/APPLY_DRIVER_LICENSE.md
# to re-license from a fresh Plex-support-provided driver package.

# 4. Point Terraform at the new project + new state bucket
# Edit terraform/main.tf's backend block: bucket = "NEW-PROJECT-ID-terraform-state"
# Every reports/*.yaml sql_file also hardcodes gs://voxdatalake-report-configs/ —
# if report_configs_bucket gets a new name (bucket names are global, so it may
# have to), change those URIs in both YAMLs of every pipeline too.
# Commit those edits (with a CHANGELOG entry), merge to main, push.
git pull   # the primary clone, on main, now equal to origin/main
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Fill in terraform.tfvars from your backed-up copy (or reconstruct from
# docs/CLICKUP_TEAM_GUIDE.md's documented live values), pointing
# gcp_project at NEW-PROJECT-ID — and delete the example's legacy
# cloud_run_job/scheduler_job lines (the example's comments say which).
# terraform.tfvars is gitignored, so it doesn't make the tree dirty.
terraform init
cd ..
./scripts/deploy.sh    # Cloud Run jobs fail "image not found" until step 6 — expected

# 5. Restore ALL SIX secret VALUES. Since 2026-09-30 every backup holds them
# (secrets.env, written by scripts/backup_to_bucket.ps1), so no pasting:
./scripts/restore_secrets.sh --project NEW-PROJECT-ID              # dry run
./scripts/restore_secrets.sh --project NEW-PROJECT-ID --apply
# If the old bucket is gone too, download secrets.env from wherever the
# backup was copied and pass it with --file secrets.env.

# 6. Build and push the image (driver must be in driver/ locally, from
# the build-assets bucket restored in step 3). Tag with a commit SHA, never
# ":latest" — set that SHA as image_url in terraform.tfvars before the
# re-apply below.
gcloud storage cp -r gs://NEW-PROJECT-ID-build-assets/plex-odbc-driver/* driver/
SHA=$(git rev-parse --short HEAD)
docker build -t us-central1-docker.pkg.dev/NEW-PROJECT-ID/plex-pipeline/etl:$SHA .
docker push us-central1-docker.pkg.dev/NEW-PROJECT-ID/plex-pipeline/etl:$SHA
# Update terraform.tfvars: image_url = ".../etl:$SHA"
./scripts/deploy.sh
# This deploy DOES set the image — every job's `lifecycle { ignore_changes }`
# only blocks CHANGES to an already-existing resource, not its initial
# value at creation. On any LATER rebuild, this step stops working and you
# need an explicit `gcloud run jobs update JOB --image=...` per job instead
# (or deploy/cloudbuild.yaml's deploy-all step, after ./scripts/deploy_preflight.sh) — see docs/TROUBLESHOOTING.md
# § "Full rebuild procedure."

# 6b. Deploy the dispatcher BEFORE the schedulers hit it (else 404 every 5 min),
# using the `gcloud functions deploy etl-dispatcher` command in terraform/main.tf,
# then load the run times: deploy/etl_dispatcher/seed_schedule.sql (PlexOps.etl_schedule),
# or restore Backups.PlexOps__etl_schedule_<latest>. BigQuery-only tables
# (probe_log, msl_demand_daily, scorecard_goals_app, VoxScorecardsLive) come back
# from the Backups dataset ONLY if it survived: it is in the same project, so a
# project deletion takes it too. Copy it out to another project now and then.

# 7. Report configs: nothing to upload. Every reports/ YAML and SQL file (184 on 11-12)
# is a Terraform-managed GCS object, created by the step 4 deploy from git.

# 8. Test before trusting it — every *-test job (15), not just one
for job in $(grep '_ALL_JOBS:' deploy/cloudbuild.yaml | cut -d'"' -f2 | tr ' ' '\n' | grep -- '-test$'); do
  gcloud run jobs execute "$job" --region=us-central1 --project=NEW-PROJECT-ID --wait
done
# ...then query each job's views — exit code 0 doesn't prove a view exists (CLAUDE.md)
```

Everything in steps 1, 2, 4 (config), 7, and 8 comes entirely from git —
zero dependency on any one person or machine. Steps 3, 5, and 6 are the
parts that currently depend on backups that don't yet exist outside this
laptop — closing those three gaps is the real work, not writing this
runbook.

**One more thing not in the table above:** `terraform.tfvars` itself
(gitignored, local-only) is backed up to
`gs://voxdatalake-terraform-state/plex-to-big-query/terraform.tfvars.backup`
— same bucket as Terraform state, so it survives exactly as well as state
does (gone if the whole project is deleted, fine if only Emilio's laptop
is lost). Re-upload it after every edit; see the file's own header for the
command.

**Backups live in the same project (2026-11-12).** The `Backups` dataset, the
state bucket and Secret Manager all sit in `voxdatalake`. They cover mistakes,
not the loss of the project. Git (GitHub plus the Mac bundles) is the only copy
outside it. The open gap is a periodic export of `Backups` and
`secrets.env` to a second project.
