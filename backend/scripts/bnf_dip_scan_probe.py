"""Probe the 🔄 scan now of the 🇯🇵 BNF 25-day dip tab on the real caches. READ-ONLY, cache-only (2026-12-10).

The re-runnable check behind the numbers in `docs/chart_maps/bnf_dip_tab_2026_12_10.md` § "🔄 Scan now" (spec bnfscan
§4.1 / §5). Run it in a THROWAWAY container only — never in the live api / cron / frontend containers, never on ports
8000 / 5173, never 09:30–16:00 ET on a weekday (it refuses through scripts.gajjala_study.refused_window):

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -v <tree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \\
      -v <outdir>:/out -w /out cheetah-api:latest python -u /app/scripts/bnf_dip_scan_probe.py --lag

READ-ONLY BY CONSTRUCTION, set up BEFORE any app import can connect: the Oversold probe's own guards are reused
(scripts.oversold_tab_probe.block_writes / block_network / stub_providers — every pymongo write a recorded no-op,
every connect but the Mongo host refused, no provider callable).

What it does, in this process (a fresh memo):
  1. `bnf_dip_scan.request()` (a cold memo -> `started`), then waits on `bnf_dip_tab.scan_state` until no build runs;
     the build is timed (frames read vs compute) through wrappers on the tab's own sources;
  2. a second `request()` at once -> `reused` with its age, the reuse seconds and the change clause;
  3. ONE forced second build (`bnf_dip_tab.rebuild`) -> the block's change kind (`same` is the reading inside one scan);
  4. closed bars: the served rows whose `as_of` equals the session (want 0) and whether the line names today's bar;
  5. `--lag`: event-loop lag and GET-path latency (the route's `served(owner=True)` + `_scrub` + JSON encode off the
     loop), idle vs beside ONE build in a thread — the critic's §1.4 table, re-runnable from the repo.
Writes to /out: bnf_scan_served_owner.json, bnf_scan_answers.json, bnf_scan_probe_summary.json.

Not a study: counts and timings; no placebo applies. UNMEASURED.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ET = ZoneInfo("America/New_York")
OUT = Path(os.environ.get("BNF_SCAN_PROBE_OUT", "/out"))
BEAT_SEC = 0.01             # measurement cadence of the lag beat — the critic's lag_probe value, not a rule
GET_GAP_SEC = 0.2           # spacing of the timed GETs — the critic's lag_probe value, not a rule


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def _json(obj) -> str:
    from rotation.api import _scrub
    return json.dumps(_scrub(obj), allow_nan=False, default=str, ensure_ascii=False)


def _wait_idle(BT, S, now) -> float:
    t = time.perf_counter()
    while BT.scan_state(now=now)["running"]:
        time.sleep(S.poll_sec())
    return time.perf_counter() - t


def lag(BT, S, now, idle_sec: float) -> dict:
    """Event-loop lag and GET-path latency: idle for `idle_sec`, then beside ONE build in a thread."""
    session = BT.OT.session_for(now)

    async def measure(with_build: bool) -> dict:
        lags, gets = [], []
        stop = asyncio.Event()
        done = threading.Event()

        async def beat():
            while not stop.is_set():
                t0 = time.perf_counter()
                await asyncio.sleep(BEAT_SEC)
                lags.append((time.perf_counter() - t0 - BEAT_SEC) * 1000.0)

        async def getter():
            while not stop.is_set():
                t0 = time.perf_counter()
                await asyncio.to_thread(lambda: _json(S.served(owner=True, now=now)).encode("utf-8"))
                gets.append((time.perf_counter() - t0) * 1000.0)
                await asyncio.sleep(GET_GAP_SEC)

        tasks = [asyncio.create_task(beat()), asyncio.create_task(getter())]
        t0 = time.perf_counter()
        if with_build:
            threading.Thread(target=lambda: (BT.build(session), done.set()), daemon=True).start()
            while not done.is_set():
                await asyncio.sleep(BEAT_SEC)
        else:
            await asyncio.sleep(idle_sec)
        wall = time.perf_counter() - t0
        stop.set()
        await asyncio.gather(*tasks)
        def _r(x):
            return round(x, 1) if x is not None else None
        return {"wall_s": round(wall, 2), "beats": len(lags), "lag_ms_p50": _r(_pct(lags, 0.5)),
                "lag_ms_p99": _r(_pct(lags, 0.99)), "lag_ms_max": _r(max(lags) if lags else None),
                "get_n": len(gets), "get_ms_p50": _r(_pct(gets, 0.5)), "get_ms_max": _r(max(gets) if gets else None)}

    return {"idle": asyncio.run(measure(False)), "beside_build": asyncio.run(measure(True))}


def run(now: datetime, *, with_lag: bool = False) -> tuple:
    """(summary, served_owner, answers). Reads only; writes nothing (main() writes the files)."""
    from chart_maps import bnf_dip_scan as S
    from chart_maps import bnf_dip_tab as BT

    builds: list = []
    frames_s = [0.0]
    real_build, real_frames = BT.build, BT._frames_source

    def _timed_frames(syms):
        t = time.perf_counter()
        try:
            return real_frames(syms)
        finally:
            frames_s[0] += time.perf_counter() - t

    def _timed_build(session, **k):
        frames_s[0] = 0.0
        t = time.perf_counter()
        out = real_build(session, **k)
        wall = time.perf_counter() - t
        builds.append({"build_s": round(wall, 2), "frames_s": round(frames_s[0], 2),
                       "compute_s": round(wall - frames_s[0], 2), "names": len(out.get("reads") or []),
                       "rows": len(out.get("rows") or [])})
        return out
    BT.build, BT._frames_source = _timed_build, _timed_frames
    try:
        t_tap = time.perf_counter()
        first = S.request(now=now)
        waited = _wait_idle(BT, S, now)
        tap_to_landed = time.perf_counter() - t_tap
        block_first = S.block(now=now)
        second = S.request(now=now)
        forced = BT.rebuild(now=now)
        _wait_idle(BT, S, now)
        block_forced = S.block(now=now)
    finally:
        BT.build, BT._frames_source = real_build, real_frames
    served_owner = S.served(owner=True, now=now)
    st = BT.scan_state(now=now)
    session = st["session"]
    rows = served_owner.get("rows") or []
    summary = {
        "now": now.isoformat(), "session": session, "expected_as_of": st["expected_as_of"], "reads": st["reads"],
        "reuse_sec": S.reuse_sec(), "poll_sec": S.poll_sec(),
        "answers": {"first": first["state"], "second": second["state"], "forced_started": forced},
        "second_text": second["text"],
        "change": {"after_first": block_first["change"], "after_forced": block_forced["change"],
                   "forced_text": block_forced["text"]},
        "builds": builds, "tap_to_landed_s": round(tap_to_landed, 2), "waited_s": round(waited, 2),
        "closed_bars": {"rows": len(rows), "rows_dated_the_session": sum(1 for r in rows if r.get("as_of") == session),
                        "line_names_todays_bar": "today's bar" in (block_forced["text"] or "")},
        "payload_bytes": len(_json(served_owner).encode("utf-8")),
    }
    if with_lag:
        idle = builds[0]["build_s"] if builds else float(S.poll_sec())
        summary["lag"] = lag(BT, S, now, idle)
    return summary, served_owner, {"first": first, "second": second, "block_first": block_first,
                                   "block_forced": block_forced}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Probe the BNF tab's scan now (read-only).")
    ap.add_argument("--now", default=None, help="ISO datetime in ET (default: now)")
    ap.add_argument("--lag", action="store_true", help="also time event-loop lag and the GET path beside a build")
    args = ap.parse_args(argv)

    now = (datetime.fromisoformat(args.now).replace(tzinfo=ET) if args.now else datetime.now(ET))
    from scripts.gajjala_study import refused_window
    if refused_window(datetime.now(ET)):
        print("refused: 09:30-16:00 ET on a weekday — run it after the close")
        return 2

    from scripts import oversold_tab_probe as GUARD
    GUARD.block_network()
    GUARD.block_writes()
    GUARD.stub_providers()

    OUT.mkdir(parents=True, exist_ok=True)
    summary, served_owner, answers = run(now, with_lag=args.lag)
    summary["attempted_non_index_writes"] = sorted({a for a in GUARD.ATTEMPTED if not a.endswith(".create_index")})
    summary["attempted_write_count"] = len(GUARD.ATTEMPTED)
    summary["refused_connects"] = list(GUARD.REFUSED)
    summary["peak_rss_mb"] = GUARD._peak_rss_mb()
    if summary["builds"]:
        summary["build_median_s"] = statistics.median(b["build_s"] for b in summary["builds"])
    (OUT / "bnf_scan_served_owner.json").write_text(_json(served_owner), encoding="utf-8")
    (OUT / "bnf_scan_answers.json").write_text(_json(answers), encoding="utf-8")
    (OUT / "bnf_scan_probe_summary.json").write_text(_json(summary), encoding="utf-8")
    print(json.dumps(summary, default=str, indent=2, ensure_ascii=False))
    ok = not summary["refused_connects"] and not summary["attempted_non_index_writes"]
    return 0 if ok else 1


if __name__ == "__main__":                                   # pragma: no cover
    raise SystemExit(main())
