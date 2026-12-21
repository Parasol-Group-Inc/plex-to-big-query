"""Made-up A&O traffic for the TEST copy of the ingest endpoint (ao-ingest-test, tables in voxdatalake.sandbox).

Simulates what Gerard Lucas (Conperio, 12-16) said A&O can send: per machine, a message on every status or job
change and every N minutes, with counts per hour / shift / day / setup and OEE per shift. Every machine name starts
with "SIM " so made-up rows are never mistaken for real ones. Message ids are fixed per run date, so a rerun of the
same day is deduplicated, not doubled.

Switches match the settings on /admin, so each answer Gerard may give can be tried:
  --count-mode running_total|delta     question 3
  --oee-mode sender|parts              question 4 (parts: send A, P, Q only; set metrics.oee_source to computed)
  --reasons codes|text|in-status|none  question 1 (in-status: "Down - M01"; set reasons.status_separator to " - ")
  --times offset|naive|utc|epoch       question 2
  --percent                            OEE as 85 instead of 0.85

  AO_KEY=$(gcloud secrets versions access latest --secret=ao-ingest-test-keys ...) \\
    python scripts/ao_fake_sender.py --url https://ao-ingest-test-....run.app [--dry-run] [--print]
If the service is not public, also set AO_ID_TOKEN=$(gcloud auth print-identity-token --audiences=<url> ...).
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

MT = ZoneInfo("America/Denver")
MACHINES = [  # (name, parts per hour when running)
    ("SIM Bottling Line 2", 1800), ("SIM Preweigh 1", 40), ("SIM Encapsulator 3", 9000), ("SIM Labeler 1", 1500),
]
REASONS = {"M01": "Material shortage", "Q02": "Quality hold", "E03": "Mechanical fault", "S04": "Waiting on operator"}
JOBS = [("2140", "90455-00SIM-0"), ("2141", "90456-00SIM-0"), ("2142", "90457-00SIM-0")]


def fmt_time(t, mode):
    if mode == "epoch":
        return int(t.timestamp())
    if mode == "utc":
        return t.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    if mode == "naive":
        return t.astimezone(MT).replace(tzinfo=None).isoformat()
    return t.astimezone(MT).isoformat()


def simulate(day, start_h, end_h, every, a, rng):
    """Messages for each machine over one shift."""
    out = []
    shift_start = dt.datetime.combine(day, dt.time(start_h), MT)
    shift_end = min(dt.datetime.combine(day, dt.time(end_h), MT), dt.datetime.now(MT) - dt.timedelta(minutes=1))
    day_start = dt.datetime.combine(day, dt.time(0), MT)
    for name, rate in MACHINES:
        t, status, reason = shift_start, "Running", None
        job_i, setup_good = 0, 0.0
        totals = {}          # (scope, period) -> [good, scrap]
        run_s = plan_s = 0.0
        next_tick = shift_start
        seq = 0
        last_sent = {}       # for delta mode: (scope, period) -> [good, scrap] already sent
        change_at = t + dt.timedelta(minutes=rng.randint(10, 90))
        while t < shift_end:
            # advance to the next event: the timer, a status change or the end of the shift
            nxt = min(next_tick, change_at, shift_end)
            secs = (nxt - t).total_seconds()
            plan_s += secs
            if status == "Running" and secs:
                run_s += secs
                good = rate * secs / 3600 * rng.uniform(0.82, 0.98)
                scrap = good * rng.uniform(0.002, 0.02)
                setup_good += good
                h = t.replace(minute=0, second=0, microsecond=0)
                for key in (("hour", h), ("shift", shift_start), ("day", day_start)):
                    v = totals.setdefault(key, [0.0, 0.0])
                    v[0] += good
                    v[1] += scrap
            t = nxt
            if t >= shift_end:
                break
            if t == next_tick:
                seq += 1
                out.append(message(a, name, t, "periodic", status, reason, JOBS[job_i], totals,
                                   last_sent, setup_good, run_s, plan_s, shift_start, day_start, seq, rng))
                next_tick += dt.timedelta(minutes=every)
            if t == change_at:
                trigger = "status_change"
                r = rng.random()
                if status != "Running":
                    status, reason = "Running", None
                elif r < 0.15:
                    job_i = (job_i + 1) % len(JOBS)
                    status, reason, setup_good, trigger = "Setup", None, 0.0, "job_change"
                elif r < 0.75:
                    status, reason = "Down", rng.choice(list(REASONS))
                else:
                    status, reason = "Idle", "S04"
                seq += 1
                out.append(message(a, name, t, trigger, status, reason, JOBS[job_i], totals, last_sent,
                                   setup_good, run_s, plan_s, shift_start, day_start, seq, rng))
                change_at = t + dt.timedelta(minutes=rng.randint(10, 90) if status == "Running" else rng.randint(5, 30))
    return sorted(out, key=lambda m: str(m["event_time"]))


def message(a, name, t, trigger, status, reason, job, totals, last_sent, setup_good, run_s, plan_s,
            shift_start, day_start, seq, rng):
    st = status
    rs = None
    if reason:
        if a.reasons == "codes":
            rs = reason
        elif a.reasons == "text":
            rs = REASONS[reason]
        elif a.reasons == "in-status":
            st = f"{status} - {reason}"
    slug = "".join(w[0] for w in name.split()[1:-1]) + name.split()[-1]
    m = {"message_id": f"SIM-{slug}-{t.astimezone(MT):%Y%m%d%H%M%S}-{seq}",
         "event_time": fmt_time(t, a.times), "trigger": trigger, "workcenter": name, "status": st,
         "job_no": job[0], "part_no": job[1]}
    if rs:
        m["reason"] = rs
    if trigger == "periodic":
        counts = []
        h = t.replace(minute=0, second=0, microsecond=0)
        for scope, ps in (("hour", h), ("shift", shift_start), ("day", day_start)):
            good, scrap = (round(x) for x in totals.get((scope, ps), [0.0, 0.0]))
            if a.count_mode == "delta":  # the change in the whole-unit totals, so the deltas add up exactly
                sg, ss = last_sent.get((scope, ps), [0.0, 0.0])
                last_sent[(scope, ps)] = [good, scrap]
                good, scrap = good - sg, scrap - ss
            item = {"scope": scope, "period_start": fmt_time(ps, a.times),
                    "good_qty": round(good), "scrap_qty": round(scrap)}
            if scope == "shift":
                item["shift"] = "1"
            counts.append(item)
        if a.count_mode == "running_total":
            counts.append({"scope": "setup", "good_qty": round(setup_good)})
        m["counts"] = counts
        if plan_s:
            av, pf, ql = run_s / plan_s, rng.uniform(0.84, 0.97), rng.uniform(0.98, 0.998)
            k = 100 if a.percent else 1
            o = {"scope": "shift", "shift": "1", "period_start": fmt_time(shift_start, a.times),
                 "availability": round(av * k, 4), "performance": round(pf * k, 4), "quality": round(ql * k, 4)}
            if a.oee_mode == "sender":
                o["oee"] = round(av * pf * ql * k, 4)
            m["oee"] = [o]
    return m


def post(url, key, body, dry):
    h = {"Content-Type": "application/json", "X-Api-Key": key, "User-Agent": "ao-fake-sender"}
    if os.environ.get("AO_ID_TOKEN"):  # while the test service is not public: a Google identity token
        h["X-Serverless-Authorization"] = "Bearer " + os.environ["AO_ID_TOKEN"]
    req = urllib.request.Request(url + "/v1/messages" + ("?dry_run=1" if dry else ""),
                                 data=json.dumps(body).encode(), method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", help="service URL (no path); required unless --print")
    p.add_argument("--date", default=dt.datetime.now(MT).date().isoformat(), help="Mountain date to simulate")
    p.add_argument("--shift", default="6-14", help="start-end hour, Mountain (default 6-14)")
    p.add_argument("--every", type=int, default=15, help="timer minutes")
    p.add_argument("--count-mode", choices=["running_total", "delta"], default="running_total")
    p.add_argument("--oee-mode", choices=["sender", "parts"], default="sender")
    p.add_argument("--reasons", choices=["codes", "text", "in-status", "none"], default="codes")
    p.add_argument("--times", choices=["offset", "naive", "utc", "epoch"], default="offset")
    p.add_argument("--percent", action="store_true")
    p.add_argument("--batch", type=int, default=50, help="messages per call (1 = one message per call)")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--dry-run", action="store_true", help="the endpoint validates and stores nothing")
    p.add_argument("--print", action="store_true", help="print the messages; send nothing")
    a = p.parse_args()
    s, e = (int(x) for x in a.shift.split("-"))
    msgs = simulate(dt.date.fromisoformat(a.date), s, e, a.every, a, random.Random(f"{a.seed}{a.date}"))
    if a.reasons == "none":
        for m in msgs:
            m.pop("reason", None)
    if a.print:
        print(json.dumps(msgs, indent=1))
        return 0
    key = os.environ.get("AO_KEY")
    if not (a.url and key):
        sys.exit("--url and the AO_KEY environment variable are required (or --print)")
    sent = refused = 0
    for i in range(0, len(msgs), a.batch):
        chunk = msgs[i:i + a.batch]
        code, body = post(a.url.rstrip("/"), key, chunk[0] if a.batch == 1 else {"messages": chunk}, a.dry_run)
        if code == 200:
            sent += body.get("accepted", body.get("would_accept", 0))
            refused += len(body.get("rejected") or [])
        else:
            refused += len(chunk)
            print(f"call {i // a.batch + 1}: {code} {json.dumps(body)[:600]}")
    print(f"{len(msgs)} messages for {len(MACHINES)} machines on {a.date}: {sent} accepted"
          f"{' (dry run, nothing stored)' if a.dry_run else ''}, {refused} refused")
    return 0 if not refused else 1


if __name__ == "__main__":
    sys.exit(main())
