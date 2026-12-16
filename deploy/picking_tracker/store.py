"""Pick events: BigQuery PlexOps.pick_events in the cloud, a JSON-lines file locally and in tests.

The app runs as ONE Cloud Run instance (max-instances=1), so the folded state lives in memory:
- on start, every event of this Plex environment is read once (about 1 s);
- a change is written to the store FIRST and applied in memory only when the write succeeded, so what the
  screens show is always what BigQuery holds;
- writes are serialized by one lock, so events keep their order.

Measured 2026-12-01 from a laptop: a streamed insert takes 130 ms (median, max 350 ms) and is readable at once;
a full read about 1 s. Config (rules, approved creators, pickers added as "Other") are events too, under
pick_id "_config", folded by tracker.fold_config. Every write's time is kept (`timings`) and shown on /health. If writes get slow, or the
app ever needs more than one instance, move this to Firestore (docs/PICKING_TRACKER.md, "Speed").
"""
from __future__ import annotations

import datetime as dt
import json
import os
import statistics
import threading
import time
import uuid
from pathlib import Path

import tracker

TABLE = os.environ.get("PICK_EVENTS_TABLE", "voxdatalake.PlexOps.pick_events")



class Refused(Exception):
    """A change refused because the pick changed first (pressed twice, or two devices at once). Nothing was written."""

class Store:
    def __init__(self, env: str, path: str | None = None, client=None):
        self.env = env
        self.path = Path(path) if path else None        # file store (local / tests) when set
        self._bq = client
        self.lock = threading.RLock()
        self.events: list[dict] = []
        self.picks = None
        self.config = tracker.fold_config([])
        self.version = 0
        self.timings: list[float] = []                  # write ms, last 200
        self.load_ms = None
        self.loaded = False

    # ── backend ──
    def _client(self):
        if self._bq is None:
            from google.cloud import bigquery
            self._bq = bigquery.Client(project="voxdatalake")
        return self._bq

    def _read_all(self) -> list[dict]:
        if self.path:
            if not self.path.exists():
                return []
            rows = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
            return [r for r in rows if r.get("env") == self.env]
        from google.cloud import bigquery
        job = self._client().query(
            f"SELECT * FROM `{TABLE}` WHERE env = @env ORDER BY event_at, event_id",
            job_config=bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter("env", "STRING", self.env)]))
        out = []
        for r in job.result():
            d = dict(r)
            d["event_at"] = d["event_at"].isoformat() if hasattr(d["event_at"], "isoformat") else d["event_at"]
            out.append(d)
        return out

    def _write(self, row: dict) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            return
        errors = self._client().insert_rows_json(TABLE, [row], row_ids=[row["event_id"]])
        if errors:
            raise RuntimeError(f"BigQuery refused the change: {errors}")

    # ── API ──
    def load(self) -> None:
        with self.lock:
            if self.loaded:
                return
            t = time.time()
            rows = self._read_all()
            self.events = [self._parse(r) for r in rows]
            live = tracker.active(self.events)          # void events undo earlier ones (admin fail-safe)
            self.picks = tracker.fold(live)
            self.config = tracker.fold_config(live)
            self.version = len(self.events)
            self.load_ms = round((time.time() - t) * 1000)
            self.loaded = True

    @staticmethod
    def _parse(r: dict) -> dict:
        d = r.get("data")
        return {**r, "data": json.loads(d) if isinstance(d, str) and d else (d or {})}

    def add(self, pick_id: str, kind: str, data: dict | None = None, actor: str | None = None,
            picker: str | None = None, item: int | None = None, guard=None) -> dict:
        """Write one event, then apply it. Raises when the write fails (nothing applied).

        `guard(pick)` runs under the write lock, on the state just before this event, and returns a refusal message or
        None (12-07 audit: "already done" was checked outside the lock, so two taps at once wrote two item_done
        events). A refusal raises Refused and writes nothing."""
        self.load()
        row = {"event_id": uuid.uuid4().hex, "event_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "env": self.env, "pick_id": pick_id, "kind": kind, "actor": actor, "picker": picker, "item": item,
               "data": json.dumps(data or {}, default=str, separators=(",", ":")),
               "revision": os.environ.get("K_REVISION")}
        with self.lock:
            if guard is not None and (msg := guard(self.picks.get(pick_id))):
                raise Refused(msg)
            t = time.time()
            self._write(row)
            self.timings = (self.timings + [(time.time() - t) * 1000])[-200:]
            self.events.append(self._parse(row))
            # Folding everything again is simple and fast (a few thousand events: milliseconds).
            live = tracker.active(self.events)
            self.picks = tracker.fold(live)
            if pick_id == tracker.CONFIG_PICK or kind == tracker.VOID:
                self.config = tracker.fold_config(live)
            self.version += 1
        # One structured line per saved change (Cloud Logging, since 2026-12-03): who did what to which pick, with the
        # event id an admin needs to undo it (scripts/picking_admin.py). Values only, no container lists.
        print(json.dumps({"severity": "INFO", "message": f"pick event {kind}", "pick_event": {
            "event_id": row["event_id"], "env": self.env, "pick_id": pick_id, "kind": kind, "actor": actor,
            "picker": picker, "item": item}}), flush=True)
        return self.picks.get(pick_id)

    def stats(self) -> dict:
        t = self.timings
        return {"backend": "file" if self.path else "bigquery", "events": len(self.events), "load_ms": self.load_ms,
                "writes": len(t), "write_ms_median": round(statistics.median(t)) if t else None,
                "write_ms_max": round(max(t)) if t else None}
