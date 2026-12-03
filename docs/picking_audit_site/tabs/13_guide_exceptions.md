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
| Not enough eligible stock | The line shows Short and Create pick stays off until the creator chooses **Pick partial** (kept as approved short, in their name) or **Leave off** |
| More than needed (containers are never split) | "Covered · N over goes to the line" |
| Job unit differs from stock unit (kgs vs eaches) | No suggestion; the line is flagged red |
| A lot must be used, or a minimum expiry | Lot rule on the line: Specific lot or Expiration on or after; only matching containers are suggested |
| Plex answers with no containers | Read again, never cached as "no stock" (fixed 12-02) |
| A container with no lot | Suggested; the line says "No lot on N: expiry not checked" |
| A pick line needs 3 or more lots | Suggested, with a "Uses N lots" warning |
| The app was asleep (outside shift hours) | Board, Who's picking and Recently picked show their last copy, greyed, then switch to live by themselves |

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
| A pick is cancelled | Its containers are free for other picks at once ✓. Nothing on it can be ticked or marked done any more, and the tablet no longer shows it (fixed 12-03) |
| Undo cancel, or put a line back on | Allowed only if no other open pick took its containers since; otherwise refused, naming that pick ✓ |
| Where is the material now? | "Where are they now in Plex?" shows each container's live location ✓ |
| Which job was material at a line for? | Recently picked, searchable by job, lot, LP or serial, for 5 business days ✓ |
| A mistake in the history | Nothing is deleted; every change is kept with who made it |

## Decided on 12-03

No lot, two-lot pallets, the order between partials and the "usual pallet" were open until your answers; they are now the rules on [Rules](#rules) and in [Your decisions](#questions). Still without a rule: **jobs past their due date** can be picked.
