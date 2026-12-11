"""Picking tracker (2026-12-01): rules, suggestions, event folding, and the screens end to end against a fake
Plex API (no network, events in a temp file). Jennilyn's acceptance tests ("Vox Picking App · Requirements v1")
are marked AT1..AT9. docs/PICKING_TRACKER.md.

    python -m pytest tests/test_picking_tracker.py
"""
import datetime as dt
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "picking_app"))        # plex_api only; its app.py must not shadow ours
sys.path.insert(0, str(ROOT / "deploy" / "picking_tracker"))
import tracker  # noqa: E402

TODAY = dt.date(2026, 12, 1)
RULES = tracker.rules_from(None)


def cont(serial, qty, loc="107-02A-01", status="OK", lot="L1", lp=None, part="P1", uom="eaches"):
    return {"serialNo": serial, "quantity": qty, "location": loc, "containerStatus": status, "lotNo": lot, "lotId": lot,
            "masterUnitNo": lp, "quantityInventoryUnit": uom, "partId": part}


LOCS = tracker.location_index([{"locationCode": c, "locationType": t} for c, t in [
    ("107-02A-01", "Storage"), ("117-14C-05", "Storage"), ("205-01A-01", "Storage"), ("203-01A-01", "Storage"),
    ("R5-3", "Storage"), ("R8-4", "Storage"), ("R and D", "Storage"), ("z**DO NOT USE**", "Storage"),
    ("Pre-Weigh Waste", "Storage"), ("Pre-Weigh Returns", "Storage"), ("Bottling 6", "Workcenter"),
    ("Roll Compaction", "Workcenter"), ("Receiving Inspection", "Storage"), ("QH-1", "Storage"), ("WIP - CSR", "Storage"),
    ("Customer Returns", "Storage"), ("Quality Released Staging", "Storage")]],
    {"QH-1": "Quality Holding", "203-01A-01": "Quality Holding", "205-01A-01": "Quarantine", "R5-3": "Retains",
     "107-02A-01": "Warehouse", "Customer Returns": "Quality Holding", "Quality Released Staging": "Quality Holding"}, RULES)
LOTS = tracker.lot_index([{"id": "L1", "lotNumber": "L1", "useByDateTime": "2054-02-15T07:00:00Z"},
                          {"id": "L2", "lotNumber": "L2", "useByDateTime": "2054-03-13T07:00:00Z"},
                          {"id": "L3", "lotNumber": "L3", "useByDateTime": "2054-06-01T07:00:00Z"},
                          {"id": "OLD", "lotNumber": "OLD", "useByDateTime": "2027-11-30T07:00:00Z",
                           "bestByDateTime": "2026-11-30T07:00:00Z"}])


def cl(cs, reserved=None, lock=None):
    return tracker.classify(cs, LOCS, LOTS, TODAY, RULES, reserved, lock)


# ── rules ──
def test_AT2_never_suggests_excluded_stock():
    cs = [cont("ok", 10), cont("rel", 10, status="Released"), cont("hold", 10, status="Hold"),
          cont("lothold", 10, status="Lot Hold"), cont("alloc", 10, status="Allocated"),
          cont("p205", 10, loc="205-01A-01"), cont("p203", 10, loc="203-01A-01"), cont("r53", 10, loc="R5-3"),
          cont("r84", 10, loc="R8-4"), cont("rd", 10, loc="R and D"), cont("dnu", 10, loc="z**DO NOT USE**"),
          cont("waste", 10, loc="Pre-Weigh Waste"), cont("ret", 10, loc="Pre-Weigh Returns"),
          cont("line", 10, loc="Bottling 6"), cont("roll", 10, loc="Roll Compaction"),
          cont("recv", 10, loc="Receiving Inspection"), cont("qh", 10, loc="QH-1"), cont("csr", 10, loc="WIP - CSR"),
          cont("cret", 10, loc="Customer Returns"), cont("qrs", 10, loc="Quality Released Staging"),
          cont("exp", 10, lot="OLD"), cont("empty", 0)]
    out = {c["serial"]: c["why"] for c in cl(cs)}
    # 201-204 are Plex group Quality Holding: picked from since 12-07 ("just avoid 205", Quarantine)
    assert out.pop("ok") is None and out.pop("rel") is None and out.pop("p203") is None and out.pop("qh") is None
    assert out.pop("qrs") is None                       # Quality Released Staging: picked from since 12-07 (team)
    assert all(out.values()), out
    assert out["r53"] == "Retains" and out["r84"] == "excluded location" and out["p205"] == "Quarantine"
    assert out["cret"] == "excluded location"
    assert out["line"] == out["roll"] == "at a line" and out["exp"] == "expired"           # best-by 11-30 < today
    plan = tracker.suggest(cl(cs), 1000)
    assert sorted(plan) == ["ok", "p203", "qh", "qrs", "rel"]


def test_AT3_partials_first_then_whole_pallets_then_containers_off_a_pallet():
    # wireframe example: 1 partial (148) + 3 full pallets + 8 containers off a 4th for 25,000 bottles
    cs = [cont("loose-partial", 148, lot="L1")]
    for p in range(4):
        cs += [cont(f"P{p}-{i:02d}", 368, lot="L2", lp=f"M00{p}", loc="117-14C-05") for i in range(20)]
    cands = cl(cs)
    plan = tracker.suggest(cands, 25000)
    assert plan[0] == "loose-partial"
    took = sum(c["qty"] for c in cands if c["serial"] in plan)
    assert 25000 <= took < 25000 + 368                     # never a whole extra container over
    assert sum(1 for s in plan if s.startswith("P3-")) == 8
    assert tracker.describe(cands, plan) == "1 partial (148) + 3 pallets + 8 containers off a pallet · 2 locations"


def test_decision1_fifo_then_the_smallest_unit_that_covers():
    # Jennilyn 12-03: "FIFO first, and then the partial logic". An older lot that cannot cover the need is used up
    # whole; in the lot that covers the rest, the smallest unit that covers it, else the largest first.
    cs = [cont("L1-part", 20, lot="L1"), cont("L1-full-a", 50, lot="L1"), cont("L1-full-b", 50, lot="L1"),
          cont("L2-a", 50, lot="L2"), cont("L2-b", 50, lot="L2"), cont("L2-c", 50, lot="L2")]
    plan = tracker.suggest(cl(cs), 140)          # L1 (120) used up, then 20 more: one container of L2
    assert set(plan) == {"L1-part", "L1-full-a", "L1-full-b", "L2-a"}
    assert tracker.suggest(cl(cs), 100) == ["L1-full-a", "L1-full-b"]   # L1 covers: largest, then smallest covering
    assert len(tracker.suggest(cl(cs), 400)) == 6                        # short: everything
    # job 3240 on 12-03: 181 of the older lot, then 1,620 (not 8,978) covers the 363 left
    cs = [cont("3C5ECG-0005", 181, lot="SMD2508200"), cont("G78EAA-0006", 8978, lot="SMD251212300"),
          cont("G78EAA-0002", 1620, lot="SMD251212300")]
    assert tracker.suggest(cl(cs), 544) == ["3C5ECG-0005", "G78EAA-0002"]
    # job 127 lids: 12 of the older lot, then the 900 container (not 1,600): 912 for 300
    cs = [cont("57CEDA-0039", 12, lot="L1"), cont("S016517", 1600, lot="L2"), cont("S016514", 900, lot="L2"),
          cont("S016523", 1900, lot="L2")]
    assert tracker.suggest(cl(cs), 300) == ["57CEDA-0039", "S016514"]


def test_decision3_a_pallet_with_two_lots_is_split_by_lot():
    # LP-083379 on 12-03: 1 container of the older lot + 32 of the newer. The older one goes first (used up).
    cs = [cont("E832E6-0436", 25, lot="L1", lp="LP-083379")] + \
         [cont(f"CBCFG7-{i:04d}", 25, lot="L2", lp="LP-083379") for i in range(32)]
    us = tracker.units(cl(cs))
    assert [(u["lp"], u["lot"], len(u["items"])) for u in us] == [("LP-083379", "L1", 1), ("LP-083379", "L2", 32)]
    plan = tracker.suggest(cl(cs), 100)
    assert plan[0] == "E832E6-0436" and len(plan) == 4
    assert tracker.lots_in(cl(cs), plan) == ["L1", "L2"]


def test_decision4_no_usual_pallet_and_lot_count():
    # Pallet sizes are not standard (12-03): no pallet is marked partial, whole pallets go when they fit.
    cs = [cont(f"A{i}", 285, lp="LP-1", lot="L1") for i in range(3)] + [cont(f"B{i}", 285, lp="LP-2", lot="L1") for i in range(10)]
    assert not any(u["partial"] for u in tracker.units(cl(cs)) if u["kind"] == "pallet")
    assert tracker.suggest(cl(cs), 855) == ["A0", "A1", "A2"]            # the 3-container pallet covers exactly
    # four small older lots: all used up (FIFO), and the plan names 4 lots -> Create pick warns
    cs = [cont("a", 5, lot="L1"), cont("b", 5, lot="L2"), cont("c", 5, lot="L3"), cont("d", 100, lot="L4")]
    assert tracker.lots_in(cl(cs), tracker.suggest(cl(cs), 50)) == ["L1", "L2", "L3", "L4"]


def test_AT4_locked_lot_and_expiration_lock():
    cs = [cont("a", 50, lot="L1"), cont("b", 50, lot="L2"), cont("c", 50, lot="L3")]
    assert tracker.suggest(cl(cs, lock={"lot": "L2"}), 100) == ["b"]
    assert {c["serial"]: c["why"] for c in cl(cs, lock={"lot": "L2"})}["a"] == "not the locked lot"
    assert tracker.suggest(cl(cs, lock={"exp_on_or_after": "2054-03-01"}), 100) == ["b", "c"]


def test_unit_mismatch_is_flagged_not_suggested():
    cands = cl([cont("a", 50, uom="eaches")])
    assert tracker.unit_mismatch("kgs", cands) == "the job needs kgs, the stock is in eaches"
    assert tracker.unit_mismatch("ea", cands) is None and tracker.unit_mismatch("Eaches", cands) is None


def test_config_overrides_rules():
    cfg = tracker.fold_config([{"pick_id": "_config", "kind": "config", "event_at": "t", "actor": "j@x",
                                "data": {"list": "rule", "key": "exclude_locations", "value": ["107-02A-01"]}}])
    r = tracker.rules_from(cfg)
    idx = tracker.location_index([{"locationCode": "107-02A-01", "locationType": "Storage"}], None, r)
    assert idx["107-02A-01"]["excluded"] == "excluded location"
    assert r["statuses"] == ["OK", "Released"]                   # untouched keys keep the default


def test_destinations_by_workcenter_group():
    locs = [{"locationCode": c, "locationType": t} for c, t in [
        ("Bottling 6", "Workcenter"), ("SCHED - Bottling", "Workcenter"), ("Pre-Weigh 1", "Workcenter"),
        ("Labeling 2", "Workcenter"), ("Label Design", "Workcenter"), ("Printing", "Workcenter"),
        ("Pre-Weigh Staging", "Storage"), ("107-02A-01", "Storage")]]
    wcg = {"Bottling 6": "Bottling", "SCHED - Bottling": "Bottling", "Pre-Weigh 1": "Pre-Weigh", "Labeling 2": "Labeling",
           "Label Design": "Labeling", "Printing": "Printing"}
    d = tracker.destination_options(locs, wcg, RULES)
    assert d["Bottling"] == ["Bottling 6"] and d["Labeling"] == ["Labeling 2"] and d["Label cage"] == ["Printing"]
    assert d["Blending"] == ["Pre-Weigh 1", "Pre-Weigh Staging"]
    ok = {x for v in d.values() for x in v}
    assert tracker.default_destination([{"workcenterCode": "Bottling 6"}], wcg, RULES, ok) == ("Bottling 6", "Bottling")
    assert tracker.default_destination([{"workcenterCode": "SCHED - Bottling"}], wcg, RULES, ok) == (None, "Bottling")


def test_AT9_business_days_back_skips_weekends():
    assert tracker.business_days_back(dt.date(2026, 12, 1), 5) == dt.date(2026, 11, 25)
    assert tracker.business_days_back(dt.date(2026, 12, 6), 1) == dt.date(2026, 12, 4)


def test_expiry_is_the_earlier_of_best_by_and_use_by():
    assert LOTS["OLD"] == dt.date(2026, 11, 30)


# ── event folding ──
def ev(kind, data=None, item=None, picker=None, at="2026-12-01T15:00:00+00:00", pid="p1"):
    return {"pick_id": pid, "kind": kind, "data": data or {}, "item": item, "picker": picker, "actor": "diego@x", "event_at": at}


CREATE = ev("create", {"name": "Vox Greens / Bottling 6 / 897", "job_no": "897", "items": [
    {"part_no": "B", "need": 100, "plan": ["s1", "s2"]}, {"part_no": "L", "need": 50, "plan": ["s3"]},
    {"part_no": "X", "need": 5, "include": False}]})


def test_fold_status_progress_reopen_and_config_skipped():
    evs = [CREATE, ev("config", {"list": "creator", "key": "D@X", "value": {"name": "Diego"}}, pid="_config")]
    p = tracker.fold(evs)["p1"]
    assert (p["status"], p["n_items"], p["n_done"]) == ("Not started", 2, 0)
    assert tracker.fold_config(evs)["creator"]["d@x"]["value"]["name"] == "Diego"
    evs += [ev("assign", {"picker_id": "e1", "picker_name": "Marian"}), ev("select", {"serials": ["s1"]}, 0, "Marian"),
            ev("item_done", {"containers": [{"serial": "s1", "qty": 100}], "qty": 100}, 0, "Marian", at="2026-12-01T16:00:00+00:00")]
    p = tracker.fold(evs)["p1"]
    assert (p["status"], p["picker_name"], p["n_done"]) == ("In progress", "Marian", 1)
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
    DONE_JOB = {**JOB, "id": "j-1", "jobNumber": "1", "jobStatus": "Completed"}
    EMP = [{"id": "e-marian", "firstName": "Marian", "lastName": "R", "position": "Technician I, Warehouse", "status": "Active"},
           {"id": "e-diego", "firstName": "Diego", "lastName": "M", "position": "Supervisor, Warehouse and Inventory", "status": "Active"},
           {"id": "e-jose", "firstName": "Jose", "lastName": "L", "position": "Technician I, Labeling", "status": "Active"}]

    def __init__(self):
        self.containers = {"bottle": [cont("b1", 40, part="bottle"), cont("b2", 40, part="bottle"), cont("b3", 40, part="bottle"),
                                      cont("bh", 40, status="Hold", part="bottle")],
                           "lid": [cont(f"l{i}", 25, part="lid", lp="LP1") for i in range(4)] +
                                  [cont(f"m{i}", 25, part="lid", lp="LP2") for i in range(4)],
                           "label": [cont("t1", 30, part="label")]}

    def get(self, path, **params):
        if path == "/scheduling/v1/jobs":
            return [self.JOB, self.DONE_JOB] + getattr(self, "extra_jobs", [])
        if path.endswith("/operations"):
            return [{"operationCode": "Bottling", "workcenterCode": "Bottling 6"}]
        if path == "/engineering/v1/boms":
            return [{"componentPartId": p, "componentPartNumber": n, "componentUnitOfMeasure": "eaches", "quantity": 1.0, "active": True}
                    for p, n in (("bottle", "16115-01VOXNU-1"), ("lid", "17105-01VOXNU-1"), ("label", "33326-00UABB1-0"))]
        if path.startswith("/mdm/v1/parts/"):
            return {"name": {"fg": "VOX | Greens 150ct", "bottle": "BOTTLE | 150cc", "lid": "LID | 38mm",
                             "label": "LABEL | Vox Greens"}[path.rsplit("/", 1)[1]]}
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
    monkeypatch.setenv("PICK_BOOTSTRAP_CREATORS", "boss@x")
    monkeypatch.setenv("PICK_USER", "boss@x")
    for m in ("app", "store"):
        sys.modules.pop(m, None)
    import app as tracker_app
    fake = FakeApi()
    monkeypatch.setattr(tracker_app, "api", fake)
    monkeypatch.setattr(tracker_app, "wc_groups", lambda: {"Bottling 6": "Bottling"})
    monkeypatch.setattr(tracker_app, "loc_groups", lambda: {"107-02A-01": "Warehouse"})
    monkeypatch.setattr(tracker_app, "job_set_of", lambda no: "273")
    monkeypatch.setattr(tracker_app, "copy_refreshed", lambda: "2026-12-03T11:52:00+00:00")
    tracker_app._cache.clear()
    tracker_app.app.config["TESTING"] = True
    c = tracker_app.app.test_client()
    c.fake, c.mod = fake, tracker_app
    return c


def token(c, url="/"):
    return re.search(r'name="csrf" value="([^"]+)"', c.get(url).get_data(as_text=True)).group(1)


def create(c, tok, **extra):
    data = {"csrf": tok, "job_no": "897", "name": "Greens 150ct / Bottling 6 / 897", "area": "Bottling", "dest": "Bottling 6",
            "picker": "e-marian", "priority": "Urgent", "include_0": "1", "include_1": "1", "include_2": "1",
            "short_2": "partial",          # the labels line is short: the creator chose Pick partial (decision 5)
            "needed_by": "2026-12-02T13:00", **extra}
    return c.post("/picks", data=data, follow_redirects=True)


def test_AT1_AT8_bottling_job_to_done_and_recently_picked(client):
    h = client.get("/new?job=897").get_data(as_text=True)
    assert "Greens 150ct / Bottling 6 / 897" in h and "job set 273" in h
    assert "Short 70" in h                      # labels: 30 eligible, 100 needed
    tok = token(client, "/new?job=897")
    r = create(client, tok)
    assert "given to Marian R" in r.get_data(as_text=True) and 'class="hl"' in r.get_data(as_text=True)
    store = client.mod.store
    (pid, p), = store.picks.items()
    assert p["items"][0]["selected"] == ["b1", "b2", "b3"] and p["items"][2]["approved_short"]
    # AT5: the picker view shows the recommended units with pallets collapsed
    h = client.get(f"/tablet/e-marian?pick={pid}&item=1").get_data(as_text=True)
    assert "LP1" in h and 'data-kids data-n="4" style="display:none"' in h
    # AT6: untick (saved as they tick)
    r = client.post(f"/picks/{pid}/items/0/select", data={"serial": ["b1", "b2"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.get_json()["ok"] and store.picks[pid]["items"][0]["selected"] == ["b1", "b2"]
    # not covered (80 of 100) and not approved short: refused
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2"], "picker": "e-marian"}, follow_redirects=True)
    assert "Not covered yet" in r.get_data(as_text=True) and store.picks[pid]["items"][0]["state"] == "open"
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"})
    assert r.headers["Location"].endswith(f"pick={pid}&item=1")          # on to the next material
    lids = [f"l{i}" for i in range(4)]
    client.post(f"/picks/{pid}/items/1/done", data={"csrf": tok, "serial": lids, "picker": "e-marian"})
    h = client.get(f"/tablet/e-marian?pick={pid}&item=2").get_data(as_text=True)
    assert "Approved by boss" in h
    client.post(f"/picks/{pid}/items/2/done", data={"csrf": tok, "serial": ["t1"], "picker": "e-marian"})   # approved short
    p = store.picks[pid]
    assert p["status"] == "Done" and p["short"] and p["items"][2]["state"] == "short"
    assert p["items"][0]["done_by"] == "Marian R" and p["items"][0]["picked"]["containers"][0]["loc"] == "107-02A-01"
    rec = client.get("/recent?q=b3").get_data(as_text=True)
    assert "Bottling 6" in rec and ">897<" in rec and "Greens 150ct" in rec
    assert [e["kind"] for e in store.events] == ["create", "select", "item_done", "item_done", "item_short"]


def test_AT7_a_container_on_one_open_pick_never_appears_on_another(client):
    tok = token(client, "/new?job=897")
    create(client, tok, name="first", need_0="40", need_1="25", need_2="30")
    create(client, tok, name="second", need_0="40", need_1="25", need_2="30")
    a, b = client.mod.store.picks.values()
    assert a["items"][0]["selected"] == ["b1"] and b["items"][0]["selected"] == ["b2"]
    assert a["items"][2]["selected"] == ["t1"] and b["items"][2]["selected"] == []
    h = client.get(f"/tablet/e-marian?pick={b['id']}&item=0").get_data(as_text=True)
    assert 'value="b1"' not in h
    client.post(f"/picks/{a['id']}/cancel", data={"csrf": tok})          # cancel releases its containers
    assert "b1" not in tracker.reserved_serials(client.mod.store.picks)


def test_AT9_rows_leave_recently_picked_after_5_business_days(client, monkeypatch):
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, _), = client.mod.store.picks.items()
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"})
    assert "b1" in client.get("/recent").get_data(as_text=True)
    later = dt.datetime.now(client.mod.MT).date() + dt.timedelta(days=9)
    monkeypatch.setattr(client.mod, "today_mt", lambda: later)
    assert "Nothing picked in this window" in client.get("/recent").get_data(as_text=True)


def test_only_approved_creators_create_or_change(client, monkeypatch):
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, _), = client.mod.store.picks.items()
    monkeypatch.setenv("PICK_USER", "floor@x")
    h = client.get("/").get_data(as_text=True)
    assert "+ New pick" not in h and "Marian R" in h
    assert client.get("/new?job=897").status_code == 403
    assert client.post(f"/picks/{pid}/cancel", data={"csrf": tok}).status_code == 403
    assert client.post(f"/picks/{pid}/items/0/select", data={"serial": ["b1"], "picker": "e-marian"},
                       headers={"X-CSRF-Token": tok}).status_code == 200            # the tablet stays open to all
    monkeypatch.setenv("PICK_USER", "boss@x")
    client.post("/admin/creator", data={"csrf": tok, "email": "floor@x.com", "name": "Floor"})
    monkeypatch.setenv("PICK_USER", "floor@x.com")
    assert client.get("/new?job=897").status_code == 200


def test_closed_job_is_an_error_and_csrf_is_required(client):
    assert "closed jobs cannot be picked" in client.get("/new?job=1").get_data(as_text=True)
    assert client.post("/picks", data={"job_no": "897"}).status_code == 400


def test_rule_change_applies_without_deploy(client):
    tok = token(client, "/admin")
    client.post("/admin/rule", data={"csrf": tok, "key": "exclude_locations", "text": "107-02A-01"})
    h = client.get("/new?job=897").get_data(as_text=True)
    assert h.count("nothing eligible") == 3
    client.post("/admin/rule", data={"csrf": tok, "key": "exclude_locations", "reset": "1"})
    assert "nothing eligible" not in client.get("/new?job=897").get_data(as_text=True)


def test_other_person_joins_the_picker_list(client):
    tok = token(client, "/tablet")
    assert not any(p["id"] == "e-jose" for p in client.mod.pickers())
    r = client.post("/tablet/other", data={"csrf": tok, "employee": "e-jose"})
    assert r.headers["Location"].endswith("/tablet/e-jose")
    assert any(p["id"] == "e-jose" and p["source"] == "Other" for p in client.mod.pickers())


def test_cr3_moved_containers_stay_selected_and_never_block_done(client):
    # CR3 (12-10, Diego): pickers move pallets in Plex as they go; the live read used to drop them from the total
    tok = token(client, "/new?job=897")
    create(client, tok, need_0="80")
    (pid, p), = client.mod.store.picks.items()
    assert p["items"][0]["selected"] == ["b1", "b2"] and p["items"][0]["snap"]["b1"]["qty"] == 40
    bottles = client.fake.containers["bottle"]
    bottles[0]["location"] = "Bottling 6"                                # b1 moved to the pick's destination
    del bottles[1]                                                       # b2 already used at the line: gone from stock
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0&fresh=1").get_data(as_text=True)
    assert "80 selected" in h and "Replacement" not in h
    assert "✓ Delivered" in h and "not in Plex stock now" in h and "Still counted" in h
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2"], "picker": "e-marian"})
    assert r.status_code == 302 and client.mod.store.picks[pid]["items"][0]["state"] == "done"
    assert client.mod.store.picks[pid]["items"][0]["picked"]["qty"] == 80


def test_cr3_somewhere_unexpected_is_a_warning_and_drop_off_closes_the_line(client):
    tok = token(client, "/new?job=897")
    create(client, tok, need_0="80")
    (pid, p), = client.mod.store.picks.items()
    client.fake.containers["bottle"][0]["location"] = "117-14C-05"      # b1 moved somewhere else
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0&fresh=1").get_data(as_text=True)
    assert "now at 117-14C-05 (picked from 107-02A-01)" in h and "80 selected" in h and 'data-drop="b1"' in h
    r = client.post(f"/picks/{pid}/items/0/dropoff", data={"serial": ["b1"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.get_json() == {**r.get_json(), "ok": True, "closed": False, "dropped": 1}
    assert client.post(f"/picks/{pid}/items/0/dropoff", data={"serial": ["b3"], "picker": "e-marian"},
                       headers={"X-CSRF-Token": tok}).status_code == 409               # not selected on this line
    assert client.post(f"/picks/{pid}/items/0/dropoff", data={"serial": ["b2"], "picker": "e-jose"},
                       headers={"X-CSRF-Token": tok}).status_code == 409               # not this picker's pick
    r = client.post(f"/picks/{pid}/items/0/dropoff", data={"serial": ["b2"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.get_json()["closed"]                                        # every selected container dropped, need covered
    it = client.mod.store.picks[pid]["items"][0]
    assert it["state"] == "done" and it["picked"]["qty"] == 80 and it["picked"]["closed_by"] == "dropoff"


def test_cr2_pw_staging_is_never_a_source_and_only_a_blending_destination():
    rules = tracker.rules_from(None)
    for code in ("PW - B10", "PW-B9", "pw -a3", "PW"):
        assert tracker.has_prefix(code, rules["exclude_prefixes"]), code
    assert not tracker.has_prefix("PWR room", rules["exclude_prefixes"]) and not tracker.has_prefix("Pre-Weigh Staging", ["PW"])
    locs = [{"locationCode": c, "locationType": t} for c, t in [("PW - B10", "Storage"), ("PW-B9", "Storage"),
                                                               ("107-02A-01", "Storage"), ("Bottling 6", "Workcenter"),
                                                               ("Blending 2", "Workcenter"), ("Pre-Weigh Staging", "Storage")]]
    idx = tracker.location_index(locs, {}, rules)
    cs = tracker.classify([cont("a", 10, loc="PW - B10"), cont("b", 10, loc="PW-B9"), cont("c", 10)], idx,
                          {"L1": dt.date(2030, 1, 1)}, dt.date(2026, 12, 11), rules)
    assert [(c["serial"], c["eligible"]) for c in cs] == [("a", False), ("b", False), ("c", True)]
    assert cs[0]["why"] == tracker.STAGING_WHY
    d = tracker.destination_options(locs, {"Bottling 6": "Bottling", "Blending 2": "Blending"}, rules)
    assert d["Blending"] == ["Blending 2", "Pre-Weigh Staging", "PW - B10", "PW-B9"]
    assert "PW - B10" not in d["Bottling"] and "PW - B10" not in d["Labeling"]
    # the prefix is a rule: no deploy to change it
    assert tracker.has_prefix("QX-1", tracker.rules_from({"rule": {"exclude_prefixes": {"value": ["QX"]}}})["exclude_prefixes"])


def test_store_survives_restart(client, tmp_path):
    tok = token(client, "/new?job=897")
    create(client, tok, name="kept")
    from store import Store
    again = Store("test", path=str(tmp_path / "events.jsonl"))
    again.load()
    assert [p["name"] for p in again.picks.values()] == ["kept"]


# ── audit 2026-12-02 (docs/PICKING_AUDIT_2026-12-02.md): one test per bug fixed ──
def test_audit_reopen_and_put_back_on_refuse_containers_on_another_open_pick(client):
    tok = token(client, "/new?job=897")
    create(client, tok, name="A", need_0="40", need_1="25", need_2="30")
    a = next(iter(client.mod.store.picks.values()))
    client.post(f"/picks/{a['id']}/cancel", data={"csrf": tok})
    create(client, tok, name="B", need_0="40", need_1="25", need_2="30")      # takes A's b1
    r = client.post(f"/picks/{a['id']}/reopen", data={"csrf": tok}, follow_redirects=True)
    assert "Not reopened" in r.get_data(as_text=True) and client.mod.store.picks[a["id"]]["status"] == "Cancelled"
    b = [p for p in client.mod.store.picks.values() if p["name"] == "B"][0]
    client.post(f"/picks/{b['id']}/items/0/leave_off", data={"csrf": tok, "off": "1"})
    create(client, tok, name="C", need_0="40", need_1="25", need_2="30")      # takes b1 again
    r = client.post(f"/picks/{b['id']}/items/0/leave_off", data={"csrf": tok, "off": "0"}, follow_redirects=True)
    assert "Not put back on" in r.get_data(as_text=True) and client.mod.store.picks[b["id"]]["items"][0]["state"] == "left off"
    held = tracker.reserved_serials(client.mod.store.picks)
    assert list(held).count("b1") == 1


def test_audit_select_and_done_refuse_unknown_and_held_serials(client):
    tok = token(client, "/new?job=897")
    create(client, tok, name="A", need_0="40", need_1="25", need_2="30")
    create(client, tok, name="B", need_0="40", need_1="25", need_2="30")
    a, b = client.mod.store.picks.values()
    r = client.post(f"/picks/{b['id']}/items/0/select", data={"serial": ["x"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.status_code == 409 and "Not a container" in r.get_json()["error"]
    r = client.post(f"/picks/{b['id']}/items/0/select", data={"serial": ["b1"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.status_code == 409 and "another open pick" in r.get_json()["error"]
    r = client.post(f"/picks/{b['id']}/items/2/done", data={"csrf": tok, "serial": ["x"], "picker": "e-marian"}, follow_redirects=True)
    assert "Not marked done" in r.get_data(as_text=True) and client.mod.store.picks[b["id"]]["items"][2]["state"] == "open"
    r = client.post(f"/picks/{b['id']}/items/0/done", data={"csrf": tok, "serial": ["b1"], "picker": "e-marian"}, follow_redirects=True)
    assert "another open pick" in r.get_data(as_text=True)


def test_audit_only_the_assigned_picker_ticks_or_closes(client):
    tok = token(client, "/new?job=897")
    create(client, tok)                                                      # given to Marian
    (pid, _), = client.mod.store.picks.items()
    r = client.post(f"/picks/{pid}/items/0/select", data={"serial": ["b1"], "picker": "e-diego"}, headers={"X-CSRF-Token": tok})
    assert r.status_code == 409 and "Marian R's pick" in r.get_json()["error"]
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-diego"},
                    follow_redirects=True)
    assert "Ask a creator to reassign it" in r.get_data(as_text=True) and client.mod.store.picks[pid]["items"][0]["state"] == "open"


def test_audit_approved_short_with_nothing_in_stock_can_be_closed(client):
    client.fake.containers["label"][0]["containerStatus"] = "Hold"            # no eligible labels at all
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    assert p["items"][2]["approved_short"]
    h = client.get(f"/tablet/e-marian?pick={pid}&item=2").get_data(as_text=True)
    assert "Nothing in stock passes the rules" in h
    client.post(f"/picks/{pid}/items/2/done", data={"csrf": tok, "picker": "e-marian"})
    assert client.mod.store.picks[pid]["items"][2]["state"] == "short"
    # with stock left, nothing ticked is still refused
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "picker": "e-marian"}, follow_redirects=True)
    assert "Not covered yet" in r.get_data(as_text=True)


def test_audit_bad_item_index_is_404(client):
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, _), = client.mod.store.picks.items()
    assert client.get(f"/tablet/e-marian?pick={pid}&item=99").status_code == 404
    assert client.get(f"/tablet/e-marian?pick={pid}&item=-1").status_code == 404


def test_audit_create_needs_a_destination_and_a_line(client):
    tok = token(client, "/new?job=897")
    r = create(client, tok, dest="")
    assert "Choose where the material goes" in r.get_data(as_text=True) and not client.mod.store.picks
    r = client.post("/picks", data={"csrf": tok, "job_no": "897", "dest": "Bottling 6", "short_2": "off"}, follow_redirects=True)
    assert "Nothing to pick" in r.get_data(as_text=True) and not client.mod.store.picks


def test_audit_admin_save_says_so(client):
    tok = token(client, "/admin")
    r = client.post("/admin/rule", data={"csrf": tok, "key": "exclude_locations", "text": "R and D"}, follow_redirects=True)
    assert "Rule &#39;exclude_locations&#39; saved. New suggestions use it now." in r.get_data(as_text=True)


def test_audit_overage_on_create_and_pallets_on_the_pick_page(client):
    h = client.get("/new?job=897").get_data(as_text=True)
    assert "Covered · 20 over" in h                                         # bottles: 3 x 40 for 100
    tok = token(client, "/new?job=897")
    create(client, tok, need_1="150")                                       # lids: LP1 + LP2 (200)
    (pid, p), = client.mod.store.picks.items()
    assert p["items"][1]["plan_lps"] and "LP1" in client.get(f"/picks/{pid}").get_data(as_text=True)


def test_audit_an_empty_plex_answer_is_read_again_not_cached(client):
    real, calls = client.fake.containers_for_part, []
    def flaky(pid):
        calls.append(pid)
        return [] if calls.count(pid) == 1 else real(pid)              # first read of each part fails empty
    client.fake.containers_for_part = flaky
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    assert p["items"][0]["selected"] == ["b1", "b2", "b3"]               # not "nothing eligible"


def test_waking_up_shows_until_the_warm_up_is_done(client):
    # 12-03: after a quiet spell Cloud Run starts a new process; pages say "waking up" until the background
    # warm-up has loaded the Plex lists, and /api/version tells the page when it is done.
    import app as a
    a.BOOT["warm_done"] = None
    a.os.environ["PICK_WARM_ON_START"] = "1"
    try:
        assert client.get("/api/version").get_json()["warming"] is True
        page = client.get("/").get_data(as_text=True)
        assert 'data-warming="1"' in page and "just woke up" in page
        a.BOOT["warm_done"] = a.time.time()
        assert client.get("/api/version").get_json()["warming"] is False
        assert 'data-warming="0"' in client.get("/").get_data(as_text=True)
    finally:
        a.os.environ["PICK_WARM_ON_START"] = "0"


def test_every_page_has_the_loader_and_toast(client):
    page = client.get("/tablet").get_data(as_text=True)
    for frag in ('id="progress"', 'id="toast"', "Reading live from Plex", "Still working", "Can't reach the app", "Back online"):
        assert frag in page


def test_service_worker_is_served_from_the_root(client):
    # 12-03: last-seen list screens while the app starts (sw.js). Root scope, never stale after a deploy.
    r = client.get("/sw.js")
    assert r.status_code == 200 and r.mimetype == "application/javascript"
    assert r.headers["Service-Worker-Allowed"] == "/" and r.headers["Cache-Control"] == "no-cache"
    body = r.get_data(as_text=True)
    assert 'LISTS = ["/", "/tablet", "/recent"]' in body   # only the list screens
    page = client.get("/").get_data(as_text=True)
    assert "serviceWorker.register" in page and 'id="cached"' in page and "updates by itself" in page


def test_service_worker_behaviour():
    # The worker's own logic (fast, slow, offline, never seen, working screens, sign-in redirects) in node.
    import os, shutil, subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    here = os.path.dirname(os.path.abspath(__file__))
    out = subprocess.run([node, os.path.join(here, "picking_sw_test.mjs")], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "sw ok" in out.stdout


def test_decision6_sample_rooms_and_quarantine_are_out():
    r = tracker.rules_from(None)
    idx = tracker.location_index([{"locationCode": "Component Sample Room", "locationType": "Storage"},
                                  {"locationCode": "SR-A-1", "locationType": "Storage"},
                                  {"locationCode": "205-01A-01", "locationType": "Storage"},
                                  {"locationCode": "Bottling Return", "locationType": "Storage"}],
                                 {"Component Sample Room": "Sample Room", "SR-A-1": "Sample Room",
                                  "205-01A-01": "Quarantine", "Bottling Return": "Warehouse"}, r)
    assert idx["Component Sample Room"]["excluded"] == "Sample Room" and idx["SR-A-1"]["excluded"] == "Sample Room"
    assert idx["205-01A-01"]["excluded"] == "Quarantine"
    assert not idx["Bottling Return"]["excluded"]                          # kept on purpose


def test_decision5_a_short_line_needs_an_explicit_choice(client):
    tok = token(client, "/new?job=897")
    h = client.get("/new?job=897").get_data(as_text=True)
    assert 'data-short="1"' in h and 'name="short_2"' in h and "Choose Pick partial or Leave off" in h
    r = client.post("/picks", data={"csrf": tok, "job_no": "897", "dest": "Bottling 6", "include_0": "1",
                                    "include_1": "1", "include_2": "1"}, follow_redirects=True)
    assert "Choose Pick partial or Leave off for each short material" in r.get_data(as_text=True)
    assert not client.mod.store.picks
    r = create(client, tok, short_2="off")               # Leave off: saved without the labels line
    (pid, p), = client.mod.store.picks.items()
    assert not p["items"][2]["include"] and not p["items"][2]["approved_short"]


def test_leave_off_and_hide_say_so(client):
    # 12-03 flagged items: these two saved without a message.
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    r = client.post(f"/picks/{pid}/items/0/leave_off", data={"csrf": tok, "off": "1"}, follow_redirects=True)
    assert "left off this pick: its containers are free for other picks" in r.get_data(as_text=True)
    r = client.post(f"/picks/{pid}/items/0/leave_off", data={"csrf": tok, "off": "0"}, follow_redirects=True)
    assert "is back on this pick" in r.get_data(as_text=True)
    r = client.post("/admin/picker", data={"csrf": tok, "id": "e-marian", "active": "0"}, follow_redirects=True)
    assert "is hidden from the tablet" in r.get_data(as_text=True)


def test_audit_1203_nothing_changes_on_a_cancelled_pick(client):
    # 12-03 audit: a picker could tick and mark done on a cancelled pick, and the tablet showed replacement containers.
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "test"})
    r = client.post(f"/picks/{pid}/items/0/select", data={"csrf": tok, "picker": "e-marian", "serial": "b1"})
    assert r.status_code == 409 and "was cancelled" in r.get_json()["error"]
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "picker": "e-marian", "serial": "b1"}, follow_redirects=True)
    assert "was cancelled" in r.get_data(as_text=True)
    assert client.mod.store.picks[pid]["items"][0]["state"] == "open" or not client.mod.store.picks[pid]["items"][0].get("done_at")
    r = client.get(f"/tablet/e-marian?pick={pid}", follow_redirects=True)
    assert "was cancelled. Nothing to pick for it." in r.get_data(as_text=True)


def test_header_says_which_plex_and_when_the_copy_was_refreshed(client):
    # 12-03 (Emilio): "Plex Prod, and the latest copy refresh time" in the navigation.
    h = client.get("/").get_data(as_text=True)
    assert "PLEX TEST" in h and "Live from Plex" in h and "Copy refreshed" in h and "4:52 AM" in h
    client.mod.ENV = "prod"
    try:
        h = client.get("/").get_data(as_text=True)
        assert 'class="env prod"' in h and "PLEX PROD" in h
    finally:
        client.mod.ENV = "test"


def test_admin_void_undoes_a_creator_action_and_keeps_the_rows(client):
    # 12-03 fail-safe (scripts/picking_admin.py): a void event names earlier events; the app skips them, rows stay.
    tok = token(client, "/new?job=897")
    create(client, tok)
    store = client.mod.store
    (pid, p), = store.picks.items()
    client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "by mistake"})
    assert store.picks[pid]["cancelled"]
    cancel_id = next(e["event_id"] for e in store.events if e["kind"] == "cancel")
    store.add(pid, "void", {"event_ids": [cancel_id], "reason": "creator cancelled by mistake"}, actor="admin:test")
    assert not store.picks[pid]["cancelled"] and store.picks[pid]["open"]
    assert any(e["kind"] == "cancel" for e in store.events)            # the original row is kept
    # a fresh process folds the same way
    from store import Store
    again = Store("test", path=store.path)
    again.load()
    assert not again.picks[pid]["cancelled"]


def test_void_also_undoes_admin_config():
    evs = [{"event_id": "a", "pick_id": "_config", "kind": "config", "event_at": "t1", "actor": "j@x",
            "data": {"list": "creator", "key": "x@y", "active": True, "value": {"name": "X"}}},
           {"event_id": "b", "pick_id": "_config", "kind": "config", "event_at": "t2", "actor": "j@x",
            "data": {"list": "creator", "key": "x@y", "active": False}},
           {"event_id": "c", "pick_id": "_config", "kind": "void", "event_at": "t3", "actor": "admin:e",
            "data": {"event_ids": ["b"]}}]
    assert tracker.fold_config(tracker.active(evs))["creator"]["x@y"]["active"] is True
    assert tracker.fold_config(evs)["creator"]["x@y"]["active"] is False


def test_test_app_shows_the_test_banner_on_every_screen(client):
    # 12-03 (Emilio): "THIS IS A TEST ENVIRONMENT CONNECTED TO PLEX TEST", below the navigation bar; not on production.
    for url in ("/", "/tablet", "/recent", "/new?job=897"):
        h = client.get(url).get_data(as_text=True)
        assert "THIS IS A TEST ENVIRONMENT CONNECTED TO PLEX TEST" in h and "picking-app-prod" in h, url
    client.mod.ENV = "prod"
    try:
        assert "THIS IS A TEST ENVIRONMENT" not in client.get("/").get_data(as_text=True)
    finally:
        client.mod.ENV = "test"


def test_untick_everything_keeps_the_plan_in_recommended(client):
    # 12-07 (Gary, job 4966, production): unticking all containers emptied Recommended ("Nothing planned").
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    r = client.post(f"/picks/{pid}/items/0/select", data={"csrf": tok, "picker": "e-marian"})   # nothing ticked
    assert r.status_code == 200
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    rec = h.split('id="morebtn"')[0]
    assert "Nothing planned for this material" not in rec
    assert all(s in rec for s in client.mod.store.picks[pid]["items"][0]["plan"][:1])


def test_picker_rows_always_carry_lot_best_by_and_the_pallet_button(client):
    # 12-07 (Diego, iPad): lot / best by were hidden under 900 px and the pallet button was cut off above it.
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    h = client.get(f"/tablet/e-marian?pick={pid}&item=1").get_data(as_text=True)
    assert "@container (max-width:700px)" in h
    assert ".c3,.c4{display:none}" not in h
    row = h[h.index('<div class="unit" data-unit>'):]
    row = row[:row.index('<div class="unit" data-unit>', 10)] if row.count('<div class="unit" data-unit>') > 1 else row
    assert 'class="meta"' in row and 'class="c3"' in row and 'class="c4"' in row and "data-expand" in h


def test_review_1207_picker_page_says_what_happened(client):
    # 12-07 full iPad/UX pass (2 Haiku + 2 Sonnet reviewers): states where the picker page hid what happened.
    tok = token(client, "/new?job=897")
    create(client, tok)                                                      # given to Marian
    (pid, p), = client.mod.store.picks.items()
    h = client.get(f"/tablet/e-diego?pick={pid}&item=0").get_data(as_text=True)
    assert "This is Marian R's pick now" in h and 'id="doneform"' not in h            # another picker's pick: read only
    r = client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1"], "picker": "e-marian"},
                    follow_redirects=True)
    assert "Not covered yet: " in r.get_data(as_text=True) and " ticked." in r.get_data(as_text=True)   # with numbers
    client.post(f"/picks/{pid}/problem", data={"csrf": tok, "picker": "e-marian", "item": "0", "reason": "Damaged"})
    assert "Problem reported" in client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    client.post(f"/picks/{pid}/items/1/leave_off", data={"csrf": tok, "off": "1"})
    r = client.get(f"/tablet/e-marian?pick={pid}&item=1", follow_redirects=True)
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and "was left off this pick by a creator" in h and "Left off by a creator" in h


def test_review_1207_recently_picked_marks_cancelled_picks(client):
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"})
    assert client.mod.store.picks[pid]["items"][0]["state"] == "done"
    assert "pick cancelled" not in client.get("/recent").get_data(as_text=True)
    client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "test"})
    assert client.mod.store.picks[pid].get("cancelled")
    assert "pick cancelled" in client.get("/recent").get_data(as_text=True)


def test_review_1207_touch_inputs_and_ios_fallbacks(client):
    h = client.get("/").get_data(as_text=True)
    assert "@media (pointer:coarse)" in h and "font-size:16px" in h and "safe-area-inset-bottom" in h
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    assert "@supports not (container-type:inline-size)" in h and "if(d.showModal)" in h
    assert "Quality Holding" not in h                                       # 201-204 are picked from since 12-07


def test_audit_1207_pressed_twice_saves_once(client):
    # 12-07 audit (Sonnet, reproduced locally): 3 taps on Create pick made 3 picks; two "done" at once wrote two events.
    tok = token(client, "/new?job=897")
    create(client, tok, once="tap-1")
    create(client, tok, once="tap-1")                                    # same form sent again
    assert len(client.mod.store.picks) == 1
    (pid, p), = client.mod.store.picks.items()
    done = {"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"}
    client.post(f"/picks/{pid}/items/0/done", data={**done, "once": "d-1"})
    r = client.post(f"/picks/{pid}/items/0/done", data={**done, "once": "d-1"}, follow_redirects=True)
    assert "pressed twice, so it was saved once" in r.get_data(as_text=True)
    kinds = [e["kind"] for e in client.mod.store.events]
    assert kinds.count("create") == 1 and kinds.count("item_done") == 1


def test_audit_1207_guards_run_under_the_lock(client):
    import store as store_mod
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"})
    # a second done that passed the route's early check (two devices at once) is refused by the guard inside add()
    with pytest.raises(store_mod.Refused):
        client.mod.store.add(pid, "item_done", {}, guard=lambda q: "Already marked done." if q["items"][0]["state"] != "open" else None)
    client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "x"})
    r = client.post(f"/picks/{pid}/cancel", data={"csrf": tok, "reason": "x"}, follow_redirects=True)
    assert "already cancelled" in r.get_data(as_text=True)
    assert [e["kind"] for e in client.mod.store.events].count("cancel") == 1


def test_audit_1207_error_pages_have_a_way_back(client):
    r = client.get("/picks/nope")
    assert r.status_code == 404 and "Pick board" in r.get_data(as_text=True) and "does not exist" in r.get_data(as_text=True)
    r = client.post("/picks/nope/cancel", data={"csrf": "wrong"})
    assert r.status_code == 400 and "Reload it" in r.get_data(as_text=True) and "Pick board" in r.get_data(as_text=True)
    assert client.get("/apple-touch-icon.png").status_code == 204
    h = client.get("/").get_data(as_text=True)
    assert "name='once'" in h.replace('"', "'") or "i.name='once'" in h      # every POST form gets a one-time token
    assert "--btn:#2D6AC7" in h                                               # dark-mode buttons readable



def test_usage_1207_lists_show_job_and_material_and_risky_taps_confirm(client):
    # 12-07 production usage: 17 picks shared one name; a pallet row tap flipped the whole pallet; Reopen right after Done.
    tok = token(client, "/new?job=897")
    create(client, tok, name="Same name")
    (pid, p), = client.mod.store.picks.items()
    assert "Job 897 · 3 materials" in client.get("/").get_data(as_text=True)
    client.post(f"/picks/{pid}/items/1/leave_off", data={"csrf": tok, "off": "1"})
    client.post(f"/picks/{pid}/items/2/leave_off", data={"csrf": tok, "off": "1"})
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    assert "Job 897 · " + client.mod.store.picks[pid]["items"][0]["part_no"] in h
    assert "var ex=r.querySelector('[data-expand]');if(ex){ex.click();return;}" in h
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2", "b3"], "picker": "e-marian"})
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    assert 'data-confirm="Tap again to reopen"' in h



def test_cr1_job_set_one_line_per_material_need_summed(client, monkeypatch):
    # CR1 (12-10): a job set pick combines identical materials into one line (summed need); each line keeps its jobs.
    f = client.fake
    f.extra_jobs = [{**f.JOB, "id": f"j-{n}", "jobNumber": n, "quantity": 40.0} for n in ("901", "902")] + \
                   [{**f.JOB, "id": "j-903", "jobNumber": "903", "jobStatus": "Completed"}]
    client.mod._cache.clear()
    monkeypatch.setattr(client.mod, "set_info", lambda no: {"set_no": no, "descr": "BLEND | Night Time Fat Burn", "due": None,
                                                             "jobs": ["901", "902", "903"]} if no == "595" else None)
    h = client.get("/new?set=595").get_data(as_text=True)
    assert "Job set 595" in h and "2 open jobs" in h and "1 closed left out" in h and 'name="set_no" value="595"' in h
    assert "Jobs 901, 902 · 40 each" in h and "Materials (3)" in h
    tok = token(client, "/new?set=595")
    data = {"csrf": tok, "set_no": "595", "name": "NTFB / Bottling 6 / set 595", "area": "Bottling", "dest": "Bottling 6",
            "include_0": "1", "include_1": "1", "include_2": "1", "short_2": "partial"}
    client.post("/picks", data=data, follow_redirects=True)
    (pid, p), = client.mod.store.picks.items()
    assert p["set_no"] == "595" and p["set_jobs"] == ["901", "902"] and len(p["items"]) == 3
    assert [(i["job_no"], i["need"]) for i in p["items"]] == [("901, 902", 80.0)] * 3
    assert [x["job_no"] for x in p["items"][0]["jobs"]] == ["901", "902"]
    assert "Job set 595 · 2 jobs · 3 materials" in client.get("/").get_data(as_text=True)
    assert client.get("/new/line?set=595&i=0&need=80").get_json()["ok"]
    client.post(f"/picks/{pid}/items/0/done", data={"csrf": tok, "serial": ["b1", "b2"], "picker": ""})
    assert ">901, 902<" in client.get("/recent").get_data(as_text=True)          # Recently picked lists every job
    monkeypatch.setattr(client.mod, "JOBSET_PICKS", False)                      # still a switch (PICK_JOBSET=0)
    h = client.get("/new?set=595").get_data(as_text=True)
    assert 'name="set"' not in h and "Job set 595" not in h


# ── a blend job set shaped like Plex PROD set 800 (CR1 / CR4 / CR5) ──
class BlendApi(FakeApi):
    """Blend 23210 (job B<n>, 100 kg) + two weighing jobs (WeighRaw) per set. The blend job's BOM lists the weighed parts;
    each weighing job's BOM is its own part (as in Plex)."""
    def __init__(self):
        super().__init__()
        self.jobs = []
        for sn, w1, w2 in (("800", 5.0, 10.0), ("801", 5.0, 10.0), ("802", 5.0, 30.0)):
            self.jobs += [{"id": f"jb{sn}", "jobNumber": f"B{sn}", "partId": "blend", "partNumber": "23210-00VOXNU-0",
                           "partRevision": "Rev 00", "quantity": 100.0, "jobStatus": "Scheduled", "unit": "kgs", "dueDate": "2026-12-14T07:00:00Z"},
                          {"id": f"jz{sn}", "jobNumber": f"Z{sn}", "partId": "zinc", "partNumber": "12249-01VOXNU-1",
                           "partRevision": "WeighRaw", "quantity": w1, "jobStatus": "Scheduled", "unit": "kgs"},
                          {"id": f"jr{sn}", "jobNumber": f"R{sn}", "partId": "rice", "partNumber": "12279-01VOXNU-1",
                           "partRevision": "WeighRaw", "quantity": w2, "jobStatus": "Scheduled", "unit": "kgs"}]
        self.containers.update(zinc=[cont(f"z{i}", 5, part="zinc", uom="kgs") for i in range(4)],
                               rice=[cont(f"r{i}", 25, part="rice", uom="kgs") for i in range(3)] + [cont("rpw", 25, part="rice", uom="kgs", loc="PW - B10")])
        self.ops = {j["id"]: [{"jobOperationId": f"op-{j['id']}", "jobOperationNumber": 10,
                               "operationCode": "Blending" if j["partId"] == "blend" else "Weigh - kgs",
                               "workcenterId": "wc-sb" if j["partId"] == "blend" else "wc-sp",
                               "workcenterCode": "SCHED - Blending" if j["partId"] == "blend" else "SCHED - Pre-weigh",
                               "jobOperationStatus": "New"}] for j in self.jobs}
        self.puts = []

    def get(self, path, **params):
        if path == "/scheduling/v1/jobs":
            return self.jobs
        if path == "/engineering/v1/boms":
            pid = params.get("partId")
            if pid == "blend":
                return [{"componentPartId": "zinc", "componentPartNumber": "12249-01VOXNU-1", "componentUnitOfMeasure": "kgs", "quantity": 0.05, "active": True},
                        {"componentPartId": "rice", "componentPartNumber": "12279-01VOXNU-1", "componentUnitOfMeasure": "kgs", "quantity": 0.1, "active": True}]
            pn = {"zinc": "12249-01VOXNU-1", "rice": "12279-01VOXNU-1"}[pid]
            return [{"componentPartId": pid, "componentPartNumber": pn, "componentUnitOfMeasure": "kgs", "quantity": 1.0, "active": True}]
        if path.startswith("/mdm/v1/parts/"):
            return {"name": {"blend": "Powder | Female Enhancement Plus", "zinc": "POWDER | Zinc Oxide", "rice": "POWDER | HT Rice Flour"}
                    .get(path.rsplit("/", 1)[1], "X")}
        if path == "/inventory/v1/inventory-definitions/locations":
            return [{"locationCode": c, "locationType": t} for c, t in [("107-02A-01", "Storage"), ("PW - B10", "Storage"),
                                                                       ("Blending 2", "Workcenter"), ("Pre-Weigh 1", "Workcenter")]]
        if path == "/production/v1/production-definitions/workcenters":
            return [{"workcenterCode": c, "workcenterId": i} for c, i in [("Pre-Weigh 1", "wc-p1"), ("Blending 2", "wc-b2"),
                                                                         ("SCHED - Pre-weigh", "wc-sp"), ("SCHED - Blending", "wc-sb")]]
        if "/operations" in path:
            jid = path.split("/")[4]
            ops = self.ops.get(jid, [])
            if path.endswith("/operations"):
                return ops
            return next((dict(o) for o in ops if o["jobOperationId"] == path.rsplit("/", 1)[1]), None)
        return super().get(path, **params)

    def put(self, path, body):
        self.puts.append((path, body))
        for b in body:
            for o in self.ops[path.split("/")[4]]:
                if o["jobOperationId"] == b["jobOperationId"] and b["workcenterId"] != "wc-ignored":
                    o["workcenterId"] = b["workcenterId"]
                    o["workcenterCode"] = {"wc-p1": "Pre-Weigh 1", "wc-b2": "Blending 2"}.get(b["workcenterId"], "?")
        return 201, "[]"


@pytest.fixture()
def blend(client, monkeypatch):
    f = BlendApi()
    monkeypatch.setattr(client.mod, "api", f)
    monkeypatch.setattr(client.mod, "plex_put", f.put)
    sets = {sn: [f"B{sn}", f"Z{sn}", f"R{sn}"] for sn in ("800", "801", "802")}
    monkeypatch.setattr(client.mod, "set_info", lambda no: {"set_no": no, "descr": "", "due": "2026-12-14", "jobs": sets[no]}
                        if no in sets else None)
    monkeypatch.setattr(client.mod, "blend_members", lambda: [
        {"set_no": sn, "descr": "", "due": "2026-12-14", "job_no": j, "part_no": {"B": "23210-00VOXNU-0", "Z": "12249-01VOXNU-1", "R": "12279-01VOXNU-1"}[j[0]],
         "part_name": "Powder | Female Enhancement Plus" if j[0] == "B" else "POWDER", "rev": "Rev 00" if j[0] == "B" else "WeighRaw",
         "wcs": "SCHED - Blending" if j[0] == "B" else "SCHED - Pre-weigh"} for sn, js in sets.items() for j in js])
    appr = {("23210-00VOXNU-0", "Blending"): {"Blending 2", "SCHED - Blending"},
            ("12249-01VOXNU-1", "Weigh - kgs"): {"Pre-Weigh 1", "SCHED - Pre-weigh"},
            ("12279-01VOXNU-1", "Weigh - kgs"): {"Pre-Weigh 1", "SCHED - Pre-weigh"}}
    monkeypatch.setattr(client.mod, "approved_wcs", lambda parts: appr)
    monkeypatch.setattr(client.mod, "wc_groups", lambda: {"Blending 2": "Blending", "Pre-Weigh 1": "Pre-Weigh"})
    client.mod._cache.clear()
    client.blend = f
    return client


def test_cr1_blend_set_drops_the_blend_jobs_lines_the_weighing_jobs_make(blend):
    # Plex set 800: blend job 4306 needs 0.0123 x 435 kg of each weighed part, which its weighing jobs make. Picking both
    # asked for every material twice; the blend job's lines are dropped, the weighing jobs' kept.
    h = blend.get("/new?set=800").get_data(as_text=True)
    assert "Materials (2)" in h and "2 lines of the blend job are not picked" in h
    src = blend.mod.source(set_no="800")
    assert [(l["part_no"], l["need"], l["job_no"]) for l in src["lines"]] == [("12249-01VOXNU-1", 5.0, "Z800"), ("12279-01VOXNU-1", 10.0, "R800")]
    assert {d["made_by"] for d in src["dropped"]} == {"Z800", "R800"}
    assert "PW - B10" in blend.mod.dest_options()["Blending"]
    rice = [c for c in blend.mod.candidates("rice") if c["serial"] == "rpw"][0]
    assert not rice["eligible"] and rice["why"] == tracker.STAGING_WHY            # CR2: never picked from PW


def test_cr4_grouped_blend_pick_split_by_material_and_cancel_together(blend, monkeypatch):
    h = blend.get("/new/blend?q=Female").get_data(as_text=True)
    assert "23210-00VOXNU-0" in h and "Choose job sets" in h
    h = blend.get("/new/blend?part=23210-00VOXNU-0&days=14").get_data(as_text=True)
    # 802 weighs 30 kg of rice, the others 10: flagged and left unticked
    assert h.count("Matches") == 2 and "12279-01VOXNU-1: 30 vs 10 in the others (+200%)" in h
    ticks = dict(re.findall(r'value="(80\d)" data-set (checked)?', h))
    assert ticks == {"800": "checked", "801": "checked", "802": ""}
    h = blend.get("/new?set=800,801&grouped=1").get_data(as_text=True)
    assert "Grouped blend · 23210-00VOXNU-0 · job sets 800, 801" in h and "Grouped blend · 23210-00VOXNU-0 · 2 blends" in h
    assert "Blend job sets 800, 801 · 5 kgs each" in h and "How to split the work" in h
    tok = token(blend, "/new?set=800,801&grouped=1")
    r = blend.post("/picks", data={"csrf": tok, "set_no": "800, 801", "grouped": "1", "name": "Grouped blend · 23210-00VOXNU-0 · 2 blends",
                                   "area": "Blending", "dest": "PW - B10", "include_0": "1", "include_1": "1",
                                   "group_0": "1", "group_1": "2", "picker_g1": "e-marian", "picker_g2": "e-diego"}, follow_redirects=True)
    assert "2 picks created" in r.get_data(as_text=True)
    a, b = blend.mod.store.picks.values()
    assert a["group_id"] == b["group_id"] and a["name"].endswith("group 1 of 2") and b["picker_name"] == "Diego M"
    assert [(i["part_no"], i["need"], i["job_no"]) for i in a["items"]] == [("12249-01VOXNU-1", 10.0, "Z800, Z801")]
    assert [(i["part_no"], i["need"]) for i in b["items"]] == [("12279-01VOXNU-1", 20.0)]
    assert a["items"][0]["breakdown"] == "Blend job sets 800, 801 · 5 kgs each" and a["set_nos"] == ["800", "801"]
    h = blend.get("/new/blend?part=23210-00VOXNU-0").get_data(as_text=True)
    assert dict(re.findall(r'value="(80\d)" data-set (checked)?', h))["800"] == ""   # already picked: not ticked by default
    blend.post(f"/picks/{a['id']}/cancel", data={"csrf": tok})
    assert all(p["cancelled"] for p in blend.mod.store.picks.values())          # one cancel cancels the whole group
    monkeypatch.setattr(blend.mod, "BLEND_PICKS", False)                         # production until Tuesday
    assert blend.get("/new/blend").status_code == 404 and "+ Blend pick" not in blend.get("/").get_data(as_text=True)


def test_cr5_blend_schedule_role_preview_apply_verify_and_retry(blend, monkeypatch):
    monkeypatch.setattr(blend.mod, "BOOTSTRAP_SCHEDULERS", set())
    assert blend.get("/schedule").status_code == 403                           # creators are not schedulers
    tok = token(blend, "/admin")
    blend.post("/admin/scheduler", data={"csrf": tok, "email": "boss@x.com"})
    monkeypatch.setenv("PICK_USER", "boss@x.com")
    assert blend.get("/schedule").status_code == 200 and "Blend schedule" in blend.get("/").get_data(as_text=True)
    h = blend.get("/schedule?set=800&set=801").get_data(as_text=True)
    assert "<option>Pre-Weigh 1</option>" in h and "<option>Blending 2</option>" in h and "Blending 2</option><option>SCHED - Blending" in h   # placeholders last
    tok = token(blend, "/schedule?set=800")
    h = blend.post("/schedule/preview", data={"csrf": tok, "set": ["800", "801"], "weigh_wc": "Pre-Weigh 1", "blend_wc": "Blending 2"}).get_data(as_text=True)
    assert "Update 6 jobs: 4 weighing jobs to Pre-Weigh 1, 2 blend jobs to Blending 2" in h
    # one job is already there, one will be ignored by Plex (201, no change): the read-back catches it
    blend.blend.ops["jz801"][0].update(workcenterId="wc-p1", workcenterCode="Pre-Weigh 1")
    real_put = blend.blend.put
    monkeypatch.setattr(blend.mod, "plex_put", lambda path, body: real_put(path, [{**body[0], "workcenterId": "wc-ignored"}])
                        if "jr800" in path else real_put(path, body))
    r = blend.post("/schedule/apply", data={"csrf": tok, "set": ["800", "801"], "weigh_wc": "Pre-Weigh 1", "blend_wc": "Blending 2"})
    rid = r.headers["Location"].split("/schedule/run/")[1].split("?")[0]
    d = blend.post(f"/schedule/run/{rid}/next", headers={"X-CSRF-Token": tok}).get_json()
    assert (d["ok_n"], d["failed"], d["pending"], d["total"]) == (4, 1, 0, 5)
    run = blend.mod.tracker.fold_schedule(blend.mod.store.events)[rid]
    bad = [u for u in run["updates"] if u["state"] == "failed"][0]
    assert bad["job_no"] == "R800" and "still shows SCHED - Pre-weigh" in bad["error"]
    assert all(set(b[0].keys()) == {"jobOperationId", "workcenterId"} for _, b in blend.blend.puts)   # workcenter only
    monkeypatch.setattr(blend.mod, "plex_put", real_put)
    blend.post(f"/schedule/run/{rid}/retry", data={"csrf": tok})
    d = blend.post(f"/schedule/run/{rid}/next", headers={"X-CSRF-Token": tok}).get_json()
    assert (d["ok_n"], d["failed"], d["pending"]) == (5, 0, 0)
    h = blend.get("/schedule").get_data(as_text=True)
    assert "R800" in h and "Change log" in h and ">Done<" in h
    monkeypatch.setattr(blend.mod, "PLEX_WRITES", False)                        # production until signed off
    assert blend.post("/schedule/apply", data={"csrf": tok, "set": ["800"], "weigh_wc": "Pre-Weigh 1"}).status_code == 302
    assert len(blend.mod.tracker.fold_schedule(blend.mod.store.events)) == 1


def test_connection_failsafes_1207(client, monkeypatch):
    import requests
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    h = client.get(f"/tablet/e-marian?pick={pid}&item=0").get_data(as_text=True)
    assert 'id="offline"' in h and "navigator.onLine" in h and "if(unsaved)save()" in h
    assert client.mod.os.environ["PLEX_API_TIMEOUT"] == "20"
    def down(*a, **k):
        raise requests.ConnectionError("Plex unreachable")
    monkeypatch.setattr(client.mod, "candidates", down)
    r = client.get(f"/tablet/e-marian?pick={pid}&item=0")
    assert r.status_code == 503 and "Plex is not answering" in r.get_data(as_text=True)
    r = client.post(f"/picks/{pid}/items/0/select", data={"serial": ["b1"], "picker": "e-marian"}, headers={"X-CSRF-Token": tok})
    assert r.status_code == 503 and "Plex is not answering" in r.get_json()["error"]


def test_cr3_diego_1211_moved_to_the_line_before_done_on_an_approved_short_pick(client):
    # Prod 12-11 job 2121 (pick a353150c2e36): 3 containers moved to Labeling 4 before "mark done"; at a line they are
    # not eligible, the picker view dropped them: "0 selected", "Nothing in Plex stock passes", done disabled.
    # The pick was made before snapshots existed, so this one has none.
    tok = token(client, "/new?job=897")
    create(client, tok)
    (pid, p), = client.mod.store.picks.items()
    p["items"][2]["snap"] = {}                                             # an old pick: no snapshot
    client.fake.containers["label"][0]["location"] = "Bottling 6"          # t1 moved to the destination (a line)
    h = client.get(f"/tablet/e-marian?pick={pid}&item=2&fresh=1").get_data(as_text=True)
    assert "30 selected" in h and "✓ Delivered" in h and "Nothing in Plex stock passes" not in h
    assert 'name="serial" value="t1" data-qty="30.0" aria-label="Include t1" checked' in h
    r = client.post(f"/picks/{pid}/items/2/done", data={"csrf": tok, "serial": ["t1"], "picker": "e-marian"})
    assert r.status_code == 302 and client.mod.store.picks[pid]["items"][2]["state"] == "short"
