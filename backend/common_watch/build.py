"""Common Watch: the memo and the served answer (contract 5, decision D10, 2026-12-26).

What is held is RAW (each adapter's small plain dict), never a served row: every request judges again on its own clock,
so nothing here can keep an entry alive past its window. The warm-up starts with the first owner request, not at import.

  * stored sources (small Mongo reads): one daemon thread per source, single flight per source; the request waits for them
    at most WARM_RETRY_SEC, so one that hangs holds up nobody else and is not waited for again.
  * heavy sources (their tabs' own memos): one thread walks them in order and stops at the first that is still building, so
    two heavy builds never run together. The request never waits for a read here. It waits only for the walk's first step,
    a comparison of stamps, so a held read known to be out of date says "still building" instead of being shown.
  * a day source that still holds an older session's read says the new one has not arrived. It is never shown as a closed
    session: the newer read hangs, and nobody knows what is in it.
  * any fault stays inside its own source block. A failed read is retried after FAIL_RETRY_SEC, or when the stamp moves.
"""
import hashlib
import json
import logging
import threading
import time
from datetime import datetime
from typing import Any, NamedTuple, Optional
from zoneinfo import ZoneInfo

from . import constants as CC
from . import folds as FO
from . import rank as RK
from . import schema as SC
from . import states as ST

log = logging.getLogger("common_watch.build")
ET = ZoneInfo("America/New_York")
BUILDING_WORDS = SC.SLOT_REASONS["building"]
NOT_ARRIVED_TEXT = "still building: the {day} read has not arrived"
OWN_ROUTE_TEXT = "this chart has its own route"
CHART_SOURCES = (CC.GAJJALA, CC.LUK, CC.STOCKFESSOR, CC.BNF, CC.PATTERNS)
CHART_KEYS = ("state", "source", "symbol", "setup", "kind", "frame", "frame_label", "as_of", "reason", "payload")


class Held(NamedTuple):
    stamp: Any = None
    raw: Optional[dict] = None
    built_at: Optional[datetime] = None
    sec: Optional[float] = None
    fail: Optional[tuple] = None               # (stamp, monotonic, words)
    wait: Optional[str] = None                 # words while the source's own list warms, or its held read is out of date


_LOCK = threading.Lock()
_HELD: dict = {}
_FLIGHT: dict = {}                             # source or group -> its thread
_CHECKED: dict = {"event": threading.Event()}  # set once the running heavy walk has compared every stamp
_GEN = [0]                                     # reset() moves it, so a thread left over from before writes nothing


def reset() -> None:
    """Forget everything (tests)."""
    with _LOCK:
        _GEN[0] += 1
        _HELD.clear()
        _FLIGHT.clear()
        _CHECKED["event"] = threading.Event()


def _default_adapters():
    from . import adapters
    return adapters


def _words(exc: Exception) -> str:
    return f"could not be read: {type(exc).__name__}"


def _put(gen: int, source: str, **kw) -> None:
    with _LOCK:
        if gen == _GEN[0]:
            _HELD[source] = _HELD.get(source, Held())._replace(**kw)


def _held(source: str) -> Held:
    with _LOCK:
        return _HELD.get(source, Held())


def _refresh(source: str, now: datetime, adapters, gen: int) -> bool:
    """One source, once. False = its own list is still building. Never raises."""
    from chart_maps.fallen_tab import FAIL_RETRY_SEC
    stamp = None
    try:
        ad = adapters.get(source)
        stamp = ad.stamp(now)
        h = _held(source)
        if h.raw is not None and h.stamp == stamp:
            _put(gen, source, fail=None, wait=None)
            return True
        if h.fail and h.fail[0] == stamp and time.monotonic() - h.fail[1] < FAIL_RETRY_SEC:
            return True
        t0 = time.monotonic()
        raw = ad.read(now)
        if not isinstance(raw, dict):
            raise SC.SourceUnreadable("the read is not a dict")
        _put(gen, source, stamp=stamp, raw=raw, built_at=now, sec=round(time.monotonic() - t0, 3), fail=None, wait=None)
        return True
    except SC.StillBuilding as exc:
        _put(gen, source, wait=str(exc) or BUILDING_WORDS, fail=None)
        return False
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: %s not read: %s", source, type(exc).__name__)
        _put(gen, source, fail=(stamp, time.monotonic(), _words(exc)), wait=None)
        return True


def _walk_stored(now, adapters, gen) -> None:
    mine = []
    for s in CC.STORED:
        with _LOCK:
            old = _FLIGHT.get(s)
            if gen != _GEN[0] or (old is not None and old.is_alive()):
                continue                                             # an older read of it still hangs: not waited for
            t = threading.Thread(target=_refresh, args=(s, now, adapters, gen), daemon=True, name=f"common_watch.{s}")
            _FLIGHT[s] = t
            t.start()
        mine.append(t)
    end = time.monotonic() + _wait_sec()
    for t in mine:
        t.join(max(0.0, end - time.monotonic()))


def _walk_heavy(now, adapters, gen, checked) -> None:
    try:
        for s in CC.HEAVY:
            h = _held(s)
            if h.raw is None:
                continue
            try:
                if adapters.get(s).stamp(now) != h.stamp:
                    _put(gen, s, wait=BUILDING_WORDS)
            except Exception:                                        # noqa: BLE001 - _refresh says it in words
                _put(gen, s, wait=BUILDING_WORDS)
    finally:
        checked.set()
    for s in CC.HEAVY:
        if not _refresh(s, now, adapters, gen):
            return


def _wait_sec() -> float:
    from chart_maps.oversold_tab import WARM_RETRY_SEC
    return WARM_RETRY_SEC


def kick(group: str, now: datetime, adapters=None) -> threading.Thread:
    """Start the group's walk, or hand back the one that runs."""
    adapters = adapters or _default_adapters()
    with _LOCK:
        t = _FLIGHT.get(group)
        if t is not None and t.is_alive():
            return t
        if group == "stored":
            t = threading.Thread(target=_walk_stored, args=(now, adapters, _GEN[0]), daemon=True, name="common_watch.stored")
        elif group == "heavy":
            _CHECKED["event"] = threading.Event()
            t = threading.Thread(target=_walk_heavy, args=(now, adapters, _GEN[0], _CHECKED["event"]), daemon=True,
                                 name="common_watch.heavy")
        else:
            raise KeyError(group)
        _FLIGHT[group] = t
        t.start()
        return t


# ───────────────────────────────────────────── the served answer (pure) ──────────────────────────────────────────────
def head(now: datetime) -> dict:
    """Trade date and next session from the exchange calendar; a half day closes at 13:00 (reaction.rth_close_time)."""
    from catalysts.medical import reaction as RX
    from chart_maps.gajjala import tab as GT
    from daytrading.data import ET_RTH_OPEN
    et = now.astimezone(ET)
    day = GT.session_for(now)[0]
    nxt = RX.next_market_day(day)
    close = RX.rth_close_time(et.date())
    is_open = day == et.date() and ET_RTH_OPEN <= et.time() < close
    return {"trade_date": day.isoformat(), "trade_date_text": FO.day_text(day.isoformat()),
            "next_session": nxt.isoformat(), "next_session_text": FO.day_text(nxt.isoformat()),
            "session_open": is_open, "session_text": f"open until {close.strftime('%H:%M')} ET" if is_open else "closed"}


def _empty_text(source: str, judged: dict, top: dict) -> Optional[str]:
    """Words for an empty open list. None unless the source was really read: "no data" is not "no setup" (D6)."""
    if judged["status"] not in ("live", "last_session"):
        return None
    if judged["empty_text"]:
        return judged["empty_text"]
    if CC.PLAYBOOK[source] == "day" and judged["status"] != "live":
        return "No session is open."
    tail = f": {top['reason']}" if top["reason_code"] in ("market_correction", "market_unknown") else ""
    return "No qualified setup" + tail


def _awaited(source: str, raw: dict, now: datetime) -> Optional[str]:
    """The session a day source should hold by now (one clock: every pass here opens at the same time), when the held read
    is for another one; None = the held read is the right day's, or a source with no day of its own."""
    from chart_maps.gajjala.tab import session_for
    if CC.PLAYBOOK[source] != "day" or raw.get("session") is None:
        return None
    want = session_for(now)[0].isoformat()
    return None if raw["session"] == want else want


def _status_judged(source: str, h: Held, now: datetime) -> Optional[dict]:
    """The block of a source that has nothing current to judge; None = judge the held read."""
    if h.fail:
        return SC.judged(status="error", status_text=h.fail[2])
    if h.wait or h.raw is None:
        return SC.judged(status="building", status_text=h.wait or BUILDING_WORDS,
                         coverage={"n": None, "of": None, "text": "not read yet"})
    day = _awaited(source, h.raw, now)
    if day:
        return SC.judged(status="building", status_text=NOT_ARRIVED_TEXT.format(day=FO.day_text(day)),
                         coverage={"n": None, "of": None, "text": "not read yet"})
    return None


def _source(source: str, judged: dict, now: datetime) -> dict:
    j = SC.judged(**judged)
    rows = []
    for r in j["rows"]:
        r = SC.row(**{**r, "strategy": source, "playbook": CC.PLAYBOOK[source], "is_top": False})
        if not r["symbol"] or r["side"] not in ("long", "short"):
            raise ValueError("a row without a symbol or a side")
        rows.append(ST.guard(source, ST.state_now(r, now), j, now))
    opened, folded = FO.split(source, rows)
    opened = RK.order(opened)
    picked = None if j["slot_block"] else RK.pick(source, opened, j["status"])
    top = RK.slot(source, j, rows, picked)
    cards, total = FO.distinct(opened, picked)
    for c in cards:
        if not c["is_top"] and not c["why_not"]:
            c["why_not"] = RK.why_not_top(source, c, j)
    empty = None if cards else _empty_text(source, j, top)
    blocked_total = 0
    if not cards:
        cards, blocked_total = FO.blocked(source, rows, j["status"])
    return {"key": source, "name": CC.NAMES[source], "playbook": CC.PLAYBOOK[source], "status": j["status"],
            "status_text": j["status_text"], "trade_date": j["trade_date"], "read_at": j["read_at"],
            "coverage": j["coverage"], "tab": {"label": "Open its tab", "to": CC.TABS[source]}, "top": top,
            "list_total": total, "blocked_total": blocked_total, "cards": cards, "empty_text": empty,
            "folds": folded, "history": FO.history(j), "notes": ST._plain(j["notes"])}


def _clean(block: dict) -> dict:
    """NaN to null, and proof that it encodes: a value that does not must blank this source, not the page."""
    from growth.api import _scrub
    block = _scrub(block)
    json.dumps(block, allow_nan=False)
    return block


def _block(source: str, h: Held, now: datetime, adapters) -> dict:
    try:
        judged = _status_judged(source, h, now)
        if judged is None:
            judged = adapters.get(source).judge(h.raw, now)
        return _clean(_source(source, judged, now))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: %s not judged: %s", source, type(exc).__name__)
        return _clean(_source(source, SC.judged(status="error", status_text=_words(exc)), now))


def assemble(now: datetime, held: dict, adapters) -> dict:
    """PURE over the held raws: judge, state_now, split, pick, serve."""
    from chart_maps.gajjala_watch import constants as WC
    from chart_maps.live_card import CARD_LIVE_SEC
    blocks = [{"key": key, "title": title, "sources": [_block(s, held.get(s, Held()), now, adapters) for s in ss]}
              for key, title, ss in CC.BLOCKS]
    FO.cross_mark(blocks)
    building = any(s["status"] == "building" for b in blocks for s in b["sources"])
    sid = hashlib.sha256(json.dumps(blocks, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return {"state": "on", "title": CC.TITLE, "v": CC.VERSION,
            "server_now": now.astimezone(ET).isoformat(timespec="seconds"), "snapshot_id": sid, "head": head(now),
            "honesty": CC.HONESTY, "order_note": CC.ORDER_NOTE, "building": building,
            "poll_sec": _wait_sec() if building else CARD_LIVE_SEC,
            "gg_watch": {"label": WC.TAB_LABEL, "to": CC.GG_WATCH_TO}, "blocks": blocks}


def snapshot(now: Optional[datetime] = None, *, adapters=None) -> dict:
    """The owner's answer. Waits at most WARM_RETRY_SEC in all, then serves what is held, each source in its own words."""
    adapters = adapters or _default_adapters()
    now = now or datetime.now(ET)
    end = time.monotonic() + _wait_sec()
    stored = kick("stored", now, adapters)
    kick("heavy", now, adapters)
    with _LOCK:
        checked = _CHECKED["event"]
        known = any(_HELD.get(s, Held()).raw is not None for s in CC.HEAVY)
    stored.join(max(0.0, end - time.monotonic()))
    if known:
        checked.wait(max(0.0, end - time.monotonic()))
    with _LOCK:
        held = dict(_HELD)
    return assemble(now, held, adapters)


def chart(source: str, symbol: str, setup: Optional[str], now: datetime, *, adapters=None, rich: bool = False) -> dict:
    """One card's chart, contract 2.3. A fault is words on that card only. `rich` reaches the Gajjala adapter only."""
    base = {**dict.fromkeys(CHART_KEYS), "state": "error", "source": source, "symbol": symbol, "setup": setup}
    if source not in CHART_SOURCES:
        return {**base, "reason": OWN_ROUTE_TEXT}
    try:
        extra = {"rich": True} if rich is True and source == CC.GAJJALA else {}
        got = (adapters or _default_adapters()).get(source).chart(symbol, setup, now, **extra)
        return _clean({**base, **{k: got[k] for k in CHART_KEYS if k in got}, "source": source, "symbol": symbol})
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: %s chart failed: %s", source, type(exc).__name__)
        return {**base, "reason": type(exc).__name__}
