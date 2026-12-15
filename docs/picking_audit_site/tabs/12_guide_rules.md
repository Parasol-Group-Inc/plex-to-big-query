<!-- tab: rules | Rules | knowledge -->
# Guide: the rules

A container is suggested only if it passes all nine checks; the app then picks among them in a fixed order. The defaults are your list from your requirements doc, and every list below can be changed on the Admin page without a deploy (each change is kept, with who made it). Code: `deploy/picking_tracker/tracker.py` (`DEFAULT_RULES`, `classify`, `suggest`).

## Which containers can be picked

| # | Check | Out when | Reason shown |
|---|---|---|---|
| 1 | Status | Not OK or Released (Hold, Lot Hold, Quarantine, Allocated, Defective, Expired) | The status |
| 2 | Location type | At a line (Plex location type Workcenter) | "at a line" |
| 3 | Location group | In Retains, Sample Room or Quarantine (the last two since your 12-03 decision). Quality Holding (the 201-204 racks and Quality Released Staging) is picked from since 12-07 | The group |
| 4 | Named locations | R and D, Receiving, Receiving Dock, Receiving Inspection, Reefer Truck, Customer Returns, Quarantine Labels, Inspection Samples Room, Warehouse Office, WIP - CSR, z\*\*DO NOT USE\*\*, Pre-Weigh Waste, Pre-Weigh Returns | "named location" |
| 5 | Name patterns | Starts 205 (201-204 stay in), or R#-# / R##-# (retains racks) | "205\*" / the pattern |
| 5b | PW locations (12-11, CR2) | Name starts with PW: "PW - B10", "PW-B9", any case, spaces ignored | "PW blend staging (already picked for a blend)" |
| 6 | Dates | Past best-by or use-by, whichever is first, against today in Mountain time | "expired" |
| 7 | Other picks | Already on another open pick | "on another open pick" |
| 8 | Lot lock | The line is locked to a lot, or to "expiring on or after" a date, and the container does not match | The lock |

Hidden containers are still counted: Create pick shows "+ N not eligible", and the reasons are listed per container.

## Which of them it suggests, in order

Your 12-03 decisions ([Your decisions](#questions)):

1. **Oldest first (FIFO).** Lots in date order. A lot that cannot cover what is still needed is used up whole, so a small older remainder never goes to waste, then the next lot.
2. **In the lot that covers the rest:** the smallest container or pallet that covers it; if none does, the largest first, then look again. A pallet bigger than what is left gives up containers, chosen the same way.
3. **A pallet holding two lots** counts per lot, older lot first. Two lots in a pick line is normal; Create pick warns "Uses N lots" at 3 or more.
4. **No "usual pallet":** pallet sizes are not standard.
5. **Never split a container.** Stop as soon as the need is covered; any overage goes to the line and is shown.

## By area

| Area | Plex workcenter groups | Destinations | Typical pick |
|---|---|---|---|
| Bottling | Bottling | Its lines | 3 materials (bottle, lid, product), often whole pallets |
| Blending | Blending, Pre-Weigh | Its lines + Pre-Weigh Staging + the 9 PW locations (12-11) | One line per ingredient, single containers; a job set gives one line per material |
| Labeling | Labeling | Its lines | Usually 1 material |
| Label cage | Printing | Its lines | Labels only |

Never offered as destinations: Label Approval, Label Design, Label Rework.

## What Admin can change without a deploy

| Setting | Default |
|---|---|
| Container statuses that can be picked | OK, Released |
| Location types never picked from | Workcenter |
| Location groups never picked from | Retains, Sample Room, Quarantine |
| Locations never picked from | The 13 names in check 4 |
| Location name patterns | 205\*, R#-#, R##-# |
| Location name prefixes never picked from | PW |
| Destination prefixes per area | Blending: PW |
| Blend schedulers | Admin page list (role for the Blend schedule) |
| Who counts as a picker | Plex position "Technician / Lead … Warehouse" |
| Areas and destinations | The table above |
| Approved creators, hidden pickers | Lists on the Admin page |
