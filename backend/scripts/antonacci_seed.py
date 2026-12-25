"""Build the Antonacci channel seed file from the frozen daily panels (spec antonacci 2026-12-24 §1.4, §6.0; WP-D).

READ-ONLY on the panels. No fetch, no Mongo, no cron. The DEFAULT IS A DRY RUN: it prints what it would seed and the
§6.0 review list, and writes nothing. Writing needs BOTH `--write --out PATH` and `--data-check FILE`, the hashed
§6.0 list from the history study (WP-H), and refuses while any one-day move past the review trigger is neither
explained nor excluded by that list.

    python scripts/antonacci_seed.py --panel <newer panel root> --panel <older panel root> --as-of 2026-12-15
    python scripts/antonacci_seed.py ... --data-check <h_6_0.json> --write --out sepa/antonacci/data/etf_seed_2026_12_15.json

A panel root holds `panel/{c,o}.npy` (float32, symbols x sessions, prices AS PRINTED), `panel/sessions.json`,
`panel/symbols.json` and `massive/splits.json.gz` (Massive split rows). Splits on file up to `--as-of` are applied
(back-adjusted: bars before an execution date x split_from / split_to); a later split is handled when the seed is
loaded (`channel.reconcile_seed`).

The data-check file is WP-H's hand-read review, as written (`jumps_reviewed.json`, WP-H owns its content). Any key
not listed here REFUSES the file (exit 2): a key this script does not read is never ignored in silence.
    {"reviewed_at": "...", "reviewer": "...", "source_sha_note": "...", "rule": "...",       # text, kept as is
     "rows": [{"symbol", "date", "ratio", "cls", "why"}],     # every one-day move past the trigger (spec §6.0.2);
                                                             # cls market_day = a real market day, kept
     "inferred_splits": [{"symbol", "date", "factor", "evidence"}],   # split_not_on_file, a split inferred
     "left_out": [{"symbol", "from", "why"}],                # the ETF is left out from that date (§6.0.3)
     "series_start": [{"symbol", "start", "why"}],           # ticker reuse: bars before `start` are another security
     "chain": [["MTK", "XNTK"]]}                             # optional: old ticker -> new ticker, joined (§6.0.4)

`--split-variant strict|inferred` (HIS CALL B3, no default) is REQUIRED whenever the file holds a
`split_not_on_file` row or an inferred split: strict = the ETF is left out from that row's date (spec §6.0 item 3);
inferred = bars before the date are divided by `factor`. An inferred split on a date with a split on file refuses.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from sepa.antonacci import channel as C          # noqa: E402

REVIEW_TRIGGER = 0.18       # spec §6.0.2: a review trigger (OURS), never a filter

CHECK_TEXT_KEYS = ("reviewed_at", "reviewer", "source_sha_note", "rule")
CHECK_LIST_KEYS = {"rows": ({"symbol", "date", "cls"}, {"ratio", "why"}),
                   "inferred_splits": ({"symbol", "date", "factor"}, {"evidence"}),
                   "left_out": ({"symbol", "from"}, {"why"}),
                   "series_start": ({"symbol", "start"}, {"why"})}
CHECK_KEYS = frozenset(CHECK_TEXT_KEYS) | frozenset(CHECK_LIST_KEYS) | {"chain"}
ROW_CLASSES = ("split", "split_not_on_file", "market_day", "ticker_reuse", "unexplained")   # WP-H's rule text
EXPLAINS = "market_day"
STRICT, INFERRED = "strict", "inferred"


class DataCheckError(ValueError):
    pass


def _iso(v, what) -> date:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise DataCheckError(f"{what}: not a date: {v!r}")


def parse_data_check(doc) -> dict:
    """WP-H's review file -> {explained, left_out, series_start, inferred, split_rows, chain}.
    Raises DataCheckError on an unknown key (top level or in a row), a missing field, an unknown class, a bad date
    or a bad factor."""
    if not isinstance(doc, dict):
        raise DataCheckError("data check must be a JSON object")
    unknown = sorted(set(doc) - CHECK_KEYS)
    if unknown:
        raise DataCheckError(f"data check has unknown keys {unknown}")
    for k, (need, extra) in CHECK_LIST_KEYS.items():
        rows = doc.get(k) or []
        if not isinstance(rows, list):
            raise DataCheckError(f"{k} must be a list")
        for r in rows:
            if not isinstance(r, dict):
                raise DataCheckError(f"{k}: a row is not an object")
            miss = sorted(need - set(r))
            bad = sorted(set(r) - need - extra)
            if miss or bad:
                raise DataCheckError(f"{k} row {r.get('symbol')!r}: missing {miss} unknown {bad}")
    explained, left_out, start, inferred, snof = {}, {}, {}, {}, {}
    for r in doc.get("rows") or []:
        sym, d = str(r["symbol"]).upper(), _iso(r["date"], "rows")
        if r["cls"] not in ROW_CLASSES:
            raise DataCheckError(f"rows {sym} {d}: unknown class {r['cls']!r}")
        if r["cls"] == EXPLAINS:
            explained.setdefault(sym, set()).add(d.isoformat())
        elif r["cls"] == "split_not_on_file":
            snof.setdefault(sym, []).append(d)
    for r in doc.get("left_out") or []:
        sym, d = str(r["symbol"]).upper(), _iso(r["from"], "left_out")
        left_out[sym] = min(d, left_out.get(sym, d))
    for r in doc.get("series_start") or []:
        sym, d = str(r["symbol"]).upper(), _iso(r["start"], "series_start")
        start[sym] = max(d, start.get(sym, d))
    for r in doc.get("inferred_splits") or []:
        sym, d = str(r["symbol"]).upper(), _iso(r["date"], "inferred_splits")
        try:
            f = float(r["factor"])
        except (TypeError, ValueError):
            raise DataCheckError(f"inferred_splits {sym} {d}: factor is not a number")
        if not (math.isfinite(f) and f > 0 and f != 1.0):
            raise DataCheckError(f"inferred_splits {sym} {d}: factor must be a positive number other than 1")
        inferred.setdefault(sym, []).append({"execution_date": d.isoformat(), "split_from": 1.0, "split_to": f,
                                             "inferred": True})
    chain = {}
    for pair in doc.get("chain") or []:
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
            raise DataCheckError("chain entries are [old, new] pairs")
        chain[str(pair[0]).upper()] = str(pair[1]).upper()
    return {"explained": explained, "left_out": left_out, "series_start": start, "inferred": inferred,
            "split_rows": snof, "chain": chain}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_panel(root: Path):
    import numpy as np
    p = root / "panel"
    return {"c": np.load(p / "c.npy", mmap_mode="r"), "o": np.load(p / "o.npy", mmap_mode="r"),
            "sessions": [date.fromisoformat(s) for s in json.loads((p / "sessions.json").read_text())],
            "symbols": json.loads((p / "symbols.json").read_text()), "root": root}


def _splits(roots) -> dict:
    out = {}
    for r in roots:
        f = r / "massive" / "splits.json.gz"
        if not f.exists():
            continue
        doc = json.load(gzip.open(f))
        for sym, rows in (doc.get("splits") or {}).items():
            have = out.setdefault(sym.upper(), [])
            for row in rows or []:
                key = (row.get("execution_date"), row.get("split_from"), row.get("split_to"))
                if key not in [(x.get("execution_date"), x.get("split_from"), x.get("split_to")) for x in have]:
                    have.append(row)
    return out


def series(panels, sym: str, chain: dict):
    """(days, opens, closes) for one ETF over every panel, oldest first, a chained predecessor first."""
    import math
    names = [k for k, v in chain.items() if v == sym] + [sym]
    rows = {}
    for p in panels:
        idx = {s: i for i, s in enumerate(p["symbols"])}
        for name in names:
            i = idx.get(name)
            if i is None:
                continue
            c, o = p["c"][i], p["o"][i]
            for j, d in enumerate(p["sessions"]):
                cv, ov = float(c[j]), float(o[j])
                if math.isfinite(cv) and d not in rows:
                    rows[d] = (ov if math.isfinite(ov) else None, cv)
    days = sorted(rows)
    return days, [rows[d][0] for d in days], [rows[d][1] for d in days]


def adjust(days, opens, closes, splits, as_of: date):
    m = [1.0] * len(days)
    for s in splits or []:
        try:
            ex = date.fromisoformat(str(s["execution_date"])[:10])
            f, t = float(s["split_from"]), float(s["split_to"])
        except (KeyError, TypeError, ValueError):
            continue
        if f <= 0 or t <= 0 or ex > as_of:
            continue
        for i, d in enumerate(days):
            if d < ex:
                m[i] *= f / t
    return ([None if o is None else o * k for o, k in zip(opens, m)], [c * k for c, k in zip(closes, m)])


def review_list(days, closes, explained, excluded_from):
    out = []
    for i in range(1, len(days)):
        if excluded_from and days[i] >= excluded_from:
            break
        if closes[i - 1] > 0:
            mv = closes[i] / closes[i - 1] - 1.0
            if abs(mv) > REVIEW_TRIGGER and days[i].isoformat() not in explained:
                out.append((days[i].isoformat(), round(mv, 4)))
    return out


def main(argv=None) -> int:
    import pandas as pd
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", action="append", required=True)
    ap.add_argument("--as-of", required=True)
    ap.add_argument("--etfs", default="")
    ap.add_argument("--data-check")
    ap.add_argument("--out")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--split-variant", choices=(STRICT, INFERRED))
    a = ap.parse_args(argv)
    as_of = date.fromisoformat(a.as_of)
    roots = [Path(p) for p in a.panel]
    if a.write and not (a.out and a.data_check):
        print("REFUSED: --write needs --out and --data-check (the hashed spec §6.0 list)")
        return 2
    try:
        chk = parse_data_check(json.loads(Path(a.data_check).read_text()) if a.data_check else {})
    except (DataCheckError, ValueError) as e:
        print(f"REFUSED: data check: {e}")
        return 2
    if (chk["inferred"] or chk["split_rows"]) and not a.split_variant:
        print("REFUSED: the data check holds split_not_on_file rows / inferred splits: pass --split-variant "
              "strict|inferred (HIS CALL B3)")
        return 2
    chain = chk["chain"]
    excl = dict(chk["left_out"])
    if a.split_variant == STRICT:
        for sym, ds in chk["split_rows"].items():                # strict: left out from that date (§6.0 item 3)
            excl[sym] = min([excl[sym]] + ds) if sym in excl else min(ds)
    expl = chk["explained"]
    starts = chk["series_start"]
    if a.etfs:
        etfs = [s.strip().upper() for s in a.etfs.split(",") if s.strip()]
    else:
        imap = C.load_industry_map()
        etfs = sorted(set(C.PAPER_ETFS) | {r[f] for r in imap.values() for f in ("etf", "alternative") if r[f]})
    panels = [_load_panel(r) for r in roots]
    splits = _splits(roots)
    hashes = {}
    for r in roots:
        for f in ("panel/c.npy", "panel/o.npy", "panel/sessions.json", "panel/symbols.json", "massive/splits.json.gz"):
            if (r / f).exists():
                hashes[f"{r.name}/{f}"] = _sha256(r / f)
    if a.data_check:
        hashes["data_check"] = _sha256(Path(a.data_check))
    sessions = sorted({d for p in panels for d in p["sessions"] if d <= as_of})
    seeds, problems = {}, {}
    names_of = {sym: [k for k, v in chain.items() if v == sym] + [sym] for sym in etfs}
    for sym in etfs:
        for name in names_of[sym]:
            on_file = {str(x.get("execution_date"))[:10] for x in splits.get(name) or []}
            clash = [x["execution_date"] for x in chk["inferred"].get(name) or [] if x["execution_date"] in on_file]
            if clash and a.split_variant == INFERRED:
                print(f"REFUSED: {name}: an inferred split on {clash} has a split on file that day")
                return 2
    for sym in etfs:
        days, opens, closes = series(panels, sym, chain)
        keep = [i for i, d in enumerate(days) if d <= as_of and (sym not in excl or d < excl[sym])
                and (sym not in starts or d >= starts[sym])]
        days = [days[i] for i in keep]
        opens = [opens[i] for i in keep]
        closes = [closes[i] for i in keep]
        if len(days) <= C.WARMUP_BARS:
            print(f"{sym:6s} no_history ({len(days)} bars)")
            continue
        sp = [x for name in names_of[sym] for x in splits.get(name) or []]
        inf = [x for name in names_of[sym] for x in chk["inferred"].get(name) or []] \
            if a.split_variant == INFERRED else []
        opens, closes = adjust(days, opens, closes, sp + inf, as_of)
        rv = review_list(days, closes, expl.get(sym, set()), excl.get(sym))
        if rv:
            problems[sym] = rv
        frame = pd.DataFrame({"open": opens, "close": closes}, index=pd.to_datetime(days))
        res = C.run(frame, sessions=sessions)
        row = C.seed_from_run(sym, res, basis=C.BASIS_PRICE, source_hashes=hashes)
        row["gappy_events"] = sum(1 for e in res["events"] if e["gappy"])
        row["last_bar"] = days[-1].isoformat()
        row["stale_at_as_of"] = days[-1] < as_of
        row["series_start"] = starts[sym].isoformat() if sym in starts else None
        row["left_out_from"] = excl[sym].isoformat() if sym in excl else None
        row["inferred_splits_applied"] = [x["execution_date"] for x in inf]
        seeds[sym] = row
        print(f"{sym:6s} {row['state']:8s} entry={row['entry_date']} stop={row['stop']} bars={len(days)} "
              f"last={row['last_bar']} gappy_events={row['gappy_events']} review={rv[:3]}")
    if problems:
        print(f"\nREVIEW LIST (one-day moves past {REVIEW_TRIGGER:.0%}, not explained): "
              + json.dumps(problems))
    if not a.write:
        print("\nDRY RUN: nothing written.")
        return 0
    if problems:
        print("REFUSED: unexplained moves remain; add them to the data-check file or exclude the ETF from that date")
        return 3
    doc = {"rules_version": C.rules_version(C.BASIS_PRICE), "basis": C.BASIS_PRICE, "as_of": as_of.isoformat(),
           "built_by": "backend/scripts/antonacci_seed.py", "data_check_sha256": hashes.get("data_check"),
           "split_variant": a.split_variant, "etfs": seeds}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, indent=1, sort_keys=True))
    print(f"wrote {len(seeds)} seeds to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
