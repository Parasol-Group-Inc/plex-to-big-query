"""Tests for the A&O ingest endpoint (deploy/ao_ingest/app.py, draft 2026-12-14). No BigQuery: a fake client."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deploy" / "ao_ingest"))
import app as ao  # noqa: E402

KEY = "test-key-123"


class FakeBQ:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def insert_rows_json(self, table, rows, row_ids=None):
        self.calls.append((table, rows, row_ids))
        return [{"index": 0, "errors": ["boom"]}] if self.fail else []


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AO_INGEST_KEYS", f"old-key,{KEY}")
    fake = FakeBQ()
    monkeypatch.setattr(ao, "_bq", fake)
    c = ao.app.test_client()
    c.fake = fake
    return c


def status_event(**kw):
    e = {"event_id": "pw1-20261214-081500", "event_type": "status", "workcenter": "Preweigh 1",
         "start_time": "2026-12-14T08:15:00-07:00", "end_time": "2026-12-14T08:47:30-07:00",
         "status": "down", "reason": "Scale not responding"}
    e.update(kw)
    return e


def post(c, events, key=KEY):
    return c.post("/v1/events", json={"sender": "A&O", "events": events}, headers={"X-Api-Key": key})


def test_status_event_is_stored_in_utc_with_its_id_as_insert_id(client):
    r = post(client, [status_event()])
    assert r.status_code == 200 and r.get_json() == {"accepted": 1}
    table, rows, ids = client.fake.calls[0]
    assert table.endswith("PlexOps.ao_machine_events")
    assert ids == ["pw1-20261214-081500"]
    assert rows[0]["start_time"] == "2026-12-14T15:15:00+00:00"
    assert rows[0]["status"] == "down" and rows[0]["sender"] == "A&O"
    assert '"reason":"Scale not responding"' in rows[0]["payload"]


def test_wrong_or_missing_key_is_refused(client):
    assert post(client, [status_event()], key="nope").status_code == 401
    assert post(client, [status_event()], key="").status_code == 401
    assert post(client, [status_event()], key="old-key").status_code == 200  # rotation: both keys work
    assert len(client.fake.calls) == 1


def test_no_key_configured_refuses_everything(client, monkeypatch):
    monkeypatch.setenv("AO_INGEST_KEYS", "")
    assert post(client, [status_event()]).status_code == 503


def test_one_bad_event_refuses_the_whole_batch_and_lists_why(client):
    bad = status_event(event_id="b2", start_time="2026-12-14 08:15:00")  # no offset
    r = post(client, [status_event(), bad])
    assert r.status_code == 422
    body = r.get_json()
    assert body["events"][0]["index"] == 1 and "start_time" in body["events"][0]["errors"][0]
    assert client.fake.calls == []


@pytest.mark.parametrize("change, field", [
    ({"event_type": "speed"}, "event_type"),
    ({"status": "broken"}, "status"),
    ({"workcenter": ""}, "workcenter"),
    ({"event_id": "has space"}, "event_id"),
    ({"end_time": "2026-12-14T08:00:00-07:00"}, "end_time is before"),
    ({"start_time": "2099-01-01T00:00:00Z", "end_time": None}, "future"),
])
def test_each_field_is_checked(client, change, field):
    r = post(client, [status_event(**change)])
    assert r.status_code == 422
    assert any(field in m for m in r.get_json()["events"][0]["errors"])


def test_count_and_oee_events(client):
    count = {"event_id": "c1", "event_type": "count", "workcenter": "Bottling Line 2",
             "start_time": "2026-12-14T08:00:00-07:00", "end_time": "2026-12-14T08:15:00-07:00",
             "good_qty": 860, "scrap_qty": 4, "ideal_rate_per_hour": 3544.2, "job_no": "2121", "part_no": "90123-00VOX-0"}
    oee = {"event_id": "o1", "event_type": "oee", "workcenter": "Bottling Line 2", "workcenter_key": 86877,
           "start_time": "2026-12-14T06:00:00-07:00", "end_time": "2026-12-14T14:30:00-07:00",
           "availability": 0.82, "performance": 0.91, "quality": 0.995, "oee": 0.742}
    assert post(client, [count, oee]).status_code == 200
    rows = client.fake.calls[0][1]
    assert rows[0]["good_qty"] == 860.0 and rows[1]["workcenter_key"] == 86877 and rows[1]["oee"] == 0.742


def test_bad_numbers_are_refused(client):
    e = status_event(event_type="oee", oee=85)  # a percent, not a fraction
    assert post(client, [e]).status_code == 422
    e = status_event(event_type="count", good_qty="860")
    assert post(client, [e]).status_code == 422


def test_open_status_has_no_end_time(client):
    assert post(client, [status_event(end_time=None)]).status_code == 200
    assert client.fake.calls[0][1][0]["end_time"] is None


def test_repeated_id_in_one_batch_is_refused(client):
    assert post(client, [status_event(), status_event()]).status_code == 422


def test_storage_failure_asks_for_a_resend(client, monkeypatch):
    monkeypatch.setattr(ao, "_bq", FakeBQ(fail=True))
    r = post(client, [status_event()])
    assert r.status_code == 503 and "resend" in r.get_json()["error"]


def test_body_shape_and_limits(client):
    assert client.post("/v1/events", data="x", headers={"X-Api-Key": KEY}).status_code == 400
    assert post(client, []).status_code == 400
    many = [status_event(event_id=f"e{i}") for i in range(ao.MAX_EVENTS + 1)]
    assert post(client, many).status_code == 413


def test_health(client):
    assert client.get("/health").get_json() == {"ok": True, "keys_configured": True}
