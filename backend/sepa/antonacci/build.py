"""Antonacci tab: the build (spec antonacci 2026-12-24 §3.5, §12, WP-I). Behind `ANTONACCI_ON` (False); the route checks
the switch before anything here is imported.

READS ONLY. No fetch, no write, no Mongo write, no file write, no cron. Every reader is named and injectable:
  * SEPA Short Term's memo entry through `sepa.short_term.build.cached_or_warm` and its `serve(entry, regime=<house
    market state>, switches=ALL OFF)`: no detector runs twice and this package defines no pivot, stop or setup
    (spec §3.3 C20: SST's own hidden filters are switched off here; RS is shown, $20M is applied by eligibility).
  * the latest scan through `scanner.load_latest_shared` (the read SST already does; never mutated) for the
    industry / sector label, the Stockbee fields and the scan's volume read;
  * `price_cache` through `sepa.short_term.bars.load` + `closed` (one find for the mapped ETFs, SPY and the funds of
    the display-only "Trending funds" list (`fund_ranking`, 2026-12-25: nothing else here reads it), one for the
    stocks of qualifying industries); splits on file through `sepa.dual_momentum.read_splits` (ONE find; refix
    2026-12-25: its rows carry the evidence of which days were read, which the fail-closed shared judge needs. SST's
    plain `load_splits` carries none, so under R2 every name would read blocked splits_not_read);
  * the watch-only "Top 10 to watch" list (`top_watch`, 2026-12-25) rides the same memo, scan parse and SST entry: one
    more find, for the stocks of its trending groups that the board did not read already;
    its Daily EMA 9 / 21 columns (`ema_columns`, 2026-12-28, display only) are added after the list is built and
    ordered, from the frames the memo already holds: no read of their own;
  * the house market state through `market.house_market_state` (no fetch: spec §3.5);
  * the Treasury bill: NOT LOADED by default, the same as DM v2 (`dual_momentum.compute(bill=None)`). Nothing writes
    the `antonacci_inputs` rows yet (D2 waits for his approval, HC-3 / HC-11). `stored_bill()` is WP-B's reader
    (`sepa.bills.read_stored` + `bill_return` over the exact momentum window), ready to pass as `Readers.bill` when
    he turns the rows on (HIS CALL); the board reads "Treasury-bill rate not loaded" until then (spec §2.1). Never
    BIL / SGOV / SHV prices.

THE SESSION is the house calendar's. When the calendar gives none (or its read raises), nothing is read as current: no
ETF state is active, no name is judged eligible, no card (Dot R2, 2026-12-25). An SST entry's own session never stands
in for it: a stale SPY could not be seen. An entry of ANOTHER session (SST keeps serving its held one while a rebuild
runs or fails) is "SST list not ready", with both dates in the reason: no card.

ONE MEMO per (session, scan, SST entry, reviewed files, split evidence): the heavy reads (bars, channel states, 12-1, eligibility).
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
from typing import Any, Callable, Dict, List, Mapping, Optional

from sepa.antonacci import candidates as CAND
from sepa.antonacci import channel as C
from sepa.antonacci import ema_columns as EC
from sepa.antonacci import fund_ranking as FR
from sepa.antonacci import market as MK
from sepa.antonacci import momentum as M
from sepa.antonacci import top_watch as TW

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
    from sepa import dual_momentum as DM
    from sepa import eligibility as E
    return Readers(sst=lambda now: SB.cached_or_warm(now=now), serve=SB.serve, scan=SB._load_scan,
                   imap=C.load_industry_map, load=B.load, splits=DM.read_splits, market=MK.house_market_state,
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
    try:
        funds, funds_reason = FR.load_groups(), None
    except (ValueError, OSError) as exc:                                 # a display list never sinks the board
        funds, funds_reason = {}, f"fund list not read: {_safe(exc)}"
    metas = rd.load(sorted(set(etfs) | {SPY} | set(funds) | set(TW.FUNDS))) or {}
    frames: Dict[str, Any] = {s: _closed(metas.get(s)) for s in set(etfs) | {SPY}}
    sessions, cal_src = calendar(session, frames.get(SPY))
    spy = M.series_momentum(SPY, frames.get(SPY), sessions)
    etf_states = {e: C.live_state(e, frames.get(e), sessions=sessions) for e in etfs}
    etf_mom = {e: (M.series_momentum(e, frames[e], sessions) if frames.get(e) is not None else None) for e in etfs}
    # display only: its own key beside the view, so `candidates.assemble` (gates, cards, folds) never sees it
    try:
        fund_rows = FR.empty(funds_reason) if funds_reason else FR.rank(
            funds, {f: _closed(metas.get(f)) for f in funds}, sessions=sessions, session=session, spy=spy, imap=imap)
    except Exception as exc:                                             # noqa: BLE001 — named, never sinks the board
        log.warning("antonacci: fund list not ranked: %s", type(exc).__name__)
        fund_rows = FR.empty(f"fund list not ranked: {type(exc).__name__}", n=len(funds))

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
    top = _top_inputs(scan, metas, smetas, sessions=sessions, spy=spy, rd=rd)
    splits, splits_reason, splits_failed = {}, None, False
    split_syms = sorted(set(read_syms) | set(top["frames"]))
    if split_syms:
        try:
            splits = {str(k).upper(): v for k, v in (rd.splits(split_syms) or {}).items()}
        except Exception as exc:                                         # noqa: BLE001 — named, never silent
            splits, splits_failed = None, True
            splits_reason = f"splits on file not read: {type(exc).__name__}" if read_syms else None
    top["splits"] = {s: (splits or {}).get(s) for s in top["frames"]}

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
    return {"view": view, "frames": frames_kept, "sessions": sessions, "spy_series": spy, "bill": bill,
            "funds": fund_rows, "top": top, "retry": splits_failed or top["reason"] is not None}


def _top_inputs(scan: dict, metas: Mapping, smetas: Mapping, *, sessions, spy, rd: Readers) -> dict:
    """What the Top 10 list needs from the stores, for the memo: the pool rows (copies), its funds' reads, each stock's
    own read, and the closed frames of the stocks that pass it (the chart and the split check read those). One find, only
    for stocks the board did not load. A failure is named and never sinks the board."""
    out = {"rows": [{k: (r or {}).get(k) for k in ("symbol", "industry", "is_etf")}
                    for r in scan.get("all_results") or []], "funds": {}, "reads": {}, "frames": {}, "reason": None}
    try:
        out["funds"] = TW.read_funds({f: _closed(metas.get(f)) for f in TW.FUNDS}, sessions)
        names = TW.wanted(out["rows"], out["funds"], spy)
        extra = [s for s in names if s not in smetas]
        got = {**smetas, **((rd.load(extra) or {}) if extra else {})}
        for s in names:
            fr = _closed(got.get(s))
            out["reads"][s] = TW.own_read(s, fr, sessions=sessions, spy=spy)
            if out["reads"][s][1] is None:
                out["frames"][s] = fr
    except Exception as exc:                                             # noqa: BLE001 — named, never sinks the board
        log.warning("antonacci: top 10 not read: %s", type(exc).__name__)
        out.update(reads={}, frames={}, reason=type(exc).__name__)
    return out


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
# Refix 2026-12-25 (P5): the violet line's legend entry opens with its name, "channel stop (display only)".
CHANNEL_STOP_LEGEND_NAME = "channel stop (display only)"
STOCK_LEGEND = {
    "channel_stop": (f"{CHANNEL_STOP_LEGEND_NAME}: the channel's ratcheting stop (Eq 12), {CHANNEL_DISPLAY_ONLY}: "
                     "NOT the trade stop; drawn only while the channel's trend holds"),
    "sst_stop": "SEPA Short Term structural stop: the trade stop",
    "markers": (f"entry = close at or above yesterday's upper band; exit = close below the channel stop "
                f"({CHANNEL_DISPLAY_ONLY})"),
}


def chart(symbol: str, frame, sessions, *, role: str, levels: Optional[dict] = None,
          mom_12_1: Optional[float] = None) -> Optional[dict]:
    """12 months of closed daily bars with the channel series the rule uses, markers and the header facts. EMA 9 / 21 / 50
    of the same closed bars ride on their own key, `ema_overlay` (`_ema_curves`, 2026-12-28), display only."""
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
            "levels": dict(levels or {}), "lines": lines, "closed_only": True, **_ema_curves(symbol, frame, bars)}


def _ema_curves(symbol: str, frame, bars: List[dict]) -> dict:
    """{"ema_overlay": [...]} over the FULL closed daily frame in hand, joined to the drawn bars by day; {} when it was
    not tried. A missing close anywhere in the frame -> [] (tried, none), by the Daily EMA columns' own price check: an
    average is never carried across the hole, so the chart and the column agree. Display only: no line, rule, level or
    marker of this chart reads it, and it reads nothing of its own."""
    from chart_maps import ema_overlay as EO
    if any(EC._price(x) is None for x in frame["close"].tolist()):
        return {EO.KEY: []}
    scratch = {"symbol": symbol, "bars": [{"t": b["d"]} for b in bars]}
    EO.attach(scratch, frame)
    return {EO.KEY: scratch[EO.KEY]} if EO.KEY in scratch else {}


# ── the memo ─────────────────────────────────────────────────────────────────────────────────────────────────────
_memo: Dict[tuple, dict] = {}
_lock = threading.Lock()
_build_lock = threading.Lock()


def _files_key() -> tuple:
    from sepa import deal_status as DS
    out = []
    for p in (DS.DEALS_PATH, C.MAP_PATH, CAND.DEAL_CHECKS_PATH, FR.FUNDS_PATH):
        try:
            out.append(p.stat().st_mtime_ns)
        except OSError:
            out.append(None)
    return tuple(out)


def _splits_key():
    """The digest of all stored split evidence (`sepa.dual_momentum.splits_stamp`); None when it cannot be read."""
    from sepa import dual_momentum as DM
    try:
        return DM.splits_stamp()[-1]
    except Exception as exc:                                             # noqa: BLE001 — the build names the failed read
        log.warning("antonacci: split evidence stamp unreadable: %s", type(exc).__name__)
        return None


def _memo_key(session: Optional[date], entry: Optional[dict]) -> tuple:
    _, SB, _, _ = _sst_modules()
    return (session.isoformat() if session else None, str(SB._scan_key()),
            (entry or {}).get("built_ts"), _files_key(), _splits_key())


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
        if (got.get("view") or {}).get("splits_reason") or got.get("retry"):
            return got                                                   # a failed read is never kept
        with _lock:
            _memo.clear()
            _memo[key] = got
        return got


# ── the reply ────────────────────────────────────────────────────────────────────────────────────────────────────
def _session_of(now: datetime) -> Optional[date]:
    """The house calendar's last session, always; None when it cannot say. Never the SST entry's own."""
    from sepa import dual_momentum as DM
    return DM.session_or_none(now)


SST_OTHER_SESSION_TEXT = "it was built for session {got}, the last session is {want}"


def _entry_session_reason(entry: Mapping, session: Optional[date]) -> Optional[str]:
    """Why the SST entry is not the calendar session's list (another session, or none named); None = it is. With no
    calendar session there is nothing to compare: the board then reads session_not_read."""
    if session is None:
        return None
    got = str(entry.get("session") or "")[:10]
    want = session.isoformat()
    return None if got == want else SST_OTHER_SESSION_TEXT.format(got=got or "not known", want=want)


def _error(reason: str, **extra) -> dict:
    return {"state": STATE_ERROR, "view": "antonacci", "header": CAND.HEADER, "subtitle": CAND.SUBTITLE,
            "reason": reason, **extra}


def _safe(exc: BaseException) -> str:
    s = str(exc)
    if not s or "key" in s.lower() or "token" in s.lower():
        return type(exc).__name__
    return s[:200]


def _reads(now: datetime, readers: Optional[Readers]) -> dict:
    """Everything the board and the Top 10 list are made from: {error} or {rd, session, entry, sst_state, sst_reason,
    market, deal_checks, hv (the memo), served}."""
    B, _, _, _ = _sst_modules()
    rd = readers or default_readers()
    use_memo = readers is None
    try:
        got = rd.sst(now) or {}
    except Exception as exc:                                             # noqa: BLE001 — named in the reply
        got = {"state": STATE_ERROR, "entry": None, "reason": _safe(exc)}
    sst_state, sst_reason, entry = got.get("state") or STATE_ERROR, got.get("reason"), got.get("entry")
    if sst_state == STATE_READY and not entry:
        sst_state, sst_reason = STATE_ERROR, sst_reason or "no SEPA Short Term entry"
    session = _session_of(now)
    if sst_state == STATE_READY:
        other = _entry_session_reason(entry, session)
        if other:                                                        # its rows are another day's: not this board's
            sst_state, sst_reason = STATE_ERROR, other
    market = rd.market()
    try:
        deal_checks = rd.deal_checks()
    except (ValueError, OSError) as exc:
        return {"error": _error(f"deal_checks.json refused: {_safe(exc)}")}
    try:
        if use_memo:
            hv = _heavy_cached(_memo_key(session, entry), lambda: heavy(session=session, at=now, rd=rd))
        else:
            hv = heavy(session=session, at=now, rd=rd)
    except B.BarsUnavailable as exc:
        return {"error": _error(f"price store not readable: {_safe(exc)}")}
    except (RuntimeError, ValueError) as exc:
        return {"error": _error(_safe(exc))}
    served = None
    if sst_state == STATE_READY:
        try:
            served = rd.serve(entry, regime=market.get("state"), switches=all_switches_off(), now=now,
                              deals_doc=rd.deals_doc)
        except Exception as exc:                                         # noqa: BLE001 — named in the reply
            sst_state, sst_reason = STATE_ERROR, _safe(exc)
    return {"error": None, "rd": rd, "session": session, "entry": entry, "sst_state": sst_state,
            "sst_reason": sst_reason, "market": market, "deal_checks": deal_checks, "hv": hv, "served": served}


def _split_proof(got: Mapping, now: datetime) -> Callable[[str], bool]:
    """True only when the shared judge finds every split day of the name's 12 months read and no split problem in its
    bars. No proof file set (the live app), an unread store or an unclear answer = not proven."""
    from sepa import eligibility as E
    rd, top = got["rd"], got["hv"]["top"]
    judge = rd.judge or E.judge

    def proven(sym: str) -> bool:
        rows = (top.get("splits") or {}).get(sym)
        if rows is None:
            return False
        facts = {"session": got["session"], "splits": rows}
        if rd.deals_doc is not None:
            facts["deals_doc"] = rd.deals_doc
        checks = (judge(sym, top["frames"].get(sym), facts, now) or {}).get("checks") or {}
        read, price = checks.get(E.SPLITS_NOT_READ) or {}, checks.get(E.SPLIT) or {}
        return all(c.get("known") is True and c.get("blocks") is False for c in (read, price)) \
            and not price.get("possible")
    return proven


def _split_check(got: Mapping, now: datetime) -> Callable[[str], Optional[dict]]:
    """The shared judge's own split check (`checks["split"]`) of one listed name, over the memo's frame and split rows.
    For the display-only EMA columns: what it found, not whether every split day was read (`_split_proof` is that)."""
    from sepa import eligibility as E
    rd, top = got["rd"], got["hv"]["top"]
    judge = rd.judge or E.judge

    def check(sym: str) -> Optional[dict]:
        facts: Dict[str, Any] = {"session": got["session"]}
        rows = (top.get("splits") or {}).get(sym)
        if rows is not None:
            facts["splits"] = rows
        if rd.deals_doc is not None:
            facts["deals_doc"] = rd.deals_doc
        return ((judge(sym, top["frames"].get(sym), facts, now) or {}).get("checks") or {}).get(E.SPLIT)
    return check


def _top_watch(got: Mapping, now: datetime) -> dict:
    """The Top 10 block (`top_watch.build`) from the same reads. WATCH ONLY: no card, gate or fold sees it. A failure is
    its own named empty list."""
    session, market, hv = got["session"], got["market"], got["hv"]
    top = hv["top"]
    try:
        if top["reason"]:
            raise RuntimeError(top["reason"])
        reason = got["sst_reason"] or (None if got["sst_state"] == STATE_ERROR else "still building")
        return TW.build(scan_rows=top["rows"], session=session, sessions=hv["sessions"], spy=hv["spy_series"],
                        funds=top["funds"], reads=top["reads"], market=market, deal_checks=got["deal_checks"], at=now,
                        sst_rows=None if got["served"] is None else CAND.sst_rows_by_symbol(got["served"]),
                        sst_reason=reason, split_proof=_split_proof(got, now))
    except Exception as exc:                                             # noqa: BLE001 — named, never sinks the board
        log.warning("antonacci: top 10 not built: %s", _safe(exc))
        return TW.empty(TW.NOT_BUILT.format(why=top["reason"] or type(exc).__name__), session=session, market=market)


def build_reply(*, now: Optional[datetime] = None, industry_filter: bool = False,
                readers: Optional[Readers] = None) -> dict:
    """The body of GET /sepa/antonacci when the switch is on. Read-only."""
    now = now or datetime.now(timezone.utc)
    got = _reads(now, readers)
    if got["error"]:
        return got["error"]
    rd, hv, served, market, deal_checks, entry = (got[k] for k in ("rd", "hv", "served", "market", "deal_checks",
                                                                   "entry"))
    sst_state, sst_reason = got["sst_state"], got["sst_reason"]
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
            **board, "charts": charts, "funds": copy.deepcopy(hv["funds"]),
            "top_watch": EC.attach(_top_watch(got, now), hv["top"]["frames"], session=got["session"],
                                   split_of=_split_check(got, now)),
            "info": {"rules": "Zarattini & Antonacci, close-based Keltner(20)/Donchian(20) entry, Keltner(40)/"
                              "Donchian(40) ratcheting stop, closed daily bars (Eq 3-7, 11, 12; p7-10)",
                     "caveat": PAPER_CAVEAT, "paper_scope": "Paper results apply to the paper's own 31 ETFs only.",
                     "volume": "no volume gate: recorded only", "stockbee": "raw fields; scores are house data",
                     "industry_filter": "off by default; when on a stock must also beat its industry ETF"}}


# ── one fund's chart (2026-12-25, the "Trending funds" list) ──────────────────────────────────────────────────────
def fund_chart_reply(symbol: str, *, now: Optional[datetime] = None, readers: Optional[Readers] = None) -> dict:
    """The body of GET /sepa/antonacci/fund/{symbol} when the switch is on: the same daily chart the industry rows open.
    Read lazily (only when a fund row is tapped), so the board reply does not carry it. Only a symbol of
    `fund_groups.json`; any other is a named refusal and reads nothing. One cached find (the fund and SPY). Read-only."""
    B, _, _, _ = _sst_modules()
    now = now or datetime.now(timezone.utc)
    sym = str(symbol or "").strip().upper()
    try:
        fund = FR.load_groups().get(sym)
    except (ValueError, OSError) as exc:
        return {"state": STATE_ERROR, "symbol": sym, "reason": f"fund list not read: {_safe(exc)}"}
    if fund is None:
        return {"state": "not_in_list", "symbol": sym, "text": FR.NOT_IN_LIST_TEXT.format(sym=sym or "?")}
    session = _session_of(now)
    if session is None:
        return {"state": "no_chart", "symbol": sym, "text": f"No chart: {FR.SESSION_NOT_KNOWN}."}
    rd = readers or default_readers()
    try:
        metas = rd.load(sorted({sym, SPY})) or {}
    except B.BarsUnavailable as exc:
        return {"state": STATE_ERROR, "symbol": sym, "reason": f"price store not readable: {_safe(exc)}"}
    frame = _closed(metas.get(sym))
    sessions, _ = calendar(session, _closed(metas.get(SPY)))
    ch = None if frame is None else chart(sym, frame, sessions, role="etf",
                                          mom_12_1=M.series_momentum(sym, frame, sessions).mom_12_1)
    if ch is None:
        return {"state": "no_chart", "symbol": sym, "text": FR.NO_BARS_TEXT.format(sym=sym)}
    return {"state": STATE_READY, **fund, "as_of": session.isoformat(), "text": FR.TEXT, "chart": ch}


# ── one Top 10 stock's chart (2026-12-25, S2-2) ───────────────────────────────────────────────────────────────────
def stock_chart_reply(symbol: str, *, now: Optional[datetime] = None, readers: Optional[Readers] = None) -> dict:
    """The body of GET /sepa/antonacci/stock/{symbol} when the switch is on: a card's own daily chart (`chart`, role
    stock: channel lines, the buy level, SEPA Short Term's stop) for ONE row of the current Top 10 list. Lazy, daily bars
    only, from the board's memo. Any other symbol is a named refusal; a list that could not be built is an error with its
    reason. The header says the row's own tag, never more."""
    now = now or datetime.now(timezone.utc)
    sym = str(symbol or "").strip().upper()
    got = _reads(now, readers)
    if got["error"]:
        return {"state": STATE_ERROR, "symbol": sym, "reason": got["error"]["reason"]}
    top = _top_watch(got, now)
    if top["reason"] not in (None, TW.NONE_LEFT):                        # no list to look in: say why, never "not on it"
        return {"state": STATE_ERROR, "symbol": sym, "reason": top["reason"]}
    row = next((r for r in top["rows"] if r["symbol"] == sym), None)
    if row is None:
        return {"state": "not_in_list", "symbol": sym, "text": TW.NOT_LISTED_TEXT.format(sym=sym or "?")}
    ch = chart(sym, got["hv"]["top"]["frames"].get(sym), got["hv"]["sessions"], role="stock", mom_12_1=row["mom_12_1"],
               levels={"pivot": row["buy_above"], "stop": row["stop"], "state": row["tag"],
                       "stop_source": "SEPA Short Term structural stop"})
    if ch is None:
        return {"state": "no_chart", "symbol": sym, "text": TW.NO_CHART_TEXT.format(sym=sym)}
    return {"state": STATE_READY, "symbol": sym, "as_of": top["as_of"], "text": TW.FOOTER, "chart": ch}


# ── the timing tab (P5, 2026-12-25) ──────────────────────────────────────────────────────────────────────────────
# His pick for the swing cards: "Strategy frame + timing tab". The daily channel chart stays the card's main tab; a
# second tab shows one session of 5-minute bars from 04:00 ET for TIMING ONLY. Every level on it (the pivot, SST's
# structural stop, the channel stop) is COPIED from the daily card's own chart in the same build: the 5-minute chart
# makes no signal, no level and no stop. Read lazily (GET /sepa/antonacci/timing/{symbol}, only when the tab opens), one
# symbol per request, through the Watch's own 5-minute reader (`chart_maps.gajjala.bars.frames_for` with the Watch's
# 5-minute rule, `bars.tile_payload`) on the Watch's 04:00 ET axis (`timing_axis`, below). No cache write ever: a past
# session is a cached read only (`daytrading.data._mongo_get_day`, never a fetch, so never the loader's cache write);
# the live session is the loader's own one-day fetch (`_fetch_massive_minute`), which writes nothing.
#
# Refix 2026-12-25 (source guard): the Watch's axis lives in `chart_maps.gajjala_watch.build`, whose imports load the
# Gajjala alert sender and, through it, the broker. This package loads no broker, push or lane module, so the axis is
# the small pure helper below over the same clean pieces (the house calendar `catalysts.medical.reaction.rth_close_time`,
# `supply_demand.timeframes.HALF_DAYS`, `daytrading.data`'s session times, `chart_maps.support`'s served session words);
# a test pins it equal to `gajjala_watch.build.axis` / `axis_end` on a full day, a half day and an after-hours day.
TIMING_FRAME = "5m"
LEVELS_SOURCE = "copied from the daily (swing) frame"
TIMING_ONLY = ("Timing only: 5-minute bars from 04:00 ET. The pivot and stops are the daily (swing) frame's, copied; "
               "this chart makes no signal, no level and no stop.")
NOT_A_CARD_TEXT = "{sym} is not a swing card on the board now: no timing chart."
# Refix 2026-12-25: names the session the tab shows (the last one tried: its fallback, a cache read) and says the
# cache holds no bars for it. Never an empty chart, never a fetch for a past day.
NO_BARS_TEXT = ("The 5-minute cache holds no bars for {sym} on {session} (for example a holiday, or before 04:00 ET). "
                "Sessions tried: {tried}. No timing chart.")
FAILED_TEXT = "5-minute bars for {sym} could not be read (sessions tried: {tried}). No timing chart."
# == chart_maps.gajjala.alerts.HALF_DAY_AH_CLOSE (pinned by a test): the extended session's end on a half day. Not
# imported: that module is an alert sender and loads the broker (see above). Display only: the axis end, never a gate.
HALF_DAY_EXT_CLOSE = (17, 0)


def _et():
    from zoneinfo import ZoneInfo
    return ZoneInfo("America/New_York")


def _session_day(session) -> date:
    return session if isinstance(session, date) and not isinstance(session, datetime) else \
        date.fromisoformat(str(session)[:10])


def _at_et(session, t) -> datetime:
    return datetime.combine(_session_day(session), t, tzinfo=_et())


def _bar_close_et(stamp) -> Optional[datetime]:
    """An ET bar stamp ("YYYY-MM-DD HH:MM" = the bar's CLOSE) or a datetime -> an aware ET datetime."""
    if isinstance(stamp, datetime):
        return stamp.replace(tzinfo=_et()) if stamp.tzinfo is None else stamp.astimezone(_et())
    if isinstance(stamp, str) and len(stamp) >= 16:
        try:
            return datetime.strptime(stamp[:16], "%Y-%m-%d %H:%M").replace(tzinfo=_et())
        except ValueError:
            return None
    return None


def _closes(session) -> tuple:
    """(regular close, extended close) of `session` as ET times: half days per the house table."""
    from datetime import time as dtime

    from catalysts.medical.reaction import rth_close_time
    from daytrading.data import ET_AFTERHOURS_CLOSE
    from supply_demand.timeframes import HALF_DAYS
    d = _session_day(session)
    return rth_close_time(d), (dtime(*HALF_DAY_EXT_CLOSE) if d.isoformat() in HALF_DAYS else ET_AFTERHOURS_CLOSE)


def timing_axis_end(session, bars):
    """The axis end: the regular close unless a served bar closes after it (then the extended close)."""
    rth, ext = _closes(session)
    cut = _at_et(session, rth)
    for b in bars or []:
        t = _bar_close_et(b.get("t") if isinstance(b, dict) else b)
        if t is not None and t > cut:
            return ext
    return rth


def timing_frame_min(tf: str) -> int:
    import pandas as pd

    from chart_maps.gajjala_watch import constants as WC
    return int(pd.Timedelta(dict(WC.FRAMES)[tf]).total_seconds() // 60)


def timing_axis(session, frame_min: int, bars, end) -> dict:
    """The 04:00 ET axis of the timing chart (display only): `slots` = (end - 04:00) / frame_min; a bar's slot = (its
    close - frame_min - 04:00) / frame_min; pre-market shaded [04:00, 09:30); after-hours shaded [regular close, end)
    when `end` is the extended close; hourly ticks from 04:00. Same output as the Watch's `gajjala_watch.build.axis`."""
    from datetime import timedelta

    from chart_maps.support import _SESSION_FLAG
    from daytrading.data import ET_PREMARKET_OPEN, ET_RTH_OPEN
    fm = max(1, int(frame_min))
    start = _at_et(session, ET_PREMARKET_OPEN)
    stop = _at_et(session, end)

    def slot(t: datetime) -> int:
        return int((t - start).total_seconds() // 60) // fm

    slots = slot(stop)
    xs = []
    for b in bars or []:
        close = _bar_close_et(b.get("t") if isinstance(b, dict) else None)
        xs.append(slot(close - timedelta(minutes=fm)) if close is not None else None)
    rth, ext = _closes(session)
    shade = [{"from_slot": 0, "to_slot": slot(_at_et(session, ET_RTH_OPEN)), "kind": _SESSION_FLAG["premarket"]}]
    if end == ext and ext != rth:
        shade.append({"from_slot": slot(_at_et(session, rth)), "to_slot": slots, "kind": _SESSION_FLAG["afterhours"]})
    ticks = []
    h = start
    while h <= stop:
        ticks.append({"slot": slot(h), "label": h.strftime("%H:%M")})
        h += timedelta(hours=1)
    return {"from_et": start.strftime("%H:%M"), "to_et": stop.strftime("%H:%M"), "slots": slots, "x": xs,
            "shade": shade, "ticks": ticks, "start_epoch": start.timestamp(), "frame_min": fm}


def daily_channel_stop_in_force(chart_obj: Optional[Mapping]) -> Optional[float]:
    """The value the daily chart's violet step line ENDS on: the last daily bar's `channel_stop` while that bar is in
    trend (the chart draws the step only on in-trend bars), else None. This is the stop in force on the last closed bar
    (Eq 12 with the bands of the bar before), not the header's `stop_next_session`. Pure; computes nothing."""
    bars = (chart_obj or {}).get("bars") or []
    last = bars[-1] if bars and isinstance(bars[-1], Mapping) else {}
    return _f(last.get("channel_stop")) if last.get("in_trend") is True else None


def timing_levels(board: Mapping, symbol: str) -> Optional[dict]:
    """The daily card's levels, copied: the card chart's served `levels` (pivot, SST structural stop, its source and
    the card state) and the channel stop exactly as the daily chart's step line ends (`daily_channel_stop_in_force`,
    refix 2026-12-25: it was the header's next-session value), labelled "channel stop (display only)". None when
    `symbol` is not a card or has no daily chart. Pure; never computes a level."""
    sym = str(symbol or "").strip().upper()
    if not sym or not any(c.get("symbol") == sym for c in board.get("cards") or []):
        return None
    ch = (board.get("charts") or {}).get(sym)
    if not isinstance(ch, Mapping):
        return None
    h = ch.get("header") or {}
    return {**copy.deepcopy(dict(ch.get("levels") or {})),
            "channel_stop": daily_channel_stop_in_force(ch), "channel_stop_label": CHANNEL_STOP_LEGEND_NAME,
            "channel_status": h.get("channel_status"), "channel_stop_role": h.get("channel_stop_role")}


def _minute_loader(live_day: date) -> Callable[..., Any]:
    """The Watch loader's call shape (`load(sym, day, force=..., include_premarket=..., include_afterhours=...)`),
    WITHOUT its cache write: `live_day` (the ET session of the request) is the loader's own one-day fetch, which never
    writes; any other day is the minute cache's read only, never a fetch."""
    def load(sym, day, force=False, include_premarket=True, include_afterhours=False):
        from daytrading import data as DD
        if day == live_day:
            df = DD._fetch_massive_minute(sym, day, day)
        else:
            df = DD._mongo_get_day(sym, day)
        if df is None or df.empty:
            return None
        return DD._filter_sessions(df, include_premarket, include_afterhours)
    return load


def _timing_sessions(now: datetime) -> List[date]:
    """The live ET session (a market day, from 04:00 ET) then the market day before it."""
    from catalysts.medical.reaction import is_market_day, prev_market_day
    from daytrading.data import ET_PREMARKET_OPEN
    et = now.astimezone(_et())
    d = et.date()
    out = [d] if (is_market_day(d) and et.time() >= ET_PREMARKET_OPEN) else []
    out.append(prev_market_day(d))
    return out


def _timing_emas(f) -> dict:
    """{"ema_overlay": [...]}: EMA 9 / 21 / 50 over every closed 5-minute bar in hand (the prior session, then the one
    drawn), cut to the drawn session. [] = none could be computed; {} = it failed and the bars are served without it.
    Display only, no read of its own."""
    try:
        from chart_maps import ema_overlay as EO
        out: List[dict] = []
        for tone, label, _period, _kind in EO.SPECS:
            out += EO.from_closes(f.c, f.today.start, f.today.stop, label=label, tones=(tone,))
        return {EO.KEY: out}
    except Exception as exc:                                     # noqa: BLE001 — named, the bars are still served
        log.warning("antonacci: timing EMAs not made: %s", type(exc).__name__)
        return {}


def timing_bars(symbol: str, *, now: datetime, load_day: Optional[Callable[..., Any]] = None,
                sessions: Optional[List[date]] = None) -> dict:
    """{"state": ready | no_bars | failed, "session", "bars", "axis", "tried"} for ONE symbol: the first session of
    `sessions` with a closed 5-minute bar. Bars carry no curve, no marker and no volume average; a ready reply also holds
    `ema_overlay` (`_timing_emas`)."""
    from chart_maps.gajjala import bars as GB
    from chart_maps.gajjala_watch import constants as WC
    rule = ((TIMING_FRAME, dict(WC.FRAMES)[TIMING_FRAME]),)
    sess = list(sessions) if sessions is not None else _timing_sessions(now)
    load = load_day or _minute_loader(now.astimezone(_et()).date())
    tried, failed = [], False
    for d in sess:
        tried.append(d.isoformat())
        per: Dict[str, dict] = {}
        got = GB.frames_for([symbol], d, now, load_day=load, workers=1, rules=rule, per_name=per)
        fr = got.get(symbol)
        if fr is None:
            failed = failed or (per.get(symbol) or {}).get("status") == "failed"
            continue
        bars = GB.tile_payload(fr, TIMING_FRAME, max_bars=None)["bars"]
        if not bars:
            continue
        fm = timing_frame_min(TIMING_FRAME)
        ax = timing_axis(fr.session, fm, bars, timing_axis_end(fr.session, bars))
        return {"state": "ready", "session": fr.session, "bars": bars, "axis": ax, "frame_min": fm, "tried": tried,
                **_timing_emas(fr.frame(TIMING_FRAME))}
    return {"state": "failed" if failed else "no_bars", "session": None, "bars": [], "axis": None, "tried": tried}


def timing_reply(symbol: str, *, now: Optional[datetime] = None, readers: Optional[Readers] = None,
                 load_day: Optional[Callable[..., Any]] = None, sessions: Optional[List[date]] = None,
                 industry_filter: bool = False) -> dict:
    """The body of GET /sepa/antonacci/timing/{symbol} when the switch is on. Read-only. The board first (the memo:
    the daily card's levels), built with the CALLER's `industry_filter` (refix 2026-12-25: a card shown with the filter
    on finds its own timing); a symbol that is not a card reads no bar."""
    now = now or datetime.now(timezone.utc)
    sym = str(symbol or "").strip().upper()
    board = build_reply(now=now, readers=readers, industry_filter=bool(industry_filter))
    if board.get("state") != STATE_READY:
        return {"state": STATE_ERROR, "symbol": sym, "reason": board.get("reason") or "the board did not build"}
    lv = timing_levels(board, sym)
    base = {"symbol": sym, "frame": TIMING_FRAME, "role": "timing only", "words": TIMING_ONLY,
            "levels_source": LEVELS_SOURCE, "daily_as_of": board.get("as_of"),
            "industry_filter": bool(industry_filter)}
    if lv is None:
        return {**base, "state": "not_a_card", "text": NOT_A_CARD_TEXT.format(sym=sym or "?")}
    tb = timing_bars(sym, now=now, load_day=load_day, sessions=sessions)
    tried = ", ".join(tb["tried"]) or "none"
    if tb["state"] != "ready":
        shown = tb["tried"][-1] if tb["tried"] else None
        text = (FAILED_TEXT.format(sym=sym, tried=tried) if tb["state"] == "failed"
                else NO_BARS_TEXT.format(sym=sym, session=shown or "no session", tried=tried))
        return {**base, "state": "no_bars", "reason": tb["state"], "session": shown, "text": text, "levels": lv,
                "tried": tb["tried"]}
    return {**base, "state": STATE_READY, "session": tb["session"], "from_et": tb["axis"]["from_et"],
            "frame_min": tb["frame_min"], "bars": tb["bars"], "axis": tb["axis"], "levels": lv, "tried": tb["tried"],
            **({"ema_overlay": tb["ema_overlay"]} if "ema_overlay" in tb else {})}


__all__ = ["build_reply", "heavy", "chart", "calendar", "Readers", "default_readers", "all_switches_off", "LEGEND",
           "STOCK_LEGEND", "CHANNEL_DISPLAY_ONLY", "CHANNEL_STOP_LEGEND_NAME", "stored_bill",
           "SPY", "BASIS", "PAPER_CAVEAT", "fund_chart_reply", "stock_chart_reply", "timing_reply", "timing_bars", "timing_levels", "TIMING_FRAME",
           "LEVELS_SOURCE", "TIMING_ONLY", "NOT_A_CARD_TEXT", "NO_BARS_TEXT", "FAILED_TEXT", "timing_axis",
           "timing_axis_end", "timing_frame_min", "daily_channel_stop_in_force", "HALF_DAY_EXT_CLOSE"]
