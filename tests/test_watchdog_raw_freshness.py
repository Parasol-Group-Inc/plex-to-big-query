"""Tests for the watchdog's raw_freshness exemption of Label Design-only tables (2026-12-14). Pure helpers."""
import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import watchdog as w  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 14, 6, 12, tzinfo=w.DEN)  # the false alert of 12-14


def rows(*names):
    return [SimpleNamespace(table_id=n) for n in names]


def test_set_is_exactly_the_tables_only_label_design_extracts():
    owners = {}
    for f in (ROOT / "reports").glob("*.yaml"):
        d = yaml.safe_load(f.read_text())
        for e in d.get("extractions") or []:
            owners.setdefault(e["bq_table"], set()).add(d["report_name"])
    assert w.LABEL_DESIGN_ONLY_RAW == {t for t, r in owners.items() if r == {"label_design"}}


def test_recent_clean_probe_clears_the_label_design_tables_only():
    stale = rows("raw_Part_v_Priority", "raw_Sales_v_PO_Line_Note", "raw_Part_v_Part")
    probe = dt.datetime(2026, 12, 14, 13, 1, tzinfo=UTC)  # 06:01 MT
    assert [r.table_id for r in w.stale_after_probe(stale, probe, NOW, 30)] == ["raw_Part_v_Part"]


def test_no_probe_inside_the_window_still_alerts():
    stale = rows("raw_Part_v_Priority")
    probe = dt.datetime(2026, 12, 12, 0, 45, tzinfo=UTC)  # Fri 17:45 MT, 36 h before
    assert w.stale_after_probe(stale, probe, NOW, 30) == stale
    assert w.stale_after_probe(stale, None, NOW, 30) == stale


def test_weekend_window_covers_friday_evening_probe():
    sunday = dt.datetime(2026, 12, 13, 22, 0, tzinfo=w.DEN)
    probe = dt.datetime(2026, 12, 12, 0, 45, tzinfo=UTC)
    assert w.stale_after_probe(rows("raw_Part_v_Attribute"), probe, sunday, 84) == []
