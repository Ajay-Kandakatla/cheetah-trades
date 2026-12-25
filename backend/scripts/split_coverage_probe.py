"""Split-coverage probe (R2, 2026-12-25): for how many names of each universe were the splits READ for every judged day.

READ ONLY. Finds only: no write, no fetch, no cache write. Prints counts as JSON. Moved here from the review round's
session scratch (P2_dm_memo_r2/probe_splits.py) so `docs/mcp_read_only.md` §11 cites a script in the repo.

`coverage` per universe = the shared judge's own answer (`sepa.split_coverage.cover` over the first judged bar's day ..
the last session, closed bars as the MCP reads them): `covered`, `blocked` by reason, and the `gap`: from which day a
market-wide splits read (every ticker, by execution date, to the last session) would have to start to cover the blocked
names, and how many it would leave blocked (a full page, an unreadable or conflicting row, a retired ticker). `days_on_file` =
the stored by-day corporate-action docs (`ssr_rule_201` "corp|<day>") that prove their day. `pages_estimate` = the splits
a day those docs hold, over the range, at the by-day reader's page size: an ESTIMATE from few days, never a count.

What it also counts, per universe, by what `si_share_basis` holds for each name (a good status is NOT coverage):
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
"""
from __future__ import annotations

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
    """{n, covered, blocked, reasons, examples, gap} for `syms`: `starts` = {SYM: first judged bar's day}, `rows` =
    `sepa.dual_momentum.read_splits`. Pure."""
    from sepa import split_coverage as SC
    syms = sorted({str(s or "").strip().upper() for s in syms if s})
    reasons: collections.Counter = collections.Counter()
    examples: dict = collections.defaultdict(list)
    covered, starts_at, left = 0, [], 0
    for s in syms:
        if s not in starts:
            reasons["no_closed_bars"] += 1                       # blocked or unknown for that reason already
            continue
        c = SC.cover(rows[s].evidence, starts[s], session)
        if c["status"] == SC.COVERED:
            covered += 1
            continue
        reasons[c["reason"]] += 1
        if len(examples[c["reason"]]) < 3:
            examples[c["reason"]].append([s, c["text"]])
        wide = {d: {} for d in SC.needed_days(starts[s], session)}   # as if every needed day had been read, none found
        if SC.cover(rows[s].evidence._replace(days={**wide, **rows[s].evidence.days}), starts[s],
                    session)["status"] == SC.COVERED:
            starts_at.append((c["missing"][0][0], c["reason"]))
        else:
            left += 1
    tail = [d for d, why in starts_at if why == SC.NOT_READ_SINCE]
    gap = {"to": session.isoformat(), "names_closed_by_a_market_wide_read": len(starts_at), "names_left_blocked": left,
           "from_for_all_of_them": min((d for d, _ in starts_at), default=None),
           "from_for_the_not_read_since_names_only": min(tail, default=None), "not_read_since_names": len(tail)}
    return {"n": len(syms), "covered": covered, "blocked": len(syms) - covered, "reasons": dict(reasons),
            "examples": dict(examples), "gap": gap}


def days_on_file(day_docs) -> dict:
    """The stored by-day docs that prove their day, and the splits a day they hold. Pure."""
    from sepa import split_coverage as SC
    good = SC.day_reads(day_docs)
    n = [int(d["n_split"]) for d in day_docs if str(d.get("_id"))[len(SC.DAY_ID):] in {x.isoformat() for x in good}]
    return {"stored": len(day_docs), "proving": [d.isoformat() for d in sorted(good)], "splits": sum(n),
            "splits_a_day": round(sum(n) / len(n), 1) if n else None}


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


def add_coverage(db, out: dict, names: dict, now) -> dict:
    """`coverage` on each universe of `out` (names[key] = its symbols), and the market-wide read that would close it."""
    from sepa import dual_momentum as DM
    from sepa import split_coverage as SC
    from short_interest import ssr_corp as CORP
    session = DM.last_session(now)
    every = sorted({str(s).strip().upper() for v in names.values() for s in v if s})
    starts, rows = first_judged_days(db, every, now), DM.read_splits(every, db=db)
    _, day_docs = DM._split_docs(db, [])
    days = days_on_file(day_docs)
    for key, syms in names.items():
        c = out[key]["coverage"] = coverage(syms, starts, session, rows)
        for k in ("from_for_all_of_them", "from_for_the_not_read_since_names_only"):
            if c["gap"][k] and days["splits_a_day"] is not None:
                a = SC._day(c["gap"][k])
                n = len([d for d in SC.needed_days(a, session)]) + 1
                c["gap"][k + "_market_days"] = n
                c["gap"][k + "_pages_estimate"] = -(-round(n * days["splits_a_day"]) // CORP.CA_PAGE_LIMIT)
    out["session"], out["days_on_file"] = session.isoformat(), days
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


def probe(db, latest: dict, imap: dict) -> dict:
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
    return add_coverage(db, out, names, datetime.now(timezone.utc))


def main() -> None:
    from pymongo import MongoClient

    from sepa import scanner
    from sepa.antonacci import channel as C
    db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "cheetah")]
    print(json.dumps(probe(db, scanner.load_latest() or {}, C.load_industry_map()), indent=1, default=str))


if __name__ == "__main__":
    main()
