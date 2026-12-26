"""The same build twice, without and with the market-wide splits read (2026-12-26). READ ONLY, research only.

A = no file (as live: `SPLIT_MARKET_READ` unset). B = the file at `--proof`. Both sides use one clock, one read of the
price cache, one read of the stored split records and one SEPA Short Term build, all held in memory, so the ONLY
difference is the file. No switch is read or set (Dual Momentum v2 is called directly); every other blocker (bill, deal,
market, holdings) stays exactly as it is.

FIRST the file is judged: `sepa.split_market_read.load` (schema, pages, rows, content hash), the two expected hashes when
given, and with `--read-dir` the whole file is rebuilt from its raw pages and compared byte for byte. A refusal ends the
run: nothing is compared.

SPLIT STATE of one name on one side (`split_state`), from the shared judge's own reasons and tags, nothing recomputed:
  blocked   a split cliff, or a split on file that the price jump matches
  unknown   the splits were not read for every judged day (or there are no bars to judge)
  jump      every day read, but the bars still show a one-day jump past SST-STATE `split_flag_up_ratio` /
            `split_flag_down_ratio` that no split on file explains. The engines call it "possible split"
  clear     every day read, no split problem in the bars

FALSE POSITIVES, both ways
  hidden_split   A's price check was silent, and the file lists a split inside the judged days that A's stored rows lack
  still_jumps    B has every day read and the bars still jump. Counted a second time straight from the closes (`jumps`),
                 with the same two named constants

THE MARKET. The house market state lives in the live app's memory, so a separate run reads "unknown". The main answer
keeps that. `by_market` then asks the board and the Top 10 again as if the house read said correction / not in
correction: a what-if, printed apart, so nobody can say the unknown market alone kept the list empty.

Prints counts and hashes. `--out <folder>` also writes `split_proof_compare.json` (names, no split row and no ratio); a
folder inside this app or inside any git tree is refused.

  python scripts/split_proof_compare.py --proof /read/split_market_read.json --read-dir /read \
      --content-sha <its content hash> --file-sha <its file hash> \
      --now 2026-12-26T12:00:00-05:00 --late 2026-12-28T17:00:00-05:00 --out /out
Exit: 0 compared, 1 the file or the folder was refused.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import dataclasses
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT_NAME = "split_proof_compare.json"
S_BLOCKED, S_UNKNOWN, S_JUMP, S_CLEAR = "blocked", "unknown", "jump", "clear"
STATES = (S_BLOCKED, S_UNKNOWN, S_JUMP, S_CLEAR)


class Refused(Exception):
    """The run is not allowed to go on; the text says why."""


# ── the file and the folder ───────────────────────────────────────────────────────────────────────────────────────
def out_folder(path) -> Path:
    """The folder to write in. Refuses this app's own tree and any folder inside a git tree."""
    p, app = Path(path).resolve(), Path(__file__).resolve().parents[1]
    chain = (p,) + tuple(p.parents)
    if app in chain or any((x / ".git").exists() for x in chain):
        raise Refused(f"{path} is inside the repository: use a research folder outside it")
    return p


def check_proof(path, *, content_sha: Optional[str] = None, file_sha: Optional[str] = None, read_dir=None):
    """The `MarketRead` of the file, or `Refused`. Every check is the reader's own; the hashes are compared on top."""
    from sepa import split_market_read as MR
    got = MR.load(path)
    if not got.ok:
        raise Refused(got.text)
    data = Path(path).read_bytes()
    if content_sha and got.sha != content_sha:
        raise Refused("the content hash is not the expected one")
    if file_sha and hashlib.sha256(data).hexdigest() != file_sha:
        raise Refused("the file hash is not the expected one")
    if read_dir:
        try:
            doc = MR.build_from_raw(read_dir)
        except MR.Refused as exc:
            raise Refused(f"the raw pages were refused: {exc}") from None
        if MR.dump(doc) != data:
            raise Refused("the file is not what its raw pages give")
    return got


@contextlib.contextmanager
def proof_env(path):
    """`SPLIT_MARKET_READ` = `path` (None = unset) inside the block only, for this process only."""
    from sepa import split_market_read as MR
    held = os.environ.pop(MR.ENV, None)
    try:
        if path is not None:
            os.environ[MR.ENV] = str(path)
        yield
    finally:
        os.environ.pop(MR.ENV, None)
        if held is not None:
            os.environ[MR.ENV] = held


# ── pure: one name, two sides ─────────────────────────────────────────────────────────────────────────────────────
def split_state(reasons: Iterable[str], tags: Iterable[str], has_bars: bool = True) -> str:
    """One of `STATES` from the shared judge's reasons and tags. No bars = unknown, never clear."""
    from sepa import eligibility as E
    from sepa.short_term import filters as F
    reasons, tags = set(reasons or ()), set(tags or ())
    if E.SPLIT in reasons:
        return S_BLOCKED
    if not has_bars or E.NO_FRAME in reasons or reasons & {E.SPLITS_NOT_READ, E.SESSION_NOT_READ}:
        return S_UNKNOWN
    return S_JUMP if F.SPLIT_TEXT in tags else S_CLEAR


def moves(a: Mapping[str, str], b: Mapping[str, str]) -> dict:
    """{"unknown -> clear": n, ...} over the names of both sides. A name on one side only is an error, never dropped."""
    if set(a) != set(b):
        raise ValueError("the two sides do not hold the same names")
    return dict(sorted(collections.Counter(f"{a[s]} -> {b[s]}" for s in a).items()))


def moved(a: Mapping[str, Any], b: Mapping[str, Any], was, now) -> List[str]:
    return sorted(s for s in a if a[s] == was and b[s] == now)


def newly(a: Iterable[str], b: Iterable[str]) -> List[str]:
    return sorted(set(b) - set(a))


def jumps(closes: List[float], start: int) -> List[int]:
    """Bars after `start` whose close moved past the two named jump constants: this script's own count."""
    from sepa.short_term import rules as R
    up, down = (R.param("SST-STATE", k) for k in ("split_flag_up_ratio", "split_flag_down_ratio"))
    out = []
    for i in range(max(start, 0) + 1, len(closes)):
        a, z = closes[i - 1], closes[i]
        if a > 0 and z > 0 and (z / a > up or z / a < down):
            out.append(i)
    return out


# ── one frozen read of the stores ─────────────────────────────────────────────────────────────────────────────────
class Frozen:
    """The price docs and the stored split records, each read once; both sides are served the same objects. `db` below is
    all `sepa.dual_momentum._split_docs` and `sepa.short_term.build.load_splits` need: `db[coll].find(query, proj)`."""

    def __init__(self, load_fn, split_docs):
        self._load, self._metas = load_fn, {}
        self._recs, self._days = split_docs

    def load(self, symbols) -> Dict[str, dict]:
        syms = [str(s or "").strip().upper() for s in symbols or () if s]
        miss = sorted({s for s in syms if s not in self._metas})
        if miss:
            got = self._load(miss) or {}
            self._metas.update({s: got.get(s) for s in miss})
        return {s: self._metas[s] for s in syms if self._metas.get(s) is not None}

    def frame(self, sym):
        return self.load([sym]).get(str(sym or "").strip().upper())

    def __getitem__(self, coll):
        from sepa.short_term import build as SB
        docs = self._recs if coll == SB.SPLITS_COLL else self._days

        class _Coll:
            def find(self, query=None, *a, **k):
                ids = ((query or {}).get("_id") or {}).get("$in")
                return list(docs) if ids is None else [d for d in docs if d.get("_id") in set(ids)]
        return _Coll()


# ── the surfaces ──────────────────────────────────────────────────────────────────────────────────────────────────
def dm_side(scan, frozen: Frozen, now) -> dict:
    """Dual Momentum v2, called directly: the bill as live (none stored), its switch untouched."""
    from chart_maps import board as CB
    from sepa import dual_momentum as DM
    res = DM.compute(top_n=CB.LIMIT_MAX, scan=scan, frame_fn=frozen.frame, version="v2", bill=None, at=now,
                     splits_fn=lambda syms: DM.read_splits(syms, db=frozen))
    rows = {r["symbol"]: r for r in res["rows"]}
    return {"state": {s: split_state(r["reasons"], r["tags"], r["bars_basis"] is not None) for s, r in rows.items()},
            "status": {s: r["status"] for s, r in rows.items()},
            "sections": {k: [p["symbol"] for p in res[k]] for k in ("picks", "research", "needs_deal_check")},
            "counts": res["counts"], "needs_deal_check_count": res["needs_deal_check_count"],
            "not_covered": res["splits"]["not_covered"], "regime": res["regime"]["state"],
            "regime_reason": res["regime"]["reason"], "session": res["session"]}


def judge_all(syms, rd, session, now) -> dict:
    """The shared judge on every stock of the board's universe, also those whose industry does not pass, with the very
    facts the build hands it. The board itself judges only the stocks of industries that pass."""
    from sepa.antonacci import build as AB
    metas, splits = rd.load(syms), rd.splits(syms)
    return {s: rd.judge(s, AB._closed(metas.get(s)), {"session": session, "splits": splits.get(s, [])}, now)
            for s in syms}


def by_market(readers, now) -> dict:
    """{house state: {side: what the board and the whole Top 10 list say}} for the two states a separate run cannot read.
    `readers(side, state)` = the build's readers of that side."""
    from sepa.short_term import filters as F
    out: Dict[str, dict] = {}
    for state in (F.REGIME_CORRECTION, F.REGIME_OK):
        for side in ("a", "b"):
            with readers(side, state) as rd:
                v = antonacci_side(rd, now)
            out.setdefault(state, {})[side] = {
                "cards": v["cards"], "empty_reason": v["empty_reason"],
                "tags": dict(collections.Counter(v["top_all"].values())),
                "ready": sorted(s for s, t in v["top_all"].items() if t == "Ready")}
    return out


def antonacci_side(rd, now) -> dict:
    """The Antonacci board, its stock eligibility and the Top 10 pool, from the build's own functions."""
    from sepa.antonacci import build as AB
    from sepa.antonacci import top_watch as TW
    got = AB._reads(now, rd)
    if got["error"]:
        raise RuntimeError(got["error"].get("reason") or "the board did not build")
    board = AB.build_reply(now=now, readers=rd)
    elig = {s: x["elig"] for s, x in got["hv"]["view"]["names"].items() if x.get("elig") is not None}
    everyone = judge_all(sorted(got["hv"]["view"]["names"]), rd, got["session"], now)
    proven = AB._split_proof(got, now)
    held, TW.MAX_ROWS = TW.MAX_ROWS, sys.maxsize                  # the whole list, not the first ten only
    try:
        full = AB._top_watch(got, now)
    finally:
        TW.MAX_ROWS = held
    top = board["top_watch"]
    return {"state": {s: split_state(e["reasons"], e["tags"], e["bars_n"] > 0) for s, e in elig.items()},
            "status": {s: e["status"] for s, e in elig.items()},
            "all_state": {s: split_state(e["reasons"], e["tags"], e["bars_n"] > 0) for s, e in everyone.items()},
            "all_status": {s: e["status"] for s, e in everyone.items()},
            "all_reasons": {s: e["reasons"] for s, e in everyone.items()},
            "gates": {r["symbol"]: sorted(k for k, g in r["gates"].items() if g["pass"])
                      for r in board["universe"]["rows"]},
            "cards": [[c["symbol"], c["state"]] for c in board["cards"]], "funnel": board["funnel"],
            "empty_reason": (board["empty_reason"] or {}).get("code"),
            "folds": {k: sorted({r["symbol"] for r in v}) for k, v in board["folds"].items()},
            "pool": {s: proven(s) for s in sorted(got["hv"]["top"]["frames"])}, "pool_n": top["pool_n"],
            "top10": {r["symbol"]: r["tag"] for r in top["rows"]}, "top_dropped": top["dropped"],
            "top_all": {r["symbol"]: r["tag"] for r in full["rows"]}, "top_reason": top["reason"],
            "n_ready_setup": top["n_ready"], "n_almost_setup": top["n_almost"], "market": top["market"]["state"]}


def sst_side(frozen: Frozen, now) -> dict:
    """SEPA Short Term: the entry, and every listed row's caps. Its splits come from `load_splits` (stored rows only)."""
    from sepa.short_term import build as SB
    entry = SB.build(now=now, load_fn=frozen.load, splits_fn=lambda syms: SB.load_splits(syms, db=frozen))
    served = SB.serve(entry, now=now)
    rows = [[sec["section"], k, r.get("symbol"), r.get("rule"), r.get("state"),
             sorted(c["code"] for c in r.get("caps") or [])]
            for sec in served["sections"] for k, v in sorted(sec.items()) if isinstance(v, list)
            for r in v if isinstance(r, dict) and r.get("symbol")]
    return {"entry": entry, "rows": sorted(rows, key=str), "counts": entry["counts"]}


def diff(a: dict, b: dict) -> dict:
    """What moved between the two sides of one surface that carries `state` and `status`."""
    return {"names": len(a["state"]), "split_state": moves(a["state"], b["state"]),
            "status": moves(a["status"], b["status"]),
            "clear_or_jump_to_unknown": sorted(moved(a["state"], b["state"], S_CLEAR, S_UNKNOWN)
                                               + moved(a["state"], b["state"], S_JUMP, S_UNKNOWN)),
            "unknown_to_blocked": moved(a["state"], b["state"], S_UNKNOWN, S_BLOCKED),
            "still_unknown": moved(a["state"], b["state"], S_UNKNOWN, S_UNKNOWN),
            "newly_eligible": newly([s for s, v in a["status"].items() if v == "eligible"],
                                    [s for s, v in b["status"].items() if v == "eligible"])}


def split_facts(names: Iterable[str], frozen: Frozen, rows_a: Mapping, rows_b: Mapping, session, now) -> dict:
    """Per name with closed bars, from the evidence itself: the split days inside its judged days that each side knows,
    and the bars that still jump. `rows_*` = `read_splits` of each side. No ratio leaves this function."""
    from sepa import dual_momentum as DM
    from sepa import split_coverage as SC
    from sepa.antonacci import momentum as M
    from sepa.short_term import cross as X
    out = {}
    for s in sorted(set(names)):
        df, _ = DM._closed_frame(frozen.frame(s), now)
        if df is None:
            continue
        start = max(len(df) - M.bars_needed(), 0)
        first = X.days_of(df)[start]
        days, cov = {}, {}
        for k, rows in (("a", rows_a), ("b", rows_b)):
            c = SC.cover(rows[s].evidence, first, session)
            days[k] = sorted(r["execution_date"] for r in c["rows"]
                             if first.isoformat() < r["execution_date"] <= session.isoformat())
            cov[k] = {"status": c["status"], "reason": c["reason"]}
        out[s] = {"a": cov["a"], "b": cov["b"], "days_a": days["a"], "days_b": days["b"],
                  "jumps": len(jumps(df["close"].tolist(), start))}
    return out


def conflict_facts(market, frozen: Frozen, after, session) -> dict:
    """The two different lists that both read as "the splits do not agree":
      two_ratios  the file itself gives one name two ratios on one day
      not_listed  a stored split, on a day the file proves, that the file does not list
    Each name's answer over the 12 judged months, and over every day the file proves."""
    from sepa import dual_momentum as DM
    from sepa import split_coverage as SC
    recs, docs = DM._split_docs(frozen)
    filed: Dict[str, set] = {}
    for d in recs:
        for day, fr, to in SC._record(d.get("splits"))["rows"]:
            if fr != to:
                filed.setdefault(SC.canon(d["_id"]), set()).add(day)
    for day, got in SC.day_reads(docs).items():
        for s, ratios in got.items():
            if any(fr != to for fr, to in ratios or ()):
                filed.setdefault(s, set()).add(day)
    listed = {s: {d for d, fr, to in rows if fr != to} for s, rows in market.rows.items()}
    absent = {s: sorted(d for d in days if market.gte <= d <= market.through and d not in listed.get(s, ()))
              for s, days in filed.items()}
    whole = market.gte - timedelta(days=1)

    def said(days: Mapping[str, Iterable]) -> dict:
        syms = sorted(s for s, d in days.items() if d)
        rows = DM.read_splits(syms, db=frozen, market=market)
        out = {}
        for s in syms:
            year, full = SC.cover(rows[s].evidence, after, session), SC.cover(rows[s].evidence, whole, market.through)
            out[s] = {"judged_year": [year["status"], year["reason"]], "whole_file": [full["status"], full["reason"]],
                      "days": len(list(days[s])), "days_in_judged_year": sum(after < d <= session for d in days[s])}
        return out
    return {"two_ratios": said(market.conflicts), "not_listed": said(absent)}


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────────
def run(proof: str, market, now: datetime, late: Optional[datetime]) -> dict:
    from mcp_rs import lists as L
    from sepa import dual_momentum as DM
    from sepa import prices, scanner
    from sepa.antonacci import build as AB
    from sepa.antonacci import momentum as M
    from sepa.short_term import bars as B
    from sepa.short_term import cross as X
    db = prices._get_mongo().database
    frozen = Frozen(B.load, DM._split_docs(db))
    scan = scanner.load_latest() or {}
    snap = db["scan_runs"].find_one({}, {"_id": 1}, sort=[("generated_at", -1)]) or {}
    mcp_rows = L._dm_scan_rows(list(db["candidate_snapshots"].find({"scan_run_id": snap.get("_id")}, L.DM_SNAP_PROJ)))
    frozen.load(["SPY"] + [r.get("symbol") for r in scan.get("all_results") or []] + [r["symbol"] for r in mcp_rows])
    session = DM.last_session(now)
    base = AB.default_readers()
    regime = base.market()
    sides: Dict[str, dict] = {}
    rows_of, entry = {}, {}

    @contextlib.contextmanager
    def readers(side, state=None):
        market_read = regime if state is None else dict(regime, state=state, read=True, reason=None)
        with proof_env({"a": None, "b": proof}[side]):
            yield dataclasses.replace(                           # the build's own readers; only these are held still
                base, sst=lambda t: {"state": AB.STATE_READY, "entry": entry[side], "reason": None}, scan=lambda: scan,
                load=frozen.load, splits=lambda syms: DM.read_splits(syms, db=frozen), market=lambda: market_read)

    for side in ("a", "b"):
        with readers(side) as rd:
            sst = sst_side(frozen, now)
            entry[side] = sst["entry"]
            ant = antonacci_side(rd, now)
            sides[side] = {"sst": sst, "antonacci": ant, "dm_page": dm_side(scan, frozen, now),
                           "dm_mcp": dm_side({"all_results": mcp_rows}, frozen, now)}
            names = sorted(set(sides["a"]["dm_page"]["state"]) | set(sides["a"]["dm_mcp"]["state"])
                           | set(sides["a"]["antonacci"]["all_state"]) | set(sides["a"]["antonacci"]["pool"]))
            rows_of[side] = DM.read_splits(names, db=frozen)
    a, b = sides["a"], sides["b"]
    facts = split_facts(names, frozen, rows_of["a"], rows_of["b"], session, now)
    hidden = sorted(s for s, f in facts.items() if set(f["days_b"]) - set(f["days_a"]))
    out: Dict[str, Any] = {"now": now.isoformat(), "session": session.isoformat(),
                           "scan_generated_at": scan.get("generated_at"), "universe": len(facts)}
    for k in ("dm_page", "dm_mcp"):
        d = diff(a[k], b[k])
        d.update({f"{x}_{side}": sides[side][k][x] for side in ("a", "b") for x in (
            "counts", "not_covered", "regime", "regime_reason", "needs_deal_check_count", "sections")})
        d["newly_listed"] = {sec: newly(a[k]["sections"][sec], b[k]["sections"][sec]) for sec in a[k]["sections"]}
        d["blocked_by_a_split"] = {x: sorted(s for s, v in sides[x][k]["state"].items() if v == S_BLOCKED)
                                   for x in ("a", "b")}
        d["jump_in_a_section"] = sorted({s for v in b[k]["sections"].values() for s in v if b[k]["state"][s] == S_JUMP})
        out[k] = d
    aa, ab = a["antonacci"], b["antonacci"]
    d = diff(aa, ab)
    d["newly_passed_gates"] = {g: sorted(s for s in ab["gates"] if g in ab["gates"][s] and g not in aa["gates"][s])
                               for g in sorted({g for v in ab["gates"].values() for g in v})}
    d.update({f"{x}_{side}": sides[side]["antonacci"][x] for side in ("a", "b")
              for x in ("cards", "funnel", "empty_reason", "folds")})
    out["antonacci_stocks"] = d
    d = diff(*({"state": v["all_state"], "status": v["all_status"]} for v in (aa, ab)))
    d["b_reasons"] = dict(collections.Counter(x for v in ab["all_reasons"].values() for x in v))
    d["eligible_b_with_a_jump"] = sorted(s for s, v in ab["all_status"].items()
                                         if v == "eligible" and ab["all_state"][s] == S_JUMP)
    out["antonacci_every_stock_judged"] = d
    out["top10"] = {"pool_n": ab["pool_n"], "pool_judged": len(ab["pool"]), "market": ab["market"],
                    "proven_a": sum(aa["pool"].values()), "proven_b": sum(ab["pool"].values()),
                    "not_proven_b": sorted(s for s, v in ab["pool"].items() if not v), "reason_b": ab["top_reason"],
                    "tags_a": aa["top10"], "tags_b": ab["top10"], "all_tags_a": aa["top_all"],
                    "all_tags_b": ab["top_all"], "dropped_a": aa["top_dropped"], "dropped_b": ab["top_dropped"],
                    "setups_ready": {"a": aa["n_ready_setup"], "b": ab["n_ready_setup"]},
                    "setups_almost": {"a": aa["n_almost_setup"], "b": ab["n_almost_setup"]}}
    out["ready"] = {side: {"dm_picks": sorted({s for k in ("dm_page", "dm_mcp") for s in v[k]["sections"]["picks"]}),
                           "antonacci_cards": v["antonacci"]["cards"],
                           "top10_ready": sorted(s for s, t in v["antonacci"]["top_all"].items() if t == "Ready")}
                    for side, v in sides.items()}
    out["by_market"] = by_market(readers, now)
    out["sst"] = {"rows": len(a["sst"]["rows"]), "same_rows": a["sst"]["rows"] == b["sst"]["rows"],
                  "same_counts": a["sst"]["counts"] == b["sst"]["counts"],
                  "listed_names": len({r[2] for r in a["sst"]["rows"]}),
                  "listed_with_a_split_only_the_file_knows": sorted({r[2] for r in a["sst"]["rows"]} & set(hidden)),
                  "of_those_the_bars_still_jump": sorted(s for s in {r[2] for r in a["sst"]["rows"]} & set(hidden)
                                                         if facts[s]["jumps"])}
    seen = {"dm_page": (b["dm_page"]["state"], b["dm_page"]["status"]),
            "dm_mcp": (b["dm_mcp"]["state"], b["dm_mcp"]["status"]), "antonacci": (ab["all_state"], ab["all_status"])}
    jump = {s for st, _ in seen.values() for s, v in st.items() if v == S_JUMP}
    cliff = {s for st, _ in seen.values() for s, v in st.items() if v == S_BLOCKED}
    out["false_positives"] = {
        "coverage": {side: dict(collections.Counter(f[side]["reason"] or f[side]["status"] for f in facts.values()))
                     for side in ("a", "b")},
        "split_in_window": {side: sum(bool(f[f"days_{side}"]) for f in facts.values()) for side in ("a", "b")},
        "hidden_split": hidden, "hidden_split_bars_jump": [s for s in hidden if facts[s]["jumps"]],
        "still_jumps": sorted(jump),
        "still_jumps_own_count": sorted(s for s, f in facts.items() if f["jumps"] and s not in cliff
                                        and f["b"]["status"] == "covered"),
        "still_jumps_not_blocked": {k: sorted(s for s in jump if st.get(s) not in (None, "blocked"))
                                    for k, (_, st) in seen.items()}}
    df, _ = DM._closed_frame(frozen.frame("SPY"), now)
    out["conflicts"] = conflict_facts(market, frozen, X.days_of(df)[max(len(df) - M.bars_needed(), 0)], session)
    out["conflicts_in_the_universe"] = {k: sorted(set(v) & set(facts)) for k, v in out["conflicts"].items()}
    if late is not None:
        with proof_env(proof):
            v = dm_side(scan, frozen, late)
        out["late"] = {"now": late.isoformat(), "session": v["session"], "names": len(v["state"]),
                       "split_state": dict(collections.Counter(v["state"].values())), "not_covered": v["not_covered"],
                       "eligible": sum(x == "eligible" for x in v["status"].values()),
                       "needs_deal_check": v["needs_deal_check_count"], "listed": sum(map(len, v["sections"].values()))}
    return out


def _moment(x: str) -> datetime:
    t = datetime.fromisoformat(x)
    if t.tzinfo is None:
        raise argparse.ArgumentTypeError("a time needs its zone, for example 2026-12-26T12:00:00-05:00")
    return t


BY_NAME = ("tags_a", "tags_b", "all_tags_a", "all_tags_b", "two_ratios", "not_listed")     # {name: its answer}


def summary(x: Any) -> Any:
    """The same report with no name in it: a list as its length, a {name: answer} map as how many gave each answer."""
    if isinstance(x, dict):
        return {k: said(v) if k in BY_NAME and isinstance(v, dict) else summary(v) for k, v in x.items()}
    return len(x) if isinstance(x, (list, tuple)) else x


def said(by_name: Mapping[str, Any]) -> dict:
    return dict(collections.Counter(
        v if isinstance(v, str) else f"judged year {v['judged_year'][0]}, whole file {v['whole_file'][0]}"
        for v in by_name.values()))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare the builds without and with the market-wide splits read")
    ap.add_argument("--proof", required=True)
    ap.add_argument("--read-dir", help="the read's folder: rebuild the file from its raw pages and compare")
    ap.add_argument("--content-sha")
    ap.add_argument("--file-sha")
    ap.add_argument("--now", required=True, type=_moment)
    ap.add_argument("--late", type=_moment, help="a second clock, after the last day the file proves")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        folder = out_folder(a.out) if a.out else None
        market = check_proof(a.proof, content_sha=a.content_sha, file_sha=a.file_sha, read_dir=a.read_dir)
    except Refused as exc:
        print(f"REFUSED: {exc}")
        return 1
    head = {"content_sha256": market.sha, "file_sha256": hashlib.sha256(Path(a.proof).read_bytes()).hexdigest(),
            "from": market.gte.isoformat(), "through": market.through.isoformat(), "names": len(market.rows),
            "rows": sum(map(len, market.rows.values())), "names_with_two_ratios": len(market.conflicts),
            "rebuilt_from_raw_pages": bool(a.read_dir)}
    out = {"proof": head, **run(a.proof, market, a.now, a.late)}
    if folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / OUT_NAME).write_text(json.dumps(out, indent=1, sort_keys=True, default=str))
    print(json.dumps(summary(out), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
