<!-- tab: changes | Change requests (Dec 10) | meeting -->
# Change requests (Dec 10): what was built, and how to test it

Your five change requests from "Vox Picking App · Change requests (Dec 10)" are built. They are split over two days of testing: **Monday 12-14 for CR1-CR3** and **Tuesday 12-15 for CR4-CR5**.

| # | You asked | Test app (Plex TEST) | Production app (Plex PROD) |
|---|---|---|---|
| CR1 | Job set picks: one line per material, not one per job | On | **On since 12-11** |
| CR2 | Never pick from the PW locations; they are where blends are staged | On | **On since 12-11** |
| CR3 | Moving containers before pressing Done must not block the pick | On | **On since 12-11** (it blocked job 2121 on 12-11) |
| CR4 | One pick for several blends of the same product | On | **On since 12-15** |
| CR5 | Set the weighing and blend workcenters of blends in one go | On, writes to Plex TEST | **On since 12-15, writes to Plex PROD**; only Diego has the role |

CR1-CR3 went to production on Friday 12-11 rather than waiting for Monday, because of what CR3 found. On 12-11 Diego's screenshots showed prod job 2121 stuck: S036508, S036448 and S036464 had already been moved to Labeling 4, so the app read them as "at a line" and dropped them from the pick. The screen then showed "0 selected" and Done was greyed out, and Isabel had to cancel the pick at 14:24. Production now has the fix. The other two (CR1, CR2) are small and were checked on real production job sets before going on.

## What each one does now

**CR1, job sets.** When a job set is picked, identical materials become one line with their needs added together, and the line says which jobs it covers (e.g. "Jobs 901, 902 · 40 each"). A blend job's own material lines are left out when the set's weighing jobs already make them: in production set 800 the blend job and its weighing job both listed 12387-01VOXNU-1 (5.35 kg), so the old pick asked for it twice. Create pick says "One line per material, need summed over the jobs. N lines of the blend job ... left out". Checked on production set 551 (6 open jobs, 6 materials).

**CR2, PW locations.** Any location whose name starts with PW ("PW - B10", "PW-B9", "pw-a3"; spaces and case ignored) is never suggested and never listed to tick. It shows under "not eligible" as "PW blend staging (already picked for a blend)". The 9 PW locations are offered as destinations for Blending picks only. The prefix list is on the Admin page.

**CR3, moved before Done.** The containers chosen for a pick are remembered with their quantity when the pick is made or a container is ticked. A container that is later moved stays selected and still counts:
- at the pick's destination it shows **Delivered**;
- anywhere else, gone from Plex or with a changed quantity, it shows a warning: "Still counted. Check it if this looks wrong; it does not stop you closing the material."

Each pallet or container has a **Drop off** button, and there is **Drop off all selected**. When every selected container is dropped off or delivered and the need is covered (or approved short), the material closes by itself. The app no longer unticks a container or ticks a replacement on its own.

**CR4, grouped blend picks** (both apps since 12-15). Use **+ Blend pick** at the top. Find a blend part, then tick its open job sets. The default is the sets not yet picked and due in the next 14 days. A set is flagged **Differs** and left unticked when its raw materials are not the same as most of the others, or when a quantity is more than 10% away from the others' middle value. You can still tick it. Create pick shows one line per raw material over all the ticked sets. Materials can be split into up to 4 groups, one pick per group, each with its own picker. Cancelling one pick of a group cancels the whole group. Details: [Blend picks](#blend).

**CR5, Blend schedule** (both apps since 12-15). This page is only for people with the blend scheduler role (Admin page). Choose blends and job sets, then pick a weighing workcenter and a blend workcenter. Only workcenters that Plex approves for every selected job are offered. **Preview** lists every operation that would change; **Apply** sends them to Plex. Each change is then read back from Plex and counts as done only if Plex really has it. The run page shows each job: changed, failed (with Plex's answer) or waiting, and has **Retry failed**. Details: [Blend picks](#blend).

## Monday 12-14: test CR1-CR3

On the test app first (amber "PLEX TEST" badge), then watch the first production picks of the day.

- [ ] **CR1. Create a job set pick.** Create pick → Job set → a blend set with weighing jobs.
  Expect one line per material, "Jobs …" under each line, and the note about the blend job's lines left out. The total need of a material equals what its weighing jobs make.
- [ ] **CR1. Recently picked lists every job.** Finish (or partly tick) that pick, open Recently picked and search for one of its job numbers.
  The pick's lines show all the jobs they cover, and "Job set N".
- [ ] **CR2. No PW source.** Pick a material that has stock in a PW location (Pre-Weigh ingredients usually do).
  The PW containers are not suggested and appear under "+ N not eligible" with "PW blend staging". In the picker view they are not listed to tick.
- [ ] **CR2. PW as destination.** Create a Blending pick: the 9 "PW - …" locations are in its destination list. A Bottling or Labeling pick does not offer them.
- [ ] **CR3. Move first, Done after.** Tick two containers, move them on the handheld to the pick's destination, then open the material again.
  Both still ticked and marked Delivered; Done works.
- [ ] **CR3. Moved somewhere else.** Move a ticked container to a different location.
  It stays selected with the warning "Still counted …"; Done is still allowed.
- [ ] **CR3. Drop off.** Tick containers, press Drop off on each (or Drop off all selected).
  The material closes by itself once all are dropped and the need is covered.
- [ ] **Production.** Watch Diego's first picks of the day: no "0 selected" and no Done greyed out after moving.

## Tuesday 12-15: test CR4-CR5 (test app only)

- [ ] **Give Chris the scheduler role.** Admin → Blend schedulers → add chris.bible@voxnutrition.com (and anyone else who schedules blends).
- [ ] **CR4. Grouped blend pick.** + Blend pick → search 23049-00VOXNU-0 (4 open sets in TEST: 1054-1057).
  The sets list shows each set's jobs and due date; tick 2 or more. Create pick shows one line per raw material across them. Put the materials in 2 groups with a picker each, save: two picks "· group 1 of 2" and "· group 2 of 2".
- [ ] **CR4. Cancel one, all go.** Cancel one pick of that group: the other is cancelled too.
- [ ] **CR4. A set that differs.** If a set shows "Differs", read the reason. Is the 10% limit right?
- [ ] **CR5. Preview.** Blend schedule → the same blend → choose a weighing and a blend workcenter → Preview.
  Every weighing operation goes to the weighing workcenter and every blend operation to the blend workcenter; nothing else changes.
- [ ] **CR5. Apply and check Plex.** Apply, wait for the run to finish, then open one of the jobs in Plex TEST.
  Its operation shows the new workcenter. The run page lists every job as changed.
- [ ] **CR5. Put it back.** Run it again with the original workcenters, so TEST is as it was.

## What was found while building (answers to the doc's questions)

- **CR1 needed real work, not a setting.** A blend set lists each weighed material twice (the blend job's BOM and its weighing job), so simply adding lines would double the need.
- **Which jobs are weighing jobs:** the part revision starts with "Weigh" (WeighRaw, WeighGrm, WeighMg), the same in TEST and PROD. Job sets come from our copy of Plex, about 4 h behind.
- **CR5 can be done through Plex's REST API.** Changing an operation's workcenter is allowed; changing anything else is not tried. But Plex does not check it: it accepted a workcenter not approved for the operation (Blending 2 on a weighing job), and it answers "saved" to a workcenter number it ignores. That is why the app offers only approved workcenters (Plex's approved workcenters per part and operation) and trusts only what it reads back.
- **CR5 in production is on since 12-15** (`PICK_PLEX_WRITES`, deployed 12-15 13:45 MT), but it changes nothing in Plex PROD until someone is given the blend scheduler role on the production app's Admin page. Any approved creator can give that role, so giving it is the real go.

## For you to decide

- [x] **CR4 to production:** on since 12-15 (Emilio decided 12-14, deployed 12-15).
- [x] **CR5 in production: who gets the blend scheduler role?** Diego (12-15, Emilio). Others are added on the production app's Admin page.
- [ ] **The "Differs" limit.** A set's quantity more than 10% away from the others is flagged. Keep 10%?
