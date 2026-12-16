"""Shipper History month windows (2026-12-01): Plex treats ShipDateEnd as an inclusive date, so
November's window also returns 12-01's lines and December's returns them again. The read keeps one
copy; a line twice inside ONE window is still an error.

    python -m pytest tests/test_screen_history_windows.py
"""
import datetime as dt
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
for name in ("playwright", "playwright.sync_api"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["playwright.sync_api"].sync_playwright = None

import plex_live_screens as pls  # noqa: E402


def row(key, ship_utc):
    return {"ShipperLineKey": key, "ShipperNo": f"SH{key}", "ShipDate": ship_utc, "CarrierText": ""}


class Page:
    def goto(self, *a, **k):
        pass


def run(monkeypatch, by_month, today=dt.date(2026, 12, 1)):
    def post_json(pg, url, ctx, label, body):
        return {"Data": {"Rows": by_month.get(body[0]["ShipDateStart"][:7], [])}}
    monkeypatch.setattr(pls, "post_json", post_json)
    monkeypatch.setattr(pls, "START", dt.date(2026, 11, 1))
    return pls.fetch_history(Page(), today, None)


def test_inclusive_end_date_line_is_kept_once(monkeypatch):
    dec1 = row(35685436, "2026-12-01T08:41:00Z")     # SH00538, 01:41 MT on 12-01
    out = run(monkeypatch, {"2026-11": [row(1, "2026-11-20T15:00:00Z"), dec1], "2026-12": [dec1]})
    assert [o["shipper_line_key"] for o in out] == [1, 35685436]
    assert out[1]["ship_date"] == "2026-12-01"


def test_same_line_twice_in_one_window_still_fails(monkeypatch):
    r = row(7, "2026-11-20T15:00:00Z")
    with pytest.raises(RuntimeError, match="twice in one window"):
        run(monkeypatch, {"2026-11": [r, r]})
