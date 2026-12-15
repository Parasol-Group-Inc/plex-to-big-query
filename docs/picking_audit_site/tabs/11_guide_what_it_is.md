<!-- tab: guide | What it is | knowledge -->
# Guide: what the picking tracker is

A list-making app for the warehouse. Creators turn a Plex job into a pick list and give it to a picker; the picker follows it on a shared tablet and **moves the containers in Plex on the handheld**. The app never moves, allocates or changes anything in Plex. In the 12-01 meeting: "We don't want to move it in the app. This is just to make lists."

Spec: your Claude Doc "Vox Picking App · Requirements v1" (12-01). Pilot: Bottling, the week of Dec 21, on Plex production. All areas live by Jan 5.

## Two apps

| | Test app | Production app |
|---|---|---|
| Plex | TEST (a copy of production, refreshed daily) | PROD: real jobs and stock |
| Badge | amber "PLEX TEST" | green "PLEX PROD" |
| Picks and Admin settings | its own | its own (started fresh) |
| For | trying features first, experiments, training | daily picking |

Both always run the same version of the app; a new feature can appear on the test app a day or two before production. Since 12-15 both apps have every change request: job sets, PW, "moved before Done", grouped blend picks and the Blend schedule ([Change requests](#changes)). The header says which Plex you are on and when our copy of Plex's reference data was last refreshed.

## Who uses it

| Role | Who | Can |
|---|---|---|
| Creator | Diego, Allan, Margie, Isabelle (added on the Admin page); you and Emilio always | Create, assign, edit, cancel picks; change rules on Admin |
| Picker | Plex employees whose position is "Technician I/II, Warehouse" or "Lead, Warehouse" (12 today), plus anyone added through Other | Take picks, tick containers, mark materials done, report problems |
| Blend scheduler | Added on the Admin page (production app: Diego since 12-15; test app: Chris Bible to start) | Open Blend schedule, which sets blend and weighing workcenters in Plex |
| Everyone else | Anyone in the company (after one sign-in grant by an admin) | View the board, use the tablet, read Recently picked |

## How a pick flows

1. **Create pick.** A creator types the job number (or a job set number, or chooses a blend with **+ Blend pick**). The app reads the job, its BOM and the live stock from Plex, works out need = job quantity × BOM, and suggests which containers to take.
2. **Pick board.** The pick appears with its area, destination line, picker, priority and progress.
3. **Who's picking.** On the tablet the picker taps their name, or takes an unassigned pick.
4. **Picker view.** One tab per material. The picker ticks the containers they take, moves them in Plex on the handheld, then marks the material done, or presses **Drop off** per container and the material closes by itself. Moving before pressing anything is fine: a moved container stays on the pick (since 12-11).
5. **Done.** When every material is done, the pick moves to Done.
6. **Recently picked.** For 5 business days it shows what went to which line for which job, by lot, pallet and serial. That is how the floor tells what material at a line is for, since the job cannot go on the container.

## The five pages

| Page | Used by | For |
|---|---|---|
| Pick board | Creators, supervisors | All open picks; who has none (Diego has 10 pickers doing 30-50 jobs a day) |
| Create pick | Creators | Job → materials → suggestion → save |
| Who's picking | Pickers (tablet) | Name tiles with pick counts; unassigned picks to take |
| Picker view | Pickers (tablet) | What to pick, where from; tick, done, short, problem |
| Recently picked | Everyone | Last 5 business days: line, job, material, lot, serials |

Plus **+ Blend pick** and **Blend schedule** (both apps since 12-15) ([Blend picks](#blend)). Plus **Admin** (creators): the approved creators, the pick rules and the picker list, all changed without a deploy.

## Words used in the app

- **Pick:** one job's materials for one destination line. Status Not started, In progress or Done.
- **Line / material:** one BOM item of the job. Not started, Done, or Short.
- **Approved short:** the creator kept a line knowing there is not enough stock; the picker sees "Approved by …".
- **Partial:** a container or pallet holding less than the usual full amount.
- **Covered · N over:** the ticked containers exceed the need; the extra goes to the line (containers are never split).
- **LP:** a pallet (Plex's master unit).
- **Job set:** a blend job plus its weighing jobs, picked together as one pick with one line per material.
- **Delivered:** a selected container Plex already shows at the pick's destination.
- **Drop off:** the picker's "this is at the line", per container or for all selected.
- **PW location:** blend staging ("PW - B10"): a destination for Blending, never a source.

## Where its data comes from

| Data | Source | How fresh |
|---|---|---|
| Jobs, operations, BOM, employees, locations, containers, lots | Plex REST API, read only | Live; cached 60 s, Refresh reads fresh |
| Workcenter groups, location groups, job sets | Our BigQuery copy of Plex | About 4 h behind (your doc allows it) |
| Picks and every change to them | `PlexOps.pick_events` (append-only; backed up weekly and off-project since 12-03) | Instant |
