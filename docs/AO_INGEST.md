# A&O ingest endpoint: machine data from Conperio into BigQuery

*Draft, built 2026-12-14. Not deployed:* deploy once Conperio confirms they will send data. Code:
`deploy/ao_ingest/`. Tests: `tests/test_ao_ingest.py`.

## Why

- **The ask:** Jennilyn asked Conperio (12-02, 12-07) for the OEE data A&O collects, to put in our dashboards.
- **Why A&O doesn't reach us today:** A&O normally writes machine status and production into Plex, which we already copy. Here Auto Record Production is off (decided 10-27), so A&O's data stays on its own server at the plant.
- **What Conperio offered (Niklas, 12-14):** a local SQL Server we would provide (we have none), exports from their local database, or calling a web endpoint. This is the endpoint.
- **Still to ask first:** can A&O write machine status and downtime into Plex automatically while production stays manual? If it can, none of this is needed: `workcenter_oee_daily_report` already reads Plex's status log.

## For Conperio: how to send

**Address:** `POST https://<service URL>/v1/events`. We send the URL and the key when we go live.

**Headers:**
- `Content-Type: application/json`
- `X-Api-Key: <key>`. We send the key by a private channel. Only HTTPS outbound from the A&O server is needed.

**Body:** up to 1,000 events per call.

```json
{
  "sender": "A&O",
  "events": [
    {"event_id": "PW1-STATUS-000123", "event_type": "status", "workcenter": "Preweigh 1",
     "start_time": "2026-12-14T08:15:00-07:00", "end_time": "2026-12-14T08:47:30-07:00",
     "status": "down", "reason": "Scale not responding"},
    {"event_id": "BL2-COUNT-20261214-0800", "event_type": "count", "workcenter": "Bottling Line 2",
     "start_time": "2026-12-14T08:00:00-07:00", "end_time": "2026-12-14T08:15:00-07:00",
     "good_qty": 860, "scrap_qty": 4, "ideal_rate_per_hour": 3544.2, "job_no": "2121", "part_no": "90123-00VOX-0"},
    {"event_id": "BL2-OEE-20261214-S1", "event_type": "oee", "workcenter": "Bottling Line 2",
     "start_time": "2026-12-14T06:00:00-07:00", "end_time": "2026-12-14T14:30:00-07:00",
     "availability": 0.82, "performance": 0.91, "quality": 0.995, "oee": 0.742}
  ]
}
```

### Fields

| Field | Required | Meaning |
|---|---|---|
| `event_id` | yes | Your unique id for the event: 1-128 letters, digits, `_ . : -`. Reuse it when you resend, and it will not be counted twice. |
| `event_type` | yes | `status`: a machine state period. `count`: production in an interval. `oee`: your own OEE for a period. |
| `workcenter` | yes | The Plex work center name, e.g. `Bottling Line 2` or `Preweigh 1`. |
| `workcenter_key` | no | The Plex `Workcenter_Key`, if A&O has it. |
| `start_time` | yes | ISO 8601 **with a UTC offset** (`-07:00` or `Z`). A time without an offset is refused. |
| `end_time` | no | Same format. Leave it out or `null` while a status is still open, then send the closed period again with the same `event_id`. |
| `status` | for `status` | `running`, `idle`, `down`, `setup`, `off`, `planned_stop` or `unknown`. |
| `reason` | no | The downtime or stop reason, as A&O records it. |
| `job_no`, `part_no` | no | The Plex job number and part number, if known. |
| `good_qty`, `scrap_qty` | no | Numbers, in the part's unit. |
| `ideal_rate_per_hour` | no | The standard or ideal rate A&O uses, in pieces per hour. |
| `availability`, `performance`, `quality`, `oee` | no | Fractions: `0.85` means 85%. Values from 0 to 2 are accepted. |

Every event is also kept exactly as sent, so fields beyond these are not lost.

### Answers

| Code | Meaning | What A&O should do |
|---|---|---|
| 200 `{"accepted": n}` | All stored | Nothing |
| 401 | Wrong or missing key | Check the key |
| 400 / 413 | Not JSON `{"events": [...]}`, or over 1,000 events | Fix the call |
| 422 | One or more events invalid. **None were stored.** The body lists each bad event and why. | Fix and resend the whole batch |
| 503 | Our storage failed | Resend the same batch later; `event_id` makes that safe |

**What we ask of A&O:**
- **Hold events and retry** on any non-200 answer or network error, for example every minute for up to a day.
- **Send often:** a status event when a period closes (or opens, then again when it closes), and counts every 5-15 minutes.

## For us

- **Storage:** table `PlexOps.ao_machine_events`, append-only, partitioned by `start_time` date. Read the view `PlexOps.ao_machine_events_dedup`, which keeps the newest row per `event_id`. Both come from `deploy/ao_ingest/schema.sql`.
- **Security:**
  - The service checks `X-Api-Key` itself, because A&O cannot sign Google ID tokens, so Cloud Run allows unauthenticated calls.
  - Keys live in secret `ao-ingest-keys`. To rotate one, add a version holding `old,new`, wait for Conperio to switch, then add one holding just `new`.
  - The service only inserts into one table. Rows are validated, so a bad sender can add rows but cannot read or change anything.
- **Cost:** pay per request, at most 2 instances, a few cents a month at A&O's volume.

### Going live

1. Conperio confirms which events they will send, how often, and that the A&O server can make outbound HTTPS calls. Get their estimate first; billing is being settled separately.
2. Merge, then deploy from a clean `main`: `./deploy/ao_ingest/deploy.sh`. It creates the table, the view and the key, then deploys Cloud Run `ao-ingest`.
3. Send Conperio the URL (`/health` answers `{"ok": true}`) and the key, by a private channel.
4. After their first events, map `workcenter` to Plex work centers and add A&O's hours to `workcenter_oee_daily_report`, or build an A&O version beside it.
5. Add the service to the watchdog: no events in N working hours means A&O stopped sending.
