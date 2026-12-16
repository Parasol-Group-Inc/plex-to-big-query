"""Tests for the watchdog's weekly-backup completeness check (watchdog.py, 2026-12-01). Pure helpers only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import watchdog as w  # noqa: E402

SQL = (Path(__file__).resolve().parent.parent / "terraform" / "backup_snapshots.sql").read_text()


def test_backup_list_reads_every_listed_table():
    listed = w.backup_list(SQL)
    assert "PlexProd.msl_demand_daily" in listed
    assert "PlexProd.manual_data_access" in listed
    assert "VoxScorecardsLive.stalled_won_lost_18409621334" in listed
    assert all(t.count(".") == 1 for t in listed)
    assert len(listed) == len(set(listed)) >= 30


def test_renamed_table_is_gone_from_the_list():
    # 11-23 and 11-30: the Monday board's old table name stopped the loop.
    assert "VoxScorecardsLive.stalled_win_lost_18409621334" not in w.backup_list(SQL)


def test_gaps_name_the_tables_the_2026_11_30_set_lacked():
    listed = ["PlexOps.etl_schedule", "VoxScorecardsLive.stalled_won_lost_18409621334",
              "PlexProd.part_usage_monthly", "PlexProd.manual_data_access"]
    newest = ["PlexOps__etl_schedule_20261130", "PlexProd__job_run_log_20261130"]
    assert w.backup_list_gaps(listed, newest) == listed[1:]


def test_no_gaps_when_every_listed_table_is_in_the_set():
    listed = ["PlexOps.etl_schedule", "PlexProd.part_usage_monthly"]
    newest = ["PlexOps__etl_schedule_20261207", "PlexProd__part_usage_monthly_20261207", "PlexOps__picking_move_log_20261207"]
    assert w.backup_list_gaps(listed, newest) == []


def test_required_list_now_holds_the_picking_record():
    # 12-03: pick_events (every pick and rule change) had no weekly snapshot.
    assert "PlexOps.pick_events" in w.backup_list(SQL)


def test_datasets_cover_every_hand_built_dataset():
    ds = w.backup_datasets(SQL)
    for d in ("PlexOps", "PlexProd", "PlexTest", "VoxScorecardsLive", "plex_fg_prices", "plex_mirror",
              "sandbox", "QuickBooksSandbox"):
        assert d in ds
    assert "Backups" not in ds and "ScorecardSandbox" not in ds


def test_skipped_tables_match_the_sql():
    # The watchdog must skip exactly what the query skips, or it reports false gaps.
    assert w.backup_skipped("raw_Sales_v_PO") and w.backup_skipped("live_order_releases")
    assert w.backup_skipped("data_freshness_facts")
    assert not w.backup_skipped("pick_events") and not w.backup_skipped("email_log")
    for frag in ("NOT STARTS_WITH(table_name, 'raw_')", "NOT STARTS_WITH(table_name, 'live_')",
                 "'data_freshness_facts'", "table_type = 'BASE TABLE'"):
        assert frag in SQL


def test_definitions_backup_is_read_only_outside_backups():
    sql = (Path(__file__).resolve().parent.parent / "terraform" / "backup_definitions.sql").read_text()
    import re
    targets = re.findall(r"(?:INSERT INTO|CREATE TABLE IF NOT EXISTS)\s+`([^`]+)`", sql)
    assert targets and all(t.startswith("voxdatalake.Backups.") for t in targets)
    assert "DELETE" not in sql.upper().replace("DELETED", "") and "DROP " not in sql.upper()
