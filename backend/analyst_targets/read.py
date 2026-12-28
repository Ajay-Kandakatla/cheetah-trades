"""🔭 Analyst targets — the reader (spec analyst-targets rev 4, §3.2; 2026-12-27).

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet?"

FINDS ONLY. Every read goes through the read-only handle of `mcp_rs.db` (a write or an index call on it raises), and
nothing here can start a provider read: no Yahoo, no Finnhub, no price fetch. Display only: no gate, rank, alert or order
reads this.

One block per name, built from what is already on file:
  - `analyst_pulse`          the target copy, the broker actions, the EPS-estimate count (Yahoo via yfinance)
  - `stock_analysis_cache`   the app's own consensus rating (Finnhub counts)
  - `si_share_basis.splits`  the split record
  - `price_cache`            our stored daily closes
and, for the tab only (`with_context=True`): market cap, the board metrics (share count, cash flow, debt), the latest scan's
name / dollar volume / ADR / sales mark, the research cache's sales and ADR figures, and wider reads of the split record's doc
(its SEC filing list) and of the bars (high and low).

The tab also judges the 📏 High ADR names we hold no target copy for (follow-up spec 2026-12-27 §3.4): `blocks_for(None,
with_context=True)` adds a block for each, with `on_file` False. Every count, band and list of names on file must leave them
out.

A store that cannot be read raises `StoreDown`. It is never turned into "no analyst data".
All target math and words are `sepa/analyst_targets.py`; all sales words are `analyst_targets/sales.py`.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

import pandas as pd

from catalysts.medical.reaction import is_market_day, prev_market_day
from mcp_rs import bars_ro
from mcp_rs.db import Accessor
from sepa import adr
from sepa import analyst_targets as T
from sepa import board_metrics, prices, scanner
from sepa.analyst_pulse import ACTIONS_WINDOW_DAYS
from sepa.volume_movers import SHARES_COLL
from short_interest.share_basis import SB_COLL as SPLITS_COLL

from . import overlap as OVERLAP
from . import risk as RISK
from . import sales as SALES

log = logging.getLogger("analyst_targets.read")

ET = ZoneInfo("America/New_York")

PULSE_COLL = "analyst_pulse"                    # the literals the owning modules open; pinned by a source test
RATING_COLL = "stock_analysis_cache"
PRICE_COLL = "price_cache"

JUMP_RATIO = prices.SPLICE_MAX_JUMP_RATIO       # HIS CALL (provisional) — §7 #20; copy-day mismatch, live jump, price_step
CLOSE_MAX_SESSIONS_BEHIND = 1                   # HIS CALL (provisional) — §7 #23

PULSE_PROJ = {"targets": 1, "fetched_at": 1, "actions": 1, "error": 1, "n_analysts": 1, "n_analysts_source": 1}
RATING_PROJ = {"symbol": 1, "payload.analyst": 1, "cached_at": 1}
SPLIT_PROJ = {"splits": 1}
PRICE_PROJ = {"symbol": 1, "bars.date": 1, "bars.close": 1}
SHARES_PROJ = {"market_cap": 1, "as_of": 1}
METRICS_PROJ = {"shares_yoy": 1, "fetched_at": 1, "cash": 1, "debt": 1, "sector": 1, "balance_meaningful": 1,
                "capital_returns.ttm_operating_cash_flow": 1, "capital_returns.ttm_fcf": 1, "capital_returns.period_end": 1,
                "capital_returns.filing_date": 1}
TAB_SPLIT_PROJ = dict(SPLIT_PROJ, **{"sec.status": 1, "sec.since": 1, "sec.read_at": 1, "sec.filings": 1, "sec.filings_cap": 1})
TAB_PRICE_PROJ = dict(PRICE_PROJ, **{"bars.high": 1, "bars.low": 1})      # the map keeps the two narrow ones
RESEARCH_EXTRA = ("adr_baseline",)

STORE_DOWN_TEXT = "analyst data store unavailable — it cannot be read right now"

_ACC = Accessor()                               # one lazy client; a failed connect is tried again on the next read


class StoreDown(RuntimeError):
    """A store could not be read: the map answers 503, the tab serves its previous build or an error."""


def handle():
    return _ACC.read_db()


# ───────────────────────────────────────────── small helpers
def _find(db, coll: str, query: dict, proj: dict) -> list:
    try:
        return [d for d in db[coll].find(query, proj) if isinstance(d, dict)]
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("analyst targets: %s read failed: %s", coll, type(exc).__name__)
        raise StoreDown(STORE_DOWN_TEXT) from None


def _et_day(epoch: Any) -> Optional[date]:
    if isinstance(epoch, bool) or not isinstance(epoch, (int, float)) or not epoch > 0:
        return None
    try:
        return datetime.fromtimestamp(epoch, ET).date()
    except (OverflowError, ValueError, OSError):
        return None


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


# ───────────────────────────────────────────── closes
def last_session(now: datetime) -> Optional[date]:
    """The last session whose close (13:00 on a half day) plus the house settle time has passed at `now`. The same answer as
    `sepa.short_term.build.last_session`, which this package may not import; a test pins the two equal."""
    d = now.astimezone(ET).date()
    for _ in range(14):
        if is_market_day(d) and bars_ro.close_epoch(d) + bars_ro.settle_sec() <= now.timestamp():
            return d
        d -= timedelta(days=1)
    return None


def closes_of(doc: Any, session: Optional[date]) -> List[Tuple[str, float]]:
    """[(ISO day, close)] oldest first, usable closes only, nothing dated after the last closed session."""
    if session is None:
        return []
    last, out = session.isoformat(), {}
    for b in _dict(doc).get("bars") or []:
        if not isinstance(b, dict):
            continue
        c, day = b.get("close"), prices._stored_day(b)
        if day and day <= last and isinstance(c, (int, float)) and not isinstance(c, bool) and 0 < c < float("inf"):
            out[day] = float(c)
    return sorted(out.items())


def oldest_price_day(session: Optional[date]) -> Optional[str]:
    """The oldest ISO day a price may carry: CLOSE_MAX_SESSIONS_BEHIND sessions before the last closed one. The one age limit
    of the stored close and of a last trade."""
    if session is None:
        return None
    for _ in range(CLOSE_MAX_SESSIONS_BEHIND):
        session = prev_market_day(session)
    return session.isoformat()


def close_block(closes: List[Tuple[str, float]], session: Optional[date]) -> dict:
    """The last stored close and whether it may stand in for a price: `ok` when it is the last session's or at most
    CLOSE_MAX_SESSIONS_BEHIND before it, `stale` when older, `none` when nothing is stored."""
    if not closes or session is None:
        return {"state": "none", "value": None, "day": None}
    day, value = closes[-1]
    return {"state": "ok" if day >= oldest_price_day(session) else "stale", "value": value, "day": day}


def copy_day_checks(closes: List[Tuple[str, float]], copy_day: Optional[date], price_at_copy: Any) -> dict:
    """{close_on_copy_day, glitch, price_step, last_step_day} for one copy.

    The copy-day close is the last bar on or before the copy's ET day, no more than `prices.SPLICE_MAX_GAP_DAYS` before
    it. Yahoo's price in a copy taken before the close is the PREVIOUS close, so the bar before may match instead; the
    one-session moves are then read from that bar on, so the copy day's own move is never skipped.

    `price_step` is the largest move since the copy. `last_step_day` is the newest day with one over JUMP_RATIO, the copy
    day's own move always included: `T.basis` holds it against the day the split record was read, which can be the copy day."""
    out = {"close_on_copy_day": None, "glitch": False, "price_step": None, "last_step_day": None}
    if copy_day is None:
        return out
    on = [i for i, (day, _) in enumerate(closes) if day <= copy_day.isoformat()]
    if on:
        start, i = on[-1], on[-1]
        if (copy_day - date.fromisoformat(closes[i][0])).days <= prices.SPLICE_MAX_GAP_DAYS:
            out["close_on_copy_day"] = closes[i][1]
            if i > 0 and T.live_jump(price_at_copy, closes[i][1], max_jump=JUMP_RATIO) \
                    and not T.live_jump(price_at_copy, closes[i - 1][1], max_jump=JUMP_RATIO):
                out["close_on_copy_day"], start = closes[i - 1][1], i - 1
    else:
        start = 0
    seg = closes[start:]
    for (_, a), (day, b) in zip(seg, seg[1:]):
        if prices._is_scale_glitch(b, a):
            out["glitch"] = True
        elif T.live_jump(b, a, max_jump=JUMP_RATIO):
            ratio = max(a / b, b / a)
            if out["price_step"] is None or ratio >= out["price_step"]["ratio"]:
                out["price_step"] = {"ratio": ratio, "day": day}
    for (_, a), (day, b) in zip(closes[-2::-1], closes[:0:-1]):       # newest first
        if day < copy_day.isoformat():
            break
        if T.live_jump(b, a, max_jump=JUMP_RATIO):
            out["last_step_day"] = day
            break
    return out


def adr_from_bars(doc: Any, session: Optional[date]) -> dict:
    """{"value", "day"}: `sepa.adr.adr_pct` on our stored bars, or both None when they cannot answer. One bar per day, none
    after the last closed session, only the run after the newest bar without a usable high and low (so none is skipped inside
    the window), and the last one inside `oldest_price_day`. The window and the formula are that function's own."""
    none = {"value": None, "day": None}
    if session is None:
        return none
    last, days = session.isoformat(), {}
    for b in _dict(doc).get("bars") or []:
        day = prices._stored_day(b) if isinstance(b, dict) else ""
        if day and day <= last:
            days[day] = (T._pos(b.get("high")), T._pos(b.get("low")))
    run: List[tuple] = []
    for day in sorted(days, reverse=True):
        if None in days[day]:
            break
        run.append((day, *days[day]))
    if not run or run[0][0] < oldest_price_day(session):
        return none
    value = T._num(adr.adr_pct(pd.DataFrame(run[::-1], columns=["day", "high", "low"])))
    return {"value": value, "day": run[0][0]} if value is not None else none


def close_price(close: dict) -> Optional[dict]:
    """The stored close as a price, with its own day; None when it may not stand in for one."""
    if close.get("state") != "ok":
        return None
    return {"raw": close["value"], "value": T.round_price(close["value"]), "source": "stored close",
            "as_of": close["day"], "as_of_kind": "close",
            "text": "%s, close of %s" % (T.price_text(close["value"]), T._md(close["day"]))}


# ───────────────────────────────────────────── one name
def _facts(sym: str, *, pulse, rating_doc, split_doc, price_doc, session: Optional[date], today: date) -> dict:
    """Everything about a name that does not depend on which price is used. The stored error text stops here."""
    p = _dict(pulse)
    copied = p.get("fetched_at")
    copy_day = _et_day(copied)
    copy_age = (today - copy_day).days if copy_day is not None else None
    targets, failed = _dict(p.get("targets")), bool(p.get("error"))
    acts = p.get("actions") if isinstance(p.get("actions"), list) else []
    rd = _dict(rating_doc)
    rating = T.rating_block(_dict(rd.get("payload")).get("analyst"), rd.get("cached_at"), today)
    splits = _dict(split_doc).get("splits")
    actions = T.action_summary(acts, today, error=p.get("error"), copy_day=copy_day, splits=T.counted_splits(splits),
                               window_days=ACTIONS_WINDOW_DAYS)
    closes = closes_of(price_doc, session)
    has_target = T.target_state(targets, failed) == "ok"
    basis, flags = None, []
    if has_target:
        chk = copy_day_checks(closes, copy_day, targets.get("current"))
        basis = T.basis(fetched_at=copied, fetched_day=copy_day, latest_action_day=actions["latest_single_firm_day"],
                        price_at_copy=targets.get("current"), close_on_copy_day=chk["close_on_copy_day"],
                        glitch=chk["glitch"], split_doc=splits, max_jump=JUMP_RATIO, window_days=ACTIONS_WINDOW_DAYS,
                        today=today, last_step_day=chk["last_step_day"])
        flags = T.flags(basis_block=basis, price_step=chk["price_step"], copy_day=copy_day, copy_age=copy_age,
                        actions=actions, split_doc=splits, n_analysts=p.get("n_analysts"),
                        n_analysts_source=p.get("n_analysts_source"), rating=rating, window_days=ACTIONS_WINDOW_DAYS,
                        today=today)
    return {
        "symbol": sym, "name": None,
        "on_file": bool(p), "raw_targets": targets, "copy_failed": failed, "close": close_block(closes, session),
        "target": dict({k: T.round_price(targets.get(k)) for k in ("mean", "median", "low", "high")},
                       source=T.TARGET_SOURCE, fetched_day=_iso(copy_day), fetched_age_days=copy_age, provider_as_of=None,
                       provider_as_of_text=T.CONSENSUS_DATE_TEXT,
                       coverage=T.coverage(p.get("n_analysts"), p.get("n_analysts_source"))),
        "rating": rating, "actions": actions, "basis": basis, "flags": flags, "context": None, "sales": None,
        "risk": None, "high_adr": False, "etf": False,
    }


def priced(facts: dict, price: Optional[dict], *, basis: Optional[dict] = None) -> dict:
    """A NEW block = the facts + one price: state, math, band and section. `basis` replaces the stored one (the live
    price guard). No math and no band for a held-out or unpriced name."""
    b = basis if basis is not None else facts["basis"]
    raw = price["raw"] if price else None
    state = T.block_state(on_file=facts["on_file"], targets=facts["raw_targets"], error=facts["copy_failed"],
                          rating=facts["rating"], basis_block=b, price=raw)
    out = dict(facts, basis=b, price=price, state=state, math=None, raw_math=None, band=None, section=None)
    if state in ("ok", "unverified"):
        m = T.price_target_math(raw, T.usable_target(facts["raw_targets"]))
        out.update(raw_math=m, math=T.served_math(m), band=T.band_of(m["ratio"]),
                   section=T.section_of(facts["target"]["fetched_age_days"], facts["actions"]["latest_single_firm_age_days"],
                                        basis_state=b["state"], read_failed=facts["actions"]["read_failed"]))
    return out


# ───────────────────────────────────────────── the tab's context
def _add_context(out: dict, db, *, scan: dict, pulse: dict, basis_docs: dict, bars: dict, now: datetime, today: date,
                 session: Optional[date]) -> None:
    """Name, context, sales and the company facts on every block, and whether it is on the High ADR tab or an ETF."""
    syms = sorted(out)
    shares = {str(d.get("_id")): d for d in _find(db, SHARES_COLL, {"_id": {"$in": syms}}, SHARES_PROJ)}
    # `board_metrics.snapshot` answers {} for a failed read; this find raises StoreDown instead, never "not on file".
    metrics = {str(d.get("_id")): d for d in _find(
        db, board_metrics.COLL, {"_id": {"$in": syms}, "fetched_at": {"$gte": now.timestamp() - T.COPY_OLD_DAYS * 86400}},
        METRICS_PROJ)}
    try:
        docs = SALES.read_docs(db, syms, extra=RESEARCH_EXTRA)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("analyst targets: sales read failed: %s", type(exc).__name__)
        raise StoreDown(STORE_DOWN_TEXT) from None
    rows = {r["symbol"]: r for r in scan.get("all_results") or [] if isinstance(r, dict) and r.get("symbol") in out}
    high, etfs = OVERLAP.high_symbols(scan), OVERLAP.etf_symbols(scan)
    for sym, block in out.items():
        row = rows.get(sym)
        liq, sh = _dict(_dict(row).get("liquidity")), _dict(shares.get(sym))
        dil = _dict(_dict(metrics.get(sym)).get("shares_yoy"))
        cap = T._pos(sh.get("market_cap"))
        name = _dict(row).get("name")
        stored = OVERLAP.stored_adr(scan_row=row, generated_at=scan.get("generated_at"), doc=docs.get(sym), now=now)
        ours = adr_from_bars(bars.get(sym), session)
        block["name"] = name if isinstance(name, str) and name.strip() else None
        block["context"] = {
            "market_cap": cap, "market_cap_as_of": _iso(_et_day(sh.get("as_of"))) if cap is not None else None,
            "avg_dollar_vol": T._pos(liq.get("avg_dollar_vol")), "liquidity_as_of": _dict(row).get("as_of_close"),
            "shares_yoy_pct": T._num(dil.get("pct")), "shares_yoy_reason": dil.get("reason"),
            "shares_yoy_period": dil.get("period"), "shares_filed": dil.get("filed"),
            "adr_pct": stored["pct"], "adr_as_of": stored["as_of"], "adr_why": stored["why"],
            "adr_bars_pct": ours["value"], "adr_bars_day": ours["day"]}
        block["sales"] = SALES.sales_block(scan_row=row, scan_at=scan.get("generated_at"), doc=docs.get(sym),
                                           now=now.timestamp(), today=today)
        block["risk"] = RISK.block(pulse=pulse.get(sym), metrics=metrics.get(sym), basis_doc=basis_docs.get(sym), today=today)
        block["high_adr"], block["etf"] = sym in high, sym in etfs


# ───────────────────────────────────────────── the read
def blocks_for(symbols: Optional[Iterable[str]], *, now: datetime, db=None, with_context: bool = False,
               scan: Optional[dict] = None) -> dict:
    """{SYM: facts}. `None` = every name in the target store, plus the High ADR names when `with_context`; a list = exactly
    those names, present even when nothing is on file. Four finds; `with_context` adds three and the shared scan. `scan` = the
    scan to use in its place; an empty one means "no scan" and never falls back to the shared one. Raises StoreDown on any
    failed read."""
    db = handle() if db is None else db
    today, session = now.astimezone(ET).date(), last_session(now)
    if not with_context:
        scan = {}
    elif scan is None:
        scan = scanner.load_latest_shared() or {}              # shared by every caller: read, never written to
    if symbols is None:
        pulse = {str(d.get("_id")): d for d in _find(db, PULSE_COLL, {}, PULSE_PROJ) if d.get("_id")}
        syms = sorted(set(pulse) | OVERLAP.high_symbols(scan))
    else:
        syms = list(dict.fromkeys(symbols))
        pulse = {str(d.get("_id")): d for d in _find(db, PULSE_COLL, {"_id": {"$in": syms}}, PULSE_PROJ)}
    if not syms:
        return {}
    split_proj, price_proj = (TAB_SPLIT_PROJ, TAB_PRICE_PROJ) if with_context else (SPLIT_PROJ, PRICE_PROJ)
    ratings = {d.get("symbol"): d for d in _find(db, RATING_COLL, {"symbol": {"$in": syms}}, RATING_PROJ)}
    splits = {str(d.get("_id")): d for d in _find(db, SPLITS_COLL, {"_id": {"$in": syms}}, split_proj)}
    bars = {d.get("symbol"): d for d in _find(db, PRICE_COLL, {"symbol": {"$in": syms}}, price_proj)}
    out = {s: _facts(s, pulse=pulse.get(s), rating_doc=ratings.get(s), split_doc=splits.get(s), price_doc=bars.get(s),
                     session=session, today=today) for s in syms}
    if with_context:
        _add_context(out, db, scan=scan, pulse=pulse, basis_docs=splits, bars=bars, now=now, today=today, session=session)
    return out
