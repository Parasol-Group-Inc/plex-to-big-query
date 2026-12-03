# Picking tracker audit (2026-12-02)

What was tested, what broke, what was fixed and what Jennilyn needs to decide before the Bottling pilot (week of
Dec 21). Spec: Jennilyn's "Vox Picking App · Requirements v1". App: [PICKING_TRACKER.md](PICKING_TRACKER.md).

## In one paragraph

Until today only the automated tests had exercised the app, against a fake Plex. Nobody had created a pick on the
deployed app: `PlexOps.pick_events` had **0 rows**, and its traffic was page views only. Three test agents then ran
the whole flow against **live Plex TEST data**, one each on the creator pages, the picker tablet, and the rules. The
happy path works end to end: create, assign, take, tick, mark done, Done, Recently picked. Every eligibility rule
matched a by-hand check on 8,579 containers and all 6,119 locations. The speed targets hold. But the agents found
**3 high and 8 medium bugs**, mostly checks the server was missing. All of them are fixed, with one test each (29
tests now, was 20), and re-checked live. Six questions are left for Jennilyn, mostly about how to choose among
containers the written rules treat as equal.

## How it was tested

- Three agents, each running its own copy of the app on a laptop. Each read Plex TEST through the API, GET only, and
  saved picks to a local file. Nothing was written to Plex or to BigQuery.
- **Creator side:** Create pick, board, access, Admin page, form tokens. 14 jobs, including 3528-3533 (Pre-Weigh),
  74 (Bottling, 3 materials), 127 and 3141.
- **Tablet side:** Who's picking, picker view, ticking, done / short / reopen, Refresh, problem report, Recently
  picked, restart, touch sizes. Screenshots taken in Chromium at the tablet size, 1194×834.
- **Rules:** an independent re-implementation of the 8 eligibility rules and the suggestion order, compared with the
  app on 14 jobs (28 materials). Plus unit checks on 468 BOM lines, speed, and job sets.
- After the fixes, a live re-check on Plex TEST of each high bug, and the full test suite.

## Tested on the deployed app (2026-12-03)

After the fixes were deployed (revision `picking-app-00007-6kq`, image `picking-tracker:ea4c2b9`, Plex TEST), Claude used
the real app in Chrome under Emilio's own sign-in, through IAP, the way Diego will. Two picks on job 127, named
"CLAUDE TEST": one picked to Done, one cancelled. `PlexOps.pick_events` holds 22 events from it, one per action; a
refused action wrote none. Rules and pickers were put back to default. **20 of 20 checks passed.**

| Feature | Result |
|---|---|
| Look up a job | Job 74 (completed since 12-02) refused: "closed jobs cannot be picked". Job 127: 3 materials in 5.0 s (first read) |
| Create (name, destination, picker, High, note) | On the board, "given to Alan Jeronimo" |
| Same job twice (AT7) | Eligible bottles 7,217 → 6,774, lids 12,012 → 10,400 while pick 1 was open; other containers suggested |
| No destination | Not saved (browser check; the server check was tested 12-02) |
| Leave a line off at creation | Saved with 2 items |
| Priority and reassign from the board | Saved |
| Edit (destination, note) | The tablet showed the new destination |
| Leave off, put back on, history | Both in the history; 5 entries with who and when |
| Untick (AT6), other options (AT5) | 443 → 438 at once; other options collapsed |
| Mark done (AT8), Recently picked, search by serial | Done; 3 rows under Bottling 3a, job 127, Alan; serial found |
| Report a problem | Red on the board |
| Someone else's pick | Refused: "... is Carlos Leon's pick. Ask a creator to reassign it." |
| Where are they now in Plex? | "0 of 3 containers are at Bottling 4", each with its live location |
| Cancel, undo cancel | Containers freed, then held again |
| Take an unassigned pick | Opens in the picker's own list |
| Part of a pallet, short | LP-094391: 1 of 4 cartons; with it unticked, "215 eaches still needed" and Done greyed out |
| Rule changed on Admin | Excluding Component Sample Room removed its 2 containers from the next suggestion (bottle 158 → 153, lid 1,612 → 1,600); back to default worked |
| Hide / show a picker | Gone from the tablet, then back |

Small things seen, not fixed:
- The picker view's first read took 4.2 s (target 3 s); later reads 1.5-1.8 s.
- The board's "…" menu is clipped by the table: only Reassign and Priority show.
- On Create pick, an unticked line still says "Covered · N over".
- Leave off and picker Hide / Show save without a message.
- Tablet events record the signed-in Google account as `actor` and the picker in `picker`. On the shared tablet
  account, `actor` will be that account for every tablet action.
- Questions 1 and 6 showed up live: 1,612 lids suggested for 300; containers in Component Sample Room.
- CLAUDE TEST 1 stays on Recently picked until 12-10 (events are append-only).

Videos, questions, findings and a knowledge base (rules, exceptions) are on one page since 12-03:
**Picking Tracker App Hub**, https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z, built from
`docs/picking_audit_site/` (README there). It replaces the Claude Doc "Picking tracker audit · 12-02"
and the separate player page.

## Jennilyn's acceptance tests

| # | Test | Result |
|---|---|---|
| AT1 | A bottling job with 3 materials becomes an assigned pick in under 1 minute | **Pass.** Job 74: page 2.3-4.6 s, save 0.01 s |
| AT2 | No suggestion includes Hold, 205-*, R5-3, R&D, DO NOT USE, waste, expired or line-side stock | **Pass.** 0 disagreements in 8,579 containers. Caveat: 226 containers with **no lot** skip the expiry check (question 2) |
| AT3 | Oldest lot's partials before full pallets; the last partial of an older lot is used before switching lots | **Pass** on all 14 jobs. Caveats: ties between partials (question 1), pallets holding two lots (question 3) |
| AT4 | A locked lot only suggests that lot | **Pass** (lot lock and "expiring on or after" lock, job 74) |
| AT5 | Picker view shows recommended pallets collapsed; nothing else until Other options | **Pass** |
| AT6 | Unticking or partially taking a pallet updates the total instantly | **Pass** (script and screenshots) |
| AT7 | A container on one open pick never appears on another | **Failed, now fixed.** New picks were right, but Reopen, Put back on and the tablet's tick / Done could still put one container on two open picks |
| AT8 | Marking all lines done moves the pick to Done and onto Recently picked under the right line and job | **Pass** |
| AT9 | Rows leave Recently picked after 5 business days | **Pass** in the automated test (date moved forward); live picks are all from today |

AT1-AT9 still need to be run **with Diego** on the deployed app (D46 step 5). Today's run is the dress rehearsal.

## Bugs found and fixed

All fixed in `deploy/picking_tracker/` on branch `dev-picking-tracker`. Each fix has an `test_audit_*` test that
fails on the old code.

| # | Severity | What was wrong | Now |
|---|---|---|---|
| 1 | High | **One container on two open picks:** reopening a cancelled pick, putting a left-off line back on, or reopening a done line brought its containers back even when another open pick had taken them (job 74: 17 shared containers) | Refused, naming the other pick and the containers |
| 2 | High | **The tablet accepted any serial:** tick and Done took text that is not a container ("x" closed a pick as "0 kgs short"), and a container held by another open pick | Refused: only a container of that material, in Plex now or already on this line, and not held by another pick |
| 3 | High | **An empty Plex answer looked like "no stock":** a failed or slow read came back as zero containers, was cached for a minute, and two picks for job 3528 were saved with an empty plan (167 containers existed) | An empty answer is never trusted from the cache; it is read again |
| 4 | Medium | Any name tapped on the tablet could tick and close anyone's pick | Only the assigned picker (or a creator from the pick page). Unassigned picks: Take first, as before |
| 5 | Medium | An approved-short line with **nothing** in stock could not be closed: Done stayed grey, and the banner said "Pick what's listed" with nothing listed | Done works with nothing ticked; the banner says so |
| 6 | Medium | Touch targets under 44 px: checkboxes 20-24 px, container rows 36 px, Refresh and the "Other" list 40 px | Boxes 26-28 px with a 44 px hit area, rows 44-56 px; tapping anywhere on a row ticks it |
| 7 | Medium | Create pick never showed the overage ("Covered · N over goes to the line") | "Covered · 135 over" on the line, also after a change |
| 8 | Medium | The pick page lost the pallets of a new pick ("Loose (167)") until someone ticked | Grouped by pallet from the start |
| 9 | Medium | A pick could be saved with no destination ("Move everything to (no destination: ask)") | Refused: choose a destination |
| 10 | Medium | A pick with no materials (all left off, or no BOM) was saved and sat on the board | Refused: "Nothing to pick" |
| 11 | Low | Admin saves showed no confirmation | "Rule '…' saved. New suggestions use it now." |
| 12 | Low | `item=99` in the address gave a 500 error; `item=-1` showed the last line | Not found (404) |

Live re-check after the fixes, Plex TEST, job 127:
- no destination: refused;
- tick "x": refused ("Not a container of 16129-01VOXNU-1: x");
- Done "x": refused;
- `item=99`: 404;
- reopening a pick whose containers another pick took: refused;
- job 74: overage shown.

## What works (and how well)

- **Eligibility:** all 8 rules, 0 disagreements. Reasons seen live: Allocated, Lot Hold, Hold, Quarantine, Defective,
  Expired (status), Retains, Quality Holding, 205*, named location, at a line, on another open pick.
- **Units:** 372 BOM lines with stock, 0 mismatches between BOM unit and stock unit. Grams jobs convert correctly
  (3531: 142.392 kg). The unit check exists but never fires on TEST data.
- **Speed** (laptop to Plex TEST):

  | Page | Cold | Within the minute's cache | Target |
  |---|---|---|---|
  | Create pick | 1.4-4.2 s (job 3240 slowest; job 74 3.6 s, one 6.5 s outlier) | 0.01-0.02 s | < 5 s |
  | Picker view | 1.85 s | 0.01 s | < 3 s |
  | Board, tablet home, Recently picked | under 0.1 s | | |

  The "where" page takes 6 s for 3 lines.
- **Data:** location groups load (`/health` `location_groups: true`, open item 7 closed). Job sets match our copy;
  jobs with no set show "—".
- **Access:** all 9 creator-only actions refused for others; buttons hidden; tablet and Recently picked open to all.
  Form tokens refused in every bad case (missing, wrong, another session's).
- **Rules change without deploy:** an exclusion added on Admin applied to the next suggestion; Back to default works.
- **Restart:** picks, ticks, Other people and tiles all come back.

## Questions for Jennilyn (decisions, not bugs)

1. **Ties between partial containers.** The rules don't say which partial goes first within one lot. The app takes
   them in location order, which can overpick a lot. Job 3240 needs 544: the app suggests 8,978 + 181 = 9,159, where
   1,620 + 181 = 1,801 would do. Job 74 lids: 4,125 for 3,000, where 3,377 would do. Proposal: the smallest partial
   that covers what's left, otherwise the largest first.
2. **Containers with no lot.** 226 OK containers (66 parts) have no lot, so their best-by and use-by can't be checked;
   today they are suggested as normal (jobs 2093, 3960). Block them, or show "no lot: expiry not checked"?
3. **Pallets holding two lots.** A pallet mixing lots counts toward no lot, so "one lot when it covers" can end up
   using two lots (job 3532 has one, LP-083379). Treat such a pallet as loose containers per lot?
4. **"Usual pallet".** A partial pallet is "less than the part's usual pallet". When no pallet size repeats, there is
   no usual size and no pallet counts as partial. Use the largest pallet, or a standard count per part?
5. **Short lines on Create pick.** A line with some stock is ticked by default, so the pick is saved as "approved
   short by <creator>" without a click. A line with no stock is unticked and saved "Left off". Her doc implies the
   creator chooses Pick partial or Leave off on each. Require that click?
6. **Places that pass the rules but may not be wanted:**
   - the Quarantine location group (94 locations);
   - Supply Crib (4) and Subcontractor (3) locations;
   - Component Sample Room and Bottling Return (offered for job 3529).

   Exclude any of them? They can be added on the Admin page without a deploy.

Also noted:
- Job 3528's BOM consumes its own part number (Rev 00) into WeighRaw.
- Jobs past their due date (74, due 11-02) can still be picked; the doc has no rule.

## Not tested, and why

- **A container moved on the handheld, then Refresh, live.** We can't move containers in Plex TEST from here. The
  automated test passes.
- **Expired stock live.** No OK container in TEST is past its date (30,371 checked). Tested with made-up data.
- **The deployed app itself:** sign-in (IAP), the BigQuery store, Cloud Run speed. Done on 12-03 (section above),
  under Emilio's sign-in. Diego's run still covers the shared tablet account.
- **Buttons that only work in a browser on Create pick:** Pick partial, Leave off, name following the destination.
  Their server side was tested by posting the same fields.
- **Two tablets or two creators acting at once.**
- **Phones, real tablet hardware, screen readers.**

## Before the pilot (D46)

1. Merge and deploy the fixes: PR from `dev-picking-tracker`, then
   `PLEX_ENV_FOR_APP=test ./deploy/picking_tracker/deploy.sh`.
2. Admin (Emilio):
   - the company-wide IAP grant;
   - a shared warehouse Google account for the tablet;
   - add Diego, Allan, Margie and Isabelle as creators on `/admin`.
3. Jennilyn's six decisions above. The tie-break, no-lot and mixed-pallet answers change code; the rest are Admin
   settings.
4. AT1-AT9 with Diego on the deployed app, on Plex TEST.
5. Pilot: redeploy with `PLEX_ENV_FOR_APP=prod`.

Evidence (local, not in git): `/private/tmp/claude-502/-Users-parasol-plex-to-big-query/694df211-881e-48ad-89cf-b86730163352/scratchpad/picking_audit/`.
It holds the agents' scripts, event files, server logs and screenshots.
