# Jobs audit, 2026-12-01 (covers 2026-11-23 to 2026-12-01 05:40 MT)

Read-only audit of every scheduled job after a week with no repo activity. Sources:
`PlexOps.etl_dispatch_log`, `PlexOps.watchdog_log`, `PlexOps.screen_recon`,
`PlexProd/PlexTest.job_run_log`, Cloud Run executions, Cloud Logging (ERROR and up), the
BigQuery Data Transfer run logs, `Backups.__TABLES__`, and a Terraform plan on `main`.

## Verdict

The ETL is healthy. Every failed run (28 prod runs) was Plex refusing ODBC logins, and each
episode recovered on its own through the outage breaker. One real defect was found on our side:
**the weekly backup has been incomplete since 11-23**. Its fix is in this commit; it is deployed with
`./scripts/deploy.sh` (Terraform) and Cloud Build (watchdog).

| Area | State |
|---|---|
| Prod dispatch | 9 days, all slots dispatched; weekday 4 AM full runs complete on 11-23, 11-24, 11-26, 11-30, 12-01 (14/14) |
| Failed prod runs | 28, all `ODBC connection failed` (Plex side), see "Plex ODBC refusals" |
| Test cascade | 14/14 jobs on each of 6 weeknights, 0 failures |
| Screens job (`plex-live-screens`) | `current` on every run except 3 runs on 11-30 05:21 (`odbc_unreachable`, during the refusal window) |
| Watchdog | ran every 30 min (335 runs); alerts listed below |
| Label Design push | items pushed on 11-23, 11-25, 11-30 (53), 12-01; no `label_design_pending` failure |
| Terraform drift | none: plan on `main` "found no differences" (12-01) |
| Image drift, schedulers, dispatch stuck/missed | all checks clean all week |
| Weekly backup | **incomplete 11-23 and 11-30 (3 tables skipped)**, fixed here |
| `msl_demand_daily` | **no row for 11-24** (Google failed to start the job); every other day present |

## Plex ODBC refusals (D20)

All failures are `08S01` at the first connect: "Session refused by service (2404)", "connection
unexpectedly closed by peer (2300)", "connection reset by peer (2310)" or "no answer within 60 s".
The breaker held due slots after two failures and ran one recovery per job once a canary
connected.

| Window (MT) | What failed | Recovered |
|---|---|---|
| 11-24 18:20-19:00 | 3 probes (inventory activity, supplier returns, part routing); part lot held | canary 19:00, recovery 19:05 |
| 11-24 23:25-23:40 | 2 probes; 3 held | canary 23:40 |
| 11-25 04:00-06:35 | 4 of the 4 AM full runs, 4 Label Design runs (05:02-06:32) | canary 06:35; `odbc_connect` mailed 06:41 |
| 11-27 04:20-07:50 | 4 full runs, 3 Label Design runs; 4 held | recoveries 04:40-05:10; Label Design from 08:00 |
| 11-30 05:02-06:17 | 3 Label Design runs | canary 06:20 |

Pattern: early mornings (04:00-07:50 MT), as in October (D20: "three start around 4 AM MT"), plus
one evening on 11-24. Short, self-healing, nothing to change on our side. The 11-24 evening and
11-25 morning windows produced the only real-time emails (`odbc_connect`, one each).

**Thanksgiving (11-26): ODBC served old data, not refused.** The watchdog's `odbc_vs_plex` mailed
at 11:11 MT: ODBC's newest order change was 11-25 16:19 MT while Plex's API had 6 newer ones (7 h
behind). Plex's ~4-hourly ODBC refresh skipped the holiday morning; it caught up the same day. The
`raw_freshness` alerts on 11-25 10:11 (5 tables) and 11-26 23:11 (6 tables) follow from the same
two days: failed full runs on 11-25, and probes that keep unchanged tables; the 11-27 and 11-30
full runs refreshed them (last failure 11-27 13:40).

## Defect: the weekly backup skipped its last 3 tables (fixed)

`backup_snapshots_weekly` (Monday 06:00 UTC, `terraform/backup_snapshots.sql`) failed on 11-23
and 11-30 with `Not found: Table voxdatalake:VoxScorecardsLive.stalled_win_lost_18409621334`.
The Monday board behind it was renamed "won/lost", so the table became
`stalled_won_lost_18409621334` (added to the list on 11-16; the old one was then deleted). The loop
stopped at the missing table, so:

- the 29 tables before it were snapshotted (30 in the 11-30 set, counting a milestone copy);
- `VoxScorecardsLive.stalled_won_lost_18409621334`, `PlexProd.part_usage_monthly` and
  `PlexProd.manual_data_access` were not; their newest weekly snapshot is 20261116.
  (`manual_data_access` also gets a daily copy from each milestone; the newest is 20261123.)

**Why nothing noticed:** the watchdog's `backups` check counted 20+ tables in a set, and 30 passed.

**Fix (this commit):**
1. The old table name is removed from the list.
2. Each snapshot runs in its own `BEGIN ... EXCEPTION`: a missing or failing table is skipped, the
   rest are backed up, and the run then fails with `backup_snapshots: N of M table(s) not backed up:
   <table>: <error> | ...`, so the Data Transfer run still shows as failed.
3. The watchdog's `backups` check also reads the list (`backup_snapshots.sql` is now copied into the
   ETL image next to `watchdog.py`) and fails when a listed table that still exists is missing from
   the newest full set. Run against today's Backups it reports exactly the 3 tables above.
   Tests: `tests/test_watchdog_backups.py`.

Verified: the skip-and-raise loop was run read-only (SELECT in place of the snapshot) against a
list with the missing table; it continued past it and raised the message above. The new script
passes a BigQuery dry run.

**Not done here:** an extra snapshot of the two unbacked tables today. Claude's shell cannot write to
BigQuery directly (`bq` ignores impersonation, and the token route was refused). The fixed job takes
them on Monday 12-07; to take them now, from a login with write access:

```
bq cp --snapshot --expiration=7776000 voxdatalake:PlexProd.part_usage_monthly voxdatalake:Backups.PlexProd__part_usage_monthly_20261201
bq cp --snapshot --expiration=7776000 voxdatalake:VoxScorecardsLive.stalled_won_lost_18409621334 voxdatalake:Backups.VoxScorecardsLive__stalled_won_lost_18409621334_20261201
```

## `msl_demand_daily` has no row for 2026-11-24 (cannot be filled)

The scheduled query (13:00 UTC daily) logged `Failed to start job ... UNAVAILABLE: AetherBridge:
RPC::DEADLINE_EXCEEDED` on 11-24: a Google-side failure to start, with no retry. The watchdog mailed
at 07:41 MT (`msl_daily`), but no one re-ran it that day. The table is a daily picture of a view, so
the day cannot be rebuilt (time travel ended 12-01 13:00 UTC, and views cannot be time-travelled).
Trend charts have one gap on 11-24. Next time: re-run the same day (`docs/OPERATIONS.md`, "Daily
demand history").

## Other errors in the logs (no action)

| Error | Count | Meaning |
|---|---|---|
| `Already Exists: Table PlexOps.api_trigger_log` / `PlexProd.label_design_push_log` | 314 + 53 | create-if-missing calls; audit-log noise only |
| SendGrid `HTTP Error 503` in the watchdog (11-23 18:41 UTC) | 1 | SendGrid outage for one call; the alert went out on the next run (12:11 MT, `alerted`) |
| Scheduler `plex-etl-watchdog-sync` HTTP 500 (11-26 14:10 UTC) | 1 | one failed trigger; the next half-hour ran |
| Plex REST API HTTP 500 (`odbc_vs_plex`, 11-27 up to 09:42 MT) | 7 checks | Plex's API down briefly; the check is blind, not wrong |
| `picking-app` `run.services.setIamPolicy` denied (11-24 00:53-00:56 UTC) | 13 | the known limit: claude-operator cannot set the service's IAM (CLAUDE.md) |
| `label_design_coverage` (11-23 12:11 MT) | 1 alert | order 18, 93127-07DRNU1-0, 140 min in neither source; arrived after |

## Access refusals from people (decision, not a fault)

Two people have been refused BigQuery queries from a browser almost every working day since 11-02:
`bigquery.jobs.create` denied in `voxdatalake`.

- matt.gapinski@voxnutrition.com: 84 since 11-23 (30 on 11-24, 39 on 11-25), ~300 since 11-02
- felicity.michaels@voxnutrition.com: 6 since 11-23, ~120 since 11-02

(holden.witt, justin.johnston and sydney.walker had a few in early November, none since.)
This looks like a Looker Studio report or sheet set to the viewer's credentials, which they open
and see fail. Either grant them `roles/bigquery.jobUser` plus read on the datasets, or switch the
report to owner's credentials. Access is Jennilyn's call (OPEN_ITEMS D45).

## Same day, afternoon: history screen failed at the month boundary (fixed)

From 09:21 MT the screens job's history read failed ("Shipper History: line 35685436 returned twice";
35687245 at 13:21), and both the watchdog (`screens_job`) and the screens digest mailed ACTION NEEDED.
Cause: Plex treats `ShipDateEnd` as an inclusive date. The November window (11-01 to 12-01) also
returned 12-01's shipments (the job log shows November growing 512 -> 514 -> 531 lines), and the
December window returned them again. SH00538, line 35685436, shipped 12-01 01:41 MT. The October to
November boundary never showed it because 11-01 was a Sunday. Shipping Revenue has skipped
such repeats since 11-13; Shipper History now does the same (`fetch_history`), and still fails on a
repeat inside one window. Impact: the history comparison was blind for the day; no report reads
it and nothing wrong was loaded.

Deployed the same afternoon: the backup query (`deploy/2026-12-01T2057Z`) and Cloud Build from
`2311895` (watchdog). The history fix needs its own merge and Cloud Build.

## How to repeat this audit

```sql
-- outcomes per day
SELECT DATE(dispatched_at,'America/Denver') d, reason, outcome, COUNT(*) n
FROM `voxdatalake.PlexOps.etl_dispatch_log`
WHERE dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 9 DAY) GROUP BY 1,2,3 ORDER BY 1,2,3;
-- watchdog failures per check
SELECT check_id, COUNTIF(NOT ok) bad, COUNTIF(alerted) alerted FROM `voxdatalake.PlexOps.watchdog_log`
WHERE checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 8 DAY) GROUP BY 1 ORDER BY bad DESC;
```

Scheduled-query failures are not in any table; read them with
`gcloud logging read 'resource.type="bigquery_dts_config" AND severity>=WARNING' --freshness=10d`.
