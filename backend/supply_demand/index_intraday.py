"""SPY / QQQ in the page header (2026-12-29, relayed by Dot): the completed 5-minute bar. Display only.

Ajay: a small intraday read and the "current regular-session VWAP" beside each index, from "actual timestamped completed
5-minute price", "descriptive, not an A+ trade signal".

GET /market/index-intraday serves numbers and reasons, never a word about direction: the page decides that
(`frontend/src/lib/indexIntraday.ts`). No rule, gate, alert, lane or order reads this file, and it writes nothing.

One engine per number, all reused:
  bars   `chart_maps.gajjala.bars.frames_for`           prior session + today, 04:00-20:00 ET, as his 5-minute charts
  VWAP   `chart_maps.gajjala_watch.vwap.minute_vwap`    9:30 to the session's real close
  EMAs   `chart_maps.ema_overlay.from_closes`           9 / 21 / 50 over those bars

WHAT IT ASKS THE PROVIDER, shared by every tab: 1 read per symbol per completed 5-minute bar, 2 at most
(`FETCH_RETRIES` + 1), plus at most 1 per bar for a prior day that is not stored whole, until the provider has answered
once. Nothing before the first bar is due, nothing from 5 min 30 s after the close, nothing on a closed day. `_ask` is the
one place that calls out, and it counts first.

A stored day can be a stub, and the `session` tag knows no early close, so a day is trusted only when every minute from
9:30 to THAT day's close is there by timestamp (`whole_minutes`). A missing minute freezes the bar; nothing is filled.
Docs: docs/sepa/header_intraday_read_2026_12_29.md.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from supply_demand.index_header import ET, TONES, _at, _ms
from supply_demand.index_zones import INDEXES

log = logging.getLogger(__name__)

FRAME = "5m"
TAIL = 2                                    # the last completed bar and the one before it

NO_CALENDAR = "no session calendar for this date"
FIRST_BAR = "the first 5-minute bar is not complete yet"
UNREAD = "the 5-minute bars could not be read"
NO_VOLUME = "a bar has no volume"
CLOSED = "no bars are read while the market is closed"
NO_PRIOR = "the session before is not on file"
SHORT = "EMA {p} needs {p} five-minute bars ({n} here)"

_LOCK = threading.Lock()                    # one refresh at a time; `_HELD["rows"]` is replaced, never edited in place
_HELD: dict = {}                            # {session, rows: {SYM: row}, asked: {SYM: (due, clock)}, looked: {SYM}}
_SPENT: dict = {}                           # (SYM, due, "today" | "prior") -> provider reads made
_PRIOR: dict = {}                           # (SYM, day) -> the whole prior day, or None: the provider's answer was not whole


def reset() -> None:
    """Forget everything held (tests)."""
    for d in (_HELD, _SPENT, _PRIOR):
        d.clear()


# ── the clock ────────────────────────────────────────────────────────────────────────────────────────────────────
def _step() -> timedelta:
    from chart_maps.gajjala.alerts import FRAME_MINUTES
    return timedelta(minutes=FRAME_MINUTES[FRAME])


def _settle() -> timedelta:
    from chart_maps.gajjala.constants import BAR_SETTLE_SEC
    return timedelta(seconds=BAR_SETTLE_SEC)


def _ttl() -> int:
    from chart_maps.tvc_bars import LIVE_TTL_SEC
    return LIVE_TTL_SEC


def target(now: datetime, open_at: datetime, close_at: datetime) -> Optional[datetime]:
    """The close time of the newest 5-minute bar that is due: closed at least the settle time ago. None before the first."""
    k = (min(now - _settle(), close_at) - open_at) // _step()
    return open_at + k * _step() if k >= 1 else None


def may_fetch(now: datetime, open_at: datetime, close_at: datetime) -> bool:
    """From the first bar due until one bar after the closing one is: that one can only be read after the bell."""
    lag = _step() + _settle()
    return open_at + lag <= now < close_at + lag


def _session(at: datetime) -> tuple:
    """(the current session's clocks | None, the next one's | None). Current = the newest market day on or before today:
    looked up by its date, so a day the calendar does not cover is never answered with the one before it."""
    from catalysts.medical.reaction import is_market_day, next_market_day, prev_market_day
    from supply_demand.index_header import session_rows
    today = at.date()
    cur = today if is_market_day(today) else prev_market_day(today)
    by = {r["date"]: r for r in session_rows(at)[0]}
    return by.get(cur.isoformat()), by.get(next_market_day(cur).isoformat())


# ── one day of minutes ───────────────────────────────────────────────────────────────────────────────────────────
def whole_minutes(df, open_at: datetime, upto: datetime) -> int:
    """The regular minutes present WITHOUT a gap from the open up to `upto`, by timestamp, never by the `session` tag."""
    import pandas as pd
    from chart_maps.gajjala.bars import _utc_naive
    if df is None or not len(df):
        return 0
    have = pd.date_range(_utc_naive(open_at), _utc_naive(upto), freq="min", inclusive="left").isin(df.index)
    return len(have) if have.all() else int(have.argmin())


def _is_whole(df, day: date) -> bool:
    from chart_maps.gajjala.alerts import _closes
    from daytrading.data import ET_RTH_OPEN
    open_at, close_at = _at(day, ET_RTH_OPEN), _at(day, _closes(day)[0])
    return whole_minutes(df, open_at, close_at) == (close_at - open_at) // timedelta(minutes=1)


def _left(sym: str, due: datetime, kind: str = "today") -> bool:
    from chart_maps.earnings_alerts import FETCH_RETRIES
    return _SPENT.get((sym, due, kind), 0) < (FETCH_RETRIES + 1 if kind == "today" else 1)


def _ask(sym: str, day: date, due: datetime, kind: str, cb: dict) -> tuple:
    """(the day's minutes | None, did the provider answer). THE one provider call, counted before it is made."""
    from daytrading import data as D
    if not _left(sym, due, kind):
        return None, False
    _SPENT[(sym, due, kind)] = _SPENT.get((sym, due, kind), 0) + 1
    try:
        df = D._fetch_massive_minute(sym, day, day, cb=cb)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("index_intraday: %s %s unread: %s", sym, kind, type(exc).__name__)
        return None, False
    return df, not D.last_fetch_failed()


def _loader(today: date, due: datetime, fetch_ok: bool, cb: dict) -> Callable:
    """The day loader `frames_for` is given. Today: the provider while it may be asked, else the store when whole. The day
    before: held, else the store when whole, else one read. Nothing is written."""
    def stored(sym, day):
        from daytrading import data as D
        df = D._mongo_get_day(sym, day)
        return df if _is_whole(df, day) else None

    def prior(sym, day):
        if (sym, day) in _PRIOR:
            return _PRIOR[(sym, day)]
        df = stored(sym, day)
        answered = df is not None
        if df is None and fetch_ok:
            df, answered = _ask(sym, day, due, "prior", cb)
            df = df if _is_whole(df, day) else None
        if answered:
            _PRIOR[(sym, day)] = df
        return df

    def load(sym, day, force=False, include_premarket=True, include_afterhours=True):
        from daytrading import data as D
        if day != today:
            df = prior(sym, day)
        else:
            df = _ask(sym, day, due, "today", cb)[0] if fetch_ok else stored(sym, day)
        return None if df is None or df.empty else D._filter_sessions(df, include_premarket, include_afterhours)
    return load


# ── one symbol's row ─────────────────────────────────────────────────────────────────────────────────────────────
def _no_row(reason: str) -> dict:
    return {"ok": False, "reason": reason, "bar_ms": None, "vwap": None, "closes": [], "curves": [], "bars": 0,
            "ema_reason": None}


def row_of(fr, prev_ok: bool, open_at: datetime, close_at: datetime, due: datetime) -> dict:
    """The newest bar up to `due` that has every regular minute since the open behind it: its VWAP, and the last `TAIL`
    closes and EMA values. Without the session before, the averages are not served: they would be other numbers."""
    from chart_maps import ema_overlay
    from chart_maps.gajjala.bars import RULE_OF, _utc_naive
    from chart_maps.gajjala_watch.constants import VWAP_DP
    from chart_maps.gajjala_watch.vwap import frame_values, minute_vwap
    from supply_demand.index_ema import _cents

    f, raw = fr.frame(FRAME), fr.raw
    bar = open_at + (whole_minutes(raw, open_at, due) * timedelta(minutes=1) // _step()) * _step()
    label = _utc_naive(bar)
    if bar == open_at or label not in f.df.index:
        return _no_row(UNREAD)
    volumes = (raw["volume"][(raw.index >= _utc_naive(open_at)) & (raw.index < label)].astype(float).tolist()
               if "volume" in raw.columns else [math.nan])
    vwap = None
    if all(math.isfinite(v) and v >= 0 for v in volumes):
        line = minute_vwap(raw, open_at.date().isoformat(), rth_close=_utc_naive(close_at))
        vwap = frame_values(line, [label], RULE_OF[FRAME], dp=VWAP_DP)[0]
    if vwap is None:
        return _no_row(NO_VOLUME)
    n = f.df.index.get_loc(label) + 1
    start = max(0, n - TAIL)
    closes = f.df["close"].tolist()[:n]
    curves, ema_reason = [], NO_PRIOR
    if prev_ok:
        curves = [{k: c[k] for k in ("tone", "values", "last")}
                  for c in ema_overlay.from_closes(closes, start, n, tones=TONES)]
        longest = max(p for tone, _label, p, _kind in ema_overlay.SPECS if tone in TONES)
        ema_reason = SHORT.format(p=longest, n=n) if n < longest else None
    return {"ok": True, "reason": None, "bar_ms": _ms(bar), "vwap": vwap, "closes": [_cents(c) for c in closes[start:]],
            "curves": curves, "bars": n, "ema_reason": ema_reason}


# ── the memo ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _rows(iso: str) -> dict:
    return _HELD["rows"] if _HELD.get("session") == iso else {}


def _behind(iso: str, due: Optional[datetime], fetch_ok: bool) -> list:
    """The symbols a refresh could still help. Open: the held bar is older than the one due. Closed: nothing is held and
    the store was not looked at yet this session."""
    if due is None:
        return []
    rows = _rows(iso)
    if fetch_ok:
        return [s for s in INDEXES if (rows.get(s, {}).get("bar_ms") or 0) < _ms(due)]
    looked = _HELD["looked"] if _HELD.get("session") == iso else ()
    return [s for s in INDEXES if s not in rows and s not in looked]


def _start_session(row: dict) -> None:
    """Drop what belongs to another session. The caller holds the lock."""
    day = date.fromisoformat(row["date"])
    if _HELD.get("session") != row["date"]:
        _HELD.update(session=row["date"], rows={}, asked={}, looked=set())
    for key in [k for k in _SPENT if k[1].date() != day]:
        _SPENT.pop(key, None)
    for key in [k for k in _PRIOR if k[1].isoformat() not in (row["date"], row["prev"])]:
        _PRIOR.pop(key, None)


def _refresh(row: dict, at: datetime, due: datetime, fetch_ok: bool, tick: float, load_day: Optional[Callable]) -> None:
    """Read the symbols that may be read now, and only those. The caller holds the lock. A symbol that cannot be read, or
    whose answer ends before the held bar, keeps its held row: the row's own time lets the page call it old."""
    from chart_maps.gajjala.bars import RULE_OF, frames_for
    from daytrading.data import new_breaker
    _start_session(row)
    todo = _behind(row["date"], due, fetch_ok)
    if fetch_ok:
        asked = _HELD["asked"]
        todo = [s for s in todo if _left(s, due)
                and (s not in asked or asked[s][0] != due or tick - asked[s][1] >= _ttl())]
        asked.update({s: (due, tick) for s in todo})
    if not todo:
        return
    day, info = date.fromisoformat(row["date"]), {}
    # A new breaker each refresh: one kept between them stays open 60 s, and the 55 s retry would be spent without asking.
    frames = frames_for(todo, day, at, load_day=load_day or _loader(day, due, fetch_ok, new_breaker()),
                        rules=((FRAME, RULE_OF[FRAME]),), per_name=info)
    rows = dict(_HELD["rows"])
    for sym in todo:
        if sym not in frames:
            continue
        try:
            new = row_of(frames[sym], info[sym]["prev"], _from_ms(row["open_ms"]), _from_ms(row["close_ms"]), due)
        except Exception as exc:                                # noqa: BLE001
            log.warning("index_intraday: %s row failed: %s", sym, exc)
            continue
        if new["reason"] == UNREAD or (new["ok"] and new["bar_ms"] < (rows.get(sym, {}).get("bar_ms") or 0)):
            continue
        rows[sym] = new
    _HELD["rows"] = rows
    if not fetch_ok:
        _HELD["looked"].update(todo)


def _from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, ET)


def _fill(out: dict, at: datetime, tick: float, load_day: Optional[Callable]) -> None:
    from chart_maps.gajjala_watch.constants import RUNCHART_WAIT_SEC
    from supply_demand.bounce_room import STALE_PRINT_SEC
    step, settle = _step(), _settle()
    out.update(bar_sec=int(step.total_seconds()), settle_sec=int(settle.total_seconds()),
               stale_print_sec=STALE_PRINT_SEC, retry_sec=_ttl())
    row, following = _session(at)
    if row is None:
        return
    iso, open_at, close_at = row["date"], _from_ms(row["open_ms"]), _from_ms(row["close_ms"])
    out["reason"] = None
    out["session"] = {"date": iso, "open_ms": row["open_ms"], "close_ms": row["close_ms"],
                      "next_open_ms": following["open_ms"] if following else None}
    due, fetch_ok = target(at, open_at, close_at), may_fetch(at, open_at, close_at)

    in_flight = False
    if _behind(iso, due, fetch_ok):
        if _LOCK.acquire(timeout=RUNCHART_WAIT_SEC):
            try:
                _refresh(row, at, due, fetch_ok, tick, load_day)
            finally:
                _LOCK.release()
        else:
            in_flight = True
    why = FIRST_BAR if due is None else UNREAD if fetch_ok else CLOSED
    held = _rows(iso)
    out["rows"] = {s: held.get(s) or _no_row(why) for s in INDEXES}

    # When asking again can change the answer: the next bar, or sooner while a late one may still be read.
    if due is None or due < close_at:
        ask_at = (due or open_at) + step + settle
    else:
        ask_at = _from_ms(following["open_ms"]) + step + settle if following else None
    if fetch_ok and any(in_flight or _left(s, due) for s in _behind(iso, due, fetch_ok)):
        again = at + timedelta(seconds=_ttl())
        ask_at = min(again, ask_at) if ask_at else again
    out["next_ms"] = _ms(ask_at) if ask_at else None


def read(now: Optional[datetime] = None, *, load_day: Optional[Callable] = None, clock: Optional[Callable] = None) -> dict:
    """The /market/index-intraday payload. `load_day` = the day loader, `clock` = a monotonic one (tests). Never raises: a
    part that cannot be read says so in its own `reason`."""
    from overnight.session import et_now
    tick = (clock or time.monotonic)()                          # before `at`: a page that comes back after retry_sec is let in
    at = et_now(now)
    out = {"server_ms": _ms(at), "frame": FRAME, "bar_sec": None, "settle_sec": None, "stale_print_sec": None,
           "retry_sec": None, "session": None, "reason": NO_CALENDAR, "next_ms": None,
           "rows": {s: _no_row(UNREAD) for s in INDEXES}}
    try:
        _fill(out, at, tick, load_day)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("index_intraday: unread: %s", exc)
    return out


__all__ = ["FRAME", "TAIL", "target", "may_fetch", "whole_minutes", "row_of", "read", "reset"]
