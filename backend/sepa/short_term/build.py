"""📐 SEPA Short Term — build the view in memory, serve it with the switches (spec sepa_short_term v2.1 §1, §2, §3, §7
WP-4).

Research only. Unmeasured. Not the strict 8/8 list. Nothing here writes a file, a Mongo document, a push or an order;
nothing here calls `load_prices`, `trade_plan`, `setups.cheat.scan_*` or `store.upsert_setups` (tests patch them to
raise). The one shared side effect is the market-state read (`setups.universe.is_bull_regime`, the SAME function the
live setup tabs call): on a cold 15-minute cache it may fetch and store SPY / QQQ / VIX, as it does for the live tabs
(spec §3, §5.4 #5, C16). Tests inject it.

TWO HALVES
  build(...)  the heavy part, run in a background thread and held in memory (the Golden Cross way: `_store` /
              `_warm` / `cached_or_warm`). ONE read of the latest scan through `scanner.load_latest_shared()`, never
              mutated; ONE find on `price_cache` (`bars.load`); closed bars only (`bars.closed`); every detector's
              `read(closed, ctx)`; Broken Trend's `read`; the price-pinned tripwire. An empty price read for a
              non-empty universe RAISES (an error state, never "0 names").
  serve(...)  the light part, per request: the deal record as of now (`deals.status`, with its as-of, price-free
              `check` from `sepa.deal_status`; a dated no-deal review counts for a row only when it is on or after the
              day that row's pivot was set, `deals.for_row` [2026-12-25]), eligibility (`filters.cap`, no switch), the market state, visibility
              (`filters.apply`, the switches), "Also in". Switching a filter never rebuilds. A row the detector called
              Ready or Buy-ready whose deal is NOT CHECKED is a Watch row flagged `needs_deal_check` (the page's "Needs
              a deal check" fold), never Ready [his answer 4, 2026-12-24]; the reply counts them.

UNIVERSE (spec §2.1, BT §2.7): the scan's rows plus every name it could not row (`permanent_failures`), read from the
price cache. ETFs are left out and counted (`is_etf`; the scan's excluded benchmarks). A name with no scan row reads RS
`not_in_latest_scan` and "type unknown". Counts add up: scanned = no_bars + unreadable + read.

DETECTORS (WP-2 / WP-3) are joined by the frozen interface only: `<module>.read(closed, ctx)` returns a row
{rule, state, sub, pivot, stop, cross, facts, reasons[]} — or a list of rows, or None. A module that has not landed
is reported under `detectors.missing`, never served as an empty section. A state a rule may not return
(`rules.LEGAL_STATES`) is dropped and counted under `detector_errors`.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from datetime import date, datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sepa.short_term import bars as B
from sepa.short_term import deals as D
from sepa.short_term import filters as F
from sepa.short_term import rules as R

log = logging.getLogger("sepa.short_term.build")
ET = ZoneInfo("America/New_York")

HEADER = "Research. Unmeasured. Not the strict 8/8 list."
SECTION_ORDER = ("1", "2", "3", "4", "5")
SECTION_TITLES = {"1": "Tight contraction: 5 weeks and months", "2": "Power Play", "3": "Cheats",
                  "4": "Alternate screens", "5": "Broken Trend Recovery"}
SECTION_LINES = {"1": "Your research layer, not a Minervini scan.",
                 "4": "Pools: no pivot of their own. 1-month and 5-month are subsets of 8/8.",
                 "5": "A reclaim is not a setup. It needs a pivot and a stop."}
DETECTOR_MODULES = ("contraction", "power_play_book", "cheat_book", "screens")
BT_MODULE = "sepa.broken_trend"
REGIME_SOURCE = "setups.universe.is_bull_regime"
NOT_IN_SCAN = "not_in_latest_scan"
TYPE_UNKNOWN = "type unknown"
BENCHMARK_MARK = "benchmark ETF"

STATE_READY, STATE_WARMING, STATE_ERROR = "ready", "warming", "error"


def _rule_ids(section: str) -> List[str]:
    return [rid for rid in R.SECTION_ORDER if R.RULES[rid]["section"] == section]


def section_of(rule_id: str) -> Optional[str]:
    r = R.RULES.get(rule_id)
    return r["section"] if r and r["section"] in SECTION_ORDER else None


def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ── the scan ───────────────────────────────────────────────────────────────────────────────────────────────────
def _load_scan() -> Optional[dict]:
    from sepa import scanner
    return scanner.load_latest_shared()


def _scan_key():
    from sepa import scanner
    return scanner.latest_key()


def _compact_row(row: dict) -> dict:
    """What this view reads from one scan row. A read; the shared scan dict is never written."""
    tr = row.get("trend") or {}
    checks = tr.get("checks") if isinstance(tr.get("checks"), dict) else {}
    stg = row.get("stage")
    ee = row.get("entry_exit") if isinstance(row.get("entry_exit"), dict) else {}
    earn = ee.get("earnings") if isinstance(ee.get("earnings"), dict) else None
    rs = row.get("rs_rank")
    return {"rs": int(rs) if isinstance(rs, (int, float)) and not isinstance(rs, bool) and math.isfinite(rs) else None,
            "passed": tr.get("passed"), "pass_all": bool(tr.get("pass_all")) if tr else None,
            "fails": [k for k, v in checks.items() if not v],
            "stage": stg.get("stage") if isinstance(stg, dict) else stg,
            "is_etf": bool(row.get("is_etf")), "is_candidate": bool(row.get("is_candidate")),
            "last_close": _f(row.get("last_close")), "earnings_date": (earn or {}).get("date"),
            "has_entry_exit": bool(ee)}


def universe(scan: Optional[dict], *, etf_list: Optional[Iterable[str]] = None) -> Tuple[List[str], Dict[str, dict],
                                                                                         Dict[str, dict], dict]:
    """(symbols to read, RAW scan rows by symbol (read, never mutated), compact rows by symbol, counts).

    ONE engine: `broken_trend_context.universe` (rows + skipped names, ETFs left out by `is_etf` and the static ETF
    lists; the scan's excluded benchmarks are ETFs too). Raises when there is no scan."""
    from sepa import broken_trend_context as BTC
    if not isinstance(scan, dict):
        raise RuntimeError("no SEPA scan on file — the view needs the latest scan's universe")
    U = BTC.universe(scan, etf_list=etf_list)
    raw = U["rows"]
    syms, etf = [], list(U["etf"])
    for s in U["symbols"]:
        if s in U["skipped"] and BENCHMARK_MARK in str(U["skipped"][s]):
            etf.append(s)
            continue
        syms.append(s)
    compact = {s: _compact_row(r) for s, r in raw.items()}
    counts = {"scan_rows": len(raw), "scan_skipped_read": sum(1 for s in syms if s not in raw), "etf": len(etf),
              "scanned": len(syms)}
    return syms, raw, compact, counts


# ── per-name facts ─────────────────────────────────────────────────────────────────────────────────────────────
def trend200(frame) -> dict:
    """{ma200, ma200_back, falling, price_under, last}. The template's two-point read: now against 21 sessions back.
    Short history → None (unknown), never false."""
    n_ma = int(R.param("SST-STATE", "ma_long_sessions"))
    back = int(R.param("SST-STATE", "ma200_rise_sessions"))
    out = {"ma200": None, "ma200_back": None, "falling": None, "price_under": None, "back_sessions": back}
    if frame is None or len(frame) < n_ma:
        return out
    ma = frame["close"].rolling(n_ma).mean()
    now, last = _f(ma.iloc[-1]), _f(frame["close"].iloc[-1])
    out["ma200"] = now
    if now is not None and last is not None:
        out["price_under"] = last < now
    if len(ma) > back:
        prev = _f(ma.iloc[-(back + 1)])
        out["ma200_back"] = prev
        if now is not None and prev is not None:
            out["falling"] = now < prev
    return out


def liquidity(frame) -> dict:
    """`adr.liquidity_check` exactly as the scan runs it, with the house floor. Under its period → unknown (the check
    answers `liquid: False` there; read as unknown, never illiquid)."""
    from sepa import adr
    period = int(R.param("SST-F5", "period_sessions"))
    floor = R.param("SST-F5", "min_dollar_vol")
    if frame is None or len(frame) < period:
        return {"liquid": None, "known": False, "avg_dollar_vol": None, "reason": "short history"}
    lc = adr.liquidity_check(frame, min_dollar_vol=floor, period=period)
    return {"liquid": bool(lc.get("liquid")), "known": True, "avg_dollar_vol": _f(lc.get("avg_dollar_vol")),
            "reason": lc.get("reason")}


def _template(scan_row: Optional[dict]) -> dict:
    if scan_row is None or scan_row.get("passed") is None:
        return {"passed": None, "of": 8, "fails": [], "reason": NOT_IN_SCAN}
    return {"passed": scan_row["passed"], "of": 8, "fails": list(scan_row.get("fails") or []), "reason": None}


def rule_id(rule) -> str:
    """'SST-PP@1.0.0' → 'SST-PP' (a row may carry its rule as a ref)."""
    return str(rule or "").split("@", 1)[0]


def _norm(row: dict) -> dict:
    r = dict(row)
    rid = rule_id(r.get("rule"))
    if rid in R.RULES:
        r.setdefault("rule_ref", r.get("rule") if "@" in str(r.get("rule")) else R.ref(rid))
    r["rule"] = rid
    return r


def _rows_from(result) -> List[dict]:
    if result is None:
        return []
    if isinstance(result, dict):
        return [_norm(result)] if result.get("rule") else []
    if isinstance(result, (list, tuple)):
        return [_norm(r) for r in result if isinstance(r, dict) and r.get("rule")]
    return []


def _bt_rows(result) -> Tuple[List[dict], Optional[str]]:
    """Broken Trend's read → (rows, skip reason). Its row (BT §2.6) is `pool` with pivot and stop None (a reclaim is
    not a setup; base levels stay in `facts`). A bare section dict is wrapped the same way; a skip is counted."""
    if result is None:
        return [], "no_result"
    if isinstance(result, dict) and result.get("rule") and result.get("state"):
        r = _norm(result)
        if r["state"] in R.NON_LISTED_STATES:
            return [], str(r.get("skip") or r["state"])
        return [r], None
    if isinstance(result, dict) and result.get("section"):
        return [{"rule": "SST-BT", "rule_ref": R.ref("SST-BT"), "state": "pool", "sub": result.get("section"),
                 "section": result.get("section"), "pivot": None, "stop": None, "cross": None, "facts": result,
                 "reasons": []}], None
    if isinstance(result, dict):
        return [], str(result.get("skip") or result.get("skip_reason") or result.get("reason") or "skipped")
    return [], str(result)


def last_session(now: datetime) -> Optional[date]:
    """The last session whose close (13:00 on a half day) plus the house settle time has passed at `now` — the app's
    own calendar (`market_hours.reminder.is_market_day`) and close rule (`mcp_rs.bars_ro`)."""
    from datetime import timedelta
    from market_hours.reminder import is_market_day
    from mcp_rs import bars_ro
    d = now.astimezone(ET).date()
    for _ in range(14):
        if is_market_day(datetime(d.year, d.month, d.day, 12, 0)) and \
                bars_ro.close_epoch(d) + bars_ro.settle_sec() <= now.timestamp():
            return d
        d -= timedelta(days=1)
    return None


# ── splits on file (spec §5.3) ─────────────────────────────────────────────────────────────────────────────────
SPLITS_COLL = "si_share_basis"
SPLITS_NOT_CHECKED = "splits on file not checked"


def load_splits(symbols: Iterable[str], *, db=None) -> Dict[str, list]:
    """{SYM: [{execution_date, split_from, split_to}]} from `si_share_basis.splits.rows` — ONE find, never a write,
    never a fetch (refix 2026-12-24, finding WP-4/WP-6 #3). `db` = a database handle (the MCP passes its read-only
    one); default the database of the SAME handle `bars.load` reads (`prices._get_mongo()`). A name with no record
    is an absent key. Raises when the store cannot be read (the build then says the splits were not checked)."""
    syms = sorted({str(s or "").strip().upper() for s in symbols or [] if s})
    if not syms:
        return {}
    if db is None:
        from sepa import prices
        coll = prices._get_mongo()
        if coll is None:
            raise B.BarsUnavailable(B.STORE_UNAVAILABLE)
        db = coll.database
    out: Dict[str, list] = {}
    for d in db[SPLITS_COLL].find({"_id": {"$in": syms}}, {"_id": 1, "splits.rows": 1}):
        sp = d.get("splits") if isinstance(d.get("splits"), dict) else {}
        rows = [dict(r) for r in sp.get("rows") or [] if isinstance(r, dict)]
        if rows:
            out[str(d.get("_id") or "").upper()] = rows
    return out


# ── detectors ──────────────────────────────────────────────────────────────────────────────────────────────────
def default_detectors() -> Tuple[List[Tuple[str, Callable]], List[str]]:
    """([(name, read)], [missing names]) — WP-2's modules and WP-3's Broken Trend, imported if they have landed."""
    import importlib
    found, missing = [], []
    for m in DETECTOR_MODULES:
        try:
            mod = importlib.import_module(f"sepa.short_term.{m}")
        except ImportError:
            missing.append(m)
            continue
        fn = getattr(mod, "read", None)
        if callable(fn):
            found.append((m, fn))
        else:
            missing.append(m)
    try:
        bt = importlib.import_module(BT_MODULE)
        fn = getattr(bt, "read", None)
        if callable(fn):
            found.append(("broken_trend", fn))
        else:
            missing.append("broken_trend")
    except ImportError:
        missing.append("broken_trend")
    return found, missing


def _gap_in_run(row: dict, gap: Optional[str]) -> bool:
    """A terminated deal's gap day may not supply a power-play run (spec §2.2)."""
    if not gap or row.get("rule") != "SST-PP":
        return False
    f = row.get("facts") or {}
    run = f.get("run") if isinstance(f.get("run"), dict) else {}
    low = f.get("low") if isinstance(f.get("low"), dict) else {}
    high = f.get("high") if isinstance(f.get("high"), dict) else {}
    lo = f.get("run_low_date") or run.get("low_date") or low.get("date")
    hi = f.get("run_high_date") or run.get("high_date") or high.get("date")
    return bool(lo and hi and str(lo)[:10] <= gap <= str(hi)[:10])


# ── build ──────────────────────────────────────────────────────────────────────────────────────────────────────
def build(*, now: Optional[datetime] = None, as_of: Optional[date] = None, scan_fn: Optional[Callable] = None,
          load_fn: Optional[Callable] = None, detectors=None, deals_doc: Optional[dict] = None,
          etf_list: Optional[Iterable[str]] = None, gather_fn: Optional[Callable] = None,
          session: Optional[date] = None, splits_fn: Optional[Callable] = None) -> dict:
    """The memo entry. WRITES NOTHING. `as_of` cuts every bar after that day first (no look-ahead; for studies and
    tests). `detectors` = (found, missing) to inject; default `default_detectors()`. `gather_fn(symbols)` = the
    read-only earnings / dilution reads (default `broken_trend_context.gather`). `session` = the last completed
    session (default: `as_of`, else `last_session(now)`); a name whose last closed bar is older is STALE: sections
    1–4 are not read for it (counted under `stale`, never listed) and Broken Trend counts its own `stale` skip.
    `splits_fn(symbols)` = the splits on file (default `load_splits` on the price cache's database when the bars come
    from the price cache; with injected bars and no `splits_fn` they are not checked, and the entry says so)."""
    from sepa import broken_trend_context as BTC
    t0 = time.time()
    now = now or datetime.now(timezone.utc)
    scan = (scan_fn or _load_scan)()
    syms, raw_rows, scan_rows, counts = universe(scan, etf_list=etf_list)
    s_at = BTC.scan_as_of(scan)
    if session is None:
        session = as_of if as_of is not None else last_session(now)
    found, missing = detectors if detectors is not None else default_detectors()
    metas = (load_fn or B.load)(syms) or {}
    if syms and not metas:
        raise B.BarsUnavailable(f"the price-cache read returned no bars for {len(syms):,} names — not serving an "
                                f"empty list")
    dd = deals_doc if deals_doc is not None else D.load()
    at_build = as_of if as_of is not None else now
    splits_on: Dict[str, list] = {}
    splits_info = {"checked": False, "source": SPLITS_COLL, "names_with_splits": 0, "reason": SPLITS_NOT_CHECKED}
    sfn = splits_fn if splits_fn is not None else (load_splits if load_fn is None else None)
    if sfn is not None:
        try:
            splits_on = {str(k).upper(): v for k, v in ((sfn([s for s in syms if s in metas]) or {}).items())}
            splits_info.update(checked=True, names_with_splits=len(splits_on), reason=None)
        except Exception as exc:                                         # noqa: BLE001 — named, never silent
            splits_info["reason"] = f"{SPLITS_NOT_CHECKED}: {_safe_reason(exc)}"
    counts.update(no_bars=0, unreadable={}, read=0, listed={}, not_listed={}, bt_skip={}, detector_errors={},
                  illegal_state={}, stale=0)
    rows: List[dict] = []
    names: Dict[str, dict] = {}
    last_as_of: Optional[date] = None
    for sym in syms:
        meta = metas.get(sym)
        if meta is None:
            counts["no_bars"] += 1
            continue
        c = B.closed(meta, as_of=as_of)
        df = c.get("closed")
        if df is None or len(df) == 0:
            k = c.get("reason") or "no closed bars"
            counts["unreadable"][k] = counts["unreadable"].get(k, 0) + 1
            continue
        counts["read"] += 1
        sr = scan_rows.get(sym)
        day = c.get("as_of")
        if day and (last_as_of is None or day > last_as_of):
            last_as_of = day
        last = _f(df["close"].iloc[-1])
        deal = D.status(sym, at_build, last=last, doc=dd)
        ctx = {"symbol": sym, "as_of": day, "closed_basis": c.get("closed_basis"),
               "scan_row": raw_rows.get(sym), "scan_as_of": s_at, "session": session, "in_scan": sr is not None,
               "rs": (sr or {}).get("rs"), "rs_source": "latest_scan" if sr is not None else NOT_IN_SCAN,
               "deal_status": deal["status"], "deal_gap_day": deal.get("gap_day"), "splits": splits_on.get(sym),
               "sessions": None, "rules_sha": R.sha()}
        stale = bool(session is not None and day is not None and day < session)
        if stale:
            counts["stale"] += 1
        got: List[dict] = []
        for name, fn in found:
            if stale and name != "broken_trend":
                continue                                                 # sections 1–4: counted, never listed
            try:
                res = fn(c, ctx)
            except Exception as exc:                                     # noqa: BLE001 — one name never sinks a build
                log.debug("sst: %s read failed for %s: %s", name, sym, exc)
                counts["detector_errors"][name] = counts["detector_errors"].get(name, 0) + 1
                continue
            if name == "broken_trend":
                rr, skip = _bt_rows(res)
                if skip:
                    counts["bt_skip"][skip] = counts["bt_skip"].get(skip, 0) + 1
                for x in rr:
                    x["_bt"] = True
                got.extend(rr)
            else:
                got.extend(_rows_from(res))
        if not got:
            continue
        kept = []
        for row in got:
            rid, st = row.get("rule"), row.get("state")
            if rid not in R.LEGAL_STATES or not R.is_legal(rid, st):
                counts["illegal_state"][str(rid)] = counts["illegal_state"].get(str(rid), 0) + 1
                continue
            if st in R.NON_LISTED_STATES:
                nl = counts["not_listed"].setdefault(rid, {})
                nl[st] = nl.get(st, 0) + 1
                continue
            r = dict(row)
            r["symbol"] = sym
            kept.append(r)
        if not kept:
            continue
        weeks, months = B.weeks(c), B.months(c)
        wk = weeks[-1]["kind"] if weeks else None
        mo = months[-1]["kind"] if months else None
        facts = {"symbol": sym, "last_close": last, "close_date": day.isoformat() if day else None,
                 "closed_basis": c.get("closed_basis"), "rs": ctx["rs"], "rs_source": ctx["rs_source"],
                 "template": _template(sr), "stage": (sr or {}).get("stage"),
                 "in_8_8": bool((sr or {}).get("pass_all")), "type": None if sr is not None else TYPE_UNKNOWN,
                 "trend200": trend200(df), "liquidity": liquidity(df),
                 "developing": {"week": wk == B.KIND_DEVELOPING, "month": mo == B.KIND_DEVELOPING},
                 "tripwire": D.tripwire(df), "bars_n": len(df)}
        names[sym] = facts
        for r in kept:
            r.update({k: v for k, v in facts.items() if k not in ("tripwire",)})
            rows.append(r)
    gathered = (gather_fn or BTC.gather)(sorted(names)) if names else {"errors": {}}
    for sym, fx in names.items():
        fx["context"] = BTC.fields(sym, gathered, fx.get("close_date"))
    for r in rows:
        ctxf = names[r["symbol"]]["context"]
        r["context"] = ctxf
        if r.pop("_bt", False) and isinstance(r.get("facts"), dict):
            r["facts"].update(ctxf)
        counts["listed"][r["rule"]] = counts["listed"].get(r["rule"], 0) + 1
    built = time.time()
    return {"rows": rows, "names": names, "counts": counts, "as_of": last_as_of.isoformat() if last_as_of else None,
            "as_of_fixed": as_of.isoformat() if as_of else None, "built_ts": built,
            "built_at": datetime.fromtimestamp(built, tz=ET).isoformat(timespec="seconds"),
            "build_sec": round(built - t0, 3), "scan_generated_at": (scan or {}).get("generated_at"),
            "detectors": {"present": [n for n, _ in found], "missing": list(missing)},
            "session": session.isoformat() if session else None, "scan_as_of": s_at, "splits_on_file": splits_info,
            "gather_errors": dict((gathered or {}).get("errors") or {}),
            "rules_sha": R.sha(), "ruleset_version": R.RULESET_VERSION}


# ── serve ──────────────────────────────────────────────────────────────────────────────────────────────────────
def current_regime() -> str:
    """The SAME function the live setup tabs call — never a copy, never the page's market gauge."""
    from setups import universe as U
    return F.regime_state(U.is_bull_regime())


def serve(entry: dict, *, switches: Optional[dict] = None, regime=None, regime_fn: Optional[Callable] = None,
          now: Optional[datetime] = None, deals_doc: Optional[dict] = None, quotes: Optional[dict] = None) -> dict:
    """The reply. Light: deals as of now (or the build's as-of day), caps, the market state, the switches. A row's deal
    is `deals.for_row(status, row)`: a no-deal review older than the row's pivot day, or on a row with no pivot date,
    reads not_checked (the "Needs a deal check" fold)."""
    reg = F.regime_state(regime if regime is not None else (regime_fn or current_regime)())
    dd = deals_doc if deals_doc is not None else D.load()
    at = date.fromisoformat(entry["as_of_fixed"]) if entry.get("as_of_fixed") else (now or datetime.now(timezone.utc))
    deal_of: Dict[str, dict] = {}
    capped: Dict[str, List[dict]] = {s: [] for s in SECTION_ORDER}
    dropped_gap = 0
    errors: List[str] = []
    for row in entry.get("rows") or []:
        sym = row["symbol"]
        if sym not in deal_of:
            d = D.status(sym, at, last=row.get("last_close"), doc=dd)
            d["tripwire"] = (entry.get("names") or {}).get(sym, {}).get("tripwire")
            deal_of[sym] = d
        d = D.for_row(deal_of[sym], row)       # a no-deal review counts only from this row's pivot day [2026-12-25]
        if d["status"] == D.TERMINATED and _gap_in_run(row, d.get("gap_day")):
            dropped_gap += 1
            continue
        sec = section_of(row["rule"])
        if sec is None:
            continue
        try:
            c = F.cap(row, d, reg, spread=(quotes or {}).get(sym))
        except ValueError as exc:
            errors.append(f"{sym} {row.get('rule')}: {exc}")
            continue
        chk = c.get("deal_check") or {}
        ev = chk.get("evidence") or {}
        c["deal"] = {"status": d["status"], "row_text": d.get("row_text"), "cash_per_share": d.get("cash_per_share"),
                     "last_vs_terms_pct": d.get("last_vs_terms_pct"),
                     "evidence_url": ev.get("url") or next((e.get("url") for e in d.get("evidence") or []
                                                            if e.get("url")), None),
                     "check": chk.get("status"), "kind": chk.get("kind"), "check_text": chk.get("text"),
                     "evidence": ev or None}
        capped[sec].append(c)
    rules_of: Dict[str, List[str]] = {}
    for sec in SECTION_ORDER:
        for c in capped[sec]:
            rules_of.setdefault(c["symbol"], [])
            if c["rule"] not in rules_of[c["symbol"]]:
                rules_of[c["symbol"]].append(c["rule"])
    for sec in SECTION_ORDER:
        for c in capped[sec]:
            c["also_in"] = [x for x in rules_of.get(c["symbol"], []) if x != c["rule"]]
    sections = []
    market_only = needs_check = 0
    for sec in SECTION_ORDER:
        res = F.apply(sec, capped[sec], switches, reg)
        market_only += res["market_only_n"]
        needs_check += res["needs_deal_check_n"]
        sections.append({"section": sec, "title": SECTION_TITLES[sec], "line": SECTION_LINES.get(sec),
                         "rule_ids": _rule_ids(sec), "rules": [R.ref(x) for x in _rule_ids(sec)],
                         "legal_states": sorted({s for x in _rule_ids(sec) for s in R.LEGAL_STATES[x]}), **res})
    return {"state": STATE_READY, "view": "short_term", "header": HEADER,
            "ruleset_version": R.RULESET_VERSION, "rules_sha": R.sha(),
            "as_of": entry.get("as_of"), "as_of_fixed": entry.get("as_of_fixed"), "built_at": entry.get("built_at"),
            "build_sec": entry.get("build_sec"), "scan_generated_at": entry.get("scan_generated_at"),
            "regime": {"state": reg, "banner": F.BANNER[reg], "market_only_n": market_only, "source": REGIME_SOURCE},
            "switches": F._switches(switches), "default_switches": dict(F.DEFAULT_SWITCHES),
            "sections": sections, "counts": {**entry.get("counts", {}), "deal_gap_run": dropped_gap},
            "needs_deal_check_n": needs_check,
            "detectors": entry.get("detectors"), "deals_reviewed_at": dd.get("reviewed_at"),
            "spread": "not checked: this build reads no bid/ask",
            "splits_on_file": entry.get("splits_on_file") or {"checked": False, "reason": SPLITS_NOT_CHECKED},
            "errors": errors}


# ── the memo (the Golden Cross way) ────────────────────────────────────────────────────────────────────────────
_memo: dict = {}                # key -> entry
_warming: set = set()
_failures: dict = {}            # key -> (ts, reason)
_lock = threading.Lock()


def _ttls() -> Tuple[float, float]:
    """(memo freshness, failure retry) — the house values, imported (`chart_maps.fallen_tab`), NOT rules."""
    from chart_maps import fallen_tab as FAL
    return float(FAL.MEMO_TTL_SEC), float(FAL.FAIL_RETRY_SEC)


def _safe_reason(exc: BaseException) -> str:
    s = str(exc)
    if not s or "api_key" in s or "apikey" in s.lower() or "token" in s.lower():
        return type(exc).__name__
    return s[:200]


def _key(now: datetime) -> tuple:
    return (now.astimezone(ET).date().isoformat(), str(_scan_key()))


def _spawn(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _store(key: tuple, entry: dict) -> bool:
    """Under `_lock`. A late build for an older session is dropped; storing evicts older keys."""
    newest = max((k[0] for k in _memo), default=key[0])
    if key[0] < newest:
        return False
    for k in [k for k in _memo if k != key]:
        _memo.pop(k, None)
    _memo[key] = entry
    _failures.pop(key, None)
    return True


def _warm(key: tuple, builder: Callable[[], dict]) -> None:
    def _work():
        try:
            entry = builder()
            with _lock:
                _store(key, entry)
        except Exception as exc:                                         # noqa: BLE001
            log.warning("sst: build failed for %s: %s", key, type(exc).__name__)
            with _lock:
                _failures[key] = (time.time(), _safe_reason(exc))
        finally:
            with _lock:
                _warming.discard(key)

    with _lock:
        if key in _warming:
            return
        _warming.add(key)
    _spawn(_work, f"sst-build-{key[0]}")


def cached_or_warm(*, now: datetime, sync: bool = False, builder: Optional[Callable[[], dict]] = None) -> dict:
    """{"state": "ready"|"warming"|"error", "entry", "reason"}. A fresh entry → ready. `sync=True` builds inline.
    Otherwise ONE background build (unless one failed under the retry time ago), serving the newest held entry."""
    key = _key(now)
    ttl, retry = _ttls()
    bld = builder or (lambda: build(now=now))
    with _lock:
        entry = _memo.get(key)
    if entry is not None and (time.time() - float(entry.get("built_ts") or 0)) < ttl:
        return {"state": STATE_READY, "entry": entry, "reason": None}
    if sync:
        try:
            built = bld()
        except Exception as exc:
            with _lock:
                _failures[key] = (time.time(), _safe_reason(exc))
            raise
        with _lock:
            _store(key, built)
        return {"state": STATE_READY, "entry": built, "reason": None}
    with _lock:
        failed = _failures.get(key)
    if failed is None or (time.time() - float(failed[0])) >= retry:
        _warm(key, bld)
    with _lock:
        held = _memo.get(key) or (max(_memo.values(), key=lambda e: float(e.get("built_ts") or 0))
                                  if _memo else None)
    if held is not None:
        return {"state": STATE_READY, "entry": held, "reason": None}
    if failed is not None:
        return {"state": STATE_ERROR, "entry": None, "reason": failed[1] or "unknown"}
    return {"state": STATE_WARMING, "entry": None, "reason": None}


__all__ = ["build", "serve", "cached_or_warm", "universe", "trend200", "liquidity", "last_session", "rule_id",
           "load_splits", "SPLITS_COLL", "SPLITS_NOT_CHECKED",
           "current_regime", "default_detectors", "section_of", "HEADER", "SECTION_TITLES", "SECTION_ORDER"]
