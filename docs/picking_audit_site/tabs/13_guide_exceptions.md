<!-- tab: exceptions | Exceptions | knowledge -->
# Guide: exceptions and edge cases

What the app does when a pick does not go the plain way. Each row comes from your spec or the 12-02 audit; the ones marked ✓ were seen on the deployed app on 12-03.

## When creating a pick

| Situation | What the app does |
|---|---|
| The job is Completed, Cancelled or Closed | Refuses: "closed jobs cannot be picked" ✓ |
| The job already has an open pick | Warns, still lets you create one; its containers are excluded from the new suggestion ✓ |
| No destination chosen | Not saved ✓ |
| Every material left off, or the job has no BOM | Not saved: "Nothing to pick" |
| Not enough eligible stock | The line shows Short. The creator chooses **Pick partial** (kept as approved short, in their name) or **Leave off** |
| More than needed (containers are never split) | "Covered · N over goes to the line" |
| Job unit differs from stock unit (kgs vs eaches) | No suggestion; the line is flagged red |
| A lot must be used, or a minimum expiry | Lot rule on the line: Specific lot or Expiration on or after; only matching containers are suggested |
| Plex answers with no containers | Read again, never cached as "no stock" (fixed 12-02) |

## While picking

| Situation | What the app does |
|---|---|
| The pick is unassigned | Anyone takes it from Who's picking ✓ |
| A picker opens someone else's pick | Can look, cannot tick or close: "Ask a creator to reassign it" ✓ |
| Only part of a pallet is needed | Open the pallet and tick some cartons: "take 1 of 4 ctn" ✓ |
| The picker takes less than needed | "N still needed"; Done stays grey unless the creator approved short ✓ |
| Approved short with nothing in stock | Done works with nothing ticked |
| A ticked container moved or disappeared in Plex | Refresh flags it and ticks a replacement |
| A serial that is not a container of this material, or is on another pick | Refused (fixed 12-02) |
| Container not where Plex says, wrong quantity, damaged | Report a problem; it shows in red on the board ✓ |
| The tablet is left idle 5 minutes | Back to Who's picking |

## After a pick

| Situation | What the app does |
|---|---|
| A pick is cancelled | Its containers are free for other picks at once ✓ |
| Undo cancel, or put a line back on | Allowed only if no other open pick took its containers since; otherwise refused, naming that pick ✓ |
| Where is the material now? | "Where are they now in Plex?" shows each container's live location ✓ |
| Which job was material at a line for? | Recently picked, searchable by job, lot, LP or serial, for 5 business days ✓ |
| A mistake in the history | Nothing is deleted; every change is kept with who made it |

## Not decided yet

- Containers with **no lot** (almost all 7-series parts in the label cage): suggested today, expiry not checked.
- **Pallets holding two lots:** count toward no lot.
- **Ties between partials** and **"usual pallet"** when no size repeats.
- **Jobs past their due date** can still be picked.

All are on [Your decisions](#questions).
