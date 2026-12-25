"""Antonacci tab: the build (spec antonacci 2026-12-24 §3.5, §12, WP-I). Behind `ANTONACCI_ON` (False); the route checks
the switch before anything here is imported.

READS ONLY. No fetch, no write, no Mongo write, no file write, no cron. Every reader is named and injectable:
  * SEPA Short Term's memo entry through `sepa.short_term.build.cached_or_warm` and its `serve(entry, regime=<house
    market state>, switches=ALL OFF)`: no detector runs twice and this package defines no pivot, stop or setup
    (spec §3.3 C20: SST's own hidden filters are switched off here; RS is shown, $20M is applied by eligibility).
  * the latest scan through `scanner.load_latest_shared` (the read SST already does; never mutated) for the
    industry / sector label, the Stockbee fields and the scan's volume read;
  * `price_cache` through `sepa.short_term.bars.load` + `closed` (one find for the mapped ETFs and SPY, one for the
    stocks of qualifying industries); splits on file through SST's `load_splits` (a find);
  * the house market state through `market.house_market_state` (no fetch: spec §3.5);
  * the Treasury bill: NOT LOADED by default, the same as DM v2 (`dual_momentum.compute(bill=None)`). Nothing writes
    the `antonacci_inputs` rows yet (D2 waits for his approval, HC-3 / HC-11). `stored_bill()` is WP-B's reader
    (`sepa.bills.read_stored` + `bill_return` over the exact momentum window), ready to pass as `Readers.bill` when
    he turns the rows on (HIS CALL); the board reads "Treasury-bill rate not loaded" until then (spec §2.1). Never
    BIL / SGOV / SHV prices.

ONE MEMO per (session, scan, SST entry, reviewed files): the heavy reads (bars, channel states, 12-1, eligibility).
The light part runs per request: SST `serve`, the market read, SPY against the bill, the deal checks, the gates.

CHARTS (spec §12, his words of 2026-12-25): for each shown industry ETF and each card, 12 months of closed daily
candles with volume, and ONLY the lines this rule uses: EMA20, the Keltner(20) upper and lower band (the lower edge is
display only, not the stop), the Donchian 20 upper, the Donchian 40 lower, the ratcheting stop as a step drawn only on
bars where a stop is in force, and entry / exit markers. On a stock card the channel is display only: the trade stop
is SEPA Short Term's structural stop, served as a separate level; the channel's own ratcheting stop and its exits are
still drawn (his 12-25 list names both; "industry rows and stock cards both get them"), served under their own key
`channel_stop` and labelled "channel, display only", never as the card's stop. The chart draws; it computes nothing.
"""
from __future__ import annotations

import copy
import logging
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sepa.antonacci import candidates as CAND
from sepa.antonacci import channel as C
from sepa.antonacci import market as MK
from sepa.antonacci import momentum as M

log = logging.getLogger("sepa.antonacci.build")

SPY = "SPY"
STATE_READY, STATE_ERROR = "ready", "error"
BASIS = C.BASIS_PRICE
BASIS_TEXT = "price return: dividends not counted (total return waits for his approval of the dividend reads)"
PAPER_CAVEAT = ("The paper's tradable ETF version earned 7.7% a year against SPY's 10.0% (2005-2024), with a smaller "
                "drawdown (24% against 55%), p25. No guaranteed return; no borrowed headline; no leverage.")


def _sst_modules():
    from sepa.short_term import bars as B
    from sepa.short_term import build as SB
    from sepa.short_term import filters as F
    from sepa.short_term import rules as R
    return B, SB, F, R


def all_switches_off() -> Dict[str, bool]:
    _, _, F, _ = _sst_modules()
    return {k: False for k in F.SWITCHES}


# ── readers (every one injectable) ───────────────────────────────────────────────────────────────────────────────
def _no_bill(window) -> Optional[M.BillReturn]:
    """No bill reader: the bill is not loaded."""
    return None


def _price_db():
    from sepa import prices
    coll = prices._get_mongo()
    return None if coll is None else coll.database


def stored_bill(db_fn: Optional[Callable[[], Any]] = None) -> Callable[[Any], Optional[M.BillReturn]]:
    """The default bill reader: WP-B's stored rows (`sepa.bills.read_stored`, a find) accrued over the momentum
    window's own two dates (`sepa.bills.bill_return`). A value of None = not known (not loaded, stale, wrong basis)."""
    def read(window) -> Optional[M.BillReturn]:
        from sepa import bills as BL
        series = BL.read_stored((db_fn or _price_db)())
        return BL.bill_return(series, window.start, window.end)
    return read


@dataclass
class Readers:
    sst: Callable[[datetime], dict]
    serve: Callable[..., dict]
    scan: Callable[[], Optional[dict]]
    imap: Callable[[], dict]
    load: Callable[[List[str]], Dict[str, dict]]
    splits: Callable[[List[str]], Dict[str, list]]
    market: Callable[[], dict]
    bill: Callable[[Any], Optional[M.BillReturn]] = _no_bill
    spy_bill: Callable[..., dict] = MK.spy_vs_bill
    deal_checks: Callable[[], list] = CAND.load_deal_checks
    judge: Optional[Callable[..., dict]] = None
    deals_doc: Optional[dict] = None            # None = the reviewed file (`sepa/short_term/deals_reviewed.json`)
    extra: dict = field(default_factory=dict)


def default_readers() -> Readers:
    B, SB, _, _ = _sst_modules()
    from sepa import eligibility as E
    return Readers(sst=lambda now: SB.cached_or_warm(now=now), serve=SB.serve, scan=SB._load_scan,
                   imap=C.load_industry_map, load=B.load, splits=SB.load_splits, market=MK.house_market_state,
                   bill=_no_bill, judge=E.judge)


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _r(x, k=4):
    v = _f(x)
    return None if v is None else round(v, k)


def _closed(meta: Optional[dict]):
    B, _, _, _ = _sst_modules()
    if not meta:
        return None
    df = B.closed(meta).get("closed")
    return df if df is not None and len(df) else None


def calendar(session: Optional[date], spy_frame) -> tuple:
    """(market days ending at `session`, source). The app's holiday table first (`bars.market_days`); when the span
    leaves the years it covers, SPY's own closed bar days (`momentum.sessions_from`)."""
    B, _, _, _ = _sst_modules()
    if session is None:
        return [], "no session"
    yrs = B.calendar_years()
    if yrs:
        start = date(max(min(yrs), session.year - 2), 1, 1)
        days = B.market_days(start, session)
        if days and len(days) >= M.bars_needed():
            return days, "market_hours holiday table"
    return M.sessions_from(spy_frame, session), "SPY bar days"


def _dollar_vol(frame) -> Optional[float]:
    if frame is None:
        return None
    from sepa.adr import liquidity_check
    _, _, _, R = _sst_modules()
    period = int(R.param("SST-F5", "period_sessions"))
    if len(frame) < period:
        return None
    return _f(liquidity_check(frame, min_dollar_vol=R.param("SST-F5", "min_dollar_vol"), period=period)
              .get("avg_dollar_vol"))


def _ret12(sm: Optional[M.SeriesMomentum]) -> Optional[float]:
    return None if sm is None else (sm.context or {}).get("return_12m")


# ── the heavy part (memoised) ────────────────────────────────────────────────────────────────────────────────────
def heavy(*, session: Optional[date], at: datetime, rd: Readers) -> dict:
    """Every read and every per-name engine call. Raises on a missing scan, an unreadable price store or a refused
    industry map: the reply is then an error, never an empty list."""
    from sepa.etf_universe import ETF_UNIVERSE
    scan = rd.scan()
    if not isinstance(scan, dict):
        raise RuntimeError("no SEPA scan on file")
    imap = rd.imap()
    etfs = sorted({str(r["etf"]).upper() for r in imap.values() if r.get("etf")})
    metas = rd.load(sorted(set(etfs) | {SPY})) or {}
    frames: Dict[str, Any] = {s: _closed(metas.get(s)) for s in set(etfs) | {SPY}}
    sessions, cal_src = calendar(session, frames.get(SPY))
    spy = M.series_momentum(SPY, frames.get(SPY), sessions)
    etf_states = {e: C.live_state(e, frames.get(e), sessions=sessions) for e in etfs}
    etf_mom = {e: (M.series_momentum(e, frames[e], sessions) if frames.get(e) is not None else None) for e in etfs}

    stocks: Dict[str, dict] = {}
    no_label = 0
    no_etf: Dict[str, int] = {}
    etf_rows_skipped = 0
    for row in scan.get("all_results") or []:
        sym = str((row or {}).get("symbol") or "").strip().upper()
        if not sym or sym in stocks:
            continue
        if row.get("is_etf") or sym in ETF_UNIVERSE:
            etf_rows_skipped += 1
            continue
        lab = row.get("industry")
        if not lab:
            no_label += 1
            continue
        m = C.industry_etf(lab, imap)
        if m["etf"] is None:
            no_etf[lab] = no_etf.get(lab, 0) + 1
            continue
        stocks[sym] = {"symbol": sym, "industry": lab, "sector": row.get("sector"),
                       "industry_q": C.industry_qualifies(lab, imap, etf_states),
                       # a COPY: the memo and the reply never alias a row of the shared scan parse
                       "scan": copy.deepcopy({"fundamentals": row.get("fundamentals"), "volume": row.get("volume"),
                                              "rs_rank": row.get("rs_rank")})}
    read_syms = sorted(s for s, x in stocks.items() if x["industry_q"]["qualified"])
    smetas = rd.load(read_syms) if read_syms else {}
    splits, splits_reason = {}, None
    if read_syms:
        try:
            splits = {str(k).upper(): v for k, v in (rd.splits(read_syms) or {}).items()}
        except Exception as exc:                                         # noqa: BLE001 — named, never silent
            splits, splits_reason = None, f"splits on file not read: {type(exc).__name__}"

    bill, bill_reason = None, None
    if spy.window is not None:
        try:
            bill = rd.bill(spy.window)
        except Exception as exc:                                         # noqa: BLE001 — named, never a pass
            bill, bill_reason = None, f"Treasury-bill rate not read: {type(exc).__name__}"
        if bill is not None and (bill.start, bill.end) != (spy.window.start, spy.window.end):
            bill, bill_reason = None, "bill window differs from the momentum window"
    if bill is None or bill.value is None:
        bill_reason = bill_reason or MK.BILL_NOT_LOADED_TEXT
    judge = rd.judge
    if judge is None:
        from sepa import eligibility as E
        judge = E.judge
    frames_kept: Dict[str, Any] = {e: frames.get(e) for e in etfs}
    frames_kept[SPY] = frames.get(SPY)
    for sym in read_syms:
        x = stocks[sym]
        fr = _closed(smetas.get(sym))
        frames_kept[sym] = fr
        sm = M.series_momentum(sym, fr, sessions)
        facts: Dict[str, Any] = {"session": session}
        if splits is not None:
            facts["splits"] = splits.get(sym, [])
        if rd.deals_doc is not None:
            facts["deals_doc"] = rd.deals_doc
        elig = judge(sym, fr, facts, at)
        e = x["industry_q"]["etf"]
        x["elig"] = elig
        x["read"] = M.read(sm, spy, etf_mom.get(e), bill, elig)
        x["etf_mom_12_1"] = None if etf_mom.get(e) is None else etf_mom[e].mom_12_1
    for x in stocks.values():
        x.setdefault("read", None)
        x.setdefault("elig", None)
        x.setdefault("etf_mom_12_1", None)

    by_etf: Dict[str, List[str]] = {}
    for lab, r in imap.items():
        if r.get("etf"):
            by_etf.setdefault(str(r["etf"]).upper(), []).append(lab)
    members: Dict[str, int] = {}
    for x in stocks.values():
        members[x["industry_q"]["etf"]] = members.get(x["industry_q"]["etf"], 0) + 1
    spy12 = _ret12(spy)
    industries = []
    for e in sorted(by_etf):
        labs = sorted(by_etf[e])
        qs = {lab: C.industry_qualifies(lab, imap, etf_states) for lab in labs}
        q_any = any(q["qualified"] for q in qs.values())
        st = etf_states.get(e) or {}
        r12 = _ret12(etf_mom.get(e))
        industries.append({
            "labels": labs, "etf": e, "qualified": q_any,
            "reason": None if q_any else next((q["reason"] for q in qs.values() if q["reason"]), None),
            "holdings": sorted({imap[lab]["holdings"] for lab in labs}), "state": st,
            "mom_12_1": None if etf_mom.get(e) is None else etf_mom[e].mom_12_1,
            "ret_12m": r12, "spy_12m": spy12, "vs_spy": (r12 - spy12) if (r12 is not None and spy12 is not None)
            else None, "dollar_vol": _dollar_vol(frames.get(e)), "vol_14": st.get("vol_14"),
            "members_n": members.get(e, 0), "rotation": None,
            "rotation_reason": "Rotation chip not joined in this build (vs RSP, 5 days: context only)",
            "dist_to_stop_pct": _dist(st.get("close"), st.get("stop_next_session"))})
    view = {"session": session.isoformat() if session else None, "calendar_source": cal_src, "basis": BASIS,
            "industries": industries, "industry_by_etf": {r["etf"]: r for r in industries}, "names": stocks,
            "no_etf": [{"label": k, "n": v} for k, v in sorted(no_etf.items())], "no_label_n": no_label,
            "etf_rows_skipped": etf_rows_skipped, "splits_reason": splits_reason,
            "bill": {"loaded": bill is not None and bill.value is not None, "reason": bill_reason,
                     "value": None if bill is None else bill.value, "as_of": None if bill is None else bill.as_of,
                     "source": None if bill is None else bill.source},
            "spy": {"mom_12_1": spy.mom_12_1, "ret_12m": spy12, "reason": spy.reason,
                    "window": None if spy.window is None else {"start": spy.window.start.isoformat(),
                                                               "end": spy.window.end.isoformat(),
                                                               "last": spy.window.last.isoformat()}}}
    return {"view": view, "frames": frames_kept, "sessions": sessions, "spy_series": spy, "bill": bill}


def _dist(close, stop) -> Optional[float]:
    c, s = _f(close), _f(stop)
    return None if c is None or s is None or c <= 0 else (c - s) / c * 100


# ── charts (spec §12) ────────────────────────────────────────────────────────────────────────────────────────────
LEGEND = {
    "ema20": "EMA 20 (Keltner centre)",
    "keltner_up": "Keltner 20 upper: EMA20 + 2.8 x mean |close change| (Eq 3)",
    "keltner_lo": "Keltner 20 lower edge: display only, NOT the stop",
    "donchian_up": "Donchian 20 upper: highest close of 20 (Eq 5)",
    "donchian_dn40": "Donchian 40 lower: lowest close of 40 (Eq 6)",
    "stop": "ratcheting stop (Eq 12): drawn only while a trend holds; exit on a close below it",
    "markers": "entry = close at or above yesterday's upper band; exit = close below the stop",
}
CHANNEL_DISPLAY_ONLY = "channel, display only"
STOCK_LEGEND = {
    "channel_stop": (f"channel ratcheting stop (Eq 12), {CHANNEL_DISPLAY_ONLY}: NOT the trade stop; drawn only while "
                     "the channel's trend holds"),
    "sst_stop": "SEPA Short Term structural stop: the trade stop",
    "markers": (f"entry = close at or above yesterday's upper band; exit = close below the channel stop "
                f"({CHANNEL_DISPLAY_ONLY})"),
}


def chart(symbol: str, frame, sessions, *, role: str, levels: Optional[dict] = None,
          mom_12_1: Optional[float] = None) -> Optional[dict]:
    """12 months of closed daily bars with the channel series the rule uses, markers and the header facts."""
    if frame is None or len(frame) == 0:
        return None
    n = M.lookback_sessions()
    res = C.run(frame, sessions=sessions or None)
    rows = res["bars"][-n:]
    if not rows:
        return None
    ohlcv = {}
    for idx, o, h, lo, v in zip(frame.index, frame["open"].tolist(), frame["high"].tolist(),
                                frame["low"].tolist(), frame["volume"].tolist()):
        ohlcv[C._day(idx)] = (o, h, lo, v)
    first = rows[0]["date"]
    bars = []
    for b in rows:
        o, h, lo, v = ohlcv.get(b["date"], (None, None, None, None))
        ku, e20 = b.get("keltner_up"), b.get("ema20")
        bars.append({"d": b["date"].isoformat(), "o": _r(o), "h": _r(h), "l": _r(lo), "c": _r(b["close"]),
                     "v": _r(v, 0), "ema20": _r(e20), "keltner_up": _r(ku),
                     "keltner_lo": _r(2 * e20 - ku) if (ku is not None and e20 is not None) else None,
                     "donchian_up": _r(b.get("donchian_up")), "donchian_dn40": _r(b.get("donchian_dn")),
                     "stop": _r(b.get("stop")), "in_trend": bool(b.get("in_trend"))})
    markers = [{"kind": e["kind"], "date": e["date"].isoformat(), "close": _r(e["close"]), "level": _r(e["level"]),
                "on_or_before": bool(e.get("on_or_before")), "gappy": e.get("gappy")}
               for e in res["events"] if e["date"] >= first]
    st = C.live_state(symbol, frame, sessions=sessions)
    header = {"status": st["state"], "status_reason": st["reason"], "first_confirmed": st["entry_date"],
              "first_confirmed_on_or_before": st["entry_on_or_before"], "stop": st["stop_next_session"],
              "dist_to_stop_pct": _r(_dist(st["close"], st["stop_next_session"])), "mom_12_1": _r(mom_12_1, 6),
              "as_of": st["as_of"], "basis": st["basis"], "rules_version": st["rules_version"]}
    legend = dict(LEGEND)
    lines = list(LEGEND)[:-1]
    if role == "stock":
        # the card's only stop is SST's structural one (spec §4: never a stop tighter than the structural stop). The
        # channel's ratcheting stop and its exits are drawn under their own key and words: display only.
        for x in bars:
            x["channel_stop"] = x.pop("stop")
        for m in markers:
            if m["kind"] == C.EXIT:
                m["display"] = CHANNEL_DISPLAY_ONLY
        lv = levels or {}
        header.update(stop=_r(lv.get("stop")), dist_to_stop_pct=_r(_dist(rows[-1]["close"], lv.get("stop"))),
                      channel_status=header.pop("status"), status=lv.get("state"), channel_role=CAND.CHANNEL_NOT_THE_STOP,
                      stop_source=lv.get("stop_source"), channel_stop=st["stop_next_session"],
                      channel_stop_role=CHANNEL_DISPLAY_ONLY)
        legend.pop("stop")
        legend.update(STOCK_LEGEND)
        lines = [("channel_stop" if k == "stop" else k) for k in lines]
    return {"symbol": symbol, "role": role, "bars": bars, "markers": markers, "header": header, "legend": legend,
            "levels": dict(levels or {}), "lines": lines, "closed_only": True}


# ── the memo ─────────────────────────────────────────────────────────────────────────────────────────────────────
_memo: Dict[tuple, dict] = {}
_lock = threading.Lock()
_build_lock = threading.Lock()


def _files_key() -> tuple:
    from sepa import deal_status as DS
    out = []
    for p in (DS.DEALS_PATH, C.MAP_PATH, CAND.DEAL_CHECKS_PATH):
        try:
            out.append(p.stat().st_mtime_ns)
        except OSError:
            out.append(None)
    return tuple(out)


def _memo_key(session: Optional[date], entry: Optional[dict]) -> tuple:
    _, SB, _, _ = _sst_modules()
    return (session.isoformat() if session else None, str(SB._scan_key()),
            (entry or {}).get("built_ts"), _files_key())


def _heavy_cached(key: tuple, fn: Callable[[], dict]) -> dict:
    with _lock:
        got = _memo.get(key)
    if got is not None:
        return got
    with _build_lock:
        with _lock:
            got = _memo.get(key)
        if got is not None:
            return got
        got = fn()
        with _lock:
            _memo.clear()
            _memo[key] = got
        return got


# ── the reply ────────────────────────────────────────────────────────────────────────────────────────────────────
def _session_of(entry: Optional[dict], now: datetime) -> Optional[date]:
    _, SB, _, _ = _sst_modules()
    if entry and entry.get("session"):
        return date.fromisoformat(str(entry["session"])[:10])
    return SB.last_session(now)


def _error(reason: str, **extra) -> dict:
    return {"state": STATE_ERROR, "view": "antonacci", "header": CAND.HEADER, "subtitle": CAND.SUBTITLE,
            "reason": reason, **extra}


def _safe(exc: BaseException) -> str:
    s = str(exc)
    if not s or "key" in s.lower() or "token" in s.lower():
        return type(exc).__name__
    return s[:200]


def build_reply(*, now: Optional[datetime] = None, industry_filter: bool = False,
                readers: Optional[Readers] = None) -> dict:
    """The body of GET /sepa/antonacci when the switch is on. Read-only."""
    B, SB, F, _ = _sst_modules()
    now = now or datetime.now(timezone.utc)
    rd = readers or default_readers()
    use_memo = readers is None
    try:
        got = rd.sst(now) or {}
    except Exception as exc:                                             # noqa: BLE001 — named in the reply
        got = {"state": STATE_ERROR, "entry": None, "reason": _safe(exc)}
    sst_state, sst_reason, entry = got.get("state") or STATE_ERROR, got.get("reason"), got.get("entry")
    if sst_state == STATE_READY and not entry:
        sst_state, sst_reason = STATE_ERROR, sst_reason or "no SEPA Short Term entry"
    session = _session_of(entry, now)
    market = rd.market()
    try:
        deal_checks = rd.deal_checks()
    except (ValueError, OSError) as exc:
        return _error(f"deal_checks.json refused: {_safe(exc)}")
    try:
        if use_memo:
            hv = _heavy_cached(_memo_key(session, entry), lambda: heavy(session=session, at=now, rd=rd))
        else:
            hv = heavy(session=session, at=now, rd=rd)
    except B.BarsUnavailable as exc:
        return _error(f"price store not readable: {_safe(exc)}")
    except (RuntimeError, ValueError) as exc:
        return _error(_safe(exc))
    served = None
    if sst_state == STATE_READY:
        try:
            served = rd.serve(entry, regime=market.get("state"), switches=all_switches_off(), now=now,
                              deals_doc=rd.deals_doc)
        except Exception as exc:                                         # noqa: BLE001 — named in the reply
            sst_state, sst_reason = STATE_ERROR, _safe(exc)
    spy_bill = rd.spy_bill(hv["spy_series"], hv["bill"])
    board = CAND.assemble(hv["view"], served, sst_state=sst_state, sst_reason=sst_reason, market=market,
                          spy_bill=spy_bill, deal_checks=deal_checks, at=now, industry_filter=industry_filter)
    charts: Dict[str, dict] = {}
    for ind in list(board["industries"]) + list(board.get("industries_unverified_in_trend") or []):
        e = ind["etf"]
        ch = chart(e, hv["frames"].get(e), hv["sessions"], role="etf", mom_12_1=ind.get("mom_12_1"))
        if ch is not None:
            charts[e] = ch
    for c in board["cards"]:
        ch = chart(c["symbol"], hv["frames"].get(c["symbol"]), hv["sessions"], role="stock",
                   levels={"pivot": c["pivot"], "stop": c["stop"], "stop_source": "SEPA Short Term structural stop",
                           "state": c["state"]},
                   mom_12_1=c["mom_12_1"])
        if ch is not None:
            charts[c["symbol"]] = ch
    view = hv["view"]
    return {"state": STATE_READY, "view": "antonacci", "header": CAND.HEADER, "subtitle": CAND.SUBTITLE,
            "as_of": view["session"], "calendar_source": view["calendar_source"], "basis": BASIS,
            "basis_text": BASIS_TEXT, "rules_version": C.rules_version(BASIS),
            "built_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "reads": {"spy_vs_bill": spy_bill, "house_market": market},
            "bill": view["bill"], "spy": view["spy"], "splits_reason": view.get("splits_reason"),
            "sst": {"state": sst_state, "reason": sst_reason, "as_of": (entry or {}).get("as_of"),
                    "switches": "all off", "regime_passed": market.get("state")},
            **board, "charts": charts,
            "info": {"rules": "Zarattini & Antonacci, close-based Keltner(20)/Donchian(20) entry, Keltner(40)/"
                              "Donchian(40) ratcheting stop, closed daily bars (Eq 3-7, 11, 12; p7-10)",
                     "caveat": PAPER_CAVEAT, "paper_scope": "Paper results apply to the paper's own 31 ETFs only.",
                     "volume": "no volume gate: recorded only", "stockbee": "raw fields; scores are house data",
                     "industry_filter": "off by default; when on a stock must also beat its industry ETF"}}


__all__ = ["build_reply", "heavy", "chart", "calendar", "Readers", "default_readers", "all_switches_off", "LEGEND",
           "STOCK_LEGEND", "CHANNEL_DISPLAY_ONLY", "stored_bill",
           "SPY", "BASIS", "PAPER_CAVEAT"]
