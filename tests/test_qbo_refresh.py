"""The QuickBooks tab's Refresh monthly buttons (scripts/hub/qbo_refresh.py, 2026-12-14)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "hub"))

import pending_tab  # noqa: E402
import qbo_refresh  # noqa: E402


def test_hub_declares_the_connector_the_buttons_call():
    assert pending_tab.CAPABILITIES["mcp"] == qbo_refresh.MCP_CAPABILITY
    assert pending_tab.CAPABILITIES["db"]  # the Pending tab keeps its own


def test_a_button_per_company_and_keys_match_the_procedure():
    keys = [k for k, _, _ in qbo_refresh.COMPANIES]
    assert keys == ["pcs", "qsm", "kaya", "odf", "shipcentral", "sclogistics"]
    page = qbo_refresh.view()
    for k in keys:
        assert f'data-rf-go="{k}"' in page
    assert page.count("disabled>") == len(keys)  # enabled only once the status has loaded


def test_page_never_builds_sql_from_input():
    js = qbo_refresh.js()
    assert "request_refresh`('\" + key + \"')" in js
    assert "COMPANIES.find(c => c[0] === key)" in js  # key must be one of the fixed list first


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_javascript_parses(tmp_path):
    f = tmp_path / "rf.js"
    f.write_text(qbo_refresh.js())
    subprocess.run(["node", "--check", str(f)], check=True)


def test_page_behaviour_in_jsdom(tmp_path):
    """Double click, cooldown, errors, escaping. Needs node + jsdom (npm i jsdom@24.1.0)."""
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True).returncode:
        pytest.skip("node with jsdom not available")
    page = tmp_path / "page.html"
    page.write_text('<!doctype html><html><body><section id="s-qbo"><div class="qv">' + qbo_refresh.view()
                    + "</div></section></body></html>")
    js = tmp_path / "rf.js"
    js.write_text(qbo_refresh.js())
    out = subprocess.run(["node", str(ROOT / "tests" / "js" / "qbo_refresh_page_test.js"), str(page), str(js)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
