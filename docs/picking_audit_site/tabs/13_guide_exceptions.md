<!-- tab: exceptions | Exceptions | knowledge -->
# Guide: exceptions and edge cases

What the app does when a pick does not go the plain way. Each row comes from your spec or the 12-02 audit; the ones marked ✓ were seen on the deployed app on 12-03.

## When creating a pick

| Situation | What the app does |
|---|---|
| The job is Completed, Cancelled or Closed | Refuses: "closed jobs cannot be picked" ✓ |
| The job already has an open pick | Warns, still lets you create one; its containers are excluded from the new suggestion ✓ |
| No destination chosen | Not saved ✓ |
| A job set instead of a job (both apps since 12-11) | One pick for all the set's open jobs; closed jobs are left out and counted. Identical materials are one line with the needs added and the jobs listed; the blend job's lines are left out when its weighing jobs make them (CR1) |
| Several blends of one product (CR4, both apps since 12-15) | + Blend pick: one line per raw material over the chosen job sets; sets that differ are flagged and left unticked; up to 4 groups, one pick each ([Blend picks](#blend)) |
| Stock sits in a PW location | Never suggested or listed to tick: it is already picked for a blend (CR2) |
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
| A picker opens someone else's pick | Can look, cannot tick or close. Since 12-07 a red line at the top says "This is <name>'s pick now" and the tick boxes and green button are not shown ✓ |
| A creator leaves a line off while the picker has it open | Since 12-07 the picker is sent to the pick with "<part> was left off this pick by a creator", and the left-off lines are listed under the tabs |
| The picker unticks everything | The planned containers stay in Recommended, unticked, so they can be ticked back (12-07, Gary on job 4966) |
| Mark done with too little ticked | Refused with the numbers: "Not covered yet: 300 of 544 kg ticked" (12-07) |
| Nothing in stock passes the rules and the line is not approved short | "Nothing in Plex stock passes the pick rules for this material. Report a problem so the pick creator can decide." (12-07) |
| Only part of a pallet is needed | Open the pallet and tick some cartons: "take 1 of 4 ctn" ✓ |
| The picker takes less than needed | "N still needed"; Done stays grey unless the creator approved short ✓ |
| Approved short with nothing in stock | Done works with nothing ticked |
| A ticked container was moved before Done | Stays selected and counted (CR3, 12-11). At the destination it shows Delivered; elsewhere, gone or with a new quantity it shows "Still counted. Check it if this looks wrong" and Done still works. Nothing is unticked or replaced by the app. Before 12-11 such a pick could not be closed (prod job 2121) |
| The picker presses Drop off | Recorded at once; when every selected container is dropped off or delivered and the need is covered (or approved short), the material closes by itself |
| A serial that is not a container of this material, or is on another pick | Refused (fixed 12-02) |
| Container not where Plex says, wrong quantity, damaged | Report a problem; it shows in red on the board ✓. Since 12-07 the picker's own line shows it too |
| The tablet is left idle 5 minutes | Back to Who's picking |

## Pressed twice, slow or failed

| Situation | What the app does |
|---|---|
| Reopen a finished line, or leave a line off | Needs a second tap within 4 seconds ("Tap again to reopen"), so a tap that lands where the Done button was does not reopen it (12-07) |
| A tap on a pallet row | Opens the pallet's containers. Only the pallet's own box ticks the whole pallet (12-07) |
| A button is pressed twice, or a form is sent again | Saved once. The second press shows "Already saved: that button was pressed twice, so it was saved once." (12-07) |
| Two tablets mark the same line done at the same moment | One is saved; the other gets "Already marked done." (12-07) |
| Nothing answers for 25 seconds | The buttons come back, and a message says to check whether it was saved before trying again (12-07) |
| The tablet loses its connection | A red bar at once. Buttons say "not sent, press it again" instead of leaving the page. A tick that did not save is sent again by itself when the connection is back (12-07) |
| Plex is slow or down | After about 20 seconds the page says "Plex is not answering ... Nothing was lost", instead of waiting two minutes (12-07) |
| A tick cannot be saved (sign-in expired, app error) | A red message with a reload link. The tick is not shown as saved (12-07) |
| A page or pick does not exist, or a form was open too long | A page that says so, with Go back and Pick board buttons (12-07) |

## After a pick

| Situation | What the app does |
|---|---|
| One pick of a grouped blend is cancelled | The whole group is cancelled (CR4) |
| A Blend schedule change does not show in Plex | Counted as failed, with Plex's answer; Retry failed sends it again. Only a read-back from Plex counts as changed (CR5) |
| A pick is cancelled | Its containers are free for other picks at once ✓. Nothing on it can be ticked or marked done any more, and the tablet no longer shows it (fixed 12-03). Recently picked keeps its lines marked "pick cancelled" (12-07) |
| Undo cancel, or put a line back on | Allowed only if no other open pick took its containers since; otherwise refused, naming that pick ✓ |
| Where is the material now? | "Where are they now in Plex?" shows each container's live location ✓ |
| Which job was material at a line for? | Recently picked, searchable by job, lot, LP or serial, for 5 business days ✓ |
| A mistake in the history | Nothing is deleted; every change is kept with who made it |

## Decided on 12-03

No lot, two-lot pallets, the order between partials and the "usual pallet" were open until your answers; they are now the rules on [Rules](#rules) and in [Your decisions](#questions). Still without a rule: **jobs past their due date** can be picked.
