# A&O ingest endpoint: machine data from Conperio into BigQuery

*v2, 2026-12-16. Built and tested; **not deployed** until it is approved for the Conperio demo.* Code:
`deploy/ao_ingest/` (`app.py` routes, `ingest.py` parsing, `settings.py` settings, `admin.html` settings page,
`schema.sql` tables). Tests: `tests/test_ao_ingest.py` (26).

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
| Accepting | on | | off = 503 "retry later" |
| Late after | 15 min | Matches the suggested timer | 1-1440 min |

**Not settings:** the keys. They live in Secret Manager: `ao-ingest-keys` is what A&O sends, and `ao-ingest-admin-keys` opens `/admin`. Both are comma-separated, so a key can be rotated without a gap.

**The other tabs on `/admin`:**
- **Try a message:** paste a body and see exactly what would be stored, using the settings in the form, saved or not.
- **Spec for Conperio:** the how-to-send text, from the settings.
- **What arrived:** every call, refused ones included (with why), each work center's last message, on time or late.
- **Versions:** load an older version, then save it to roll back.

## For us

- **Tables (PlexOps):**
  - `ao_messages`: one row per message, and the source of everything else.
  - `ao_metrics`: one row per message and period.
  - `ao_ingest_calls`: every call, kept 180 days.
  - `ao_ingest_settings`: the settings versions.
- **Views:**
  - `ao_messages_dedup`: the newest copy per message id.
  - `ao_status_periods`: a period starts when the status or job changes and ends at the next change. Checked on sample rows 12-16. A gap in sending stretches the period before it.
  - `ao_metrics_latest`: the newest figures per work center, scope and period. Counts and OEE are running totals.
- **Security:**
  - The service checks the key itself (A&O cannot sign Google ID tokens), so Cloud Run allows unauthenticated calls.
  - The ingest key can only add validated rows.
  - The admin key is separate.
  - Every value from A&O is escaped on the page.
- **Cost:** pay per request, at most 2 instances: cents a month. The settings read is cached for 30 s, so BigQuery is queried at most twice a minute per instance.
- **Local run:** `AO_STORE=file AO_LOCAL_DIR=/tmp/ao AO_INGEST_KEYS=k AO_ADMIN_KEYS=a gunicorn app:app` from `deploy/ao_ingest/`.

### Going live

1. **Demo deploy** (needs approval): merge to `main`, then `./deploy/ao_ingest/deploy.sh` from a clean `main`. It creates the tables, the views, both secrets and Cloud Run `ao-ingest`.
2. Send Gerard the URL and the **Spec for Conperio** text, and send the key by a private channel. With the URL they can test with `?dry_run=1`.
3. After the demo, change the settings to whatever they ask for, then copy the spec again.
4. **Conperio builds** the sender and the retry. Their scope and billing go through ControlM; Ron Harrison leads the open quote.
5. After the first real messages: map the work centers to Plex, compare with `workcenter_oee_daily_report`, and add a watchdog check (no messages in N working hours).
