<!-- tab: findings | Audit findings | meeting -->
# Audit findings

The app works end to end on the deployed site: 20 of 20 checks passed on 12-03, after 12 bugs found on 12-02 were fixed. Eight of your nine acceptance tests passed outright; the ninth (AT7) failed and is fixed.

## Second audit, after your decisions (12-03 afternoon)

Your seven decisions were checked two ways: an independent version of the rules agreed with the app on **84 of 84** real pick lines (40 jobs; 0 suggestions from Sample Room or Quarantine), and a test agent ran the whole workflow (24 of 26 checks pass, 1 partly, 1 not testable). It found one real bug, fixed the same afternoon: **a picker could still tick and mark done on a cancelled pick**; now refused. Your team's first use (6 picks by Diego, Marginoth and Alan, 66 ticks at a median of 0.13 s) is in the repo write-up `docs/PICKING_AUDIT_2026-12-03.md`. Two new data questions are on [Your decisions](#questions).

## On the deployed app (12-03 morning)

Revision `picking-app-00007-6kq`, Plex TEST, Emilio's own sign-in (the way Diego will use it). Two test picks on job 127, named CLAUDE TEST: one picked to Done, one cancelled. 22 actions, all recorded in `PlexOps.pick_events`. Recordings: [Videos](#videos).

| Feature | Result |
|---|---|
| Look up a job | Pass. Completed job 74 refused; job 127's 3 materials in 5.0 s (first read) |
| Create a pick | Pass. Name, destination, picker, priority, note |
| Same job twice (AT7) | Pass. Eligible bottles 7,217 → 6,774 while pick 1 was open; other containers suggested |
| No destination | Pass. Not saved |
| Leave a line off at creation | Pass. Saved with 2 items |
| Priority and reassign from the board | Pass |
| Edit a pick | Pass. The tablet showed the new destination |
| Leave off, put back on, history | Pass. 5 history entries with who and when |
| Untick a container (AT6) | Pass. 443 → 438 at once |
| Other options (AT5) | Pass. Collapsed by default |
| Mark done (AT8) | Pass. 3 rows on Recently picked under Bottling 3a, job 127 |
| Find a container by serial | Pass |
| Report a problem | Pass. Red on the board |
| Someone else's pick | Pass. Refused: "Ask a creator to reassign it" |
| Where are they now in Plex? | Pass. Each container's live location |
| Cancel, then undo | Pass |
| Take an unassigned pick | Pass |
| Part of a pallet; short | Pass. "215 still needed", Done greyed out |
| Change a rule without deploying | Pass. Next suggestion dropped the excluded room's 2 containers |
| Hide / show a picker | Pass |

## Your acceptance tests (12-02)

| # | Test | Result |
|---|---|---|
| AT1 | A bottling job with 3 materials becomes an assigned pick in under 1 minute | Pass. Page 2.3-4.6 s, save 0.01 s |
| AT2 | No suggestion includes Hold, 205-*, R5-3, R&D, DO NOT USE, waste, expired or line-side stock | Pass. 0 disagreements in 8,579 containers |
| AT3 | Oldest lot's partials before full pallets; an older lot's last partial before switching lots | Pass on 14 jobs. Ties and mixed pallets open ([decisions](#questions) 1, 3) |
| AT4 | A locked lot only suggests that lot | Pass |
| AT5 | Recommended pallets collapsed; nothing else until Other options | Pass |
| AT6 | Unticking or partly taking a pallet updates the total instantly | Pass |
| AT7 | A container on one open pick never appears on another | Failed, now fixed |
| AT8 | All lines done moves the pick to Done and onto Recently picked | Pass |
| AT9 | Rows leave Recently picked after 5 business days | Pass in the automated test |

## Bugs found and fixed (PR #180, live since 12-03)

Each fix has a test that fails on the old code (29 tests, was 20).

| Severity | What was wrong | Now |
|---|---|---|
| High | One container could sit on two open picks (reopen, put back on, reopen a line; job 74 shared 17) | Refused, naming the other pick |
| High | The tablet accepted any serial ("x" closed a pick as "0 kgs short") | Only a container of that material, not held elsewhere |
| High | A failed Plex read looked like "no stock"; two picks for job 3528 saved empty | An empty answer is always read again |
| Medium | Any name on the tablet could close anyone's pick | Only the assigned picker |
| Medium | An approved-short line with nothing in stock could not be closed | Done works with nothing ticked |
| Medium | Touch targets 20-40 px | 44 px; tapping a row ticks it |
| Medium | Create pick hid the overage | "Covered · 135 over" |
| Medium | New picks' pallets showed as "Loose" | Grouped by pallet |
| Medium | A pick could be saved with no destination | Refused |
| Medium | A pick with no materials was saved | Refused: "Nothing to pick" |
| Low | Admin saves gave no confirmation | "Rule saved. New suggestions use it now." |
| Low | A bad line number in the address crashed the page | Not found |

## Speed (laptop to Plex TEST)

| Page | First read | Within the minute | Target |
|---|---|---|---|
| Create pick | 1.4-5.0 s | 0.01 s | < 5 s |
| Picker view | 1.5-4.2 s | 0.01 s | < 3 s |
| Board, tablet home, Recently picked | < 0.1 s | | |

Rules (0 disagreements in 8,579 containers and 6,119 locations), units (372 BOM lines, 0 mismatches) and access (all 9 creator-only actions refused for others) all hold. Full write-up: `docs/PICKING_AUDIT_2026-12-02.md`.
