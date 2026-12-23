# A&O ingest endpoint: machine data from Conperio into BigQuery

*v2, 2026-12-16. Built and tested; merged to `main` 12-17 (PR #220), **not deployed**: we deploy once Gerard answers the open questions below.* Code:
`deploy/ao_ingest/` (`app.py` routes, `ingest.py` parsing, `settings.py` settings, `admin.html` settings page,
`schema.sql` tables). Tests: `tests/test_ao_ingest.py` (31). Guides (walkthrough for Jennilyn, study guide for the owner): [ao_guides/](ao_guides/README.md).

## Why

- **The ask:** Jennilyn wants the OEE data A&O collects (pre-weigh scales, Mach2 screens) in BigQuery and Data Studio.
- **Why A&O doesn't reach us today:** Auto Record Production is off (decided 10-27), so A&O's data stays on its server at the plant.
- **What we chose (Jennilyn to Niklas, 12-14):** a secure endpoint on our Google Cloud that A&O calls. Fallback: a scheduled export file every 15-60 minutes.
- **What Conperio answered (Gerard Lucas, 12-16):**
  - **Fields:** A&O can send the machine / work center, the current status, and counts and OEE per day, shift and hour. Counts can also come per setup (the loaded job). Gerard suggests adding the current job and part.
  - **No start/end times:** A&O has no start and end of past statuses. Instead it can send on each status or job change, and on a timer.
  - **Outbound HTTPS:** yes, once we give them the exact request, including the auth method.
  - **Retry:** not built in, but "could be built fairly simply" with A&O's custom logic.
  - **Plex alternative:** A&O can update Plex equipment line logs (Plex report server, up to 4 h old).
- **What we sent back (Emilio to Gerard and Niklas, cc Jennilyn and Amber, 12-17):** the endpoint is *scoped* around
  that shape (current-state messages on change + timer, optional counts/OEE, periods rebuilt in BigQuery, `X-Api-Key`
  over HTTPS with the key sent privately, resends counted once, a test mode that stores nothing). We promised the
  address and written spec **once the decisions below are made**, then a call with the endpoint built. No call date and
  no billing ask went out (the quote stays with Ron Harrison / ControlM).
- **Open questions we asked Conperio (12-17), waiting on Gerard:**
  1. Reason codes: can A&O send a downtime/status reason with the status?
  2. Timestamps: does each message carry the event time, and in which time zone?
  3. Counts: running totals for the period, or the change since the last message?
  4. OEE: how A&O calculates availability, performance and quality, and over which period.
  5. Machines: the list of A&O machine names, to map to Plex work centers.
  6. The A&O server's outgoing IP, if fixed, for the IP allowlist.
  7. Equipment line logs: which fields they hold (the endpoint stays the main route, being near real time).

So v2 takes **one message per work center per moment** (its current state) and rebuilds status periods in
BigQuery. Everything we could not be sure of before the demo is a **setting**, changed on `/admin` without a redeploy.

## For Conperio: how to send (defaults)

The `/admin` page has a **Spec for Conperio** tab that writes this from the live settings. Copy it from there
once the settings are agreed; the text below shows the defaults.

**Address:** `POST https://<service URL>/v1/messages`. **Headers:** `Content-Type: application/json` and
`X-Api-Key: <key>`. We send the key by a private channel.

**When:** on every status change and job change, and every 15 minutes with the current counts and OEE.
Send one message per call, or up to 500 as `{"messages": [...]}`.

```json
{
  "message_id": "BL2-20261216-152500",
  "event_time": "2026-12-16T15:25:00-07:00",
  "trigger": "periodic",
  "workcenter": "Bottling Line 2",
  "status": "Running",
  "reason": null,
  "job_no": "2140",
  "part_no": "90455-00VOX-0",
  "counts": [
    {"scope": "hour",  "period_start": "2026-12-16T15:00:00-07:00", "good_qty": 860,  "scrap_qty": 4},
    {"scope": "shift", "shift": "1", "period_start": "2026-12-16T06:00:00-07:00", "good_qty": 5210, "scrap_qty": 31},
    {"scope": "setup", "good_qty": 3100, "scrap_qty": 12}
  ],
  "oee": [
    {"scope": "shift", "shift": "1", "period_start": "2026-12-16T06:00:00-07:00",
     "availability": 0.82, "performance": 0.91, "quality": 0.994, "oee": 0.742}
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `message_id` | recommended | Their id for the message. They reuse it on a resend so it counts once. If missing, we derive one from the content. |
| `event_time` | yes | When the state was read at the machine: ISO 8601 with or without an offset (without one = Mountain time), or Unix seconds / ms. |
| `trigger` | recommended | `status_change`, `job_change` or `periodic`. |
| `workcenter` | yes | The machine / work center. |
| `status` | one of status / counts / oee | Current status in A&O's own words (mapped below). |
| `reason` | no | Downtime or stop reason. |
| `job_no`, `part_no` | recommended | The loaded job and part. |
| `counts` | no | `{scope, period_start, shift, good_qty, scrap_qty, total_qty}`; scope `hour` / `shift` / `day` / `setup`. Running totals for the period, resent as they grow. |
| `oee` | no | `{scope, period_start, shift, availability, performance, quality, oee}` as fractions (0.85) or percents (85). |

**Answers:**

| Code | Meaning | What A&O does |
|---|---|---|
| 200 | Stored | Nothing |
| 400 / 401 / 403 | Bad body, wrong key, or address not allowed | Fix; don't retry as is |
| 422 | Some messages invalid; none stored; each is listed with why | Fix and resend the whole call |
| 503 or no answer | Storage failed, or receiving paused | Keep the messages; retry every minute for up to a day, same ids |

`?dry_run=1` (or header `X-Dry-Run: 1`) validates the call and shows exactly what would be stored, without storing it.

**What we ask Conperio to build:** the retry. Gerard says it's simple in A&O. Hold messages on any non-200
answer or network error, and resend them with the same `message_id`.

## Settings: what can change after the demo

All of these are on `/admin` (Settings tab). Each save is a new version in `PlexOps.ao_ingest_settings`,
applied within 30 s, with who saved it and why. Every stored message records the settings version that read it.

| Setting | Default | Why this default | Options |
|---|---|---|---|
| Auth method | API key in header `X-Api-Key` | Simplest for a custom HTTP call in A&O | Bearer, Basic (key as password), key in the URL; any header name |
| Allowed addresses | any | Their outbound address is not known yet | CIDR list |
| Body shape | auto (one, a list, or a batch) | Takes whatever A&O finds easiest | batch only, single only; batch field name |
| Max messages per call | 500 | Plenty for a backlog after an outage | 1-5000 |
| Bad message in a batch | refuse the whole call (422) | A&O resends a batch whole; nothing half-stored | keep the good ones |
| Message id required | no (derived from content) | A&O may not have ids | required |
| Time without offset | read as America/Denver | The plant's zone; A&O may send local time | require an offset; any IANA zone |
| Unix times | accepted | Some systems send epoch | refused |
| Missing time | refuse | Status periods depend on machine time | use the time we received it |
| Future tolerance | 10 min | Clock drift | 0-1440 min |
| Status words | a list of common words (running, run, idle, down, fault, setup, changeover, break, lunch...) | A&O's words are not known yet | add / change per word; unknown words kept as `unknown` or refused |
| Work center names | kept as sent | A&O's machine names are not known yet | map each to a Plex work center; refuse unknown |
| Field names | ours (above) | | rename any field to A&O's name |
| Periods | hour, shift, day, setup | Gerard's list | any subset |
| OEE scale | auto (above 2 = percent) | Takes both | fraction only, percent only |
| Reason codes (Q1) | kept as sent | Codes not known yet | map code → text; refuse unknown codes; require a reason for chosen statuses (e.g. down); split a reason out of the status word ("Down - M01") |
| Counts (Q3) | running totals (newest wins) | Gerard's "counts per hour/shift/day" read as totals | deltas: the change since the last message, summed by `ao_metrics_latest` (each row keeps its mode, so a switch mid-period still adds up) |
| OEE figure (Q4) | A&O's own number | They compute it | ours, availability × performance × quality; or A&O's, else ours |
| Accepting | on | | off = 503 "retry later" |
| Late after | 15 min | Matches the suggested timer | 1-1440 min |

**Not settings:** the keys. They live in Secret Manager: `ao-ingest-keys` is what A&O sends, and `ao-ingest-admin-keys` opens `/admin`. Both are comma-separated, so a key can be rotated without a gap.

**The other tabs on `/admin`:**
- **Try a message:** paste a body and see exactly what would be stored, using the settings in the form, saved or not.
- **Spec for Conperio:** the how-to-send text, from the settings.
- **What arrived:** every call, refused ones included (with why), each work center's last message, on time or late.
- **Versions:** load an older version, then save it to roll back.

### Each of Gerard's 7 questions, and the setting that takes his answer (12-21)

| # | Question | Where the answer goes |
|---|---|---|
| 1 | Reason codes | `reasons.*` (map, unknown, required for, inside the status). `ao_status_periods` also starts a new period when the reason changes; a message without a reason does not split one |
| 2 | Timestamps and zone | `time.*` (offset required or not, zone for times without one, epoch, missing time → received time) |
| 3 | Totals or deltas | `metrics.count_mode` |
| 4 | OEE method and period | `metrics.oee_source`, `metrics.percent_scale`, `metrics.scopes` |
| 5 | Machine names | `workcenters.map` (and refuse unknown names) |
| 6 | Outgoing IP | `ip_allowlist` |
| 7 | Equipment line logs | not the endpoint: they live in Plex, so the Plex extraction would read them if needed |

So whatever Gerard answers is a save on `/admin`, not a code change.

### Test service (12-21): made-up data only

`./deploy/ao_ingest/deploy.sh --test` deploys **`ao-ingest-test`**, a second copy of the same code with its own keys
(`ao-ingest-test-keys`, `ao-ingest-test-admin-keys`) and its own tables in **`voxdatalake.sandbox`** (`ao_messages`,
`ao_metrics`, the views...). It may run from any branch. Nothing in PlexOps is touched, and the real `ao-ingest` stays
undeployed until Gerard answers.

`scripts/ao_fake_sender.py` sends a simulated shift for four made-up machines, all named `SIM ...`: status changes
with reasons, a 15-minute timer, counts per hour/shift/day/setup and OEE per shift. Its switches match the settings, so
each possible answer can be tried: `--count-mode delta`, `--oee-mode parts`, `--reasons in-status|text|none`,
`--times naive|utc|epoch`, `--percent`, `--batch 1`. Message ids are fixed per date, so a rerun of the same date
is deduplicated. Change the setting on the test `/admin` first, then send.

```
URL=$(gcloud run services describe ao-ingest-test --region=us-central1 --format='value(status.url)')
AO_KEY=$(gcloud secrets versions access latest --secret=ao-ingest-test-keys) \
  python scripts/ao_fake_sender.py --url "$URL" --date 2026-12-18
```

**Deployed 12-21** (as claude-operator): `https://ao-ingest-test-ejmfpdpiga-uc.a.run.app`, **behind Google sign-in
(IAP), like the picking app**: Emilio and Jennilyn open `/admin` in a normal browser (then type the admin key from
secret `ao-ingest-test-admin-keys`). Nobody else gets in; `AO_TEST_ACCESS` changes the list. It **sleeps** when unused
(min instances 0): the first visit after a quiet spell takes a few seconds. claude-operator cannot set IAM, so the
IAP grants are printed by `deploy.sh` for Emilio to paste once (done; live policies checked 12-23).

With IAP on, scripted senders (`scripts/ao_fake_sender.py`) are stopped at the door: a service-account token is not
accepted by the Google-managed IAP client (the same limit as the picking app's keep-warm ping). The made-up days below
were sent before IAP; to send more, use the page's "Try a message" tab (stores nothing), or redeploy without IAP for a
moment. The production service will not use IAP: A&O cannot sign in with Google, so it relies on its key.

**Made-up runs, 12-21** (settings v1-v8 on the test service, then back to defaults):

| Date simulated | What was tried | Result |
|---|---|---|
| 12-14 | Defaults: running totals, A&O's OEE, reason codes | 186 of 186 stored |
| 12-15 | Q3 deltas (`count_mode` delta) | 180 of 180; shift sums in `ao_metrics_latest` equal the simulator's running totals exactly; a full resend of the day left the figures unchanged (768 raw rows, 384 ids) |
| 12-16 | Q4 only A, P, Q sent, `oee_source` computed | 173 of 173; OEE = A × P × Q, `oee_source` computed |
| 12-17 | Q1 reason inside the status ("Down - M01"), code map, refuse unknown, Down needs a reason | 185 of 185; status split and reasons stored as text, code kept in `reason_code` |
| 12-18 | Q2 local times without offset, OEE in percents, one message per call | 174 of 174 calls; read as Mountain, OEE scaled to fractions |

Seen: the last status of a day stays open until the next message, so with one shift a day it runs overnight
(a 22 h "running"). Real A&O sends on a timer all day, so a period only stretches when A&O or the line is down. If
that matters, the view could close a period after N missed timer ticks (not built).

## For us

- **Tables (PlexOps):**
  - `ao_messages`: one row per message, and the source of everything else.
  - `ao_metrics`: one row per message and period.
  - `ao_ingest_calls`: every call, kept 180 days.
  - `ao_ingest_settings`: the settings versions.
- **Views:**
  - `ao_messages_dedup`: the newest copy per message id.
  - `ao_status_periods`: a period starts when the status or job changes and ends at the next change. Checked on sample rows 12-16. A gap in sending stretches the period before it.
  - `ao_status_periods` also splits on a reason change (12-21).
  - `ao_metrics_latest`: the figures per work center, scope and period. Running totals: the newest; deltas: the sum (after dedupe by `metric_id`, so a resend never adds twice); OEE parts: the newest sent. Checked on made-up rows 12-21.
- **Security:**
  - The service checks the key itself (A&O cannot sign Google ID tokens), so Cloud Run allows unauthenticated calls.
  - The ingest key can only add validated rows.
  - The admin key is separate.
  - Every value from A&O is escaped on the page.
- **Cost:** pay per request, at most 2 instances: cents a month. The settings read is cached for 30 s, so BigQuery is queried at most twice a minute per instance.
- **Local run:** `AO_STORE=file AO_LOCAL_DIR=/tmp/ao AO_INGEST_KEYS=k AO_ADMIN_KEYS=a gunicorn app:app` from `deploy/ao_ingest/`.

### Known limits

- Two runs of the same job on one machine share one `setup` row in `ao_metrics_latest` (keyed by work center and job):
  with running totals the second run replaces the first one's count.
- `deploy.sh --new-key` stores only the new key and deploys it, so the old key stops at once. For a change without a gap
  store `old,new` first (study guide, "Change the key A&O uses").
- Settings are per service: answers saved on the test `/admin` must be saved again on production.

### Going live

1. **Wait for Gerard's answers** to the 7 questions above, and set them on `/admin` (or in `settings.DEFAULTS` before the first deploy): status/reason words, time zone, counts as totals or deltas, OEE scale, machine-to-work-center map, IP allowlist.
2. **Deploy:** `main` already has v2 (PR #220). From a clean `main` in the primary folder, `./deploy/ao_ingest/deploy.sh`. It creates the tables, the views, both secrets and Cloud Run `ao-ingest`. It needs an account that can create BigQuery tables, secrets and Cloud Run services: the default `claude-readonly@voxdatalake` cannot (the 12-17 attempt stopped at the first table, nothing was created). Claude runs it with `CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT=claude-operator@voxdatalake.iam.gserviceaccount.com` (docs/CLAUDE_CODE_IAM.md), as it did for the test service on 12-21.
3. Send Gerard the URL and the **Spec for Conperio** text, and the key by a private channel. With the URL they can test with `?dry_run=1`. Then schedule the call, with the endpoint built.
4. **Conperio builds** the sender and the retry (not yet asked for or quoted). Their scope and billing go through ControlM; Ron Harrison leads the open quote.
5. After the first real messages: map the work centers to Plex, compare with `workcenter_oee_daily_report`, and add a watchdog check (no messages in N working hours).
