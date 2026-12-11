"""🏷 GG tape tags ON TAP — ONE name's tape, read when he opens its ⓘ / ⋯ (spec tapetap rev 2 §3.5, package be-on-tap,
2026-12-10). His pick 2026-12-10: "🅿️ now, tape on tap" — the tape tags (⚖️ ⚡ 🧱 🌑 🛒) are read for one name only
when he opens it, the way the Tape tab reads a name.

Called ONLY inside asyncio.to_thread (the tvc_bars.body shape). INFO ONLY — never a filter, sort, gate, push, alert,
lane or Auto-Pilot input. No Mongo. No write. The fetch is reached through tape_read (the house whole-day
`tape.fetch_trades`, the Tape tab's windows, trades only, tick rule); this file imports nothing from orderflow.

  * ONE ON-TAP name is read at a time (a mutex, no number). A second request for the SAME name waits WAIT_SEC for the
    read in flight and answers THAT read's outcome, its failure included; any other name is answered busy at once.
  * Cache key = (session, 5-minute target, symbol). Kept for the bucket: a read that is a FACT of its window — ok,
    thin, no prints, truncated. Never kept: a transport failure (error, rate_limited), bad, busy. No TTL number.
  * Only a listed-ticker shape is read (`gajjala_watch.store.normalize`); anything else is `bad_symbol`, nothing fetched.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala_watch import constants as WC
from chart_maps.gg_tags import constants as C

log = logging.getLogger("chart_maps.gg_tags.on_tap")
ET = ZoneInfo("America/New_York")

READ_STATES = ("ok", "unread")
WAIT_SEC = WC.RUNCHART_WAIT_SEC      # reuse — a request waits this long for the SAME name's read in flight, then answers busy
BAD_SYMBOL = "bad_symbol"

_LOCK = threading.Lock()             # guards the two dicts only, never held across a fetch
_FLIGHT: dict = {}                   # key → Flight. NEVER more than ONE entry: one ON-TAP name is read at a time. The Tape tab
                                     # scan (this process) and the cron's tape readers are NOT behind this gate · HIS CALL 20
_CACHE: dict = {}                    # key → {"read": dict, "read_at": datetime}; entries of the CURRENT (session, target) only


@dataclass
class Flight:                        # the read in flight; its outcome rides here so a joiner answers what the reader got
    event: threading.Event
    outcome: Optional[dict] = None   # set by the reader BEFORE event.set(); still None after set() = the reader raised
    read_at: Optional[datetime] = None


@dataclass
class Deps:
    tr: object = None                # None → chart_maps.gg_tags.tape_read (QF names are read off tr.QF — serve._qf's rule)
    fetch: Optional[Callable] = None # None → tape_read's default (tape.fetch_trades at call time)
    clock: Callable = time.monotonic


def reset() -> None:
    """Tests only: clears _FLIGHT and _CACHE."""
    with _LOCK:
        _FLIGHT.clear()
        _CACHE.clear()


def _sv():
    from chart_maps.gg_tags import serve as SV
    return SV


def _keeps(outcome, tr) -> bool:
    """True for a read that is a FACT of its window, kept for the bucket: state ok / thin / no_prints, or failed with
    why == tr.FAULTS[1] ("truncated": a window past the page cap repeats on every pull). False for a transport failure
    (error, rate_limited), bad, busy, anything else."""
    if not isinstance(outcome, dict):
        return False
    ds = tr.DAY_STATES                                  # ("ok", "no_prints", "thin", "failed")
    st = outcome.get("state")
    if st in (ds[0], ds[1], ds[2]):
        return True
    return st == ds[3] and outcome.get("why") == tr.FAULTS[1]


def _symbol(raw) -> Optional[str]:
    """ONE listed-ticker name in the house spelling, else None. "A,B" is refused (never the first of the list); the
    shape is the house validator's (`gajjala_watch.store.normalize`, the one tvc_bars.body calls)."""
    if not isinstance(raw, str):
        return None
    names = _sv().parse_symbols(raw)
    if len(names) != 1:
        return None
    from chart_maps.gajjala_watch import store as WST
    return WST.normalize(names[0])


def read(symbol, now=None, *, deps=None, wait_sec=None) -> dict:
    """The served body. Never raises an Exception (a BaseException passes through, the gate released)."""
    deps = deps or Deps()
    try:
        SV = _sv()
        if not SV._sib("runner").enabled():
            return {"state": "off"}
        sym = _symbol(symbol)
        if sym is None:
            return {"state": "error", "reason": BAD_SYMBOL}
        from rotation.api import _scrub
        from chart_maps.gajjala import tab
        from chart_maps.gajjala_watch import colls as CO
        TR = deps.tr if deps.tr is not None else SV._sib("tape_read")
        QF = TR.QF
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        session, is_today, live = tab.session_for(now)
        siso = session.isoformat()
        end_m = QF._min(QF.TAPE_END_HM)
        target_m = TR.target_m(now.astimezone(ET)) if is_today else end_m
        final = (not live) and target_m == end_m
        key = (siso, QF._hm_s(target_m), CO.fold(sym))

        def body(outcome, read_at=None, cached=False) -> dict:
            return _scrub(SV.read_body(sym, siso, live=live, now=now, outcome=outcome, read_at=read_at, final=final,
                                       cached=cached))

        flight = None
        with _LOCK:
            for k in [k for k in _CACHE if k[:2] != key[:2]]:
                _CACHE.pop(k, None)
            hit = _CACHE.get(key)
            if hit is not None:
                role = "hit"
            elif key in _FLIGHT:
                role, flight = "join", _FLIGHT[key]
            elif _FLIGHT:
                role = "busy"
            else:
                role, flight = "read", Flight(event=threading.Event())
                _FLIGHT[key] = flight

        if role == "hit":
            return body(hit["read"], hit["read_at"], cached=True)
        if role == "busy":
            return body({"state": SV.STATE_BUSY})
        if role == "join":
            if not flight.event.wait(float(WAIT_SEC if wait_sec is None else wait_sec)):
                return body({"state": SV.STATE_BUSY})
            if isinstance(flight.outcome, dict):
                return body(flight.outcome, flight.read_at, cached=_keeps(flight.outcome, TR))
            return body({"state": TR.DAY_STATES[3], "why": TR.FAULTS[2]})

        try:
            t0 = deps.clock()
            outcome = TR.read_day(sym, session, target_m, fetch=deps.fetch)
            elapsed = max(0.0, float(deps.clock() - t0))
            read_at = now + timedelta(seconds=elapsed)
            flight.outcome, flight.read_at = outcome, read_at
            if _keeps(outcome, TR):
                with _LOCK:
                    _CACHE[key] = {"read": outcome, "read_at": read_at}
            o = outcome if isinstance(outcome, dict) else {}
            log.info("gg tape read: %s %s — n %s, %.1f s", sym, o.get("state") if o.get("state") != TR.DAY_STATES[3]
                     else f"{o.get('state')} {o.get('why')}", o.get("n"), elapsed)
        finally:
            with _LOCK:
                if _FLIGHT.get(key) is flight:
                    _FLIGHT.pop(key, None)
            flight.event.set()
        return body(outcome, read_at)
    except Exception as exc:                                    # noqa: BLE001 — never a 500
        log.warning("gg tape read: failed: %s", type(exc).__name__)
        return {"state": "error", "reason": type(exc).__name__}
