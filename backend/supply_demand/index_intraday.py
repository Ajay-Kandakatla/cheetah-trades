"""SPY / QQQ in the page header (2026-12-29, relayed by Dot): the session VWAP off the live trade stream, the last completed
minute, and the last completed 5-minute bar. Display only.

Ajay: "5-minute polling is too delayed for entries", "developing RTH VWAP on the stream; completed 1-minute early
reclaim/rejection information separate from completed 5-minute trend verdict", "no false claims on gaps", "not an A+ signal".

An in-memory book per symbol, fed by the ONE existing socket (`live_feed` -> `on_trade`) and repaired from provider minute
bars. GET /market/index-intraday and the `index.intraday` event serve the same shape: numbers, states and reasons, never a
word about direction (the page decides that, `frontend/src/lib/indexIntraday.ts`). No rule, gate, alert, lane or order reads
this file. It writes nothing, and nothing it pulls goes back to `live_feed`, `live_hub` or the quote cache.

One engine per number, all reused:
  VWAP   `daytrading.session_vwap`                 trades and provider minutes, 9:30 to the session's real close
  bars   `supply_demand.timeframes.resample_ohlcv` prior session + pre-market, 04:00-20:00 ET, as his 5-minute charts
  EMAs   `chart_maps.ema_overlay.from_closes`      9 / 21 / 50 over those bars and today's 5-minute closes

WHAT IT ASKS THE PROVIDER: `_next_read` is the one rule, `_pull` the one call. At most ONE read per symbol per slot; a slot
starts 30 s (`BAR_SETTLE_SEC`) after each 5-minute mark (`PASS_CADENCE_SEC`), from 9:30:30 to 5 minutes after the close: 80
per symbol, 44 on a half day. A read is made only when something is missing: the averages' warm-up, or an unconfirmed minute.
No page, tab or wake causes one. `PROVIDER_READS = False` = none, ever.

Loop-owned: `on_trade`, `read`, `_tick` and `_apply` run on the event loop, `_pull` in a worker thread that touches no state.
Docs: docs/sepa/header_intraday_read_2026_12_29.md.
"""
from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import date, datetime, timedelta
from datetime import time as dtime
from types import SimpleNamespace as NS
from typing import Optional

from daytrading import session_vwap as SV
from supply_demand.index_header import ET, TONES, _at, _ms
from supply_demand.index_zones import INDEXES

log = logging.getLogger(__name__)

EVENT = "index.intraday"
FRAME = "5m"
TAIL = 2                                    # the last completed bar and the one before it
PROVIDER_READS = True                       # HIS CALL 1: False = no provider read at all
PUBLISH_SEC = 1.0                           # at most one event a second per symbol, plus one per minute close / state change
ERR_LOG_EVERY_SEC = 60.0

NO_CALENDAR = "no session calendar for this date"
NO_FEED = "no live trade feed in this process"
FIRST_BAR = "the first 5-minute bar is not complete yet"
UNREAD = "the 5-minute bars could not be read"
NO_VOLUME = "a bar has no volume"
CLOSED = "no bars are read while the market is closed"
NO_PRIOR = "the session before is not on file"
SHORT = "EMA {p} needs {p} five-minute bars ({n} here)"

_M = SV.MINUTE_MS
_BOOT = int(time.time() * 1000)
_LIMITS: Optional[NS] = None
_tasks: set = set()                         # running reads, kept referenced until done


def _fresh() -> NS:
    return NS(on=False, day=(0, 0), date=None, prev=None, window=None, next_open=None, syms={}, link=None, heard=set(),
              seq={s: 0 for s in INDEXES}, logged=0.0)


_S = _fresh()


def reset() -> None:
    """Forget everything held (tests)."""
    global _S
    _S = _fresh()


def _limits() -> NS:
    """The existing limits by name, in ms."""
    global _LIMITS
    if _LIMITS is None:
        import live_hub
        from chart_maps.gajjala.alerts import FRAME_MINUTES
        from chart_maps.gajjala.constants import BAR_SETTLE_SEC, PASS_CADENCE_SEC
        _LIMITS = NS(settle=int(BAR_SETTLE_SEC * 1000), slot=int(PASS_CADENCE_SEC * 1000), bar=FRAME_MINUTES[FRAME] * _M,
                     mark=int(live_hub.BAR_CLOCK_LATE_MAX_SEC * 1000), poll=live_hub.HUB_POLL_SEC)
    return _LIMITS


# ── the session and the link ─────────────────────────────────────────────────────────────────────────────────────
def _new_symbol(sym: str) -> NS:
    return NS(sym=sym, book=SV.Book(*_S.window, _limits().settle), warm=None, slot=-1, reading=False, failed=False,
              check={"minutes": 0, "max_vwap_diff": None, "lost": 0}, dirty=True, built=None, m1=None, m5=None, through=None,
              due=None, revs={}, row=None, sent_seq=None, sent_at=0, sent_version=None, sig=None)


def _roll(now_ms: int) -> None:
    """The newest market day on or before today in ET. A day the holiday table does not cover is no session at all."""
    from catalysts.medical.reaction import is_market_day, next_market_day, prev_market_day
    today = datetime.fromtimestamp(now_ms / 1000, ET).date()
    cur = today if is_market_day(today) else prev_market_day(today)
    if cur != _S.date:
        after = SV.window(next_market_day(cur))
        _S.date, _S.prev, _S.window, _S.next_open = cur, prev_market_day(cur), SV.window(cur), after[0] if after else None
        _S.syms = {s: _new_symbol(s) for s in INDEXES} if _S.window else {}
    _S.day = (_ms(_at(today, dtime(0))), _ms(_at(today + timedelta(days=1), dtime(0))))


def _sync(now_ms: int) -> None:
    """Follow the date and the socket. A changed authentication means trades may be missing, in both symbols."""
    import live_feed
    if not _S.day[0] <= now_ms < _S.day[1]:
        _roll(now_ms)
    link = live_feed.authed_since()
    if link != _S.link:
        _S.link, _S.heard = link, set()
        for st in _S.syms.values():
            st.book.restart(now_ms)


# ── the stream ───────────────────────────────────────────────────────────────────────────────────────────────────
def on_trade(e: Optional[dict], now: float) -> None:
    """`live_feed`'s index listener: one raw trade event of SPY / QQQ, or None for a frame that could not be read. On the
    socket's read loop: no I/O, never raises. Whatever goes wrong here leaves a hole, never a silent wrong number."""
    now_ms = int(now * 1000)
    try:
        _S.on = True
        _sync(now_ms)
        if e is None:
            for st in _S.syms.values():
                _lost(st, now_ms)
            return
        st = _S.syms.get(e.get("sym"))
        if st is None:
            return
        _S.heard.add(st.sym)
        size = _size_of(e)
        q = e.get("q")
        key = q if type(q) is int else (e.get("i"), e.get("x"), e.get("t"), e.get("p"), e.get("s"))
        did = st.book.trade(now_ms, e.get("t"), e.get("p"), size, e.get("c"), key)
        if did == "gap":
            st.check["lost"] += 1
        elif did == "late":
            st.dirty = True
        if st.book.version != st.sent_version or not 0 <= now_ms - st.sent_at < PUBLISH_SEC * 1000:
            _publish(st, now_ms)
    except Exception as exc:                                    # noqa: BLE001
        sym, t = (e.get("sym"), e.get("t")) if isinstance(e, dict) else (None, None)
        for st in [x for x in _S.syms.values() if x.sym == sym] or list(_S.syms.values()):
            st.check["lost"] += 1
            st.book.gap(now_ms)
            if SV._number(t, 1):
                st.book.gap(int(t))                             # the trade's own minute, when it is not the one of receipt
        _warn(now, "trade", exc)


def _size_of(e: dict):
    """The fractional size (`ds`) when the provider sends one that reads as a number, else `s`."""
    try:
        size = float(e["ds"])
        if math.isfinite(size):
            return size
    except (KeyError, TypeError, ValueError):
        pass
    return e.get("s")


def _lost(st: NS, now_ms: int) -> None:
    st.check["lost"] += 1
    st.book.gap(now_ms)
    if st.book.version != st.sent_version:
        _publish(st, now_ms)


def _warn(now: float, what: str, exc: Exception) -> None:
    if not 0 <= now - _S.logged < ERR_LOG_EVERY_SEC:
        _S.logged = now
        log.warning("index_intraday: %s failed: %s: %s", what, type(exc).__name__, exc)


# ── the completed minute and the completed 5-minute bar ──────────────────────────────────────────────────────────
def _bar_id(st: NS, frame: str, start: int, content) -> str:
    """`SYM|frame|start|rev`; rev rises only when what is said about THAT bar changes."""
    rev, held = st.revs.get((frame, start), (-1, None))
    if content != held:
        rev += 1
        st.revs[(frame, start)] = (rev, content)
    return f"{st.sym}|{frame}|{start}|{rev}"


def _build(st: NS) -> None:
    """`m1`, `m5` and `through` (the 5-minute mark every minute before which is confirmed), when the book has moved."""
    stamp = (st.book.version, st.warm is not None)
    if stamp == st.built and not st.dirty:
        return
    done = st.book.completed()
    st.m1, st.m5, st.through = _minute_of(st, done), _bar_of(st, done), None
    n = len(done) * _M // _limits().bar
    if n:
        st.through = _S.window[0] + n * _limits().bar
    st.built, st.dirty = stamp, False


def _rounded(v: float) -> float:
    from chart_maps.gajjala_watch.constants import VWAP_DP
    return round(v, VWAP_DP)


def _minute_of(st: NS, done: list) -> Optional[dict]:
    for start, m, vwap in reversed(done):
        if m.c is not None and vwap is not None:
            cross = SV.last_cross(done)
            value = _rounded(vwap)
            return {"id": _bar_id(st, "1m", start, (m.c, value)), "bar_ms": start + _M, "close": m.c, "vwap": value,
                    "cross": {**cross, "vwap": _rounded(cross["vwap"])} if cross else None}
    return None


def _no_bar(reason: str) -> dict:
    return {"ok": False, "reason": reason, "id": None, "bar_ms": None, "due_ms": None, "vwap": None, "closes": [],
            "curves": [], "bars": 0, "ema_reason": None}


def _bar_of(st: NS, done: list) -> Optional[dict]:
    """The newest 5-minute bar whose every minute from the open is confirmed; None before there is one. Without the session
    before, the averages are not served: they would be other numbers."""
    step = _limits().bar
    per = step // _M
    today, last = [], None
    for i in range(per, len(done) + 1, per):
        prices = [m.c for _s, m, _v in done[i - per:i] if m.c is not None]
        if prices:                                              # a bar that never traded is not a bar
            today.append(prices[-1])
            last = i
    if last is None:
        return None
    vwap = done[last - 1][2]
    if vwap is None:
        return _no_bar(NO_VOLUME)
    from chart_maps import ema_overlay
    from supply_demand.index_ema import _cents
    warm = (st.warm or {}).get("closes")
    closes = (warm or []) + today
    n = len(closes)
    curves, ema_reason = [], NO_PRIOR
    if warm:
        curves = [{k: c[k] for k in ("tone", "values", "last")}
                  for c in ema_overlay.from_closes(closes, max(0, n - TAIL), n, tones=TONES)]
        longest = max(p for tone, _label, p, _kind in ema_overlay.SPECS if tone in TONES)
        ema_reason = SHORT.format(p=longest, n=n) if n < longest else None
    out = {"vwap": _rounded(vwap), "closes": [_cents(c) for c in closes[-TAIL:]], "curves": curves, "bars": n,
           "ema_reason": ema_reason}
    end = _S.window[0] + last * _M
    return {**_no_bar(""), "ok": True, "reason": None, "id": _bar_id(st, FRAME, end - step, repr(out)), "bar_ms": end, **out}


# ── what is served ───────────────────────────────────────────────────────────────────────────────────────────────
def _due(st: NS, now_ms: int) -> Optional[int]:
    """The close of a newer 5-minute bar that should be here by now and is not confirmed. A read that runs holds back only a
    first word of it: once one was served (`st.due`), the older bar does not come back before the answer."""
    open_ms, close_ms = _S.window
    lim = _limits()
    mark = open_ms + (min(now_ms - lim.settle, close_ms) - open_ms) // lim.bar * lim.bar
    known = st.through or open_ms
    return mark if mark > known and (not st.reading or (st.due or 0) > known) else None


def _content(st: NS, now_ms: int) -> dict:
    _build(st)
    (open_ms, close_ms), book, lim = _S.window, st.book, _limits()
    holes = book.holes(now_ms)
    value = book.vwap() if now_ms >= open_ms else None
    if not _S.on:
        state = "off"
    elif now_ms < open_ms:
        state = "waiting"
    elif now_ms < close_ms and value is None:
        state = "filling"
    elif holes:
        state = "approx"
    else:
        state = "live" if now_ms < close_ms else "final"
    vwap = {"state": state, "value": None if value is None else _rounded(value), "as_of_ms": book.as_of_ms,
            "minutes": max(0, (min(now_ms, close_ms - 1) - open_ms) // _M + 1), "unconfirmed": len(holes),
            "since_ms": holes[0] if holes else None, "next_read_ms": _next_read(st, now_ms, holes),
            "read_failed": st.failed,
            "silent_since_ms": int(_S.link * 1000) if _S.link and st.sym not in _S.heard else None}
    m5 = st.m5
    if m5 is None:
        first = open_ms + lim.bar + lim.settle
        m5 = _no_bar(NO_FEED if not _S.on else FIRST_BAR if now_ms < first
                     else CLOSED if _slot(now_ms) > _last_slot() else UNREAD)
    diff = st.check["max_vwap_diff"]
    st.due = _due(st, now_ms)
    return {"vwap": vwap, "m1": st.m1, "m5": {**m5, "due_ms": st.due},
            "check": {**st.check, "max_vwap_diff": None if diff is None else _rounded(diff)}}


def _row(st: NS, now_ms: int) -> dict:
    """The served row. `seq` rises with every change of what is served, so a page can drop an older frame."""
    row = _content(st, now_ms)
    if row != st.row:
        _S.seq[st.sym] += 1
        st.row = row
    return {"seq": _S.seq[st.sym], **row}


def _empty_row(reason: str) -> dict:
    return {"seq": 0, "vwap": {"state": "off", "value": None, "as_of_ms": None, "minutes": 0, "unconfirmed": 0, "since_ms": None,
                               "next_read_ms": None, "read_failed": False, "silent_since_ms": None},
            "m1": None, "m5": _no_bar(reason), "check": {"minutes": 0, "max_vwap_diff": None, "lost": 0}}


def _frame_of(now_ms: int) -> dict:
    from supply_demand.bounce_room import STALE_PRINT_SEC
    lim = _limits()
    session = None
    if _S.window:
        session = {"date": _S.date.isoformat(), "open_ms": _S.window[0], "close_ms": _S.window[1], "next_open_ms": _S.next_open}
    return {"server_ms": now_ms, "boot": _BOOT, "frame": FRAME, "bar_sec": lim.bar // 1000, "settle_sec": lim.settle // 1000,
            "stale_print_sec": STALE_PRINT_SEC, "reason": None if session else NO_CALENDAR, "session": session}


def _publish(st: NS, now_ms: int) -> None:
    """One event with this symbol's whole state, unless nothing in it changed since the last one."""
    row = _row(st, now_ms)
    changed = row["seq"] != st.sent_seq                         # against the last EVENT: a page's GET may have moved seq
    st.sent_at, st.sent_version, st.sent_seq, st.sig = now_ms, st.book.version, row["seq"], _signature(row)
    if changed:
        from events import publish
        publish(EVENT, {**_frame_of(now_ms), "rows": {st.sym: row}})


def _signature(row: dict) -> tuple:
    return row["vwap"]["state"], row["vwap"]["unconfirmed"], row["m5"]["due_ms"]


def read(now: Optional[float] = None) -> dict:
    """The /market/index-intraday payload, out of memory: no provider call, no store. `now` = epoch seconds (tests). Never
    raises."""
    now_ms = int((time.time() if now is None else now) * 1000)
    try:
        _sync(now_ms)
        rows = {s: _row(st, now_ms) for s, st in _S.syms.items()} or {s: _empty_row(NO_CALENDAR) for s in INDEXES}
        return {**_frame_of(now_ms), "rows": rows}
    except Exception as exc:                                    # noqa: BLE001
        _warn(now_ms / 1000, "read", exc)
        return {"server_ms": now_ms, "boot": _BOOT, "frame": FRAME, "bar_sec": None, "settle_sec": None, "stale_print_sec": None,
                "reason": UNREAD, "session": None, "rows": {s: _empty_row(UNREAD) for s in INDEXES}}


# ── repairs ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _slot(now_ms: int) -> int:
    return (now_ms - _S.window[0] - _limits().settle) // _limits().slot


def _last_slot() -> int:
    """The one that starts 5 minutes (+ 30 s) after the close: the second chance for the closing bar."""
    return (_S.window[1] - _S.window[0]) // _limits().slot + 1


def _next_read(st: NS, now_ms: int, holes: list) -> Optional[int]:
    """When the provider may be asked next for this symbol; None when nothing is wanted or no slot is left. A slot is used
    once, whatever its answer:
      at its mark    a hole lies before that 5-minute mark, or the warm-up is missing. The link does not matter
      later in it    the link is up, a run of trades is open and every hole ended 30 s ago: one read heals them all"""
    if not PROVIDER_READS or not (holes or st.warm is None):
        return None
    lim, open_ms = _limits(), _S.window[0]
    calm = None
    if _S.link is not None and st.book.running:
        calm = holes[-1] + _M + lim.settle if holes else now_ms
    for k in range(max(0, _slot(now_ms), st.slot + 1), _last_slot() + 1):
        start = open_ms + k * lim.slot + lim.settle
        at = []
        if now_ms <= start + lim.mark and (st.warm is None or holes[0] < open_ms + k * lim.slot):
            at.append(max(start, now_ms))
        if calm is not None and max(start, now_ms, calm) < start + lim.slot:
            at.append(max(start, now_ms, calm))
        if at:
            return min(at)
    return None


def _tick(now: float) -> list:
    """One step of the clock: follow date and socket, say what changed without a trade, and return the reads that are due."""
    now_ms = int(now * 1000)
    _S.on = True
    _sync(now_ms)
    jobs = []
    for st in _S.syms.values():
        try:
            due = None if st.reading else _next_read(st, now_ms, st.book.holes(now_ms))
            if due is not None and due <= now_ms:
                st.slot, st.reading = _slot(now_ms), True       # used before it is asked: a failure never buys a second one
                upto = now_ms - _limits().settle
                jobs.append(NS(sym=st.sym, day=_S.date, day_from=_S.prev if st.warm is None else _S.date, open_ms=_S.window[0],
                               upto=upto - upto % _M))
            sig = _signature(_content(st, now_ms))
            if sig != st.sig:
                _publish(st, now_ms)
        except Exception as exc:                                # noqa: BLE001
            _warn(now, "tick", exc)
    return jobs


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


def _warm_up(df, prev: date, open_ms: int) -> dict:
    """{closes, reason}: the 5-minute closes from the prior session's 04:00 up to today's open, on the frame his 5-minute
    charts use. A prior session with a missing regular minute gives none."""
    import pandas as pd
    from daytrading.data import _filter_sessions
    from supply_demand.timeframes import resample_ohlcv
    if not _is_whole(df, prev):
        return {"closes": None, "reason": NO_PRIOR}
    rows = df[df.index < pd.Timestamp(open_ms, unit="ms")]
    rows = rows[~rows.index.duplicated(keep="last")].sort_index()
    return {"closes": resample_ohlcv(_filter_sessions(rows, True, True), "5min")["close"].tolist(), "reason": None}


def _pull(job: NS) -> dict:
    """THE one provider read, in a worker thread: {failed, rows, warm}. Touches no state."""
    from daytrading import data as D
    df = D._fetch_massive_minute(job.sym, job.day_from, job.day, cb=D.new_breaker())
    if D.last_fetch_failed():
        return {"failed": True, "rows": [], "warm": None}
    warm = _warm_up(df, job.day_from, job.open_ms) if job.day_from != job.day else None
    return {"failed": False, "rows": SV.rows_of(df, job.open_ms, job.open_ms + 24 * 60 * _M), "warm": warm}


def _apply(job: NS, answer: Optional[dict], now: float) -> None:
    """An answer onto the book, also when the socket dropped meanwhile: it speaks only about minutes that had ended."""
    st = _S.syms.get(job.sym)
    if st is None or job.day != _S.date:
        return
    st.reading = False
    st.failed = answer is None or answer["failed"]
    if not st.failed:
        if answer["warm"] is not None:
            st.warm = answer["warm"]
        got = st.book.fill(answer["rows"], job.upto)
        st.check["minutes"] += got["minutes"]
        if got["max_vwap_diff"] is not None:
            st.check["max_vwap_diff"] = max(st.check["max_vwap_diff"] or 0.0, got["max_vwap_diff"])
    _publish(st, int(now * 1000))


async def _repair(job: NS) -> None:
    answer = None
    try:
        answer = await asyncio.to_thread(_pull, job)
    except Exception as exc:                                    # noqa: BLE001
        _warn(time.time(), "read of the provider", exc)
    try:
        _apply(job, answer, time.time())
    except Exception as exc:                                    # noqa: BLE001
        _warn(time.time(), "answer", exc)


def _load_engines() -> None:
    """The first import of the engines, off the event loop."""
    from chart_maps import ema_overlay                          # noqa: F401
    from supply_demand import timeframes                        # noqa: F401
    from supply_demand.bounce_room import STALE_PRINT_SEC       # noqa: F401
    from supply_demand.index_ema import _cents
    SV.counts([])
    _cents(0.0)
    _limits()


async def run() -> None:
    """The one task: a tick a second (`live_hub.HUB_POLL_SEC`). Nothing in it can end it but a cancel."""
    try:
        await asyncio.to_thread(_load_engines)
    except Exception as exc:                                    # noqa: BLE001
        _warn(time.time(), "import", exc)
    while True:
        try:
            for job in _tick(time.time()):
                task = asyncio.create_task(_repair(job))
                _tasks.add(task)
                task.add_done_callback(_tasks.discard)
        except Exception as exc:                                # noqa: BLE001
            _warn(time.time(), "tick", exc)
        await asyncio.sleep(_limits().poll)


__all__ = ["EVENT", "FRAME", "TAIL", "PROVIDER_READS", "on_trade", "read", "run", "reset", "whole_minutes"]
