"""How far is the tier boxes' RTH VWAP (stored 5-minute bars) from the provider's own? (2026-12-30)

A hand-run check, read only: two finds a day (`luk_reads`, `intraday_cache`), no provider request, no write. It measures one
number against another; it says nothing about whether any price is a good one to act on. Never imported, never run by a test.

Run it by hand, outside 04:00-20:00 ET when it can wait, in a throwaway container of the api image, from the backend folder:

    PYTHONPATH=. python scripts/luk_tier_vwap_check.py 2026-12-22 2026-12-23 2026-12-28 2026-12-29

For every name of a day with both a stored Luk read and stored minutes, the absolute difference in percent from
sum(volume * provider minute VWAP) / sum(volume), both ended at the same bar:
  5-min bars     `luk.tier_now.vwap_of`, what the page prints
  1-min card     `indicators.vwap_session` over the stored minutes, the engine of the Luk card's line
A name with one or two bars can be far off (12.0% on the four days above). A day is not on file in `intraday_cache` until it is over."""
from __future__ import annotations

import math
import sys
from datetime import date


def _pct(value: float, ref: float) -> float:
    return abs(value / ref - 1) * 100


def day_diffs(day: date) -> tuple:
    """([5-min differences], [1-min differences], {reason: names left out}) of one day."""
    import pandas as pd
    from chart_maps.gajjala import store as GS
    from chart_maps.luk import store as LS
    from chart_maps.luk import tier_now as TN
    from daytrading import session_vwap as SVW
    from daytrading.indicators import vwap_session
    from sepa.symbols import for_massive
    span, iso = SVW.window(day), day.isoformat()
    reads, minutes = GS._coll(LS.READS), GS._coll("intraday_cache")
    if span is None or reads is None or minutes is None:
        raise SystemExit(f"{iso}: no session, or no store")
    ours, left = {}, {}
    for d in reads.find({"date": iso}, {"symbol": 1, "tile.bars5": 1}):
        got, why = TN.vwap_of((d.get("tile") or {}).get("bars5"), day)
        if got is None:
            left[why] = left.get(why, 0) + 1
        else:
            ours[for_massive(d["symbol"]).upper()] = got
    five, one, seen = [], [], set()
    for doc in minutes.find({"date": iso, "symbol": {"$in": sorted(ours)}}, {"symbol": 1, "bars": 1}):
        df = pd.DataFrame(doc.get("bars") or [])
        got = ours[doc["symbol"]]
        if df.empty or "ts_utc" not in df.columns:
            continue
        df = df.set_index(pd.to_datetime(df.pop("ts_utc"))).sort_index()
        df = df[(df.index >= pd.Timestamp(span[0], unit="ms")) & (df.index < pd.Timestamp(got["at_ms"], unit="ms"))]
        ref = SVW.series(df, span[0], got["at_ms"])
        if not len(ref) or not math.isfinite(ref.iloc[-1]) or ref.iloc[-1] <= 0:
            continue
        seen.add(doc["symbol"])
        five.append(_pct(got["value"], ref.iloc[-1]))
        card = float(vwap_session(df.assign(session="rth"), session="rth").iloc[-1])
        if math.isfinite(card):
            one.append(_pct(card, ref.iloc[-1]))
    if len(ours) > len(seen):
        left["no_minutes"] = len(ours) - len(seen)
    return five, one, left


def line(label: str, diffs: list) -> str:
    if not diffs:
        return f"{label:<24} n    0"
    d = sorted(diffs)
    return (f"{label:<24} n {len(d):>4}  median {d[len(d) // 2]:.3f}%  p95 {d[min(len(d) - 1, int(len(d) * .95))]:.2f}%"
            f"  max {d[-1]:.1f}%")


def main(argv: list) -> int:
    if not argv:
        print(__doc__)
        return 2
    all_five, all_one = [], []
    for day in (date.fromisoformat(a) for a in argv):
        five, one, left = day_diffs(day)
        all_five += five
        all_one += one
        print(line(f"{day} 5-min bars", five))
        print(line(f"{day} 1-min card", one))
        print("  left out: " + (", ".join(f"{k} {n}" for k, n in sorted(left.items())) or "none"))
    print(line("all days, 5-min bars", all_five))
    print(line("all days, 1-min card", all_one))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
