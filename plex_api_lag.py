"""Is Plex's ODBC copy behind? One measure for every alert (since 2026-11-12).

The old measure was the age of ODBC's newest change. That age also grows when nobody works
in Plex (nights, weekends), so it raised false alarms on 11-12 02:11 (watchdog, 6.1 h) and
07:21 (screens digest, "554 min behind" for lines under an hour old). Plex's REST API
(connect.plex.com) returns every sales order with its modifiedDate in about a second. The
question every check now asks is: "is there a change in Plex, older than X, that ODBC does
not have?" A quiet night gives 0; a frozen ODBC (11-10) grows minute by minute.

Limits: it watches sales orders only (Sales_v_PO.Update_Date vs the API's modifiedDate). A freeze
on a day with production and shipping but no order edits shows only through the other checks
(the screens' revenue/shipments comparison, raw freshness). An API that cannot be read makes the
watchdog say so (pending, then mailed); main.py and the screens job fall back to the old age.

Used by watchdog.py (odbc_vs_plex), main.py (the stale-data email) and
scripts/screen_recon.py (the "behind" verdict). Docs: docs/ODBC_VS_SCREENS.md.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import socket
import time
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
DEN = ZoneInfo("America/Denver")
PROJECT = os.environ.get("GCP_PROJECT", "voxdatalake")
PLEX_API_BASE = os.environ.get("PLEX_API_BASE", "https://connect.plex.com")
PLEX_API_SECRETS = (os.environ.get("SECRET_PLEX_API_CONSUMER_KEY", "plex-api-consumer-key"),
                    os.environ.get("SECRET_PLEX_API_CONSUMER_SECRET", "plex-api-consumer-secret"))
SLACK_MIN = 5   # clock skew and same-minute saves between Plex's API and its ODBC copy
MIN_ORDERS = int(os.environ.get("PLEX_API_MIN_ORDERS", "100"))


class PlexApiError(Exception):
    """Plex's REST API could not be read. `kind` says whose problem it is (2026-12-11):
    auth    - 401/403: our key or secret (does not fix itself)
    server  - 5xx / 429: Plex's side (12-11: a 500 for ~1 h, then fine)
    network - timeout, DNS, connection reset
    answer  - a 200 whose body is not a full order list"""

    def __init__(self, kind: str, detail: str, status: int | None = None):
        super().__init__(detail)
        self.kind, self.status = kind, status


RETRY_WAITS_S = (2, 5)   # 3 tries in all; only server and network errors are retried


def _classify(e: Exception) -> PlexApiError:
    if isinstance(e, PlexApiError):
        return e
    if isinstance(e, urllib.error.HTTPError):
        kind = "auth" if e.code in (401, 403) else "server" if e.code >= 500 or e.code == 429 else "answer"
        return PlexApiError(kind, f"HTTP {e.code} {e.reason}", e.code)
    if isinstance(e, (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError)):
        return PlexApiError("network", f"{type(e).__name__}: {str(e)[:150]}")
    return PlexApiError("answer", f"{type(e).__name__}: {str(e)[:150]}")


def _get_json(url: str, key: str, sec: str, timeout: int, waits=RETRY_WAITS_S, sleep=time.sleep):
    """GET with retries for passing errors (5xx, 429, network). Raises PlexApiError."""
    req = urllib.request.Request(url, method="GET", headers={
        "X-Plex-Connect-Api-Key": key, "X-Plex-Connect-Api-Secret": sec, "Accept": "application/json"})
    for attempt in range(len(waits) + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            err = _classify(e)
            if err.kind not in ("server", "network") or attempt == len(waits):
                if attempt:
                    err.args = (f"{err.args[0]} (after {attempt + 1} tries)",)
                raise err from e
            print(f"  plex api: {err.args[0]}, retrying in {waits[attempt]} s")
            sleep(waits[attempt])


def plex_order_changes(timeout: int = 60) -> list[dt.datetime]:
    """Every sales order's modifiedDate (UTC) from Plex's REST API. GET only.
    Retries passing errors; raises PlexApiError (with .kind) when it still cannot read."""
    from google.cloud import secretmanager
    sm = secretmanager.SecretManagerServiceClient()
    key, sec = (sm.access_secret_version(request={"name": f"projects/{PROJECT}/secrets/{n}/versions/latest"})
                .payload.data.decode("utf-8").strip() for n in PLEX_API_SECRETS)
    orders = _get_json(f"{PLEX_API_BASE}/sales/v1/orders", key, sec, timeout)
    # The endpoint returns every order in one list (paging parameters are ignored; 640 on 11-12).
    # A short or odd answer would read as "nothing missing", so treat it as unreadable instead.
    if not isinstance(orders, list) or len(orders) < MIN_ORDERS:
        raise PlexApiError("answer", f"Plex API returned {len(orders) if isinstance(orders, list) else type(orders).__name__} "
                         f"orders (expected {MIN_ORDERS}+)")
    out = []
    for o in orders:
        m = o.get("modifiedDate")
        if m:
            try:
                out.append(dt.datetime.fromisoformat(m.replace("Z", "+00:00")).astimezone(UTC))
            except ValueError:
                pass
    return out


def mt_to_utc(v):
    """ODBC returns naive Mountain-time datetimes; make them aware UTC (None stays None)."""
    if v is None:
        return None
    if isinstance(v, str):
        v = dt.datetime.fromisoformat(v)
    if v.tzinfo is None:
        v = v.replace(tzinfo=DEN)
    return v.astimezone(UTC)


def odbc_plex_lag(changes, odbc_newest, as_of, slack_min: int = SLACK_MIN):
    """Pure. changes: Plex API modification times (aware). odbc_newest: the newest order change
    the ODBC side holds (aware). as_of: when that ODBC side was read (now for a live query; the
    load time for our BigQuery copy, so the hours between our own loads never count).

    Returns (lag_min, unseen_count, oldest_unseen): how long the oldest Plex change made before
    as_of, that ODBC lacked at as_of, had been waiting at as_of. (None, 0, None) when there is
    no ODBC reference."""
    if odbc_newest is None or as_of is None:
        return None, 0, None
    edge = odbc_newest + dt.timedelta(minutes=slack_min)
    unseen = sorted(t for t in changes if edge < t <= as_of)
    if not unseen:
        return 0.0, 0, None
    return round((as_of - unseen[0]).total_seconds() / 60, 1), len(unseen), unseen[0]
