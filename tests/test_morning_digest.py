"""Morning digest (2026-12-01): Jennilyn gets one email a day built from PlexOps.email_log
instead of every ETL email. Pure parts only: classification, excerpts, digest content, and that
nothing is logged outside a Cloud Run job.

    python -m pytest tests/test_morning_digest.py
"""
import datetime as dt
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    import sendgrid  # noqa: F401
except ImportError:  # a laptop without the package: stub it (these tests never send)
    for name in ("sendgrid", "sendgrid.helpers", "sendgrid.helpers.mail"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["sendgrid"].SendGridAPIClient = object
    for n in ("Mail", "Attachment", "FileContent", "FileName", "FileType", "Disposition", "ContentId"):
        setattr(sys.modules["sendgrid.helpers.mail"], n, object)

import email_utils  # noqa: E402
import watchdog  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 2, 14, 10, tzinfo=UTC)          # 07:10 MT


def mail(subject, body, env="prod", action=None, minutes_ago=60, error=None):
    return {"sent_at": NOW - dt.timedelta(minutes=minutes_ago), "environment": env, "kind": "x",
            "subject": subject, "body_text": body, "error": error,
            "needs_action": email_utils.email_needs_action(subject, body) if action is None else action}


def test_needs_action_from_subject_or_report_status():
    assert email_utils.email_needs_action("[Plex ETL] - ACTION NEEDED: Watchdog: x — 2026-12-01", "")
    assert email_utils.email_needs_action("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: PARTIAL\n")
    assert email_utils.email_needs_action("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: FAILED\n")
    assert not email_utils.email_needs_action("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: SUCCESS\n")
    assert not email_utils.email_needs_action("[Plex ETL] - Digest — 2026-12-01", "Batch ...")


def test_not_logged_outside_cloud_run(monkeypatch):
    monkeypatch.delenv("CLOUD_RUN_JOB", raising=False)
    monkeypatch.delenv("EMAIL_LOG", raising=False)
    called = []
    monkeypatch.setitem(sys.modules, "google.cloud.bigquery", types.SimpleNamespace(Client=lambda **k: called.append(1)))
    email_utils._log_email("s", "t", ["a@x"], "b@x", "report", 202, None)
    assert called == []


def test_excerpts():
    report = "Status: FAILED\nDate: x\n\nwhy\n\nERRORS\n  - ODBC connection failed: 08S01\n\nNOTES\n"
    assert watchdog.email_excerpt(report) == "- ODBC connection failed: 08S01"
    alert = ("Watchdog: x — 2026-12-01\n\nThe watchdog checks...\n\nscreens_job: Plex screen 'history' failed\n"
             "\nWhat to do:\n1. ...")
    assert watchdog.email_excerpt(alert) == "screens_job: Plex screen 'history' failed"


def test_digest_action_first_then_grouped_info_then_test():
    emails = [
        mail("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: SUCCESS\n", minutes_ago=600),
        mail("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: SUCCESS\n", minutes_ago=300),
        mail("[Plex ETL] - ACTION NEEDED: Watchdog: screens — 2026-12-01",
             "h\n\nsummary\n\nscreens_job: history failed\n", minutes_ago=200),
        mail("[Plex ETL] - Sales: Sales Orders — 2026-12-01", "Status: FAILED\n", env="test"),
    ]
    d = watchdog.build_digest(emails, NOW - dt.timedelta(hours=13), NOW - dt.timedelta(hours=24), NOW)
    assert d["headline"] == "Morning Digest: 1 to check" and d["severity"] == "action"
    assert d["kind"] == "morning_digest"
    labels = [a for a, _ in d["facts"]]
    assert labels[0].endswith("Watchdog: screens")
    assert ("Sales: Sales Orders", "2 email(s), nothing to do") in d["facts"]
    assert ("Test environment", "1 email(s), 1 flagged (test only, no business impact)") in d["facts"]
    assert labels[-1] == "Monday scorecards sync"


def test_digest_all_clear_and_stale_monday():
    d = watchdog.build_digest([], NOW - dt.timedelta(hours=30), NOW - dt.timedelta(hours=24), NOW)
    assert d["headline"] == "Morning Digest: all clear" and d["severity"] == "info"
    assert "over 26 h ago" in d["facts"][-1][1]


class FakeBQ:
    def __init__(self, last):
        self.last = last


def test_digest_due_once_a_day(monkeypatch):
    monkeypatch.setattr(watchdog, "DIGEST_TO", "j@x")
    sent = []
    monkeypatch.setitem(sys.modules, "email_utils", types.SimpleNamespace(
        send_ops_alert=lambda d, to=None: sent.append((d["headline"], to)) or True))

    def fake_q(c, sql, **p):
        if "morning_digest" in sql and "watchdog_log" in sql:
            return [types.SimpleNamespace(t=c.last)]
        if "email_log" in sql:
            return []
        return [types.SimpleNamespace(t=None)]
    monkeypatch.setattr(watchdog, "q", fake_q)
    early = dt.datetime(2026, 12, 2, 6, 40, tzinfo=watchdog.DEN)
    at7 = dt.datetime(2026, 12, 2, 7, 10, tzinfo=watchdog.DEN)
    assert watchdog.maybe_send_digest(FakeBQ(None), early) is None                      # before 7
    r = watchdog.maybe_send_digest(FakeBQ(None), at7)
    assert r[0] == "morning_digest" and r[1] and sent == [("Morning Digest: all clear", ["j@x"])]
    today_sent = dt.datetime(2026, 12, 2, 14, 10, tzinfo=UTC)
    assert watchdog.maybe_send_digest(FakeBQ(today_sent), at7.replace(minute=40)) is None  # already today
    monkeypatch.setattr(watchdog, "DIGEST_TO", "")
    assert watchdog.maybe_send_digest(FakeBQ(None), at7) is None                         # no recipients
