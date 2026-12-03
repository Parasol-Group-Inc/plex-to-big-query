<!-- tab: questions | Your decisions | meeting -->
# Your decisions, and what the app does now

You answered all seven on 12-03. Each answer is built and checked against Plex TEST; the numbers below are real jobs before and after. Next: Nick and Diego test it on Plex TEST, then it goes live on production when they say so ([Flagged items](#flagged) has the steps).

| # | Question | Your answer (12-03) | What the app does now |
|---|---|---|---|
| 1 | Which partial goes first | "FIFO first, and then the partial logic." They are only suggestions. | Oldest lot first; in the lot that covers the rest, the smallest container or pallet that covers it |
| 2 | Containers with no lot | Fine to suggest; there is no expiration date to check | Suggested, with "No lot on N: expiry not checked" on the line |
| 3 | Pallets holding two lots | Fine when one lot is older or small and gets used up; a problem at four lots | A two-lot pallet counts per lot, older lot first; Create pick warns "Uses N lots" at 3 or more |
| 4 | "Usual pallet" | Pallet sizes are not standard; a partial is less than the job needs | No usual pallet. An older lot that cannot cover the job is used up first, then the next lot |
| 5 | Short lines | "I like that option." | Create pick asks Pick partial or Leave off on every short line before it saves |
| 6 | Locations | Take out the component sample rooms and the Quarantine group; keep Supply Crib, Subcontractor, Bottling Return | Location groups Sample Room (21 locations) and Quarantine (94) are excluded |
| 7 | Keep the app awake | Shift hours, 5:30 AM to 3:30 PM | One copy kept running weekdays 5:30 AM - 3:30 PM Mountain (about $4 a month); outside those hours the list screens show their last copy while it starts |

## 1 and 4. Oldest first, then the smallest that covers

| Job · material | Need | Before | Now |
|---|---|---|---|
| 3240 · 19400-00VOXNU-0 | 544 | 181 (older lot) + 8,978 = 9,159 | 181 (older lot) + 1,620 = **1,801**, both at 108-14B-01 |
| 127 · lids 17110-01VOXNU-1 | 300 | 12 (Component Sample Room) + 1,600 = 1,612 | **900** (S016514, 118-09C-04) |
| 127 · capsules 33138-00VOXNU-0 | 36,300 | 12,511 + 62,670 = 75,181 | **62,670** (one container) |
| 3240 · 16222-01VOXNU-1 | 544 | 626 | 88 of the older lot used up first, then 626 = 714 |
| 3532 · 12159-01VOXNU-1 | 3,036.804 kg | | 3,053.688 kg from 2 lots, the older lot's remainder first |

The last two show your "use up the two kilos first": a small older lot goes before the bigger, newer one, even when the newer one alone would cover the job.

## 2. No lot

Job 2093's labels (73036-04REGE2-0: S054665, S054666, S054667 in 4 - E - 1-Cage) are suggested, and the line reads "No lot on 3: expiry not checked".

## 3. Two lots on a pallet

LP-083379 (job 3532) holds 1 container of lot 303263520 and 32 of lot 303262020. The older lot's container now goes first, and the other 32 count with their own lot.

## 5. Short lines

Job 3528 (12362-01VOXNU-1) needs 5,445.71 kg and 3,331.22 kg is eligible. Create pick now opens with that line undecided and Create pick switched off, until the creator presses **Pick partial** (saved as approved short by them) or **Leave off**.

## 6. Locations

Out: Component Sample Room, Sample Room and SR-A/B shelves (location group Sample Room) and the Quarantine group. Still in: Supply Crib, Subcontractor, Bottling Return (e.g. C93B5A-0095, 75 on job 1823). Any of these can be changed on the Admin page without a deploy.

## New from the 12-03 audit (data, not code)

- [ ] **Migrated lots have placeholder dates.**
  Bottle and lid lots loaded at go-live all carry best-by 2054-02-15 and manufactured 2026-10-01 (all 45 lots of bottle 16106-01VOXNU-1; 10 of 11 of lid 17110-01VOXNU-1). "Oldest first" cannot see their real age, so it falls back to lot-number order: right for "W150-YYMMDD" bottle lots, arbitrary for lid lots like 202402673454 vs 3012798-000641. Fix the dates in Plex, or order those by lot number or by when they were received?
- [ ] **Big jobs use many lots.**
  Job 5567 (300,000 bottles) uses 9 lots and job 3121 uses 8, because each migrated lot is small and older lots are used up first. The line shows "Uses 9 lots". Fine for big bottle jobs, or cap the number of lots?

## Also noted

- Job 3528's BOM consumes its own part number (Rev 00).
- Jobs past their due date can still be picked (job 127 was due 11-03). Tell us if you want a rule for that.
