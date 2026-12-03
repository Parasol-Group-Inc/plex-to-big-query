<!-- tab: questions | Questions | meeting -->
# Questions for Jennilyn

Six rule decisions are needed before the Bottling pilot (week of Dec 21). The app itself works: 20 of 20 checks passed on the deployed app on 12-03, after the 12 bugs found in the 12-02 audit were fixed. What is still open is on [Flagged items](#flagged); how the app works is in the guides on the right.

The first three change code; the rest are Admin-page settings or confirmations.

- [ ] **Ties between partial containers.**
  The rules don't say which partial goes first within one lot, and the app takes them in location order. That can overpick: job 3240 needs 544, and the app suggests 8,978 + 181 = 9,159 where 1,620 + 181 = 1,801 would do. Seen again live on 12-03: 1,612 lids suggested for 300. Proposal: the smallest partial that covers what's left, otherwise the largest first.
- [ ] **Containers with no lot.**
  226 OK containers (66 parts) have no lot, so their expiry can't be checked; they are suggested today (jobs 2093, 3960). Block them, or show "no lot: expiry not checked"?
- [ ] **Pallets holding two lots.**
  A mixed pallet counts toward no lot, so "one lot when it covers" can end up using two (job 3532, LP-083379). Treat it as loose containers per lot?
- [ ] **"Usual pallet" when no size repeats.**
  Then no pallet counts as partial. Use the largest pallet, or a standard count per part?
- [ ] **Short lines on Create pick.**
  A line with some stock is ticked by default and saved as "approved short by &lt;creator&gt;" without a click; a line with no stock is saved "Left off". Require an explicit Pick partial or Leave off?
- [ ] **Locations that pass the rules today:** Quarantine group (94), Supply Crib (4), Subcontractor (3), Component Sample Room, Bottling Return.
  Exclude any of them? Component Sample Room containers were suggested live on 12-03. Each is one line on the Admin page, no deploy.

## Also noted

- Job 3528's BOM consumes its own part number (Rev 00).
- Jobs past their due date (74 was due 11-02) can still be picked; her doc has no rule.
