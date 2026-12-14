"""Plex API failures (2026-12-11): retries in the fetch, and the watchdog mails a Plex-side
error only on its 3rd run in a row (a key problem on the 2nd)."""
import io
import types
import urllib.error

import pytest

import plex_api_lag
import watchdog


def http_err(code):
    return urllib.error.HTTPError("https://connect.plex.com/x", code, "boom", {}, io.BytesIO(b""))


def run_get(outcomes, monkeypatch):
    """_get_json against a fake urlopen that yields each outcome in turn."""
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout):
        o = outcomes[len(calls)]
        calls.append(o)
        if isinstance(o, Exception):
            raise o
        return Resp(o)

    monkeypatch.setattr(plex_api_lag.urllib.request, "urlopen", fake_urlopen)
    slept = []
    try:
        return plex_api_lag._get_json("https://connect.plex.com/x", "k", "s", 5, sleep=slept.append), calls, slept
    except plex_api_lag.PlexApiError as e:
        return e, calls, slept


def test_one_500_then_ok_is_read(monkeypatch):
    got, calls, slept = run_get([http_err(500), b"[1, 2]"], monkeypatch)
    assert got == [1, 2] and len(calls) == 2 and slept == [2]


def test_three_500s_raise_server_after_three_tries(monkeypatch):
    e, calls, _ = run_get([http_err(500)] * 3, monkeypatch)
    assert e.kind == "server" and e.status == 500 and len(calls) == 3 and "3 tries" in str(e)


def test_401_is_auth_and_not_retried(monkeypatch):
    e, calls, slept = run_get([http_err(401)], monkeypatch)
    assert e.kind == "auth" and len(calls) == 1 and slept == []


def test_timeout_is_network_and_retried(monkeypatch):
    e, calls, _ = run_get([TimeoutError("t")] * 3, monkeypatch)
    assert e.kind == "network" and len(calls) == 3


def _check(monkeypatch, err, prev_details):
    """check_odbc_vs_plex with the API raising err and these earlier log details (newest first)."""
    def fake_q(c, sql):
        if "watchdog_log" in sql:
            n = int(sql.rsplit("LIMIT", 1)[1])
            return [types.SimpleNamespace(detail=d, ok=False) for d in prev_details[:n]]
        return [types.SimpleNamespace(t=None, l=None)]
    monkeypatch.setattr(watchdog, "q", fake_q)

    def boom(timeout=60):
        raise err
    monkeypatch.setattr(plex_api_lag, "plex_order_changes", boom)
    return watchdog.check_odbc_vs_plex(None, None)


SERVER = plex_api_lag.PlexApiError("server", "HTTP 500 Internal Server Error (after 3 tries)", 500)
AUTH = plex_api_lag.PlexApiError("auth", "HTTP 401 Unauthorized", 401)
FAILED = "pending: Plex's REST API could not be read for 3 watchdog runs in a row (...)"


@pytest.mark.parametrize("prev,mails", [
    ([], False),                       # 1st failure: pending
    ([FAILED], False),                 # 2nd in a row: still pending
    ([FAILED, FAILED], True),          # 3rd in a row: mail
    ([FAILED, ""], False),             # a good run in between resets the count
])
def test_server_error_mails_on_third_run(monkeypatch, prev, mails):
    out = _check(monkeypatch, SERVER, prev)
    assert len(out) == 1 and out[0].startswith("pending:") != mails
    assert "not our keys" in out[0]


def test_auth_error_mails_on_second_run(monkeypatch):
    assert _check(monkeypatch, AUTH, [])[0].startswith("pending:")
    out = _check(monkeypatch, AUTH, [FAILED])
    assert not out[0].startswith("pending:") and "plex-api-consumer" in out[0]
