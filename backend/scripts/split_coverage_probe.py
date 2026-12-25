"""Split-coverage probe (R2, 2026-12-25): for how many names of each universe were the splits READ for every judged day.

READ ONLY. Finds only: no write, no fetch, no cache write. Prints counts as JSON.

`market` = the market-wide splits read given with `--artifact` (default: the path in `SPLIT_MARKET_READ`), the only
proof there is: its days, its hash, or why it was refused. `coverage` per universe = the shared judge's own answer
(`sepa.split_coverage.cover` over the first judged bar's day .. the last session, closed bars as the MCP reads them):
`covered`, `blocked` by reason, and `split_in_window`: every name with a split on file inside its judged days.

What it also counts, per universe, by what `si_share_basis` holds for each name (NEVER proof, whatever its status):
  * `no_record`                  the name was never looked up;
  * `record_no_splits_subdoc`    a record with no splits read;
  * `splits_status=<s>|rows=<yes|none>`  a splits read with its stored status.
Universes: the MCP's Dual Momentum universe (the latest `scan_runs` row's `candidate_snapshots`), the page's (the
latest scan's `all_results`), the Antonacci stock universe before the industry gate (non-ETF rows whose industry maps
to an ETF), and every `si_share_basis` record by splits status.

`--export-days` prints instead the splits the stored by-day docs hold, {"days": [...], "rows": [[ticker, day, from,
to]]}, the input of `scripts/split_market_check.py --compare`.

Run (read-only, a throwaway container on the app network; the scans volume and the research folder mounted read-only):
  docker run --rm --network cheetah-market-app_default --env-file backend/.env -e MONGO_URL=mongodb://mongo:27017 \
    -e MONGO_DB=cheetah -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -v "$PWD/backend:/app:ro" \
    -v "<research folder>:/read:ro" -w /app cheetah-api:latest \
    python scripts/split_coverage_probe.py --artifact /read/split_market_read.json
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from datetime import datetime, timezone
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


def coverage(syms, starts: dict, session, rows: dict) -> dict:
    """{n, covered, blocked, reasons, examples, split_in_window} for `syms`: `starts` = {SYM: first judged bar's day},
    `rows` = `sepa.dual_momentum.read_splits`. Pure."""
    from sepa import split_coverage as SC
    syms = sorted({str(s or "").strip().upper() for s in syms if s})
    reasons: collections.Counter = collections.Counter()
    examples: dict = collections.defaultdict(list)
    covered, splits = 0, {}
    for s in syms:
        if s not in starts:
            reasons["no_closed_bars"] += 1                       # blocked or unknown for that reason already
            continue
        c = SC.cover(rows[s].evidence, starts[s], session)
        held = [[r["execution_date"], r["split_from"], r["split_to"]] for r in c["rows"]
                if starts[s].isoformat() < r["execution_date"] <= session.isoformat()]
        if held:
            splits[s] = held
        if c["status"] == SC.COVERED:
            covered += 1
            continue
        reasons[c["reason"]] += 1
        if len(examples[c["reason"]]) < 3:
            examples[c["reason"]].append([s, c["text"]])
    return {"n": len(syms), "covered": covered, "blocked": len(syms) - covered, "reasons": dict(reasons),
            "examples": dict(examples), "split_in_window_n": len(splits), "split_in_window": splits}


def export_days(day_docs) -> dict:
    """The splits the stored by-day docs list: {days, rows}. Pure."""
    from sepa import split_coverage as SC
    by = SC.day_reads(day_docs)
    return {"days": [d.isoformat() for d in sorted(by)],
            "rows": [[s, d.isoformat(), fr, to] for d in sorted(by) for s in sorted(by[d])
                     for fr, to in by[d][s] or [(None, None)]]}


def first_judged_days(db, syms, now) -> dict:
    """{SYM: the first judged bar's day} from the price cache, closed bars by the engine's own rule."""
    from mcp_rs import lists as L
    from sepa import dual_momentum as DM
    from sepa.antonacci import momentum as M
    from sepa.short_term import cross as X
    out = {}
    for doc in db["price_cache"].find({"symbol": {"$in": sorted(syms)}}, dict(L.DM_PRICE_PROJ_V2, symbol=1)):
        s = str(doc.get("symbol") or "").upper()
        df, cached_at, _bad = L._frame_from_doc(doc, s, L.OHLCV)
        if df is None or cached_at is None:
            continue
        df, _basis = DM._closed_frame({"frame": df, "cached_at": cached_at}, now)
        if df is not None:
            out[s] = X.days_of(df)[max(len(df) - M.bars_needed(), 0)]
    return out


def add_coverage(db, out: dict, names: dict, now, market) -> dict:
    """`coverage` on each universe of `out` (names[key] = its symbols), judged with `market`."""
    from sepa import dual_momentum as DM
    session = DM.last_session(now)
    every = sorted({str(s).strip().upper() for v in names.values() for s in v if s})
    starts, rows = first_judged_days(db, every, now), DM.read_splits(every, db=db, market=market)
    for key, syms in names.items():
        out[key]["coverage"] = coverage(syms, starts, session, rows)
    out["session"] = session.isoformat()
    out["market"] = {"ok": market.ok, "reason": market.reason, "text": market.text, "from": str(market.gte),
                     "through": str(market.through), "sha256": market.sha,
                     "names": len(market.rows), "names_with_two_ratios": sorted(market.conflicts)}
    return out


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


def probe(db, latest: dict, imap: dict, market) -> dict:
    out: dict = {}
    names: dict = {}
    run = db["scan_runs"].find_one({}, {"_id": 1, "generated_at": 1, "date_et": 1}, sort=[("generated_at", -1)])
    if run:
        snaps = [str(d["symbol"]).upper() for d in db["candidate_snapshots"].find({"scan_run_id": run["_id"]},
                                                                                 {"_id": 0, "symbol": 1})
                 if d.get("symbol")]
        names["mcp_dm_universe"] = snaps
        out["mcp_dm_universe"] = dict(classify(db, snaps), run_generated_at=str(run.get("generated_at")),
                                      date_et=run.get("date_et"))
    rows = (latest or {}).get("all_results") or []
    out["page_dm_universe"] = dict(classify(db, [r.get("symbol") for r in rows]),
                                   scan_generated_at=(latest or {}).get("generated_at"))
    names["page_dm_universe"] = [r.get("symbol") for r in rows]
    names["antonacci_stock_universe_pre_industry_gate"] = antonacci_stocks(rows, imap)
    out["antonacci_stock_universe_pre_industry_gate"] = classify(db, names["antonacci_stock_universe_pre_industry_gate"])
    out["si_share_basis_all_records_by_splits_status"] = by_status(db)
    return add_coverage(db, out, names, datetime.now(timezone.utc), market)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Split coverage per universe (read only)")
    ap.add_argument("--artifact", help="the finished market-wide read; default the path in SPLIT_MARKET_READ")
    ap.add_argument("--export-days", action="store_true", help="print the stored by-day splits and nothing else")
    a = ap.parse_args(argv)
    from pymongo import MongoClient

    from sepa import dual_momentum as DM
    from sepa import scanner
    from sepa import split_market_read as MR
    from sepa.antonacci import channel as C
    db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "cheetah")]
    if a.export_days:
        print(json.dumps(export_days(DM._split_docs(db, [])[1])))
        return
    market = MR.load(a.artifact) if a.artifact else MR.on_file()
    print(json.dumps(probe(db, scanner.load_latest() or {}, C.load_industry_map(), market), indent=1, default=str))


if __name__ == "__main__":
    main()
