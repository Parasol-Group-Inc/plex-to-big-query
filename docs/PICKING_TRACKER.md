# Picking tracker (2026-12-01)

Creators make a pick for a job and give it to a picker. Pickers follow it on a shared tablet and **move the
containers in Plex on the handheld**, then mark each material done. The app **never moves, allocates or changes
anything in Plex**. It replaces the picking & staging app ([PICKING_STAGING_APP.md](PICKING_STAGING_APP.md)) on the
same Cloud Run service, `picking-app`.

Code: `deploy/picking_tracker/`:
- `app.py`: screens and actions;
- `tracker.py`: rules, suggestion and pick state;
- `store.py`: events.

Tests: `tests/test_picking_tracker.py` (59; Jennilyn's acceptance tests are marked AT1-AT9, the 12-02 audit's fixes `test_audit_*`),
`tests/test_picking_app.py` (35, routes with Plex faked), `tests/test_watchdog_picking_apps.py` (3), `tests/picking_sw_test.mjs`.

**Audit 2026-12-02:** the full flow was tested against live Plex TEST data for the first time (creator pages, tablet, rules).
- 12 bugs fixed: one container on two picks, any serial accepted, an empty Plex read taken as no stock, and more.
- Six questions for Jennilyn.

Details: [PICKING_AUDIT_2026-12-02.md](PICKING_AUDIT_2026-12-02.md). For people (Jennilyn, Diego): the **Picking Tracker App Hub** page,
https://claude.ai/artifact/CXF6aCCJk1SvDgwxSPzi3Z (questions, findings, videos with a full player, flagged items,
and a knowledge base of the rules and exceptions), built from [picking_audit_site/](picking_audit_site/README.md). Branch
`dev-picking-tracker`, folder `ptbq-picking-tracker`.

**Course (for the app's owner, 2026-12-11):** https://claude.ai/artifact/BZ1UcuYP8R2bw8JNhxSqzf, built from [picking_course/](picking_course/README.md).
16 bilingual lessons (A: the app on the floor; B: architecture, code, events, deploy, operating, changing it safely), 13
screen recordings of the app on Plex TEST after CR1-CR5, narrated audio, code excerpts with current line numbers, a rule
simulator (a JS port of `tracker.suggest`), quizzes, a final exam, and a review of what the hub page covers (lesson C1).
Change its lesson in the same PR when the app changes.

## Connection fail-safes (summary, 2026-12-07)

These are simple fail-safes, not an offline mode: nothing is queued or merged later. They do three things: nothing is
saved twice, nothing looks saved when it is not, and nobody loses the screen.

| What fails | What happens |
|---|---|
| The tablet loses its network | A red bar at once: "No connection. Nothing can be saved until it is back". Forms are held, with "not sent, press it again", instead of the browser's error page (which lost the screen). Back online: the bar goes |
| A tick cannot be saved | "Not saved", re-sent every 10 s and when the network returns. The ticks also go with Mark done, which posts them. Leaving the page with an unsaved tick asks first |
| A button pressed twice, or a retry after a drop | Saved once (one-time form token; checks under the write lock) |
| A page answers nothing for 25 s | The buttons come back, with "check whether it was saved before you try again" |
| The app is asleep or starting (Cloud Run) | The list screens show their last copy, greyed and not clickable, and reload when the app answers (sw.js). Shift hours keep production running on weekdays 5:30 AM-3:30 PM |
| The app cannot be reached at all | After two 10 s checks fail: "Can't reach the app. Retrying every 10 s"; then "Back online" |
| Plex slow or down | A Plex read gives up after 20 s (`PLEX_API_TIMEOUT`, 3 tries, under a minute). The page says "Plex is not answering ... Nothing was lost". A tick save gets the same message and is retried |
| BigQuery write fails | Nothing changes in the app ("Not saved: ... try again"). The write-failure alert emails Emilio |
| The app restarts | It re-reads every event from BigQuery (state is the event log); a void / restore and a restart undo creator mistakes (`scripts/picking_admin.py`) |
| Data loss | Daily snapshot of `pick_events`, BigQuery time travel (7 days), weekly copies in and outside the project |

Checked in WebKit on 12-07: offline bar shown, tick shown "Not saved", Done held on the page, and the tick saved by
itself when the connection returned.

## Change requests CR1-CR5 (Jennilyn's "Vox Picking App · Change requests (Dec 10)", built 2026-12-11)

Production (`picking-app-prod`) has CR1-CR3 since 12-11 (build b85ce16), and CR4 and CR5 since the next deploy after
12-14 (Emilio decided 12-14 to turn both on before the team's Tuesday 12-15 test). CR5 writes to Plex PROD only for
someone with the `blend_scheduler` role on the production app's Admin page; nobody has it yet. The team's version, with the Monday / Tuesday test scripts, is on the hub page tabs
"Change requests (Dec 10)" and "Blend picks" (`docs/picking_audit_site/tabs/05_*`, `14_*`).

| CR | What | Where in code | Switch | Prod |
|---|---|---|---|---|
| CR1 | Job set lines combined per (part, unit), need summed, `jobs` + `breakdown` per line; a line whose part another job of the set makes is dropped (the blend job's lines; weighing job = revision starting "Weigh") | `tracker.set_lines`, `breakdown`, `is_weighing` | `PICK_JOBSET` (on in both) | on |
| CR2 | Location names starting PW never a source; PW = Blending destinations | rules `exclude_prefixes`, `area_destination_prefixes` (Admin) | none | on |
| CR3 | Selected containers snapshotted (`plan_snap` / `snap`) at plan and tick; coverage from the snapshot; a live read never unticks; Delivered / warning; Drop off events, auto-close | `selection_state`, `item_context`, route `.../dropoff` | none | on |
| CR4 | Grouped blend pick `/new/blend`: sets of one blend, Differs check (`compare_sets`, 10% of median), one line per raw material, up to 4 groups = picks with `group_id`; cancel cancels the group | `blend_sets`, `blend_parts`, `create_pick` | `PICK_BLEND_PICKS` (on in both since 12-14) | on |
| CR5 | Blend schedule `/schedule`: role `blend_scheduler` (Admin), preview, apply = `PUT /scheduling/v1/jobs/{id}/operations` `[{jobOperationId, workcenterId}]`, read-back verify, run log `_sched_*` events, Retry failed | `schedule_plan`, `_apply_one`, `fold_schedule` | `PICK_PLEX_WRITES` (on in both since 12-14) | on, no scheduler yet |

- **Plex API facts (TEST, 12-11):** `PATCH`/`PUT` on one operation = 405; the collection PUT with only
  `jobOperationId` + `workcenterId` returns 201 and changes only the workcenter. Plex accepts a workcenter not approved
  for the operation and returns 201 for an id it ignores: the app offers only approved workcenters
  (`raw_Part_v_Approved_Workcenter` with Part_Operation / Operation / Workcenter) and trusts only the read-back.
- **Checked live:** CR4 on TEST, 4 blends of 23049-00VOXNU-0 (sets 1054-1057, 44 jobs, 10 materials, 40 blend lines
  dropped, 11 s). CR5 on TEST, set 1054 (11 jobs) moved and moved back, 6 s each, verified in Plex. CR1/CR2 on PROD
  read-only (set 551: 6 open jobs, 6 materials; PW only under Blending destinations); `/new/blend` 404 in prod.
- **Why CR3 went to production on 12-11:** prod job 2121 (pick a353150c2e36) could not be closed after
  S036508 / S036448 / S036464 were moved to Labeling 4 before Done ("0 selected", Done disabled); the pick was cancelled.
- **CR4 / CR5 in production (12-14, Emilio: both now):** the code defaults of `PICK_BLEND_PICKS` / `PICK_PLEX_WRITES`
  are on for both apps; `=0` on a service turns one off. CR5's first write to Plex PROD happens only when someone is
  given the blend scheduler role on `picking-app-prod`'s Admin page and applies a schedule. Any approved creator can give
  that role (7 in production on 12-14), so agree with Jennilyn who gets it.

## Picks by job set (since 2026-12-07; production since 2026-12-11)

Jennilyn (12-07): the team wants Blending / Pre-Weigh picks made by job set instead of one pick per job. On 12-07 they
made 17 production picks for job set 595, one per Pre-Weigh job (2691-2707, one ingredient each).
- **Making one:** New pick has a "Job set" field next to Job number. The set's member jobs come from our copy
  (`raw_Part_v_Job_Set`, `raw_Part_v_Job_Set_Member`, refreshed every morning). Each open job's BOM is read live from
  Plex, and closed jobs are left out and counted. The pick holds one line per BOM line of every member job, and each
  line keeps its `job_no`.
- **One container, one line.** When two jobs need the same material, later lines skip what earlier lines planned
  ("on another line of this pick"). Checked on Plex TEST with set 595: 17 lines, 208 containers, 0 duplicates; the page
  reads in about 7 s.
- **Shown where it matters:**
  - every line on New pick, the pick page and the picker view shows its job;
  - lists say "Job set 595 · 17 jobs · 17 materials";
  - Recently picked shows the line's own job.
- **Stored as:**
  - the create event has `job_no` = "set 595", `set_no`, `set_jobs`, and `job_no` / `job_id` on every item;
  - `PlexOps.picks_done` still reads the pick-level `job_no`.
- **Switch:** `PICK_JOBSET` (`app.JOBSET_PICKS`) is on by default in both apps since 12-11 (CR1).
- **Since 12-11 (CR1)** identical materials are combined into one line; the "one line per BOM line" and
  "one container, one line" notes above describe the 12-07 build.
- **Open:** the default destination for Pre-Weigh jobs is still empty ("?"), for single jobs too; the team chose
  Pre-Weigh Staging by hand.

## First day of real use (2026-12-07) and the safeguards it led to

Production events on 12-07 (`PlexOps.pick_events`, env prod): 22 creates (Isabel, Diego, Alan), 151 tick saves (Gary 66,
Sebastian 75, Guadalupe 10), 8 lines done, 3 line reopens, 1 reassign, no problems reported, no cancels, no duplicates.
- **Accidental reopens.** Guadalupe's label line on pick b0b576c2c8da went done 12:01, 12:03, 12:03 and 12:15, reopened
  after each of the first three, same container each time. Reopen and Leave off now take a second tap within 4 s
  (`data-confirm` in base.html; also usable on any other button).
- **Whole-pallet toggling.** Gary's pick 5a0088673e00 flipped a 9-container pallet between 9 and 0 about 12 times in
  one minute (11:18). A tap on a pallet row now opens the pallet; the pallet's own checkbox still ticks it whole.
- **Identical names.** 17 of 22 picks were all named "Night Time Fat Burn / Blend / 595" (one per Pre-Weigh job;
  creators typed the blend's name). `what_label` puts "Job N · material" under every name on the board, the picker's
  list and Unassigned.
- **Not changed:**
  - Jobs 4966 and 170 were split into two picks, one per line (labels / bottles) for two pickers. Per-line pickers
    inside one pick would be a new feature.
  - Pre-Weigh picks of 30-52 containers (12159-01VOXNU-1, 1,214.71 kg) look right for small kg containers.

## Pressed twice, errors and loaders (since 2026-12-07)

A UI/UX audit on 12-07 (one Sonnet and one Haiku reviewer, checked against the code and reproduced on a local copy)
found that a double tap saved twice. Three taps on Create pick made three picks. Two devices marking the same line done
at once wrote two `item_done` events, because the "already done" check ran before the write lock. Production had no
such duplicates yet: the two near-pairs on 12-07 (jobs 4966 and 170) were deliberate splits.

- **One-time form token.** Every POST form gets a token on its first submit (base.html), and its buttons are disabled
  until the page answers. The server keeps the tokens for 6 hours. A token seen before is not saved again; the user sees
  "Already saved: that button was pressed twice, so it was saved once." Verified on a local copy: 4 taps at once gave
  1 pick.
- **Checks under the lock.** `store.add(..., guard=)` runs its check on the state at the moment of the write, under the
  lock, and raises `Refused` (nothing written). It is used by item done, item reopen, take, cancel and reopen.
  Verified: 3 devices at once gave 1 done.
- **Loaders.** A submit that gets no answer in 25 s turns its buttons back on, and the toast says to check whether it
  was saved before trying again.
- **Re-reading a material on New pick.** Changing a lot or the need re-reads that line. Create pick is off until the
  re-read answers. If Plex does not answer, the line says to reload.
- **Errors.**
  - 400 (expired form), 403, 404 and 500 show a page with Go back / Pick board / Picker view. They used to be bare
    server pages.
  - A save that fails says "the app could not reach its database", not the raw error. The log line that the alert
    watches is unchanged.
  - A tick save that gets a sign-in page or an error page back says so, with a reload link. It used to read as "no
    connection" while the box stayed ticked.
- **iPad home-screen icons.** `/apple-touch-icon*.png` answer 204. They were the only errors in production logs.
- **Dark mode.** Buttons use darker fills: white on the light accent was 2.4:1, now 5:1 or more.
- **Phones.** The Admin page no longer scrolls sideways.

## Waking up and loading (since 2026-12-03)

Cloud Run scales `picking-app` to zero, so the first visit after a quiet spell starts a new process: 12-03 measured
**6.3 s of blank page** before the first answer, then about 0.03 s a page. Nothing in the page can show during that
wait (the app is not running yet). After it answers:
- **Waking up:** while the background warm-up still loads Plex jobs, people and locations (`BOOT`, `warming()`), every
  page shows a toast "The app just woke up …" and checks `/api/version` (`warming`) every 3 s, then says "Ready.".
- **Loading:** every page change shows a thin progress bar; after 0.6 s a toast ("Reading live from Plex…" on Create
  pick, pick pages and the tablet; "Loading…" elsewhere); after 5 s "Still working…". `data-noload` opts a link or
  form out.
- **Connection:** when the 10 s background check fails twice, "Can't reach the app. Retrying…"; then "Back online.".

- **Last-seen screens (`sw.js`, a service worker):** each browser keeps its last copy of the three list screens (pick
  board, Who's picking, Recently picked). When the app has not answered in 1.5 s, or cannot be reached, that copy shows
  at once, greyed out, nothing clickable, under "Showing this screen as it was at 12:42 PM. The app is starting…", and
  reloads itself once `/api/version` says the warm-up is done. Never cached: picker view, Create pick, pick pages, Admin
  (an old copy there could show a container another pick has since taken), sign-in redirects, errors. A device that
  never opened a list screen still waits on the blank page. Tests: `tests/picking_sw_test.mjs` (node, run by pytest).

The blank first wait on the working screens goes away only with an instance kept running (`--min-instances=1` in `deploy.sh`, about $10 a
month at idle prices) or a working keep-warm ping (blocked by IAP, open item 3).

## The spec

1. **"Vox Picking App · Requirements v1"** (Claude Doc by Jennilyn, 2026-12-01): users, rules, data, the five
   pages, access, performance, acceptance tests. **This is the spec.** Target: Bottling pilot the week of
   Dec 21; all areas live by Jan 5.
2. **Her wireframe**, "Vox Picking App Wireframe" (claude.ai design canvas, 5 screens): layout and flow, not
   final styling.
3. **The 12-01 meeting, second half** (`meetings-reference/dec-1/picking/`, from 37:37; the first half is
   PCS software [other company]).
   - The creators are Diego and Allan, who type the job number; no link to their scheduling tools.
   - Pickers tap their name on a tablet. Pallets are collapsed, because listing every container was "way
     too much scrolling".
   - "We don't want to move it in the app. This is just to make lists."
   - A last-5-business-days list shows what went to which line for which job, since the job can't go on the
     container note.
   - Pickers can untick before marking done.
   - Diego wants to see who has no picks. He has 10 pickers doing 30 to 50 jobs a day.

## Requirements → where they are

| Requirement (v1) | Built |
|---|---|
| Read jobs, materials and live inventory from the Plex API, read only | `api` GETs only (below). Nothing writes to Plex |
| Containers live (under 1 min), re-read on open and Refresh | 60 s cache (`PICK_LIVE_TTL`); the picker's **Refresh** reads fresh |
| Workcenter groups, location groups, job set (daily cache is fine) | Our BigQuery copy (`PlexProd` / `PlexTest`): `raw_Part_v_Workcenter.Workcenter_Group`; `raw_Common_v_Location_Group` and `raw_Part_v_Job_Set` / `_Member`, **added to the part_routing ETL on 12-01** (the API has none of these). Cached 6 h |
| Pull containers per material part, never all inventory | `containers?partId=` per material |
| Flag a unit mismatch instead of suggesting | `tracker.unit_mismatch`: e.g. "the job needs kgs, the stock is in eaches". No suggestion; red on Create pick and on the tablet |
| Exclusions in a config table Jennilyn edits without a deploy | **Admin page** (`/admin`) → config events in `PlexOps.pick_events` (`pick_id` `_config`). The defaults are her list (below). Every change is kept, with who made it |
| Eligibility (status, workcenter type, Retains / Sample Room / Quarantine groups, named locations, 205*, R#-#, DO NOT USE, pre-weigh waste / returns, expired, on another open pick, lot lock) | `tracker.classify`; reason shown per container |
| Suggestion order (oldest date, partials and partial pallets first, one lot when it covers, whole pallets, containers off a pallet only for the remainder, stop when covered) | `tracker.units` / `tracker.suggest` |
| Overpick: last container whole, overage shown | Never splits a container. "Covered · 16.63 over goes to the line" |
| Shortage: suggest everything, Short N, Pick partial / Leave off | Create pick: Short badge and banner with both buttons. A kept short line is **approved short** in the creator's name |
| Store picks, lines, selections, events | Event log `PlexOps.pick_events` (one table; the six tables of the doc are folds of it). View `PlexOps.picks_done` |
| Statuses: Not started, In progress (picker changed a selection), Done; Short as a flag. Line: Not started / Done / Short | `tracker.summarize` |
| One open pick per container; released on cancel / re-suggest | `tracker.reserved_serials` |
| Page 1 Pick board | Tiles follow the area filter and click through. Area chips remembered (browser). Picker and status filters. Search: job, name, part. Sorted priority → needed by → created. New pick highlighted. ··· menu: reassign, priority, edit, view containers, cancel (confirmed in the page; frees its containers). Refresh in place, every 60 s and right after a change, **no page reload** |
| Page 2 Create pick | Enter looks up; part, **job set**, quantity, scheduled line, due. **Error on a closed job** (Completed, Cancelled, Closed). Warns on an existing open pick. Name = part / destination / job, follows the destination until edited. Area from the workcenter group; destination = the area's workcenters (+ Pre-Weigh Staging for Blending), default the scheduled line. Pickers / Unassigned / Other (adds them to the picker list). Priority. Needed by **today** (next hour). Note. Materials: include checkbox, need, eligible on hand, **lot rule: Any / Specific lot / Expiration on or after** (re-runs that line), one-line suggestion, Covered / Short |
| Page 3 Who's picking | Area chips remembered on the tablet. Name tiles A-Z with counts (blue border when they have picks). **Other** (any Plex user; joins the picker list). Unassigned panel: "Who's taking it?" → Take. Recently picked link. The picker's name is recorded on every event from Page 4 |
| Page 4 Picker view | Header, switch, left rail. Tabs per line (to do / in progress / done / short). "Pick up N", lot rule. Total with "Covered · N over" or "N still needed" and a bar (green / orange). **Approved-short banner** ("Approved by Diego M."). Pallets collapsed, expand to take part ("Pallet · take 8 of 20 ctn"). Every tick saved. Other options behind one button ("15 more pallets, 22 loose, 2 more lots"). **Mark done only when covered or approved short**, then on to the next material. **Report a problem** with reasons. **Refresh**: flags a ticked container that is gone or moved and ticks a replacement. **Back to Who's picking after 5 idle minutes** |
| Page 5 Recently picked | Area, line, last 5 or 3 business days (weekends skipped). Search job, lot, LP, serial. Columns as specified. Row: every serial with quantity, lot and the location it came from. Newest first |
| Access: approved creators create / change; everyone else views and uses the tablet | `creator_only` on create / assign / edit / cancel / leave off / admin; buttons hidden for others. The approved-creator list is on the Admin page; `PICK_BOOTSTRAP_CREATORS` (Emilio, Jennilyn) may always act so the list can be started. **Company-wide viewing needs one IAP grant by an admin** (below) |
| Build on Plex TEST, production for the pilot | Deployed with `PLEX_ENV_FOR_APP=test` |
| Tablet first: 44 px+ targets, landscape | Tablet pages at 16 px text, 44-52 px targets, designed at 1194×834 |
| Create pick < 5 s; picker view < 3 s; 60 s cache, one call when many tablets refresh | See "Speed". `cached()` lets one request read a key while the others wait for it |

Decided by her doc (12-01): Short shows on Create pick and on the Picker view, with no separate notification.
There is no Label QA exclusion list in v1.

## Where the data comes from

Live, through Plex's REST API (GETs on `connect.plex.com` with the company key gcp.odbc.vox), probed 12-01:

| Data | Call | Production, 12-01 |
|---|---|---|
| Jobs | `/scheduling/v1/jobs` (all; the job-number filter is ignored) | 5,745 in 1.0-1.5 s; cached 60 s, read again when a number is not found |
| Operations | `/scheduling/v1/jobs/{id}/operations` | 0.1-0.3 s. Most open jobs sit on `SCHED - Bottling` / `SCHED - Pre-weigh` (the area is then preset; the creator picks the line) |
| BOM | `/engineering/v1/boms?partId=` | 0.1 s. The part's BOM, not a per-job override (not in the API) |
| Part names | `/mdm/v1/parts/{id}` | 0.3 s |
| Pickers | `/mdm/v1/employees` (`position`) | 161 active. There is no "Warehouse Technician": the positions are "Technician I, Warehouse" (10), "Technician II, Warehouse" (1) and "Lead, Warehouse" (1). The rule (`picker_positions`) is a pattern |
| Locations | `/inventory/v1/inventory-definitions/locations` | 6,119 in 1.7 s, cached 1 h. `locationType` Workcenter marks the 62 lines; **no location group** |
| Containers | `/inventory/v1/inventory-tracking/containers?partId=` | 1-2 s for one part. `masterUnitNo` is the pallet (LP) |
| Lots | `/inventory/v1/inventory-tracking/lots?partId=` | 0.2-1.9 s; best-by and use-by |

From our BigQuery copy (about 4 h behind, which her doc allows for these):
- **Workcenter groups:** Bottling, Blending, Pre-Weigh, Labeling, Printing, Encapsulating, Preparation, Rework.
- **Location groups:** Plex TEST has Warehouse 4,395 locations, Quality Holding 571, Shipping 628, Label Storage
  197, Quarantine 94, Label Cage 66, Manufacturing 47, Sample Room 21, Retains 16.
- **Job sets.**

The three views were checked in TEST's SQL screen on 12-01. Until the part_routing ETL has run with them, the
location-group rule is skipped (the name rules still apply), the job set shows "—", and `/health` says
`location_groups: false`.

## The rules (defaults = her doc and her 12-03 decisions; change them on the Admin page)

Eligible only if every check passes. Otherwise the container is hidden, and counted under "not eligible" with
its reason:

1. **Status OK or Released.** Hold, Lot Hold, Quarantine and Allocated are out.
2. **Not a workcenter location** (Type = Workcenter: any line, Roll Compaction).
3. **Not in location group Retains, Sample Room or Quarantine** (R5-1 … R8-4, Component Sample Room, Sample Room,
   SR-A/B …, the 205 Quarantine locations). Sample Room and Quarantine since 12-03 (decision 6); Supply Crib,
   Subcontractor and Bottling Return stay eligible on purpose. **Quality Holding is NOT excluded since 12-07:** in Plex
   it is the 201-204 racks (567 locations) plus four named locations, and the team picks from 201-204 ("we want 201-204
   locations, just avoid 205"). Until 12-07 the group rule hid every 201-204 container although rule 5 meant to keep them.
4. **Not named** R and D, Receiving, Receiving Dock, Receiving Inspection, Reefer Truck, Customer Returns (since
   12-07; Quality Released Staging, the other Quality Holding name, is picked from on purpose), Quarantine Labels,
   Inspection Samples Room, Warehouse Office, WIP - CSR, `z**DO NOT USE**`, Pre-Weigh Waste or Pre-Weigh
   Returns (the exact Plex names; her open question).
5. **Name pattern:** not `205*` (201-204 stay eligible), not `R#-#` / `R##-#`.
6. **Not past best-by or use-by**, whichever comes first, against today in Mountain time.
7. **Not on another open pick.**
8. **Matches the line's lock**, if any: a specific lot, or expiring on or after a date.

**Order** (`suggest`), as decided by Jennilyn on 2026-12-03 (the meeting, `meetings-reference/dec-3/`):
1. **Oldest first (FIFO).** Lots in date order. A lot that cannot cover what is still needed is used up whole, so a
   small older remainder never goes to waste: "we might have two kilos of one lot and 500 of another... use up that
   two kilos first". Two lots are normal; Create pick warns "Uses N lots" at 3 or more ("it would be a problem if it was
   suggesting like four lots").
2. **In the lot that covers the rest:** the **smallest** container or pallet that covers it; if none does, the largest
   first, then look again. A pallet bigger than what is left gives up containers, chosen the same way. (Before: location
   order, which sent 9,159 for 544 on job 3240; now 1,801.)
3. **A pallet holding two lots** is one unit per lot, so its older-lot containers go first.
4. **No "usual pallet"**: pallet sizes are not standard (12-03), so no pallet is called partial.
5. A container is never split. Not enough eligible stock: everything (short).

**No lot** (decision 2): containers without a lot (in Plex TEST almost only 7-series label-cage parts) are suggested;
the line says "No lot on N: expiry not checked". **Short lines** (decision 5): Create pick asks Pick partial or Leave
off on every short line before it saves; the server refuses a pick without that choice.

Area specifics (her doc):
- **Bottling:** usually 3 lines (bottle, lid, product), often whole pallets.
- **Blending:** one line per ingredient, usually single containers, destination Pre-Weigh Staging.
- **Labeling:** usually 1 line; label-cage picks are labels only.

No special rules in v1.

## What is stored (`PlexOps.pick_events`)

**Append-only**, one row per change (Terraform; partitioned by day, clustered by pick). Columns:
- `event_id`, `event_at`, `revision`;
- `env`: the app reads only its own;
- `pick_id`;
- `kind`: `create`, `assign`, `edit`, `select`, `item_done`, `item_short`, `item_reopen`, `item_leave_off`,
  `problem`, `cancel`, `reopen`, `config`;
- `actor`: the Google account (IAP);
- `picker`: the name tapped on the tablet;
- `item`;
- `data` (JSON):
  - `create` holds the whole pick: each line's need, lock, plan (suggested serials and where they were), and
    approved short and by whom;
  - `item_done` / `item_short` hold every container (serial, quantity, lot, the location it came from, where
    it is now, pallet, expiry).

**Config** is the same table with `pick_id` `_config`:
- `list` `rule` (key = rule name, value = list or map);
- `creator` (key = email, value = name and areas);
- `picker` (key = Plex employee id, value = name and source).

The last row per key wins. `active` false removes it, and Back to default resets a rule.

**`PlexOps.picks_done`** (view) has one row per material marked done or short, with job, destination, picker,
quantities, lots, pallets and containers. It is for Data Studio and audits.

### Speed, and BigQuery vs Firestore

Emilio (12-01): BigQuery first; Firestore is a must if speed is bad. Measured 12-01 from a laptop:
- a streamed insert: **130 ms** median, 350 ms worst;
- readable at once;
- a full read: about 1 s.

The app runs as **one Cloud Run instance** that holds every pick in memory. Pages never wait on BigQuery, and a
click writes one row (about 0.15 s) **before** memory changes; if the write fails, the screen says "Not saved".
`/health` shows the write times.

Move to Firestore if writes go over about 1 s, if more than one instance is needed, or if screens must sync
within a second.

Measured through the app on Plex TEST (laptop, 12-01):

| Step | Time | Target |
|---|---|---|
| Create pick, typical job, nothing cached | 1.5-1.9 s (Pre-Weigh jobs 3528-3533) | < 5 s |
| Create pick, job 74 (its bottle has 1,922 containers and 231 lots) | 5.1 s cold; 0.02 s within the minute | |
| Picker view, one material | 1.1-1.7 s live; instant from the 60 s cache | < 3 s |
| Board, tablet home, recently picked | < 0.1 s (memory) | |

Containers and lots are read in parallel, and every material at once. The jobs, employees, locations and groups
lists load at start (`/warm`).

## Access and the tablet

- **IAP** in front of the service.
  - Today: Emilio and Jennilyn.
  - Her doc: everyone at the company can view and use the tablet pages. That takes one admin command (`deploy.sh`
    prints it):
    `gcloud iap web add-iam-policy-binding ... --member=domain:parasolgroupinc.com --role=roles/iap.httpsResourceAccessor`.
  - The shared tablet signs in once with a shared warehouse Google account in that domain (her open question).
  - claude-operator cannot grant IAP access.
- **Approved creators:** the Admin page list. Until Diego, Allan, Margie and Isabelle are added there, only
  `PICK_BOOTSTRAP_CREATORS` (Emilio, Jennilyn) can create picks.
- **Picker:** whoever tapped their name, recorded as `picker` on every tablet event. The tablet returns to
  "Who's picking?" after 5 idle minutes.
- **Plex moves** are stamped with the picker's own Plex login on the handheld.

## Running and deploying

Locally, on Plex TEST, with events in `etl-manual/pick_events_test.jsonl`. Locally `local` is a creator, and the
BigQuery copy is read with your own credentials:

```
pip install -r deploy/picking_tracker/requirements.txt
PLEX_ENV=test python deploy/picking_tracker/app.py
```

Then open http://127.0.0.1:8086. Tests: `python -m pytest tests/test_picking_tracker.py`.

Deploy, after the merge, from the primary folder:
1. `./scripts/deploy.sh` (Terraform): the `pick_events` table, the `picks_done` view, and the part_routing YAMLs
   with the 3 new extractions. The next part_routing runs fill the new raw tables (prod 4 AM; test nightly).
2. `PLEX_ENV_FOR_APP=test ./deploy/picking_tracker/deploy.sh`, as claude-operator: it builds `picking-tracker:<sha>`
   (slim Python, 307 MB) and deploys it to `picking-app`.
   - One instance, 512 MiB, scales to zero.
   - Secrets: the Plex API key.
   - Env: `PICK_BOOTSTRAP_CREATORS`.
3. Both apps: `PLEX_ENV_FOR_APP=both` (see "Two apps" below).

### Shift hours (decision 7, since 2026-12-03)

Cloud Scheduler `picking-app-shift-on` (weekdays 5:30 AM to 2:30 PM MT, every hour) sets picking-app-prod's
**service-level** minimum instances to 1 through the Cloud Run API, and `picking-app-shift-off` (3:30 PM) sets it to 0.
They run as `picking-scaler`, which can only read and update picking-app (custom role `pickingAppScaler`, granted on the picking-app
service itself; applied by an Owner, since setting a service's IAM needs run.services.setIamPolicy) and act as its runtime account. No new revision; about $4 a month. Hourly because a redeploy may reset
the setting. Check: `curl -H "Authorization: Bearer $(gcloud auth print-access-token)"
https://run.googleapis.com/v2/projects/voxdatalake/locations/us-central1/services/picking-app` → `scaling`.

### Fail-safe: logs, backups, undo (since 2026-12-03; for Emilio / Claude, not in the app)

Not in Jennilyn's requirements: our plan B if a creator action goes wrong.

| Layer | What it gives | How |
|---|---|---|
| Every change is a row | `PlexOps.pick_events` is append-only, with who (`actor`), on which tablet name (`picker`), when, and the event id | The app never updates or deletes a row; `deletion_protection` on the table |
| A log line per change | Cloud Logging: `pick event <kind>` with `pick_event.{event_id, pick_id, actor, picker, item, env}` | `store.add`; search the service logs by pick or actor |
| Email when a save fails | "Picking app could not save a change" (Monitoring, ops email) | Log metric `picking_app_write_failures` on "pick event write failed" (every write path logs it) |
| Undo a creator action | A `void` event names the events to undo; the app and `picks_done` skip them, the originals stay | `scripts/picking_admin.py` (below) |
| Point in time, the whole table | Time travel 7 days; daily snapshot `Backups.PlexOps__pick_events_daily_<YYYYMMDD>` (35 days); weekly snapshot (90 days); weekly copy in `voxdatalake-dr` (120 days) | Scheduled query `backup_pick_events_daily` (00:30 MT) and the backups of D48 |

**Undo a mistake** (writes impersonate claude-operator; without `--yes` nothing is written):
```
python scripts/picking_admin.py history --pick <id>                     # what happened, with event ids
python scripts/picking_admin.py show --pick <id> --as-of 2026-12-04T09:30
python scripts/picking_admin.py void --event <event_id> --reason "cancelled by mistake" --yes
python scripts/picking_admin.py restore --pick <id> --as-of 2026-12-04T09:30 --reason "..." --yes
python scripts/picking_admin.py restart --env prod --yes                # the app reads the table again
```
Admin settings (rules, creators, pickers: `pick_id _config`) are undone the same way. The app reads the table once at
start, so `restart` (a new revision, same image) is what makes a void take effect; it takes seconds and the list screens
show their last copy meanwhile. **The whole table back to a time** (last resort): `bq cp voxdatalake:PlexOps.pick_events@<ms-epoch>
voxdatalake:PlexOps.pick_events_restored` (or a daily snapshot), compare, swap the tables, then `restart`.
Ask before doing that: picks made after the time would be lost.

### Two apps: test and production (since 2026-12-03)

| | Test app | Production app |
|---|---|---|
| Cloud Run service | `picking-app` | `picking-app-prod` |
| Address | https://picking-app-651304971296.us-central1.run.app | https://picking-app-prod-651304971296.us-central1.run.app |
| Plex | TEST (a copy of production, refreshed daily) | PROD: the floor's real jobs and stock |
| Badge | amber "PLEX TEST", and a striped banner under the navigation bar on every screen: "THIS IS A TEST ENVIRONMENT CONNECTED TO PLEX TEST", linking to the production app | green "PLEX PROD", no banner |
| Picks and Admin settings | its own (`env = test` in `PlexOps.pick_events`) | its own (`env = prod`); started fresh on 12-04, the team adds its creators |
| Use | steer features, experiments, training | daily picking |
| Shift hours | none (scales to zero) | one instance weekdays 5:30 AM - 3:30 PM MT |

**Both always on the same build.** `PLEX_ENV_FOR_APP=both ./deploy/picking_tracker/deploy.sh` builds once and deploys
both; that is the normal deploy. `=test` deploys only the test app, for an experiment the team tries before production;
the watchdog's `picking_apps` check mails when the two run different builds for more than 2 days. There is no switch
inside an app: an app's Plex and its picks never mix with the other's. Rules live in the code (both apps) and on each
app's Admin page (per app).

New production app, once: deploy (`=both` or `=prod`), then an admin (Emilio) grants company access and the IAP
invoker, printed by the script (`gcloud iap web add-iam-policy-binding ... --service=picking-app-prod ...
--member=domain:parasolgroupinc.com`), and applies Terraform with `./scripts/deploy.sh` (the shift-hours scaler's
permission is set on `picking-app-prod`). Check: green badge, `/health` `"env": "prod"`, a real job looks up, empty board.

### Where the code lives

The app stays in this repository, on branch `dev-picking-tracker` (folder `ptbq-picking-tracker`), merged to main like the
other projects. It does not need the ODBC driver or the ETL jobs, but it shares: the Plex REST client
(`deploy/picking_app/plex_api.py`), our BigQuery copy of Plex reference data (filled by the ETL's part_routing pipeline:
location groups, job sets, workcenters), Terraform (`pick_events`, `picks_done`, schedulers, alerts, backups), the
backups and the DR copy, and the watchdog. A separate repository would have to copy or re-create each of those. If it
is ever split out, move `deploy/picking_tracker/`, `tests/test_picking_tracker.py`, `tests/picking_sw_test.mjs`,
`scripts/picking_*.py`, `docs/PICKING_*` and `docs/picking_audit_site/`, vendor `plex_api.py`, and keep reading the
BigQuery copy (the app only reads it).

## Open (OPEN_ITEMS D46)

Her doc's open questions:
1. **Container note in Plex via a Cloud Run job acting as a user (v2)?** Plex's API has no container note
   (tested 12-01). It would be the Inventory screen, through a browser login. Recently picked may be enough.
2. **Exact Plex names** for DO NOT USE and pre-weigh: `z**DO NOT USE**`, `Pre-Weigh Waste`, `Pre-Weigh Returns`.
   Answered from Plex, and in the defaults.
3. **Is PW Staging a workcenter in Plex?** No: "Pre-Weigh Staging" is a Storage location. It is added as an
   allowed Blending destination (`area_destinations`).
4. **Shared tablet sign-in:** a shared warehouse Google account, plus the domain-wide IAP grant above.

Ours:

5. Add the approved creators on the Admin page (Diego, Allan, Margie, Isabelle; Label QA possibly).
6. Run her acceptance tests in TEST with Diego (the code passes AT1-AT9 against a fake Plex, and the 12-02 audit ran them
   against live TEST data: see [PICKING_AUDIT_2026-12-02.md](PICKING_AUDIT_2026-12-02.md)).
7. ~~After the next part_routing run, `/health` shows `location_groups: true`~~: true since 12-02, and job sets show.
8. ~~Her decisions from the audit~~: all seven decided 2026-12-03 and built (see "The rules", "Shift hours").
9. ~~The managers' test~~: done 12-03; the production app `picking-app-prod` is added next to the test app ("Two apps").

## Compared with the move app

| | Move app (11-20 → 12-01) | Tracker (12-01) |
|---|---|---|
| Moves | through Plex's Move Container screen request, as gcp.odbc.vox | none; pickers move in Plex as themselves |
| Starting point | every job set due in N days | one job number |
| Plex sources | SQL screen (~4 h old) + REST API + a Playwright web login | REST API live + our BigQuery copy for groups and job sets |
| Image | Playwright, ~2 GB, 2 GiB memory | slim Python, 307 MB, 512 MiB |
| Record | `PlexOps.picking_move_log` | `PlexOps.pick_events`, `PlexOps.picks_done` |
