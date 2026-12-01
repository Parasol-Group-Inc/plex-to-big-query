"""Picking tracker (2026-12-01): rules, suggestions, event folding, and the screens end to end against a fake
Plex API (no network, events in a temp file). docs/PICKING_TRACKER.md.

    python -m pytest tests/test_picking_tracker.py
"""
import datetime as dt
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "picking_app"))        # plex_api only; its app.py must not shadow ours
sys.path.insert(0, str(ROOT / "deploy" / "picking_tracker"))
import tracker  # noqa: E402

TODAY = dt.date(2026, 12, 1)


def cont(serial, qty, loc="107-02A-01", status="OK", lot="L1", lp=None, part="P1"):
    return {"serialNo": serial, "quantity": qty, "location": loc, "containerStatus": status, "lotNo": lot, "lotId": lot,
            "masterUnitNo": lp, "quantityInventoryUnit": "eaches", "partId": part}


LOCS = tracker.location_index([{"locationCode": c, "locationType": t} for c, t in [
    ("107-02A-01", "Storage"), ("117-14C-05", "Storage"), ("205-01A-01", "Storage"), ("R5-3", "Storage"),
    ("R and D", "Storage"), ("z**DO NOT USE**", "Storage"), ("Pre-Weigh Waste", "Storage"), ("Bottling 6", "Workcenter"),
    ("SCHED - Bottling", "Workcenter"), ("PW - B9", "Storage"), ("Pre-Weigh Staging", "Storage")]])
LOTS = tracker.lot_index([{"id": "L1", "lotNumber": "L1", "useByDateTime": "2054-02-15T07:00:00Z"},
                          {"id": "L2", "lotNumber": "L2", "useByDateTime": "2054-03-13T07:00:00Z"},
                          {"id": "OLD", "lotNumber": "OLD", "useByDateTime": "2026-11-30T07:00:00Z"}])


# ── rules ──
def test_only_ok_or_released_in_allowed_places_and_not_expired():
    cs = [cont("a", 10), cont("b", 10, status="Released"), cont("c", 10, status="Hold"), cont("d", 10, status="Lot Hold"),
          cont("e", 10, loc="205-01A-01"), cont("f", 10, loc="R5-3"), cont("g", 10, loc="R and D"),
          cont("h", 10, loc="z**DO NOT USE**"), cont("i", 10, loc="Pre-Weigh Waste"), cont("j", 10, loc="Bottling 6"),
          cont("k", 10, lot="OLD"), cont("l", 0), cont("m", 10, status="Allocated")]
    out = {c["serial"]: c["why"] for c in tracker.classify(cs, LOCS, LOTS, TODAY, {"a": "other pick"})}
    assert out == {"a": "on pick other pick", "b": None, "c": "Hold", "d": "Lot Hold", "e": "excluded location",
                   "f": "excluded location", "g": "excluded location", "h": "excluded location",
                   "i": "excluded location", "j": "at a line", "k": "expired", "l": "empty", "m": "Allocated"}


def test_fefo_partials_first_then_whole_pallets_then_containers_off_a_pallet():
    # wireframe example: 1 partial (148) + 3 full pallets + 8 containers off a 4th for 25,000 bottles
    cs = [cont("loose-partial", 148, lot="L1")]
    for p in range(4):
        cs += [cont(f"P{p}-{i:02d}", 368, lot="L2", lp=f"M00{p}", loc="117-14C-05") for i in range(20)]
    cs.append(cont("later-lot", 368, lot="L2"))
    cands = tracker.classify(cs, LOCS, LOTS, TODAY)
    plan = tracker.suggest(cands, 25000)
    assert plan[0] == "loose-partial"
    took = sum(c["qty"] for c in cands if c["serial"] in plan)
    assert took >= 25000 and took - 25000 < 368          # never a whole extra container over
    assert sum(1 for s in plan if s.startswith("P3-")) == 8   # 148 + 3*7360 = 22228; 8 more from the 4th pallet
    assert tracker.describe(cands, plan) == "1 partial (148) + 3 pallets + 8 containers off a pallet · 2 locations"


def test_earlier_lot_finished_before_the_next():
    cs = [cont("x2", 50, lot="L2"), cont("x1", 50, lot="L1"), cont("y1", 50, lot="L1")]
    plan = tracker.suggest(tracker.classify(cs, LOCS, LOTS, TODAY), 120)
    assert plan[:2] == ["x1", "y1"] and plan[2] == "x2"


def test_short_takes_everything_eligible():
    cs = [cont("a", 10), cont("b", 10, status="Hold")]
    cands = tracker.classify(cs, LOCS, LOTS, TODAY)
    assert tracker.suggest(cands, 100) == ["a"]


def test_destinations_and_defaults():
    d = tracker.destination_options([{"locationCode": c, "locationType": t} for c, t in [
        ("Bottling 6", "Workcenter"), ("SCHED - Bottling", "Workcenter"), ("PW - B9", "Storage"), ("107-02A-01", "Storage"),
        ("Labeling 2", "Workcenter"), ("Pre-Weigh Staging", "Storage")]])
    assert d["Bottling"] == ["Bottling 6"] and d["Labeling"] == ["Labeling 2"] and d["Blending"] == ["Pre-Weigh Staging", "PW - B9"]
    assert tracker.default_destination([{"workcenterCode": "Bottling 6"}], LOCS) == ("Bottling 6", "Bottling")
    assert tracker.default_destination([{"workcenterCode": "SCHED - Bottling"}], LOCS) == (None, "Bottling")
    assert tracker.default_destination([{"workcenterCode": "SCHED - Pre-weigh"}], LOCS) == (None, "Blending")


def test_business_days_back_skips_weekends():
    assert tracker.business_days_back(dt.date(2026, 12, 1), 5) == dt.date(2026, 11, 25)   # Tue -> previous Wed
    assert tracker.business_days_back(dt.date(2026, 12, 6), 1) == dt.date(2026, 12, 4)    # Sun -> Fri


# ── event folding ──
def ev(kind, data=None, item=None, picker=None, at="2026-12-01T15:00:00+00:00"):
    return {"pick_id": "p1", "kind": kind, "data": data or {}, "item": item, "picker": picker, "actor": "diego@x",
            "event_at": at}


CREATE = ev("create", {"name": "Vox Greens / Bottling 6 / 897", "job_no": "897", "items": [
    {"part_no": "B", "need": 100, "plan": ["s1", "s2"]}, {"part_no": "L", "need": 50, "plan": ["s3"]},
    {"part_no": "X", "need": 5, "include": False}]})


def test_fold_status_progress_and_reopen():
    p = tracker.fold([CREATE])["p1"]
    assert (p["status"], p["n_items"], p["n_done"]) == ("Not started", 2, 0)
    assert tracker.reserved_serials({"p1": p}) == {"s1": p["name"], "s2": p["name"], "s3": p["name"]}
    evs = [CREATE, ev("assign", {"picker_id": "e1", "picker_name": "Marian"}), ev("select", {"serials": ["s1"]}, 0, "Marian"),
           ev("item_done", {"containers": [{"serial": "s1", "qty": 100}], "qty": 100}, 0, "Marian", at="2026-12-01T16:00:00+00:00")]
    p = tracker.fold(evs)["p1"]
    assert (p["status"], p["picker_name"], p["n_done"]) == ("In progress", "Marian", 1)
    assert p["items"][0]["done_by"] == "Marian" and p["items"][0]["selected"] == ["s1"]
    p = tracker.fold(evs + [ev("item_short", {"containers": [], "qty": 0}, 1, "Marian")])["p1"]
    assert (p["status"], p["short"]) == ("Done", True)
    p = tracker.fold(evs + [ev("item_short", {"containers": []}, 1), ev("item_reopen", {}, 1)])["p1"]
    assert p["status"] == "In progress" and p["items"][1]["state"] == "open"
    p = tracker.fold(evs + [ev("cancel", {"reason": "job moved"})])["p1"]
    assert p["status"] == "Cancelled" and not p["open"] and tracker.reserved_serials({"p1": p}) == {}


# ── the screens, against a fake Plex API ──
class FakeApi:
    JOB = {"id": "j-897", "jobNumber": "897", "partId": "fg", "partNumber": "53326-10UABB1-0", "quantity": 100.0,
           "jobStatus": "Scheduled", "jobType": "Sales Order", "dueDate": "2026-12-02T07:00:00Z", "unit": "ea"}
    EMP = [{"id": "e-marian", "firstName": "Marian", "lastName": "R", "position": "Technician I, Warehouse", "status": "Active"},
           {"id": "e-diego", "firstName": "Diego", "lastName": "M", "position": "Supervisor, Warehouse and Inventory", "status": "Active"},
           {"id": "e-jose", "firstName": "Jose", "lastName": "L", "position": "Technician I, Labeling", "status": "Active"}]

    def __init__(self):
        self.containers = {"bottle": [cont("b1", 40, part="bottle"), cont("b2", 40, part="bottle"), cont("b3", 40, part="bottle"),
                                      cont("bh", 40, status="Hold", part="bottle")],
                           "label": [cont("l1", 30, part="label")]}
        self.calls = []

    def get(self, path, **params):
        self.calls.append(path)
        if path == "/scheduling/v1/jobs":
            return [self.JOB]
        if path.endswith("/operations"):
            return [{"operationCode": "Bottling", "workcenterCode": "Bottling 6"}]
        if path == "/engineering/v1/boms":
            return [{"componentPartId": "bottle", "componentPartNumber": "16115-01VOXNU-1", "componentUnitOfMeasure": "eaches",
                     "quantity": 1.0, "active": True},
                    {"componentPartId": "label", "componentPartNumber": "33326-00UABB1-0", "componentUnitOfMeasure": "eaches",
                     "quantity": 1.0, "active": True}]
        if path.startswith("/mdm/v1/parts/"):
            return {"name": {"fg": "VOX | Greens 150ct", "bottle": "BOTTLE | 150cc white", "label": "LABEL | Vox Greens"}[path.rsplit("/", 1)[1]]}
        if path == "/mdm/v1/employees":
            return self.EMP
        if path == "/inventory/v1/inventory-definitions/locations":
            return [{"locationCode": c, "locationType": t} for c, t in [("107-02A-01", "Storage"), ("Bottling 6", "Workcenter")]]
        return None

    def containers_for_part(self, pid):
        return self.containers.get(pid, [])

    def lots_for_part(self, pid):
        return [{"id": "L1", "lotNumber": "L1", "useByDateTime": "2054-01-01T00:00:00Z"}]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PICK_WARM_ON_START", "0")
    monkeypatch.setenv("PICK_STORE", "file")
    monkeypatch.setenv("PICK_EVENTS_FILE", str(tmp_path / "events.jsonl"))
    for m in ("app", "store"):
        sys.modules.pop(m, None)
    import app as tracker_app
    fake = FakeApi()
    monkeypatch.setattr(tracker_app, "api", fake)
    tracker_app._cache.clear()
    tracker_app.app.config["TESTING"] = True
    c = tracker_app.app.test_client()
    c.fake, c.mod = fake, tracker_app
    return c


def token(c, url="/"):
    return re.search(r'name="csrf" value="([^"]+)"', c.get(url).get_data(as_text=True)).group(1)


def test_whole_flow_create_assign_pick_done_recent(client):
    h = client.get("/new?job=897").get_data(as_text=True)
    assert "Greens 150ct / Bottling 6 / 897" in h          # part / destination / job
    assert "Short 70" in h                      # labels: 30 eligible, 100 needed
    tok = token(client, "/new?job=897")
    r = client.post("/picks", data={"csrf": tok, "job_no": "897", "name": "Greens / Bottling 6 / 897", "area": "Bottling",
                                    "dest": "Bottling 6", "picker": "e-marian", "priority": "Urgent", "include_0": "1",
                                    "include_1": "1", "needed_by": "2026-12-02T13:00"}, follow_redirects=True)
    assert "given to Marian R" in r.get_data(as_text=True)
    store = client.mod.store
    (pid, p), = store.picks.items()
    assert p["items"][0]["selected"] == ["b1", "b2", "b3"] and p["items"][1]["selected"] == ["l1"]
    # the picker view lists the plan ticked, and never the Hold container
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    assert len(re.findall(r'name="serial" value="b\d"[^>]*checked', h)) == 3 and "bh" not in h
    # untick one (saved as they tick), mark done with the two
    r = client.post(f"/picks/{pid}/items/0/select", data={"serial": ["b1", "b2"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.get_json()["ok"]
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2"], "picker": "e-marian"})
    client.post(f"/picks/{pid}/items/1/done", data={"csrf": tok, "serial": ["l1"], "picker": "e-marian", "short": "1", "reason": "no more labels"})
    p = store.picks[pid]
    assert p["status"] == "Done" and p["short"] and p["items"][0]["picked"]["qty"] == 80
    assert p["items"][0]["done_by"] == "Marian R"
    # b3 is free again for another pick; b1/b2 are done (moved), so not reserved either
    assert tracker.reserved_serials(store.picks) == {}
    rec = client.get("/recent").get_data(as_text=True)
    assert "Bottling 6" in rec and "b1 b2" in rec and "short" in rec
    # every change is an event, in order
    assert [e["kind"] for e in store.events] == ["create", "select", "item_done", "item_short"]


def test_second_pick_does_not_get_the_same_containers(client):
    tok = token(client, "/new?job=897")
    base = {"csrf": tok, "job_no": "897", "dest": "Bottling 6", "include_0": "1", "include_1": "1", "need_0": "40", "need_1": "30"}
    client.post("/picks", data={**base, "name": "first"})
    client.post("/picks", data={**base, "name": "second"})
    a, b = client.mod.store.picks.values()
    assert a["items"][0]["selected"] == ["b1"] and b["items"][0]["selected"] == ["b2"]
    assert a["items"][1]["selected"] == ["l1"] and b["items"][1]["selected"] == []


def test_board_assign_cancel_and_csrf(client):
    tok = token(client, "/new?job=897")
    client.post("/picks", data={"csrf": tok, "job_no": "897", "name": "x", "dest": "Bottling 6", "include_0": "1"})
    (pid, _), = client.mod.store.picks.items()
    h = client.get("/").get_data(as_text=True)
    assert "Unassigned" in h and "Marian R · none" in h
    assert client.post(f"/picks/{pid}/assign", data={"picker": "e-marian"}).status_code == 400      # no token
    client.post(f"/picks/{pid}/assign", data={"csrf": tok, "picker": "e-marian"})
    assert "Marian R · 1" in client.get("/").get_data(as_text=True)
    client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "job moved"})
    assert client.mod.store.picks[pid]["status"] == "Cancelled"
    assert client.get("/api/version").get_json()["v"] == 3


def test_store_survives_restart(client, tmp_path):
    tok = token(client, "/new?job=897")
    client.post("/picks", data={"csrf": tok, "job_no": "897", "name": "kept", "dest": "Bottling 6", "include_0": "1"})
    from store import Store
    again = Store("test", path=str(tmp_path / "events.jsonl"))
    again.load()
    assert [p["name"] for p in again.picks.values()] == ["kept"]
    assert Store("prod", path=str(tmp_path / "events.jsonl")).picks is None    # other env: nothing loaded yet
