"""Where can the 5-min chart of the 👀 Watch List page be drawn from stored minute bars? (2026-12-29)

A hand-run census, read only: stored Mongo reads through the page's own three-store reader, no minute fetch, no write. It is
one moment of one session, not a study. The numbers in docs/common_watch/watch_mine_rich_charts_2026_12_29.md came from the
two scratch probes this file joins (12-29, 14:50 ET). Never imported, never run by a test.

Run it by hand, outside 09:30-16:00 ET when it can wait, in a throwaway container of the api image (never in the live api
process, never copied into it), from the backend folder:

    PYTHONPATH=. python scripts/common_watch_reach_probe.py [board.json]

`board.json` = a saved answer of `GET /chart-maps/common-watch`. It names the cards; without it the card count is skipped
(building the board here would start the three slow lists).

Printed:
  1. cards on the board, by source: how many have any stored minute bar;
  2. Gajjala names of the session: how many get VWAP, zones, levels and the profile, how many get bars and averages only;
  3. his list and the names seated on the old board: which frames hold bars on the same route;
  4. milliseconds per read."""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def reach(sym: str, now) -> tuple:
    """({frame: bars}, {house part: there or not}, milliseconds) of one name on the chart route's own reader."""
    from chart_maps.gajjala import card_frames as CF
    from chart_maps.gajjala_watch import constants as WC
    t = time.perf_counter()
    p = CF.build(sym, now, stores=CF._stores(None))
    ms = (time.perf_counter() - t) * 1000
    frames = p.get("frames") or []
    return ({f["tf"]: len(f["tile"]["bars"]) for f in frames},
            {"vwap": any(c.get("tone") == WC.VWAP_TONE for f in frames for c in f["tile"]["curves"]),
             "zones": any(f["tile"]["bands"] for f in frames), "levels": bool(p.get("levels")),
             "profile": bool(p.get("vprofile"))}, ms)


def words(bars: dict, house: dict) -> str:
    have = [tf for tf, n in bars.items() if n] or ["no bars"]
    return " ".join(have) + " | " + (" ".join(k for k, v in house.items() if v) or "no house part")


def spread(ms: list) -> str:
    ms = sorted(ms)
    return f"median {ms[len(ms) // 2]:.1f} ms, p95 {ms[int(len(ms) * .95)]:.1f}, max {ms[-1]:.1f}" if ms else "nothing read"


def cards(path: str, now) -> None:
    with open(path, encoding="utf-8") as fh:
        board = json.load(fh)
    total = hit = 0
    for s in (s for b in board["blocks"] for s in b["sources"]):
        got = [(c["symbol"], reach(c["symbol"], now)) for c in s["cards"]]
        n = sum(any(bars.values()) for _sym, (bars, _h, _ms) in got)
        total, hit = total + len(got), hit + n
        print(f"  {s['key']}: {n} of {len(got)} cards have a stored minute bar")
    print(f"  ALL: {hit} of {total}")


def gajjala(now) -> None:
    from common_watch.adapters import gajjala as G
    raw = G.read(now)
    rows = G.judge(raw, now).get("rows") or []
    names = list(dict.fromkeys(r["symbol"] for r in rows))
    got = [reach(s, now) for s in names]
    print(f"  session {raw['session']}: {len(rows)} rows, {len(names)} names (none = no live session on this clock)")
    for k, n in Counter(words(b, h) for b, h, _ms in got).most_common():
        print(f"  {n}  {k}")
    print(f"  with VWAP: {sum(h['vwap'] for _b, h, _ms in got)} of {len(names)}; {spread([ms for _b, _h, ms in got])}")


def seated(now) -> None:
    from chart_maps.gajjala_watch import colls as CO
    from chart_maps.gajjala_watch import payload as PL
    from common_watch import mine
    his = mine.payload(now)
    if his["state"] != "ok":
        print(f"  his list was not read: {his['reason']}")
        return
    keys = {CO.fold(r["symbol"]) for r in his["rows"]}
    names = [r["symbol"] for r in PL.build(now).get("rows") or []]
    print(f"  his list {his['count']} of {his['max']}; seated on the old board {len(names)}")
    for who, group in (("his", [s for s in names if CO.fold(s) in keys]), ("other", [s for s in names if CO.fold(s) not in keys])):
        for k, n in Counter(words(*reach(s, now)[:2]) for s in group).most_common():
            print(f"  {n}  {who}: {k}")
    ms = []
    for r in his["rows"]:
        t = time.perf_counter()
        PL.build(now, only=[r["symbol"]])
        ms.append((time.perf_counter() - t) * 1000)
    print(f"  one name off the old board's own read: {spread(ms)}")


def main(argv: list) -> None:
    now = datetime.now(ET)
    print(f"read at {now.isoformat(timespec='seconds')}\n1. cards")
    if argv:
        cards(argv[0], now)
    else:
        print("  skipped: no saved board answer was given")
    print("2. Gajjala")
    gajjala(now)
    print("3. his list and the old board")
    seated(now)


if __name__ == "__main__":
    main(sys.argv[1:])
