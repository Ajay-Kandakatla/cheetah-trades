"""🌙 Gajjala's Watch — READ-ONLY probe of the overnight read (spec overnight_fix rev 2 §4.2 / §5.2, 2026-12-06).

Ajay 2026-12-06, verbatim: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
too for us.." · "I am talking about Gajjala's watch list".

Runs `night.run_pass(dry=True)` — reads the stored tile docs (Mongo) and ONE Massive minute range per name, writes
NOTHING (the dry run is pinned write-free by tests/test_gajjala_watch_night_negatives_2026_12_06.py) — and prints, per
name, the status, the scale word, the anchor, the last overnight price and the bar counts per frame. No key is printed.

  python -m scripts.gajjala_watch_night_probe --symbols JEM,MU,ABTS,CIGL
  python -m scripts.gajjala_watch_night_probe --symbols JEM --now 2026-12-06T22:30:00 --full

Expected on a market night: a name that printed overnight → `ok` (bars with s "night"); a split name with no overnight
print → `no_prints` + scale `differs`; with prints → `scale_mismatch` + a `last.price`. Outside a session → `refused` /
`window closed`, zero fetches.
"""
from __future__ import annotations

import argparse
import json
import sys


def summary(res: dict) -> dict:
    """The probe's compact read of a dry pass: per name {status, scale, anchor, last, bars per frame}."""
    rows = {}
    for d in res.get("docs") or []:
        last = d.get("last") or {}
        rows[d["_id"]] = {"status": d.get("status"), "scale": d.get("scale"), "anchor": d.get("anchor"),
                          "last_price": last.get("price"), "last_t": last.get("t"), "n_bars": last.get("n_bars"),
                          "volume": last.get("volume"),
                          "frames": {tf: len(b) for tf, b in (d.get("frames") or {}).items()}}
    return {k: res.get(k) for k in ("state", "reason", "trade_date", "n", "n_traded", "n_failed")} | {"names": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.gajjala_watch_night_probe", description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", default=None, help="A,B — default: every stored tile doc of the base session")
    ap.add_argument("--now", default=None, help="ISO instant, ET when naive (default: the real clock)")
    ap.add_argument("--full", action="store_true", help="print the full docs it would store")
    args = ap.parse_args(argv)
    sys.dont_write_bytecode = True
    from chart_maps.gajjala_watch import night as N
    syms = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    now = N._parse_now(args.now) if args.now else None
    res = N.run_pass(now, symbols=syms, dry=True)
    print(json.dumps(res if args.full else summary(res), default=str, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
