"""data_freshness reads stored facts since 2026-12-02 (terraform/refresh_data_freshness.sql).
These check the three callers of PlexOps.refresh_data_freshness: the watchdog's safety-net
check, the screens job's helper and the procedure file itself. No BigQuery: fake clients.

    python -m pytest tests/test_freshness_facts.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import watchdog as w  # noqa: E402


class FakeJob:
    def result(self):
        return []


class FakeClient:
    def __init__(self, fail=None):
        self.sql, self.fail = [], fail

    def query(self, sql, job_config=None):
        self.sql.append(sql)
        if self.fail:
            raise RuntimeError(self.fail)
        return FakeJob()


def test_watchdog_calls_the_refresh_first_for_prod():
    assert w.CHECKS[0][0] == "freshness_facts"
    c = FakeClient()
    assert w.check_freshness_facts(c, None) == []
    assert c.sql == ["CALL `voxdatalake.PlexOps.refresh_data_freshness`('PlexProd')"]


def test_watchdog_reports_a_failed_refresh():
    probs = w.check_freshness_facts(FakeClient(fail="Not found: Routine refresh_data_freshness\nmore"), None)
    assert len(probs) == 1 and "may be stale" in probs[0] and "Not found: Routine" in probs[0]
    assert "more" not in probs[0]


def test_procedure_checks_metadata_before_reading_tables():
    sql = (ROOT / "terraform" / "refresh_data_freshness.sql").read_text()
    # the early RETURN comes before the MERGE that reads the raw tables
    assert sql.index("RETURN;") < sql.index("MERGE")
    # every table it reads is in the change check, so a change always triggers a rebuild
    checked = set(re.search(r"table_id IN \(([^)]*)\)", sql).group(1).replace("'", "").replace("\n", "").replace(" ", "").split(","))
    read = set(re.findall(r"\.(?:\{ds\}|PlexProd)\.((?:raw|live)_\w+)`", sql))
    assert read and read <= checked
    # main.py's trigger list = the raw tables the procedure reads
    src = (ROOT / "main.py").read_text()
    inputs = set(re.findall(r'"(raw_\w+)"', src[src.index("FRESHNESS_INPUTS = {"):src.index("}", src.index("FRESHNESS_INPUTS = {"))]))
    assert inputs == {t for t in read if t.startswith("raw_")}


def test_screens_job_refresh_never_raises(capsys):
    import screen_recon as sr
    c = FakeClient(fail="boom")
    sr.refresh_freshness(c)
    assert "not refreshed" in capsys.readouterr().out
    ok = FakeClient()
    sr.refresh_freshness(ok)
    assert ok.sql == ["CALL `voxdatalake.PlexOps.refresh_data_freshness`('PlexProd')"]
