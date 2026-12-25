"""Split-coverage probe (R2, 2026-12-25): how many names of each universe have a `si_share_basis` splits record.

READ ONLY. Finds only: no write, no fetch, no cache write. Prints counts as JSON. Moved here from the review round's
session scratch (P2_dm_memo_r2/probe_splits.py) so `docs/mcp_read_only.md` §11 cites a script in the repo.

What it counts, per universe, by what `si_share_basis` holds for each name:
  * `no_record`                  the name was never looked up (the shared judge blocks it `splits_not_read`);
  * `record_no_splits_subdoc`    a record with no splits read (blocked too);
  * `splits_status=<s>|rows=<yes|none>`  a splits read with its stored status (`short_interest.share_basis`'s rule
                                  decides which statuses are good; this probe only reports them).
Universes: the MCP's Dual Momentum universe (the latest `scan_runs` row's `candidate_snapshots`), the page's (the
latest scan's `all_results`), the Antonacci stock universe before the industry gate (non-ETF rows whose industry maps
to an ETF), and every `si_share_basis` record by splits status.

Run (read-only, a throwaway container on the app network; the scans volume mounted read-only for the latest scan):
  docker run --rm --network cheetah-market-app_default --env-file backend/.env -e MONGO_URL=mongodb://mongo:27017 \
    -e MONGO_DB=cheetah -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v "$PWD/backend:/app:ro" -w /app \
    cheetah-api:latest python scripts/split_coverage_probe.py
Last run 2026-12-25: MCP DM universe 2,105 names (684 no_record); page 2,107 (684); Antonacci stocks 750 (160).
"""
from __future__ import annotations

import collections
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SPLITS_COLL = "si_share_basis"


def classify(db, syms) -> dict:
    """{n, counts, examples} for `syms` by what `si_share_basis` holds. ONE find."""
    syms = sorted({str(s or "").strip().upper() for s in syms if s})
    docs = {d["_id"]: d for d in db[SPLITS_COLL].find({"_id": {"$in": syms}}, {"_id": 1, "splits": 1})}
    counts: collections.Counter = collections.Counter()
    examples: dict = collections.defaultdict(list)
    for s in syms:
        d = docs.get(s)
        if d is None:
            k = "no_record"
        elif not isinstance(d.get("splits"), dict):
            k = "record_no_splits_subdoc"
        else:
            sp = d["splits"]
            k = f"splits_status={sp.get('status')}|rows={'yes' if (sp.get('rows') or []) else 'none'}"
        counts[k] += 1
        if len(examples[k]) < 5:
            examples[k].append(s)
    return {"n": len(syms), "counts": dict(counts), "examples": dict(examples)}


def antonacci_stocks(rows, imap) -> list:
    """The Antonacci stock universe before the industry gate (the build's own walk: `sepa.antonacci.build.heavy`)."""
    from sepa.antonacci import channel as C
    from sepa.etf_universe import ETF_UNIVERSE
    out = []
    for r in rows or []:
        s = str((r or {}).get("symbol") or "").strip().upper()
        if not s or r.get("is_etf") or s in ETF_UNIVERSE or not r.get("industry"):
            continue
        if C.industry_etf(r["industry"], imap)["etf"] is None:
            continue
        out.append(s)
    return out


def by_status(db) -> dict:
    """Every `si_share_basis` record (state rows excluded) by its splits status."""
    c: collections.Counter = collections.Counter()
    for d in db[SPLITS_COLL].find({}, {"_id": 1, "splits.status": 1}):
        if str(d.get("_id")).startswith("state|"):
            continue
        sp = d.get("splits")
        c[sp.get("status") if isinstance(sp, dict) else "no_splits_subdoc"] += 1
    return {str(k): v for k, v in c.items()}


def probe(db, latest: dict, imap: dict) -> dict:
    out = {}
    run = db["scan_runs"].find_one({}, {"_id": 1, "generated_at": 1, "date_et": 1}, sort=[("generated_at", -1)])
    if run:
        snaps = [str(d["symbol"]).upper() for d in db["candidate_snapshots"].find({"scan_run_id": run["_id"]},
                                                                                 {"_id": 0, "symbol": 1})
                 if d.get("symbol")]
        out["mcp_dm_universe"] = dict(classify(db, snaps), run_generated_at=str(run.get("generated_at")),
                                      date_et=run.get("date_et"))
    rows = (latest or {}).get("all_results") or []
    out["page_dm_universe"] = dict(classify(db, [r.get("symbol") for r in rows]),
                                   scan_generated_at=(latest or {}).get("generated_at"))
    out["antonacci_stock_universe_pre_industry_gate"] = classify(db, antonacci_stocks(rows, imap))
    out["si_share_basis_all_records_by_splits_status"] = by_status(db)
    return out


def main() -> None:
    from pymongo import MongoClient

    from sepa import scanner
    from sepa.antonacci import channel as C
    db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "cheetah")]
    print(json.dumps(probe(db, scanner.load_latest() or {}, C.load_industry_map()), indent=1, default=str))


if __name__ == "__main__":
    main()
