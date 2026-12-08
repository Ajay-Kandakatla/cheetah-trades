"""🚦 QQQ flow — the forward ledger, printed / graded / replayed / probed (spec qqqflow rev 2 §3.6, 2026-12-07).

No flag prints `orderflow.qqq_flow_ledger.payload()` as the SAME body GET /orderflow/qqq-flow/ledger serves (a test
pins them equal; the gajjala_latency_report pattern). READ ONLY by default.

RUN (inside a container; --replay and --probe refuse 09:30–16:00 ET on a weekday):
  docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report
  docker exec -i -w /app cheetah-market-app-api-1 python -m scripts.qqq_flow_ledger_report --grade
  python -m scripts.qqq_flow_ledger_report --replay 2026-12-07
  python -m scripts.qqq_flow_ledger_report --probe 2026-12-07

  --grade            resolve_pending(): grade every pending horizon that is gradable now (writes grades).
  --replay DAY       qqq_flow.run_pass(now=DAY 20:01 ET, final=True, source="replay"): the replay's OWN state docs,
                     marker and ledger rows (replaced on a re-run), never a live GET for weights.
  --probe DAY        one 5-minute hop per symbol at 09:30, 12:00 and 15:55 through qqq_flow.pull_hop (no Mongo
                     write): seconds, rows, HTTP 429s and peak RSS per symbol and in total. THEN the P0 slot gate
                     (spec §5.1 / §1 item 8, fix 2026-12-07): `qqq_flow.time_hop(sym, day, *qqq_flow.open_catchup_hop())`
                     for every symbol (the HOP_MAX_MIN catch-up hop from the open, pull + side, no Mongo), the
                     longest one, `qqq_flow.slot_overrun_s` and `qqq_flow.fits_slot` — under "slot". A failed hop
                     leaves the longest UNMEASURED (None), which `fits_slot` never passes. fits_slot False → STOP.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ET = ZoneInfo("America/New_York")
PROBE_HMS = ((9, 30), (12, 0), (15, 55))          # spec §3.6 / §5.1: the open, midday, into the close
REPLAY_CLOCK_HM = (20, 1)                          # spec §3.6: "<that day 20:01 ET>" — after the 20:00 tape end
REFUSED = "refused: heavy replays and probes never run 09:30–16:00 ET (scripts.gajjala_study.refused_window)"


def _now_et() -> datetime:
    return datetime.now(ET)


def _refused() -> bool:
    from scripts import gajjala_study as GS
    return bool(GS.refused_window(_now_et()))


def _rss_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)   # bytes on macOS, KiB on Linux


def _add_min(hm: tuple, minutes: int) -> tuple:
    t = hm[0] * 60 + hm[1] + minutes
    return (t // 60, t % 60)


def _count_429s():
    """Wrap the pager the two fetchers call so every window's 429 count is summed (probe only, this process only)."""
    from orderflow import quotes, tape
    box = {"n": 0}
    originals = {}
    for mod in (tape, quotes):
        real = mod.fetch_windowed
        originals[mod] = real

        def wrapped(*a, _real=real, **k):
            res = _real(*a, **k)
            box["n"] += sum(int(getattr(w, "n_429", 0) or 0) for w in (getattr(res, "windows", None) or []))
            return res
        mod.fetch_windowed = wrapped

    def restore():
        for mod, real in originals.items():
            mod.fetch_windowed = real
    return box, restore


def probe(day: date) -> dict:
    from orderflow import qqq_basket, qqq_flow
    bucket_min = qqq_flow.BUCKET_SEC // 60
    symbols = qqq_flow.symbols_for(qqq_basket.basket_for(day, allow_fetch=False))
    box, restore = _count_429s()
    passes = []
    try:
        for hm in PROBE_HMS:
            end = _add_min(hm, bucket_min)
            per, t_pass, rows_pass, t_rows, q_rows, n429_pass = [], 0.0, 0, 0, 0, 0
            for sym in symbols:
                before = box["n"]
                t0 = time.monotonic()
                r = qqq_flow.pull_hop(sym, day, hm, end)
                sec = time.monotonic() - t0
                n_t, n_q = (0 if x is None else len(x) for x in (r.get("trades"), r.get("quotes")))
                per.append({"symbol": sym, "sec": round(sec, 2), "rows": n_t + n_q, "trades": n_t, "quotes": n_q,
                            "http_429": box["n"] - before, "ok": r.get("ok"), "why": r.get("why"),
                            "rss_mb": _rss_mb()})
                t_pass += sec
                rows_pass += n_t + n_q
                t_rows += n_t
                q_rows += n_q
                n429_pass += box["n"] - before
            passes.append({"hop": f"{hm[0]:02d}:{hm[1]:02d}–{end[0]:02d}:{end[1]:02d}", "sec": round(t_pass, 2),
                           "rows": rows_pass, "trades": t_rows, "quotes": q_rows, "http_429": n429_pass,
                           "rss_mb": _rss_mb(), "symbols": per})
    finally:
        restore()
    slot = slot_gate(day, symbols)
    return {"day": day.isoformat(), "n_symbols": len(symbols), "passes": passes, "slot": slot,
            "peak_rss_mb": _rss_mb()}


SLOT_FNS = ("open_catchup_hop", "time_hop", "slot_overrun_s", "fits_slot")


def slot_gate(day: date, symbols: list) -> dict:
    """The P0 slot gate (spec §5.1): one `time_hop` per symbol over `open_catchup_hop()`, then the shipped
    `fits_slot` on the longest. Every number is the engine's; nothing here is a threshold. An engine without the
    four functions, or any hop not ok, leaves `longest_sec` None → `fits_slot(None)` is False (fail closed)."""
    from orderflow import qqq_flow
    missing = [n for n in SLOT_FNS if not callable(getattr(qqq_flow, n, None))]
    if missing:
        return {"hop": None, "rows": [], "failed": [], "http_429": 0, "longest_symbol": None, "longest_sec": None,
                "start_by_sec": getattr(qqq_flow, "START_BY_SEC", None),
                "bucket_sec": getattr(qqq_flow, "BUCKET_SEC", None), "slot_overrun_s": None, "fits_slot": False,
                "why": "engine has no " + ", ".join(missing), "rss_mb": _rss_mb()}
    start, end = qqq_flow.open_catchup_hop()
    box, restore = _count_429s()
    rows = []
    try:
        for sym in symbols:
            before = box["n"]
            r = dict(qqq_flow.time_hop(sym, day, start, end))
            r["http_429"] = box["n"] - before
            r["rss_mb"] = _rss_mb()
            rows.append(r)
    finally:
        restore()
    failed = [r["symbol"] for r in rows if not r.get("ok")]
    top = max(rows, key=lambda r: float(r.get("sec") or 0.0)) if rows else None
    longest = None if (failed or top is None) else float(top["sec"])
    return {"hop": f"{start}–{end}", "rows": rows, "failed": failed, "http_429": sum(r["http_429"] for r in rows),
            "longest_symbol": None if top is None else top["symbol"], "longest_sec": longest,
            "start_by_sec": qqq_flow.START_BY_SEC, "bucket_sec": qqq_flow.BUCKET_SEC,
            "slot_overrun_s": qqq_flow.slot_overrun_s(longest), "fits_slot": bool(qqq_flow.fits_slot(longest)),
            "why": ("hop failed: " + ", ".join(failed)) if failed else (None if rows else "no symbols"),
            "rss_mb": _rss_mb()}


def replay(day: date) -> dict:
    from orderflow import qqq_flow
    now = datetime(day.year, day.month, day.day, *REPLAY_CLOCK_HM, tzinfo=ET)
    return qqq_flow.run_pass(now=now, final=True, source="replay")


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="🚦 the QQQ-flow forward ledger")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--grade", action="store_true", help="grade every pending horizon that is gradable now")
    g.add_argument("--replay", metavar="YYYY-MM-DD", help="replay one day into its own docs (outside RTH)")
    g.add_argument("--probe", metavar="YYYY-MM-DD", help="time one 5-minute hop per symbol (outside RTH)")
    args = ap.parse_args(argv)
    from orderflow import qqq_flow_ledger as L
    from orderflow.qqq_flow_api import dumps
    if args.grade:
        print(dumps(L.resolve_pending()))
        return 0
    if args.replay or args.probe:
        if _refused():
            print(REFUSED)
            return 2
        day = date.fromisoformat(args.replay or args.probe)
        print(dumps(replay(day) if args.replay else probe(day)))
        return 0
    print(dumps(L.payload()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
