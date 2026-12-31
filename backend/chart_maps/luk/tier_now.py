"""🥇 Luk tier boxes — today's stored facts per name, each with its own time (Ajay via Dot 2026-12-30).

The ask: "Preserve completed daily tier/prior close as dated historical, show separate cached/WS current price + RTH VWAP,
timestamp, per-ticker stale/unavailable/no-print ... retain original trigger/stop ... no new provider calls or forced scan".

READ-ONLY over what is already in Mongo: at most four finds (saved lists, Luk's reads, the quote cache, splits on file), no
provider request, no write. It states facts and their times; the page judges how old they are, because they age while it
sits. A tier, a plan and Luk's own state are never changed or recomputed here. DISPLAY ONLY, UNMEASURED.

ONE ENGINE PER CONCEPT
  session            `tab.session_for`, the board's own (00:00 to 04:00 ET is still the prior session)
  stored close       `sector_undercuts_view._last_today` (bars are stamped by their END)
  open / close       `daytrading.session_vwap.window` (half days; an unknown calendar is no session)
  RTH VWAP           `daytrading.indicators.vwap_session` over the stored 5-minute bars
  splits             `undercut_run._splits_today` over the stored split list

SILENCE IS NOT "NO PRINT". A read can stop before the first regular bar: MSTR 2026-12-22 holds one 04:05 bar, read 04:06,
on a day it traded 41.6M shares. So `no_bar` needs a read AFTER the first bar could be on file; before that it is
`read_early`. The quote cache's own average is a rolling window, not the session's: it is never read here. Its `ts` is
restamped on every merge, so only `trade_ts` dates a price.

What is missing is null with its reason, never 0.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime
from datetime import time as dtime
from typing import Callable, Optional

from catalysts.medical.reaction import next_market_day
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as V
from daytrading.session_vwap import ET, MINUTE_MS, window
from supply_demand.bounce_room import STALE_PRINT_SEC
from supply_demand.index_header import LIVE_SOURCE

from . import constants as LC
from .sector_undercuts import SETUP
from .sector_undercuts_view import _last_today
from .variant import LUK

log = logging.getLogger("chart_maps.luk.tier_now")

OK, UNAVAILABLE = "ok", "unavailable"
NOT_READ, READ_EARLY, NO_BAR, UNREADABLE = "not_read", "read_early", "no_bar", "unreadable"
NO_OPEN_BAR, NO_VOLUME = "no_open_bar", "no_volume"
QUOTES = "live_quote_cache"
FRAME = "5m"
KEYS = ("state", "fault_text", "server_ms", "session", "open_ms", "first_bar_ms", "close_ms", "next_session_ms",
        "stream_sec", "stored_sec", "reask_sec", "near_pct", "names")
NAME_KEYS = ("stored", "stored_why", "read_ms", "cached", "vwap", "vwap_why", "plan", "split_today")
NO_LIST_TEXT = "no saved Luk list to read"
NO_CALENDAR_TEXT = "no session calendar for this date"
FAULT_TEXT = "the stored read failed"
_READ_FIELDS = {"symbol": 1, "date": 1, "at": 1, "tile.bars5": 1,
                **{f"setups.{SETUP}.{k}": 1 for k in ("state", "trigger", "stop", "entry_bar_t", "as_of_bar_t")}}
_QUOTE_FIELDS = {"_id": 0, "symbol": 1, "price": 1, "source": 1, "trade_ts": 1}


def on() -> bool:
    return bool(LC.LUK_TIER_NOW_ON and LC.LUK_TIER_BOXES_ON)


# ── small reads ────────────────────────────────────────────────────────────────────────────────────────────────
def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _positive(v) -> bool:
    return _number(v) and v > 0


def _ms(at: datetime) -> int:
    """Epoch ms; a naive time is UTC (the store's own rule)."""
    return int(GS._utc(at).timestamp() * 1000)


def _stamp_ms(stamp: str) -> int:
    """A bar stamp "YYYY-MM-DD HH:MM" (ET) in epoch ms."""
    return _ms(datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=ET))


def _step_ms() -> int:
    return V.frame_minutes(FRAME, LUK) * MINUTE_MS


def _first_bar_ms(open_ms: int) -> int:
    """Before this moment no regular 5-minute bar can be on file."""
    return open_ms + _step_ms() + GC.BAR_SETTLE_SEC * 1000


def _next_session_ms(session: date) -> Optional[int]:
    """When `tab.session_for` moves on to the next session; None when that day's calendar is not known."""
    try:
        day = next_market_day(session)
        if window(day) is None:
            return None
        return _ms(datetime.combine(day, dtime.fromisoformat(LC.LUK_PASS_OPEN_ET), tzinfo=ET))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_now: next session not known: %s", type(exc).__name__)
        return None


def _bars_of(doc) -> list:
    return ((doc or {}).get("tile") or {}).get("bars5") or []


def _regular(bars5, session: date) -> list:
    """[(end_ms, bar)] of the session's regular bars: ET stamp after the open, up to the close (`_last_today`'s rule)."""
    span = window(session)
    if span is None:
        raise ValueError(NO_CALENDAR_TEXT)
    day, out = session.isoformat(), []
    for bar in bars5 or []:
        stamp = str(bar.get("t") or "")
        if stamp[:10] == day:
            end = _stamp_ms(stamp[:16])
            if span[0] < end <= span[1]:
                out.append((end, bar))
    return out


def _read_ms(doc) -> Optional[int]:
    at = (doc or {}).get("at")
    return _ms(at) if isinstance(at, datetime) else None


def _silence(doc, first_bar_ms: int) -> str:
    """Why a doc holds no regular bar: read too early to have one, or read later and still none. Its `at` decides."""
    at = _read_ms(doc)
    if at is None:
        return UNREADABLE
    return READ_EARLY if at < first_bar_ms else NO_BAR


# ── the facts of one name ──────────────────────────────────────────────────────────────────────────────────────
def _stored_of(doc: dict, session: date, first_bar_ms: int) -> tuple:
    """({"price", "at_ms"} | None, why | None): Luk's newest regular-session 5-minute close."""
    try:
        last = _last_today(doc, session)
        if last is not None and _positive(last["price"]):
            return {"price": last["price"], "at_ms": _stamp_ms(f"{last['session']} {last['at']}")}, None
        return None, UNREADABLE if _regular(_bars_of(doc), session) else _silence(doc, first_bar_ms)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("luk.tier_now: a stored close could not be read: %s", type(exc).__name__)
        return None, UNREADABLE


def vwap_of(bars5: list, session: date) -> tuple:
    """({"value", "at_ms"} | None, why | None): the regular-session VWAP of the stored 5-minute bars, to the last one. The
    first bar must be the opening one (the rule of `session_vwap.Book._opened`); one unusable bar makes the sum unreadable."""
    try:
        rows = _regular(bars5, session)
        if not rows:
            return None, NO_BAR
        ends = [end for end, _bar in rows]
        if any(b <= a for a, b in zip(ends, ends[1:])) or not all(
                _positive(b.get(k)) for _end, b in rows for k in ("h", "l", "c")) or not all(
                _number(b.get("v")) and b["v"] >= 0 for _end, b in rows):
            return None, UNREADABLE
        if ends[0] != window(session)[0] + _step_ms():
            return None, NO_OPEN_BAR
        if sum(b["v"] for _end, b in rows) <= 0:
            return None, NO_VOLUME
        import pandas as pd
        from daytrading.indicators import vwap_session
        frame = pd.DataFrame({name: [float(b[k]) for _end, b in rows] for name, k in
                              (("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v"))},
                             index=pd.to_datetime([end - _step_ms() for end in ends], unit="ms"))
        frame["session"] = "rth"
        value = float(vwap_session(frame, session="rth").iloc[-1])
        return ({"value": value, "at_ms": ends[-1]}, None) if _positive(value) else (None, UNREADABLE)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("luk.tier_now: a VWAP could not be read: %s", type(exc).__name__)
        return None, UNREADABLE


def plan_of(doc: dict) -> Optional[dict]:
    """Luk's stored pullback levels exactly as stored, or None. Never recomputed, never compared with a price here."""
    try:
        read = ((doc or {}).get("setups") or {}).get(SETUP) or {}
        if read.get("state") in (None, "none") or not _positive(read.get("trigger")):
            return None
        stamp = read.get("entry_bar_t") or read.get("as_of_bar_t")
        return {"setup": SETUP, "trigger": read["trigger"], "stop": read["stop"] if _positive(read.get("stop")) else None,
                "at_ms": _stamp_ms(str(stamp)[:16]) if stamp else None, "stopped": read["state"] == "stopped"}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("luk.tier_now: a stored plan could not be read: %s", type(exc).__name__)
        return None


def _cached_of(quote, session: date, now_ms: int) -> Optional[dict]:
    """The quote cache's last trade, dated by the trade's own time: only a live-source print of this session."""
    q = quote if isinstance(quote, dict) else {}
    at, price = q.get("trade_ts"), q.get("price")
    if q.get("source") != LIVE_SOURCE or not _positive(at) or not _positive(price) or at > now_ms:
        return None
    if datetime.fromtimestamp(at / 1000, ET).date() != session:
        return None
    return {"price": price, "at_ms": int(at)}


def _name(doc, reads_ok: bool, quote, session: date, first_bar_ms: int, now_ms: int, split) -> dict:
    row = dict.fromkeys(NAME_KEYS)
    row.update(cached=_cached_of(quote, session, now_ms), split_today=split)
    if doc is None:
        row["stored_why"] = row["vwap_why"] = NOT_READ if reads_ok else UNREADABLE
        return row
    row["stored"], row["stored_why"] = _stored_of(doc, session, first_bar_ms)
    row["read_ms"] = _read_ms(doc)
    row["vwap"], why = vwap_of(_bars_of(doc), session)
    row["vwap_why"] = _silence(doc, first_bar_ms) if why == NO_BAR else why
    row["plan"] = plan_of(doc)
    return row


# ── the finds ──────────────────────────────────────────────────────────────────────────────────────────────────
def _find_reads(store, session: date, syms: list) -> list:
    c = store.coll(GS.READS)
    if c is None:
        raise RuntimeError("no store")
    return list(c.find({"_id": {"$in": [GS.key(session, s) for s in syms]}}, _READ_FIELDS))


def _find_quotes(syms: list) -> list:
    c = GS._coll(QUOTES)
    if c is None:
        raise RuntimeError("no store")
    return list(c.find({"symbol": {"$in": syms}}, _QUOTE_FIELDS))


def _by_symbol(what: str, fn: Callable, keep=lambda d: True) -> tuple:
    """({SYM: doc}, did the find answer)."""
    try:
        return {str(d.get("symbol") or "").upper(): d for d in fn() or [] if keep(d)}, True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_now: %s not read: %s", what, type(exc).__name__)
        return {}, False


# ── the block ──────────────────────────────────────────────────────────────────────────────────────────────────
def _head() -> dict:
    out = dict.fromkeys(KEYS)
    out.update(state=OK, stream_sec=STALE_PRINT_SEC, stored_sec=GC.STALE_AFTER_SEC, reask_sec=GC.PASS_CADENCE_SEC,
               near_pct=LC.LUK_TIER_NEAR_PCT, names={})
    return out


def _fill(out: dict, symbols, now, store, reads_fn, quotes_fn, splits_fn) -> None:
    from . import tab as LT
    from . import tier_boxes as TB
    session = LT.session_for(now)[0]
    iso = out["session"] = session.isoformat()
    span = window(session)
    if span is None:
        out.update(state=UNAVAILABLE, fault_text=NO_CALENDAR_TEXT)
        return
    first = _first_bar_ms(span[0])
    out.update(open_ms=span[0], first_bar_ms=first, close_ms=span[1], next_session_ms=_next_session_ms(session))
    if store is None and (symbols is None or reads_fn is None):
        from . import store as LS
        store = LS.default()
    given = [s for s, _lists in TB.names_of(TB.newest_screens(store))] if symbols is None else symbols
    syms = list(dict.fromkeys(s for s in (str(x or "").strip().upper() for x in given) if s))
    if not syms:
        out.update(state=UNAVAILABLE, fault_text=NO_LIST_TEXT)
        return
    reads, reads_ok = _by_symbol("Luk's reads", lambda: (reads_fn(session, syms) if reads_fn else _find_reads(store, session, syms)),
                                 keep=lambda d: str(d.get("date") or "")[:10] == iso)
    quotes, quotes_ok = _by_symbol("the quote cache", lambda: (quotes_fn or _find_quotes)(syms))
    if not reads_ok and not quotes_ok:
        out.update(state=UNAVAILABLE, fault_text=FAULT_TEXT)
    from .undercut_run import _splits_today
    split, split_ok = _splits_today(syms, iso, splits_fn)
    now_ms = _ms(now) if now else _ms(datetime.now(ET))         # after the finds: a trade landing meanwhile is not "later"
    out["names"] = {s: _name(reads.get(s), reads_ok, quotes.get(s), session, first, now_ms, (s in split) if split_ok else None)
                    for s in syms}


def block(symbols=None, now=None, *, store=None, reads_fn=None, quotes_fn=None, splits_fn=None) -> dict:
    """The served block (KEYS, NAME_KEYS). `symbols` None = the names of the newest saved Luk lists. `reads_fn(session,
    syms)`, `quotes_fn(syms)` and `splits_fn(syms)` replace the three finds. Never raises."""
    out = _head()
    try:
        _fill(out, symbols, now, store, reads_fn, quotes_fn, splits_fn)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.tier_now: block failed: %s", type(exc).__name__)
        out.update(state=UNAVAILABLE, fault_text=FAULT_TEXT, names={})
    out["server_ms"] = _ms(now) if now else _ms(datetime.now(ET))
    return out
