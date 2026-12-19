"""Read-only probe (rev 2, 2026-12-18). Pipe over stdin to a SEPARATE python
process in the api container; nothing is copied into /app, nothing is written.

  SYMS36="$(cat syms36.txt)" CANDS="$(cat cand_syms.txt)" docker exec -i \
    -e SYMS36 -e CANDS -w /app cheetah-market-app-api-1 python - < probe_frames_fed.py

The container runs origin/main, which has no `frames=` on `_attach_bars`. The
frame-fed path is re-implemented here by pointing `prices.load_prices` (in THIS
process only) at the frames `_burst_frames` already read; the repo test
`test_frames_fed_equals_load_prices_fed_on_a_fresh_doc` pins the equality.
`_fetch` / `_mongo_put` / `_parquet_put` are replaced by counters, so a write or
a provider fetch cannot happen and would be counted if attempted.
"""
import os, time, collections
t00 = time.time()
from sepa import prices as P
from chart_maps import board as B
cands = [s for s in os.environ["CANDS"].split(",") if s]
s36 = os.environ["SYMS36"].replace(",", " ").split()
coll = P._get_mongo()
now = time.time()
print("cache docs", coll.estimated_document_count(), "ttl-expired",
      coll.count_documents({"cached_at": {"$lt": now - P.CACHE_TTL_SEC}}), "TTL h", P.CACHE_TTL_SEC / 3600)
ages, lasts, have = [], collections.Counter(), 0
for d in coll.find({"symbol": {"$in": cands}}, {"symbol": 1, "cached_at": 1, "bars": {"$slice": -1}}):
    have += 1
    ages.append((now - (d.get("cached_at") or 0)) / 3600)
    lasts[str(((d.get("bars") or [{}])[-1]).get("date"))[:10]] += 1
ages.sort()
print("candidates", len(cands), "with doc", have, "age h min/med/max", round(ages[0], 2),
      round(ages[len(ages) // 2], 2), round(ages[-1], 2), "expired", sum(a >= P.CACHE_TTL_SEC / 3600 for a in ages))
print("last cached bar date:", dict(lasts))
calls = collections.Counter()
P._fetch = lambda *a, **k: calls.update(["fetch"]) or None
P._mongo_put = lambda *a, **k: calls.update(["mongo_put"])
P._parquet_put = lambda *a, **k: calls.update(["parquet_put"])
t0 = time.time(); frames = B._burst_frames(s36); t_frames = time.time() - t0
nan_rows = sum(int(df[["open", "high", "low", "close"]].isna().any(axis=1).sum()) for df in frames.values())
print("36 frames:", len(frames), "in", round(t_frames, 3), "s; NaN OHLC rows", nan_rows)
P.load_prices = lambda sym, *a, **k: (calls.update(["load_prices_frame_fed"]) or frames.get(str(sym).upper()))
def run(syms):
    tiles = [{"symbol": s, "bars": [], "bands": [], "lines": [], "markers": [], "badges": [], "stats": []}
             for s in syms if s in frames]
    t0 = time.time(); raw = B._bulk_snaps([t["symbol"] for t in tiles]); t_snap = time.time() - t0
    t0 = time.time(); B._attach_bars(tiles, B.ZONE_BARS_MAX, snaps=raw); t_bars = time.time() - t0
    return (len(tiles), sum(len(t["bars"]) == B.ZONE_BARS_MAX for t in tiles),
            sum(len(t.get("curves") or []) == 3 for t in tiles), round(t_snap, 3), round(t_bars, 3))
print("frames-fed 36 (tiles, 252-bar, 3-curve, snap s, bars+MAs s):", run(s36))
print("frames-fed 12:", run(s36[:12]))
print("frames-fed 1:", run(s36[:1]))
print("calls", dict(calls))
print("probe wall", round(time.time() - t00, 2))
