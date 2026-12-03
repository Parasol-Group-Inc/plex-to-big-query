<!-- tab: flagged | Flagged items | meeting -->
# Flagged items

Nothing here blocks the Diego run on Plex TEST. Four steps stand between today and the Bottling pilot (week of Dec 21), and seven small things were seen but not fixed.

## Steps to the pilot

- [x] Merge the 12 fixes (PR #180) and deploy to Plex TEST (done 12-03)
- [ ] Company-wide sign-in grant and a shared warehouse Google account for the tablet (admin)
- [ ] Add Diego, Allan, Margie and Isabelle as creators on the Admin page
- [ ] Your seven decisions ([Your decisions](#questions))
- [ ] AT1-AT9 with Diego on the deployed app
- [ ] Redeploy on Plex production for the Bottling pilot

## Seen on 12-03, not fixed

| Item | Effect | Size |
|---|---|---|
| Picker view's first read took 4.2 s | Over the 3 s target once; later reads 1.5-1.8 s | Watch on Cloud Run with Diego |
| The board's "…" menu is cut off by the table | Only Reassign and Priority show; the rest is on the pick page | Small fix |
| An unticked line on Create pick still says "Covered · N over" | Looks included when it is not | Small fix |
| Leave off and picker Hide / Show save without a message | No confirmation | Small fix |
| Tablet actions are recorded under the signed-in Google account | On the shared tablet account every tablet action shows that account; the picker's name is beside it | By design; confirm it is enough |
| CLAUDE TEST 1 stays on Recently picked until 12-10 | Test rows visible to the team | Events are never deleted |
| A job with no BOM shows nothing to pick without saying why | Confusing, not wrong | Small fix |

## Not tested yet

- **A container moved on the handheld, then Refresh:** containers cannot be moved in TEST from here; the automated test passes. Diego's run covers it.
- **Expired stock:** no OK container in TEST is past its date (30,371 checked); tested with made-up data.
- **The shared tablet account:** sign-in tested with Emilio's account only.
- **Two tablets or two creators at once, phones, real tablet hardware, screen readers.**
