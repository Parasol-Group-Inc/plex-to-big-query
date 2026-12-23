<!-- page: walkthrough | A&O walkthrough -->
# Machine data from A&O: what it is and how to try it
<!-- lead -->
A&O, Conperio's system on the Mach2 screens and pre-weigh scales, will send each machine's status, counts and OEE to our database. The receiving side is built and you can try it today with made-up machines. The real connection waits for Conperio's answers to 7 questions.
<!-- strip -->

## What A&O will send

Think of it as each machine sending us a short text message: *"Bottling Line 2, 8:15 AM, Running, job 2140."* It sends one when something changes, and another on a timer (we suggested every 15 minutes) even if nothing did.

A message can carry:

- **Which machine and when:** the work center and the time it was read.
- **Status:** running, down, setup, idle and so on, with the reason if A&O has one.
- **What it is working on:** the job and the part.
- **Counts:** good and scrap pieces, per hour, shift, day or job.
- **OEE:** availability, performance, quality and the final figure.

A&O only knows what a machine is doing *now*. It doesn't keep when a past stop began or ended. We work that out by lining up the messages, as in the picture above: a stop starts at the first "down" message and ends at the next change.

Nothing here writes to Plex.

## Open the test page

1. Open [the test page](https://ao-ingest-test-ejmfpdpiga-uc.a.run.app/admin) and sign in with your Parasol Google account. Only you and Emilio have access.
2. The first visit after a quiet spell takes a few seconds, because the page sleeps when nobody uses it.
3. Type the **admin key** and press **Open**. Emilio will give it to you privately.

![The sign-in box asks for the admin key](img/login.jpg)

If it says "missing or wrong admin key", the key was copied with a character missing or added. Copy it again, or ask Emilio.

**It is safe to explore.** This is a separate test copy. Its machines are invented and all start with "SIM". Real reports don't read from it.

## The five tabs

### Settings

How we read what A&O sends. We don't know yet how Conperio will name or format things, so each open choice is a setting here instead of something a programmer has to change.

![The Settings tab](img/settings.jpg)

To change one, edit it, type your name and the reason at the bottom, then press **Save as new version**. It applies within 30 seconds.

### Try a message

The best place to start. Press **Periodic with counts and OEE**, then **Run**. The left side is what A&O would send; the right side is what we would keep. Nothing is saved.

![A sample message and what we would store](img/try.jpg)

Then press **With mistakes** and **Run** to see how a bad message is refused, with the reason for each problem.

### Spec for Conperio

The instructions Conperio's programmer will follow. The page writes them from the current settings, so they always match. Emilio sends them once the questions are answered.

### What arrived

Each machine's last message, and whether it is on time or late. Below that, every call we received, including the refused ones.

![The What arrived tab](img/live.jpg)

On the test page the machines show as **late**. That's expected: the made-up data was sent on December 21 and nothing has been sent since. This tab looks back 7 days, so it will be empty from December 28 unless we send more.

### Versions

Every save, with who made it and why. To undo a change, press **Load into form** on an older version, then save it.

## The 7 questions we asked Conperio

Emilio sent these to Gerard Lucas on December 17. We already have a setting ready for the first six.

| Question | Why it matters | What we do with the answer |
|---|---|---|
| 1. Can A&O send a reason with a stop? | Without it we know a line was down, but not why | List the codes and what each one means; we can also require a reason for every "down" |
| 2. Does each message carry the time, and in which time zone? | A wrong zone would shift every stop by hours | Set the time zone |
| 3. Are counts a running total, or only what was made since the last message? | Reading one as the other gives wrong totals | Choose one of the two |
| 4. How does A&O calculate OEE, and over what period? | So its figure can be compared fairly with ours | Use A&O's figure, or calculate it ourselves from the three parts |
| 5. What are the machines called in A&O? | Names must match Plex to compare them | Match each A&O name to its Plex work center |
| 6. What internet address will it send from? | We can then refuse everyone else | Add the address to the allowed list |
| 7. What is in Plex's equipment line logs? | A possible second source | Nothing on this page: we would read those from Plex |

## Where the numbers will be

Once A&O is connected, the data lands in BigQuery (project `voxdatalake`, dataset `PlexOps`), ready for Looker Studio. The two views to build reports on:

| View | One row is | Use it for |
|---|---|---|
| `ao_status_periods` | One stretch of one status on one machine, with start, end and reason | Downtime by reason, time running |
| `ao_metrics_latest` | One machine for one hour, shift, day or job | Good and scrap pieces, OEE |

The same two views hold the made-up days, December 14 to 18, in the `sandbox` dataset. This is the made-up first shift of December 14:

| Machine | Good | Scrap | Availability | Performance | Quality | OEE |
|---|---|---|---|---|---|---|
| SIM Bottling Line 2 | 7,830 | 81 | 61.9% | 85.7% | 98.0% | 52.0% |
| SIM Encapsulator 3 | 44,413 | 534 | 70.8% | 88.2% | 98.3% | 61.4% |
| SIM Labeler 1 | 7,662 | 82 | 74.0% | 91.2% | 98.2% | 66.2% |
| SIM Preweigh 1 | 209 | 3 | 74.8% | 95.8% | 99.1% | 71.0% |

OEE is the first three multiplied together: how much of the planned time the machine ran, how fast it ran, and how much of the output was good.

## What happens next

1. **Gerard answers the 7 questions.** Conperio starts no extra work until its open quote is settled.
2. **We save his answers** and test them with made-up data.
3. **We turn on the real address** and send it to Conperio with the instructions and a private key.
4. **Conperio builds its side:** sending the messages, and sending them again if a call fails.
5. **We compare** A&O's figures with Plex's before anyone relies on them.

**What would help from you now**

- Look through the draft OEE that already exists from Plex alone, `voxdatalake.PlexProd.workcenter_oee_daily_report`, and tell Emilio what looks wrong. It depends on operators entering statuses in Plex.
- Think about whether every "down" should need a reason. If so, A&O's operators must always choose one, or the message is refused.
- When Gerard sends the machine names, check that each is matched to the right Plex work center.
