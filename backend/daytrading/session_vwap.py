"""One regular-session VWAP: the session, which trades count, and the volume-weighted price (2026-12-29, relayed by Dot).

Ajay: "sum(volume * provider minute VWAP)/sum(volume)", "a common canonical session/price/volume source". Today only the
SPY / QQQ header reads this file (`supply_demand.index_intraday`); who else would have to move is listed in
docs/sepa/header_intraday_read_2026_12_29.md. Display only: no rule, gate, alert, lane or order reads it.

A minute is CONFIRMED when it was built from an unbroken run of trades, or taken from a provider minute bar. Whatever could
have lost a trade makes its minute a HOLE until a provider bar replaces it: a number is never called whole on a guess.

Pure: no clock, no network, no store; the caller passes the time. Stdlib at import, engines inside the functions. Times are
epoch ms. Not thread-safe: one owner (the event loop).
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
MINUTE_MS = 60_000
NOT_IN_MINUTE_BAR = frozenset({12, 13, 22})  # the provider leaves these out of its regular-hours minute bars
TRADES, PROVIDER = "T", "P"

_RULES: dict = {}                            # tuple(codes) -> (counts, sets_price)


# ── the session ──────────────────────────────────────────────────────────────────────────────────────────────────
def window(day: date) -> Optional[tuple]:
    """(open_ms, close_ms) of `day`'s regular session, 13:00 on a half day. None on a closed day, and for a year the
    holiday table does not cover: an unknown calendar is never read as an ordinary day."""
    from catalysts.medical.reaction import is_market_day, rth_close_time
    from daytrading.data import ET_RTH_OPEN
    from market_hours.reminder import ALL_HOLIDAYS
    if not any(h.startswith(f"{day.year}-") for h in ALL_HOLIDAYS) or not is_market_day(day):
        return None
    return tuple(int(datetime.combine(day, t, tzinfo=ET).timestamp() * 1000) for t in (ET_RTH_OPEN, rth_close_time(day)))


# ── which trades count ───────────────────────────────────────────────────────────────────────────────────────────
def _rule(conds) -> Optional[tuple]:
    """(counts, sets_price) for one trade's sale conditions; None when the list cannot be read. No list = ordinary."""
    if conds is None:
        conds = ()
    elif not isinstance(conds, (list, tuple)):
        return None
    try:
        held = _RULES.get(tuple(conds))
    except TypeError:                                           # an unhashable member
        return None
    if held is not None:
        return held
    if any(type(c) is not int for c in conds):
        return None
    from orderflow.tape import KEPT_DESPITE_FLAGS, VOLUME_KINDS, print_kind
    kind, codes = print_kind(list(conds)), set(conds)
    volume = kind in VOLUME_KINDS and not codes & NOT_IN_MINUTE_BAR
    held = _RULES[tuple(conds)] = (volume, volume and kind != "non_flow" and not codes & KEPT_DESPITE_FLAGS)
    return held


def counts(conds) -> bool:
    """The trade is in the provider's minute volume and VWAP. An unreadable list is not known to count."""
    return bool((_rule(conds) or (False, False))[0])


def sets_price(conds) -> bool:
    """The trade can be the minute's open, high, low or close."""
    return bool((_rule(conds) or (False, False))[1])


def _number(v, least: float) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= least


# ── one minute ───────────────────────────────────────────────────────────────────────────────────────────────────
class Minute:
    """One minute's prices, volume and price × volume. `c` None = no price-setting trade. `src`: trades or provider."""
    __slots__ = ("o", "h", "l", "c", "v", "pv", "first", "last", "rev", "src")

    def __init__(self, o=None, h=None, l=None, c=None, v=0.0, pv=0.0, rev=0, src=TRADES):  # noqa: E741
        self.o, self.h, self.l, self.c, self.v, self.pv, self.rev, self.src = o, h, l, c, v, pv, rev, src
        self.first = self.last = None                           # (t, key order) of the trades that set o and c


def _weighed(m: Minute) -> float:
    """What one minute adds to the numerator: volume × average trade price. THE formula (his call 2 changes this line)."""
    return m.pv


def _order(t, key) -> tuple:
    """Which of two trades is newer, also inside one millisecond and whatever the key is made of."""
    return (t, 1, key) if type(key) is int else (t, 0, repr(key))


# ── the book ─────────────────────────────────────────────────────────────────────────────────────────────────────
class Book:
    """One symbol, one regular session."""

    def __init__(self, open_ms: int, close_ms: int, settle_ms: int):
        self.open_ms, self.close_ms, self.settle_ms = open_ms, close_ms, settle_ms
        self.minutes: dict = {}              # start_ms -> Minute
        self.version = 0                     # moves whenever a minute is confirmed, doubted or filled
        self.as_of_ms: Optional[int] = None  # the newest trade, or end of a provider minute, in the sum
        self._ok: set = set()                # confirmed minutes
        self._marks: set = set()             # minutes that may miss a trade: only `fill` clears one
        self._run: Optional[int] = None      # the first minute the current unbroken run of trades covers
        self._now_min: Optional[int] = None  # the newest trade's minute
        self._keys: dict = {}                # start_ms -> keys seen; the forming minute and the one before
        self._whole = open_ms                # every minute before this one is confirmed

    # ── trades ───────────────────────────────────────────────────────────────────────────────────────────────────
    def trade(self, now_ms: int, t, price, size, conds, key) -> Optional[str]:
        """One trade off the stream. "minute" = it ended a minute, "late" = it corrected the minute just closed, "dup" = seen
        before, "gap" = refused, its minute is now a hole, None = nothing but the running sum changed."""
        rule = _rule(conds)
        if rule is None:
            self.gap(now_ms)
            if _number(t, 1):
                self.gap(int(t))                                # it is that minute's trade, whenever it arrives
            return "gap"
        volume, sets = rule
        if not _number(t, 1) or t > now_ms + self.settle_ms:
            if not volume:
                return None
            self.gap(now_ms)
            if _number(t, 1):
                self.gap(int(t))                                # a clock of ours that runs late: it is that minute's trade
            return "gap"
        t = int(t)
        m = t - t % MINUTE_MS
        ended = self._advance(now_ms, t, m)
        if not volume or not self.open_ms <= t < self.close_ms:
            return ended
        if m < self._now_min - MINUTE_MS:                       # its keys are gone: new or repeated, nobody can say
            self.gap(t)
            return "gap"
        seen = self._keys.setdefault(m, set())
        if key in seen:
            return "dup"
        held = self.minutes.get(m)
        if not (_number(price, 0) and price > 0 and _number(size, 0)) or (held is not None and held.src == PROVIDER):
            self.gap(t)
            return "gap"
        value = price * size
        x = held or Minute()
        o, h, l, c, first, last = x.o, x.h, x.l, x.c, x.first, x.last  # noqa: E741
        if sets:
            at = _order(t, key)
            h = price if h is None or price > h else h
            l = price if l is None or price < l else l          # noqa: E741
            if first is None or at < first:
                o, first = price, at
            if last is None or at > last:
                c, last = price, at
        late = m < self._now_min
        seen.add(key)
        x.o, x.h, x.l, x.c, x.first, x.last, x.v, x.pv, x.rev = o, h, l, c, first, last, x.v + size, x.pv + value, x.rev + late
        if held is None:
            self.minutes[m] = x
        if self.as_of_ms is None or t > self.as_of_ms:
            self.as_of_ms = t
        return "late" if late else ended

    def _advance(self, now_ms: int, t: int, m: int) -> Optional[str]:
        """Open a run if none is open, and confirm what this trade shows to be over. A trade of any kind proves the stream."""
        if self._run is None:
            at = max(t, now_ms)
            self._run = self.open_ms if at < self.open_ms else at - at % MINUTE_MS + MINUTE_MS
            self.version += 1
        before = self._now_min
        if before is not None and m <= before:
            return None
        self._now_min = m
        self._keys = {k: v for k, v in self._keys.items() if k >= m - MINUTE_MS}
        for x in range(max(self._run, before or 0), min(m, self.close_ms), MINUTE_MS):
            if x not in self._marks:
                self._ok.add(x)
        if m <= self.open_ms or (before is not None and before >= self.close_ms):
            return None
        self.version += 1
        return "minute"

    def gap(self, at_ms: int) -> None:
        """One trade may be missing: the minute of `at_ms` is unconfirmed until a provider bar replaces it."""
        m = at_ms - at_ms % MINUTE_MS
        if self.open_ms <= m < self.close_ms and m not in self._marks:
            self._marks.add(m)
            self._ok.discard(m)
            self._whole = min(self._whole, m)
            self.version += 1

    def restart(self, now_ms: int) -> None:
        """The stream broke: the minute in progress may miss a trade, and the run is over."""
        self.gap(now_ms)
        self._run = None
        self.version += 1

    # ── what is known ────────────────────────────────────────────────────────────────────────────────────────────
    def _first_unconfirmed(self) -> int:
        while self._whole < self.close_ms and self._whole in self._ok:
            self._whole += MINUTE_MS
        return self._whole

    def holes(self, now_ms: int) -> list:
        """start_ms of every unconfirmed minute from the open to the one in progress. A minute that ended `settle_ms` ago
        with no later trade is one too: the test for a socket that died without a word."""
        end = min(now_ms - now_ms % MINUTE_MS, self.close_ms - MINUTE_MS)
        return [m for m in range(self._first_unconfirmed(), end + 1, MINUTE_MS)
                if m not in self._ok and (m in self._marks or self._run is None or m < self._run
                                          or now_ms >= m + MINUTE_MS + self.settle_ms)]

    @property
    def running(self) -> bool:
        return self._run is not None

    def confirmed(self, start_ms: int) -> bool:
        return start_ms in self._ok

    def _opened(self) -> bool:
        first = self.minutes.get(self.open_ms)
        return first is not None and first.v > 0

    def vwap(self) -> Optional[float]:
        """Σ over everything held. None without volume, or while the opening minute holds nothing."""
        if not self._opened():
            return None
        return sum(_weighed(m) for m in self.minutes.values()) / sum(m.v for m in self.minutes.values())

    def completed(self) -> list:
        """[(start_ms, Minute, VWAP through it)] from the open to the first hole."""
        out, pv, v, opened = [], 0.0, 0.0, self._opened()
        for start in range(self.open_ms, self._first_unconfirmed(), MINUTE_MS):
            m = self.minutes.get(start) or Minute()
            pv, v = pv + _weighed(m), v + m.v
            out.append((start, m, pv / v if opened else None))
        return out

    # ── the provider's minutes ───────────────────────────────────────────────────────────────────────────────────
    def fill(self, rows, upto_ms: int) -> dict:
        """Provider minutes (`rows_of`) that ended by `upto_ms` replace what is held and are confirmed. A minute without a row
        is confirmed as empty only when no trade was held for it and the answer goes on after it. Returns how many minutes
        the trades had whole as well, and the largest VWAP difference among them."""
        got = {r[0]: r for r in rows}
        newest = max(got, default=0)
        n, worst = 0, None
        for start in range(self.open_ms, min(upto_ms, self.close_ms), MINUTE_MS):
            row, held = got.get(start), self.minutes.get(start)
            if row is None:
                if held is None and newest > start:
                    self._ok.add(start)
                    self._marks.discard(start)
                continue
            _start, o, h, l, c, v, vw = row                     # noqa: E741
            if v is None:
                continue                                        # the provider has the minute, but not in a usable form
            new = Minute(o, h, l, c, v, v * vw if v else 0.0, src=PROVIDER)
            if held is not None:
                if held.src == TRADES and start in self._ok and held.v > 0 and v > 0:
                    n, worst = n + 1, max(worst or 0.0, abs(held.pv / held.v - vw))
                same = (held.o, held.h, held.l, held.c, held.v, held.pv) == (new.o, new.h, new.l, new.c, new.v, new.pv)
                new.rev = held.rev + (not same)
            self.minutes[start] = new
            self._ok.add(start)
            self._marks.discard(start)
            if v > 0:
                self.as_of_ms = max(self.as_of_ms or 0, start + MINUTE_MS)
        self.version += 1
        return {"minutes": n, "max_vwap_diff": worst}


def last_cross(completed) -> Optional[dict]:
    """The newest completed minute that closed on the other side of VWAP, at the printed cents: {dir, bar_ms (the minute's
    close), close, vwap}. A close AT the VWAP keeps the side before it. Recomputed each time, so a revision is right."""
    from supply_demand.index_ema import _cents
    side, out = 0, None
    for start, m, vwap in completed:
        if m.c is None or vwap is None:
            continue
        close, line = _cents(m.c), _cents(vwap)
        now = (close > line) - (close < line)
        if now and side and now != side:
            out = {"dir": "up" if now > 0 else "down", "bar_ms": start + MINUTE_MS, "close": m.c, "vwap": vwap}
        side = now or side
    return out


# ── a provider frame ─────────────────────────────────────────────────────────────────────────────────────────────
def _starts(df) -> list:
    import pandas as pd
    return ((df.index - pd.Timestamp(0)) // pd.Timedelta(milliseconds=1)).tolist()


def rows_of(df, lo_ms: int, hi_ms: int) -> list:
    """`daytrading.data`'s minute frame -> [(start_ms, o, h, l, c, v, vw)] in [lo, hi), the last of a repeated stamp. Volume
    without a finite average price is no usable row: it comes back as (start_ms, None, ...), so that `fill` neither uses it
    nor takes the minute for an empty one."""
    if df is None or not len(df):
        return []
    names = ("open", "high", "low", "close", "volume", "vwap_bar")
    cols = [df[k].tolist() if k in df.columns else [None] * len(df) for k in names]
    out = {}
    for start, *vals in zip(_starts(df), *cols):
        if lo_ms <= start < hi_ms:
            *prices, v, vw = vals
            ok = _number(v, 0) and all(_number(p, 0) for p in prices) and (v == 0 or _number(vw, 0))
            out[start] = (start, *prices, float(v), vw if v else None) if ok else (start, *[None] * 6)
    return [out[k] for k in sorted(out)]


def series(df, lo_ms: int, hi_ms: int):
    """The same VWAP after each 1-minute row of [lo, hi), on the frame's own index: what a chart or an engine would call.
    NaN from the first row that cannot be used: a sum with a hole in it is another number."""
    import pandas as pd
    out, pv, v = [], 0.0, 0.0
    rows = rows_of(df, lo_ms, hi_ms)
    for _start, o, h, l, c, size, vw in rows:                   # noqa: E741
        m = Minute(o, h, l, c, math.nan if size is None else size, size * vw if size else 0.0)
        pv, v = pv + _weighed(m), v + m.v
        out.append(pv / v if v else math.nan)
    return pd.Series(out, index=pd.to_datetime([r[0] for r in rows], unit="ms"), dtype=float)


__all__ = ["NOT_IN_MINUTE_BAR", "MINUTE_MS", "window", "counts", "sets_price", "Minute", "Book", "last_cross", "rows_of", "series"]
