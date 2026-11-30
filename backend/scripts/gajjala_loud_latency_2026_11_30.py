"""🔊 Loud Mac alerts — the fixture latency harness (SPEC loudmac REV 2 §5.3, 2026-11-30). Re-runnable; never sends a push.

Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
example.. I need special attention on such stocks... But the timing is very short for such stocks".

Question: from the moment a GG5 claim SETTLES "pushed" (T0) to the moment the host script logs its announce line (T1),
how long? One throwaway container, --cpus 2, a scratch DB (never "cheetah"), never during RTH:

  1. --serve (inside the container): a bare FastAPI with ONLY chart_maps.gajjala.loud_api.router mounted (no main:app
     lifespan, no feeds, no sender). Refuses MONGO_DB "cheetah". `--in-window` makes run.in_window True so the served
     poll_sec is the in-window 1 s at night (the only patch; printed).
       docker run -d --rm --name verify-loud --cpus 2 --network cheetah-market-app_default \
         -p 127.0.0.1:8011:8011 -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah_loudtest \
         -v /Users/ajay/clinet-test/.wt-loudmac/backend:/app -w /app cheetah-api:latest \
         python scripts/gajjala_loud_latency_2026_11_30.py --serve --port 8011 --in-window
  2. --measure (on the host, backend/.venv python):
       backend/.venv/bin/python backend/scripts/gajjala_loud_latency_2026_11_30.py --measure \
         --api http://127.0.0.1:8011 --mongo mongodb://127.0.0.1:27017 --db cheetah_loudtest --n 20
     It checks the container's store reads the scratch DB (a sentinel event must appear in the feed), starts
     ops/loud_alerts.py --dry against it, then per event: seeds a GG5 tracker doc / A+ claim as "claimed" plus a
     matching push_history row (broadcast, so the pushed-title read finds it), flips it to "pushed" at T0 and tails the
     host log for its key → T1. Prints n / p50 / p95 / max of T1 − T0 with a bootstrap 95% CI of the median, the feed
     GET bytes and wall time with every event in the window, title_src per event and the dedupe check; then drops the
     scratch DB and stops the container (unless --keep).

The admin email is read from ~/.cheetah/watchdog/config.json (as the host script does) and never printed.
Delivery only — no signal, no edge; the number is a host-side lag, not a trading statistic.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve()
BACKEND = HERE.parents[1]
REPO = HERE.parents[2]
HOST_SCRIPT = REPO / "ops" / "loud_alerts.py"
sys.path.insert(0, str(BACKEND))

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
REFUSED_DB = "cheetah"
WATCHDOG_CONFIG = Path("~/.cheetah/watchdog/config.json").expanduser()
EVENT_TIMEOUT_SEC = 15
SENTINEL = "LTSENT"
BOOT = 2000


def _refuse_db(db: str) -> None:
    if not db or db == REFUSED_DB:
        sys.exit(f"refused: MONGO_DB must be a scratch database, not {db!r}")


# ── --serve ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def serve(port: int, in_window: bool) -> None:
    _refuse_db(os.getenv("MONGO_DB", REFUSED_DB))
    import uvicorn
    from fastapi import FastAPI
    from chart_maps.gajjala import loud_api
    from chart_maps.gajjala import run as RUN
    if in_window:
        RUN.in_window = lambda now: True
        print("serve: run.in_window patched True (served poll_sec = the in-window value)", flush=True)
    app = FastAPI()
    app.include_router(loud_api.router)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")


# ── --measure ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _email() -> str:
    try:
        e = json.loads(WATCHDOG_CONFIG.read_text(encoding="utf-8")).get("admin_email")
    except (OSError, ValueError):
        e = None
    if not isinstance(e, str) or not e.strip():
        sys.exit(f"no admin_email in {WATCHDOG_CONFIG}")
    return e.strip()


def _get(api: str, email: str) -> tuple:
    from chart_maps.gajjala import loud as LOUD
    req = urllib.request.Request(api.rstrip("/") + LOUD.FEED_PATH, headers={"X-User-Email": email})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.perf_counter()
    with opener.open(req, timeout=5) as r:
        raw = r.read()
    return json.loads(raw), len(raw), time.perf_counter() - t0


def _fixture(i: int, session: str):
    from chart_maps.gajjala import constants as GC
    setups = GC.ATTENTION_SETUPS
    meta = {k: (e, label) for k, e, label in GC.SUBS}
    setup = setups[i % len(setups)]
    sym = f"LT{i:02d}"
    emoji, label = meta[setup]
    moment = "potential" if i % 2 == 0 else "aplus"
    return moment, sym, setup, emoji, label


def _seed_and_flip(db, moment, sym, setup, emoji, label, session):
    """Seed "claimed" + a broadcast push_history row; flip to "pushed" → (key, T0)."""
    from chart_maps.gajjala import constants as GC
    now_utc = datetime.now(UTC)
    if moment == "potential":
        _id = f"{session}|{sym}|{setup}"
        db.gajjala_potentials.insert_one({"_id": _id, "date": session, "symbol": sym, "setup": setup,
                                          "push": {"state": "claimed", "at": now_utc.isoformat(),
                                                   "at_et": now_utc.astimezone(ET).strftime("%H:%M"),
                                                   "kind_at_push": "armed", "trigger": 1.4, "stop": 1.28}})
        title, kind, key = f"🧠 {sym} · {emoji} {label} — trigger armed · UNMEASURED", GC.POTENTIAL_PUSH_KIND, "pot|" + _id
    else:
        _id = f"GG:{session}|{sym}|{setup}"
        db.gajjala_alerts.insert_one({"_id": _id, "date": session, "symbol": sym, "setup": setup, "state": "claimed",
                                      "kind": GC.PUSH_KIND, "trigger": 1.4, "stop": 1.28, "frame": "5m",
                                      "entry_bar_t": now_utc.astimezone(ET).strftime("%Y-%m-%d %H:%M"),
                                      "claimed_at": now_utc.astimezone(ET).isoformat()})
        title, kind, key = f"🎯 A+ · {sym} · {emoji} {label}", GC.PUSH_KIND, "aplus|" + _id
    db.push_history.insert_one({"title": title, "kind": kind, "ticker": sym, "ts": int(time.time()),
                                "user_email": None})
    t0 = time.time()
    if moment == "potential":
        db.gajjala_potentials.update_one({"_id": _id}, {"$set": {"push.state": "pushed"}})
    else:
        db.gajjala_alerts.update_one({"_id": _id}, {"$set": {"state": "pushed"}})
    return key, t0


def _wait_for(log: Path, needle: str, timeout: float):
    end = time.time() + timeout
    while time.time() < end:
        if log.exists() and needle in log.read_text(encoding="utf-8"):
            return time.time()
        time.sleep(0.01)
    return None


def _ci_median(xs, n_boot=BOOT, seed=7):
    rnd = random.Random(seed)
    meds = sorted(statistics.median(rnd.choice(xs) for _ in xs) for _ in range(n_boot))
    return meds[int(0.025 * n_boot)], meds[int(0.975 * n_boot) - 1]


def measure(api: str, mongo: str, db_name: str, n: int, state_dir: str, container: str, keep: bool) -> int:
    _refuse_db(db_name)
    from pymongo import MongoClient
    email = _email()
    client = MongoClient(mongo, serverSelectionTimeoutMS=3000)
    db = client[db_name]
    host = None
    try:
        body, _b, _t = _get(api, email)
        if body.get("state") != "ok":
            print(f"feed state {body.get('state')!r} — stop"); return 2
        session = body["session"]
        print(f"session {session} · served poll_sec {body.get('poll_sec')}")
        sent_id = f"{session}|{SENTINEL}|bull_flag"
        db.gajjala_potentials.insert_one({"_id": sent_id, "date": session, "symbol": SENTINEL, "setup": "bull_flag",
                                          "push": {"state": "pushed", "at": datetime.now(UTC).isoformat(),
                                                   "at_et": datetime.now(ET).strftime("%H:%M"), "trigger": 1.0}})
        seen = any(e.get("key") == "pot|" + sent_id for e in _get(api, email)[0].get("events", []))
        db.gajjala_potentials.delete_one({"_id": sent_id})
        if not seen:
            print(f"the container's store does not read {db_name} — stop"); return 2
        print(f"store check ok: the container reads {db_name}")
        sd = Path(state_dir)
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "config.json").write_text(json.dumps({"admin_email": email}), encoding="utf-8")
        log = sd / "loud.log"
        host = subprocess.Popen(["/usr/bin/python3", str(HOST_SCRIPT), "--dry", "--state-dir", str(sd),
                                 "--api-base", api], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if _wait_for(log, "feed ok", 15) is None:
            print("host script never logged 'feed ok' — stop"); return 2
        lags, keys = [], []
        for i in range(n):
            moment, sym, setup, emoji, label = _fixture(i, session)
            key, t0 = _seed_and_flip(db, moment, sym, setup, emoji, label, session)
            t1 = _wait_for(log, f"announce key={key} ", EVENT_TIMEOUT_SEC)
            keys.append(key)
            if t1 is None:
                print(f"  {key}: NOT announced within {EVENT_TIMEOUT_SEC}s")
                continue
            lags.append(t1 - t0)
            time.sleep(random.Random(i).uniform(0.2, 1.2))      # spread T0 across the poll phase
        body, nbytes, wall = _get(api, email)
        src = {e["key"]: e.get("title_src") for e in body.get("events", [])}
        time.sleep(3)
        text = log.read_text(encoding="utf-8")
        dup = {k: text.count(f"announce key={k} ") for k in keys if text.count(f"announce key={k} ") != 1}
        print(f"n {len(lags)} of {n}")
        if lags:
            q = statistics.quantiles(lags, n=20) if len(lags) >= 2 else [lags[0]] * 19
            lo, hi = _ci_median(lags)
            print(f"T1−T0 s: p50 {statistics.median(lags):.3f} (95% CI {lo:.3f}–{hi:.3f}) · p95 {q[18]:.3f} · "
                  f"max {max(lags):.3f}")
        print(f"feed GET with {len(body.get('events', []))} events: {nbytes} B, {wall * 1000:.1f} ms")
        print("title_src: " + ", ".join(f"{k}={v}" for k, v in src.items() if k in keys))
        print("dedupe: every key announced exactly once" if not dup else f"dedupe FAILED: {dup}")
        return 0 if lags and not dup else 1
    finally:
        if host is not None:
            host.terminate()
        client.drop_database(db_name)
        print(f"dropped {db_name}")
        if not keep:
            subprocess.run(["docker", "stop", container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=False)
            print(f"docker stop {container}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--in-window", action="store_true")
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--api", default="http://127.0.0.1:8011")
    ap.add_argument("--mongo", default="mongodb://127.0.0.1:27017")
    ap.add_argument("--db", default="cheetah_loudtest")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--state-dir", default=None)
    ap.add_argument("--container", default="verify-loud")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if a.serve:
        serve(a.port, a.in_window)
        return 0
    if a.measure:
        return measure(a.api, a.mongo, a.db, a.n, a.state_dir or tempfile.mkdtemp(prefix="loudlat_"), a.container,
                       a.keep)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
