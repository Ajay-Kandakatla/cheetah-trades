#!/usr/bin/env python3
"""📐 SEPA Short Term — acceptance of the named cases (spec sepa_short_term v2.1 §5.1, §7 WP-6, 2026-12-24).

Prints PASS or FAIL per named case of the spec's §5.1 table, each with its sub-checks and what was observed, then a
cross-check that the MCP's `get_ticker_context(section="short_term")` gives the same rows as the page's engine.

READ-ONLY. Nothing is written, fetched, pushed, traded or scheduled.

  --source live      (default) ONE read-only probe in the api container (`docker exec … python -`): a projected
                     `find` on price_cache for the named names, the latest `scan_runs` doc and its
                     `candidate_snapshots` rows for them. No write, no index, no fetch; the connection string is used
                     inside the container and never printed. Everything else runs HERE, on this tree's code (the
                     container runs origin/main, which does not have `sepa.short_term`).
  --source fixtures  the frozen bars of 2026-12-24 (`backend/tests/fixtures/sst_2026_12_24/`).

Every case is judged AS OF `--as-of` (default 2026-12-24: the day the table was written; later bars are cut first, so
no answer can see them), with the market in correction (the live label on 2026-12-24 per the inventory; this script
never calls `is_bull_regime`, which can fetch) and again not in correction where a case needs it. The names choose no
number (spec §5.1): a FAIL is reported, never tuned away.

Exit 0 = every case passed, 1 = at least one FAIL, 2 = the data could not be read.
Python 3.9.
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

CONTAINER = "cheetah-market-app-api-1"
AS_OF = date(2026, 12, 24)
TABLE_NAMES = ("BRZE", "BMBL", "SGRY", "BRBR", "VRDN", "REPL", "SMMT", "ULCC", "GEO", "CALY", "MPC", "GO", "GILD",
               "CXW", "ICUI", "CBOE", "SXT", "YUM", "WTRG", "CUZ", "COMP", "PTEN", "EXEL", "ONDS")
ETF_LIST = ("SPY", "QQQ", "IWM")          # the scan's benchmarks; the names above are none of them
BRZE_TRIP_AS_OF = date(2026, 11, 3)       # spec §5.1: "As of 2026-11-03 with the deals file empty"
BMBL_TRIP_AS_OF = date(2026, 10, 27)      # spec §5.1: "As of 2026-10-27 with the deals file empty"
BRBR_FLAT = 3                             # spec §5.1 "BRBR + 3"

# The probe run INSIDE the api container. Reads only: find / find_one with projections. Prints one JSON line.
PROBE = r'''
import json, os, sys
from pymongo import MongoClient
names = json.loads(sys.argv[1]) if len(sys.argv) > 1 else NAMES_JSON
c = MongoClient(os.getenv("MONGO_URL", "mongodb://mongo:27017"), serverSelectionTimeoutMS=3000, retryWrites=False)
db = c[os.getenv("MONGO_DB", "cheetah")]
out = {"prices": {}, "run": None, "snaps": {}}
for d in db.price_cache.find({"symbol": {"$in": names}}, {"_id": 0, "symbol": 1, "cached_at": 1, "bars": 1}):
    bars = []
    for b in d.get("bars") or []:
        t = b.get("date")
        bars.append([t.isoformat() if hasattr(t, "isoformat") else t, b.get("open"), b.get("high"), b.get("low"),
                     b.get("close"), b.get("volume")])
    out["prices"][str(d.get("symbol")).upper()] = {"cached_at": d.get("cached_at"), "bars": bars}
run = db.scan_runs.find_one({}, {"generated_at": 1, "date_et": 1}, sort=[("generated_at", -1)])
if run:
    out["run"] = {"_id": str(run["_id"]), "generated_at": run.get("generated_at"), "date_et": run.get("date_et")}
    for s in db.candidate_snapshots.find({"scan_run_id": run["_id"], "symbol": {"$in": names}},
                                         {"_id": 0, "symbol": 1, "rs_rank": 1, "trend": 1, "stage": 1,
                                          "last_close": 1}):
        out["snaps"][str(s.get("symbol")).upper()] = s
print(json.dumps(out, default=str))
'''
WRITE_WORDS = ("insert", "update", "delete", "replace", "create_index", "drop", "bulk_write", "find_one_and",
               "save(", "rename", "requests", "urlopen", "yfinance", "load_prices")


# ════════════════════════════════════════════ data ════════════════════════════════════════════════════════════
class Data:
    """{sym: price_cache doc as the app stores it}, the latest run stamp, {sym: candidate_snapshots row}."""

    def __init__(self, docs: Dict[str, dict], run: Optional[dict], snaps: Dict[str, dict], source: str):
        self.docs, self.run, self.snaps, self.source = docs, run, snaps, source

    def meta(self, sym: str) -> Optional[dict]:
        from sepa.short_term import bars as B
        d = self.docs.get(sym)
        return B.frame_from_doc(d) if d else None

    def scan(self) -> dict:
        """The scan `build` reads: the latest run's stamp and the snapshot rows (the MCP's own source)."""
        rows = []
        for s, r in self.snaps.items():
            rows.append({"symbol": s, "rs_rank": r.get("rs_rank"), "trend": r.get("trend") or {},
                         "stage": r.get("stage"), "last_close": r.get("last_close")})
        fails = [{"symbol": s, "error": "not in the latest scan"} for s in self.docs if s not in self.snaps]
        return {"generated_at": (self.run or {}).get("generated_at"), "all_results": rows, "permanent_failures": fails}


def _doc_from_rows(sym: str, raw: dict) -> dict:
    bars = [{"date": datetime.fromisoformat(b[0]), "open": b[1], "high": b[2], "low": b[3], "close": b[4],
             "volume": b[5]} for b in raw.get("bars") or []]
    return {"symbol": sym, "cached_at": raw.get("cached_at"), "bars": bars}


def probe_text(names) -> str:
    return PROBE.replace("NAMES_JSON", json.dumps(list(names)))


def read_live(names, container: str = CONTAINER, runner: Optional[Callable] = None) -> Data:
    """ONE `docker exec -i` with the read-only probe on stdin. `runner(cmd, text)` → stdout (tests inject it)."""
    cmd = ["docker", "exec", "-i", "-w", "/app", container, "python", "-"]
    text = probe_text(names)
    if runner is None:
        res = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=60)
        if res.returncode != 0:
            raise RuntimeError(f"the probe failed (exit {res.returncode})")
        out = res.stdout
    else:
        out = runner(cmd, text)
    line = [ln for ln in out.splitlines() if ln.strip().startswith("{")][-1]
    raw = json.loads(line)
    docs = {s: _doc_from_rows(s, v) for s, v in (raw.get("prices") or {}).items()}
    return Data(docs, raw.get("run"), dict(raw.get("snaps") or {}), "live")


def read_fixtures(names) -> Data:
    sys.path.insert(0, str(BACKEND / "tests"))
    import _sst_fixtures as FX
    docs, snaps = {}, {}
    rows = FX.scan_rows()
    for s in names:
        if (FX.FIXTURE_DIR / f"{s}.json").exists():
            docs[s] = FX.doc(s)
        r = rows.get(s)
        if r is not None:
            snaps[s] = {"rs_rank": r.get("rs"), "stage": r.get("stage"), "last_close": None,
                        "trend": {"passed": r.get("passed"), "pass_all": r.get("passed") == 8, "checks": {}}}
    return Data(docs, {"_id": "fixture", "generated_at": 1798146082, "date_et": "2026-12-24"}, snaps, "fixtures")


# ════════════════════════════════════════════ the engine, read only ═══════════════════════════════════════════
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}


class Run:
    """One build as of `as_of` and its serves: all switches off (every row shown) and the defaults (the page)."""

    def __init__(self, data: Data, as_of: date):
        from sepa.short_term import build as BLD
        from sepa.short_term import deals as DL
        from sepa.short_term import filters as F
        self.data, self.as_of = data, as_of
        self.deals = DL.load()
        scan = data.scan()
        metas = {s: data.meta(s) for s in data.docs}
        self.entry = BLD.build(scan_fn=lambda: scan, load_fn=lambda syms: {s: metas[s] for s in syms
                                                                            if metas.get(s) is not None},
                               as_of=as_of, session=as_of, deals_doc=self.deals, etf_list=ETF_LIST,
                               gather_fn=lambda syms: copy.deepcopy(NO_STORE))
        off = {k: False for k in F.SWITCHES}
        self.shown = {reg: BLD.serve(self.entry, switches=off, regime=reg, deals_doc=self.deals)
                      for reg in (F.REGIME_CORRECTION, F.REGIME_OK)}
        self.page = BLD.serve(self.entry, switches=None, regime=F.REGIME_CORRECTION, deals_doc=self.deals)

    def rows(self, sym: str, rule: Optional[str] = None, regime: str = "correction") -> List[dict]:
        from sepa.short_term import filters as F
        out = []
        for sec in self.shown[regime]["sections"]:
            for st in F.LISTED:
                out += [r for r in sec[st] if r["symbol"] == sym and (rule is None or r["rule"] == rule)]
        return out

    def on_page(self, sym: str) -> List[Tuple[str, str]]:
        from sepa.short_term import filters as F
        return [(r["rule"], st) for sec in self.page["sections"] for st in F.LISTED for r in sec[st]
                if r["symbol"] == sym]

    def closed(self, sym: str, as_of: Optional[date] = None) -> dict:
        from sepa.short_term import bars as B
        return B.closed(self.data.meta(sym), as_of=as_of or self.as_of)

    def ctx(self, sym: str) -> dict:
        snap = self.data.snaps.get(sym) or {}
        return {"symbol": sym, "rs": snap.get("rs_rank")}


# ════════════════════════════════════════════ the cases ═══════════════════════════════════════════════════════
class Case:
    def __init__(self, name: str, expected: str):
        self.name, self.expected, self.checks = name, expected, []

    def check(self, ok, what: str, seen=None) -> bool:
        self.checks.append((bool(ok), what, seen))
        return bool(ok)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(ok for ok, _w, _s in self.checks)


def _one(rows: List[dict]) -> Optional[dict]:
    return rows[0] if rows else None


def _texts(rows: List[dict]) -> str:
    return " | ".join("; ".join(list(r.get("reasons") or []) + list(r.get("tags") or [])) for r in rows)


def _states(rows: List[dict]) -> List[str]:
    return [f"{r['rule']}={r['state']}" for r in rows]


def _sections_1_3(rows: List[dict]) -> List[dict]:
    from sepa.short_term import build as BLD
    return [r for r in rows if BLD.section_of(r["rule"]) in ("1", "2", "3")]


def c_brze(run: Run) -> Case:
    from sepa.short_term import deals as DL
    from sepa.short_term import power_play_book as PP
    c = Case("BRZE", "hidden by F1; F1 off: Watch 'cash deal pending', never Buy-ready; pattern complete; "
                     "tripwire (b) fires as of 2026-11-03 with the deals file empty")
    rows = run.rows("BRZE")
    c.check(rows and not run.on_page("BRZE"), "hidden by the default switches", run.on_page("BRZE"))
    s13 = _sections_1_3(rows)
    c.check(s13 and all(r["state"] == "watch" and "cash deal pending" in (r.get("reasons") or []) for r in s13),
            "F1 off: every section 1–3 row Watch, 'cash deal pending'", _states(s13))
    c.check(not any(r["state"] in ("ready", "buy_ready") for r in rows), "never Ready / Buy-ready", _states(rows))
    pp = PP.read(run.closed("BRZE"), run.ctx("BRZE"))
    c.check(pp["state"] == "ready", "the power play itself is complete (the filing blocks it)", pp["state"])
    tw = DL.tripwire(run.closed("BRZE", BRZE_TRIP_AS_OF)["closed"])
    c.check(tw["fired"] and "b" in str(tw["reason"]), "tripwire (b) as of 2026-11-03", tw["reason"])
    return c


def c_bmbl(run: Run) -> Case:
    from sepa.short_term import deals as DL
    from sepa.short_term import power_play_book as PP
    c = Case("BMBL", "hidden by F1; flag_too_long; tripwire (b) fires as of 2026-10-27 with the deals file empty")
    c.check(run.rows("BMBL") and not run.on_page("BMBL"), "hidden by the default switches", run.on_page("BMBL"))
    pp = PP.read(run.closed("BMBL"), run.ctx("BMBL"))
    c.check(pp["state"] == "none" and pp.get("sub") == "flag_too_long", "power play: flag_too_long",
            (pp["state"], pp.get("sub")))
    tw = DL.tripwire(run.closed("BMBL", BMBL_TRIP_AS_OF)["closed"])
    c.check(tw["fired"] and "b" in str(tw["reason"]), "tripwire (b) as of 2026-10-27", tw["reason"])
    return c


def c_sgry(run: Run) -> Case:
    from sepa.short_term import cross as X
    from sepa.short_term import deals as DL
    from sepa.short_term import power_play_book as PP
    c = Case("SGRY", "hidden by F1 under its own count, contested_or_above_terms, 'trading above terms', never "
                     "'pinned'; not a power play (current flag 1 session)")
    rows = run.rows("SGRY")
    st = DL.status("SGRY", run.as_of, doc=run.deals)
    c.check(st["status"] == DL.CONTESTED, "deal status contested_or_above_terms", st["status"])
    hb = {}
    for sec in run.page["sections"]:
        for k, v in (sec.get("hidden_by") or {}).items():
            hb[k] = hb.get(k, 0) + v
    c.check(rows and not run.on_page("SGRY") and hb.get("F1_contested", 0) > 0,
            "hidden under its own count (F1_contested)", hb.get("F1_contested"))
    c.check(any("trading above terms" in t for r in rows for t in r.get("reasons") or r.get("tags") or []),
            "'trading above terms' printed", _texts(rows)[:160])
    c.check("pinned" not in json.dumps(rows, default=str).lower(), "never called 'pinned'")
    b = X.Bars(run.closed("SGRY")["closed"])
    cur = PP.pattern_at(b, b.n - 1)
    c.check(cur["kind"] == "none" and cur.get("flag_sessions") == 1, "current window: not a power play, flag 1",
            (cur["kind"], cur.get("flag_sessions")))
    pp_rows = run.rows("SGRY", "SST-PP")
    c.check(not pp_rows, "not listed in section 2 Power Play", _states(pp_rows))
    return c


def c_brbr(run: Run) -> Case:
    from sepa.short_term import cross as X
    c = Case("BRBR", "Power Play Forming, 'flag 7 of 10', tag '200-day still falling'")
    r = _one(run.rows("BRBR", "SST-PP"))
    c.check(r and r["state"] == "forming", "Power Play Forming", r and r["state"])
    c.check(r and "flag 7 of 10" in (r.get("reasons") or []), "'flag 7 of 10'", r and r.get("reasons"))
    c.check(r and X.FALLING_200_TAG in (r.get("tags") or []), "tag '200-day still falling'", r and r.get("tags"))
    return c


def c_brbr3(run: Run) -> Case:
    import pandas as pd
    from sepa.short_term import bars as B
    from sepa.short_term import cross as X
    from sepa.short_term import power_play_book as PP
    c = Case("BRBR + 3", "Watch, 'run volume 1.19×' and the falling-200-day tag (three made-up flat sessions)")
    df = run.closed("BRBR")["closed"]
    sys.path.insert(0, str(BACKEND / "tests"))
    import _sst_fixtures as FX
    plus = FX.append_flat(df, BRBR_FLAT)
    last = pd.Timestamp(plus.index[-1]).date()
    meta = {"frame": plus, "cached_at": FX.epoch_et(last, 20)}
    r = PP.read(B.closed(meta), run.ctx("BRBR"))
    c.check(r["state"] == "watch", "Watch", r["state"])
    c.check("run volume 1.19×" in (r.get("reasons") or []), "'run volume 1.19×'", r.get("reasons"))
    c.check(X.FALLING_200_TAG in (r.get("tags") or []), "falling-200-day tag", r.get("tags"))
    return c


def c_vrdn(run: Run) -> Case:
    from sepa.short_term import cross as X
    from sepa.short_term import power_play_book as PP
    c = Case("VRDN", "Power Play Forming; VCP yes; both marks shown")
    b = X.Bars(run.closed("VRDN")["closed"])
    cur = PP.pattern_at(b, b.n - 1)
    c.check(cur["kind"] == "forming" and cur.get("flag_sessions") == 7, "current window Forming, flag 7",
            (cur["kind"], cur.get("flag_sessions")))
    r = _one(run.rows("VRDN", "SST-PP"))
    c.check(r and r["state"] == "forming", "listed Power Play row Forming", r and (r["state"], r.get("reasons")))
    lv = ((r or {}).get("facts") or {}).get("live_vcp") or {}
    c.check(lv.get("has_base") is True, "live VCP mark shown beside it", lv.get("pivot_buy_price"))
    c.check(not any(x["state"] in ("ready", "buy_ready") for x in run.rows("VRDN")), "never Ready / Buy-ready")
    return c


def _pp_watch(name: str, wants: Tuple[str, ...], tags: Tuple[str, ...] = ()) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        c = Case(name, "Power Play Watch: " + ", ".join(wants + tags))
        r = _one(run.rows(name, "SST-PP"))
        c.check(r and r["state"] == "watch", "Power Play Watch", r and r["state"])
        for w in wants:
            c.check(r and w in (r.get("reasons") or []), f"reason '{w}'", r and r.get("reasons"))
        for t in tags:
            c.check(r and any(t in x for x in r.get("tags") or []), f"tag '{t}'", r and r.get("tags"))
        return c
    return f


def c_ulcc(run: Run) -> Case:
    from sepa.short_term import cheat_book as CH
    c = Case("ULCC", "Power Play Forming; not a cheat (base high 9 sessions old)")
    r = _one(run.rows("ULCC", "SST-PP"))
    c.check(r and r["state"] == "forming", "Power Play Forming", r and (r["state"], r.get("reasons")))
    ch = CH.read(run.closed("ULCC"), run.ctx("ULCC"))
    c.check(ch["state"] == "none", "not a cheat", ch.get("reasons"))
    return c


def _not_cheat(name: str, why: str) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        from sepa.short_term import cheat_book as CH
        c = Case(name, f"not a cheat: {why}")
        ch = CH.read(run.closed(name), run.ctx(name))
        c.check(ch["state"] == "none" and any(why in x for x in ch.get("reasons") or []), why, ch.get("reasons"))
        return c
    return f


def c_caly(run: Run) -> Case:
    c = Case("CALY", "Mid cheat Watch 'pause volume not lighter (1.21×)'; monthly contraction; Broken Trend 3b")
    r = _one(run.rows("CALY", "SST-CH-MID"))
    c.check(r and r["state"] == "watch", "Mid cheat Watch", r and r["state"])
    c.check(r and "pause volume not lighter (1.21×)" in (r.get("reasons") or []), "pause volume reason",
            r and r.get("reasons"))
    c.check(run.rows("CALY", "SST-MO"), "listed in the monthly contraction", _states(run.rows("CALY", "SST-MO")))
    bt = _one(run.rows("CALY", "SST-BT"))
    c.check(bt and bt.get("section") == "3b", "Broken Trend 3b", bt and bt.get("section"))
    return c


def _low_cheat(name: str) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        from sepa.short_term import cheat_book as CH
        c = Case(name, "Low cheat Watch, 'no rally off the low yet'")
        r = _one(run.rows(name, "SST-CH-LOW"))
        c.check(r and r["state"] == "watch", "Low cheat Watch", r and r["state"])
        c.check(r and CH.NO_RALLY in (r.get("reasons") or []), "'no rally off the low yet'", r and r.get("reasons"))
        return c
    return f


def _no_contraction(name: str) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        from sepa.short_term import cheat_book as CH
        c = Case(name, "Mid cheat Watch, 'no volatility contraction'")
        mid = _one(run.rows(name, "SST-CH-MID"))
        cheats = [x for x in run.rows(name) if x["rule"].startswith("SST-CH")]
        c.check(mid and mid["state"] == "watch", "Mid cheat Watch", _states(cheats))
        c.check(any(CH.NO_CONTRACTION in (x.get("reasons") or []) for x in cheats), "'no volatility contraction'",
                _texts(cheats)[:160])
        return c
    return f


def _crossed_and_lost(name: str) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        c = Case(name, "Monthly Watch, crossed_and_lost")
        r = _one(run.rows(name, "SST-MO"))
        c.check(r and r["state"] == "watch", "Monthly Watch", r and r["state"])
        c.check(r and (r.get("cross") or {}).get("state") == "crossed_and_lost", "crossed_and_lost",
                r and (r.get("cross") or {}).get("state"))
        return c
    return f


def c_wtrg(run: Run) -> Case:
    c = Case("WTRG", "Monthly Watch, 'broke out 15 sessions ago'")
    r = _one(run.rows("WTRG", "SST-MO"))
    c.check(r and r["state"] == "watch", "Monthly Watch", r and r["state"])
    c.check(r and "broke out 15 sessions ago" in (r.get("reasons") or []), "'broke out 15 sessions ago'",
            r and r.get("reasons"))
    return c


def c_cuz(run: Run) -> Case:
    c = Case("CUZ", "Monthly not_crossed; shown as Watch while the market is in correction; Ready only with lighter "
                    "volume and a stop within 10%")
    r = _one(run.rows("CUZ", "SST-MO"))
    c.check(r and (r.get("cross") or {}).get("state") == "not_crossed", "not_crossed",
            r and (r.get("cross") or {}).get("state"))
    c.check(r and r["state"] == "watch", "Watch in correction", r and r["state"])
    c.check(("SST-MO", "watch") in run.on_page("CUZ"), "shown on the page (default switches)", run.on_page("CUZ"))
    ok = _one(run.rows("CUZ", "SST-MO", regime="not_correction"))
    c.check(ok and r and ok["state"] == r.get("state_uncapped"), "state_uncapped = the not-in-correction state",
            ok and (ok["state"], r and r.get("state_uncapped")))
    if ok and ok["state"] == "ready":
        c.check((ok.get("stop_pct") or 99) <= 10, "Ready only with its stop within 10%", ok.get("stop_pct"))
    return c


def _bt(name: str, section: str, rs: Optional[int] = None, text: Optional[str] = None,
        cheat_why: Optional[str] = None) -> Callable[[Run], Case]:
    def f(run: Run) -> Case:
        from sepa.short_term import cheat_book as CH
        exp = f"Broken Trend {section}, shown" + (f", RS {rs} printed" if rs is not None else "")
        c = Case(name, exp + (f"; not a cheat ({cheat_why})" if cheat_why else ""))
        r = _one(run.rows(name, "SST-BT"))
        c.check(r and str(r.get("section")) == section, f"Broken Trend {section}", r and r.get("section"))
        c.check(r and ("SST-BT", "pool") in run.on_page(name), "shown on the page (RS 70 relaxed here)",
                run.on_page(name))
        if rs is not None:
            c.check(r and r.get("rs") == rs, f"RS {rs} printed", r and r.get("rs"))
        if text:
            c.check(r and text in json.dumps(r, default=str), f"'{text}'")
        if cheat_why:
            ch = CH.read(run.closed(name), run.ctx(name))
            c.check(ch["state"] == "none" and any(cheat_why in x for x in ch.get("reasons") or []),
                    f"not a cheat: {cheat_why}", ch.get("reasons"))
        return c
    return f


def c_exel(run: Run) -> Case:
    from sepa.short_term import cheat_book as CH
    c = Case("EXEL", "Broken Trend: not listed; not a cheat (base only 12.5% deep)")
    c.check(not run.rows("EXEL", "SST-BT"), "not in Broken Trend", _states(run.rows("EXEL", "SST-BT")))
    ch = CH.read(run.closed("EXEL"), run.ctx("EXEL"))
    c.check(ch["state"] == "none" and any("base only 12.5% deep" in x for x in ch.get("reasons") or []),
            "not a cheat: base only 12.5% deep", ch.get("reasons"))
    return c


CASES: Tuple[Tuple[str, Callable[[Run], Case]], ...] = (
    ("BRZE", c_brze), ("BMBL", c_bmbl), ("SGRY", c_sgry), ("BRBR", c_brbr), ("BRBR + 3", c_brbr3),
    ("VRDN", c_vrdn),
    ("REPL", _pp_watch("REPL", ("13.6% under the pivot", "run volume 1.15×", "stop 16.4% away, over 10%"))),
    ("SMMT", _pp_watch("SMMT", ("stop 24.4% away, over 10%",), ("20–25% deep", "in one session"))),
    ("ULCC", c_ulcc), ("GEO", _not_cheat("GEO", "base high 5 sessions old")), ("CALY", c_caly),
    ("MPC", _low_cheat("MPC")), ("GO", _low_cheat("GO")), ("GILD", _low_cheat("GILD")),
    ("CXW", _no_contraction("CXW")), ("ICUI", _no_contraction("ICUI")),
    ("CBOE", _crossed_and_lost("CBOE")), ("SXT", _crossed_and_lost("SXT")), ("YUM", _crossed_and_lost("YUM")),
    ("WTRG", c_wtrg), ("CUZ", c_cuz),
    ("COMP", _bt("COMP", "3b", rs=68, cheat_why="base high 231 sessions old")),
    ("PTEN", _bt("PTEN", "2", cheat_why="no pause")), ("EXEL", c_exel),
    ("ONDS", _bt("ONDS", "1", rs=8, text="Not a SEPA buy")),
)


def run_cases(run: Run) -> List[Case]:
    out = []
    for name, fn in CASES:
        base = name.split(" ")[0]
        if base not in run.data.docs:
            c = Case(name, "")
            c.check(False, "no bars read for this name")
            out.append(c)
            continue
        try:
            out.append(fn(run))
        except Exception as exc:                                        # noqa: BLE001 — a case never sinks the run
            c = Case(name, "")
            c.check(False, f"the check raised {type(exc).__name__}: {exc}")
            out.append(c)
    return out


# ════════════════════════════════════════════ the MCP path ════════════════════════════════════════════════════
def mcp_cross_check(data: Data, now: datetime) -> List[Tuple[str, bool, str]]:
    """The MCP reader over the same docs (house fakes behind the real read-only wrapper) against the page engine on
    the same `now` with the market state unknown: same (rule, state) rows, same rules_sha, zero writes."""
    from sepa.short_term import build as BLD
    from sepa.short_term import filters as F
    from sepa.short_term import rules as R
    sys.path.insert(0, str(BACKEND))
    from tests import _mcp_rs_fakes as MF
    from mcp_rs import tools as T
    db = MF.FakeDb()
    for s, d in data.docs.items():
        doc = dict(d, _id=f"pc:{s}")
        db["price_cache"].docs[doc["_id"]] = doc
    run_id = (data.run or {}).get("_id", "run")
    db["scan_runs"].docs[run_id] = {"_id": run_id, "generated_at": (data.run or {}).get("generated_at"),
                                    "date_et": (data.run or {}).get("date_et")}
    for s, r in data.snaps.items():
        db["candidate_snapshots"].docs[f"c:{s}"] = dict(r, _id=f"c:{s}", symbol=s, scan_run_id=run_id)
    out = []
    with MF.runtime(db=db, clock=lambda: now):
        for s in sorted(data.docs):
            env = T.get_ticker_context(symbol=s, section="short_term")
            got = sorted((r["rule"], r["state"]) for sec in (env.get("data") or {}).get("sections") or []
                         for r in sec["rows"])
            one = {"generated_at": (data.run or {}).get("generated_at"),
                   "all_results": [{"symbol": s, **{k: data.snaps[s].get(k) for k in
                                                    ("rs_rank", "trend", "stage", "last_close")}}]
                   if s in data.snaps else [],
                   "permanent_failures": [] if s in data.snaps else [{"symbol": s, "error": "not in scan"}]}
            m = data.meta(s)
            e = BLD.build(now=now, scan_fn=lambda: one, load_fn=lambda syms: {x: m for x in syms if x == s},
                          gather_fn=lambda syms: copy.deepcopy(NO_STORE))
            sv = BLD.serve(e, switches={k: False for k in F.SWITCHES}, regime=F.REGIME_UNKNOWN, now=now)
            want = sorted((r["rule"], r["state"]) for sec in sv["sections"] for st in F.LISTED for r in sec[st])
            sha = ((env.get("data") or {}).get("rules_sha") == R.sha()) or env["status"] == "no_data"
            ok = got == want and sha and env["status"] in ("ok", "empty")
            out.append((s, ok, f"{env['status']} mcp={got} page={want}" if not ok else env["status"]))
        writes = db.write_calls()
        out.append(("(writes)", not writes, str(writes)))
    return out


# ════════════════════════════════════════════ main ════════════════════════════════════════════════════════════
def report(cases: List[Case], cross: List[Tuple[str, bool, str]], data: Data, as_of: date) -> str:
    lines = [f"SEPA Short Term acceptance — source {data.source}, as of {as_of.isoformat()}, market: correction "
             f"(and not, where a case needs it). Read-only."]
    for c in cases:
        lines.append(f"{'PASS' if c.passed else 'FAIL'}  {c.name:9s} {c.expected}")
        for ok, what, seen in c.checks:
            lines.append(f"      {'ok  ' if ok else 'FAIL'} {what}" + ("" if ok or seen is None else f"  — saw {seen}"))
    n_pass = sum(1 for c in cases if c.passed)
    lines.append(f"cases: {n_pass} PASS, {len(cases) - n_pass} FAIL of {len(cases)}")
    if cross:
        bad = [x for x in cross if not x[1]]
        lines.append(f"MCP get_ticker_context(section=short_term) = the page engine: {len(cross) - len(bad)} ok, "
                     f"{len(bad)} FAIL")
        for s, _ok, why in bad:
            lines.append(f"      FAIL {s}: {why}")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", choices=("live", "fixtures"), default="live")
    ap.add_argument("--container", default=CONTAINER)
    ap.add_argument("--as-of", default=AS_OF.isoformat())
    ap.add_argument("--no-mcp", action="store_true", help="skip the MCP cross-check")
    a = ap.parse_args(argv)
    as_of = date.fromisoformat(a.as_of)
    names = TABLE_NAMES
    try:
        data = read_live(names, a.container) if a.source == "live" else read_fixtures(names)
    except Exception as exc:                                            # noqa: BLE001
        print(f"could not read the data: {type(exc).__name__}", file=sys.stderr)
        return 2
    run = Run(data, as_of)
    cases = run_cases(run)
    cross = [] if a.no_mcp else mcp_cross_check(data, datetime.now(timezone.utc))
    print(report(cases, cross, data, as_of))
    return 0 if all(c.passed for c in cases) and all(ok for _s, ok, _w in cross) else 1


if __name__ == "__main__":
    sys.exit(main())
