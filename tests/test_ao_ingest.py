"""Tests for the A&O ingest endpoint v2 (deploy/ao_ingest, 2026-12-16). Local file store; no BigQuery."""
import base64
import datetime as dt
import importlib
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deploy" / "ao_ingest"))

KEY, ADMIN = "test-key-123", "admin-xyz"


@pytest.fixture
def ao(monkeypatch, tmp_path):
    monkeypatch.setenv("AO_STORE", "file")
    monkeypatch.setenv("AO_LOCAL_DIR", str(tmp_path))
    monkeypatch.setenv("AO_INGEST_KEYS", f"old-key,{KEY}")
    monkeypatch.setenv("AO_ADMIN_KEYS", ADMIN)
    for m in ("app", "ingest", "settings"):
        sys.modules.pop(m, None)
    mod = importlib.import_module("app")
    mod.store.CACHE_SECONDS = 0
    mod.client = mod.app.test_client()
    mod.dir = tmp_path
    return mod


def rows(ao, name):
    p = ao.dir / f"{name}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def msg(**kw):
    m = {"message_id": "PW1-1", "event_time": "2026-12-16T08:15:00-07:00", "trigger": "status_change",
         "workcenter": "Preweigh 1", "status": "Down", "reason": "Scale not responding", "job_no": "2121"}
    m.update(kw)
    return {k: v for k, v in m.items() if v is not None}


def post(ao, body, key=KEY, headers=None, path="/v1/messages"):
    h = {"X-Api-Key": key} if key is not None else {}
    h.update(headers or {})
    return ao.client.post(path, data=json.dumps(body), headers=h, content_type="application/json")


def save(ao, **over):
    s = ao.cfg.with_defaults({})
    for k, v in over.items():
        node = s
        parts = k.split("__")
        for p in parts[:-1]:
            node = node[p]
        node[parts[-1]] = v
    r = ao.client.put("/admin/api/settings", json={"settings": s, "note": "test", "saved_by": "pytest"},
                      headers={"X-Admin-Key": ADMIN})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["version"]


# ------------------------------------------------------------- ingest, defaults

def test_status_change_is_stored_in_utc_with_canonical_status(ao):
    r = post(ao, msg())
    assert r.status_code == 200 and r.get_json() == {"accepted": 1, "metrics": 0}
    (m,) = rows(ao, "ao_messages")
    assert m["event_time"] == "2026-12-16T15:15:00+00:00"
    assert m["status"] == "down" and m["status_raw"] == "Down" and m["settings_version"] == 0
    assert '"reason":"Scale not responding"' in m["payload"]
    (c,) = rows(ao, "ao_ingest_calls")
    assert c["status_code"] == 200


def test_periodic_message_with_counts_and_oee_merges_by_period(ao):
    body = {"messages": [msg(message_id="BL2-9", trigger="periodic", workcenter="Bottling Line 2", status="Running",
                             counts=[{"scope": "shift", "shift": "1", "period_start": "2026-12-16T06:00:00-07:00",
                                      "good_qty": 5210, "scrap_qty": 31},
                                     {"scope": "setup", "good_qty": 3100}],
                             oee=[{"scope": "shift", "shift": "1", "period_start": "2026-12-16T06:00:00-07:00",
                                   "availability": 82, "performance": 0.91, "quality": "99.4%", "oee": 0.742}])]}
    r = post(ao, body)
    assert r.get_json() == {"accepted": 1, "metrics": 2}
    shift, setup = rows(ao, "ao_metrics")
    assert shift["scope"] == "shift" and shift["good_qty"] == 5210 and shift["availability"] == 0.82
    assert shift["quality"] == 0.994 and shift["performance"] == 0.91
    assert setup["scope"] == "setup" and setup["job_no"] == "2121" and setup["period_start"] is None
    assert shift["metric_id"] == "BL2-9:shift:2026-12-16T13:00:00+00:00"


def test_naive_time_is_read_as_mountain_by_default(ao):
    post(ao, msg(event_time="2026-12-16T08:15:00"))
    assert rows(ao, "ao_messages")[0]["event_time"] == "2026-12-16T15:15:00+00:00"


def test_epoch_ms_and_seconds_are_accepted(ao):
    post(ao, {"messages": [msg(message_id="a", event_time=1797462410000), msg(message_id="b", event_time=1797462410)]})
    a, b = rows(ao, "ao_messages")
    assert a["event_time"] == b["event_time"]


def test_missing_id_gets_a_stable_derived_one(ao):
    post(ao, msg(message_id=None))
    post(ao, msg(message_id=None))
    a, b = rows(ao, "ao_messages")
    assert a["message_id"] == b["message_id"] and a["message_id"].startswith("h-")


def test_bad_batch_is_refused_whole_with_every_error(ao):
    r = post(ao, {"messages": [msg(), msg(message_id="x2", event_time="yesterday"), msg(message_id="x3", workcenter=None)]})
    assert r.status_code == 422
    errs = r.get_json()["messages"]
    assert [e["index"] for e in errs] == [1, 2]
    assert "event_time" in errs[0]["errors"][0] and "workcenter" in errs[1]["errors"][0]
    assert rows(ao, "ao_messages") == []
    assert rows(ao, "ao_ingest_calls")[0]["status_code"] == 422


def test_unknown_status_is_kept_as_unknown(ao):
    post(ao, msg(status="Sleeping"))
    m = rows(ao, "ao_messages")[0]
    assert m["status"] == "unknown" and m["status_raw"] == "Sleeping"


def test_message_with_nothing_to_store_is_refused(ao):
    r = post(ao, msg(status=None))
    assert r.status_code == 422 and "nothing to store" in json.dumps(r.get_json())


def test_wrong_key_refused_and_logged_and_rotation_works(ao):
    assert post(ao, msg(), key="nope").status_code == 401
    assert post(ao, msg(), key=None).status_code == 401
    assert post(ao, msg(), key="old-key").status_code == 200
    assert [c["status_code"] for c in rows(ao, "ao_ingest_calls")] == [401, 401, 200]


def test_dry_run_shows_rows_and_stores_nothing(ao):
    r = post(ao, msg(), path="/v1/messages?dry_run=1")
    j = r.get_json()
    assert r.status_code == 200 and j["dry_run"] and j["messages"][0]["status"] == "down"
    assert rows(ao, "ao_messages") == []


def test_old_path_and_bare_list_still_work(ao):
    assert post(ao, [msg()], path="/v1/events").status_code == 200


def test_future_time_refused(ao):
    t = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).isoformat()
    assert post(ao, msg(event_time=t)).status_code == 422


# ------------------------------------------------------------- settings change behaviour

def test_bearer_auth_after_settings_change(ao):
    v = save(ao, auth__mode="bearer")
    assert v == 1
    assert post(ao, msg()).status_code == 401
    assert post(ao, msg(), key=None, headers={"Authorization": f"Bearer {KEY}"}).status_code == 200
    assert rows(ao, "ao_messages")[0]["settings_version"] == 1


def test_basic_and_query_param_auth(ao):
    save(ao, auth__mode="basic")
    tok = base64.b64encode(f"ao:{KEY}".encode()).decode()
    assert post(ao, msg(), key=None, headers={"Authorization": f"Basic {tok}"}).status_code == 200
    save(ao, auth__mode="query_param")
    assert post(ao, msg(message_id="q"), key=None, path=f"/v1/messages?key={KEY}").status_code == 200


def test_custom_header_name(ao):
    save(ao, auth__header_name="X-AO-Token")
    assert post(ao, msg()).status_code == 401
    assert post(ao, msg(), key=None, headers={"X-AO-Token": KEY}).status_code == 200


def test_field_names_status_and_workcenter_maps(ao):
    s = ao.cfg.with_defaults({})
    s["field_names"]["message"].update(workcenter="machine", status="state", event_time="ts")
    s["statuses"]["map"]["auto"] = "running"
    s["workcenters"]["map"] = {"PW-01": "Preweigh 1"}
    ao.client.put("/admin/api/settings", json={"settings": s}, headers={"X-Admin-Key": ADMIN})
    r = post(ao, {"message_id": "m1", "machine": "pw-01", "state": "AUTO", "ts": "2026-12-16T08:00:00-07:00"})
    assert r.status_code == 200, r.get_json()
    m = rows(ao, "ao_messages")[0]
    assert m["workcenter"] == "Preweigh 1" and m["workcenter_raw"] == "pw-01" and m["status"] == "running"


def test_strict_options(ao):
    save(ao, time__require_offset=True, statuses__unknown="reject", workcenters__unknown="reject",
         message_id__required=True)
    r = post(ao, msg(message_id=None, event_time="2026-12-16T08:00:00", status="Sleeping"))
    errs = r.get_json()["messages"][0]["errors"]
    assert r.status_code == 422 and len(errs) == 4


def test_partial_accept_keeps_the_good_ones(ao):
    save(ao, body__partial_accept=True)
    r = post(ao, {"messages": [msg(), msg(message_id="bad", event_time="nope")]})
    j = r.get_json()
    assert r.status_code == 200 and j["accepted"] == 1 and j["rejected"][0]["index"] == 1


def test_single_envelope_refuses_batches(ao):
    save(ao, body__envelope="single")
    assert post(ao, {"messages": [msg()]}).status_code in (400, 422)
    assert post(ao, msg()).status_code == 200


def test_percent_scale_and_scopes(ao):
    save(ao, metrics__percent_scale="percent", metrics__scopes=["shift"])
    ok = msg(oee=[{"scope": "shift", "period_start": "2026-12-16T06:00:00-07:00", "oee": 74}])
    assert post(ao, ok).status_code == 200
    assert rows(ao, "ao_metrics")[0]["oee"] == 0.74
    assert post(ao, msg(message_id="h", oee=[{"scope": "hour", "period_start": "2026-12-16T06:00:00-07:00",
                                              "oee": 74}])).status_code == 422


def test_paused_answers_503_retry_later(ao):
    save(ao, accepting=False)
    r = post(ao, msg())
    assert r.status_code == 503 and r.headers["Retry-After"] == "60"


def test_ip_allowlist(ao):
    save(ao, ip_allowlist=["203.0.113.0/24"])
    assert post(ao, msg(), headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 403
    assert post(ao, msg(), headers={"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}).status_code == 200


# ------------------------------------------------------------- admin

def test_admin_needs_its_own_key(ao):
    assert ao.client.get("/admin/api/state").status_code == 401
    assert ao.client.get("/admin/api/state", headers={"X-Admin-Key": KEY}).status_code == 401
    assert ao.client.get("/admin").status_code == 200  # the page itself holds no data


def test_invalid_settings_are_not_saved(ao):
    s = ao.cfg.with_defaults({})
    s["auth"]["mode"] = "magic"
    s["statuses"]["map"]["x"] = "flying"
    s["time"]["naive_timezone"] = "Mars/Base"
    r = ao.client.put("/admin/api/settings", json={"settings": s}, headers={"X-Admin-Key": ADMIN})
    assert r.status_code == 422 and len(r.get_json()["problems"]) == 3


def test_history_and_try_with_draft_settings(ao):
    save(ao)
    save(ao, auth__mode="bearer")
    st = ao.client.get("/admin/api/state", headers={"X-Admin-Key": ADMIN}).get_json()
    assert st["version"] == 2 and [h["version"] for h in st["history"]] == [2, 1]
    draft = ao.cfg.with_defaults({})
    draft["field_names"]["message"]["workcenter"] = "machine"
    r = ao.client.post("/admin/api/try", json={"body": {"machine": "X", "status": "idle",
                                                        "event_time": "2026-12-16T08:00:00Z"}, "settings": draft},
                       headers={"X-Admin-Key": ADMIN}).get_json()
    assert r["status"] == 200 and r["messages"][0]["workcenter"] == "X"
    assert rows(ao, "ao_messages") == []


def test_recent_lists_calls_and_workcenters(ao):
    post(ao, msg())
    post(ao, msg(), key="nope")
    r = ao.client.get("/admin/api/recent", headers={"X-Admin-Key": ADMIN}).get_json()
    assert [c["status_code"] for c in r["calls"]] == [401, 200]
    assert r["workcenters"][0]["workcenter"] == "Preweigh 1"


# ------------------------------------------------- 12-21: settings for Gerard's open questions

def test_reason_codes_map_required_and_embedded_in_status(ao):
    save(ao, reasons__map={"M01": "Material shortage"}, reasons__unknown="reject",
         reasons__required_for=["down"], reasons__status_separator=" - ")
    assert post(ao, msg(reason="M01")).status_code == 200
    m = rows(ao, "ao_messages")[0]
    assert m["reason"] == "Material shortage" and m["reason_code"] == "M01"
    r = post(ao, msg(message_id="x2", reason=None, status="Down - m01"))
    assert r.status_code == 200, r.get_json()
    m = rows(ao, "ao_messages")[1]
    assert m["status"] == "down" and m["status_raw"] == "Down" and m["reason"] == "Material shortage"
    assert post(ao, msg(message_id="x3", reason=None)).status_code == 422      # down needs a reason
    assert post(ao, msg(message_id="x4", reason="Z99")).status_code == 422     # unknown code refused
    assert post(ao, msg(message_id="x5", reason=None, status="Running")).status_code == 200


def test_count_mode_is_stored_per_metric_row(ao):
    c = [{"scope": "hour", "period_start": "2026-12-16T08:00:00-07:00", "good_qty": 10}]
    o = [{"scope": "day", "period_start": "2026-12-16T00:00:00-07:00", "oee": 0.5}]
    post(ao, msg(counts=c, oee=o))
    save(ao, metrics__count_mode="delta")
    post(ao, msg(message_id="d1", counts=c))
    mets = rows(ao, "ao_metrics")
    assert [x["count_mode"] for x in mets] == ["running_total", None, "delta"]


def test_oee_source_sender_computed_and_fallback(ao):
    apq = {"scope": "shift", "period_start": "2026-12-16T06:00:00-07:00",
           "availability": 0.8, "performance": 0.9, "quality": 0.5}
    post(ao, msg(oee=[dict(apq, oee=0.7)]))
    save(ao, metrics__oee_source="computed")
    post(ao, msg(message_id="c1", oee=[dict(apq, oee=0.7)]))
    save(ao, metrics__oee_source="sender_else_computed")
    post(ao, msg(message_id="c2", oee=[apq]))
    post(ao, msg(message_id="c3", oee=[dict(apq, oee=0.66)]))
    got = [(x["oee"], x["oee_source"]) for x in rows(ao, "ao_metrics")]
    assert got == [(0.7, "sender"), (0.36, "computed"), (0.36, "computed"), (0.66, "sender")]


def test_new_settings_are_validated(ao):
    for bad in ({"metrics": {"count_mode": "sum"}}, {"metrics": {"oee_source": "plex"}},
                {"reasons": {"required_for": ["broken"]}}, {"reasons": {"unknown": "maybe"}}):
        assert ao.cfg.validate(ao.cfg.with_defaults(bad)), bad


def test_admin_form_notices_a_change_to_every_setting(ao):
    """Save is enabled only for settings the page compares: a data-k field, or a key in markDirty's list.
    12-23: reasons.map and reasons.required_for were in neither, so a new reason code could not be saved."""
    page = (Path(ao.cfg.__file__).parent / "admin.html").read_text(encoding="utf-8")
    fields = set(re.findall(r'data-k="([^"]+)"', page))
    listed = set(json.loads(re.search(r'(\["statuses\.map"[^\]]*\])\.forEach', page).group(1)))

    def leaves(d, prefix=""):
        for k, v in d.items():
            path = prefix + k
            if isinstance(v, dict) and k != "map" and path != "field_names":
                yield from leaves(v, path + ".")
            else:
                yield path
    missing = set(leaves(ao.cfg.DEFAULTS)) - fields - listed
    assert not missing, missing
