"""Every read of a build, through the injected `db`. A read that does not answer RAISES `BuildFailed`: an unreadable store is
never the same as "nothing stored" (spec 3.3, C1). No write, no fetch; the one provider read (`read_grouped`) is behind
`C.GROUPED_ON`, which ships off. The day of a stored bar is its stamp's own date part (`prices._stored_day`), never an ET
conversion. Docs docs/common_watch/daily_gainers_2026_12_29.md."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from daily_gainers import constants as C
from daily_gainers import session as SS

OHLCV = ["open", "high", "low", "close", "volume"]


class BuildFailed(Exception):
    """The build stops and nothing is written. str(exc) = the reason, e.g. "read:price_cache"."""


def rows_of(db, coll: str, q: dict, projection: Optional[dict] = None) -> List[dict]:
    """One find, read to its end. Any fault is a failed build, never an empty answer."""
    try:
        return list(db[coll].find(q, projection))
    except Exception as exc:                                    # noqa: BLE001
        raise BuildFailed(f"read:{coll}") from exc


def et_iso(epoch) -> str:
    from mcp_rs import bars_ro
    return datetime.fromtimestamp(float(epoch), tz=bars_ro.ET).isoformat(timespec="seconds")


def share_key(sym: str) -> str:
    """One key for both spellings of a class share ("MM.A" and "MM-A"): the dash form, which the Gajjala reads, the split
    checks, the fund records and the leverage map are keyed by. Our price store holds some of them dotted."""
    from sepa import symbols
    return symbols.for_yahoo(sym)


def day_words(d: date) -> str:
    return d.strftime("%m-%d")


# ── finality ─────────────────────────────────────────────────────────────────────────────────────────────────────
def bar_state(last_day: date, cached_at, session: date) -> str:
    """What can be said of a stored bar of `session`. `last_day` = the doc's last stored day: `cached_at` proves only the
    last bar (`mcp_rs.bars_ro.closed_split`, the same rule), so a later bar on top makes `session`'s bar undatable."""
    from mcp_rs import bars_ro
    if bars_ro.is_bad_cached_at(cached_at):
        return C.BAD
    if last_day != session:
        return C.UNCONFIRMED
    return C.CLOSED if float(cached_at) >= SS.closed_at(session).timestamp() else C.BEFORE_CLOSE


# ── quotes ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _own_bars(sym: str, bars: List[dict]) -> List[dict]:
    """The stored bars without a previous holder's: the house cut (`prices._cut_foreign_head`), asked only for a ticker with
    a curated reuse or rename date."""
    from sepa import prices, symbols
    if not (symbols.first_session(sym) or symbols.rename_effective(sym)):
        return bars
    import pandas as pd
    df = pd.DataFrame(bars)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")
    df["at"] = range(len(df))
    return [bars[i] for i in prices._cut_foreign_head(df, sym)["at"].tolist()]


def _quote(sym: str, close, prev_close, volume, state: str, as_of: Optional[str]) -> dict:
    from common_watch.frames import num
    return {"symbol": sym, "close": num(close), "prev_close": num(prev_close), "volume": num(volume), "bar_state": state,
            "bar_as_of": as_of}


def quotes_of(docs, session: date, prev: date) -> Tuple[List[dict], Dict[str, int], List[dict]]:
    """PURE, over tail docs. (quotes, coverage, no_bar). `coverage["bad"]` = docs that could not be read as a share's price
    record, an index ("^GSPC") or a coin ("BTC-USD") included: counted, never a fault. `no_bar` = names with an earlier bar and
    none for `session`: {symbol, last_day, cached_at}. A share stored under both spellings is one name: its dotted record is
    left out of both lists and only the dash one speaks for it."""
    from sepa import prices
    from supply_demand.accumulation_changes import _TICKER_SHAPE     # "a listed US ticker", the house shape
    s_iso, p_iso = session.isoformat(), prev.isoformat()
    quotes, no_bar, names = [], [], set()
    cov = {"stored": 0, "both": 0, "closed": 0, "not_confirmed": 0, "no_session_bar": 0, "no_prev": 0, "bad": 0}
    for doc in docs:
        cov["stored"] += 1
        try:
            sym = str(doc["symbol"]).strip().upper()
            bars = _own_bars(sym, list(doc["bars"]))
            by = {prices._stored_day(b): b for b in bars}
            if not sym or any(SS.day_of(k) is None for k in by):
                raise ValueError("no symbol or an undated bar")
            if not _TICKER_SHAPE.match(sym):
                raise ValueError("not a share")
            names.add(sym)
            z, a = by.get(s_iso), by.get(p_iso)
            earlier = [k for k in by if k < s_iso]
            if z is None:
                cov["no_session_bar"] += 1 if a is not None else 0
                if earlier:
                    no_bar.append({"symbol": sym, "last_day": max(earlier), "cached_at": doc.get("cached_at")})
                continue
            if a is None:
                cov["no_prev"] += 1
                continue
            state = bar_state(date.fromisoformat(max(by)), doc.get("cached_at"), session)
            as_of = et_iso(doc["cached_at"]) if state in (C.CLOSED, C.BEFORE_CLOSE) else None
            quotes.append(_quote(sym, z.get("close"), a.get("close"), z.get("volume"), state, as_of))
        except Exception:                                       # noqa: BLE001 — one malformed record, counted
            cov["bad"] += 1
    twin = lambda s: share_key(s) != s and share_key(s) in names  # noqa: E731
    quotes = [q for q in quotes if not twin(q["symbol"])]
    cov["both"] = len(quotes)
    cov["closed"] = sum(q["bar_state"] == C.CLOSED for q in quotes)
    cov["not_confirmed"] = cov["both"] - cov["closed"]
    return quotes, cov, [n for n in no_bar if not twin(n["symbol"])]


def read_price_cache(db, session: date, prev: date) -> Tuple[List[dict], Dict[str, int], List[dict]]:
    from sepa import prices
    docs = rows_of(db, "price_cache", {}, {"symbol": 1, "cached_at": 1, "bars": {"$slice": -prices._PATCH_TAIL_BARS}})
    return quotes_of(docs, session, prev)


def read_grouped(session: date, prev: date, now: datetime, *, http=None, key=None) -> Tuple[List[dict], Dict[str, int], list]:
    """The whole market, two provider calls. Refused while the switch is off and before the after-hours close."""
    if C.GROUPED_ON is not True:
        raise BuildFailed("grouped_off")
    if SS._utc(now) < SS.build_from(session):
        raise BuildFailed("grouped_too_early")
    from sepa import prices
    z, ok_z = prices.grouped_daily(session, http=http, key=key)
    a, ok_a = prices.grouped_daily(prev, http=http, key=key)
    if not (ok_z and ok_a):
        raise BuildFailed("read:grouped_daily")
    both = [s for s in z if s in a]
    quotes = [_quote(share_key(s), z[s]["close"], a[s]["close"], z[s]["volume"], C.FINAL, None) for s in both]
    cov = {"stored": len(set(z) | set(a)), "both": len(both), "closed": len(both), "not_confirmed": 0,
           "no_session_bar": len(a) - len(both), "no_prev": len(z) - len(both), "bad": 0}
    return quotes, cov, []


# ── names with no bar of the session ─────────────────────────────────────────────────────────────────────────────
def held_row(symbol: str, reason: str, reason_text: str, chips: List[dict], **numbers) -> dict:
    """The one shape of an unranked row. Unknown = null."""
    row = {"symbol": symbol, "close": None, "prev_close": None, "chg_pct": None, "dollar_vol": None, "bar_as_of": None}
    return {**row, **numbers, "reason": reason, "reason_text": reason_text, "chips": chips}


def moved_without_bar(db, session: date, no_bar: List[dict], exchanges: Dict[str, str]) -> Dict[str, Any]:
    """Names our price store has no `session` bar for although other stored data shows a move. A to Z, no cap, no number."""
    from chart_maps.gajjala import store as GS
    from common_watch.frames import num
    from daily_gainers import flags as FL
    up = set()
    for r in rows_of(db, GS.READS, {"date": session.isoformat()}, {"symbol": 1, "ctx.reg_gain_pct": 1}):
        ctx = r.get("ctx") if isinstance(r.get("ctx"), dict) else {}
        gain = num(ctx.get("reg_gain_pct"))
        if gain is not None and gain > 0:
            up.add(share_key(str(r.get("symbol") or "").upper()))
    out = []
    for n in sorted(no_bar, key=lambda x: x["symbol"]):
        sym, stamp = n["symbol"], num(n["cached_at"])
        otc = FL.otc_flag(FL.exchange_of(exchanges, sym))
        if otc == "yes":
            continue
        last = f"Last daily bar {day_words(date.fromisoformat(n['last_day']))}"
        chips = FL.exchange_chips(otc)
        if stamp is not None and stamp <= 0:
            out.append(held_row(sym, "refetch", f"Price history is waiting for a refetch. {last}", chips))
        elif share_key(sym) in up:
            out.append(held_row(sym, "gg_read", f"Up on the stored Gajjala read for {day_words(session)}. {last}", chips))
    return {"total": len(out), "rows": out}


# ── the ranked names' full frames ────────────────────────────────────────────────────────────────────────────────
def _frame(doc: dict, sym: str):
    """The stored bars as the rest of the app reads them: same columns, the foreign head cut, then the phantom tail."""
    import pandas as pd
    from sepa import prices
    df = pd.DataFrame(doc["bars"])
    df["date"] = pd.to_datetime(df["date"])
    return prices._drop_phantom_tail(prices._cut_foreign_head(df.set_index("date")[OHLCV], sym))


def _checked(doc: Optional[dict], row: dict, session: date, prev: date):
    """The frame when the full doc still says what the quote said; None when it does not."""
    from mcp_rs import bars_ro
    if doc is None:
        return None
    df = _frame(doc, row["symbol"])
    days = [bars_ro.stored_day(t) for t in df.index]
    if not days or bar_state(days[-1], doc.get("cached_at"), session) != C.CLOSED or prev not in days:
        return None
    closes = dict(zip(days, df["close"].tolist()))
    return df if closes[session] == row["close"] and closes[prev] == row["prev_close"] else None


def frames_of(db, ranked: List[dict], session: date, prev: date, *, strict: bool = True) -> Dict[str, Any]:
    """{SYM: full daily frame} of the ranked names, one find. `strict` (our own store): a name whose doc is gone, was
    re-stamped or moved since the quotes were read fails the build. Not strict (whole market): that name is left out."""
    syms = [r["symbol"] for r in ranked]
    docs = {str(d.get("symbol") or "").upper(): d for d in rows_of(db, "price_cache", {"symbol": {"$in": syms}})}
    out = {}
    for r in ranked:
        sym = r["symbol"]
        try:
            df = _checked(docs.get(sym), r, session, prev)
        except Exception as exc:                                # noqa: BLE001
            if strict:
                raise BuildFailed(f"frame:{sym}") from exc
            df = None
        if df is None:
            if strict:
                raise BuildFailed(f"frame:{sym}")
            continue
        out[sym] = df
    return out
