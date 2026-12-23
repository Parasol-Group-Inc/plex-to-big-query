# A&O machine data: handoff (start here)

Written 2026-12-23 for the next session in this workspace. Folder `~/ptbq-ao`, branch `dev-ao`,
project id `ao` in the projects hub (tag prompts `[project: ao]`). Plex ETL work stays in its own
folders; this branch carries only A&O files plus shared docs (the repo hooks check it).

## What this is

Conperio's A&O (Mach2 screens, pre-weigh scales) keeps Vox machine data on its own server; it
never reaches Plex. We built the endpoint A&O will POST to (`deploy/ao_ingest/`), which stores
messages in BigQuery and rebuilds status periods and OEE in views. Everything Conperio may still
decide is a versioned setting on `/admin`, not code. Full reference: [AO_INGEST.md](AO_INGEST.md).
OPEN_ITEMS D50.

## State on 2026-12-23

- **Code:** on `main` (PR #220 on 12-17, PR #221 on 12-22, merge 45225de). `dev-ao` starts there.
- **Test copy:** Cloud Run `ao-ingest-test`, tables in `voxdatalake.sandbox`, secrets
  `ao-ingest-test-keys` / `ao-ingest-test-admin-keys`. Behind Google sign-in (IAP) for Emilio and
  Jennilyn only; scales to zero. URL https://ao-ingest-test-ejmfpdpiga-uc.a.run.app/admin.
  Holds 5 made-up days (12-14 to 12-18, 898 messages), one per possible answer; settings back to
  defaults (v8).
- **Production `ao-ingest`:** not deployed, by design. It waits on Gerard's answers.
- **Conperio:** Emilio's 12-17 reply ("Weigh Scales" thread) asked Gerard Lucas 7 questions. No
  answer as of 12-21. Conperio does no extra work until the open quote is settled (ControlM).

## To do, in order

1. **Done 12-23:** records for the 12-22 merge (pending sheet, work log, D50).
2. **Done 12-23:** admin key. The log shows 3 refusals by the app on 12-22 (16:22-16:23 MT), then a sign-in at 16:24:
   a wrong copy, not a broken key. Copy it with
   `gcloud secrets versions access latest --secret=ao-ingest-test-admin-keys --project=voxdatalake --configuration=default | pbcopy`.
   Do not print the key into the chat.
3. **Done 12-23:** both guides, in [ao_guides/](ao_guides/README.md). Emilio shares the walkthrough with Jennilyn.
4. **Redeploy the test copy** (`./deploy/ao_ingest/deploy.sh --test`, Emilio approves first): it carries the fix that
   lets a change to the downtime reasons be saved.
5. **When Gerard answers:** set the answers on the test `/admin`, try them on made-up data, then
   deploy production from `main` (`./deploy/ao_ingest/deploy.sh` as claude-operator, no IAP),
   an owner makes it public (allUsers invoker; claude-operator cannot set IAM), send Gerard the URL
   and "Spec for Conperio" with the key privately, and schedule the call.

## Things that bite

- `claude-operator` deploys and writes but cannot set IAM: `deploy.sh` prints those commands for
  Emilio to paste.
- With IAP on, service-account tokens are refused, so `scripts/ao_fake_sender.py` cannot reach
  the test copy. To send more made-up data, turn IAP off briefly or run locally (`AO_STORE=file`).
- The last status of a day stays open until the next message (seen as 22 h "running" overnight in
  one-shift made-up data). Real A&O sends on a timer; a cap after missed ticks is not built.
- Tests: `python -m pytest tests/test_ao_ingest.py` (needs flask and pytest; 31 pass).
- Repo rules still hold: CHANGELOG entry with each behavior change, stage files by name, never
  `--no-verify`, Claude never merges PRs. Each answer goes to the work log and the `ao` hub log.
