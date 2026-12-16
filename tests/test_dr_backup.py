"""Off-project copies (scripts/dr/, since 2026-12-03). No cloud calls: the SQL and code are read as
text, and the watchdog check runs against a fake query helper.

    python -m pytest tests/test_dr_backup.py
"""
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import watchdog as w  # noqa: E402

SNAP = (ROOT / "terraform" / "backup_snapshots.sql").read_text()
DRSQL = (ROOT / "scripts" / "dr" / "dr_copy_weekly.sql").read_text()
MIRROR = (ROOT / "scripts" / "dr" / "secret_mirror" / "main.py").read_text()
SETUP = (ROOT / "scripts" / "dr" / "setup_dr.sh").read_text()


def _filters(sql):
    return re.search(r"WHERE table_schema IN UNNEST\(datasets\)(.*?)\)", sql, re.S).group(1).split()


def test_dr_copy_covers_the_same_tables_as_the_weekly_snapshots():
    assert w.backup_datasets(SNAP) == w.backup_datasets(DRSQL)
    assert _filters(SNAP) == _filters(DRSQL)
    assert "'Backups.object_definitions'" in DRSQL   # every view's SQL goes off-project too


def test_dr_copy_writes_only_inside_the_dr_project():
    targets = re.findall(r"(?:CREATE TABLE IF NOT EXISTS|INSERT INTO)\s+`([^`]+)`", DRSQL)
    assert targets and all(t.startswith("{DR}.") for t in targets)
    # sources are only read: voxdatalake appears after COPY or FROM, never as a target
    assert not re.search(r"(?:INSERT INTO|CREATE[^`]*|DELETE FROM|UPDATE|DROP TABLE)\s+`voxdatalake\.", DRSQL)
    assert "COPY `voxdatalake." in DRSQL


def test_secret_mirror_never_writes_to_the_source_project():
    for call in re.findall(r"client\.(create_secret|add_secret_version)\((.*?)\)", MIRROR, re.S):
        assert "{DR}" in call[1] and "{SOURCE}" not in call[1]
    assert not re.search(r"\.(delete_secret|destroy_secret_version|disable_secret_version)\(", MIRROR)
    assert "payload.data" not in MIRROR.split("print(")[-1]   # values never printed


def test_setup_only_grants_read_roles_on_the_source_project():
    loops = re.findall(r'for role in ([^;]+); do\s+gcloud projects add-iam-policy-binding "\$(\w+)"', SETUP)
    src_roles = [r for roles, target in loops if target == "SRC" for r in roles.split()]
    assert src_roles and all(r.endswith(("Viewer", "secretAccessor", "viewer")) for r in src_roles)
    commands = "\n".join(l for l in SETUP.splitlines() if not l.lstrip().startswith(("echo", "#")))
    assert "bq query" not in commands and "bq rm" not in commands and "gcloud storage rm" not in commands


def fake(rows=None, fail=None):
    def q(c, sql, **p):
        if fail:
            raise RuntimeError(fail)
        return rows or []
    return q


class Row:
    def __init__(self, **k):
        self.__dict__.update(k)


def test_dr_check_is_skipped_until_the_project_exists(monkeypatch):
    monkeypatch.setattr(w, "DR_PROJECT", "")
    assert w.check_dr_copy(None, None) == []


def test_dr_check_flags_stale_failed_or_unreadable(monkeypatch):
    monkeypatch.setattr(w, "DR_PROJECT", "voxdatalake-dr")
    now = dt.datetime.now(dt.timezone.utc)
    monkeypatch.setattr(w, "q", fake([Row(run_at=now - dt.timedelta(days=2), tables=170, failed=0, detail="")]))
    assert w.check_dr_copy(None, None) == []
    monkeypatch.setattr(w, "q", fake([Row(run_at=now - dt.timedelta(days=12), tables=170, failed=0, detail="")]))
    assert "last ran" in w.check_dr_copy(None, None)[0]
    monkeypatch.setattr(w, "q", fake([Row(run_at=now, tables=170, failed=2, detail="a: x | b: y")]))
    assert "missed 2 of 170" in w.check_dr_copy(None, None)[0]
    monkeypatch.setattr(w, "q", fake(fail="Access Denied: dr_meta\nmore"))
    assert "Cannot read" in w.check_dr_copy(None, None)[0]
    monkeypatch.setattr(w, "q", fake([]))
    assert "never run" in w.check_dr_copy(None, None)[0]
