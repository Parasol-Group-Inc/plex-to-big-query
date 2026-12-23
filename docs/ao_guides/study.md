<!-- page: study | A&O study guide -->
# How the A&O endpoint works, and how to run it
<!-- lead -->
One small web service takes messages from Conperio's A&O server, checks them against versioned settings and adds them to BigQuery. Views rebuild the stops and totals. You change behaviour on a settings page; you only deploy when the code changes.
<!-- strip -->

## The path of one message

1. **A&O calls** `POST /v1/messages` with its key in the `X-Api-Key` header.
2. **`app.py` guards the door**, in this order: is a key configured (503), is the address allowed (403), is the key right (401), are we accepting (503), is it JSON (400).
3. **`ingest.py` reads each message** using the current settings: names, time, status, reason, counts, OEE. It collects every problem in a message, not only the first.
4. **All or nothing:** by default one bad message refuses the whole call (422), so A&O fixes and resends it whole.
5. **`app.py` stores the rows:** one in `ao_messages`, and one in `ao_metrics` per period.
6. **Every call is logged** in `ao_ingest_calls`, refused or not.
7. **Views do the thinking:** they remove duplicates, rebuild status periods and pick or add up the counts.

The original message is always kept in `ao_messages.payload`, up to 20,000 characters.

**Why a resend is safe.** Each message has an id. If A&O sends none, we make one from the content. BigQuery drops quick repeats, and `ao_messages_dedup` keeps only the newest copy after that.

<details><summary>Check yourself: storage fails halfway, after the messages but before the counts. What happens?</summary>

A&O gets a 503 and resends the same batch. The messages are stored twice in the raw table, but the views keep one copy of each, and the counts arrive with the resend. Nothing doubles.

</details>

## Code tour

All of it is in `deploy/ao_ingest/`.

| File | Its job | Open it when |
|---|---|---|
| `app.py` | Web addresses, key checks, storing, the admin API | A call is refused at the door, or storing fails |
| `ingest.py` | Turns a message into rows; no web or database code | A field is read wrongly |
| `settings.py` | Defaults, validation, saved versions | You add a setting |
| `admin.html` | The whole settings page | The page looks or behaves wrongly |
| `schema.sql` | Tables and views | A total or a period is wrong |
| `deploy.sh` | Creates or updates everything | You deploy |

### `app.py`: the door

<!-- code: deploy/ao_ingest/app.py | if not env_keys("AO_INGEST_KEYS"): | 5 -->

`matches` compares keys in constant time and accepts any key in a comma-separated list. That list is what lets you change a key without a gap.

### `ingest.py`: one message in, rows out

<!-- code: deploy/ao_ingest/ingest.py | def pick(obj, names, canonical): | 3 -->

Every field is read through `pick`, which is why renaming a field is a setting. `normalize` handles one message, `metric_rows` its counts and OEE, and `process` the whole call.

### `settings.py`: what can change

`DEFAULTS` is the full list, with a comment on each. `validate` refuses a bad value before it is saved. `Store` keeps the current version in memory for 30 seconds, so a save takes up to that long to apply.

<!-- code: deploy/ao_ingest/settings.py | "metrics": { | 6 -->

### `schema.sql`: how a stop is rebuilt

A new period starts when the status, the job or the reason differs from the message before it.

<!-- code: deploy/ao_ingest/schema.sql | starts AS ( | 5 -->

`ao_metrics_latest` handles both ways of counting. For running totals the newest value wins; for changes since the last message it adds them up. Each row remembers its mode, so switching halfway still gives the right total.

<details><summary>Check yourself: Gerard says A&O calls the machine "asset" instead of "workcenter". What do you change?</summary>

Settings, "Field names": type `asset` beside `workcenter`, and save. No code, no deploy. The Spec for Conperio tab updates itself.

</details>

## Change a setting, or undo one

1. Open `/admin` and type the admin key.
2. Edit the form. Don't save yet.
3. In **Try a message**, press **Run**. It uses the unsaved form, so you see the effect first.
4. Back in **Settings**, type your name and why, then **Save as new version**.

**To undo:** Versions, **Load into form** on the older one, then save. That creates a new version with the old content; nothing is deleted.

**Old rows don't change.** A setting applies to messages that arrive after it. Each stored message records its `settings_version`, so you can tell which rules read it.

**Test and production are separate.** Each has its own settings table. Answers saved on the test page must be saved again on the production page.

### Get the admin key

This copies it without showing it, and avoids the extra `%` that zsh prints:

```
gcloud secrets versions access latest --secret=ao-ingest-test-admin-keys --project=voxdatalake --configuration=default | pbcopy
```

"Missing or wrong admin key" comes from our app: copy the key again. Any other sign-in failure comes from Google: reload the page and sign in again.

## Deploy: test and production

| | Test | Production |
|---|---|---|
| Command | `./deploy/ao_ingest/deploy.sh --test` | `./deploy/ao_ingest/deploy.sh` |
| Service | `ao-ingest-test` | `ao-ingest` (not deployed yet) |
| Runs from | any branch, nothing uncommitted | `main` only, nothing uncommitted |
| Tables | `voxdatalake.sandbox` | `voxdatalake.PlexOps` |
| Who can reach it | You and Jennilyn, by Google sign-in | Anyone on the internet; the key is the lock |
| Keys | `ao-ingest-test-keys`, `ao-ingest-test-admin-keys` | `ao-ingest-keys`, `ao-ingest-admin-keys` |

Production can't use Google sign-in because A&O can't sign in with Google. Its `/admin` page is therefore also reachable by anyone, and protected only by the admin key. Treat that key like a password.

Claude deploys as `claude-operator`, which can't change who has access. The script prints those commands for you to paste.

**To go back to earlier code,** send traffic to the previous revision in Cloud Run. A settings mistake doesn't need this: undo it on the page.

### Change the key A&O uses

`--new-key` creates a key and deploys it straight away, so **the old key stops working at once**. That is fine before A&O is live. Afterwards, do it without a gap:

1. Add a secret version that holds both: `old,new`.
2. Deploy, because the service reads the secret only when it starts.
3. Send Conperio the new key and wait until they confirm.
4. Add a version with only the new key, and deploy again.

<details><summary>Check yourself: you saved new keys in Secret Manager but A&O still gets 401. Why?</summary>

The running service still has the old value. It reads the secret when an instance starts, so deploy a new revision.

</details>

## Send made-up data

`scripts/ao_fake_sender.py` plays four "SIM" machines for one shift. Google sign-in blocks it from the test copy, so run the service on your Mac. From `~/ptbq-ao/deploy/ao_ingest`:

```
AO_STORE=file AO_LOCAL_DIR=/tmp/ao AO_INGEST_KEYS=k AO_ADMIN_KEYS=a PORT=8097 uv run --no-project --with flask --with tzdata python app.py
```

Then, in a second terminal, from `~/ptbq-ao`:

```
AO_KEY=k uv run --no-project --with tzdata python scripts/ao_fake_sender.py --url http://localhost:8097
```

Open `http://localhost:8097/admin` with the key `a`. Rows go to files in `/tmp/ao`; nothing touches BigQuery.

| To try this answer | Set on the page | Add to the sender |
|---|---|---|
| Changes instead of totals (Q3) | Counts come as: change since the last message | `--count-mode delta` |
| Only the three OEE parts (Q4) | OEE figure: ours | `--oee-mode parts` |
| Reason inside the status (Q1) | Split at `" - "` | `--reasons in-status` |
| Times without a zone (Q2) | Nothing; Mountain is the default | `--times naive` |

After any code change, from `~/ptbq-ao`:

```
uv run --no-project --with flask --with pytest --with tzdata python -m pytest tests/test_ao_ingest.py
```

## When Gerard answers

- [ ] Save his answers on the test page, one version per answer, with the reason.
- [ ] Try each with made-up data.
- [ ] Merge to `main` and pull it in `~/plex-to-big-query`.
- [ ] Deploy production from there. Claude can do this once you approve.
- [ ] Save the same answers on the production page.
- [ ] Paste the access commands the script prints, and check that the service is public.
- [ ] Send Gerard the address and the **Spec for Conperio** text. Send the key separately and privately.
- [ ] Ask him to send first with `?dry_run=1`, which checks a message and stores nothing.
- [ ] Schedule the call.

Conperio's work, the sending and the retry, isn't quoted yet. That goes through ControlM; Ron Harrison leads the open quote.

## Checks after the first real messages

**1. Is anything refused?** `errors` in the same table says why.

```sql
SELECT status_code, dry_run, COUNT(*) calls, SUM(messages) messages, MAX(received_at) last_call
FROM voxdatalake.PlexOps.ao_ingest_calls
WHERE received_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
GROUP BY 1, 2 ORDER BY 1
```

**2. Are there status words we don't know?** Add each one under Status words.

```sql
SELECT workcenter_raw, status_raw, COUNT(*) n
FROM voxdatalake.PlexOps.ao_messages_dedup
WHERE status = 'unknown'
GROUP BY 1, 2 ORDER BY n DESC
```

**3. Which machine names don't match Plex?** Map each one under Work center names.

```sql
SELECT DISTINCT m.workcenter
FROM voxdatalake.PlexOps.ao_messages_dedup m
LEFT JOIN (SELECT DISTINCT workcenter FROM voxdatalake.PlexProd.workcenter_oee_daily_report) p USING (workcenter)
WHERE p.workcenter IS NULL
```

**4. Did a machine go silent?** Gaps over 20 minutes mean a missed timer message.

```sql
SELECT workcenter, event_time,
  TIMESTAMP_DIFF(event_time, LAG(event_time) OVER (PARTITION BY workcenter ORDER BY event_time), MINUTE) AS gap_min
FROM voxdatalake.PlexOps.ao_messages_dedup
WHERE event_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 DAY)
QUALIFY gap_min > 20 ORDER BY gap_min DESC
```

**5. Are the times right?** Compare one stop with the clock on the floor. A difference of exactly 6 or 7 hours means the time zone setting is wrong.

## Known limits

- **Silence looks like the last status.** If A&O stops sending overnight, a machine that was running shows as running all night. In the made-up data this gave 22-hour "running" periods. Closing a period after several missed messages isn't built.
- **The same job loaded twice shares one row.** Counts per job are grouped by machine and job. With running totals, a second run of the same job replaces the first one's count.
- **Rows can't be fixed on the page.** Messages already stored under a wrong setting keep that reading. The original text is in `payload`, so they can be reprocessed, but no tool for that exists yet.
- **No alert when A&O goes quiet.** The page shows "late", but nobody gets an email. A watchdog check is planned for after the first real messages.

<details><summary>Check yourself: a line shows "running" from 2 PM until 6 AM. Is that real?</summary>

Probably not. Run check 4 for that machine. If no messages arrived in between, A&O or the connection was silent, and the period only stretched to the next message.

</details>
