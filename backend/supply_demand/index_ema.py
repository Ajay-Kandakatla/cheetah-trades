"""EMA 9 / 21 / 50 for the 🧭 SPY · QQQ · macro strip, at SERVE time only (2026-12-28).

Ajay: "He wants EMA 9/21/50 drawn over BOTH existing index candle charts, and a compact verdict on the RIGHT of each card."

The strip's stored doc holds about 252 closed daily bars: too few for a 50-WEEK average, and the left end of a 50-day
average computed from them is off. The shared price cache already holds about 500 days, so the curves are computed on
that history (one Mongo find, `prices.bulk_cached_frames`, which cannot fetch), cut to the strip's own `as_of`.

THE HISTORY IS PROVED FIRST. It is used only when it ends on `as_of` and holds exactly the bars the chart draws, to the
cent. Otherwise nothing is served, the reason is, and the page computes from the drawn bars and says so.

THREE DATES, NEVER MIXED. The daily curves end on `as_of`. The weekly read is COMPLETED weeks only. A live print is
never a bar here: `quote_read` only says whether it may be set beside the stored levels, and when it traded.

Facts only: no signal, no threshold on price, nothing stored, nothing written, nothing read by a gate, alert or lane.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from rotation.tracker import WINDOW_FAST

log = logging.getLogger(__name__)

ET = ZoneInfo("America/New_York")
READ_KEY = "ema_read"                       # beside chart_maps.ema_overlay.KEY ("ema_overlay")
READ_KEYS = ("basis", "history_bars", "reason", "weekly", "weekly_reason", "quote")
BASES = ("stored_history", "served_bars")
QUOTE_STATES = ("ok", "no_quote", "undated", "same_session", "basis")
WEEK_TAIL = WINDOW_FAST + 1                 # the last week, and 5 weeks back
FRIDAY = 4                                  # date.weekday() of the W-FRI label

NO_HISTORY = "no stored price history for {sym}"
STOPS_AT = "stored history stops at {day}"
NO_MATCH = "stored history does not match the chart's bars"
NO_WEEK = "no completed week in the stored history"
UNREAD = "the stored history could not be read"


def _day(ts) -> str:
    """The stored day. Massive day bars are stamped 02:00 or 05:00: take the date part, never convert to ET."""
    return str(ts)[:10]


def histories(reads, *, reader: Optional[Callable] = None) -> dict:
    """{SYM: daily frame} for the strip's symbols: ONE reader call, never a fetch. {} on any fault."""
    try:
        syms = [str(s) for s in (reads or {})]
        if not syms:
            return {}
        if reader is None:
            from sepa import prices
            reader = prices.bulk_cached_frames
        return reader(syms) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("index_ema: stored history unavailable: %s", exc)
        return {}


def cut(df, as_of):
    """The rows whose stored day is on or before `as_of`. None when nothing is left."""
    if df is None or not len(df) or not as_of:
        return None
    out = df[[_day(ts) <= str(as_of) for ts in df.index]]
    return out if len(out) else None


def basis_reason(bars, df, as_of, *, symbol: str = "") -> Optional[str]:
    """None when the stored history (already `cut`) is provably the chart's own bars, else why it is not."""
    if df is None or not len(df):
        return NO_HISTORY.format(sym=symbol).strip()
    days = [_day(ts) for ts in df.index]
    if days[-1] != as_of:
        return STOPS_AT.format(day=days[-1])
    served = [(_day(b.get("t")), _cents(b.get("c"))) for b in (bars or [])]
    if not served:
        return NO_MATCH
    closes = [_cents(c) for c in df["close"].tolist()]
    stored = [(d, c) for d, c in zip(days, closes) if d >= served[0][0]]
    # The same days in the same order: a day only one side has would move every later value of the average.
    if stored != served or any(c is None for _d, c in served):
        return NO_MATCH
    return None


def _cents(v) -> Optional[float]:
    from chart_maps.board import _num
    f = _num(v)
    return None if f is None else round(round(f, 4), 2)         # 4 dp first: `board._frame_to_bars` served it that way


def _week_label(day: str) -> date:
    d = date.fromisoformat(day)
    return d + timedelta(days=(FRIDAY - d.weekday()) % 7)


def completed_weeks(df):
    """Weekly bars (`ema_frames.resample_ohlcv`, the app's one weekly engine) of COMPLETED weeks, or None.

    The last week is complete only when no market day lies after the last stored day and up to that week's Friday: a
    Thursday completes its week when Friday was closed, a normal Thursday does not, and neither does a Saturday read of
    a history that still lacks Friday."""
    if df is None or not len(df):
        return None
    import pandas as pd
    from chart_maps.ema_frames import resample_ohlcv
    from market_hours.reminder import is_market_day
    d = df.copy()
    d.index = pd.DatetimeIndex([_day(ts) for ts in df.index])
    weeks = resample_ohlcv(d, "weekly")
    if weeks is None:
        return None
    end = weeks.index[-1].date()
    day = d.index[-1].date() + timedelta(days=1)
    while day <= end:
        if is_market_day(datetime(day.year, day.month, day.day)):
            weeks = weeks.iloc[:-1]
            break
        day += timedelta(days=1)
    return weeks if len(weeks) else None


def weekly_read(df) -> tuple:
    """({week_end, weeks, closes, dates, curves}, None) off completed weeks, or (None, reason). The lists hold the last
    WEEK_TAIL weeks, dated by each week's LAST SESSION; a curve's `last` is the number to print (`ema_last`). A tone with
    too few weeks is absent."""
    from chart_maps import ema_overlay as EO
    weeks = completed_weeks(df)
    if weeks is None:
        return None, NO_WEEK
    last_session = {_week_label(_day(ts)): _day(ts) for ts in df.index}
    closes = [float(c) for c in weeks["close"].tolist()]
    n = len(closes)
    start = max(0, n - WEEK_TAIL)
    dates = [last_session[ts.date()] for ts in weeks.index[start:]]
    curves = []
    for tone, _label, _period, _kind in EO.SPECS:
        curves += [{"tone": c["tone"], "values": c["values"], "last": c["last"]}
                   for c in EO.from_closes(closes, start, n, tones=(tone,))]
    return {"week_end": dates[-1], "weeks": n, "closes": [_cents(c) for c in closes[start:]], "dates": dates,
            "curves": curves}, None


def quote_read(entry: dict, row: Optional[dict], *, session: date) -> dict:
    """{"state"} and, when "ok", the print the strip shows with its own date and time. `entry` is the read AFTER
    `with_live`; any state but "ok" means the page may not set the print beside the stored levels.

      no_quote      the strip shows no print
      undated       no stamped trade, or it is not the print shown (that one came off the day bar)
      same_session  the trade is from the close's own session, or older
      basis         the session right after the close, and the snapshot's prior close is not the stored close
                    (`drop10_tab.PREV_CLOSE_TOL_PCT`, the existing split / bad-print guard)"""
    from sepa import prices
    from supply_demand import index_zones as IZ
    px = IZ._num(entry.get("live_px"))
    if px is None:
        return {"state": "no_quote"}
    ext = prices.extended_print(row)
    as_of = entry.get("as_of")
    if ext is None or IZ._r2(ext["price"]) != px or not as_of:
        return {"state": "undated"}
    if ext["date"] <= str(as_of):
        return {"state": "same_session"}
    prev, close = IZ._num((row or {}).get("prev_day_close")), IZ._num(entry.get("close"))
    if prev and close and IZ._prev_market_day(date.fromisoformat(ext["date"])).isoformat() == as_of:
        from chart_maps.drop10_tab import PREV_CLOSE_TOL_PCT
        if abs(prev / close - 1.0) * 100.0 > PREV_CLOSE_TOL_PCT:
            return {"state": "basis"}
    return {"state": "ok", "px": px, "date": ext["date"],
            "time_et": datetime.fromtimestamp(ext["epoch"], tz=ET).strftime("%H:%M"),
            "session": ext["session"], "is_today": ext["date"] == session.isoformat()}


def with_ema(entry: dict, df, row: Optional[dict], *, session: date) -> dict:
    """A COPY of the entry + `ema_overlay` (only when the stored history is proved) + READ_KEY. It touches no other key.
    Never raises: a fault serves the strip as before with the reason."""
    if not isinstance(entry, dict):
        return entry
    out = dict(entry)
    bars = entry.get("bars") or []
    read = {"basis": "served_bars", "history_bars": len(bars), "reason": UNREAD, "weekly": None,
            "weekly_reason": UNREAD, "quote": {"state": "undated"}}
    out[READ_KEY] = read
    try:
        read["quote"] = quote_read(entry, row, session=session)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("index_ema: quote unread for %s: %s", entry.get("symbol"), exc)
    try:
        from chart_maps import ema_overlay as EO
        hist = cut(df, entry.get("as_of"))
        reason = basis_reason(bars, hist, entry.get("as_of"), symbol=str(entry.get("symbol") or ""))
        if reason:
            read.update(reason=reason, weekly_reason=reason)
            return out
        tile = {"symbol": entry.get("symbol"), "bars": bars}
        EO.attach(tile, hist)
        read.update(basis="stored_history", history_bars=len(hist), reason=None)
        if EO.KEY in tile:
            out[EO.KEY] = tile[EO.KEY]
        read["weekly"], read["weekly_reason"] = weekly_read(hist)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("index_ema: %s unread: %s", entry.get("symbol"), exc)
    return out
