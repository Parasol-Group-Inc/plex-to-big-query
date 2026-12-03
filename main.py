import os
import re
import decimal
import hashlib
import json
import logging
import threading
import uuid
from datetime import date, datetime, time, timedelta, timezone
from time import monotonic, sleep
from typing import List, Optional
from zoneinfo import ZoneInfo

import pyodbc
import pandas as pd
import yaml
from google.api_core import exceptions as gcp_exceptions
from google.cloud import bigquery, secretmanager, storage

from email_utils import send_digest, send_report, send_screens_alert, send_stale_alert

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────
OUTPUT_MODE      = os.environ.get("OUTPUT_MODE", "bigquery").lower()  # "local" | "bigquery"
OUTPUT_DIR       = os.environ.get("OUTPUT_DIR", "/output")

GCP_PROJECT      = os.environ.get("GCP_PROJECT", "")
BQ_DATASET       = os.environ.get("BQ_DATASET", "")
BQ_TABLE         = os.environ.get("BQ_TABLE", "plex_extract")
PLEX_DSN         = os.environ.get("PLEX_DSN", "PlexProduction")
PLEX_HOST        = os.environ.get("PLEX_HOST", "")
PLEX_PORT        = os.environ.get("PLEX_PORT", "19995")
PLEX_SERVER_DS   = os.environ.get("PLEX_SERVER_DATASOURCE", "ReportDataSource")
METADATA_TABLE   = os.environ.get("METADATA_TABLE", "sync_metadata")
BACKFILL_MINUTES = int(os.environ.get("BACKFILL_MINUTES", "5"))

SECRET_USER      = os.environ.get("SECRET_ODBC_USER",    "plex-odbc-user")
SECRET_PASSWORD  = os.environ.get("SECRET_ODBC_PASSWORD", "plex-odbc-password")
SECRET_COMPANY   = os.environ.get("SECRET_COMPANY_CODE",  "plex-company-code")
SECRET_SENDGRID  = os.environ.get("SECRET_SENDGRID_KEY",  "sendgrid-api-key")
SECRET_TOKEN     = os.environ.get("SECRET_ACCESS_TOKEN",  "plex-access-token")

# GCS path to a report config YAML (gs://bucket/path or a local file path).
# When set, the job runs all extractions defined in the YAML instead of the
# single-view PLEX_VIEW env var.  Leave empty for legacy single-view mode.
REPORT_CONFIG_GCS_PATH = os.environ.get("REPORT_CONFIG_GCS_PATH", "")

# How this run was started. Set as an env override by whatever triggers the job:
#   scheduled  (default) a plain Cloud Scheduler fire, or a run started by hand.
#              Full run. A report with an EXPLICIT `probe: {queries: ...}` block
#              (label_design, hourly) still probes and may skip.
#   probe      started by the ETL dispatcher (deploy/etl_dispatcher/) at a probe
#              time from `etl_schedule`. Probes first and skips the extraction
#              when nothing it can see has changed since the last clean run.
#   full       started by the dispatcher at a full-run time (the 4 AM safety
#              net). Never skips, but still records the probe fingerprint so
#              the next probe compares against this run.
#   retry      the legacy 9:45 PM retry scheduler (test jobs only since the
#              probe rollout). Re-runs only if today's scheduled run failed.
# See docs/PROBE_BUILD_PLAN.md and docs/OPERATIONS.md.
RUN_MODE          = os.environ.get("RUN_MODE", "scheduled").lower()
JOB_RUN_LOG_TABLE = os.environ.get("JOB_RUN_LOG_TABLE", "job_run_log")

# Set by the dispatcher alongside RUN_MODE. When present, the run writes its
# outcome back onto that dispatch row, which is how the dispatcher knows a run
# failed and owes it one follow-up probe 15 minutes later.
DISPATCH_ID        = os.environ.get("DISPATCH_ID", "")
DISPATCH_LOG_TABLE = os.environ.get("DISPATCH_LOG_TABLE", "etl_dispatch_log")  # "dataset.table" or "table"

# The dispatcher's Plex outage breaker, for a run it did NOT start (2026-10-27).
# Label Design runs every 15 minutes from its own Cloud Scheduler, so while the
# dispatcher held every other job through a Plex outage, Label Design kept
# connecting and failing (18 failed runs, 10-22 to 10-27). Set to the
# dispatcher's log ("PlexOps.etl_dispatch_log") and such a run reads the
# breaker first: while it is open the run ends as a silent `skipped` without
# calling Plex. The next run after a canary connects catches up, so it needs
# no recovery run. Empty (the default) turns the check off.
OUTAGE_BREAKER_TABLE = os.environ.get("OUTAGE_BREAKER_TABLE", "")

# Emails show times in this zone, and the subject's date is this zone's date —
# an 11 PM Mountain run would otherwise land in the next day's UTC thread.
REPORT_TIME_ZONE  = os.environ.get("REPORT_TIME_ZONE", "America/Denver")

# "always" (default) or "on_error" — a pipeline that runs hourly behind a
# change probe (see below) would otherwise mail on every run that found
# something. With "on_error" the run email is sent only for a partial or
# failed run; a clean run is recorded in `job_run_log` / `probe_log` instead.
EMAIL_MODE        = os.environ.get("EMAIL_MODE", "always").lower()

# Batch emails (2026-10-21). Jobs that run as a batch — the prod dispatcher's
# 1 PM / 6 PM / 11 PM probes and 4 AM full run, and the test cascade each
# night — mail only at the two ends: the FIRST job sends its own report (the
# batch has started), the LAST one sends one digest of every job in the batch,
# and the ones in between stay silent unless they fail or end partial. Every
# run is still recorded in `job_run_log`, which is what the digest reads.
#   EMAIL_ROLE  first | middle | last — the dispatcher sets it per run for prod
#               (from etl_schedule); Terraform sets it per test job. "only" is
#               a batch of one, "followup" the dispatcher's follow-up probe;
#               both mail their own report. Unset keeps EMAIL_MODE's behaviour.
#   BATCH_ID / BATCH_KIND  which batch this run belongs to, e.g.
#               "probe-1300-2026-10-21" / "probe-1300". The dispatcher sends
#               both; a test job with a role and no BATCH_ID falls in the night's
#               "nightly-<date>" batch.
EMAIL_ROLE        = os.environ.get("EMAIL_ROLE", "").lower()
BATCH_ID          = os.environ.get("BATCH_ID", "")
BATCH_KIND        = os.environ.get("BATCH_KIND", "")
BATCH_ROLES       = ("first", "middle", "last")
# How long the last job waits for the rest of its batch to log a result before
# sending the digest anyway (jobs still running are listed as "no result yet").
# Prod jobs start 4 minutes apart and the slowest takes about 7.
DIGEST_WAIT_SECONDS = int(os.environ.get("DIGEST_WAIT_SECONDS", "360"))
DIGEST_POLL_SECONDS = int(os.environ.get("DIGEST_POLL_SECONDS", "20"))
# A batch's expected members are the jobs that logged under its BATCH_KIND in
# this many days, so a new pipeline joins the digest after its first run.
DIGEST_LOOKBACK_DAYS = int(os.environ.get("DIGEST_LOOKBACK_DAYS", "7"))
# A batch the dispatcher assembles on the spot — the re-runs after a Plex outage
# (see deploy/etl_dispatcher/) — has no history to read its members from, so the
# dispatcher names them: space-separated job names.
BATCH_EXPECTED = os.environ.get("BATCH_EXPECTED", "").split()

# Health checks in every digest (2026-10-22). A job whose last clean run
# (success or no changes) is older than this is listed as stale. Prod runs at
# least every 9 hours; a test job once a night.
STALE_AFTER_HOURS = int(os.environ.get("STALE_AFTER_HOURS",
                                       "30" if BQ_DATASET.lower().endswith("test") else "12"))
# The commit this image was built from: the Dockerfile's GIT_SHA build arg,
# which Cloud Build sets. Logged on every job_run_log row, so the digest can
# name a job still running an old image.
BUILD_SHA = os.environ.get("GIT_SHA", "") or "unknown"

# A Cloud Run job to start after a run that extracted (2026-10-22). Label
# Design sets it to its Monday push, so new orders reach the board minutes
# after the probe sees them instead of at the next scheduled push. Unset
# everywhere else.
POST_RUN_JOB = os.environ.get("POST_RUN_JOB", "")
GCP_REGION   = os.environ.get("GCP_REGION", "us-central1")

# Plex ODBC connect (2026-10-22). The driver ignores pyodbc's own timeout: on
# the night of 2026-10-21 every connect hung about 3 minutes before Plex closed
# it. Each attempt gets a hard wall-clock deadline, and a refused or hung
# connect is tried CONNECT_ATTEMPTS times, CONNECT_BACKOFF_SECONDS apart
# (doubling), before the run fails.
CONNECT_DEADLINE_SECONDS = int(os.environ.get("CONNECT_DEADLINE_SECONDS", "60"))
CONNECT_ATTEMPTS         = int(os.environ.get("CONNECT_ATTEMPTS", "3"))
CONNECT_BACKOFF_SECONDS  = int(os.environ.get("CONNECT_BACKOFF_SECONDS", "20"))

# BigQuery load deadlines (2026-10-27). The client's default timeout is None:
# a stuck upload waits forever. In the 6 PM Mountain batch of 2026-10-27 a
# 461-row load that normally takes 3 s took 8m43s and the next one never
# returned, so sales-orders hit its task timeout twice with Plex answering
# fine. UPLOAD is per HTTP request (the client retries connection errors
# itself; a read timeout reaches the one retry in write_to_bigquery). JOB caps
# the wait for the load job, which normally finishes in about 2 s.
BQ_UPLOAD_TIMEOUT_SECONDS = int(os.environ.get("BQ_UPLOAD_TIMEOUT_SECONDS", "120"))
BQ_LOAD_JOB_TIMEOUT_SECONDS = int(os.environ.get("BQ_LOAD_JOB_TIMEOUT_SECONDS", "300"))

# ── Legacy single-view config (used when REPORT_CONFIG_GCS_PATH is empty) ────
PLEX_VIEW     = os.environ.get("PLEX_VIEW",     "Part_v_Part")
PLEX_DATE_COL = os.environ.get("PLEX_DATE_COL", "")
PLEX_FILTER   = os.environ.get("PLEX_FILTER",   "WHERE Part_Type = 'Raw Materials'")


def _default_report_name() -> str:
    """
    Best-guess report name for the email subject when main() crashes before
    the YAML config is loaded (so the real report_name from the config is
    never set). Derives a readable name from the config filename rather than
    showing the raw gs:// URL as the subject.
    """
    if REPORT_CONFIG_GCS_PATH:
        filename = REPORT_CONFIG_GCS_PATH.rsplit("/", 1)[-1]
        return filename[:-len(".yaml")] if filename.endswith(".yaml") else filename
    return PLEX_VIEW


# ── Secret Manager ────────────────────────────────────────────────────────────
def get_secret(secret_name: str) -> str:
    """Fetch the latest version of a secret from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{GCP_PROJECT}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def local_odbc_env() -> tuple[str, str]:
    """(user, token) from the environment for local runs (.env via docker compose / --env-file).
    Prefers the company user gcp.odbc.vox (PLEX_GCP_ODBC_USER + PLEX_GCP_ODBC_USER_TOKEN, since
    2026-11-18) and only as a pair, so a user is never sent with another user's token; falls back
    to PLEX_ODBC_USER + PLEX_ACCESS_TOKEN. Cloud Run sets neither GCP name: there the user comes
    from Terraform and the token from Secret Manager. docs/PLEX_CREDENTIALS.md"""
    if os.environ.get("PLEX_GCP_ODBC_USER") and os.environ.get("PLEX_GCP_ODBC_USER_TOKEN"):
        return os.environ["PLEX_GCP_ODBC_USER"], os.environ["PLEX_GCP_ODBC_USER_TOKEN"]
    return os.environ.get("PLEX_ODBC_USER", ""), os.environ.get("PLEX_ACCESS_TOKEN", "")


def get_credential(direct_env: str, secret_name: str) -> str:
    """Return a direct env var value if set, otherwise fetch from Secret Manager."""
    direct = os.environ.get(direct_env)
    if direct:
        log.info(f"Using direct credential from {direct_env}.")
        return direct
    return get_secret(secret_name)


# ── GCS / report config ───────────────────────────────────────────────────────
def load_gcs_text(uri: str) -> str:
    """Download text from a GCS URI (gs://bucket/path) or a local file path."""
    if uri.startswith("gs://"):
        gcs = storage.Client()
        bucket_name, blob_path = uri[len("gs://"):].split("/", 1)
        return gcs.bucket(bucket_name).blob(blob_path).download_as_text()
    with open(uri) as f:
        return f.read()


def load_report_config(config_path: str) -> dict:
    """Load a report definition YAML from GCS or a local path."""
    log.info(f"Loading report config from {config_path}")
    text = load_gcs_text(config_path)
    config = yaml.safe_load(text)
    if not isinstance(config, dict):
        raise ValueError(
            f"Report config at {config_path} is not a valid YAML mapping "
            f"(got {type(config).__name__}). Check the file wasn't saved empty."
        )
    # Kept for the probe: a deployed change to this file must count as a change
    # even when Plex is quiet (OPEN_ITEMS L10). Not a YAML key anyone writes.
    config["_config_sha"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    n = len(config.get("extractions", []))
    log.info(f"Report '{config.get('report_name', 'unnamed')}' loaded: {n} extraction(s)")
    return config


# Rows per Plex call for an extraction that sets `page_key` (see query_plex_paged).
DEFAULT_PAGE_SIZE = int(os.environ.get("DEFAULT_PAGE_SIZE", "25000"))

# Guarded paged reads (2026-11-05, D28). From 2026-11-02 Plex prod answered
# some reads never, on small views as often as big ones (Sales_v_PO, ~500 rows,
# hung 18 times), and a hung read ran until Cloud Run killed the task with no
# outcome written. Every query a paged extraction sends (the count, each page,
# the single pull of a view that fits one page) now:
#   - asks the driver to stop after PLEX_QUERY_TIMEOUT_SECONDS
#     (SQL_ATTR_QUERY_TIMEOUT via pyodbc's conn.timeout), and is abandoned on a
#     wall clock PLEX_QUERY_GRACE_SECONDS later whether the driver honours it
#     or not. A healthy 25,000-row page takes 1-2 s (part-lot, 2026-10-30);
#   - on a hang, a reset session (08xxx) or a driver timeout (HYTxx), reconnects
#     and sends the SAME page again, up to PLEX_PAGE_ATTEMPTS times,
#     PLEX_PAGE_BACKOFF_SECONDS apart (doubling). Rows already fetched are kept,
#     so the pull resumes from the last key instead of starting over;
#   - after PLEX_MAX_HUNG_QUERIES hangs in one run, sends nothing more on the
#     guarded path: the remaining paged extractions fail at once, and the run
#     ends partial with its outcome written instead of being killed.
# Unpaged extractions (no page_key) are unchanged.
PLEX_QUERY_TIMEOUT_SECONDS = int(os.environ.get("PLEX_QUERY_TIMEOUT_SECONDS", "120"))
PLEX_QUERY_GRACE_SECONDS   = int(os.environ.get("PLEX_QUERY_GRACE_SECONDS", "30"))
PLEX_PAGE_ATTEMPTS         = int(os.environ.get("PLEX_PAGE_ATTEMPTS", "3"))
PLEX_PAGE_BACKOFF_SECONDS  = int(os.environ.get("PLEX_PAGE_BACKOFF_SECONDS", "10"))
PLEX_MAX_HUNG_QUERIES      = int(os.environ.get("PLEX_MAX_HUNG_QUERIES", "4"))

# Plex view / column names: letters, digits, underscores only.
_PLEX_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_]+$")


def validate_extraction(extraction: dict) -> str:
    """
    Validate one extraction entry from the report YAML before its values are
    interpolated into SQL. Returns an error message, or "" if valid.

    The YAML lives in GCS and is editable outside code review, so treat it as
    an untrusted boundary: identifiers must be plain identifiers, and the
    free-text filter may not contain statement separators or comment markers.
    """
    view  = extraction.get("plex_view", "")
    table = extraction.get("bq_table", "")
    filt  = extraction.get("filter", "") or ""
    date_col = extraction.get("date_col", "") or ""

    if not view or not table:
        return f"extraction entry missing required key(s) plex_view/bq_table: {extraction}"
    if not _PLEX_IDENTIFIER_RE.match(view):
        return f"plex_view '{view}' is not a valid identifier (letters/digits/_ only)"
    if not _PLEX_IDENTIFIER_RE.match(table):
        return f"bq_table '{table}' is not a valid identifier (letters/digits/_ only)"
    if date_col and not _PLEX_IDENTIFIER_RE.match(date_col):
        return f"date_col '{date_col}' is not a valid identifier (letters/digits/_ only)"
    if any(tok in filt for tok in (";", "--", "/*")):
        return f"filter for '{view}' contains a forbidden token (; -- /*): {filt}"
    page_key = extraction.get("page_key", "") or ""
    if page_key:
        if not _PLEX_IDENTIFIER_RE.match(page_key):
            return f"page_key '{page_key}' for '{view}' is not a valid identifier"
        size = extraction.get("page_size", DEFAULT_PAGE_SIZE)
        if not isinstance(size, int) or isinstance(size, bool) or not 100 <= size <= 1_000_000:
            return f"page_size for '{view}' must be an integer between 100 and 1,000,000, got {size!r}"
        if filt and not re.match(r"(?i)^\s*WHERE\s", filt):
            return f"a paged extraction's filter must start with WHERE (it is combined with the page condition): {filt}"
        if re.search(r"(?i)\b(ORDER|GROUP)\s+BY\b", filt):
            return f"a paged extraction's filter may not contain ORDER BY / GROUP BY (paging adds its own): {filt}"
        # date_col may stay (2026-11-05): a paged pull orders by page_key, so
        # date_col then only sets the max_modified_at watermark in sync_metadata.
    return ""


def bq_view_configs(config: dict) -> list:
    """
    Normalize a report's bq_view entry to a list.

    Most reports define a single mapping (`bq_view: {name: ..., sql_file: ...}`).
    A report may also define a list of mappings when it needs to create more
    than one view from the same extraction run — e.g. a detail view and a
    separate aggregated rollup over the same raw tables. Missing entirely
    returns an empty list rather than erroring, since extractions-only
    reports (no view) are valid.
    """
    raw = config.get("bq_view")
    if raw is None:
        return []
    return raw if isinstance(raw, list) else [raw]


def validate_bq_view(view_cfg) -> str:
    """
    Validate one bq_view entry before its name is interpolated into DDL and
    its SQL is loaded. Returns an error message, or "" if valid.

    Same untrusted-YAML-boundary rationale as validate_extraction: the config
    lives in GCS and is editable outside code review, and `name` is
    interpolated directly into `CREATE OR REPLACE VIEW` DDL.
    """
    if not isinstance(view_cfg, dict):
        return f"bq_view entry is not a mapping: {view_cfg!r}"
    name     = view_cfg.get("name", "")
    sql      = view_cfg.get("sql", "")
    sql_file = view_cfg.get("sql_file", "")
    if not name:
        return f"bq_view entry missing required key 'name': {view_cfg}"
    if not _PLEX_IDENTIFIER_RE.match(name):
        return f"bq_view name '{name}' is not a valid identifier (letters/digits/_ only)"
    if not sql and not sql_file:
        return f"bq_view '{name}' has neither 'sql' nor 'sql_file'"
    return ""


# ── Change probe ──────────────────────────────────────────────────────────────
# A report may declare a probe: a handful of tiny Plex queries whose combined
# result fingerprints everything this report could turn into output. When that
# fingerprint matches the one stored by the last run that finished clean, the
# extraction is skipped: nothing in Plex that this report reads has moved.
#
# Two kinds (see docs/PROBE_BUILD_PLAN.md):
#
#   EXPLICIT  `probe: {queries: [...]}` — hand-written queries, used by
#             label_design to watch only the releases in Label Design status.
#             Probes on every scheduled run (hourly).
#
#   AUTO      `probe_mode: auto` — one aggregate query per extraction:
#                 SELECT COUNT(*), MAX(<col>), ... FROM <view> <filter>
#             where the MAX columns come from the extraction's own
#             `probe: [Update_Date, PO_Line_Key]` list (a change date and/or
#             the view's key; generated by scripts/generate_probe_columns.py).
#             An extraction with no list still contributes COUNT(*). Plex runs
#             these on its side: 0.2-0.5 s per table, measured 2026-10-19 (a
#             235,550-row table counts in 0.27 s against 6.5 s to pull it).
#             Probes only when the dispatcher starts the run with RUN_MODE=probe.
#
# Both kinds also fingerprint the report's own YAML and SQL files, so a
# deployed config/SQL change always runs in full (OPEN_ITEMS L10: a SQL-only
# deploy used to sit unapplied for as long as Plex stayed quiet).
#
# KNOWN LIMIT of AUTO: an edit to an existing row on a view with no change date
# keeps the same count and keys, so the probe cannot see it. That is what the
# daily 4 AM `full` run is for — such an edit is at most a day late.
#
# FAIL OPEN. Any trouble evaluating the probe — bad config, a query that errors,
# a bind that resolves to nothing, an unreadable probe log — runs the full
# extraction. A probe may never be the reason a real change is missed.
#
# THE FINGERPRINT IS STORED ONLY AFTER A CLEAN RUN (in run_and_report). A failed
# or partial run leaves the last applied fingerprint untouched, so the next
# probe still sees a difference and runs again: the probe IS the retry, which is
# why probe-driven pipelines have no `-retry` scheduler. When the fingerprint did
# NOT move (a full run failed on unchanged data), last_run_unclean() turns the
# skip off, so the retry still happens.
PROBE_LOG_TABLE = os.environ.get("PROBE_LOG_TABLE", "probe_log")
_PROBE_BIND_RE  = re.compile(r"^\d+$")
# An auto-probe column: `Update_Date` -> MAX(Update_Date), `sum:Ideal_Rate` ->
# SUM(Ideal_Rate). SUM is what makes an EDIT visible on a view with no change
# date: a run rate typed over keeps the count and the keys but moves the sum.
_PROBE_COLUMN_RE = re.compile(r"^(sum:)?[A-Za-z0-9_]+$")
_CONFIG_SNAPSHOT_KEY = "(config + SQL)"
# Identifier-like columns (`Part_Key`, `PO_No`, `Customer_Id`, a bare `Key`)
# hold large integers that overflow Plex's 32-bit SUM; they belong in MAX().
_PROBE_KEYLIKE_RE = re.compile(r"(?i)(^|_)(key|no|id|number)$")


class ProbeInconclusive(Exception):
    """The probe could not be evaluated — run the full extraction."""


def probe_kind(config: dict) -> str:
    """'explicit', 'auto', or '' when the report has no probe.

    AUTO is `probe_mode: auto`, deliberately NOT `probe: auto`: images built
    before 2026-10-19 treat any truthy `probe:` as an explicit block and crash
    on a string, so a YAML deployed ahead of (or after a rollback of) the image
    would fail every nightly job. Older images ignore `probe_mode` entirely."""
    if config.get("probe_mode") == "auto":
        return "auto"
    probe = config.get("probe")
    if isinstance(probe, dict) and probe.get("queries"):
        return "explicit"
    return ""


def probe_may_skip(kind: str, run_mode: str) -> bool:
    """Whether an unchanged fingerprint is allowed to skip this run.

    `full` never skips. An explicit probe (label_design) skips on its normal
    scheduled runs and on dispatcher probe runs. An auto probe skips only when
    the dispatcher asked for a probe; a plain scheduled or hand-started run of
    a nightly pipeline is a full run, exactly as before the probe existed."""
    if run_mode == "probe":
        return True
    return kind == "explicit" and run_mode == "scheduled"


def validate_probe_query(q) -> str:
    """Validate one `probe.queries` entry. Returns an error message, or ""."""
    if not isinstance(q, dict):
        return f"probe query is not a mapping: {q!r}"
    view = q.get("plex_view", "") or ""
    cols = q.get("columns", [])
    filt = q.get("filter", "") or ""
    bind = q.get("bind", "") or ""
    if not _PLEX_IDENTIFIER_RE.match(view):
        return f"probe plex_view '{view}' is not a valid identifier (letters/digits/_ only)"
    if not cols or not isinstance(cols, list):
        return f"probe query for '{view}' needs a non-empty 'columns' list"
    for c in cols:
        if not isinstance(c, str) or not _PLEX_IDENTIFIER_RE.match(c):
            return f"probe column '{c}' for '{view}' is not a valid identifier"
    if bind and (not _PLEX_IDENTIFIER_RE.match(bind) or len(cols) != 1):
        return f"probe query for '{view}' has 'bind: {bind}' but not exactly one column"
    if any(tok in filt for tok in (";", "--", "/*")):
        return f"probe filter for '{view}' contains a forbidden token (; -- /*): {filt}"
    return ""


def _probe_fetch(conn, sql: str, view: str) -> list:
    log.info(f"Probe: {sql}")
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        return cursor.fetchall()
    except Exception as exc:
        raise ProbeInconclusive(f"probe query on '{view}' failed: {exc}")
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass


def _cell(v) -> str:
    return "" if v is None else str(v).strip()


def _explicit_probe_parts(conn, config: dict) -> dict:
    """label_design's hand-written queries -> {"view(cols)": "count:hash"}."""
    binds, parts = {}, {}
    for n, q in enumerate(config["probe"]["queries"], start=1):
        problem = validate_probe_query(q)
        if problem:
            raise ProbeInconclusive(problem)
        view = q["plex_view"]
        cols = q["columns"]
        filt = (q.get("filter", "") or "").strip()
        if filt:
            try:
                filt = filt.format(**binds)
            except (KeyError, IndexError, ValueError) as exc:
                raise ProbeInconclusive(f"probe filter for '{view}' has a bad placeholder: {exc!r}")
        select = ", ".join(f"t.{c}" for c in cols)
        sql = f"SELECT {select} FROM {view} AS t" + (f" {filt}" if filt else "")
        rows = _probe_fetch(conn, sql, view)
        # Sorted, so the fingerprint is about the SET of keys and not the order
        # Plex happened to return them in. A line entering that set changes the
        # fingerprint; so does one leaving it, which costs one needless run and
        # no correctness.
        values = sorted("|".join(_cell(v) for v in row) for row in rows)
        digest = hashlib.sha256(";".join(values).encode("utf-8")).hexdigest()[:12]
        # Numbered: two queries on the same view and columns (different
        # filters) must not overwrite each other and drop out of the fingerprint.
        parts[f"{n}. {view}({','.join(cols)})"] = f"{len(values)} rows:{digest}"
        if q.get("bind"):
            keys = [v for v in values if _PROBE_BIND_RE.match(v)]
            if not keys or len(keys) != len(values):
                raise ProbeInconclusive(
                    f"probe bind '{q['bind']}' on '{view}' resolved to {len(values)} value(s) of "
                    f"which {len(keys)} are integers — refusing to build a filter from that"
                )
            binds[q["bind"]] = ",".join(keys)
    return parts


def _auto_probe_parts(conn, config: dict) -> dict:
    """One aggregate per extraction -> {bq_table: "count|max1|max2"}.

    Keyed by bq_table, not view: one view can feed two tables under different
    filters. An invalid extraction entry is the extraction loop's problem to
    report; here it only means the probe cannot vouch for the run."""
    parts = {}
    for extraction in config.get("extractions", []):
        problem = validate_extraction(extraction)
        if problem:
            raise ProbeInconclusive(f"cannot probe an invalid extraction: {problem}")
        view = extraction["plex_view"]
        cols = extraction.get("probe") or []
        if not isinstance(cols, list) or not all(isinstance(c, str) and _PROBE_COLUMN_RE.match(c) for c in cols):
            raise ProbeInconclusive(
                f"probe column list for '{view}' must be identifiers or sum:<identifier>: {cols!r}")
        keys_summed = [c for c in cols if c.startswith("sum:") and _PROBE_KEYLIKE_RE.search(c[4:])]
        if keys_summed:
            # Plex sums integers in 32 bits: SUM(Workcenter_Key) over 65k rows
            # (~5.6 billion) fails the whole query (measured 2026-10-19). Key
            # columns belong in MAX(); SUM is for rates, quantities, lead times.
            raise ProbeInconclusive(f"probe for '{view}' sums key column(s) {keys_summed} — "
                                    f"they overflow Plex's 32-bit SUM; use MAX instead")
        filt = (extraction.get("filter", "") or "").strip()
        select = "COUNT(*)" + "".join(
            f", SUM({c[4:]})" if c.startswith("sum:") else f", MAX({c})" for c in cols)
        # Same view and filter as query_plex(), unaliased, so the probe counts
        # exactly the rows the extraction would pull.
        sql = f"SELECT {select} FROM {view}" + (f" {filt}" if filt else "")
        rows = _probe_fetch(conn, sql, view)
        if len(rows) != 1:
            raise ProbeInconclusive(f"probe aggregate on '{view}' returned {len(rows)} rows, expected 1")
        # Floats rounded to 4 places: a SUM over unordered rows can differ in its
        # last bits between runs, which would read as a change on every probe.
        parts[extraction["bq_table"]] = "|".join(
            f"{v:.4f}" if isinstance(v, float) else _cell(v) for v in rows[0])
    if not parts:
        raise ProbeInconclusive("probe_mode: auto, but the report has no extractions")
    return parts


def config_fingerprint(config: dict) -> str:
    """Hash of the report YAML plus every view's SQL, as deployed in GCS."""
    h = hashlib.sha256((config.get("_config_sha") or "").encode("utf-8"))
    for view_cfg in bq_view_configs(config):
        if not isinstance(view_cfg, dict):
            continue
        sql = view_cfg.get("sql", "") or ""
        if not sql and view_cfg.get("sql_file"):
            try:
                sql = load_gcs_text(view_cfg["sql_file"])
            except Exception as exc:
                raise ProbeInconclusive(f"cannot read view SQL {view_cfg['sql_file']}: {exc}")
        h.update(f"\n{view_cfg.get('name', '')}\n{sql}".encode("utf-8"))
    return h.hexdigest()[:16]


def run_probe(conn, config: dict) -> tuple:
    """Fingerprint everything this report's probe can see, or raise.

    Returns (fingerprint, snapshot). The snapshot maps each probed source to
    the short value it produced; diffing two snapshots names the tables that
    changed, which is what the run email reports."""
    kind = probe_kind(config)
    if kind == "explicit":
        snapshot = _explicit_probe_parts(conn, config)
    elif kind == "auto":
        snapshot = _auto_probe_parts(conn, config)
    else:
        raise ProbeInconclusive("no probe configured")
    snapshot[_CONFIG_SNAPSHOT_KEY] = config_fingerprint(config)
    canonical = "\n".join(f"{k}={snapshot[k]}" for k in sorted(snapshot))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32], snapshot


# 2026-11-12 (Emilio: big tables should not re-extract when they did not change). With an
# auto probe, a probe run that finds changes now re-extracts ONLY the tables whose probe value
# changed and keeps the rest as they are in BigQuery; the views are rebuilt as before. Measured
# 11-12: part_routing re-extracted all 18 tables 28 times in a week (~8.5 min each) while its
# big tables changed ~0.1% a day, because one small table (Part_v_Part) changes daily. Full
# runs (04:xx weekdays), a changed config, a first run and a run after a failed/partial one
# still extract everything, so anything a probe column cannot see is refreshed daily (Monday
# 04:xx after a weekend). PROBE_PER_TABLE=0 turns it off.
PROBE_PER_TABLE = os.environ.get("PROBE_PER_TABLE", "1") != "0"


def tables_to_extract(kind: str, may_skip: bool, previous_snapshot: Optional[dict],
                      changed: list) -> Optional[set]:
    """The bq_tables a probe run must re-extract, or None for all of them. Pure."""
    if not PROBE_PER_TABLE or kind != "auto" or not may_skip or not previous_snapshot:
        return None
    if _CONFIG_SNAPSHOT_KEY in changed:
        return None
    tables = {c for c in changed if c != _CONFIG_SNAPSHOT_KEY}
    return tables or None


def changed_sources(previous: Optional[dict], current: dict) -> list:
    """Names whose probe value differs from the last clean run, sorted.
    No previous snapshot (first run, or a row from before snapshots existed)
    means everything counts as changed."""
    if not previous:
        return sorted(current)
    return sorted(k for k in set(previous) | set(current) if previous.get(k) != current.get(k))


def ensure_probe_log_table(bq: bigquery.Client):
    """Create the probe log table if it doesn't exist yet, and add the
    `snapshot` column to a table created before it existed (label_design's,
    2026-10-01). One row per probe: what it saw, and whether the run behind it
    was allowed to advance it."""
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{PROBE_LOG_TABLE}"
    schema = [
        bigquery.SchemaField("report_name", "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("job_name",    "STRING"),
        bigquery.SchemaField("probed_at",   "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("fingerprint", "STRING",    mode="REQUIRED"),
        # skipped      — fingerprint unchanged, no extraction ran
        # applied      — a clean run followed; this is now the reference
        # failed       — a run followed and did not finish clean; NOT the reference
        # inconclusive — the probe could not be evaluated; a full run followed
        bigquery.SchemaField("outcome",     "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("detail",      "STRING"),
        # JSON {source: value} — what each table looked like (added 2026-10-19)
        bigquery.SchemaField("snapshot",    "STRING"),
        bigquery.SchemaField("run_mode",    "STRING"),
    ]
    try:
        table = bq.get_table(table_ref)
    except gcp_exceptions.NotFound:
        bq.create_table(bigquery.Table(table_ref, schema=schema))
        return
    have = {f.name for f in table.schema}
    missing = [f for f in schema if f.name not in have]
    if missing:
        table.schema = list(table.schema) + [
            bigquery.SchemaField(f.name, f.field_type, mode="NULLABLE") for f in missing]
        bq.update_table(table, ["schema"])


def last_applied_probe(bq: bigquery.Client, report_name: str) -> tuple:
    """(fingerprint, snapshot dict or None) of the last clean run, or (None, None)."""
    query = f"""
        SELECT fingerprint, snapshot
        FROM `{GCP_PROJECT}.{BQ_DATASET}.{PROBE_LOG_TABLE}`
        WHERE report_name = @report_name
          AND outcome = 'applied'
        ORDER BY probed_at DESC
        LIMIT 1
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("report_name", "STRING", report_name)]
    )
    rows = list(bq.query(query, job_config=job_config).result())
    if not rows:
        return None, None
    snapshot = None
    if rows[0].snapshot:
        try:
            snapshot = json.loads(rows[0].snapshot)
        except ValueError:
            snapshot = None
    return rows[0].fingerprint, snapshot


# "No new data" (2026-11-05). During the 11-04 outage Plex's ODBC sometimes
# answered, but with a copy frozen at 11-04 ~18:56 MT; those runs emailed a plain
# SUCCESS that read as "Plex is back". A run whose probe saw exactly the data of
# earlier probes now says since when, and while Plex has been failing to connect
# it is flagged NO NEW DATA in the email and the digest. Never fatal. Status
# stays `success`: the breaker and the dispatcher read it, and a connect that
# worked IS healthy evidence for them.
NO_NEW_DATA_PREFIX  = "No new data"
OUTAGE_NOTE_HOURS   = int(os.environ.get("OUTAGE_NOTE_HOURS", "6"))
OUTAGE_NOTE_MIN_FAILURES = 2   # the breaker's own threshold


def _data_parts(snapshot: Optional[dict]) -> dict:
    """A probe snapshot without its config entry: only what Plex returned."""
    return {k: v for k, v in (snapshot or {}).items() if k != _CONFIG_SNAPSHOT_KEY}


def data_unchanged_since(bq: bigquery.Client, report_name: str,
                         snapshot: dict) -> Optional[datetime]:
    """The earliest probe, in the unbroken run of newest probes, that saw the
    same Plex data as this one. None when the newest earlier probe saw something
    else (or none is on record). Probes with no snapshot (inconclusive ones) are
    passed over; a 30-day window keeps the read small."""
    current = _data_parts(snapshot)
    if not current:
        return None
    query = f"""
        SELECT probed_at, snapshot
        FROM `{GCP_PROJECT}.{BQ_DATASET}.{PROBE_LOG_TABLE}`
        WHERE report_name = @report_name AND snapshot IS NOT NULL
          AND probed_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
        ORDER BY probed_at DESC
        LIMIT 500
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("report_name", "STRING", report_name)])
    since = None
    for row in bq.query(query, job_config=job_config).result():
        try:
            seen = _data_parts(json.loads(row.snapshot))
        except ValueError:
            break
        if seen != current:
            break
        since = row.probed_at
    return since


def recent_connect_failures(bq: bigquery.Client, hours: int = OUTAGE_NOTE_HOURS) -> int:
    """How many runs failed to connect to Plex in the last `hours`, from the
    dispatcher's log (the breaker's evidence). 0 when this run has no access to
    that log: test jobs, and local runs."""
    table = OUTAGE_BREAKER_TABLE or (DISPATCH_LOG_TABLE if "." in DISPATCH_LOG_TABLE else "")
    if not table:
        return 0
    query = f"""
        SELECT COUNT(*) AS n
        FROM `{GCP_PROJECT}.{table}`
        WHERE finished_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @hours HOUR)
          AND outcome = 'failed'
          AND STARTS_WITH(IFNULL(detail, ''), 'ODBC connection failed')
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("hours", "INT64", hours)])
    return int(list(bq.query(query, job_config=job_config).result())[0].n)


def no_new_data_info(bq: bigquery.Client, report_name: str, snapshot: dict) -> dict:
    """Probe-info fields for a run whose Plex data matches earlier probes:
    {"unchanged_since": iso UTC, "unchanged_since_local": text,
     "connect_failures": n, "no_new_data": bool, "no_new_data_note": text}.
    Empty when the data is new or anything goes wrong."""
    try:
        since = data_unchanged_since(bq, report_name, snapshot)
        if since is None:
            return {}
        failures = recent_connect_failures(bq)
    except Exception:
        log.exception("No-new-data check failed; the run email will not mention it.")
        return {}
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    local = since.astimezone(ZoneInfo(REPORT_TIME_ZONE))
    when = local.strftime("%Y-%m-%d %H:%M ") + local.strftime("%Z")
    flagged = failures >= OUTAGE_NOTE_MIN_FAILURES
    # Careful wording: a table that rarely changes (supplier returns: unchanged
    # since 10-19) matches earlier probes in any week. During an outage that
    # means the run cannot show Plex is current, not that the copy is frozen.
    note = (f"{NO_NEW_DATA_PREFIX}: Plex returned the same data as at {when}, with "
            f"{failures} failed connect(s) in the last {OUTAGE_NOTE_HOURS} h; this run does not "
            f"show Plex is current (it may be a frozen copy)") if flagged else ""
    return {
        "unchanged_since":       since.isoformat(),
        "unchanged_since_local": when,
        "connect_failures":      failures,
        "connect_hours":         OUTAGE_NOTE_HOURS,
        "no_new_data":           flagged,
        "no_new_data_note":      note,
    }


def log_probe(bq: bigquery.Client, report_name: str, job_name: str,
              fingerprint: str, outcome: str, detail: str = "",
              snapshot: Optional[dict] = None):
    """Record what this probe saw. Never fatal — a lost row only means the next
    run can't match the fingerprint and extracts again, which is the safe way
    to be wrong."""
    row = [{
        "report_name": report_name,
        "job_name":    job_name,
        "probed_at":   datetime.now(timezone.utc).isoformat(),
        "fingerprint": fingerprint,
        "outcome":     outcome,
        "detail":      detail or None,
        "snapshot":    json.dumps(snapshot, sort_keys=True) if snapshot else None,
        "run_mode":    RUN_MODE,
    }]
    try:
        errors = bq.insert_rows_json(f"{GCP_PROJECT}.{BQ_DATASET}.{PROBE_LOG_TABLE}", row)
    except Exception as exc:
        log.warning(f"Failed to log probe result: {exc}")
        return
    if errors:
        log.warning(f"Failed to log probe result: {errors}")


def record_dispatch_outcome(status: str, detail: str = ""):
    """Write this run's outcome onto the dispatcher row that started it.

    Only for dispatcher-started runs (DISPATCH_ID set). The dispatcher reads it
    back to decide whether a failed run owes one follow-up probe 15 minutes
    later. DML, not streaming: the dispatcher inserted the row with DML too, and
    a streamed row could not be updated for up to 90 minutes. Never fatal — a
    missing outcome reads as 'still running' until the dispatcher's timeout,
    which then treats it as failed."""
    if not DISPATCH_ID or OUTPUT_MODE != "bigquery":
        return
    # The dispatcher passes "PlexOps.etl_dispatch_log": its tables live in their
    # own dataset, not in this job's PlexProd/PlexTest. A bare table name still
    # means this job's dataset.
    table = DISPATCH_LOG_TABLE if "." in DISPATCH_LOG_TABLE else f"{BQ_DATASET}.{DISPATCH_LOG_TABLE}"
    query = f"""
        UPDATE `{GCP_PROJECT}.{table}`
        SET outcome = @status, finished_at = CURRENT_TIMESTAMP(),
            execution_name = @execution, detail = @detail
        WHERE dispatch_id = @dispatch_id
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("status", "STRING", status),
        bigquery.ScalarQueryParameter("execution", "STRING", os.environ.get("CLOUD_RUN_EXECUTION", "")),
        bigquery.ScalarQueryParameter("detail", "STRING", (detail or "")[:1000] or None),
        bigquery.ScalarQueryParameter("dispatch_id", "STRING", DISPATCH_ID),
    ])
    # Two attempts: concurrent DML on the log can lose a serialization race,
    # and a lost outcome would read as "succeeded-unrecorded", costing a
    # partial run its follow-up.
    for attempt in (1, 2):
        try:
            bigquery.Client(project=GCP_PROJECT).query(query, job_config=job_config).result()
            return
        except Exception:
            log.exception(f"Failed to record dispatch outcome for {DISPATCH_ID} (attempt {attempt}).")


def outage_open_since(bq: bigquery.Client) -> Optional[str]:
    """When the dispatcher's Plex outage breaker opened, or None while it is
    closed. Same rule as outage_state() in deploy/etl_dispatcher/main.py: the
    newest 2 or more finished runs in the last day that say anything about
    Plex all failed to connect. A failed read returns None: one more connect
    attempt is better than a run held on a guess."""
    row = _breaker_streak(bq)
    return row.since if row and row.failures >= 2 else None


def _breaker_streak(bq: bigquery.Client):
    """The connect failures since the last run that reached Plex, as a row
    (failures, since), or None when the log cannot be read."""
    query = f"""
        WITH evidence AS (
          SELECT finished_at, outcome IN UNNEST(@healthy) AS up
          FROM `{GCP_PROJECT}.{OUTAGE_BREAKER_TABLE}`
          WHERE dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
            AND finished_at IS NOT NULL
            AND (outcome IN UNNEST(@healthy)
                 OR (outcome = 'failed' AND STARTS_WITH(IFNULL(detail, ''), 'ODBC connection failed'))))
        SELECT COUNT(*) AS failures, CAST(MIN(finished_at) AS STRING) AS since
        FROM evidence
        WHERE NOT up
          AND finished_at > IFNULL((SELECT MAX(finished_at) FROM evidence WHERE up), TIMESTAMP '1970-01-01')
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ArrayQueryParameter("healthy", "STRING",
                                     ["success", "partial", "skipped", "succeeded-unrecorded"]),
    ])
    try:
        return list(bq.query(query, job_config=job_config).result())[0]
    except Exception:
        log.exception("Outage breaker check failed; connecting anyway.")
        return None


def record_breaker_evidence(status: str, detail: str = ""):
    """Add this run's connect result to the dispatcher's breaker log, for a run
    the dispatcher did not start (audit A5, 2026-10-29).

    The breaker used to hear only from dispatcher runs, and none run between
    4 AM and 1 PM MT, so during a morning outage Label Design failed every 15
    minutes and the breaker never opened. Now a connect failure is written as
    an `external` row, which the dispatcher counts like any other failed
    connect but never follows up. A run that reached Plex is written only when
    the log shows failures since the last good run, so it closes a streak
    without adding a row every 15 minutes."""
    if not OUTAGE_BREAKER_TABLE or DISPATCH_ID or OUTPUT_MODE != "bigquery":
        return
    down = status == "failed" and (detail or "").startswith("ODBC connection failed")
    if not down and status not in ("success", "partial", "skipped"):
        return
    try:
        bq = bigquery.Client(project=GCP_PROJECT)
        if not down:
            streak = _breaker_streak(bq)
            if not streak or not streak.failures:
                return
        bq.query(f"""
            INSERT INTO `{GCP_PROJECT}.{OUTAGE_BREAKER_TABLE}`
              (dispatch_id, job_name, mode, reason, dispatched_at, outcome, finished_at, detail)
            VALUES (@id, @job, 'probe', 'external', CURRENT_TIMESTAMP(), @status, CURRENT_TIMESTAMP(), @detail)
        """, job_config=bigquery.QueryJobConfig(query_parameters=[
            bigquery.ScalarQueryParameter("id", "STRING", "ext-" + uuid.uuid4().hex[:12]),
            bigquery.ScalarQueryParameter("job", "STRING", os.environ.get("CLOUD_RUN_JOB", "")),
            bigquery.ScalarQueryParameter("status", "STRING", status),
            bigquery.ScalarQueryParameter("detail", "STRING", (detail or "")[:1000] or None),
        ])).result()
    except Exception:
        log.exception("Failed to record breaker evidence.")


# ── "Start the live screens" alert (2026-11-09) ───────────────────────────────
# During the 11-04 → 11-08 ODBC outage the breaker mailed once, at its start,
# and the outage then looked like every other short one. The Plex screens
# stopgap (docs/PLEX_SCREEN_EXTRACTION.md) was started a day later, by hand. Now
# a prod run that fails to connect checks the dispatcher's log: when ODBC has
# failed in EVERY one of the last SCREENS_ALERT_HOURS hours and fewer than
# SCREENS_ALERT_MAX_UP_SHARE of the runs reached Plex, it sends one distinct
# email saying to start the screens task. Backtest on the log (10-20 → 11-09):
# fires 10-25 18:05 MT and 11-04 17:20 MT, never on a normal day. A flapping
# outage counts (a canary that connects now and then does not reset it), which
# is why this is a share and not "the breaker has been open for 6 h": on 11-06
# the breaker closed several times a day while almost every run failed.
# The alert is written to the dispatch log as an inert row (reason
# 'screens-alert', outcome 'alert': no Plex evidence, no follow-up, never busy),
# and repeats at most every SCREENS_ALERT_REPEAT_HOURS. It is skipped while the
# screens are already loading (live_order_releases loaded in the last 2 h).
SCREENS_ALERT_HOURS = int(os.environ.get("SCREENS_ALERT_HOURS", "6"))
SCREENS_ALERT_MAX_UP_SHARE = float(os.environ.get("SCREENS_ALERT_MAX_UP_SHARE", "0.25"))
SCREENS_ALERT_REPEAT_HOURS = int(os.environ.get("SCREENS_ALERT_REPEAT_HOURS", "24"))
SCREENS_FRESH_HOURS = 2
# The same "bad" as PlexOps.odbc_health (Terraform), minus "still open after 2 h".
_ODBC_BAD_SQL = """(outcome IN ('held-outage', 'lost')
      OR (outcome = 'failed'
          AND (STARTS_WITH(IFNULL(detail, ''), 'ODBC connection failed')
               OR STARTS_WITH(IFNULL(detail, ''), 'execution failed or was cancelled'))))"""
_ODBC_UP = ("success", "partial", "skipped", "succeeded-unrecorded")


def _screens_in_use(bq) -> bool:
    """Has the hourly screens job (plex-live-screens, 2026-11-10) switched any
    report to the screens? Until 11-10 this was "live_order_releases loaded in the
    last 2 h"; now that the job loads the live tables only when ODBC is behind,
    PlexOps.live_source is the honest answer. Since 2026-11-11 Label Design always
    takes the lines ODBC lacks from the screens, but every other report still reads
    ODBC, so Label Design never silences the ODBC alerts (11-11: it silenced the stale
    alert while ODBC was 17 h frozen). Only a whole group on the screens does, and none
    is since revenue stopped switching. False when it cannot tell."""
    try:
        return bool(list(bq.query(
            f"SELECT LOGICAL_OR(use_live AND odbc_behind AND report_group != 'label_design') AS u "
            f"FROM `{GCP_PROJECT}.PlexOps.live_source`").result())[0].u)
    except Exception:
        return False


def screens_alert_due(events, now, hours: int = SCREENS_ALERT_HOURS,
                      max_up_share: float = SCREENS_ALERT_MAX_UP_SHARE) -> Optional[dict]:
    """Whether ODBC has been failing long enough to start the Plex screens.

    events: (time, up) pairs from the dispatch log, up = the run reached Plex.
    Due when, within the last `hours`, every hour (counted back from now) holds
    at least one failure and fewer than max_up_share of the events are up.
    Returns {"downs", "ups", "first_down"} when due, else None."""
    window = [(t, up) for t, up in events if now - timedelta(hours=hours) < t <= now]
    downs = [t for t, up in window if not up]
    ups = len(window) - len(downs)
    hours_with_failures = {int((now - t).total_seconds() // 3600) for t in downs}
    if len(hours_with_failures) < hours or ups >= max_up_share * len(window):
        return None
    return {"downs": len(downs), "ups": ups, "first_down": min(downs)}


def maybe_send_screens_alert(detail: str) -> bool:
    """After a prod run failed to connect: send the "start the live screens"
    email if screens_alert_due() and none went out recently. Never raises."""
    table = OUTAGE_BREAKER_TABLE or (DISPATCH_LOG_TABLE if "." in DISPATCH_LOG_TABLE else "")
    if (OUTPUT_MODE != "bigquery" or BQ_DATASET != "PlexProd" or not table
            or not (detail or "").startswith("ODBC connection failed")):
        return False
    try:
        bq = bigquery.Client(project=GCP_PROJECT)
        log_ref = f"`{GCP_PROJECT}.{table}`"
        up = bigquery.QueryJobConfig(query_parameters=[
            bigquery.ArrayQueryParameter("up", "STRING", list(_ODBC_UP))])
        recent = list(bq.query(f"""
            SELECT COUNT(*) AS n FROM {log_ref}
            WHERE reason = 'screens-alert'
              AND dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {SCREENS_ALERT_REPEAT_HOURS} HOUR)
        """).result())[0].n
        if recent:
            log.info("Live-screens alert already sent in the last %d h.", SCREENS_ALERT_REPEAT_HOURS)
            return False
        rows = list(bq.query(f"""
            SELECT COALESCE(finished_at, dispatched_at) AS t, outcome IN UNNEST(@up) AS up
            FROM {log_ref}
            WHERE dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {SCREENS_ALERT_HOURS + 3} HOUR)
              AND (outcome IN UNNEST(@up) OR {_ODBC_BAD_SQL})
        """, job_config=up).result())
        now = datetime.now(timezone.utc)
        stats = screens_alert_due([(r.t, r.up) for r in rows], now)
        if not stats:
            return False
        last_ok = list(bq.query(f"""
            SELECT MAX(finished_at) AS t FROM {log_ref}
            WHERE outcome IN UNNEST(@up) AND dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
        """, job_config=up).result())[0].t
        try:
            screens_at = list(bq.query(
                f"SELECT MAX(loaded_at) AS t FROM `{GCP_PROJECT}.PlexProd.live_order_releases`").result())[0].t
        except Exception:
            screens_at = None
        if _screens_in_use(bq):
            log.info("ODBC failing for %d h, but the screens job already switched reports to the screens; no alert.",
                     SCREENS_ALERT_HOURS)
            return False
        alert = {
            "hours": SCREENS_ALERT_HOURS, "downs": stats["downs"], "ups": stats["ups"],
            "first_down": stats["first_down"], "last_ok": last_ok, "screens_at": screens_at,
            "job_name": os.environ.get("CLOUD_RUN_JOB", ""), "detail": detail,
            "execution_name": os.environ.get("CLOUD_RUN_EXECUTION", ""),
            "gcp_project": GCP_PROJECT, "bq_dataset": BQ_DATASET,
        }
        sent = send_screens_alert(alert)
        bq.query(f"""
            INSERT INTO {log_ref}
              (dispatch_id, job_name, mode, reason, dispatched_at, outcome, finished_at, detail)
            VALUES (@id, @job, 'probe', 'screens-alert', CURRENT_TIMESTAMP(), 'alert', CURRENT_TIMESTAMP(), @detail)
        """, job_config=bigquery.QueryJobConfig(query_parameters=[
            bigquery.ScalarQueryParameter("id", "STRING", "alert-" + uuid.uuid4().hex[:12]),
            bigquery.ScalarQueryParameter("job", "STRING", alert["job_name"]),
            bigquery.ScalarQueryParameter("detail", "STRING",
                f"{'sent' if sent else 'not sent (email off)'}: {stats['downs']} failed, "
                f"{stats['ups']} reached Plex in {SCREENS_ALERT_HOURS} h"),
        ])).result()
        log.warning("ODBC failing for %d h: live-screens alert %s.", SCREENS_ALERT_HOURS,
                    "sent" if sent else "recorded, email off")
        return sent
    except Exception:
        log.exception("Live-screens alert check failed.")
        return False


# ── Stale ODBC data alert (2026-11-10) ────────────────────────────────────────
# On 11-10 Plex's prod ODBC kept answering logins and queries, but its data
# stopped at ~08:10 MT and caught up at ~12:50 MT. Every run "succeeded"; the
# Label Design probe saw no change for 4.5 h, so order 675 (Pending Fulfillment
# at 09:35) reached Monday only after a hand run at 12:58. The breaker and the
# screens alert above only see FAILED connects, so nothing noticed. Now every
# prod run asks Plex for the newest order update, production record and shipper
# (three tiny reads, filtered to the last 4 days) and logs how far behind the
# newest of them is. On a weekday between 09:00 and 17:00 MT, a lag of
# STALE_ALERT_MINUTES or more sends one "Plex ODBC data is stale" email a day
# (reason 'stale-alert' rows in the dispatch log). Backtest 10-20 → 11-10: the
# longest weekday gap between 08:00 and 17:00 in the real data is 48 min, so
# 120 min never fires on a normal working day (a holiday can, once). Fails open:
# any error here is logged and the run carries on.
# 2026-11-11: raised to 360. Plex's ODBC is a copy refreshed about every 4 h (seen
# at ~09:00, 13:00, 17:00 MT, each time to data ~1 h old; Plex's champion told
# Jennilyn ODBC runs up to 4 h behind), so a normal lag reaches ~5 h before each
# refresh. 6 h means a refresh was missed. docs/ODBC_VS_SCREENS.md.
STALE_ALERT_MINUTES = int(os.environ.get("STALE_ALERT_MINUTES", "360"))
STALE_CHECK_HOURS = (9, 17)              # MT, weekdays, [start, end)
PLEX_TIME_ZONE = ZoneInfo("America/Denver")   # Plex returns naive MT datetimes
_FRESHNESS_SQL = (
    ("order update", "SELECT MAX(t.Update_Date) FROM Sales_v_PO AS t WHERE t.Update_Date >= '{since}'"),
    ("production record", "SELECT MAX(t.Record_Date) FROM Part_v_Production AS t WHERE t.Record_Date >= '{since}'"),
    ("shipper", "SELECT MAX(t.Add_Date) FROM Sales_v_Shipper AS t WHERE t.Add_Date >= '{since}'"),
)


def odbc_data_lag(newest: dict, now_local: datetime) -> Optional[float]:
    """Minutes between now (naive MT) and the newest of the values, or None
    when there is none. Values more than 10 min in the future (a hand-typed
    date) are ignored."""
    vals = [v for v in newest.values()
            if isinstance(v, datetime) and v <= now_local + timedelta(minutes=10)]
    if not vals:
        return None
    return round((now_local - max(vals)).total_seconds() / 60, 1)


def stale_alert_due(lag_min: Optional[float], now_local: datetime,
                    threshold: int = STALE_ALERT_MINUTES) -> bool:
    """Weekday, 09:00-17:00 MT, and nothing newer than `threshold` minutes
    (no value at all in 4 days counts as stale)."""
    start, end = STALE_CHECK_HOURS
    if now_local.weekday() >= 5 or not (start <= now_local.hour < end):
        return False
    return lag_min is None or lag_min >= threshold


def plex_lag_or_age(odbc_newest_order, age_min: Optional[float], now_local: datetime):
    """(minutes, how): how long the oldest Plex order change ODBC lacks has waited (Plex's
    REST API vs ODBC's newest order update, read now). Falls back to the newest-change age
    when the API cannot be read. Never raises."""
    try:
        import plex_api_lag
        changes = plex_api_lag.plex_order_changes(timeout=20)
        as_of = now_local.replace(tzinfo=PLEX_TIME_ZONE).astimezone(timezone.utc)
        lag, n, oldest = plex_api_lag.odbc_plex_lag(changes, plex_api_lag.mt_to_utc(odbc_newest_order), as_of)
        if lag is None:
            return age_min, "no ODBC order update; newest-change age"
        return lag, f"{n} Plex change(s) ODBC lacks" if n else "ODBC has every Plex change"
    except Exception as e:
        return age_min, f"Plex API unreadable ({type(e).__name__}); newest-change age"


def check_odbc_freshness(conn, now_local: Optional[datetime] = None) -> Optional[float]:
    """Prod only: log the ODBC data lag, alert when stale. Never raises.
    now_local (naive MT) is for tests."""
    if OUTPUT_MODE != "bigquery" or BQ_DATASET != "PlexProd":
        return None
    try:
        now_local = now_local or datetime.now(PLEX_TIME_ZONE).replace(tzinfo=None)
        since = (now_local - timedelta(days=4)).strftime("%Y-%m-%d")
        newest = {}
        for name, sql in _FRESHNESS_SQL:
            cursor = conn.cursor()
            try:
                cursor.execute(sql.format(since=since))
                row = cursor.fetchone()
                newest[name] = row[0] if row else None
            finally:
                try:
                    cursor.close()
                except Exception:
                    pass
        lag = odbc_data_lag(newest, now_local)
        shown = ", ".join(f"{k} {v:%m-%d %H:%M}" if isinstance(v, datetime) else f"{k} none"
                          for k, v in newest.items())
        log.info("ODBC data freshness (MT): %s; lag %s min.", shown,
                 "n/a" if lag is None else lag)
        # Since 11-12 the alert asks Plex's API, not the age above: a quiet Plex (a
        # Monday morning after the weekend) makes that age large without ODBC being behind.
        # Ask the API only inside the alert window (weekdays 9-5): elsewhere the answer is unused.
        if not stale_alert_due(STALE_ALERT_MINUTES, now_local, STALE_ALERT_MINUTES):
            return lag
        decision, how = plex_lag_or_age(newest.get("order update"), lag, now_local)
        log.info("ODBC vs Plex API (alert measure): %s min (%s).",
                 "n/a" if decision is None else decision, how)
        if stale_alert_due(decision, now_local, STALE_ALERT_MINUTES):
            log.warning("Plex ODBC data looks stale: %s min (%s).", decision, how)
            maybe_send_stale_alert(decision, newest)
        return lag
    except Exception:
        log.exception("ODBC freshness check failed; carrying on.")
        return None


def maybe_send_stale_alert(lag_min: Optional[float], newest: dict) -> bool:
    """Send the stale-data email unless one went out in the last
    SCREENS_ALERT_REPEAT_HOURS or the live screens are already loading.
    Never raises."""
    table = OUTAGE_BREAKER_TABLE or (DISPATCH_LOG_TABLE if "." in DISPATCH_LOG_TABLE else "")
    if not table:
        return False
    try:
        bq = bigquery.Client(project=GCP_PROJECT)
        log_ref = f"`{GCP_PROJECT}.{table}`"
        recent = list(bq.query(f"""
            SELECT COUNT(*) AS n FROM {log_ref}
            WHERE reason = 'stale-alert'
              AND dispatched_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {SCREENS_ALERT_REPEAT_HOURS} HOUR)
        """).result())[0].n
        if recent:
            log.info("Stale-data alert already sent in the last %d h.", SCREENS_ALERT_REPEAT_HOURS)
            return False
        # One owner per incident (11-12): the watchdog's odbc_vs_plex mails "ODBC behind";
        # if it already did in the last 24 h, this email would only repeat it.
        try:
            owned = list(bq.query(f"""
                SELECT COUNT(*) AS n FROM `{GCP_PROJECT}.PlexOps.watchdog_log`
                WHERE check_id = 'odbc_vs_plex' AND alerted
                  AND checked_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)""").result())[0].n
        except Exception:
            owned = 0
        if owned:
            log.info("ODBC behind already mailed by the watchdog in the last 24 h; no stale-data email.")
            return False
        try:
            screens_at = list(bq.query(
                f"SELECT MAX(loaded_at) AS t FROM `{GCP_PROJECT}.PlexProd.live_order_releases`").result())[0].t
        except Exception:
            screens_at = None
        if _screens_in_use(bq):
            log.info("ODBC data stale, but the screens job already switched reports to the screens; no alert.")
            return False
        alert = {
            "lag_minutes": lag_min, "newest": newest, "threshold": STALE_ALERT_MINUTES,
            "screens_at": screens_at, "job_name": os.environ.get("CLOUD_RUN_JOB", ""),
            "execution_name": os.environ.get("CLOUD_RUN_EXECUTION", ""),
            "gcp_project": GCP_PROJECT, "bq_dataset": BQ_DATASET,
        }
        sent = send_stale_alert(alert)
        bq.query(f"""
            INSERT INTO {log_ref}
              (dispatch_id, job_name, mode, reason, dispatched_at, outcome, finished_at, detail)
            VALUES (@id, @job, 'probe', 'stale-alert', CURRENT_TIMESTAMP(), 'alert', CURRENT_TIMESTAMP(), @detail)
        """, job_config=bigquery.QueryJobConfig(query_parameters=[
            bigquery.ScalarQueryParameter("id", "STRING", "stale-" + uuid.uuid4().hex[:12]),
            bigquery.ScalarQueryParameter("job", "STRING", alert["job_name"]),
            bigquery.ScalarQueryParameter("detail", "STRING",
                f"{'sent' if sent else 'not sent (email off)'}: newest change {lag_min} min old"),
        ])).result()
        log.warning("Stale ODBC data: alert %s.", "sent" if sent else "recorded, email off")
        return sent
    except Exception:
        log.exception("Stale-data alert check failed.")
        return False


# ── BigQuery helpers ──────────────────────────────────────────────────────────
def update_last_sync(
    bq: bigquery.Client,
    sync_time: datetime,
    rows_written: int,
    max_modified: datetime,
    bq_table: str = None,
):
    """Record a successful sync in the metadata table."""
    table_name = bq_table or BQ_TABLE
    rows = [{
        "table_name":      table_name,
        "last_sync_at":    sync_time.isoformat(),
        "max_modified_at": max_modified.isoformat(),
        "rows_written":    rows_written,
        "synced_at":       datetime.now(timezone.utc).isoformat(),
    }]
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{METADATA_TABLE}"
    errors = bq.insert_rows_json(table_ref, rows)
    if errors:
        raise RuntimeError(f"Failed to update sync metadata: {errors}")
    log.info(f"Metadata updated for {table_name} — {rows_written} rows written.")


def ensure_metadata_table(bq: bigquery.Client):
    """Create the metadata table if it doesn't exist yet."""
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{METADATA_TABLE}"
    schema = [
        bigquery.SchemaField("table_name",      "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("last_sync_at",    "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("max_modified_at", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("rows_written",    "INTEGER",   mode="REQUIRED"),
        bigquery.SchemaField("synced_at",       "TIMESTAMP", mode="REQUIRED"),
    ]
    try:
        table = bq.get_table(table_ref)
        existing_fields = {field.name for field in table.schema}
        if "max_modified_at" not in existing_fields:
            table.schema = table.schema + [schema[2]]
            bq.update_table(table, ["schema"])
            log.info("Added max_modified_at to sync metadata table.")
    except gcp_exceptions.NotFound:
        # Only create on a genuine missing-table; other errors (e.g. 403
        # permission denied) must propagate with their original message.
        table = bigquery.Table(table_ref, schema=schema)
        bq.create_table(table)


# What each run did, for the audit trail and the batch digest (2026-10-21).
# Added to job_run_log as NULLABLE columns, so older rows simply hold NULLs.
JOB_RUN_DETAIL_FIELDS = [
    bigquery.SchemaField("report_name",      "STRING"),
    bigquery.SchemaField("batch_id",         "STRING"),
    bigquery.SchemaField("batch_kind",       "STRING"),
    bigquery.SchemaField("email_role",       "STRING"),
    bigquery.SchemaField("started_at",       "TIMESTAMP"),
    bigquery.SchemaField("duration_seconds", "INTEGER"),
    bigquery.SchemaField("rows_fetched",     "INTEGER"),
    bigquery.SchemaField("rows_written",     "INTEGER"),
    bigquery.SchemaField("tables_total",     "INTEGER"),
    bigquery.SchemaField("tables_failed",    "INTEGER"),
    bigquery.SchemaField("tables_changed",   "STRING"),
    bigquery.SchemaField("detail",           "STRING"),
    bigquery.SchemaField("execution_name",   "STRING"),
    bigquery.SchemaField("build",            "STRING"),   # BUILD_SHA, 2026-10-22
]


def ensure_job_run_log_table(bq: bigquery.Client):
    """
    Create the job run log table if it doesn't exist yet. One row per
    completed run (scheduled or retry) — lets a retry trigger check whether
    today's scheduled run already succeeded/partial before doing real work.
    Adds the per-run detail columns to a table created before they existed.
    """
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}"
    schema = [
        bigquery.SchemaField("job_name",  "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("run_date",  "DATE",      mode="REQUIRED"),
        bigquery.SchemaField("status",    "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("run_mode",  "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("logged_at", "TIMESTAMP", mode="REQUIRED"),
    ] + JOB_RUN_DETAIL_FIELDS
    try:
        table = bq.get_table(table_ref)
    except gcp_exceptions.NotFound:
        bq.create_table(bigquery.Table(table_ref, schema=schema))
        return
    existing = {field.name for field in table.schema}
    missing = [f for f in JOB_RUN_DETAIL_FIELDS if f.name not in existing]
    if missing:
        table.schema = list(table.schema) + missing
        bq.update_table(table, ["schema"])
        log.info(f"Added {', '.join(f.name for f in missing)} to {JOB_RUN_LOG_TABLE}.")


def get_todays_run_status(bq: bigquery.Client, job_name: str) -> Optional[str]:
    """Return the most recent SCHEDULED run's status logged today, or None."""
    query = f"""
        SELECT status
        FROM `{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}`
        WHERE job_name = @job_name
          AND run_date = CURRENT_DATE()
          AND run_mode = 'scheduled'
        ORDER BY logged_at DESC
        LIMIT 1
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("job_name", "STRING", job_name)]
    )
    rows = list(bq.query(query, job_config=job_config).result())
    return rows[0].status if rows else None


def run_identity() -> str:
    """The job_name this run logs under in job_run_log (and reads back)."""
    return os.environ.get("CLOUD_RUN_JOB") or REPORT_CONFIG_GCS_PATH or PLEX_VIEW


def last_run_unclean(bq: bigquery.Client, job_name: str) -> bool:
    """Whether this job's latest run that did any work ended failed or partial.

    Skipped runs are passed over: they did nothing. An unchanged fingerprint
    proves Plex is quiet, not that BigQuery holds a good copy of it, so after an
    unclean run the probe must not skip (2026-10-20 review). The job_run_log row
    is written even when main() raised, which leaves no probe row at all."""
    query = f"""
        SELECT status
        FROM `{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}`
        WHERE job_name = @job_name
          AND status != 'skipped'
        ORDER BY logged_at DESC
        LIMIT 1
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("job_name", "STRING", job_name)]
    )
    try:
        rows = list(bq.query(query, job_config=job_config).result())
    except gcp_exceptions.NotFound:
        return False   # no run log yet: nothing has failed
    return bool(rows) and rows[0].status in ("failed", "partial")


def log_job_run(bq: bigquery.Client, job_name: str, status: str, run_mode: str,
                details: Optional[dict] = None):
    """Record this run's outcome so a future retry trigger can check it.

    `details` fills the JOB_RUN_DETAIL_FIELDS columns. If they are refused —
    a run that crashed before ensure_job_run_log_table() added them, or a
    column added seconds ago that streaming does not accept yet — the row is
    written again without them: the status row is what the retry and the probe
    read, and it must not be lost to the audit columns."""
    now = datetime.now(timezone.utc)
    base = {
        "job_name":  job_name,
        "run_date":  now.date().isoformat(),
        "status":    status,
        "run_mode":  run_mode,
        "logged_at": now.isoformat(),
    }
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}"
    wanted = {k: v for k, v in (details or {}).items() if v is not None and v != ""}
    if wanted:
        try:
            errors = bq.insert_rows_json(table_ref, [{**base, **wanted}])
        except Exception as exc:
            errors = [str(exc)]
        if not errors:
            return
        log.warning(f"Job run detail refused ({errors}); logging the status alone.")
    errors = bq.insert_rows_json(table_ref, [base])
    if errors:
        log.warning(f"Failed to log job run status: {errors}")


def run_batch() -> tuple:
    """(batch_id, batch_kind) this run belongs to, or ("", "") outside a batch.

    The dispatcher names prod batches. A test job has only its static
    EMAIL_ROLE, so its batch is the night's cascade: every test job runs
    between 7 PM and midnight Mountain, so the local date names the night. A
    test retry that does real work lands in the same night, and the digest
    then shows its result instead of the failure it repaired."""
    if BATCH_ID:
        return BATCH_ID, BATCH_KIND or BATCH_ID
    if EMAIL_ROLE in BATCH_ROLES:
        night = datetime.now(ZoneInfo(REPORT_TIME_ZONE)).date().isoformat()
        return f"nightly-{night}", "nightly"
    return "", ""


def email_plan(status: str, role: str, run_mode: str, email_mode: str) -> tuple:
    """(send this run's own email, send the batch digest) for one finished run.

    status is success | partial | failed | no_changes (a probe that skipped).
    A run that ends partial or failed always mails its own report, whatever
    its role. Outside a batch — no role, or a retry run, which only does work
    after a failure — EMAIL_MODE decides as before: "on_error" mails only
    unclean runs."""
    unclean = status in ("partial", "failed")
    # The dispatcher's outage canary (2026-10-22): every few minutes during a
    # Plex outage, one light job tries to connect. It fails quietly — the
    # failures that opened the outage have mailed already — except the first
    # canary of an outage ("outage-alert"), whose failure email says that
    # scheduled runs are now held. Recovery re-runs then mail as a batch.
    if role == "canary":
        return False, False
    if role == "outage-alert":
        return unclean, False
    if role in BATCH_ROLES and run_mode != "retry":
        return unclean or role == "first", role == "last"
    if role in ("only", "followup"):
        return True, False
    return unclean or email_mode != "on_error", False


def run_details(result: dict, errors: List[str], start_time: datetime,
                end_time: datetime, batch: tuple) -> dict:
    """The JOB_RUN_DETAIL_FIELDS values for this run's job_run_log row."""
    extractions = [e for e in (result.get("extractions") or []) if isinstance(e, dict)]
    probe = result.get("probe") or {}
    changed = probe.get("changed") or []
    return {
        "report_name":      result.get("report_name"),
        "batch_id":         batch[0],
        "batch_kind":       batch[1],
        "email_role":       EMAIL_ROLE,
        "started_at":       start_time.isoformat(),
        "duration_seconds": int((end_time - start_time).total_seconds()),
        "rows_fetched":     int(result.get("rows_fetched") or 0),
        "rows_written":     int(result.get("rows_written") or 0),
        "tables_total":     len(extractions) if extractions else probe.get("sources_checked"),
        "tables_failed":    sum(1 for e in extractions if not e.get("ok", True)),
        "tables_changed":   ", ".join(str(c) for c in changed)[:1000] or None,
        # A clean run has no errors; a "no new data" note takes the slot, and
        # the digest shows such a row as NO NEW DATA (email_utils._digest_rows).
        "detail":           ("; ".join(errors)[:1000] if errors
                             else (probe.get("no_new_data_note") or None)),
        "execution_name":   result.get("execution_name") or os.environ.get("CLOUD_RUN_EXECUTION", ""),
        "build":            BUILD_SHA,
    }


def collect_batch(bq: bigquery.Client, batch_id: str, batch_kind: str,
                  wait_seconds: int = DIGEST_WAIT_SECONDS) -> dict:
    """Every job's latest result in this batch, once the batch has finished.

    Waits up to wait_seconds for each expected member (a job that logged under
    this batch_kind in the last DIGEST_LOOKBACK_DAYS days) to log a row for
    this batch_id; whoever is still missing then is listed as such. A retry
    that found nothing to do does not count as a result."""
    table = f"`{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}`"
    cfg = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("batch_id", "STRING", batch_id),
        bigquery.ScalarQueryParameter("batch_kind", "STRING", batch_kind),
        bigquery.ScalarQueryParameter("days", "INT64", DIGEST_LOOKBACK_DAYS),
    ])
    expected_sql = f"""
        SELECT DISTINCT job_name FROM {table}
        WHERE batch_kind = @batch_kind
          AND logged_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)"""
    runs_sql = f"""
        SELECT * FROM {table}
        WHERE batch_id = @batch_id
          AND NOT (run_mode = 'retry' AND status = 'skipped')
        QUALIFY ROW_NUMBER() OVER (PARTITION BY job_name ORDER BY logged_at DESC) = 1
        ORDER BY started_at, logged_at"""
    deadline = monotonic() + wait_seconds
    while True:
        expected = set(BATCH_EXPECTED) or {r.job_name for r in bq.query(expected_sql, job_config=cfg).result()}
        runs = [dict(r) for r in bq.query(runs_sql, job_config=cfg).result()]
        missing = sorted(expected - {r["job_name"] for r in runs})
        if not missing or monotonic() >= deadline:
            break
        log.info(f"Digest for {batch_id}: waiting on {len(missing)} job(s): {', '.join(missing)}")
        sleep(DIGEST_POLL_SECONDS)
    return {"batch_id": batch_id, "batch_kind": batch_kind, "runs": runs, "missing": missing}


def stale_jobs(latest: List[dict], now: datetime, hours: int) -> List[dict]:
    """Jobs whose last clean run is more than `hours` old.

    latest: one dict per job seen lately — job_name, last_clean (TIMESTAMP or
    None when it has had no clean run in the lookback)."""
    cutoff = now - timedelta(hours=hours)
    return sorted((r for r in latest if r.get("last_clean") is None or r["last_clean"] < cutoff),
                  key=lambda r: r["job_name"])


def build_drift(latest: List[dict], current: str) -> List[dict]:
    """Jobs whose latest run came from a different image than `current`.

    latest: job_name, build (None for an image older than build tracking). A
    sender that does not know its own build ("unknown") compares nothing."""
    if current == "unknown":
        return []
    return sorted((r for r in latest if (r.get("build") or "unknown") != current),
                  key=lambda r: r["job_name"])


def batch_health(bq: bigquery.Client) -> dict:
    """What every digest checks besides its own batch (2026-10-22): stale jobs,
    jobs on another image, and dispatcher runs that ended without a word.
    Each check is independent and fails soft: a digest with a check missing
    beats no digest."""
    table = f"`{GCP_PROJECT}.{BQ_DATASET}.{JOB_RUN_LOG_TABLE}`"
    health = {"stale": [], "drift": [], "dispatch": [], "stale_after_hours": STALE_AFTER_HOURS,
              "build": BUILD_SHA, "errors": []}
    try:
        rows = [dict(r) for r in bq.query(f"""
            SELECT job_name,
                   MAX(IF(status IN ('success', 'skipped'), logged_at, NULL)) AS last_clean,
                   ARRAY_AGG(build ORDER BY logged_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS build,
                   MAX(logged_at) AS last_run
            FROM {table}
            WHERE logged_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {DIGEST_LOOKBACK_DAYS} DAY)
              AND run_mode != 'retry'
            GROUP BY job_name""").result()]
        now = datetime.now(timezone.utc)
        health["stale"] = stale_jobs(rows, now, STALE_AFTER_HOURS)
        # Only jobs that ran today can tell which image they are on.
        recent = [r for r in rows if r["last_run"] > now - timedelta(hours=24)]
        health["drift"] = build_drift(recent, BUILD_SHA)
    except Exception as exc:
        log.exception("Digest health: job_run_log check failed.")
        health["errors"].append(f"job_run_log check failed: {exc}")
    if DISPATCH_ID and "." in DISPATCH_LOG_TABLE:
        try:
            health["dispatch"] = [dict(r) for r in bq.query(f"""
                SELECT job_name, outcome, reason, finished_at, detail
                FROM `{GCP_PROJECT}.{DISPATCH_LOG_TABLE}`
                WHERE outcome IN ('succeeded-unrecorded', 'lost', 'dispatch-failed', 'held-outage')
                  AND finished_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
                ORDER BY finished_at""").result()]
        except Exception as exc:
            log.exception("Digest health: dispatch log check failed.")
            health["errors"].append(f"dispatch log check failed: {exc}")
    # 2026-11-10: report groups on the Plex screens, or on ODBC data that is old.
    try:
        health["sources"] = [dict(r) for r in bq.query(f"""
            SELECT report_group, data_source, data_label, odbc_lag_min AS age_min
            FROM `{GCP_PROJECT}.PlexOps.data_freshness`
            WHERE dataset = @ds""", job_config=bigquery.QueryJobConfig(query_parameters=[
                bigquery.ScalarQueryParameter("ds", "STRING", BQ_DATASET)])).result()]
        health["stale_minutes"] = STALE_ALERT_MINUTES
    except Exception as exc:
        health["errors"].append(f"data source check failed: {exc}")
    return health


# The raw tables behind PlexOps.data_freshness (terraform/refresh_data_freshness.sql). A run
# that rewrote one of them rebuilds PlexOps.data_freshness_facts (since 2026-12-02).
FRESHNESS_INPUTS = {"raw_Sales_v_PO", "raw_Sales_v_Shipper", "raw_Accounting_v_AR_Invoice",
                    "raw_Part_v_Production"}


def refresh_data_freshness(bq, dataset: str) -> bool:
    """CALL PlexOps.refresh_data_freshness(dataset). It returns after a metadata check when no
    input changed, so a spare call is cheap. Never fails the run: the watchdog calls it every
    pass, so a missed refresh heals within 30 minutes."""
    if dataset not in ("PlexProd", "PlexTest"):
        return False
    try:
        bq.query(f"CALL `{GCP_PROJECT}.PlexOps.refresh_data_freshness`(@ds)",
                 job_config=bigquery.QueryJobConfig(query_parameters=[
                     bigquery.ScalarQueryParameter("ds", "STRING", dataset)])).result()
        log.info(f"data_freshness facts refreshed for {dataset}.")
        return True
    except Exception as exc:
        log.warning(f"data_freshness facts refresh failed for {dataset} (the watchdog retries): {exc}")
        return False


def create_or_replace_bq_view(bq: bigquery.Client, dataset: str, name: str, sql: str):
    """Create or replace a BigQuery VIEW using DDL.

    DDL is more reliable than update_table() because it handles both create and
    update in one call and avoids field-mask ambiguity in the Python client.
    """
    view_ref = f"{GCP_PROJECT}.{dataset}.{name}"
    ddl = f"CREATE OR REPLACE VIEW `{view_ref}` AS\n{sql}"
    bq.query(ddl).result()
    log.info(f"Created/replaced BigQuery view {view_ref}")


# ── ODBC connection ───────────────────────────────────────────────────────────
def get_odbc_connection(user: str, password: str, company_code: str, access_token: str = "") -> pyodbc.Connection:
    """
    Connect to Plex via ODBC.

    IAM token auth: uses a driver-direct connection string (bypasses DSN lookup)
    because unixODBC does not forward driver-specific attributes like
    CustomProperties from the DSN file to the driver.

    Username/password auth: uses the DSN defined in /etc/odbc.ini.
    """
    if access_token:
        # Driver-direct: all attributes passed explicitly so CustomProperties
        # (which contains semicolons) is at the END of the string — no escaping needed.
        host = PLEX_HOST or ("vox.odbc.plex.com" if "test" in PLEX_DSN.lower() else "odbc.plex.com")
        conn_str = (
            "DRIVER={/usr/oaodbc81/lib64/ivoa27.so};"
            f"HOST={host};"
            f"PORT={PLEX_PORT};"
            f"ServerDataSource={PLEX_SERVER_DS};"
            "Encrypted=1;"
            "UseLDAP=0;"
            f"UID={user};"
            "PWD=;"
            f"CustomProperties=authmethod=iam; accesstoken={access_token}"
        )
        log.info(f"Connecting driver-direct to {host}:{PLEX_PORT} (IAM token auth, UID={user})")
    else:
        conn_str = (
            f"DSN={PLEX_DSN};"
            f"UID={user};"
            f"PWD={password};"
            f"CustomProperties=CompanyCode={company_code};"
        )
        log.info(f"Connecting via DSN={PLEX_DSN} (username/password auth)")
    last_exc = None
    for attempt in range(1, CONNECT_ATTEMPTS + 1):
        try:
            conn = connect_with_deadline(lambda: pyodbc.connect(conn_str, timeout=30),
                                         CONNECT_DEADLINE_SECONDS)
            log.info(f"ODBC connection established (attempt {attempt}).")
            return conn
        except Exception as exc:
            last_exc = exc
            if not connect_retryable(exc) or attempt == CONNECT_ATTEMPTS:
                break
            wait = CONNECT_BACKOFF_SECONDS * 2 ** (attempt - 1)
            log.warning(f"ODBC connect attempt {attempt} of {CONNECT_ATTEMPTS} failed ({exc}); "
                        f"trying again in {wait}s.")
            sleep(wait)
    # Callers prefix "ODBC connection failed: ", which is what the dispatcher's
    # outage breaker looks for.
    raise ConnectionError(f"{attempt} attempt(s); last: {last_exc}") from last_exc


def connect_retryable(exc: Exception) -> bool:
    """Whether another connect attempt can help. A refused login (SQLSTATE
    28xxx) fails the same way every time; anything else — a timeout, a dropped
    socket (08S01), a refused connection — may be gone a minute later."""
    state = exc.args[0] if isinstance(exc, pyodbc.Error) and exc.args else ""
    return not str(state).startswith("28")


def connection_lost(exc: Exception) -> bool:
    """Whether Plex dropped an established session (SQLSTATE 08S01: "session
    kill", "internal network error, session aborted"). Plex does this to a
    connection that sits idle, and a run is idle on Plex for as long as a
    BigQuery write takes. On 2026-10-24 BigQuery load jobs queued for 3-6
    minutes, one write took 8, and every table after it failed in the same
    millisecond. A new session works, so one reconnect is worth trying."""
    state = exc.args[0] if isinstance(exc, pyodbc.Error) and exc.args else ""
    return str(state) == "08S01"


class QueryTimeout(TimeoutError):
    """A Plex read that did not answer within its deadline (see run_query)."""


class PlexUnresponsive(RuntimeError):
    """Too many reads hung in this run; the guarded path stops sending more."""


def _sqlstate(exc: Exception) -> str:
    return str(exc.args[0]) if isinstance(exc, pyodbc.Error) and exc.args else ""


def query_hung(exc: Exception) -> bool:
    """A read that never answered: our wall clock, or the driver's own query
    timeout (SQLSTATE HYT00 / HYT01) if it honours SQL_ATTR_QUERY_TIMEOUT."""
    return isinstance(exc, QueryTimeout) or _sqlstate(exc).startswith("HYT")


def page_retryable(exc: Exception) -> bool:
    """Whether a new session can help a failed page: a hang, or any
    connection-class SQLSTATE (08xxx: reset by peer, session kill, link
    failure). A bad query (42xxx) or a refused login fails the same way again."""
    return query_hung(exc) or _sqlstate(exc).startswith("08")


def _in_background(fn, name: str):
    """Run fn on a daemon thread and do not wait: for calls into a session that
    may itself hang (cancel, close)."""
    def call():
        try:
            fn()
        except Exception:
            pass
    threading.Thread(target=call, name=name, daemon=True).start()


class PlexSession:
    """The run's Plex connection, which a guarded read may replace.

    `reconnect` is a function returning a new connection (main() passes
    get_odbc_connection with the run's credentials); None means a failed read
    is not retried. `hung` counts hung reads across the whole run."""

    def __init__(self, conn, reconnect=None):
        self.conn, self._reconnect, self.hung, self.retries = conn, reconnect, 0, 0

    @property
    def can_reconnect(self) -> bool:
        return self._reconnect is not None

    def discard(self):
        """Drop the current connection, closing it in the background: it may
        be stuck in a hung read, and nothing may use it again."""
        old, self.conn = self.conn, None
        if old is not None:
            _in_background(old.close, "odbc-close")

    def reconnect(self):
        """Open a new connection in place of the current one. On failure the
        session is left without a connection, and the next call reconnects
        first."""
        self.discard()
        if self._reconnect is None:
            raise ConnectionError("the Plex session was dropped and this caller cannot reconnect")
        self.conn = self._reconnect()
        return self.conn

    def ensure(self):
        return self.conn if self.conn is not None else self.reconnect()


def run_query(conn, sql: str, timeout_seconds: int, grace_seconds: int):
    """Execute sql on conn and fetch every row, bounded in time.

    Returns (cursor.description, rows). The driver is asked to stop after
    timeout_seconds (pyodbc applies conn.timeout as SQL_ATTR_QUERY_TIMEOUT to
    each new cursor). Because the Plex driver ignored pyodbc's login timeout
    (2026-10-21) it may ignore this one too, so the read runs on a daemon
    thread (pyodbc releases the GIL inside the driver) and is abandoned
    grace_seconds after that: the cursor is cancelled in the background and
    QueryTimeout raised. The caller must then stop using conn. A timeout of 0
    runs the query inline with no bound."""
    def work(box):
        previous = getattr(conn, "timeout", 0)
        try:
            conn.timeout = timeout_seconds
        except Exception:
            pass
        cur = conn.cursor()
        try:
            conn.timeout = previous
        except Exception:
            pass
        box["cursor"] = cur
        try:
            cur.execute(sql)
            description = cur.description
            return description, cur.fetchall()
        finally:
            try:
                cur.close()
            except Exception:
                pass

    if timeout_seconds <= 0:
        return work({})

    box: dict = {}
    done = threading.Event()

    def attempt():
        try:
            box["value"] = work(box)
        except BaseException as exc:
            box["error"] = exc
        finally:
            done.set()

    threading.Thread(target=attempt, name="plex-query", daemon=True).start()
    if not done.wait(timeout_seconds + grace_seconds):
        cur = box.get("cursor")
        if cur is not None and hasattr(cur, "cancel"):
            _in_background(cur.cancel, "odbc-cancel")
        raise QueryTimeout(f"no answer from Plex within {timeout_seconds + grace_seconds}s")
    if "error" in box:
        raise box["error"]
    return box["value"]


def guarded_read(session: PlexSession, sql: str, label: str):
    """run_query() with the per-page retry: a hang or a dropped session gets a
    new connection and the same SQL again, up to PLEX_PAGE_ATTEMPTS times. The
    caller keeps what it already fetched, so a retried page resumes the pull
    rather than restarting it. Raises PlexUnresponsive without querying once
    PLEX_MAX_HUNG_QUERIES reads have hung in this run."""
    attempts = PLEX_PAGE_ATTEMPTS if session.can_reconnect else 1
    for attempt in range(1, attempts + 1):
        if session.hung >= PLEX_MAX_HUNG_QUERIES:
            raise PlexUnresponsive(f"{session.hung} Plex reads hung this run; not sending {label}")
        try:
            return run_query(session.ensure(), sql, PLEX_QUERY_TIMEOUT_SECONDS, PLEX_QUERY_GRACE_SECONDS)
        except Exception as exc:
            if query_hung(exc):
                session.hung += 1
                if isinstance(exc, QueryTimeout):
                    # The read may still be running on that session.
                    session.discard()
                if session.hung >= PLEX_MAX_HUNG_QUERIES:
                    raise PlexUnresponsive(f"{session.hung} Plex reads hung this run, the last on "
                                           f"{label} ({exc}); not sending more") from exc
            if not page_retryable(exc) or attempt == attempts:
                raise
            wait = PLEX_PAGE_BACKOFF_SECONDS * 2 ** (attempt - 1)
            log.warning(f"{label} failed on attempt {attempt} of {attempts} ({exc}); "
                        f"reconnecting and sending it again in {wait}s.")
            session.retries += 1
            sleep(wait)
            try:
                session.reconnect()
            except Exception as rexc:
                # Reconnect failed after its own attempts: the page has had its
                # chance. The next extraction reconnects first (ensure()).
                raise ConnectionError(f"{label}: reconnect after '{exc}' failed: {rexc}") from rexc
    raise AssertionError("unreachable")


def connect_with_deadline(connect, deadline_seconds: int):
    """Run connect() (which returns a connection), but give up after
    deadline_seconds. pyodbc releases the GIL while the driver connects, so
    the attempt runs on a daemon thread and this thread just waits on it. A
    connect that completes after the deadline is closed rather than leaked."""
    box: dict = {}
    lock = threading.Lock()
    done = threading.Event()

    def attempt():
        try:
            conn = connect()
        except Exception as exc:
            with lock:
                box["error"] = exc
            done.set()
            return
        with lock:
            late = box.get("abandoned", False)
            if not late:
                box["conn"] = conn
        done.set()
        if late:
            try:
                conn.close()
            except Exception:
                pass

    threading.Thread(target=attempt, name="odbc-connect", daemon=True).start()
    done.wait(deadline_seconds)
    with lock:
        if "conn" in box:
            return box["conn"]
        if "error" in box:
            raise box["error"]
        box["abandoned"] = True
    raise TimeoutError(f"no answer from Plex within {deadline_seconds}s")


# Maps a pyodbc cursor.description type_code (a Python type object -- e.g.
# `int`, `str`, `datetime.datetime` -- see extract_schema_catalog.py's
# describe_type(), which already relies on this exact shape from the same
# driver) to a BigQuery SchemaField type. Falls back to STRING for anything
# unrecognized, so this can never be less permissive than the previous
# blanket-STRING behavior.
_ODBC_TYPE_TO_BQ = {
    int:             "INT64",
    float:           "FLOAT64",
    bool:            "BOOL",
    str:             "STRING",
    bytes:           "BYTES",
    bytearray:       "BYTES",
    decimal.Decimal: "FLOAT64",  # matches the SAFE_CAST(... AS FLOAT64) convention already used throughout reports/sql/* for money/price columns
    datetime:        "TIMESTAMP",
    date:            "DATE",
    time:            "TIME",
}


def _bq_type_for_odbc(type_code) -> str:
    return _ODBC_TYPE_TO_BQ.get(type_code, "STRING")


# ── Plex query ────────────────────────────────────────────────────────────────
def query_plex(
    conn: pyodbc.Connection,
    plex_view: str = None,
    plex_filter: str = None,
    plex_date_col: str = None,
) -> pd.DataFrame:
    view     = plex_view     if plex_view     is not None else PLEX_VIEW
    filt     = plex_filter   if plex_filter   is not None else PLEX_FILTER
    date_col = plex_date_col if plex_date_col is not None else PLEX_DATE_COL
    filter_clause = f" {filt}" if filt else ""
    order_clause  = f" ORDER BY {date_col} ASC" if date_col else ""
    sql = f"SELECT * FROM {view}{filter_clause}{order_clause}"
    log.info(f"Querying Plex [{view}]...")
    cursor = conn.cursor()
    cursor.execute(sql)
    columns = [col[0] for col in cursor.description]
    # Plex's real per-column type, straight from the ODBC driver -- used only
    # to type an EMPTY raw table's placeholder schema correctly (see
    # write_to_bigquery) instead of forcing every column to STRING, which is
    # what caused the recurring "No matching signature for operator = for
    # argument types: STRING, INT64" view-creation failures once a sibling
    # table populated with real INT64 data. Populated tables are unaffected --
    # autodetect=True still infers types from actual row values as before.
    odbc_schema = {col[0]: _bq_type_for_odbc(col[1]) for col in cursor.description}
    rows = cursor.fetchall()
    df = pd.DataFrame.from_records(rows, columns=columns)
    df.attrs["odbc_schema"] = odbc_schema
    cursor.close()
    log.info(f"Fetched {len(df)} rows from Plex [{view}].")
    return df


def query_plex_paged(
    conn,
    plex_view: str,
    plex_filter: str,
    page_key: str,
    page_size: int,
) -> pd.DataFrame:
    """Pull a large view in key-ordered pages instead of one call.

    For an extraction with `page_key:`. Counts first, so a view that fits in one
    page is pulled exactly as query_plex() would. Otherwise it walks the key:

        SELECT TOP <n> * FROM <view> WHERE [<filter> AND] <key> > <last> ORDER BY <key>

    Keyset, not equal key ranges: Plex keys cluster (measured 2026-10-19, four
    equal ranges over Part_Operation_Key held 4 and 15,624 rows). Plex's SQL
    engine accepts TOP but rejects LIMIT.

    The key need not be unique (Part_v_Approved_Workcenter is one row per
    operation AND workcenter). When a page comes back full, the rows on its
    last key value are dropped and fetched again as one group, so no key is ever
    split across pages. Rows with a NULL key, which a keyset walk cannot reach,
    are fetched at the end. The total is checked against the count; a
    difference (rows added or removed mid-pull) is reported in
    df.attrs["page_note"], and the caller then keeps the previous table and
    marks the run partial instead of writing a pull that may be torn.

    `conn` is a PlexSession (main() passes the run's) or a bare connection.
    Every query goes through guarded_read(): bounded in time and, with a
    session that can reconnect, retried on a new connection from the same key,
    so a hung or reset page costs that page's retries, not the run. If a page
    still fails, the exception propagates and the caller keeps yesterday's
    table (a half-pulled table is never written).
    """
    # A bare connection (tests, older callers) gets a session that never
    # reconnects, so each query is bounded in time but sent only once.
    session = conn if isinstance(conn, PlexSession) else PlexSession(conn)
    where = re.sub(r"(?i)^\s*WHERE\s", "", plex_filter).strip() if plex_filter else ""
    base = f"({where}) AND " if where else ""
    _, counted = guarded_read(session, f"SELECT COUNT(*) FROM {plex_view}" + (f" WHERE {where}" if where else ""),
                              f"[{plex_view}] count")
    expected = int(counted[0][0])
    columns, odbc_schema, rows, last, pages, k = None, None, [], None, 0, None

    def fetch(sql, label):
        nonlocal columns, odbc_schema, k
        description, got = guarded_read(session, sql, f"[{plex_view}] {label}")
        if columns is None:
            columns = [c[0] for c in description]
            odbc_schema = {c[0]: _bq_type_for_odbc(c[1]) for c in description}
            # Plex is case-insensitive about the name in SQL, so the YAML's
            # spelling may not match the column's: find it the same way.
            matches = [i for i, c in enumerate(columns) if c.lower() == page_key.lower()]
            if not matches:
                raise RuntimeError(f"page_key {page_key} is not a column of {plex_view}")
            k = matches[0]
        return got

    if expected <= page_size:
        # Same SQL as query_plex(), but bounded and retried like a page.
        log.info(f"[{plex_view}] {expected} rows fit in one page of {page_size} — single pull.")
        log.info(f"Querying Plex [{plex_view}]...")
        rows = fetch(f"SELECT * FROM {plex_view}" + (f" {plex_filter.strip()}" if plex_filter else ""),
                     "single pull")
        df = pd.DataFrame.from_records(rows, columns=columns)
        df.attrs["odbc_schema"] = odbc_schema
        df.attrs["pages"] = 1
        log.info(f"Fetched {len(df)} rows from Plex [{plex_view}].")
        return df

    log.info(f"[{plex_view}] {expected} rows — paging by {page_key}, {page_size} per page.")

    while True:
        cond = f"{page_key} > {last}" if last is not None else f"{page_key} IS NOT NULL"
        # A page that fails is sent again from the same `last` (guarded_read):
        # rows already in `rows` are kept, so the pull resumes, not restarts.
        page = fetch(f"SELECT TOP {page_size} * FROM {plex_view} WHERE {base}{cond} ORDER BY {page_key}",
                     f"page {pages + 1}")
        pages += 1
        # Checked on every page, not only full ones: `> {last}` is pasted into
        # SQL, so a non-integer key must stop the pull before it is used.
        bad = next((r[k] for r in page if not isinstance(r[k], int) or isinstance(r[k], bool)), None)
        if bad is not None:
            raise RuntimeError(f"page_key {page_key} on {plex_view} is not an integer ({bad!r}) — cannot page")
        if len(page) < page_size:
            rows.extend(page)
            break
        boundary = page[-1][k]
        group = fetch(f"SELECT * FROM {plex_view} WHERE {base}{page_key} = {boundary}", f"key {boundary}")
        rows.extend(r for r in page if r[k] != boundary)
        rows.extend(group)
        last = boundary
        log.info(f"[{plex_view}] page {pages}: {len(rows)} rows so far (through {page_key} {boundary}).")

    rows.extend(fetch(f"SELECT * FROM {plex_view} WHERE {base}{page_key} IS NULL", "NULL keys"))

    df = pd.DataFrame.from_records(rows, columns=columns)
    df.attrs["odbc_schema"] = odbc_schema
    df.attrs["pages"] = pages
    if len(df) != expected:
        df.attrs["page_note"] = (f"{plex_view}: counted {expected} rows but paged {len(df)} — rows were "
                                 f"added or removed in Plex during the pull")
    log.info(f"Fetched {len(df)} rows from Plex [{plex_view}] in {pages} pages.")
    return df


# ── BigQuery write ────────────────────────────────────────────────────────────
def write_to_bigquery(bq: bigquery.Client, df: pd.DataFrame, bq_table: str = None):
    """
    Replace the target BigQuery table with the current DataFrame.
    WRITE_TRUNCATE replaces the table atomically — idempotent on re-run.
    Always writes even when empty so the table exists for VIEW references.
    """
    table_name = bq_table or BQ_TABLE
    table_ref = f"{GCP_PROJECT}.{BQ_DATASET}.{table_name}"

    if df.empty and df.columns.empty:
        log.info(f"No rows and no schema for {table_name} — skipping BigQuery write.")
        return 0

    if df.empty:
        # 0 rows from Plex. NEVER truncate an existing table here — a transient
        # ODBC timeout or maintenance window would otherwise wipe yesterday's
        # data AND flatten the schema to all-STRING. Keep existing data; only
        # create the (empty, all-STRING) table if it doesn't exist yet so
        # VIEWs can reference it.
        try:
            bq.get_table(table_ref)
            log.warning(
                f"0 rows for {table_name} — existing table left untouched "
                f"(previous data preserved). Verify Plex returned data."
            )
        except gcp_exceptions.NotFound:
            odbc_schema = df.attrs.get("odbc_schema", {})
            schema = [
                bigquery.SchemaField(col, odbc_schema.get(col, "STRING"))
                for col in df.columns
            ]
            bq.create_table(bigquery.Table(table_ref, schema=schema))
            log.info(f"0 rows for {table_name} — created empty table with {len(schema)} column(s), typed from Plex's real ODBC schema.")
        return 0

    job_config = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        autodetect=True,
    )

    log.info(f"Writing {len(df)} rows to {table_ref}...")
    # ONE RETRY (2026-10-22): a load can fail on Google's side with "Failed
    # to expand table ... matched no files" (its staged upload went missing).
    # It hit raw_Sales_v_PO_Line when Label Design and Sales Orders loaded it
    # in the same minute. WRITE_TRUNCATE makes a second try safe; a real
    # schema error just fails twice. A load that blows its deadline also
    # retries; if the first job lands later anyway, both carry the same rows.
    for attempt in (1, 2):
        try:
            job = bq.load_table_from_dataframe(
                df, table_ref, job_config=job_config,
                timeout=(30, BQ_UPLOAD_TIMEOUT_SECONDS))
            job.result(timeout=BQ_LOAD_JOB_TIMEOUT_SECONDS)
            if job.errors:
                raise RuntimeError(f"BigQuery load job failed: {job.errors}")
            break
        except Exception as e:
            if attempt == 2:
                raise
            log.warning(f"BigQuery load of {table_name} failed ({e}) — retrying once in 30s.")
            sleep(30)

    log.info(f"Successfully wrote {len(df)} rows to {table_ref}.")
    return len(df)


# ── CSV writer (local mode) ───────────────────────────────────────────────────
def write_to_csv(df: pd.DataFrame, output_dir: str, table_name: str) -> int:
    if df.empty:
        log.info("No rows to write — skipping CSV output.")
        return 0

    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath  = os.path.join(output_dir, f"{table_name}_{timestamp}.csv")

    df.to_csv(filepath, index=False)
    log.info(f"Wrote {len(df)} rows to {filepath}")
    return len(df)


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    sync_time   = datetime.now(timezone.utc)
    log.info(f"=== Plex → BigQuery ETL job starting (build {BUILD_SHA}, mode {RUN_MODE}"
             f"{', role ' + EMAIL_ROLE if EMAIL_ROLE else ''}) ===")
    events         = []
    partial_errors = []   # extraction-level failures (not fatal, but flagged in email)
    rows_fetched   = 0
    rows_written   = 0
    tables_written: set = set()
    probe_fingerprint = ""   # set by the change probe, stored by run_and_report
    probe_snapshot    = None # per-source probe values, stored with the fingerprint
    only_tables       = None # a probe run that found changes: just these bq_tables (None = all)
    probe_info        = {}   # what the probe saw, for the run email
    extraction_rows   = []   # one dict per extraction, for the run email
    report_name      = _default_report_name()
    report_category   = ""
    email_plex_view   = PLEX_VIEW
    email_plex_filter = PLEX_FILTER or "none"
    email_bq_table    = BQ_TABLE
    email_reports_detail = []

    # Fetch credentials — IAM token takes priority over username/password
    log.info("Fetching credentials...")
    try:
        env_user, access_token = local_odbc_env()
        if not access_token and OUTPUT_MODE == "bigquery":
            try:
                access_token = get_secret(SECRET_TOKEN)
            except Exception as sm_err:
                log.warning(
                    "Could not fetch IAM token from Secret Manager (%s) — falling back to username/password auth.",
                    sm_err,
                )

        if access_token:
            user         = env_user or os.environ.get("PLEX_ODBC_USER", "")
            password     = ""
            company_code = ""
            if not user:
                log.warning(
                    "PLEX_ODBC_USER is not set — connection string will have an "
                    "empty UID. If the ODBC connection fails with a credential "
                    "error, set this env var on the Cloud Run job."
                )
            log.info("Using IAM access token for Plex authentication.")
        else:
            user         = get_credential("PLEX_ODBC_USER",    SECRET_USER)
            password     = get_credential("PLEX_ODBC_PASSWORD", SECRET_PASSWORD)
            company_code = get_credential("PLEX_COMPANY_CODE",  SECRET_COMPANY)
            log.info("Using username/password for Plex authentication.")
        events.append("Fetched credentials")
    except Exception as exc:
        log.exception("Failed to fetch credentials.")
        raise RuntimeError(f"Credential fetch failed: {exc}") from exc

    # Init BigQuery client (bigquery mode only)
    if OUTPUT_MODE == "bigquery":
        try:
            bq = bigquery.Client(project=GCP_PROJECT)
            ensure_metadata_table(bq)
            ensure_job_run_log_table(bq)
            events.append("Initialized BigQuery and metadata table")
        except Exception as exc:
            log.exception("Failed to initialize BigQuery client or metadata table.")
            raise RuntimeError(f"BigQuery initialization failed: {exc}") from exc

        # Retry trigger (6 AM Mountain): only do real work if today's
        # scheduled run actually failed. A success/partial already covers
        # today, so a bare retry fire is a clean no-op, not a failure.
        # Same identity the run-log writer at the bottom of this file uses,
        # so the retry and probe reads find the rows it wrote.
        job_identity = run_identity()
        skip_event, held = "", False
        if RUN_MODE == "retry":
            todays_status = get_todays_run_status(bq, job_identity)
            if todays_status in ("success", "partial"):
                log.info(
                    f"Retry trigger fired for {job_identity}, but today's "
                    f"scheduled run already completed with status={todays_status} "
                    f"— skipping."
                )
                skip_event = f"Retry skipped — today's scheduled run already {todays_status}"
            else:
                log.info(
                    f"Retry trigger fired for {job_identity} (today's status: "
                    f"{todays_status or 'not logged'}) — proceeding with a full run."
                )
        if not skip_event and OUTAGE_BREAKER_TABLE and not DISPATCH_ID:
            outage_since = outage_open_since(bq)
            if outage_since:
                log.info(f"Plex outage breaker open since {outage_since} — {job_identity} held, Plex not called.")
                skip_event, held = f"Held — Plex outage breaker open since {outage_since} UTC", True
        if skip_event:
            return {
                "rows_fetched":           0,
                "rows_written":           0,
                "events":                 [skip_event],
                "skip_detail":            skip_event if held else "",
                "partial_errors":         [],
                "gcp_project":            GCP_PROJECT,
                "bq_dataset":             BQ_DATASET,
                "bq_table":               email_bq_table,
                "report_name":            report_name,
                "report_category":        report_category,
                "reports_detail":         email_reports_detail,
                "plex_view":              email_plex_view,
                "plex_filter":            email_plex_filter,
                "plex_host":              PLEX_HOST,
                "report_config_gcs_path": REPORT_CONFIG_GCS_PATH,
                "execution_name":         os.environ.get("CLOUD_RUN_EXECUTION", ""),
                "job_identity":           job_identity,
                "skipped":                True,
            }
    else:
        bq = None
        log.info("LOCAL MODE — skipping BigQuery, full extract.")
        events.append("Local mode — full extract")

    # ── Multi-report config mode ──────────────────────────────────────────────
    if REPORT_CONFIG_GCS_PATH:
        try:
            config = load_report_config(REPORT_CONFIG_GCS_PATH)
            report_name = config.get("report_name", REPORT_CONFIG_GCS_PATH)
            report_category = config.get("category", "")
            extractions = config.get("extractions", [])
            email_plex_view   = report_name
            email_plex_filter = f"{len(extractions)} extractions — see Events"
            view_cfgs         = [v for v in bq_view_configs(config) if isinstance(v, dict)]
            view_names        = [v.get("name", "?") for v in view_cfgs]
            email_bq_table    = ", ".join(view_names) if view_names else report_name
            # Peer reports produced by this one shared pipeline, named per the
            # Reports List (not just the raw BQ view name) — see the
            # display_name comment in reports/work_orders.yaml.
            email_reports_detail = [
                {"display_name": v.get("display_name", v.get("name", "?")), "table_name": v.get("name", "?")}
                for v in view_cfgs
            ]
            events.append(f"Loaded report config: {report_name} ({len(extractions)} extractions)")
            _RUN_CONTEXT.update({
                "report_name":     report_name,
                "report_category": report_category,
                "reports_detail":  email_reports_detail,
                "bq_table":        email_bq_table,
                "plex_view":       email_plex_view,
                "plex_filter":     email_plex_filter,
            })
        except Exception as exc:
            log.exception("Failed to load report config.")
            raise RuntimeError(f"Report config load failed: {exc}") from exc

        try:
            conn = get_odbc_connection(user, password, company_code, access_token)
        except Exception as exc:
            log.exception("Failed to establish ODBC connection to Plex.")
            raise RuntimeError(f"ODBC connection failed: {exc}") from exc

        # Is Plex's ODBC copy current? Logs the lag, emails when stale (prod).
        check_odbc_freshness(conn)

        # ── Change probe ──────────────────────────────────────────────────
        # Fingerprints what this report reads from Plex (see run_probe). When
        # the run is allowed to skip (probe_may_skip) and nothing changed since
        # the last clean run, the extraction AND the views are skipped — the
        # config/SQL are part of the fingerprint, so a deployed change can never
        # be what gets skipped. Fails open: any trouble runs the full extraction.
        kind = probe_kind(config)
        if OUTPUT_MODE == "bigquery" and kind:
            may_skip = probe_may_skip(kind, RUN_MODE)
            probe_started = datetime.now(timezone.utc)
            try:
                try:
                    ensure_probe_log_table(bq)
                    previous, previous_snapshot = last_applied_probe(bq, report_name)
                    if may_skip and last_run_unclean(bq, job_identity):
                        may_skip = False
                        log.info("The last run that did work was failed or partial — "
                                 "running in full even if the probe is unchanged.")
                        events.append("Full run: the previous run was failed or partial")
                except Exception as exc:
                    # A BigQuery problem here used to fail the whole run. It is
                    # an inconclusive probe like any other: run in full.
                    raise ProbeInconclusive(f"probe log unreadable: {exc}")
                probe_fingerprint, probe_snapshot = run_probe(conn, config)
                changed = changed_sources(previous_snapshot, probe_snapshot)
                probe_info = {
                    "kind":            kind,
                    "sources_checked": len(probe_snapshot) - 1,   # minus the config entry
                    "changed":         [c for c in changed if c != _CONFIG_SNAPSHOT_KEY],
                    "config_changed":  _CONFIG_SNAPSHOT_KEY in changed and previous_snapshot is not None,
                    "first_run":       previous is None,
                    "seconds":         round((datetime.now(timezone.utc) - probe_started).total_seconds(), 1),
                    "may_skip":        may_skip,
                }
                if may_skip and previous and previous == probe_fingerprint:
                    log.info(
                        f"Probe unchanged for {report_name} (fingerprint "
                        f"{probe_fingerprint}) — skipping the extraction."
                    )
                    log_probe(bq, report_name, job_identity, probe_fingerprint, "skipped",
                              snapshot=probe_snapshot)
                    try:
                        conn.close()
                    except Exception:
                        log.warning("Failed to close ODBC connection cleanly.")
                    return {
                        "rows_fetched":           0,
                        "rows_written":           0,
                        "events":                 [f"Probe unchanged ({probe_fingerprint}) — extraction skipped"],
                        "partial_errors":         [],
                        "gcp_project":            GCP_PROJECT,
                        "bq_dataset":             BQ_DATASET,
                        "bq_table":               email_bq_table,
                        "report_name":            report_name,
                        "report_category":        report_category,
                        "reports_detail":         email_reports_detail,
                        "plex_view":              email_plex_view,
                        "plex_filter":            email_plex_filter,
                        "plex_host":              PLEX_HOST,
                        "report_config_gcs_path": REPORT_CONFIG_GCS_PATH,
                        "execution_name":         os.environ.get("CLOUD_RUN_EXECUTION", ""),
                        "job_identity":           job_identity,
                        "probe_fingerprint":      "",   # nothing ran; nothing to advance
                        "probe":                  probe_info,
                        "skipped":                True,
                        "skip_reason":            "probe",
                    }
                if previous_snapshot is not None and not probe_info["changed"]:
                    probe_info.update(no_new_data_info(bq, report_name, probe_snapshot))
                    if probe_info.get("no_new_data"):
                        log.warning(probe_info["no_new_data_note"] + ".")
                        events.append(probe_info["no_new_data_note"])
                # `changed` still holds the config entry (probe_info["changed"] drops it), so a config
                # or SQL change runs everything (bug on 11-12 13:01: sales_orders' first run after its
                # probe-column change was per-table).
                only_tables = tables_to_extract(kind, may_skip, previous_snapshot, changed)
                if only_tables is not None:
                    probe_info["per_table"] = sorted(only_tables)
                    log.info(f"Probe: re-extracting only the {len(only_tables)} changed table(s): "
                             f"{', '.join(sorted(only_tables))}; the others are unchanged and kept.")
                    events.append(f"Changed tables only: {', '.join(sorted(only_tables))}")
                if not may_skip:
                    log.info(f"RUN_MODE={RUN_MODE}: full run; probe recorded as the next reference "
                             f"({probe_fingerprint}).")
                    events.append(f"Full run ({RUN_MODE}); probe fingerprint {probe_fingerprint}")
                else:
                    log.info(
                        f"Probe changed for {report_name}: {previous or 'no previous run'} "
                        f"-> {probe_fingerprint} — running the full extraction."
                    )
                    events.append(f"Probe changed ({previous or 'first run'} -> {probe_fingerprint})")
            except Exception as exc:
                # ProbeInconclusive is the expected case, but ANY error in the
                # probe block is treated the same way: the probe may cost time,
                # it may never fail a run that the extraction could finish.
                if not isinstance(exc, ProbeInconclusive):
                    log.exception("Unexpected error in the change probe — treating it as inconclusive.")
                log.warning(f"Probe inconclusive ({exc}) — running the full extraction.")
                events.append(f"WARNING: probe inconclusive: {exc} — ran the full extraction")
                probe_fingerprint, probe_snapshot = "", None
                probe_info = {"kind": kind, "inconclusive": str(exc)[:300], "may_skip": may_skip}
                # Logged, because a probe that is quietly inconclusive on every
                # run costs a full extraction each time and looks like success:
                #   SELECT * FROM <dataset>.probe_log
                #   WHERE outcome = 'inconclusive' ORDER BY probed_at DESC
                try:
                    log_probe(bq, report_name, job_identity, "(inconclusive)",
                              "inconclusive", detail=str(exc)[:1000])
                except Exception:
                    log.exception("Failed to log inconclusive probe.")

        # The run's connection, shared by every extraction. A paged read that
        # hangs or loses its session replaces it (guarded_read); later tables
        # then use the new one.
        session = PlexSession(conn, lambda: get_odbc_connection(user, password, company_code, access_token))
        try:
            for extraction in extractions:
                problem = validate_extraction(extraction)
                if problem:
                    log.error(f"Skipping invalid extraction entry: {problem}")
                    events.append(f"ERROR: invalid config entry skipped: {problem}")
                    partial_errors.append(f"config: {problem}")
                    extraction_rows.append({"table": str(extraction.get("bq_table", "?")) if isinstance(extraction, dict) else "?",
                                            "rows": None, "ok": False})
                    continue

                view     = extraction["plex_view"]
                table    = extraction["bq_table"]
                filt     = extraction.get("filter", "")
                date_col = extraction.get("date_col", "")
                if only_tables is not None and table not in only_tables:
                    log.info(f"--- {view} → {table}: unchanged since the last clean run, kept ---")
                    extraction_rows.append({"table": table, "rows": None, "ok": True, "kept": True})
                    continue

                log.info(f"--- Extracting {view} → {table} ---")

                def pull(extraction=extraction, view=view, filt=filt, date_col=date_col):
                    if extraction.get("page_key"):
                        df = query_plex_paged(session, plex_view=view, plex_filter=filt,
                                              page_key=extraction["page_key"],
                                              page_size=extraction.get("page_size", DEFAULT_PAGE_SIZE))
                        if df.attrs.get("page_note"):
                            # Usually a row added or removed mid-pull: pull once
                            # more before giving up on this table.
                            log.warning(f"{df.attrs['page_note']} — pulling {view} once more.")
                            events.append(f"Paged pull of {view} did not add up; pulled once more")
                            df = query_plex_paged(session, plex_view=view, plex_filter=filt,
                                                  page_key=extraction["page_key"],
                                                  page_size=extraction.get("page_size", DEFAULT_PAGE_SIZE))
                        return df
                    return query_plex(session.ensure(), plex_view=view, plex_filter=filt, plex_date_col=date_col)

                retries_before, hung_before = session.retries, session.hung
                try:
                    try:
                        df = pull()
                    except Exception as first:
                        # A paged pull already reconnected and resumed page by
                        # page (guarded_read); pulling it whole again would
                        # restart it, so only an unpaged pull gets this retry.
                        if not connection_lost(first) or extraction.get("page_key"):
                            raise
                        # Plex dropped the session (idle during a slow BigQuery
                        # write, usually). Reconnect once and pull this table
                        # again; later tables then use the new session.
                        log.warning(f"Plex dropped the session before {view} ({first}) — reconnecting once.")
                        events.append(f"Plex dropped the session before {view}; reconnected and retried")
                        session.reconnect()
                        df = pull()
                except Exception as exc:
                    if session.hung > hung_before:
                        events.append(f"WARNING: {session.hung - hung_before} Plex read(s) on {view} hung "
                                      f"(no answer in {PLEX_QUERY_TIMEOUT_SECONDS + PLEX_QUERY_GRACE_SECONDS}s)")
                    log.exception(f"Query failed for {view}: {exc}")
                    events.append(f"ERROR: {view} query failed: {exc}")
                    partial_errors.append(f"{view} query: {exc}")
                    extraction_rows.append({"table": table, "rows": None, "ok": False})
                    continue

                # NOTE: do NOT convert date_col in-place — a tz-aware column
                # lands in BigQuery as TIMESTAMP while every other date column
                # lands as INT64 nanoseconds, and the view SQL's NULLIF(x, 0)
                # zero-date guard only works on the INT64 form. Dates are
                # converted in the BigQuery VIEW, not here.
                max_modified = sync_time
                if date_col and date_col in df.columns and not df.empty:
                    col_max = pd.to_datetime(df[date_col], utc=True, errors="coerce").max()
                    if pd.notna(col_max):
                        max_modified = col_max.to_pydatetime()

                if session.retries > retries_before:
                    events.append(f"WARNING: {view}: {session.retries - retries_before} Plex read(s) failed "
                                  f"and were sent again on a new session ({session.hung - hung_before} hung); "
                                  f"the pull resumed and completed")
                rows_fetched += len(df)
                pages = df.attrs.get("pages", 1)
                events.append(f"Fetched {len(df)} rows from {view}" + (f" in {pages} pages" if pages > 1 else ""))
                if df.attrs.get("page_note"):
                    # A paged pull that did not add up twice may hold a key twice
                    # or miss one. Keep yesterday's table; the run goes partial, so
                    # the next probe retries it (last_run_unclean).
                    events.append(f"ERROR: {df.attrs['page_note']} — {table} not written")
                    partial_errors.append(f"{table} paging: {df.attrs['page_note']}")
                    extraction_rows.append({"table": table, "rows": len(df), "ok": False})
                    continue
                extraction_rows.append({"table": table, "rows": len(df), "ok": True})

                if OUTPUT_MODE == "bigquery":
                    try:
                        written = write_to_bigquery(bq, df, bq_table=table)
                        tables_written.add(table)
                        rows_written += written
                        if written > 0:
                            update_last_sync(bq, sync_time, written, max_modified, bq_table=table)
                            events.append(f"Wrote {written} rows to {table}")
                        else:
                            events.append(f"No rows to write for {table}")
                    except Exception as exc:
                        log.exception(f"BigQuery write failed for {table}: {exc}")
                        events.append(f"ERROR: {table} BQ write failed: {exc}")
                        partial_errors.append(f"{table} write: {exc}")
                        extraction_rows[-1]["ok"] = False
                else:
                    try:
                        written = write_to_csv(df, OUTPUT_DIR, table)
                        rows_written += written
                        events.append(f"Wrote {written} rows to {table} (CSV)")
                    except Exception as exc:
                        log.exception(f"CSV write failed for {table}: {exc}")
                        events.append(f"ERROR: {table} CSV write failed: {exc}")
                        partial_errors.append(f"{table} csv: {exc}")
        finally:
            # A hung connection was already dropped (guarded_read); close the
            # current one, if any, without letting a stuck close hold the run.
            if session.conn is not None:
                closer = threading.Thread(target=session.conn.close, name="odbc-close", daemon=True)
                closer.start()
                closer.join(30)
                if closer.is_alive():
                    log.warning("ODBC connection did not close within 30s; leaving it.")
                else:
                    log.info("ODBC connection closed.")

        # 2026-12-02: data_freshness reads stored facts; rebuild them now that their inputs
        # changed, before this run's views, emails and digest read them.
        if OUTPUT_MODE == "bigquery" and tables_written & FRESHNESS_INPUTS:
            refresh_data_freshness(bq, BQ_DATASET)

        if rows_fetched == 0 and not partial_errors:
            log.warning("All extractions returned 0 rows — verify Plex data availability.")
            events.append(
                "WARNING: all extractions returned 0 rows — "
                "check that Plex is returning data for this environment"
            )

        # Create/replace the BigQuery JOIN view(s) if defined in config.
        # A report may define one view (the common case) or a list of views
        # built from the same extracted raw tables (see bq_view_configs).
        # Each view is created independently — one bad/failing view must not
        # block the others from applying.
        if OUTPUT_MODE == "bigquery":
            views_applied = 0
            pending_views = []  # (view_name, view_sql) — config validated, SQL loaded, ready to attempt
            for view_cfg in bq_view_configs(config):
                problem = validate_bq_view(view_cfg)
                if problem:
                    log.error(f"Skipping invalid bq_view entry: {problem}")
                    events.append(f"ERROR: invalid bq_view config skipped: {problem}")
                    partial_errors.append(f"bq_view config: {problem}")
                    continue

                view_name = view_cfg["name"]
                view_sql  = view_cfg.get("sql", "")
                if not view_sql and view_cfg.get("sql_file"):
                    try:
                        raw_sql  = load_gcs_text(view_cfg["sql_file"])
                        view_sql = raw_sql.replace("{gcp_project}", GCP_PROJECT).replace("{dataset}", BQ_DATASET)
                    except Exception as exc:
                        log.exception(f"Failed to load view SQL for {view_name} from {view_cfg['sql_file']}: {exc}")
                        events.append(f"ERROR: Could not load view SQL for {view_name}: {exc}")
                        partial_errors.append(f"view SQL load ({view_name}): {exc}")
                        continue
                elif view_sql:
                    view_sql = view_sql.replace("{gcp_project}", GCP_PROJECT).replace("{dataset}", BQ_DATASET)

                pending_views.append((view_name, view_sql))

            # First pass, in config order. A thin alias view that SELECTs
            # from a sibling view listed later in the same config (e.g.
            # sales_orders_pending_approval_by_rep_view.sql) would otherwise
            # fail purely on list ordering — collected here and retried once
            # below, after every other view in this run has had a chance to
            # be created, instead of depending on a YAML comment to keep the
            # list in the right order forever.
            failed_views = []
            for view_name, view_sql in pending_views:
                try:
                    create_or_replace_bq_view(bq, BQ_DATASET, view_name, view_sql)
                    events.append(f"Applied BigQuery view {BQ_DATASET}.{view_name}")
                    views_applied += 1
                except Exception as exc:
                    log.warning(f"View {view_name} failed on first attempt, will retry once after the rest of this run's views: {exc}")
                    failed_views.append((view_name, view_sql))

            for view_name, view_sql in failed_views:
                try:
                    create_or_replace_bq_view(bq, BQ_DATASET, view_name, view_sql)
                    events.append(f"Applied BigQuery view {BQ_DATASET}.{view_name} (succeeded on retry after other views were created)")
                    views_applied += 1
                except Exception as exc:
                    log.exception(f"Failed to create/update BigQuery view {view_name} (also failed on retry): {exc}")
                    events.append(f"ERROR: BigQuery view update failed for {view_name}: {exc}")
                    partial_errors.append(f"view {view_name}: {exc}")

            if views_applied and partial_errors:
                # At least one view was refreshed, but something else in this
                # run failed (an extraction, another view, or config
                # validation) — flag it so the email doesn't read as a clean run.
                events.append(
                    f"WARNING: {views_applied} view(s) applied despite "
                    f"{len(partial_errors)} error(s) this run — some tables/views may hold stale data"
                )

    # ── Legacy single-view mode ───────────────────────────────────────────────
    else:
        try:
            conn = get_odbc_connection(user, password, company_code, access_token)
        except Exception as exc:
            log.exception("Failed to establish ODBC connection to Plex.")
            raise RuntimeError(f"ODBC connection failed: {exc}") from exc

        try:
            df = query_plex(conn)
        except Exception as exc:
            log.exception("Plex query failed.")
            raise RuntimeError(f"Plex query failed: {exc}") from exc
        finally:
            try:
                conn.close()
                log.info("ODBC connection closed.")
            except Exception:
                log.warning("Failed to close ODBC connection cleanly.")

        # date columns are converted in the BigQuery VIEW, not here (see
        # multi-report loop for rationale)
        max_modified = sync_time
        if not df.empty and PLEX_DATE_COL and PLEX_DATE_COL in df.columns:
            col_max = pd.to_datetime(df[PLEX_DATE_COL], utc=True, errors="coerce").max()
            if pd.notna(col_max):
                max_modified = col_max.to_pydatetime()
        rows_fetched = len(df)
        events.append(f"Fetched {rows_fetched} rows from Plex")

        if OUTPUT_MODE == "bigquery":
            try:
                rows_written = write_to_bigquery(bq, df)
            except Exception as exc:
                log.exception("BigQuery write failed.")
                raise RuntimeError(f"BigQuery write failed: {exc}") from exc
            if rows_written > 0:
                events.append(f"Wrote {rows_written} rows to BigQuery")
            else:
                events.append("No new rows to write")
        else:
            try:
                rows_written = write_to_csv(df, OUTPUT_DIR, BQ_TABLE)
            except Exception as exc:
                log.exception("CSV write failed.")
                raise RuntimeError(f"CSV write failed: {exc}") from exc
            events.append(f"Wrote {rows_written} rows to {OUTPUT_DIR}")

        if OUTPUT_MODE == "bigquery" and rows_written > 0:
            try:
                update_last_sync(bq, sync_time, rows_written, max_modified)
                events.append("Updated sync metadata")
            except Exception as exc:
                log.exception("Failed to update sync metadata.")
                raise RuntimeError(f"Metadata update failed: {exc}") from exc
        else:
            events.append("No metadata update needed")

    log.info(f"=== ETL job complete — {rows_written} rows written across {rows_fetched} fetched ===")
    return {
        "rows_fetched":           rows_fetched,
        "rows_written":           rows_written,
        "events":                 events,
        "partial_errors":         partial_errors,
        "gcp_project":            GCP_PROJECT,
        "bq_dataset":             BQ_DATASET,
        "bq_table":               email_bq_table,
        "report_name":            report_name,
        "report_category":        report_category,
        "reports_detail":         email_reports_detail,
        "plex_view":              email_plex_view,
        "plex_filter":            email_plex_filter,
        "plex_host":              PLEX_HOST,
        "report_config_gcs_path": REPORT_CONFIG_GCS_PATH,
        "execution_name":         os.environ.get("CLOUD_RUN_EXECUTION", ""),
        "probe_fingerprint":      probe_fingerprint,
        "probe_snapshot":         probe_snapshot,
        "probe":                  probe_info,
        "extractions":            extraction_rows,
    }


# Filled by main() as soon as the report config loads, so a run that crashes
# afterwards (ODBC refused, BigQuery down) still emails under the pipeline's
# real category and name — i.e. the SAME subject, and the same Gmail thread,
# as that pipeline's other runs. Before 2026-10-19 such a FAILED email fell
# back to the config filename and started a thread of its own.
_RUN_CONTEXT: dict = {}


def _report_identity(result: dict) -> dict:
    """The fields every run email carries, whatever happened in the run."""
    return {
        "gcp_project":     result.get("gcp_project",    GCP_PROJECT),
        "bq_dataset":      result.get("bq_dataset",     BQ_DATASET),
        "bq_table":        result.get("bq_table",       BQ_TABLE),
        "plex_view":       result.get("plex_view",      PLEX_VIEW),
        "plex_filter":     result.get("plex_filter",    PLEX_FILTER) or "none",
        "plex_host":       result.get("plex_host",      PLEX_HOST),
        "execution_name":  result.get("execution_name", os.environ.get("CLOUD_RUN_EXECUTION", "")),
        "report_name":     result.get("report_name",    _default_report_name()),
        "report_category": result.get("report_category", ""),
        "reports_detail":  result.get("reports_detail",  []),
        "time_zone":       REPORT_TIME_ZONE,
    }


def run_and_report():
    start_time = datetime.now(timezone.utc)
    error = None
    result = {
        "rows_fetched":           0,
        "rows_written":           0,
        "events":                 [],
        "gcp_project":            GCP_PROJECT,
        "bq_dataset":             BQ_DATASET,
        "bq_table":               BQ_TABLE,
        "report_name":            _default_report_name(),
        "report_category":        "",
        "reports_detail":         [],
        "plex_view":              PLEX_VIEW,
        "plex_filter":            PLEX_FILTER,
        "plex_host":              PLEX_HOST,
        "report_config_gcs_path": REPORT_CONFIG_GCS_PATH,
        "execution_name":         os.environ.get("CLOUD_RUN_EXECUTION", ""),
    }

    job_identity = run_identity()
    batch = run_batch()

    # Plex's REST API as a third source for Label Design (2026-11-20): before ODBC is touched, so it
    # works while ODBC is down. Starts a releases screen read when Plex has a new Label Design line
    # that neither ODBC nor the last screen read has. Never raises. plex_api_releases.py.
    if os.environ.get("API_SCREENS_TRIGGER") == "1":
        import plex_api_releases
        plex_api_releases.maybe_trigger_screens(GCP_REGION, log)

    try:
        result = main()
        if result.get("skipped"):
            probe_skip = result.get("skip_reason") == "probe"
            why = "probe unchanged" if probe_skip else ("Plex outage breaker" if result.get("skip_detail") else "retry no-op")
            log.info(f"Run skipped ({why}) for {job_identity}.")
            end_time = datetime.now(timezone.utc)
            if OUTPUT_MODE == "bigquery":
                try:
                    log_job_run(bigquery.Client(project=GCP_PROJECT), job_identity, status="skipped", run_mode=RUN_MODE,
                                details=run_details(result, [result["skip_detail"]] if result.get("skip_detail") else [],
                                                    start_time, end_time, batch))
                except Exception:
                    log.exception("Failed to log skipped run status.")
            record_dispatch_outcome("skipped")
            if not result.get("skip_detail"):   # held by the breaker: says nothing about Plex
                record_breaker_evidence("skipped")
            # A probe that found nothing still says so — with its own short
            # template and the SAME subject as a full run, so each pipeline's
            # day stays one Gmail thread — when email_plan() wants it: outside
            # a batch, or as the batch's first run. A retry no-op stays silent.
            # EMAIL_MODE=on_error (label_design, hourly) keeps clean runs silent.
            own_email, digest = (email_plan("no_changes", EMAIL_ROLE, RUN_MODE, EMAIL_MODE)
                                 if probe_skip else (False, False))
            if own_email and OUTPUT_MODE == "bigquery":
                try:
                    send_report({
                        **_report_identity(result),
                        "status":           "no_changes",
                        "start_time":       start_time.isoformat(),
                        "end_time":         end_time.isoformat(),
                        "duration_seconds": int((end_time - start_time).total_seconds()),
                        "rows_fetched":     0,
                        "rows_written":     0,
                        "events":           result.get("events", []),
                        "errors":           [],
                        "run_mode":         RUN_MODE,
                        "email_role":       EMAIL_ROLE,
                        "batch_kind":       batch[1],
                        "probe":            result.get("probe", {}),
                        "extractions":      [],
                    })
                except Exception:
                    log.exception("Failed to send probe no-change email.")
            if digest and OUTPUT_MODE == "bigquery":
                send_batch_digest(batch)
            return result
        partial_errors = result.get("partial_errors", [])
        if partial_errors:
            status = "partial"
            errors = partial_errors
            log.warning("Job completed with %d extraction error(s).", len(partial_errors))
        else:
            status = "success"
            errors = []
    except Exception as exc:
        error = exc
        status = "failed"
        errors = [str(exc)]
        # main() raised, so `result` is still the defaults above. Use whatever
        # identity main() recorded before it failed (see _RUN_CONTEXT).
        result = {**result, **_RUN_CONTEXT}
        if EMAIL_ROLE == "outage-alert":
            # The one email of a Plex outage (see email_plan).
            result["events"] = list(result.get("events") or []) + [
                "PLEX OUTAGE: the dispatcher has held every scheduled run since Plex stopped "
                "accepting connections. A canary job tries again every few minutes, quietly; "
                "when one connects, each held job re-runs and a digest reports the recovery."]

    # Start the follow-on job only after a run that extracted. A start that
    # fails turns the run partial, so its probe fingerprint is not applied and
    # the next probe runs again and starts it then.
    if status in ("success", "partial") and POST_RUN_JOB and OUTPUT_MODE == "bigquery":
        try:
            start_post_run_job()
            result.setdefault("events", []).append(f"Started {POST_RUN_JOB}")
        except Exception as exc:
            log.exception(f"Failed to start {POST_RUN_JOB}.")
            status = "partial"
            errors = list(errors) + [f"Could not start {POST_RUN_JOB}: {exc}"]

    if OUTPUT_MODE == "bigquery":
        try:
            log_job_run(bigquery.Client(project=GCP_PROJECT), job_identity, status=status, run_mode=RUN_MODE,
                        details=run_details(result, errors, start_time, datetime.now(timezone.utc), batch))
        except Exception:
            log.exception("Failed to log job run status.")

    # The probe fingerprint becomes the reference ONLY after a clean run. A
    # partial or failed run logs it as 'failed' and leaves the reference where
    # it was, so the next scheduled probe sees a difference and runs again —
    # the retry, without a retry trigger. An exception before main() returned
    # carries no fingerprint at all, which has the same effect.
    fingerprint = result.get("probe_fingerprint", "") if isinstance(result, dict) else ""
    if OUTPUT_MODE == "bigquery" and fingerprint:
        try:
            log_probe(
                bigquery.Client(project=GCP_PROJECT),
                result.get("report_name", _default_report_name()),
                job_identity,
                fingerprint,
                "applied" if status == "success" else "failed",
                detail="; ".join(errors)[:1000] if errors else "",
                snapshot=result.get("probe_snapshot"),
            )
        except Exception:
            log.exception("Failed to log probe result.")

    record_dispatch_outcome(status, detail="; ".join(errors) if errors else "")
    record_breaker_evidence(status, detail="; ".join(errors) if errors else "")
    if status == "failed":
        maybe_send_screens_alert("; ".join(errors) if errors else "")

    end_time = datetime.now(timezone.utc)
    report = {
        **_report_identity(result),
        "status":           status,
        "start_time":       start_time.isoformat(),
        "end_time":         end_time.isoformat(),
        "duration_seconds": int((end_time - start_time).total_seconds()),
        "rows_fetched":     result.get("rows_fetched", 0),
        "rows_written":     result.get("rows_written", 0),
        "events":           result.get("events", []),
        "errors":           errors,
        "run_mode":         RUN_MODE,
        "email_role":       EMAIL_ROLE,
        "batch_kind":       batch[1],
        "probe":            result.get("probe", {}),
        "extractions":      result.get("extractions", []),
    }

    # A failed attempt that Cloud Run retries has already mailed its failure;
    # the retry mails only if it succeeds.
    task_attempt = int(os.environ.get("CLOUD_RUN_TASK_ATTEMPT", "0"))
    own_email, digest = email_plan(status, EMAIL_ROLE, RUN_MODE, EMAIL_MODE)
    if OUTPUT_MODE == "bigquery" and own_email and (status == "success" or task_attempt == 0):
        try:
            send_report(report)
        except Exception:
            log.exception("Failed to send report email.")
    if OUTPUT_MODE == "bigquery" and digest:
        send_batch_digest(batch)

    if error is not None:
        raise error

    return report


def start_post_run_job():
    """Start POST_RUN_JOB (Cloud Run Admin API v2 :run, no overrides, so
    roles/run.invoker is enough). Returns once the execution is created."""
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    url = (f"https://run.googleapis.com/v2/projects/{GCP_PROJECT}/locations/{GCP_REGION}"
           f"/jobs/{POST_RUN_JOB}:run")
    response = AuthorizedSession(credentials).post(url, json={}, timeout=60)
    response.raise_for_status()
    log.info(f"Started {POST_RUN_JOB}: {response.json().get('metadata', {}).get('name', '')}")


def send_batch_digest(batch: tuple):
    """The last job's digest of its whole batch. Never raises: the run's own
    result is already logged, and a lost digest must not fail the run."""
    try:
        bq = bigquery.Client(project=GCP_PROJECT)
        digest = collect_batch(bq, *batch)
        send_digest({
            **digest,
            "health":         batch_health(bq),
            "gcp_project":    GCP_PROJECT,
            "bq_dataset":     BQ_DATASET,
            "time_zone":      REPORT_TIME_ZONE,
            "execution_name": os.environ.get("CLOUD_RUN_EXECUTION", ""),
        })
    except Exception:
        log.exception(f"Failed to send the digest for batch {batch[0]}.")


if __name__ == "__main__":
    run_and_report()
