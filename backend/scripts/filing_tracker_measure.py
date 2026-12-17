"""📑 Filings tab — WP-B timings (spec `filings` rev 2 §4 WP-B "Measure"); the numbers in
`docs/chart_maps/filings_tab_2026_12_16.md` § "Measured".

READ-ONLY. Every pymongo write (`update_one`, `update_many`, `replace_one`, `insert_one`, `insert_many`, `delete_one`,
`delete_many`, `bulk_write`, `find_one_and_update`, `find_one_and_replace`) is counted and SKIPPED before any app
import connects; Mongo stays reachable for reads. No StockTwits call: the input is the 49 captured posts in
`tests/fixtures/filingtracker_2026_12_16.json` through `feed.parse_post`. Real Massive minute reads (one per name) and
one `bulk_snapshot` per `served()` call; the progress store is in memory.

What it times: (2) `progress.run` over the 49 names; (1) `board.served(kick=False)` three times and its
`bulk_snapshot` share; (3) `sepa.research.compute_research` per name (args, default NXGL TMC LX). Prints one JSON.

RUN (outside RTH, in a THROWAWAY container only — never the live api / cron containers; one at a time):
  docker run --rm --cpus 1 --network cheetah-market-app_default \\
    -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
    -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
    --env-file <600-mode key file holding the Massive key> -v <tree>/backend:/app:ro \\
    -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app \\
    cheetah-api:latest python -u /app/scripts/filing_tracker_measure.py NXGL TMC LX > <out dir>/measure.out
The read-only scans volume makes the price-cache parquet write fail on stderr ("Read-only file system"); expected.
"""
from __future__ import annotations

import collections
import json
import statistics
import sys
import time

import pymongo.collection as PC

SKIPPED = collections.Counter()
WRITES = ("update_one", "update_many", "replace_one", "insert_one", "insert_many", "delete_one", "delete_many",
          "bulk_write", "find_one_and_update", "find_one_and_replace")


def _skip(name):
    def f(self, *a, **k):
        SKIPPED["%s.%s" % (self.name, name)] += 1
        return None
    return f


for _n in WRITES:
    setattr(PC.Collection, _n, _skip(_n))

from daytrading import data as DD                        # noqa: E402
from filing_tracker import board as B                    # noqa: E402
from filing_tracker import feed as F                     # noqa: E402
from filing_tracker import progress as P                 # noqa: E402
from sepa import prices as SP                            # noqa: E402
from stocktwits_client import parse_created_at           # noqa: E402

out = {}
msgs = json.load(open("/app/tests/fixtures/filingtracker_2026_12_16.json"))
msgs = msgs.get("messages", msgs) if isinstance(msgs, dict) else msgs
rows = []
for m in msgs:
    m = dict(m)
    m["_epoch"] = parse_created_at(m.get("created_at"))
    r = F.parse_post(m)
    if r:
        r["_id"] = r["msg_id"]
        rows.append(r)
out["posts"] = len(rows)
out["names"] = len({s for r in rows for s in P.pair_symbols(r)})


class Coll:
    def __init__(self):
        self.docs = {}

    def find_one(self, q):
        return self.docs.get(q.get("_id"))

    def find(self, q, proj=None):
        ids = q.get("msg_id", {}).get("$in", [])
        return [d for d in self.docs.values() if d.get("msg_id") in ids]

    def replace_one(self, q, doc, upsert=False):
        self.docs[q["_id"]] = doc

    def update_one(self, q, upd, upsert=False):
        self.docs.setdefault(q["_id"], {"_id": q["_id"]}).update(upd.get("$set") or {})


class DB(dict):
    pass


db = DB()
db[P.PROGRESS_COLL] = Coll()
P._posts = lambda _db, after_epoch=None: list(rows)

# (2) the 49-name pass, real fetch
reads, fails = [], []


def timed_fetch(sym, a, b, cb=None):
    t = time.perf_counter()
    f = DD._fetch_massive_minute(sym, a, b, cb=cb)
    reads.append(time.perf_counter() - t)
    if DD.last_fetch_failed():
        fails.append(sym)
    return f


t0 = time.perf_counter()
res = P.run(db=db, fetch=timed_fetch)
out["pass"] = {"wall_s": round(time.perf_counter() - t0, 3), "result": res, "reads": len(reads),
               "read_median_s": round(statistics.median(reads), 3) if reads else None,
               "read_max_s": round(max(reads), 3) if reads else None, "failed_syms": fails}
docs = db[P.PROGRESS_COLL].docs
out["pass"]["base_none"] = sorted(d["_id"] for d in docs.values() if d.get("_id") != "state" and not d.get("base"))
out["pass"]["no_leg"] = sum(1 for d in docs.values() if d.get("_id") != "state" and d.get("last") is None)

# (1) served(kick=False) x3, the snapshot share
snap_t = []
real_snap = SP.bulk_snapshot


def timed_snap(syms):
    t = time.perf_counter()
    r = real_snap(syms)
    snap_t.append(time.perf_counter() - t)
    return r


walls = []
pay = None
for _ in range(3):
    t = time.perf_counter()
    pay = B.served(kick=False, deps={"rows": lambda a, b: list(rows), "count_before": lambda d: 0,
                                    "state": lambda: {}, "progress": lambda ids: dict(docs),
                                    "snapshot": timed_snap})
    walls.append(time.perf_counter() - t)
json.dumps(pay, allow_nan=False)
out["served"] = {"walls_s": [round(w, 3) for w in walls], "snapshot_s": [round(s, 3) for s in snap_t],
                 "rows": len(pay["rows"]), "counts": pay["counts"], "coverage": pay["coverage"],
                 "pct_served": sum(1 for r in pay["rows"] if r["px"]["pct"] is not None),
                 "pct_reasons": dict(collections.Counter(r["px"]["pct_reason"] for r in pay["rows"]
                                                         if r["px"]["pct"] is None)),
                 "bad_order": [r["row_id"] for r in pay["rows"] if r["px"]["pct"] is not None
                               and not (r["px"]["lo"] <= r["px"]["now"] <= r["px"]["hi"])]}
SKIPPED_SERVE = dict(SKIPPED)
SKIPPED.clear()

# (3) research seconds per name, writes counted and skipped
from sepa import research as R                           # noqa: E402
names = sys.argv[1:] or ["NXGL", "TMC", "LX"]
have = R.decision_snapshot(names)
res3 = {}
for s in names:
    before = dict(SKIPPED)
    t = time.perf_counter()
    try:
        blob = R.compute_research(s)
        ok = blob is not None
    except Exception as exc:                             # noqa: BLE001
        ok = "raised %s" % type(exc).__name__
    res3[s] = {"seconds": round(time.perf_counter() - t, 2), "ok": ok, "had_row": s in have,
               "skipped": {k: v - before.get(k, 0) for k, v in SKIPPED.items() if v - before.get(k, 0)}}
out["research"] = res3
out["skipped_writes"] = {"pass_and_served": SKIPPED_SERVE, "research": dict(SKIPPED)}
print(json.dumps(out, indent=1, default=str))
