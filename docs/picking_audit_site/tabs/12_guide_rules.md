<!-- tab: rules | Rules | knowledge -->
# Guide: the rules

A container is suggested only if it passes all eight checks; the app then picks among them in a fixed order. The defaults are Jennilyn's list from her requirements doc, and every list below can be changed on the Admin page without a deploy (each change is kept, with who made it). Code: `deploy/picking_tracker/tracker.py` (`DEFAULT_RULES`, `classify`, `suggest`).

## Which containers can be picked

| # | Check | Out when | Reason shown |
|---|---|---|---|
| 1 | Status | Not OK or Released (Hold, Lot Hold, Quarantine, Allocated, Defective, Expired) | The status |
| 2 | Location type | At a line (Plex location type Workcenter) | "at a line" |
| 3 | Location group | In Retains or Quality Holding | The group |
| 4 | Named locations | R and D, Receiving, Receiving Dock, Receiving Inspection, Reefer Truck, Quarantine Labels, Inspection Samples Room, Warehouse Office, WIP - CSR, z\*\*DO NOT USE\*\*, Pre-Weigh Waste, Pre-Weigh Returns | "named location" |
| 5 | Name patterns | Starts 205 (203 and 204 stay in), or R#-# / R##-# (retains racks) | "205\*" / the pattern |
| 6 | Dates | Past best-by or use-by, whichever is first, against today in Mountain time | "expired" |
| 7 | Other picks | Already on another open pick | "on another open pick" |
| 8 | Lot lock | The line is locked to a lot, or to "expiring on or after" a date, and the container does not match | The lock |

Hidden containers are still counted: Create pick shows "+ N not eligible", and the reasons are listed per container.

## Which of them it suggests, in order

1. **One lot when it covers the need.** Take the oldest lot that covers the need on its own, after using up the partials of any older lot ("always use up the last partials of an older lot, even if that means two lots").
2. **No lot covers it:** everything in date order until covered, or all of it (short).
3. **Within a lot:** partial containers and partial pallets first, then whole pallets, then loose full containers.
4. **Pallets:** taken whole while the remaining need is at least the pallet; otherwise containers come off it, smallest first.
5. **Never split a container.** Stop as soon as the need is covered; any overage goes to the line and is shown.

Open: how to order ties between partials, "usual pallet" when no size repeats, mixed-lot pallets ([Questions](#questions)).

## By area

| Area | Plex workcenter groups | Destinations | Typical pick |
|---|---|---|---|
| Bottling | Bottling | Its lines | 3 materials (bottle, lid, product), often whole pallets |
| Blending | Blending, Pre-Weigh | Its lines + Pre-Weigh Staging | One line per ingredient, single containers |
| Labeling | Labeling | Its lines | Usually 1 material |
| Label cage | Printing | Its lines | Labels only |

Never offered as destinations: Label Approval, Label Design, Label Rework.

## What Admin can change without a deploy

| Setting | Default |
|---|---|
| Container statuses that can be picked | OK, Released |
| Location types never picked from | Workcenter |
| Location groups never picked from | Retains, Quality Holding |
| Locations never picked from | The 12 names in check 4 |
| Location name patterns | 205\*, R#-#, R##-# |
| Who counts as a picker | Plex position "Technician / Lead … Warehouse" |
| Areas and destinations | The table above |
| Approved creators, hidden pickers | Lists on the Admin page |
