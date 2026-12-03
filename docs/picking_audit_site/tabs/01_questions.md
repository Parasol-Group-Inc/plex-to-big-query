<!-- tab: questions | Your decisions | meeting -->
# Your decisions before the pilot

Seven decisions are needed before the Bottling pilot (week of Dec 21). Each one below shows real containers from Plex TEST, read on 12-03, so you can see exactly what the app does today. The app itself works: 20 of 20 checks passed on the deployed app on 12-03, after 12 bugs found on 12-02 were fixed. What is still open is on [Flagged items](#flagged); how the app works is in the guides on the right.

The first three change code; the next three are Admin-page settings or a yes/no; the last is a cost.

## 1. Which partial container goes first

- [ ] **Decide how to choose between partials of the same lot.**
  Your rules say "partials first" but not which partial when there are several, so the app takes them in location order. That can send far more than the line needs.

**Job 3240** (53173-00VOXNU-0, 544 needed of 19400-00VOXNU-0):

| Container | Lot | Location | Qty | App suggests today |
|---|---|---|---|---|
| 3C5ECG-0005 | SMD2508200 (older lot) | 108-14B-01 | 181 | ✓ partial of the older lot, used up first |
| G78EAA-0006 | SMD251212300 | 107-04C-01 | 8,978 | ✓ |
| G78EAA-0002 | SMD251212300 | 108-14B-01 | 1,620 | not suggested |

Today: 181 + 8,978 = **9,159 sent for 544**. With the smaller partial: 181 + 1,620 = **1,801**, and both are in the same location, 108-14B-01.

**Job 127** (lids 17110-01VOXNU-1, 300 needed): the app suggests 57CEDA-0039 (12, Component Sample Room) + S016517 (1,600, 107-03A-01) = **1,612**. S016514 (900, 118-09C-04, same lot 608516) would give **912**.

Proposal: within a lot, take the smallest partial that covers what is still needed; if none covers it, the largest first. Your call.

## 2. Containers with no lot

- [ ] **Decide whether label-cage parts without a lot can be suggested.**
  A container with no lot has no best-by or use-by date, so the expiry check cannot run on it. In Plex TEST almost all of them are 7-series parts in label-cage locations: 1,043 containers on 487 parts. The few others sit in "z\*\*DO NOT USE\*\*" or 205 locations, which the rules already exclude.

| Job | Material | Containers suggested | Location | Lot |
|---|---|---|---|---|
| 2093 (93036-04REGE2-0, 600) | 73036-04REGE2-0 | S054665, S054666, S054667 (215 each) | 4 - E - 1-Cage | none |
| 3960 (93173-00DRJA2-0, 500) | 73173-00DRJA2-0 | S055243, S055244 (262 each) | 9 - A - 1-Cage | none |

Options: (a) suggest them as today, with "no lot: expiry not checked" shown on the line; (b) never suggest a container without a lot. If these are labels with no shelf life, (a) is probably right.

## 3. Pallets holding two lots

- [ ] **Decide how a pallet with two lots is treated.**
  "One lot when it covers the need" cannot place a pallet that holds two lots, so today it counts toward no lot and the app can end up suggesting two lots.

| Pallet | Location | Containers | Lots |
|---|---|---|---|
| LP-083379 (job 3532, 12159-01VOXNU-1) | 104-02B-01 | 33, 825 kg | 32 × lot 303262020 + 1 × lot 303263520 (E832E6-0436, 25 kg) |
| LP-094394 (job 127, bottles 16129-01VOXNU-1) | 119-02A-04 | 10, 2,850 | W250-251218D and W250-260120D |

Proposal: treat such a pallet as loose containers, each counted with its own lot.

## 4. What a "usual" pallet is

- [ ] **Decide the usual pallet when no pallet size repeats.**
  A partial pallet is one holding less than the part's usual pallet, and partials go first. The app takes the most common pallet size as usual. When no size repeats, there is no usual size, so no pallet counts as partial.

| Part | Pallets (containers on each) | Usual today |
|---|---|---|
| 12159-01VOXNU-1 (job 3532) | 15 of 32, one each of 16, 31, 33, 35 | 32 (800 kg): works |
| 33138-00VOXNU-0 capsules (job 127) | 43 of 4, 3 of 3 | 4: works |
| 16129-01VOXNU-1 bottles (job 127) | one each of 3, 4, 10 | none: no pallet is a partial |

Options: the largest pallet seen counts as full, or a standard count per part entered on Admin.

## 5. Short lines on Create pick

- [ ] **Decide whether a short line needs an explicit choice.**
  Today a line with some stock is ticked by default and saved as "approved short by &lt;creator&gt;" without an extra click; a line with no stock is unticked and saved "Left off".

**Job 3528** (12362-01VOXNU-1): needs 5,445.714 kg; 3,331.22 kg is eligible (25 more containers are in Retains, excluded locations or Quality Holding). Saved as it opens, this pick is approved short by 2,114.494 kg in the creator's name.

Option: require the creator to press Pick partial or Leave off on every short line before saving.

## 6. Locations that pass the rules today

- [ ] **Decide whether to exclude any of these.**
  Each is one line on the Admin page, no deploy.

| Location | Seen on 12-03 |
|---|---|
| Component Sample Room | Suggested on job 127: bottle 737603-0077 (5) and lid 57CEDA-0039 (12) |
| Bottling Return | Eligible on job 1823: C93B5A-0095 (75 of 16215-01VOXNU-1) |
| Quarantine location group (94 locations) | Containers there are eligible when their status is OK |
| Supply Crib (4 locations), Subcontractor (3) | Eligible |

## 7. Keep the app awake (cost)

- [ ] **Decide whether to keep one copy of the app always running.**
  When nobody has used the app for a while, Google Cloud shuts it down to save money. The next person then waits on a blank page while it starts: 6.3 seconds measured on 12-03. After that, pages answer in about 0.03 s. Since 12-03 the pick board, Who's picking and Recently picked show the last copy that device saw, greyed out, during that wait, and switch to live by themselves; the picker view and Create pick still wait on a blank page, because an old copy there could show a container that has since been taken.

| Option | First visit after a quiet spell | Cost |
|---|---|---|
| As today | List screens: the last copy, greyed, for about 6 s. Picker view and Create pick: about 6 s blank | $0 when idle |
| Always on | No wait | About $10 a month (1 CPU, 512 MB at Cloud Run's idle price) |
| On during shift hours only (weekdays 5 AM-6 PM) | No wait in shift, about 6 s outside it | About $4 a month, plus a schedule to maintain |

For a tablet the warehouse opens many times a day, a 6-second blank screen will be read as "it's broken". Our suggestion is always on for the pilot.

## Also noted

- Job 3528's BOM consumes its own part number (Rev 00).
- Jobs past their due date can still be picked (job 127 was due 11-03 and is still offered); your requirements doc has no rule for this.
