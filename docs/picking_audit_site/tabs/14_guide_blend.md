<!-- tab: blend | Blend picks | knowledge -->
# Guide: job sets, blend picks and the blend schedule

How blends are put together in Plex, and what the app does with them since the Dec 10 change requests ([Change requests](#changes)).

## How a blend looks in Plex

| Word | Meaning | Example |
|---|---|---|
| Blend | A powder made by mixing weighed raw materials | 23049-00VOXNU-0 |
| Job set | One blend job plus one weighing job per raw material, made together | Set 1054: 11 jobs |
| Weighing job | Weighs out one raw material for the blend. Its part revision starts with **Weigh**: WeighRaw, WeighGrm or WeighMg | A WeighGrm job for 12387-01VOXNU-1 |
| Blend job | Mixes the weighed materials | The set's one job whose part is the blend |
| PW location | Where weighed material waits for its blend ("PW - A3" … "PW - B10", 9 of them) | PW - B10 |

A weighing job's material list is the raw material itself, and the blend job's list holds the same materials again. That is why a job set pick used to ask for everything twice.

## Job set pick (CR1, both apps)

Create pick → Job set → set number.

1. The app reads all the set's open jobs and their materials live from Plex. Closed jobs are left out and counted.
2. If another job in the same set makes a material, that material's line is left out. In practice these are the blend job's lines, because the weighing jobs make them.
3. Identical materials (same part and unit) become one line. Their needs are added together, and the line lists its jobs: "Jobs 901, 902 · 40 each", or "Blend job sets 800, 801 · 5 kgs each".
4. Suggestions, rules and short lines work as for one job ([Rules](#rules)). Recently picked shows every job a line covered.

## Grouped blend pick (CR4, both apps since 12-15)

For several blends of the same product picked together. Use **+ Blend pick**.

1. **Find the blend** by part number or name. Weighed parts (revision Weigh…) are not listed; they are not blends.
2. **Choose its job sets.** Open sets are listed with their jobs and due dates. The sets due within 14 days that are not on an open pick are ticked to start with. A set whose weighing jobs are all closed shows "every weighing job is closed: nothing left to pick" and stays unticked.
3. **Differs.** A set is flagged and left unticked when its raw materials are not the same as most sets', or a quantity is more than 10% away from the middle value of the others. Read the reason; tick it to include it anyway.
4. **Create pick** shows one line per raw material over all the ticked sets, built the same way as a job set pick.
5. **Groups.** Each material can go in group 1-4, and each group gets a picker. Saving makes one pick per group, named "· group k of n". The creator chooses one of the PW locations as the destination.
6. **Cancel.** Cancelling any pick of the group cancels them all. Each pick shows its sibling picks.

## Blend schedule (CR5, both apps since 12-15; writes to Plex)

The only page in the app that changes Plex. It sets the workcenter of operations; nothing else is touched.

| Step | What happens |
|---|---|
| Who | People on Admin → Blend schedulers (Jennilyn or an approved creator adds them). Everyone else gets a page saying who can grant it |
| Choose | A blend, its job sets, a **weighing workcenter** and a **blend workcenter** |
| Offered workcenters | Only those Plex approves for every selected job (approved workcenters per part and operation). Plex itself would accept any workcenter, so this check is the app's |
| Preview | Every operation that would change, from what to what. Nothing is sent yet |
| Apply | Plans again from live Plex, then sends the changes 10 at a time (4 at once), with a log of each |
| Read back | After each change the app reads the job from Plex. Only a matching read counts as changed; Plex's own "saved" is not trusted (it says so for ids it ignores) |
| Run page | Each job: changed, failed (with Plex's answer) or waiting. **Retry failed** sends only the failed ones |

On Plex TEST on 12-11, set 1054 (11 jobs) was moved to Pre-Weigh 1 / Blending 2 and back to Pre-Weigh 2 / Blending 3 through the app, 6 seconds each way, checked in Plex both times.

## Switches (for Emilio)

| Switch | Test app | Production app |
|---|---|---|
| `PICK_JOBSET` (CR1 job set picks) | on | on |
| `PICK_BLEND_PICKS` (CR4) | on | on (since 12-15) |
| `PICK_PLEX_WRITES` (CR5 writes) | on | on (since 12-15; writes only for someone with the blend scheduler role: Diego) |

CR2's PW lists are rules on the Admin page (`exclude_prefixes`, `area_destination_prefixes`), not switches. CR3 has no switch.
