"""🌆 End-of-session seats — the read-only probe (2026-11-30, spec onwatch rev 2 §4 WP-A step 5, §5.2).

Ajay 2026-11-30, verbatim: "From toda, I would like you to add EOD high demand ones in to watch list... Which has a very
good price acction at the end of session, Like AEHL was yesterday.."

Judges ONE base session B with THE engine — `eodwatch.judge` (seat session = the market day after B) + `eodwatch.select`
with empty his / 🚫 / × sets — never `step`, writes nothing (find / find_one only). Prints n, k, the cut, each group's
names, the seated table and the wall time of each read. Nothing here re-implements a rule: every number comes from the
engine (tests/test_gajjala_watch_eodwatch_2026_11_30.py pins `run` == judge + select on a fixture).

The api container runs origin/main (no eodwatch.py) — run it in a throwaway container with the worktree's backend
mounted read-only (spec §5.2), outside RTH:

  python scripts/eodwatch_probe.py --base 2026-11-27 [--json]

Expected (spec §1.5): --base 2026-11-27 → 13 names, AEHL among them (demand at the 17:01 pass + top #7 of 65);
--base 2026-11-30 → 9 names. Display only. UNMEASURED.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

BACKEND = (str(Path(__file__).resolve().parents[1])
           if str(globals().get("__file__") or "").endswith(".py") else None)
if BACKEND and BACKEND not in sys.path and not __package__:
    sys.path.insert(0, BACKEND)


def _timed(mod, name: str, wall: dict):
    """Wrap `mod.name` so each call adds its wall seconds to `wall[name]`; returns the original (to restore)."""
    orig = getattr(mod, name)

    def wrapper(*a, **k):
        t0 = time.perf_counter()
        try:
            return orig(*a, **k)
        finally:
            wall[name] = round(wall.get(name, 0.0) + time.perf_counter() - t0, 4)
    setattr(mod, name, wrapper)
    return orig


def run(base: date, *, stores=None) -> dict:
    """{base, seat, n, k, cut, demand_pass_et, groups {kind: [SYM]}, seated [row], skipped, wall} — the engine's
    `judge` + `select` (empty his / 🚫 / × sets, cap C.EOD_MAX_SEATS). Reads only."""
    from catalysts.medical.reaction import next_market_day
    from chart_maps.gajjala_watch import auto as AUTO
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import eodwatch as EW
    from chart_maps.gajjala_watch import runners as RN
    from chart_maps.gajjala import tab as GT
    seat = next_market_day(base)
    if GT._prev_market_day(seat) != base:
        raise ValueError(f"{base.isoformat()} is not a market session")
    stores = stores if stores is not None else AUTO._default_stores()
    wall: dict = {}
    saved = [(RN, "read_day", _timed(RN, "read_day", wall)), (EW, "last_ah_pass", _timed(EW, "last_ah_pass", wall)),
             (AUTO, "_tracker_docs", _timed(AUTO, "_tracker_docs", wall))]
    t0 = time.perf_counter()
    try:
        cands, stats = EW.judge(seat, stores=stores)
    finally:
        for mod, name, orig in saved:
            setattr(mod, name, orig)
    wall["judge"] = round(time.perf_counter() - t0, 4)
    seated, sk = EW.select(cands, manual_k=set(), bk=frozenset(), blocked_k=set(), cap=C.EOD_MAX_SEATS)
    skipped = {k: int(stats["skipped"].get(k, 0)) + int(sk.get(k, 0)) for k in C.EOD_SKIP_KEYS}
    groups = {k: sorted(c["symbol"] for c in cands.values() if k in c["kinds"]) for k in C.EOD_KINDS}
    rows = [{"symbol": c["symbol"], "kinds": c["kinds"], "setups": c["setups"], "pct": c["pct"], "price": c["price"],
             "close": c["close"], "close_et": c["close_et"], "last_et": c["last_et"], "src": c["src"],
             "rank": c["rank"], "n": c["n"], "k": c["k"], "k10": c["k10"]} for c in seated]
    return {"base": base.isoformat(), "seat": seat.isoformat(), "n": stats["n"], "k": stats["k"], "cut": stats["cut"],
            "demand_pass_et": stats["demand_pass_et"], "groups": groups, "seated": rows, "skipped": skipped,
            "wall": wall}


def _print(out: dict) -> None:
    print(f"base {out['base']} → seat {out['seat']} · top n={out['n']} k={out['k']} cut={out['cut']} · "
          f"K10 pass {out['demand_pass_et']}")
    for k, v in out["groups"].items():
        print(f"  {k:7s} {len(v):3d}  {' '.join(v)}")
    print(f"  seated {len(out['seated'])}")
    for r in out["seated"]:
        print(f"    {r['symbol']:6s} {str(r['pct']):>9s}%  {'+'.join(r['kinds']):18s} close {r['close']} @ "
              f"{r['close_et']} → {r['price']} @ {r['last_et']} ({r['src']}) rank {r['rank']}/{r['n']} "
              f"setups {','.join(r['setups']) or '—'}")
    print(f"  skipped {out['skipped']}")
    print(f"  wall s {out['wall']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="the base session B (YYYY-MM-DD) — the session judged")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    out = run(date.fromisoformat(a.base))
    if a.json:
        print(json.dumps(out, default=str, sort_keys=True))
    else:
        _print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
