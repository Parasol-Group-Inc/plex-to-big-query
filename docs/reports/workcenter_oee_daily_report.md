# Work Center OEE (daily, Plex)

> **Status:** 🛠 Draft, built 2026-12-14. Waiting on its first run to extract Plex's status list, then a check of the numbers with Jennilyn · **Category:** Production · **Runs:** rides the Work Orders pipeline. Prod runs probes at 1 PM, 6 PM and 11 PM plus a full run at 4 AM (`PlexOps.etl_schedule`); test runs nightly.

## What this tells you

One row per work center per day, with **OEE** (overall equipment effectiveness) and its three parts:

| Part | Question it answers | How it is measured |
|---|---|---|
| **Availability** | Of the time the line was meant to run, how much did it run? | operating hours ÷ planned production hours |
| **Performance** | While it ran, how fast did it run against its standard rate? | ideal hours ÷ operating hours. Ideal hours are each production record's quantity divided by its standard rate per hour. |
| **Quality** | How much of what it made was good? | good quantity ÷ everything recorded (good + rejected) |
| **OEE** | All three together | availability × performance × quality |

It also shows where the hours went (production, setup, downtime, idle, off, other) and which statuses were used that day.

## Where the numbers come from

All of it is Plex data we already copy, no A&O data:

- **Hours** come from the statuses operators set on each work center in Plex's Control Panel: the work center log, one row per status period.
- **Which statuses count** comes from each status's own settings in Plex: "Planned Production Time" and "Operating Time". If Plex has no status marked that way, the report falls back to "every status except Off" for planned time and "the production status" for operating time. The `flags_source` column says which rule was used.
- **Quantities** come from the production records, the same ones the daily reports use. Rejected records are scrap.
- **Standard rates** come from each part's approved work centers in Plex, in pieces per hour.

## What to keep in mind

- **It is only as good as the status entries.** A status left on "production" overnight counts as running all night. In the first test run, one labeling line showed 21.8 production hours on 12-10. Machine sensors setting the statuses (A&O writing them into Plex) would fix this. The other route is the A&O endpoint (`deploy/ao_ingest/`, not deployed yet).
- **A status period is counted on the day it started,** even if it runs past midnight.
- **Records without a standard rate** add no ideal hours. They are counted in `qty_without_rate`, so a low performance number can be checked.
- **Performance can exceed 100%** if a line beats its standard rate or the rate in Plex is too low. That is a hint to review the rate, not an error.
- **The 5/9-part Bottling rule is not applied here.** That rule is about crediting production to departments, not about how long a machine ran.
- **Draft:** the statuses Vox uses and their Plex settings are seen for the first time on the first run. Check `statuses`, `flags_source` and the hour split with Jennilyn before putting this on a scorecard tile.

## How it's built

- **Pipeline:** `reports/work_orders.yaml` → `workcenter_oee_daily_report`. Plex's status list (`Part_v_Workcenter_Status`) has been extracted since 2026-12-14.
- **SQL:** `reports/sql/workcenter_oee_daily_view.sql`
- **Shared table:** `raw_Part_v_Approved_Workcenter` (owned by the Part Routing pipeline)

## Where the data came from

Like every production report, each row ends with `data_source`, `data_as_of` and `data_label` (report group `production`; see [data_freshness.md](data_freshness.md)).
