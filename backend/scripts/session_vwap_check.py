#!/usr/bin/env python
"""Does `daytrading.session_vwap` count the trades the provider counts? One minute, trade by trade. RUN BY HAND ONLY.

IT CALLS THE PROVIDER: 1 GET for the provider's own minute bar and 1 or more for the stored trades (one per 50,000), at
most PAGES_MAX + 1 in all. Only off-hours and only with Ajay's yes. It writes nothing, here or in Mongo, and no result goes
into a fixture or a doc (vendor data). Header-live spec rev 2 §5.4, 2026-12-29.

It prints the minute's volume, average price, open, close and trade count twice, from the bar and from the trades that
`counts` / `sets_price` let through. Equal = the rule holds for that minute. These are STORED trades: whether the socket
delivers every one of them is a different question, and only the header's ⓘ check line answers it.

    container:  docker exec -i -w /app cheetah-market-app-api-1 \\
                    sh -c 'PYTHONPATH=/app python -u scripts/session_vwap_check.py SPY YYYY-MM-DD HH:MM'
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path[:0] = [_ROOT]

PAGES_MAX = 5


def get(url: str, params: dict) -> dict:
    from daytrading import data as D
    from massive_keys import stocks_key
    r = D._http_get(url, params={**params, "apiKey": stocks_key()}, timeout=20)
    if r.status_code != 200:
        raise SystemExit(f"HTTP {r.status_code}: nothing to compare")
    return r.json() or {}


def size_of(row: dict) -> float:
    return float(row.get("decimal_size") or row["size"])


def summary(trades: list) -> dict:
    """The minute the trades make, by the canonical rule. `trades` = the provider's rows in trade-time order."""
    from daytrading import session_vwap as SV
    counted = [t for t in trades if SV.counts(t.get("conditions"))]
    prices = [t["price"] for t in counted if SV.sets_price(t.get("conditions"))]
    v = sum(size_of(t) for t in counted)
    return {"v": round(v, 3), "vw": round(sum(size_of(t) * t["price"] for t in counted) / v, 4) if v else None,
            "o": prices[0] if prices else None, "c": prices[-1] if prices else None, "n": len(counted)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("symbol")
    ap.add_argument("day", help="YYYY-MM-DD, ET")
    ap.add_argument("minute", help="HH:MM, ET, the minute's start")
    a = ap.parse_args(argv)
    from daytrading import session_vwap as SV
    from daytrading.data import BASE_URL
    sym = a.symbol.upper()
    start = int(datetime.fromisoformat(f"{a.day}T{a.minute}:00").replace(tzinfo=SV.ET).timestamp() * 1000)
    bar = (get(f"{BASE_URL}/v2/aggs/ticker/{sym}/range/1/minute/{start}/{start}", {"adjusted": "true", "limit": 10}).get("results") or [{}])[0]
    page = get(f"{BASE_URL}/v3/trades/{sym}", {"timestamp.gte": start * 10 ** 6, "timestamp.lt": (start + SV.MINUTE_MS) * 10 ** 6,
                                               "limit": 50000, "sort": "timestamp", "order": "asc"})
    trades, pages = list(page.get("results") or []), 1
    while page.get("next_url") and pages < PAGES_MAX:
        page = get(page["next_url"], {})
        trades += page.get("results") or []
        pages += 1
    print(f"{sym} {a.day} {a.minute} ET: {len(trades)} stored trades, {pages + 1} GETs{', CUT SHORT' if page.get('next_url') else ''}")
    print("  provider bar ", {k: bar.get(k) for k in ("v", "vw", "o", "c", "n")})
    print("  from trades  ", summary(trades))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
