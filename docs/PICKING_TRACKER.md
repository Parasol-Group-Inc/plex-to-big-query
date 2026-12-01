# Picking tracker (2026-12-01)

Managers make a pick for a job, give it to a picker, and see how it is going. Pickers follow it on a shared
tablet and **move the containers in Plex on the handheld**, then mark each material done. The app **never moves
anything**. It replaces the picking & staging app ([PICKING_STAGING_APP.md](PICKING_STAGING_APP.md)) on the same Cloud
Run service, `picking-app`.

Code: `deploy/picking_tracker/` (`app.py` screens and actions, `tracker.py` rules and pick state, `store.py`
events). Tests: `tests/test_picking_tracker.py`. Branch `dev-picking-tracker`, folder `ptbq-picking-tracker`.

## Where it came from

- **Jennilyn's wireframe**, claude.ai canvas "Vox Picking App Wireframe" (5 screens, fake data), after an hour
  with Diego on 12-01 about how they pick.
- **The 12-01 meeting**, second half (`meetings-reference/dec-1/picking/`, from 37:37; the first half is PCS
  software, unrelated). What was said:
  - The creators are Diego and Allan; the wireframe also names Margie and Isabelle. They type the job number.
    They do not want the long job list, and they do not want any link to their scheduling tools.
  - The creator names the pick, picks the area and destination, and assigns it to a person from a list built on
    a **Plex position**. The wireframe adds priority, needed-by and a note.
  - For each material, say if there is not enough. Rules: exclude a list of locations (Jennilyn will send it);
    status **OK or Released**; **not past use-by**. Containers already on a pick are deducted.
  - **Partials:** they do pick partial jobs sometimes. A short material is flagged, and they can leave it off.
  - **Pickers** tap their name on the tablet and see their list. Pallets are **collapsed**, and can be opened
    when needed (listing every container of every pallet is "way too much scrolling"). The total sums at the top
    as they tick.
  - **"We don't want to move it in the app. This is just to make lists."** Pickers go back and forth between
    the tablet and Plex, the way they did with Data Ninja. Moving in Plex stamps the name and time. The job
    number cannot go on the container note (API: 12-01, `PlexOps` work log). So the app keeps **what was picked
    for which job**:
    - a list of the last 5 business days, by area and line, so a line operator can see what was brought for
      which job;
    - an easy way to audit picks (today it takes Plex traces).
  - **Reversion:** before marking done, a picker can untick containers that turned out not to exist. Fixing
    Plex itself stays in Plex.
  - Diego wants to see **who has no picks** ("Eric has no picks yet"). He has 10 pickers, doing 30 to 50 jobs a
    day.
  - No people are created in the app. The list comes from Plex.
  - Speed: the old app was slow because it pulled every job set and every ingredient. Here one job is looked up
    at a time.

## The screens (wireframe → app)

| Wireframe | Path | What it does |
|---|---|---|
| 1 · Pick board (creators) | `/` | Counts: open, unassigned, in progress, done today. A chip per picker with their open picks; pickers with none are in orange. Filters: area, picker, status, search. Change the picker right in the row. `···` opens the pick |
| 2 · Create pick | `/new?job=897` | Job looked up live: part, quantity, status, operations. Name = part / destination / job. Area, destination (lines, staging, PW/PS bins, CSR racks), picker (pickers first, then everyone in Plex), priority, needed-by, note. **Materials:** need = job quantity × BOM (editable), eligible on hand, what is not eligible and why, the suggested pick ("1 partial (148) + 3 pallets + 8 containers off a pallet · 4 locations"), Covered / Short, and per material "Pick it / Pick partial / Leave off" |
| (row actions) | `/picks/<id>` | Reassign, priority, destination, needed-by, note, cancel or undo cancel, reopen a material, leave one off or put it back, every container picked, "Where are they now in Plex?" (live), and the full history |
| 3 · Who's picking? | `/tablet` | Pickers' names with their open picks; "Other" (anyone in Plex, typed); unassigned picks by area with "Take this pick" |
| 4 · Picker view | `/tablet/<employee id>` | My picks; the pick's destination, priority, needed-by, note; one tab per material. The planned pallets and containers, read live, are ticked: a pallet is collapsed and opens to its containers. The total sums against the need ("Covered · 172 over goes to the line"). "Show other options" lists the next 40 in pick order. **Every tick is saved** at once, so the board sees it. Buttons: Report a problem, Short: mark what I have, "Moved in Plex · mark bottle done" |
| 5 · Recently picked | `/recent` | Each material done or short in the last 5 business days (1-20): when, line, job, material, lot, quantity, pallets and containers (serials on click), picker. Filters: area, line; search by job, lot, LP or serial |

Every screen checks every 8 s whether anything changed: another desk, the tablet, a second tablet.
- Lists (board, tablet home, recent) reload themselves, unless someone is typing.
- Screens where someone is working (new pick, pick detail, picker view) show "Updated on another screen · tap
  to refresh" instead.

## Where the data comes from: Plex's REST API, live (probed 12-01)

All reads are GETs on `connect.plex.com` with the company key (gcp.odbc.vox). There is no Plex web login, no
SQL screen, and no ODBC copy, so nothing is 4 hours old.

| Data | Call | Production, 12-01 |
|---|---|---|
| Jobs | `/scheduling/v1/jobs` (all; the job-number filter is ignored) | 5,745 jobs in 1.0 to 1.5 s; cached 60 s, read again when a job number is not found |
| Operations (work center) | `/scheduling/v1/jobs/{id}/operations` | 0.1 to 0.3 s. Most open jobs sit on a `SCHED - Bottling` / `SCHED - Pre-weigh` placeholder (11 of 80) or none (42 of 80); then the area is preset and the creator picks the line |
| BOM | `/engineering/v1/boms?partId=` | 0.1 s; the part's active BOM lines (component, quantity per, unit, fixed) |
| Part names | `/mdm/v1/parts/{id}` | 0.3 s, cached 1 h |
| Pickers | `/mdm/v1/employees` (`position`) | 161 active. The position is "Technician I, Warehouse" (10), "Technician II, Warehouse" (1) and "Lead, Warehouse" (1). There is no "Warehouse Technician"; `PICK_PICKER_POSITIONS` = `^(Technician\|Lead)\b.*\bWarehouse\b` gives the 12 |
| Locations | `/inventory/v1/inventory-definitions/locations` | 6,119 in 1.7 s, cached 1 h; `locationType` Workcenter marks the 62 lines |
| Containers | `/inventory/v1/inventory-tracking/containers?partId=` | 1.5 s for one part. Fields: status, location, quantity, lot, `masterUnitNo` = the pallet (LP) |
| Lots | `/inventory/v1/inventory-tracking/lots?partId=` | 0.2 s; use-by / best-by |

Measured through the app (Plex TEST, laptop):
- **A new pick:** 5 to 7 s for the first job after a start, 2.3 to 4 s after that (3 materials read in
  parallel).
- **Picker view:** 1.1 to 1.7 s per material (one live read).
- **Board, tablet, recent:** well under 0.1 s (memory only).

The jobs, employees and locations lists are loaded when the app starts (`/warm`).

**Need** = job quantity × BOM quantity per (or the BOM quantity if it is fixed). It is the part's BOM, not a
per-job override; job-level BOM changes are not in the API. The BOM unit (`kgs`, `eaches`) is shown as is.
Nothing converts it to the container's unit; in every case checked the two matched.

## The rules (`tracker.py`)

A container is **suggested** only if it passes all of these. Anything that fails is counted under "not
eligible", with the reason:

1. Status **OK or Released** (`PICK_STATUSES`). Hold, Lot Hold, Quarantine, Defective and **Allocated** are
   excluded (see open questions).
2. **Not past use-by:** the lot's use-by, else its best-by, against today in Mountain time.
3. **Not at a line:** any location of type Workcenter.
4. **Not in an excluded location** (`PICK_EXCLUDE_LOCATIONS`, `*` wildcards). Default until Jennilyn's list:
   - from the wireframe: `205-*`, `R and D`, `z**DO NOT USE**`, `Pre-Weigh Waste`;
   - `R5-*`: all retains racks (the wireframe named R5-3; R5-2 also holds OK stock);
   - shipping: `Ship`, `PreShip`, `Shipping Dock`, `Kaya Ship`;
   - sample rooms: `Inspection Samples Room`, `Component Sample Room`.

   The additions come from where OK/Released stock sat in production on 12-01: racks 35,467, R5-3 5,204, Ship
   1,908, DO NOT USE 1,151, Quality Released Staging 992, R and D 824, PreShip 682, Receiving Dock 653,
   Inspection Samples Room 337 ...
5. **Not on another open pick:** a container planned or ticked on an open material of an open pick is not
   suggested again. Done materials free nothing (those containers were moved). A cancelled pick frees its
   containers.

**Order** (`units`, `suggest`):
- First-expiring lot first (FEFO). A lot is finished before the next is started.
- Within a lot: loose **partials** first, then **pallets**, then loose full containers. A partial is a container
  under the part's most common container quantity.
- A pallet is taken **whole** while what is still needed is at least the pallet. Otherwise containers come off
  it, smallest first, until covered.
- The last container may go over. The rest goes to the line, as today.

**Short:** if the eligible stock does not cover the need:
- the material is flagged "Short N", with what is not eligible and why;
- the creator picks "Pick partial" (pick what there is) or "Leave off";
- the picker can mark a material "Short" with a reason;
- a done pick with a short material shows "Short · review" on the board.

## What a pick records (`PlexOps.pick_events`)

**Append-only.** Every change is one row (Terraform `google_bigquery_table.pick_events`, partitioned by day,
clustered by pick):

| Column | |
|---|---|
| `event_id`, `event_at` | unique id, UTC time |
| `env` | Plex environment the app read (`prod` / `test`); the app loads only its own |
| `pick_id` | 12 hex characters |
| `kind` | `create`, `assign`, `edit`, `select`, `item_done`, `item_short`, `item_reopen`, `item_leave_off`, `problem`, `cancel`, `reopen` |
| `actor` | Google account that clicked (IAP). On the shared tablet, the account the tablet is signed in with |
| `picker` | the picker named on the tablet, for tablet actions |
| `item` | material line (0-based) |
| `data` | the change, as JSON. `create` holds the whole pick, with each material's plan (suggested serials). `item_done` / `item_short` hold each container (serial, quantity, lot, location, pallet, expiry), total quantity, lots, pallets and destination |
| `revision` | Cloud Run revision |

**`PlexOps.picks_done`** (view) gives one row per material marked done or short (last event wins; reopened ones
drop out). It has the pick, job, destination, area, picker, quantities, lots, pallets, container count and the
full detail. It is the table for a Data Studio report or for an audit: "what was picked for job 897".

### Speed, and BigQuery vs Firestore

Emilio (12-01): BigQuery first, and Firestore is a must if speed is bad. Measured on 12-01, from a laptop,
against a scratch table in PlexOps (dropped afterwards):
- a streamed insert: **130 ms** median, 350 ms worst, 121 ms best over 12 writes;
- readable by a query at once;
- a query of the whole table: 0.9 to 1.5 s.

How the app uses it (`store.py`):
- **One Cloud Run instance** (`--max-instances=1`) holds every pick in memory, so pages never wait on BigQuery.
- The events are read once at start, about 1 s.
- Each click writes one row **before** changing memory: about 0.15 s. If the write fails, nothing changes and
  the screen says "Not saved".
- `/health` shows the write times since the instance started (`write_ms_median`, `write_ms_max`, `load_ms`).

Move to **Firestore** when any of these is true:
- writes go over about 1 s;
- the app needs more than one instance (memory would then differ between them);
- picks must sync within a second instead of 8 s.

Volume: 10 pickers × 30-50 jobs a day × about 10 events a pick is 3,000 to 5,000 rows a day. That is
nothing for BigQuery, and the in-memory fold stays in milliseconds for years. If it ever does not, load only
open picks plus the last 30 days.

### "Full sync" with Plex

What exists today:
- **Between screens:** every screen sees every change within 8 s.
- **With Plex, on demand:** "Where are they now in Plex?" on a pick reads each ticked or picked container live.
  It says where the container is, and whether it is at the destination or no longer in stock (used).

Not built: marking materials done **automatically** when Plex shows the containers at the destination.
- Plex has no move event to subscribe to. The app would poll each open pick's parts: about 1.5 s per part,
  and 30-50 picks a day of 3 materials.
- Pickers sometimes move to a nearby bin rather than the named line.

The live check gives Diego the same view without guessing. Automatic marking is the next step if the team
asks for it.

## Who is who

- **Desks** (creators): the Google account from IAP. It is recorded as `actor`, and shown as "made by" and in
  the history.
- **Tablet:** no login in the app, as the wireframe asks. The tablet's browser must still pass IAP once, signed
  in with a Google account that has access; that account is recorded as `actor` on its events. The **picker** is
  whoever tapped their name, recorded as `picker`.
- Anyone with IAP access can create, assign and cancel picks. There are no roles; ask if creators should be
  limited (`PICK_CREATORS` is not built).
- Moves in Plex are stamped with the picker's own Plex login on the handheld. That is the point of moving in
  Plex.

## Running it

Locally, reading Plex TEST, with events in `etl-manual/pick_events_test.jsonl` (`.env` gives the API key):

```
pip install -r deploy/picking_tracker/requirements.txt
PLEX_ENV=test python deploy/picking_tracker/app.py
```

Then open http://127.0.0.1:8086. Tests: `python -m pytest tests/test_picking_tracker.py`.

Settings: `PLEX_ENV` (test | prod), `PICK_STORE` (bigquery | file), `PICK_EVENTS_FILE`, `PICK_EVENTS_TABLE`,
`PICK_STATUSES`, `PICK_EXCLUDE_LOCATIONS`, `PICK_PICKER_POSITIONS`, `PICK_AREAS`, `PICK_RECENT_DAYS` (5),
`PICK_MORE_UNITS` (40), `PICK_WORKERS` (12), `PICK_IAP_REQUIRED`, `PICK_WARM_ON_START`, `PICKING_SECRET`
(Flask key; secret `picking-app-secret` when it exists).

## Deploying

1. Terraform creates `PlexOps.pick_events` and `PlexOps.picks_done`: `./scripts/deploy.sh` from the primary
   folder after the merge.
2. Then `PLEX_ENV_FOR_APP=prod ./deploy/picking_tracker/deploy.sh` from the primary folder, as claude-operator
   (`CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT`):
   - it builds `picking-tracker:<sha>` (`deploy/picking_tracker/cloudbuild.yaml`; slim Python, no browser);
   - it deploys it to the **`picking-app`** service: same URL, same IAP access;
   - 1 vCPU, 512 MiB, one instance, scale to zero, startup CPU boost;
   - the Plex API key comes from Secret Manager.

   The script refuses until the table exists.

**Production is safe to read:** the app only GETs from Plex. It writes to BigQuery only.

**Rollback to the move app:** `gcloud run services update-traffic picking-app --region=us-central1
--to-revisions=picking-app-00005-jc7=100`. That revision is the move app, image `picking-app:0341cce`, Plex TEST.

**Access:**
- IAP gives access to Emilio and Jennilyn (`jennilyn.tockstein@`).
- Diego, Allan, the other creators and the tablet's Google account need `roles/iap.httpsResourceAccessor`.
  claude-operator cannot grant it. `deploy.sh --access user:x@` prints the command for an admin.

## Open questions (OPEN_ITEMS D46)

For Jennilyn and Diego:
1. **The location list.** Replace the defaults above. Containers in `Bottling Return`, `Pre-Weigh Returns`,
   `Quality Released Staging`, `Receiving Dock`, `* Complete` and the line-side bins (PW, PS, CSR) are
   suggested today.
2. **Allocated containers.** The floor stages through Plex job allocations (picking audit 11-23: 71% of moves
   into PW bins). "OK or Released only" hides containers allocated to this very job. Should they show first,
   like the move app did?
3. **Areas.** The wireframe has Bottling, Blending, Labeling and Label cage. Encapsulation was added because
   production has 10 Encapsulation lines. Keep it?
4. **The tablet's Google account.** Which account signs the tablet in to IAP?
5. **Creators.** Should only Diego, Allan, Margie and Isabelle create picks?
6. **Automatic done** from Plex moves ("Full sync" above): wanted?

## Compared with the move app

| | Move app (11-20 → 12-01) | Tracker (12-01) |
|---|---|---|
| Moves | through Plex's Move Container screen request, as gcp.odbc.vox | none; pickers move in Plex as themselves |
| Starting point | every job set due in N days | one job number |
| Plex sources | SQL screen (reporting copy, ~4 h old) + REST API + a Playwright web login | REST API only, live |
| Image | Playwright, ~2 GB, 2 GiB memory | slim Python, 307 MB, 512 MiB memory |
| Record | `PlexOps.picking_move_log` (moves) | `PlexOps.pick_events` (picks), `PlexOps.picks_done` |

The move app's code stays in `deploy/picking_app/` (`plex_api.py` is shared). Its docs and audit remain the
record of what was learned about moving containers.
