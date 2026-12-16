"""watchdog.check_picking_apps (2026-12-03): the test and production picking apps run the same build."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watchdog as w  # noqa: E402

NOW = dt.datetime(2026, 12, 10, 12, tzinfo=dt.timezone.utc)


def t(days):
    return NOW - dt.timedelta(days=days)


def test_same_build_or_only_one_app_is_fine():
    assert w.picking_apps_drift({"picking-app": ("abc", t(9)), "picking-app-prod": ("abc", t(9))}, NOW) == []
    assert w.picking_apps_drift({"picking-app": ("abc", t(9))}, NOW) == []


def test_an_experiment_on_test_is_fine_for_two_days():
    assert w.picking_apps_drift({"picking-app": ("new", t(1)), "picking-app-prod": ("old", t(5))}, NOW) == []


def test_drift_past_two_days_is_reported():
    p = w.picking_apps_drift({"picking-app": ("new", t(3)), "picking-app-prod": ("old", t(8))}, NOW)
    assert len(p) == 1 and "picking-app on new" in p[0] and "picking-app-prod on old" in p[0] and "for 3 days" in p[0]
