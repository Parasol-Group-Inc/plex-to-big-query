# Raw Material Container Status Changes

> **Status:** 🔬 Built 2026-12-02; first prod load pending verification · **Category:** Quality · **Runs:** with the container extract in `part_on_hand_inventory`: weekdays 4 AM full + 1 PM / 6 PM / 11 PM probes, weekends 4 AM and 11 PM probes (`PlexOps.etl_schedule`), test nightly

## What this tells you

Every time a raw material container changed status in Plex since go-live (2026-10-14): which container (serial), part and lot, when, from which status to which, and the action and person behind it. Plex's container table keeps only the current status and last action, so a release date is overwritten the next time the container changes; this keeps the whole history. Jennilyn asked for it (2026-12-02) to build raw material testing turnaround (TAT) reporting.

## Where it fits

Input for the raw material testing TAT views Jennilyn is building (e.g. received or quarantined → released). Listed in [`reports-list/quality.md`](../../reports-list/quality.md).

## How it's built (high level)

Plex records a row for every change to a container: moves, splits, allocations, status changes and more, each holding the container's state after the change. The pipeline pulls those rows for Raw Materials parts since 10-14 into `raw_Part_v_Container_Change2` (about 250,000 rows on 12-02, growing about 5,000 a day). This view lines each container's rows up in time, takes the status before each change from the row before, and keeps only the rows where the status changed. It also keeps each container's first row (its starting status, e.g. Receiving or Quarantine), because a turnaround clock needs a start; filter `is_first_record = FALSE` for changes only.

- **Pipeline:** `reports/part_on_hand_inventory.yaml` → `raw_material_container_status_changes_report`
- **Raw table:** `raw_Part_v_Container_Change2` (every change, Raw Materials since 10-14)
- **SQL:** `reports/sql/raw_material_container_status_changes_view.sql`

## Flags and open questions

- **Why a view and not a filtered raw table.** Plex's change history has no "old status" column, and Plex's ODBC refuses the window function (`LAG`) that would compute it there (tested 12-02). So the raw table keeps every Raw Materials change and the old/new comparison happens in BigQuery. The view is what to point TAT reporting at.
- **Not an append-only load.** The pipeline replaces the raw table with a fresh pull of the whole filtered history whenever Plex shows a new change (about 13 pages, ~80 s). That gives the same rows as append + dedupe, and a row edited in Plex is corrected too. If the history grows past a few million rows, an incremental mode is a code change worth making then.
- **Allocated counts as a status.** Plex sets a container to Allocated when a job claims it and back to OK when the allocation ends, so many changes are OK ↔ Allocated. They are real status changes, kept as asked; filter them out in TAT views if they are noise.
- **Memory.** The full pull is held in memory before it is written; the inventory jobs need 2 GiB for it (the first run was killed at the 512 MiB default, 12-02). If the history grows several times over, that is when to page the write or add an incremental mode.
- **Times are Plex's wall clock (Mountain),** as recorded, not converted.
- **Part type is the part's current type**, both in Plex's filter and here.
- `Part_v_Container_Change` (the other change view) is empty since go-live, so it is not used.

## More detail

CHANGELOG 2026-12-02; the YAML comment on the extraction.
