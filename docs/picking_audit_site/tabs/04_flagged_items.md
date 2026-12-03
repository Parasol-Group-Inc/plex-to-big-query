<!-- tab: flagged | Flagged items | meeting -->
# Flagged items

Your seven decisions and the small fixes are built. What is left before production: the managers' test on Plex TEST and a few admin steps.

## Steps to the pilot

- [x] Merge the 12 fixes (PR #180) and deploy to Plex TEST (done 12-03)
- [x] Company-wide sign-in on the test app (your team signed in on 12-03)
- [x] Your seven decisions, built and checked on Plex TEST ([Your decisions](#questions))
- [x] The team tested it on Plex TEST on 12-03 (6 picks by Diego, Marginoth and Alan) and asked to go live on 12-04
- [x] Creators added on the test app's Admin page (6, by you)
- [ ] **Production app** (Plex PROD) opens next to the test app, starting fresh: add your creators on its Admin page. The test app stays on Plex TEST for trying features first; both always get the same version.
- [ ] A shared warehouse Google account for the tablet (admin)

## Seen on 12-03

| Item | Effect | Size |
|---|---|---|
| Picker view's first read took 4.2 s | Over the 3 s target once; later reads 1.5-1.8 s | Shift hours keep the app awake 5:30 AM - 3:30 PM; outside them a "waking up" message |
| The board's "…" menu is cut off by the table | Only Reassign and Priority show | Fixed: the menu opens over the table |
| An unticked line on Create pick still says "Covered · N over" | Looks included when it is not | Fixed: says "Left off" |
| Leave off and picker Hide / Show save without a message | No confirmation | Fixed: both confirm |
| Tablet actions are recorded under the signed-in Google account | On the shared tablet account every tablet action shows that account; the picker's name is beside it | By design; confirm it is enough |
| CLAUDE TEST 1 stays on Recently picked until 12-10 | Test rows visible to the team | Events are never deleted |
| A job with no BOM shows nothing to pick without saying why | Confusing, not wrong | Fixed: explains it, Create pick off |

## Not tested yet

- **A container moved on the handheld, then Refresh:** containers cannot be moved in TEST from here; the automated test passes. Diego's run covers it.
- **Expired stock:** no OK container in TEST is past its date (30,371 checked); tested with made-up data.
- **The shared tablet account:** sign-in tested with Emilio's account only.
- **Two tablets or two creators at once, phones, real tablet hardware, screen readers.**
