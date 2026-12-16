# Picking tracker audit (2026-12-03)

Second audit, after Jennilyn's seven decisions were built (PR #193) and on the day the team first used the app. It
checks the new rules, the whole workflow, the deployed service and what real users did. First audit:
[PICKING_AUDIT_2026-12-02.md](PICKING_AUDIT_2026-12-02.md).

## In one paragraph

The decisions work as decided: an independent re-implementation of the 12-03 rules gave the same suggestion as the app on
**84 of 84** real pick lines (40 Plex TEST jobs; 4 differ only by which of two equal containers or pallets), with **0**
eligibility disagreements and **0** suggestions from Sample Room or Quarantine locations. A test agent ran the full
workflow over HTTP: **24 of 26** checks pass, 1 partly (the Create button's disabled state is set by script, seen in
Chrome), 1 was not testable (no job without a BOM found), and it found **one real bug, now fixed**: a picker could still tick and mark done on a **cancelled** pick. The team used the app on Plex TEST today
(6 real picks by Diego, Marginoth and Alan, 66 ticks, median 0.13 s). Two data questions are new for Jennilyn: migrated
bottle and lid lots all carry the same placeholder dates, and big bottle jobs then use many lots. Added for us: a
fail-safe (log line per change, write-failure email, daily backup, admin undo) and a Plex PROD / TEST banner.

## How it was tested

| Who | What |
|---|---|
| Claude | Independent version of the 12-03 rules (`rules_1203.py`, written from the decisions, not from the app) vs `tracker.suggest` on live Plex TEST data; the deployed service, schedulers, IAM; real usage from `PlexOps.pick_events` and the request logs |
| Test agent (Haiku) | The full workflow over HTTP on a local copy against Plex TEST (Plex read only; picks to a local file): 26 checks, the new behaviours and regressions |

## The 12-03 decisions, checked

| Decision | Check | Result |
|---|---|---|
| 1 FIFO, then smallest that covers | Job 3240 / 19400-00VOXNU-0 (544): 181 + 1,620 = 1,801 · job 127 lids: S016514 900 · capsules: one 62,670 | Pass (agent and Claude) |
| 1, 3, 4 on many jobs | 84 lines, 40 jobs: same set as the independent version | 80 identical, 4 equal-size ties; 0 wrong |
| 2 No lot | Job 2093: "No lot on 3: expiry not checked" | Pass; 11 of 84 lines contain no-lot containers |
| 3 Lots warning | Job 3529: "Uses 3 lots"; 5 of 84 lines use 3+ lots | Pass (see "New questions") |
| 5 Short lines | Job 3528: line undecided, Create refused without a choice, `partial` saved approved short, `off` left off | Pass (server); the button's disabled state is set by script (seen in Chrome earlier) |
| 6 Locations | No suggestion or candidate from Sample Room / Quarantine / SR-* / 205-* | Pass: 0 in 84 lines |
| 7 Shift hours | `picking-app-shift-on` sets the service minimum to 1 | Pass after the fix (below); `scaling: {minInstanceCount: 1}` |

## Workflow checks (agent)

All pass: two picks on one job share no container; assign; tick, done, pick Done, Recently picked; another picker
refused (409 "… is Alan Jeronimo's pick"); a bogus serial refused; a container held by another open pick refused;
cancel and reopen; reopen refused while a third pick holds its containers; every creator action refused for a
non-creator (403); Leave off / put back on and Hide / Show confirm; loader and toast on every page; `/sw.js` served
with `Service-Worker-Allowed: /`. Not tested: the no-BOM page (no job without a BOM found in ~40 tries; covered by the
template).

## Found and fixed

| # | Severity | What | Now |
|---|---|---|---|
| A | High | A picker could tick and mark done on a **cancelled** pick (HTTP 200, "62,670 eaches recorded"; the pick showed Cancelled with a Done line) | Tick, Done, Reopen and Take refuse: "… was cancelled. Ask a creator to reopen it". Test fails on the old code |
| B | Medium | Opening a cancelled pick on the tablet suggested replacement containers as if it were live | Back to the picker's list: "… was cancelled. Nothing to pick for it." |
| C | Medium | Shift hours never applied: the scaler was denied on every run (a project binding with a `resource.name` condition never matches for Cloud Run) | Role granted on the picking-app service (PR #194); verified |
| D | Low | Hide said "hidden from the picker lists" while the person is still under Other | Wording |

Not changed: a reopen refusal names the other pick by name only (two picks can share a name); a Done pick's containers
can be suggested again on Plex TEST because TEST never sees them move (on production they sit at the line and are
excluded).

## Real use on Plex TEST (12-03)

| Who | What |
|---|---|
| Jennilyn | Added 6 creators on Admin (Diego, Nick, Marginoth, Isabel, Alan, Angel) |
| Diego | Pick for job 5777 (3 materials), ticks, done / short / reopen; added "Component Sample Room" to the excluded locations himself (same as decision 6) |
| Marginoth | 2 picks for job 4457 (one cancelled), done |
| Alan | 3 picks (jobs 5783, 2135, 2123), 51 ticks, 8 lines done; used a lot lock |
| Ernest | Added himself through Other |

Speed seen by users (11:15 AM - 12:25 PM MT, before shift hours worked): ticking median 0.13 s (66); Done median 0.13 s;
picker view median 0.14 s, worst 4.1 s; **Create pick page median 1.5 s, worst 12.4 s; saving a pick median 3.9 s, worst
8 s** (saving re-reads every material from Plex when the 60 s cache has expired). With the app kept awake in shift hours
the worst cases (cold starts) go away; saving stays a live re-read on purpose (stock may have moved).

Evidence of decision 5: Alan's 11:58 pick (job 5783, a minute before the new version) saved a capsule line with nothing
planned as "approved short" without any click. The new version asks first.

Notes for Jennilyn: creator names "DIego" and "Andel" (Angel) are as typed on Admin; Marginoth has no areas ticked
(areas are labels only; he can still create picks).

## New questions (data, not code)

1. **Migrated lots have placeholder dates.** Bottle and lid lots loaded at go-live carry best-by 2054-02-15 and
   manufactured 2026-10-01 (e.g. all 45 lots of 16106-01VOXNU-1, 10 of 11 of the lid 17110-01VOXNU-1). "Oldest first"
   then cannot see their age and falls back to lot-number order: right for "W150-YYMMDD" bottle lots, arbitrary for
   lid lots like 202402673454 vs 3012798-000641. Fix the dates in Plex, or order by something else (lot number, receipt)?
2. **Big jobs use many lots.** Job 5567 (300,000 bottles) uses 9 lots and job 3121 8, because each migrated lot is small
   and older lots are used up first. Correct by the rule; the "Uses N lots" warning shows. Acceptable for big bottle
   jobs, or cap the number of lots?

## Added for us: fail-safe and banner

- Fail-safe (not in her requirements): a log line per change; email when a save fails; daily snapshot of
  `pick_events` (35 days) on top of time travel, the weekly snapshot and the off-project copy; an admin-only undo
  (`scripts/picking_admin.py`, void events; dry-run on a real TEST pick). docs/PICKING_TRACKER.md "Fail-safe".
- Header: "PLEX PROD" (green) or "PLEX TEST" (amber) and "Live from Plex · Copy refreshed <time>".
- Two apps from one build: the test app `picking-app` stays on Plex TEST; a production app `picking-app-prod` (Plex
  PROD, started fresh) is added. Deploy both with `PLEX_ENV_FOR_APP=both`; the watchdog checks they run the same build.

Evidence (local, not in git): `scratchpad/picking_audit/rules_scripts/rules_1203.py`, `scratchpad/audit3/`, the agent's
event file `events_audit3.jsonl`.
