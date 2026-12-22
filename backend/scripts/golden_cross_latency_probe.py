"""Time the 📈 Golden Cross board request on the real caches. READ-ONLY.

The re-runnable measurement behind the latency, cache-age and call-count numbers in
`docs/chart_maps/golden_cross_tab_board_2026_12_20.md`. Run it in a THROWAWAY container only, with the
worktree's backend mounted read-only — never inside `cheetah-market-app-api-1`, never 09:30-16:00 ET:

    docker run -d --rm --name verify-gc-board --cpus 2 --network cheetah-market-app_default \\
      --env-file <main tree>/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah \\
      -e TZ=America/New_York -e SEPA_UNIVERSE_MODE=full -e PYTHONDONTWRITEBYTECODE=1 \\
      -e MASSIVE_WS_ENABLED=false -e FINNHUB_POLLER_ENABLED=false \\
      -v <worktree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \\
      -w /app cheetah-api:latest sleep 1800
    docker exec -w /app verify-gc-board python -m scripts.golden_cross_latency_probe
    docker exec -w /app verify-gc-board python -m scripts.golden_cross_latency_probe --payload > payload.json
    docker stop verify-gc-board

READ-ONLY BY CONSTRUCTION, set up BEFORE the first board call:
  * every pymongo write method COUNTS the attempt (by collection) and RAISES. `create_index` /
    `create_indexes` are the one exception: a counted NO-OP (nothing reaches Mongo), because
    `prices._get_mongo` runs one on first use and a raise there disables the price cache for the
    process — the board would be emptied by the guard itself (the oversold_tab_probe recipe);
  * `prices._fetch`, `prices._mongo_put` and `prices._parquet_put` COUNT the attempt and RAISE — a
    provider history fetch or a price-cache write is never let through;
  * `board._bulk_snaps` (the one provider quote call) and `prices.bulk_cached_frames` (Mongo finds)
    are counted and let through — they are reads.

It prints (stderr), in order: the memo build (`golden_cross_tab.cached_or_warm(sync=True)`, timed apart),
the pool's price-cache age (min / median / max hours from ONE projection find on `symbol, cached_at`)
beside `prices.CACHE_TTL_SEC`, the first board request, then 5 warm requests (median + max) with the
per-request call counts. Expected per warm request: `_bulk_snaps` 1, `bulk_cached_frames` 2 (the
builder's pool read + `board()`'s burst read), `_fetch` / `_mongo_put` / `_parquet_put` 0, blocked
writes to `chart_maps_membership` and `price_cache` 0.

VOID — prints `VOID: <reason>`, exits 2, prints NO latency line and NO payload — when the board state is
not `ready`, when `shown < min(listed, limit)`, or when any `_fetch` / `_mongo_put` / `_parquet_put`
attempt was counted. A fast number from an emptied board is never reported.

`--payload` prints ONE board payload (`json.dumps(..., allow_nan=False)`) to stdout — only on a run that
did not VOID. Not a study: a timing and a count; no placebo applies. UNMEASURED as an edge.
"""
from __future__ import annotations

import argparse
import collections
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ET = ZoneInfo("America/New_York")
TAB = "golden_cross"
LIMIT = 80                           # == board.LIMIT_MAX == the page's BOARD_LIMIT (asserted below)
WARM_CALLS = 5
WRITE_METHODS = ("insert_one", "insert_many", "update_one", "update_many", "replace_one",
                 "delete_one", "delete_many", "find_one_and_update", "find_one_and_replace",
                 "find_one_and_delete", "bulk_write", "drop", "drop_index", "drop_indexes", "rename")
INDEX_METHODS = ("create_index", "create_indexes")
PRICE_BLOCKED = ("_fetch", "_mongo_put", "_parquet_put")
MUST_BE_ZERO_COLLS = ("chart_maps_membership", "price_cache")

CALLS: collections.Counter = collections.Counter()           # function -> calls (this request)
WRITES: collections.Counter = collections.Counter()          # "coll.method" -> blocked attempts
INDEX_NOOPS: collections.Counter = collections.Counter()     # "coll.method" -> counted no-ops


class Blocked(PermissionError):
    """Raised by every blocked write / fetch / put — the probe never lets one through."""


def _err(*a) -> None:
    print(*a, file=sys.stderr, flush=True)


def install_guards() -> None:
    from pymongo.collection import Collection
    from sepa import prices
    from chart_maps import board as B

    def _block(name):
        def _raise(self, *a, **k):
            WRITES[f"{getattr(self, 'name', '?')}.{name}"] += 1
            raise Blocked(f"golden_cross_latency_probe: blocked {getattr(self, 'name', '?')}.{name}")
        return _raise

    def _noop(name):
        def _index(self, *a, **k):
            INDEX_NOOPS[f"{getattr(self, 'name', '?')}.{name}"] += 1
            return "blocked_index" if name == "create_index" else []
        return _index

    for m in WRITE_METHODS:
        if hasattr(Collection, m):
            setattr(Collection, m, _block(m))
    for m in INDEX_METHODS:
        if hasattr(Collection, m):
            setattr(Collection, m, _noop(m))

    def _price_block(name):
        def _raise(*a, **k):
            CALLS[name] += 1
            raise Blocked(f"golden_cross_latency_probe: blocked prices.{name}")
        return _raise

    for name in PRICE_BLOCKED:
        setattr(prices, name, _price_block(name))

    real_bcf = prices.bulk_cached_frames
    real_snaps = B._bulk_snaps

    def _bcf(symbols):
        CALLS["bulk_cached_frames"] += 1
        return real_bcf(symbols)

    def _snaps(symbols):
        CALLS["_bulk_snaps"] += 1
        return real_snaps(symbols)

    prices.bulk_cached_frames = _bcf
    B._bulk_snaps = _snaps


def _reset() -> None:
    CALLS.clear()
    WRITES.clear()
    INDEX_NOOPS.clear()


def _counts_line() -> dict:
    return {"_bulk_snaps": CALLS["_bulk_snaps"], "bulk_cached_frames": CALLS["bulk_cached_frames"],
            **{n: CALLS[n] for n in PRICE_BLOCKED},
            "blocked_writes": dict(WRITES), "index_noops": dict(INDEX_NOOPS)}


def _fetch_attempts() -> int:
    return sum(CALLS[n] for n in PRICE_BLOCKED)


def _pool(entry: dict, limit: int) -> list:
    """The builder's pool, by the builder's own rules (rank -> house floor -> limit + BAR_BUFFER)."""
    from chart_maps import board as B
    from chart_maps import golden_cross_tab as GC
    tier = B.default_min_tier(TAB)
    rows = [r for r in GC.rank(entry) if B.passes_liquidity(r.get("adv50"), tier)]
    return [r["symbol"] for r in rows[:limit + B.BAR_BUFFER]]


def _cache_age(symbols: list) -> dict:
    """ONE projection find on `symbol, cached_at` over the pool. Hours old, now."""
    from sepa import prices
    coll = prices._get_mongo()
    if coll is None or not symbols:
        return {"n": 0, "min_h": None, "median_h": None, "max_h": None, "past_ttl": None}
    now = time.time()
    ages = []
    for doc in coll.find({"symbol": {"$in": list(symbols)}}, {"symbol": 1, "cached_at": 1, "_id": 0}):
        ts = doc.get("cached_at")
        if isinstance(ts, (int, float)):
            ages.append((now - float(ts)) / 3600.0)
    if not ages:
        return {"n": 0, "min_h": None, "median_h": None, "max_h": None, "past_ttl": None}
    ttl_h = prices.CACHE_TTL_SEC / 3600.0
    return {"n": len(ages), "of": len(symbols), "min_h": round(min(ages), 2),
            "median_h": round(statistics.median(ages), 2), "max_h": round(max(ages), 2),
            "past_ttl": sum(1 for a in ages if a >= ttl_h)}


def void_reason(out: dict, limit: int, fetch_attempts: int) -> str | None:
    """The VOID rule — pure, so a test pins it. None = the run may report a latency."""
    from chart_maps import golden_cross_tab as GC
    block = (out or {}).get(GC.BLOCK_KEY) or {}
    if block.get("state") != "ready":
        return f"board state is {block.get('state')!r}, not 'ready'"
    c = block.get("counts") or {}
    listed, shown = int(c.get("listed") or 0), len((out or {}).get("tiles") or [])
    if shown < min(listed, limit):
        return f"shown {shown} < min(listed {listed}, limit {limit})"
    if fetch_attempts:
        return f"{fetch_attempts} counted _fetch / _mongo_put / _parquet_put attempt(s)"
    return None


def _void(reason: str) -> int:
    _err(f"VOID: {reason}")
    return 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.golden_cross_latency_probe")
    ap.add_argument("--payload", action="store_true", help="print ONE board payload to stdout")
    args = ap.parse_args(argv)

    install_guards()
    from chart_maps import board as B
    from chart_maps import golden_cross_tab as GC
    from sepa import prices
    assert LIMIT == B.LIMIT_MAX, (LIMIT, B.LIMIT_MAX)

    now = datetime.now(ET)
    _err(f"golden_cross_latency_probe @ {now.isoformat(timespec='seconds')} "
         f"(session {GC.session_for(now).isoformat()})")

    _reset()
    t0 = time.perf_counter()
    got = GC.cached_or_warm("full", now=now, sync=True)
    memo_s = time.perf_counter() - t0
    entry = got.get("entry") or {}
    _err(f"memo build (sync=True): {memo_s:.2f} s · as_of {entry.get('as_of')} · "
         f"counts {json.dumps(entry.get('counts'), sort_keys=True)} · calls {json.dumps(_counts_line())}")
    if got.get("state") != "ready":
        return _void(f"memo state is {got.get('state')!r}")

    pool = _pool(entry, LIMIT)
    age = _cache_age(pool)
    _err(f"pool price-cache age: {json.dumps(age)} · CACHE_TTL_SEC {prices.CACHE_TTL_SEC} "
         f"({prices.CACHE_TTL_SEC / 3600.0:.0f} h)")

    _reset()
    t0 = time.perf_counter()
    first = B.board(tab=TAB, limit=LIMIT)
    first_ms = (time.perf_counter() - t0) * 1000.0
    first_calls = _counts_line()
    reason = void_reason(first, LIMIT, _fetch_attempts())
    if reason:
        return _void(f"first request: {reason}")

    warm, per = [], []
    out = first
    for _ in range(WARM_CALLS):
        _reset()
        t0 = time.perf_counter()
        out = B.board(tab=TAB, limit=LIMIT)
        warm.append((time.perf_counter() - t0) * 1000.0)
        per.append(_counts_line())
        reason = void_reason(out, LIMIT, _fetch_attempts())
        if reason:
            return _void(f"warm request: {reason}")

    block = out.get(GC.BLOCK_KEY) or {}
    c = block.get("counts") or {}
    _err(f"first request: {first_ms:.0f} ms · calls {json.dumps(first_calls)}")
    for i, (ms, cl) in enumerate(zip(warm, per), 1):
        _err(f"warm {i}: {ms:.0f} ms · calls {json.dumps(cl)}")
    _err(f"LATENCY warm median {statistics.median(warm):.0f} ms · max {max(warm):.0f} ms · "
         f"first {first_ms:.0f} ms · memo build {memo_s:.2f} s")
    _err(f"board: listed {c.get('listed')} · shown {c.get('shown')} · cut {c.get('cut')} · "
         f"not_drawn {c.get('not_drawn')} · dropped_thin {c.get('dropped_thin')} · fired {c.get('fired')}")
    bad = {k: v for k, v in (per[-1]["blocked_writes"] or {}).items()
           if k.split(".")[0] in MUST_BE_ZERO_COLLS}
    if bad:
        _err(f"NOTE: blocked writes to a must-be-zero collection: {json.dumps(bad)}")
    if args.payload:
        print(json.dumps(out, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
