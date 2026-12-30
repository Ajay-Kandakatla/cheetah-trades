"""🔔 The setup watch — classify one stored engine read into one event (spec §3.2-§3.4, 2026-12-30). PURE: no store, no
network, no sender, no wall clock; every clock is an argument.

NO DETECTOR. The opening range high, the stop, the 3% no-chase rule, the 5% and half-ADR caps and the A+ decision are the
engine's (`chart_maps.luk.detectors`): a state here is only ever a NAME for what the read already says. The one thing the
engine leaves open is derived: it reads `forming` all day, so "the window is over" is judged on the later of the name's
own 5-minute bar and the pass's latest settled 5-minute close (`window_over`).

`why_not` collects EVERY reason an event is not sent; empty = sendable. Its order is the spec's.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple, Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala.ledger import _D, plan_of
from chart_maps.luk import alerts as AL
from chart_maps.luk import bars as LB
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from chart_maps.luk import variant as VL
from chart_maps.luk.variant import LUK
from daytrading.data import ET_RTH_OPEN

from . import constants as WC

ET = ZoneInfo("America/New_York")
STAMP_FMT = "%Y-%m-%d %H:%M"
SCHEMA = 1
ORH, POT, MEM = "ORH", "POT", "MEM"
FORMING, CONFIRMED, EARLIER, EXPIRED = "forming", "confirmed_aplus", "triggered_earlier", "expired"
BUILDING, ARMED, NEW = "building", "armed", "new"
TERMINAL = (CONFIRMED, EARLIER)                       # once known, nothing more for that name's opening range
RECORD_ONLY = (EXPIRED, NEW)
BREAK, WAITING = "break", "forming"                   # quote_state's two kinds
RING, REREAD, GAJJALA_READ = "ring", "reread", "gajjala"
DAILY_MISSING = "daily screen not judged: no daily bars yet"
NO_FIRST_CANDLE_REASON = "no first 1-minute candle yet"   # the detector's own reason (a test reads it off the detector)
_STEP_MIN = GC.PASS_CADENCE_SEC // 60
BAR_SOURCE = {"luk": "Massive 1-minute bars, Luk pass", "gajjala": "Massive {n}-minute bars, Gajjala pass"}
QUOTE_SOURCE = {"luk": "Massive snapshot last trade, same pass", "gajjala": "Massive snapshot last trade, Luk pass"}
LIST_SOURCE = {"luk": "Luk's saved lists", "gajjala": "Gajjala's saved board"}
WHY_CODES = ("mode_shadow", "config", "state_not_chosen", "no_channel", "gajjala_own_route", "reread_only",
             "daily_not_judged", "limit_not_chosen", "late", "unverified", "outside_rth", "closed_day",
             "older_route_live", "gajjala_first_15", "cooldown", "replayed_clock", "pass_over_budget")


class Quote(NamedTuple):
    px: Optional[float]
    at: Optional[datetime]                            # aware, ET


NO_QUOTE = Quote(None, None)


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def utc(t) -> Optional[datetime]:
    """A stored clock → aware UTC (a naive datetime = UTC, the Mongo client). Not a datetime → None."""
    if not isinstance(t, datetime):
        return None
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def et(t) -> Optional[datetime]:
    u = utc(t)
    return None if u is None else u.astimezone(ET)


def hhmm(t) -> Optional[str]:
    e = et(t)
    return None if e is None else e.strftime("%H:%M")


def iso_sec(t) -> Optional[str]:
    """An ET ISO stamp to the second."""
    e = et(t)
    return None if e is None else e.replace(microsecond=0).isoformat()


def _iso(session) -> str:
    return session.isoformat() if isinstance(session, (date, datetime)) else str(session)


def event_id(family: str, session_iso: str, sym: str, setup: str, state: str) -> str:
    return f"{family}:{session_iso}|{(sym or '').upper()}|{setup}|{state}"


def _ms(t: datetime) -> datetime:
    return t.replace(microsecond=t.microsecond // 1000 * 1000)


def same_pass(a, b) -> bool:
    """Two pass clocks, floored to the millisecond the store keeps; a naive one is UTC. Not a clock → False."""
    a, b = utc(a), utc(b)
    return a is not None and b is not None and _ms(a) == _ms(b)


def newer(a, b) -> bool:
    """Clock `a` is later than `b`, both floored the same way (`b` None → True)."""
    a, b = utc(a), utc(b)
    return a is not None and (b is None or _ms(a) > _ms(b))


# ── the window ───────────────────────────────────────────────────────────────────────────────────────────────────
def settled_t5(now) -> str:
    """The latest 5-minute mark at least GC.BAR_SETTLE_SEC old at `now`, as an ET bar stamp."""
    t = et(now) - timedelta(seconds=GC.BAR_SETTLE_SEC)
    return t.replace(minute=t.minute // _STEP_MIN * _STEP_MIN, second=0, microsecond=0).strftime(STAMP_FMT)


def window_over(as_of_bar_t5, now) -> bool:
    """No later 5-minute candle can still be inside his window: the frame of the NEXT close after the later of the
    name's bar and `settled_t5(now)` is None (`luk.bars.frame_for_close`). An unreadable stamp → over."""
    bar = GA.bar_close_et(as_of_bar_t5)
    if bar is None:
        return True
    last = max(bar, GA.bar_close_et(settled_t5(now)))
    return LB.frame_for_close(last + timedelta(minutes=_STEP_MIN), switch_min=LC.LUK_ORH_SWITCH_MIN) is None


# ── the opening range ────────────────────────────────────────────────────────────────────────────────────────────
def lag_of(bar_t, at) -> Optional[float]:
    """Seconds from the close of candle `bar_t` to the clock `at`; None when either cannot be read."""
    bar, at = GA.bar_close_et(bar_t), utc(at)
    return None if bar is None or at is None else round((at - utc(bar)).total_seconds(), 3)


def _past_engine_age(lag) -> bool:
    """Older than the engine's own age limit for a Luk A+ (`GA.max_entry_age_sec`), the one its ring gate uses."""
    return lag is not None and lag > GA.max_entry_age_sec(LUK)


def orh_state(read, *, known: set, forming_on_file: bool, baseline: bool, as_of_bar_t5, now, at=None) -> Optional[str]:
    """The state an opening-range read is recorded as, or None. `known` = this name's ORH states on file or in the
    baseline; `forming_on_file` = a forming EVENT was written. Confirmed only from the engine's own `aplus`, first seen
    inside the engine's own age limit: on a thin name the break candle stays the latest one, so the engine can say `aplus`
    long after it. `at` = the clock the event is stored with (None = the pass clock)."""
    if set(known or ()) & set(TERMINAL):
        return None
    read = read if isinstance(read, dict) else {}
    s = read.get("state")
    if s == "aplus":
        late = _past_engine_age(lag_of(read.get("entry_bar_t"), now if at is None else at))
        return EARLIER if baseline or late else CONFIRMED
    if s in ("triggered", "stopped"):
        return EARLIER
    ended = (s == "forming" and window_over(as_of_bar_t5, now)) or (s == "listed"
                                                                 and read.get("listed_why") == DT.window_why())
    if ended:
        return EXPIRED if forming_on_file and not baseline else None
    if s == "forming":
        return None if baseline else FORMING
    return None


def _crit_of(criteria, key: str) -> Optional[dict]:
    return next((c for c in criteria or [] if isinstance(c, dict) and c.get("key") == key), None)


def not_aplus_reason(read) -> Optional[str]:
    """Why an opening-range read is neither a state nor an A+: "chase" | "stop_too_wide" (listed) | "no_first_candle" |
    "not_judged" (none). None for every other read, and for a break after the window (that one ends the window)."""
    read = read if isinstance(read, dict) else {}
    s = read.get("state")
    if s == "listed":
        why = read.get("listed_why")
        if why == DT.chase_why():
            return "chase"
        if why == DT.window_why():
            return None
        c = _crit_of(read.get("criteria"), "stop_width")
        return "stop_too_wide" if c is not None and c.get("ok") is False else "not_judged"
    if s == "none":
        return "no_first_candle" if read.get("reason") == NO_FIRST_CANDLE_REASON else "not_judged"
    return None


# ── the daily facts and the criteria words ───────────────────────────────────────────────────────────────────────
def daily_judged(facts) -> bool:
    """Daily bars were on file for this name: a non-empty facts dict that is not a deferred slot."""
    return isinstance(facts, dict) and len(facts) > 0 and "pending" not in facts


def _adr(facts) -> Optional[float]:
    return num(facts.get("adr20_pct")) if daily_judged(facts) else None


def precheck(read, facts) -> list:
    """The read's criteria. On a `forming` read (which carries only its head criteria and the break) the engine's two
    remaining rules are asked ahead of time: `DT.chase` and `DT.stop_plan`'s own `too_wide`, in the labels the engine
    prints on a break. No stop yet → ok None. Any other state → the engine's list as it is."""
    read = read if isinstance(read, dict) else {}
    crits = [c for c in read.get("criteria") or [] if isinstance(c, dict)]
    if read.get("state") != "forming":
        return crits
    trigger, lod = num(read.get("trigger")), num(read.get("lod"))
    plan = DT.stop_plan(trigger, lod, None, _adr(facts))
    risk, wide = plan["risk_pct"], plan["too_wide"]
    known = trigger is not None and lod is not None and lod > 0
    dist = float((_D(trigger) / _D(lod) - 1) * 100) if known else None
    return crits + [
        DT.crit("no_chase", f"within {LC.LUK_NO_CHASE_PCT:g}% of the low of day",
                (not DT.chase(trigger, lod)) if known else None,
                "—" if dist is None else f"{dist:.1f}% above the low of day {DT._px(lod)}",
                f"a trigger at most {LC.LUK_NO_CHASE_PCT:g}% above the low of day"),
        DT.crit("stop_width", f"stop within {LC.LUK_STOP_MAX_PCT:g}% and half the {LC.LUK_ADR_SESSIONS:g}-day ADR",
                None if wide is None else not wide,
                "—" if risk is None else f"{risk:.1f}% risk" + (f" · {plan['why']}" if plan["why"] else ""),
                f"a stop at most {LC.LUK_STOP_MAX_PCT:g}% under the trigger and inside half the ADR")]


def _split(pairs) -> tuple:
    return [label for label, ok in pairs if ok is True], [label for label, ok in pairs if ok is not True]


def words_of(criteria, facts) -> tuple:
    """(met, missing) — the one rule for a Luk read: ok True → met, else missing. An unknown ADR never changes an ok;
    it changes the stop's label. No daily facts → the daily line is missing too."""
    half = f"stop within {LC.LUK_STOP_MAX_PCT:g}% · half-ADR not judged"
    met, missing = _split([(half if c.get("key") == "stop_width" and _adr(facts) is None else c.get("label"),
                            c.get("ok")) for c in criteria or [] if isinstance(c, dict)])
    if not daily_judged(facts):
        missing.append(DAILY_MISSING)
    return met, missing


# ── the price and the age ────────────────────────────────────────────────────────────────────────────────────────
def quote_state(kind: str, *, trigger, lod, bar_t, quote) -> str:
    """What the pass's own last trade says about the read. kind "break": it must sit above the trigger and inside the
    engine's no-chase distance; "forming": not above the trigger yet. A trade older than the candle proves nothing."""
    px, at = num(quote.px) if quote else None, utc(quote.at) if quote else None
    if px is None or px <= 0 or at is None:
        return "missing"
    bar = GA.bar_close_et(bar_t)
    if bar is None or at < bar:
        return "older_than_bar"
    trig = num(trigger)
    if trig is None:
        return "not_applicable"
    above = _D(px) > _D(trig)
    if kind == BREAK:
        if not above:
            return "not_above_trigger"
        return "past_no_chase" if DT.chase(px, num(lod)) else "confirmed"
    return "already_through" if above else "confirmed"


def _limit() -> Optional[float]:
    v = WC.FRESH_LIMIT_SEC
    return float(v) if v is not None and WC._positive(v) else None


def timing_of(state: str, *, lag_sec, qstate) -> str:
    if state in RECORD_ONLY:
        return "record_only"
    lag, limit = num(lag_sec), _limit()
    if (state == EARLIER or lag is None or lag < 0 or _past_engine_age(lag)
            or (limit is not None and lag > limit)):
        return "late"
    if qstate not in ("confirmed", "not_applicable"):
        return "unverified"
    return "no_limit" if limit is None else "within_limit"


# ── events ───────────────────────────────────────────────────────────────────────────────────────────────────────
def plan_from(trigger, stop) -> dict:
    """{trigger, stop, risk_pct, r_usd} of a stored level pair that carries no R of its own (a Gajjala potential):
    `gajjala.ledger.plan_of`'s R and the risk as a percent of the trigger."""
    t, s = num(trigger), num(stop)
    plan, r = plan_of(t, s)
    risk = float((_D(t) - _D(s)) / _D(t) * 100) if plan == "ok" else None
    return {"trigger": t, "stop": s, "stop_src": None, "risk_pct": risk, "r_usd": r, "lod": None}


def _phase(now) -> str:
    return "pre" if et(now).time().replace(tzinfo=None) < ET_RTH_OPEN else "rth"


def _bar_source(board: str, frame) -> str:
    return BAR_SOURCE[board].format(n=GA.FRAME_MINUTES.get(frame, GA.FRAME_MINUTES["5m"]))


def make_event(family: str, state: str, sym: str, setup: str, *, session_iso, now, at, board, read_src, lists, frame,
               bar_t, plan, criteria, facts, quote, engine_state, own_route=None) -> dict:
    """One ORH / POT event (spec §3.4) without `why_not`, `draft`, `push` and the write clock. `now` = the source pass's
    clock, `at` = when it was judged; `plan` = the read's own numbers. A Gajjala read has no Luk daily screen."""
    sym = (sym or "").upper()
    quote = quote or NO_QUOTE
    lag = lag_of(bar_t, at)
    kind = BREAK if state in TERMINAL else WAITING
    qs = quote_state(kind, trigger=plan.get("trigger"), lod=plan.get("lod"), bar_t=bar_t, quote=quote)
    crits = [dict(c) for c in criteria or [] if isinstance(c, dict)]
    luk = board == "luk"
    met, missing = words_of(crits, facts) if luk else _split([(c.get("label"), c.get("ok")) for c in crits])
    return {"_id": event_id(family, session_iso, sym, setup, state), "rec": "event", "schema": SCHEMA,
            "family": family, "date": session_iso, "symbol": sym, "setup": setup, "state": state, "board": board,
            "phase": _phase(now), "lists": dict(lists or {}), "engine_state": engine_state, "read_src": read_src,
            "frame": frame, "bar_t": bar_t, "trigger": plan.get("trigger"), "stop": plan.get("stop"),
            "stop_src": plan.get("stop_src"), "risk_pct": plan.get("risk_pct"), "r_usd": plan.get("r_usd"),
            "lod": plan.get("lod"), "adr_pct": _adr(facts) if luk else None,
            "daily_judged": daily_judged(facts) if luk else None, "criteria": crits, "met": met, "missing": missing,
            "pass_at": iso_sec(now), "seen_at": iso_sec(at), "lag_sec": lag,
            "quote": {"px": num(quote.px), "at": iso_sec(quote.at), "state": qs},
            "sources": {"bars": _bar_source(board, frame), "quote": QUOTE_SOURCE[board]},
            "timing": timing_of(state, lag_sec=lag, qstate=qs), "own_route": own_route}


def member_event(sym: str, *, session_iso, now, at, lists, new_on, snapshot_at) -> dict:
    """One "new on a list" event: every list the name is on now, and the boards it is new on. No level, no price."""
    sym = (sym or "").upper()
    new_on = [b for b in WC.FEEDS if b in set(new_on or ())]
    return {"_id": event_id(MEM, session_iso, sym, WC.MEM_SETUP, NEW), "rec": "event", "schema": SCHEMA,
            "family": MEM, "date": session_iso, "symbol": sym, "setup": WC.MEM_SETUP, "state": NEW,
            "board": new_on[0] if new_on else None, "phase": _phase(now), "lists": dict(lists or {}),
            "new_on": new_on, "snapshot_at": iso_sec(snapshot_at), "pass_at": iso_sec(now), "seen_at": iso_sec(at),
            "sources": {"lists": " · ".join(LIST_SOURCE[b] for b in new_on)}, "timing": "record_only",
            "own_route": None}


# ── what may be sent ─────────────────────────────────────────────────────────────────────────────────────────────
def _cooling(sent, now) -> bool:
    """A send of this name is on file this session: refused while no cooldown is set, else until it has passed. An
    unreadable earlier stamp refuses."""
    if not sent:
        return False
    cool = WC.COOLDOWN_SEC
    if cool is None or not WC._positive(cool):
        return True
    for s in sent:
        if isinstance(s, str):
            try:
                s = datetime.fromisoformat(s)
            except ValueError:
                return True
        s = utc(s)
        if s is None or (utc(now) - s).total_seconds() < cool:
            return True
    return False


def why_not(ev: dict, *, now, wall, session, elapsed_sec, on_gajjala: Optional[bool], sent: list) -> list:
    """Every reason `ev` is not sent, in WHY_CODES order; [] = sendable. `now` = this pass's clock, `wall` = the real one,
    `on_gajjala` None = that list could not be read, `sent` = this name's earlier sends this session."""
    key = f"{ev.get('family')}:{ev.get('state')}"
    timing = ev.get("timing")
    has_bar = ev.get("family") != MEM
    hits = {
        "mode_shadow": WC.mode() != "notify",
        "config": bool(WC.problems()),
        "state_not_chosen": key not in WC.NOTIFY_STATES or timing == "record_only",
        "no_channel": not WC.CHANNELS.get(key),
        "gajjala_own_route": ev.get("board") == "gajjala",
        "reread_only": ev.get("read_src") == REREAD,
        "daily_not_judged": bool(WC.REQUIRE_DAILY) and ev.get("daily_judged") is False,
        "limit_not_chosen": WC.FRESH_LIMIT_SEC is None,
        "late": timing == "late",
        "unverified": timing == "unverified",
        "outside_rth": has_bar and AL.outside_rth(ev.get("bar_t"), session, ev.get("frame") or LUK.primary),
        "closed_day": bool(GA._closed_reason(et(now))),
        "older_route_live": VL.push_mode() == "live",
        "gajjala_first_15": (bool(WC.HOLD_GAJJALA_FIRST_15) and on_gajjala is not False
                             and PT.window_reason(et(now), session) == "muted"),
        "cooldown": _cooling(sent, now),
        "replayed_clock": (utc(wall) is None
                           or abs((utc(wall) - utc(now)).total_seconds()) > WC.CONTINUITY_SEC),
        "pass_over_budget": num(elapsed_sec) is None or num(elapsed_sec) >= LC.LUK_PASS_BUDGET_SEC,
    }
    return [c for c in WHY_CODES if hits[c]]
