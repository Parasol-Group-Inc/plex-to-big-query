# Plex Data Hub

`index.html` is one self-contained page over the whole pipeline: every report
view, raw table and pipeline as a card, plus schedules, the probe and
dispatcher logic (Mermaid), Cloud Run jobs, datasets, deploy guards, recent
changes and open items. Clicking a card opens:

- **Report:** overview and lineage (Plex view → raw table → upstream view → report → readers), the Plex SQL Developer query, the BigQuery SQL and the business doc.
- **Raw table:** extraction settings (filter, probe columns), column list from the schema catalog, the reports that read it, and an aliased `SELECT TOP 100` for Plex.
- **Pipeline:** jobs, prod/test YAML count check, views, tables and the prod YAML.
- **Scorecard tile** (Scorecard tab): the question it answers, today's source and its audit verdict, the replacing view(s) linked to their report modals, raw tables, the Field Manual's "why it is built this way" and "watch out", and the view's Plex and BigQuery SQL. Report modals link back to the tiles that read them.

- **Scorecard figure** (Scorecard view tab): a replica of the Looker Studio board as of 31 Jul 2026. Each of its 32 figures opens the Lineage Navigator's chart-level audit (Looker source, origin, freshness, verdict, data structure), then the board tile that replaces it with that tile's Plex and BigQuery SQL. A toggle switches every figure between **Expected** (the Looker value) and **Current** (recomputed from our report views in Prod or Test, as of the data snapshot). The figure modal shows both side by side, plus the query that computes the current value.

Report, tile, raw-table and pipeline modals also have a **Data** tab: row counts in Prod and Test, the view's columns and its first 25 rows. The Schedules & probe tab lays Prod and Test out side by side and shows the newest dispatch, job-run and probe-log rows.

- **Label Design tab:** how the Plex → Monday queue works end to end (flow diagram, what one push does, every job, table, board and secret, what was retired), the colour rule with its evidence, the colour catalog (filter by column or to labels that do not match), the push's emails, a runbook with SQL, traps and the `L` open items.

The Scorecard tab also carries the open decisions, the manual-data forms and hand-edited tables, vocabulary traps, "what might not be true", both glossaries (scorecard terms and Plex field names) and recent scorecard changes. It merges two artifacts that stay where they are: the Vox Migration Board (shared with Jennilyn, still published from `scripts/board/`) and the Scorecard Field Manual.

Published as an artifact: https://claude.ai/artifact/UYTn9LfVwgZe9MLgBAVeAt
(private to its owner until shared from the page's Share menu).

## Regenerate

```bash
python scripts/hub/snapshot_data.py   # optional: refresh the live data (read-only, ~1 min; ~0 GiB unless figures/measures are due)
python scripts/hub/label_colours.py   # optional: refresh the Label Design colour catalog (read-only)
python scripts/hub/build_hub.py
```

The build always writes `index.html` with **no BigQuery data**: that is the
committed copy, and its Data tabs and Current values say "no snapshot". When
`docs/hub/data_snapshot.json` exists, it also writes `index_live.html` with the
data embedded. **Publish `index_live.html` to the artifact.** Both the snapshot
and the live page are gitignored, because they hold real PlexProd rows
(customer names, order values) that belong in the org-only artifact, not in
GitHub.

### What a build costs in BigQuery (since 2026-12-02)

The hub is documentation, so a build should cost next to nothing. Until 12-02 a snapshot scanned
50-62 GiB: `SELECT * ... LIMIT 25` and `COUNT(*)` on every view in both datasets (LIMIT does not reduce
bytes billed; each view ran in full), plus all rule measures and figures every time. Now:

| Part | Source | Cost |
|---|---|---|
| View columns | table metadata; views are **not queried** (Data tab says "not sampled", with the query to run) | free |
| Raw-table row counts and last change | `__TABLES__` | free |
| Run logs (probe_log, job_run_log, etl_dispatch_log) | newest 60 rows | ~0 |
| Scorecard figures (Current values) | `figure_queries.py`, **PlexProd only**, re-measured when older than 24 h | ~5 GiB |
| Business-rule measures | re-run when older than 7 days | ~14 GiB |

Every query has `maximum_bytes_billed` = 2 GiB. `python scripts/hub/snapshot_data.py --refresh` forces
figures and measures. Measured 12-02: a refresh run 18.6 GiB, a rebuild within the TTLs 0.02 GiB.

### Pending tab: the page's own database (since 2026-11-19)

The Pending tab is the only part of the hub with state. Its items are documents in the artifact's
database (collection `pending`; notes in `pending_notes`), written by Claude with ArtifactData and
updated by people with the tab's buttons (Done, Waiting on someone, Not needed, Reopen, Add note).
The page holds only the code, so a rebuild never touches the list. The hub is therefore published
with capabilities (`pending_tab.CAPABILITIES`): a redeploy that omits `capabilities` keeps them; a
publish that passes a different set would drop them. Viewers read; anyone who can use the page
writes. `docs/hub/pending_seed.json` is the record of what Claude seeded on 11-19, not the live list:
read the database for that.

### One build, any machine (since 2026-11-12)

Every tab is now built by this one command; nothing is pasted in by hand.

| Tab | Built from | Inputs |
|---|---|---|
| Static tabs: Reliability, Label Design API, API third source (rendered from docs/PLEX_API_THIRD_SOURCE.md), Budget, Disaster recovery, New developer, Picking & staging | `scripts/hub/*_tab.py` | repo only |
| Report and table cards, Schedules, Scorecard, Label Design | repo files plus the BigQuery snapshot | `snapshot_data.py` |
| QuickBooks, Audit, Screen extraction, Customer notes | `qbo_tab`, `audit_tab`, `screens_tab`, `customer_notes_tab` | one machine only, see below |
| GCP audit (2026-11-19) | `gcp_audit_tab` | `docs/hub/folder_move_audit.json` (gitignored), else the stored render |
| Pending (2026-11-19) | `pending_tab` | none: items live in the artifact's database, see below |

Each of the last four inputs lives on one machine:
- **QuickBooks:** Emilio's own gcloud login (Application Default Credentials) with read access to each client's QuickBooks project.
- **Audit:** `docs/hub/audit.json`.
- **Screen extraction:** the Windows laptop's `docs/hub/screens/`.
- **Customer notes:** the primary folder's `etl-manual/customer_note/`.

`scripts/hub/tab_store.py` covers them. Whenever a build can render one of these tabs it saves the
render to `gs://voxdatalake-plex-screenshots/hub-tabs/` (private). A build without the inputs uses the
last saved copy, so the tab is never dropped. A page with no QuickBooks tab, rendered or stored, is
refused unless you pass `--no-qbo`, because publishing it would delete the tab (2026-10-22).

The store is read and written with the gcloud CLI: your own login, or for Claude,
`CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT=claude-operator@...`. Seed it from a published page with
`python scripts/hub/tab_store.py --seed <page.html>`.

**Build in `ptbq-dev`, not the primary folder.** The build rewrites the committed `index.html`,
which leaves the primary folder dirty, and `deploy.sh` refuses a dirty tree. If you did build there,
run `git checkout -- docs/hub/index.html`.

`refresh_live_data.py` (swap only the data in a published page) is kept for a quick data refresh,
but the full build above is the normal path.

Run it after any change to `reports/*.yaml`, `reports/sql/`, `reports/plex_sql/`
or `docs/reports/`, commit the new `index.html`, and republish the artifact from
`index_live.html` (it includes the QuickBooks tab; see the last section).
Edit the page in `scripts/hub/template.html`, never `index.html`.

| Input | What it gives the page |
|---|---|
| `scripts/hub/qbo_tab.py`, `docs/hub/qbo_atlas.html` | the QuickBooks tab, added to `index_live.html` only (BigQuery, each client's own project) |
| `scripts/hub/rules_tab.py`, `docs/hub/business_rules.json` | the Business rules tab (2026-11-13): 93 rules with who decided, reports, SQL lines and a measure query that `snapshot_data.py` re-runs when the last results are over 7 days old; `--md` writes `docs/BUSINESS_RULES.md` |
| `TAB_GROUPS` in `scripts/hub/template.html` | the grouped tab bar (2026-11-13): add a new tab's key to a group there, or it shows under "More" |
| `reports/*.yaml`, `reports/test/*.yaml` | pipelines, extractions, `bq_view` lists, prod/test count check |
| `reports/sql/*.sql` | BigQuery SQL; `raw_*` and `{dataset}.<view>` references build the lineage |
| `reports/plex_sql/*.sql` | Plex SQL Developer equivalents and their header (`confidence`, `plex_views`, `notes`) |
| `docs/reports/*.md` | status line and business doc |
| `catalog/full_schema_catalog.csv` | columns and types of each Plex view |
| `docs/hub/platform.json` | jobs, schedules, probe, functions, ops tables, Mermaid, changelog, open items, traps; `label_design` = the Label Design tab's text |
| `docs/hub/label_design_colours.json` | the Label Design tab's colour catalog: each pushed status label's colour on Plex Import Test and Design & QA, what a move turns it into, how often Plex sent it. Written by `scripts/hub/label_colours.py` (read-only; `--check` fails on drift) |
| `scripts/board/board_data.py` | scorecard tiles, open decisions, forms, glossary, recent changes: imported, so the hub and the Migration Board never disagree |
| `score-card-reference/vox_scorecard_navigator.html` | the per-figure Looker audit, read from its `tile-data` JSON; `FIGURE_TILES` in `build_hub.py` ties each figure to a board tile |
| `docs/hub/data_snapshot.json` (gitignored) | written by `snapshot_data.py`: view columns (metadata), raw-table counts, run logs for PlexProd and PlexTest; scorecard figure values (Prod) and rule measures, carried over until stale |
| `scripts/hub/figure_queries.py` | one BigQuery query per Scorecard-view figure (`{ds}` = dataset), its format and what it reads; `None` when the figure has no Plex source |
| `docs/hub/field_manual.json` | per-tile teardowns (matched to tiles by view name), traps, risks, the 93-term Plex glossary |

`field_manual.json` is a one-time snapshot of the Field Manual artifact
(https://claude.ai/code/artifact/2e629322-e24f-4402-87bd-77217143011a), which has
no generator in the repo. Edit the JSON when a teardown changes. The board's
content is owned by the scorecard project: change it on `dev-scorecard`, not here.
A tile whose view no pipeline creates shows a red "view not built" pill, and the
build prints it.

`platform.json` is hand-curated, compiled from CLAUDE.md, CHANGELOG.md,
`docs/PROBE_BUILD_PLAN.md`, `docs/OPEN_ITEMS.md` and `terraform/main.tf` on
2026-10-20. It does not update itself: refresh it when schedules, jobs or the
probe change. Values that come from the gitignored `terraform.tfvars` (the
scheduler time zone, the Sales Orders test cron) are taken from the docs.

## Plex SQL equivalents

Every table is aliased (`FROM Sales_v_PO AS po`), as Plex SQL Developer
requires even for single-table queries. A report view that reads another
report view has the upstream logic inlined as CTEs, so each file runs on its
own. None has been run in Plex yet: see D13 in `docs/OPEN_ITEMS.md`.

## Prod vs Test

Both environments run the same image and code from different configs, and
they behave differently:

- **Prod** jobs are started by the `etl-dispatcher` function from
  `PlexOps.etl_schedule`: probe rounds at 1, 6 and 11 PM, a full run at 4 AM, and
  one probe follow-up 15 minutes after a failure. Each run logs a row in
  `etl_dispatch_log`.
- **Test** jobs are started by their own nightly Cloud Scheduler entries, which
  send no RUN_MODE override. The run mode is therefore `scheduled`. The probe
  still computes and logs a fingerprint, but `probe_may_skip` never lets a
  scheduled run skip. Test always extracts in full.
- **The `-retry` scheduler** runs with `retry`, and does work only if today's
  scheduled run failed.
- **Label Design's explicit probe** is the one exception: it may skip on
  scheduled runs in both environments.

The comparison table, the run-path diagram and the test schedulers' "How it
runs" column come from `platform.json` (`env_compare`, `probe.prod_vs_test`,
`mermaid.env_paths`).

## The QuickBooks tab (built in, since 2026-10-23)

The hub also has a **QuickBooks** tab: fleet health (live from the 11 pipelines'
audit tables), scorecards for Kaya Naturals, On Demand Fulfillment, Ship Central
and SC Logistics (a Looker Studio build sheet per card), the project reference
and the six-diagram QBO Pipeline Atlas. It lives in this repo:

| File | What |
|---|---|
| `scripts/hub/qbo_tab.py` | renders the tab and injects it into the page; figures are queried from BigQuery in each client's own project (`kayadatalake`, `odfdatalake`, `shipcdatalake`, `sclogisticsdatalake`; Kaya's views from `marketing-dashboard-470415`), fleet health from `pcsdatalake`, `qsmdatalake` and the four above. To add a client, add it to `CLIENTS` and its pipelines to `FLEET` |
| `docs/hub/qbo_atlas.html` | the atlas (a complete page, embedded in the tab as an iframe); source of truth is now this copy |

`build_hub.py` adds the tab to `index_live.html` itself, so there is no second
step. The committed `index.html` never has it (it holds client financials,
like the data snapshot). Publish `index_live.html` and the tab stays.

This replaced a separate script in `quickbooks-to-biquery`, after a publish on
2026-10-22 silently deleted the tab. Two guards remain:

- If the tab can't be built (no access to a client project), `build_hub.py`
  exits with an error instead of writing a live page without it. `--no-qbo`
  skips the tab with a loud warning; never publish that page.
- Before replacing the live artifact, read it. If it has `qbo-tab-start` and
  your page doesn't, stop.

Building it needs **your own** gcloud login (`default` configuration and
`gcloud auth application-default login`), not `claude-readonly`, which has no
access to the client projects; and **Python 3.12 or newer** with `pyyaml` and
`google-cloud-bigquery` (on a Mac the system `/usr/bin/python3` is 3.9 and
fails with `SyntaxError: f-string: unmatched '['`; use `/opt/homebrew/bin/python3`
in a venv). Check a page before publishing: `grep -c qbo-tab-start index_live.html`
must print `1`. Edit the tab in `qbo_tab.py`; its health findings and reference
tables are dated snapshots (`HEALTH_ASOF`) refreshed by hand.
