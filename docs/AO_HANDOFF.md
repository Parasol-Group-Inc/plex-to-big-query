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

1. **Records for the 12-22 merge** (not done yet):
   - pending sheet (https://claude.ai/artifact/JmMP466gtwVUdv85HmSAWp): mark `plex-ao-test-public`
     (IAP grants, Emilio pasted them) and `plex-pr221-docs` Done; update the D50 row;
   - work log "Plex ETL work log": tick the IAP-grants and "merge the A&O work to main" items in
     "Waiting on you", add a row;
   - OPEN_ITEMS D50: it still says the 12-21 work is "on dev, not on main"; it merged 12-22.
2. **Admin key:** Emilio said it was not working. Get the exact message under the box.
   "missing or wrong admin key" comes from the app (key copied wrong, often a trailing `%` from
   zsh); a plain "wrong key" / non-JSON 401 comes from IAP (reload and sign in again). Copy it with
   `gcloud secrets versions access latest --secret=ao-ingest-test-admin-keys --project=voxdatalake --configuration=default | pbcopy`.
   Do not print the key into the chat.
3. **Jennilyn's walkthrough** (for her, plain words): what A&O sends, opening the test page, each
   tab (Settings, Try a message, Spec for Conperio, What arrived, Versions), the 7 questions and
   what each setting changes, where the figures land in BigQuery.
4. **Emilio's study guide** (owner's course): message flow, code tour (`app.py`, `ingest.py`,
   `settings.py`, `schema.sql`, `admin.html`), changing and rolling back settings, `deploy.sh`
   test vs prod, the fake sender, checks after the first real messages.
   Both as markdown in the repo, built into artifact pages the way `docs/picking_audit_site/` and
   `docs/picking_course/` are; then add the links to project `ao` in `~/project-tracker/data.py`.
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
- Tests: `python -m pytest tests/test_ao_ingest.py` (needs flask and pytest; 30 pass).
- Repo rules still hold: CHANGELOG entry with each behavior change, stage files by name, never
  `--no-verify`, Claude never merges PRs. Each answer goes to the work log and the `ao` hub log.
