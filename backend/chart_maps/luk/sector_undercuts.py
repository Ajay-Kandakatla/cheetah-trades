"""🥇 Luk · ⤵️ Undercut subtab — the daily rule, PURE (2026-12-30, spec undercut-tab §3.2 to §3.4, U1).

THE ASK (Ajay, 2026-12-30): "build a distinct UNDERCUT subtab within LUK … Distinct state APPROACHING / UNDERCUT (early
watch) / RECLAIM FORMING / CONFIRMED (existing A+ criteria only) / FAILED or STALE; define level before breach, no
lookahead". Observation only and UNMEASURED: nobody has tested whether a reclaim pays.

LEVELS OF A SESSION = what was known at the close of the session before it. No bar of the session, nor of any later one,
can move them:
  ema9 / ema21 / ema50   yesterday's finished daily EMA (`chart_maps.ema_reads.ema_series`), as the 1-minute reader
  wema9                  the weekly 9 EMA at the COMPLETE week just before the session's week
  pwl                    the low of that same week, pinned for the event
When the week just before is not complete (a gap in the bars), `wema9` and `pwl` are unknown, never the week before it.

THE CHAIN, over the last EVENT_SESSIONS completed sessions (`ER.EMA_READ_LOOKBACK`, by name):
  undercut      a low under the level, the close before at or above it
  forming       the first close above it, the same session allowed
  undercut      again: after forming, a close at or under the level without trading the low
  failed        after forming, a low at or under the undercut low. If that same session also undercuts and closes back
                above, it is a NEW forming that carries `failed_before`. A plain new undercut leaves it failed
  back_long     already under before the window, closed back above inside it: no event, counted. A level that steps under
                the price in between (a new week's low) is a new level: the name is not under it, and an undercut counts
No depth, tolerance or time limit is applied. Every compare is `gajjala.ledger._D` (the exact printed decimal).

CONFIRMED IS ABOUT THE A+, NEVER ABOUT A LEVEL. `merge_today` puts Luk's own stored pullback A+ beside the daily facts;
nothing here can make one, and a 5-minute close above a level is never "confirmed".

PURE: sessions, bars and stored rows come in as arguments. No clock, no store, no network, no switch.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import NamedTuple, Optional

from chart_maps import ema_reads as ER
from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC

EVENT_SESSIONS = ER.EMA_READ_LOOKBACK                           # the EMA read's own window, by name
EMA_KINDS = tuple(f"ema{n}" for n in ER.EMA_READ_SPANS)
WEMA, PWL, PDL = "wema9", "pwl", "pdl"
KINDS, FIXED = ("ema50", "wema9", "ema21", "pwl", "ema9"), ("pwl",)
CONFIRMED, FORMING, UNDERCUT, APPROACHING, FAILED, STALE = STATES = (
    "confirmed", "forming", "undercut", "approaching", "failed", "stale")
BACK_LONG, QUIET = "back_long", "quiet"
COMPLETE = "complete"                                           # a week that is over with every market day stored and closed
LEAD, MEDIOCRE, LAG = "lead", "mediocre", "lag"
SETUP = "pullback_reversal"                                     # the one Luk setup whose A+ can be CONFIRMED
STOPPED = "stopped"
_RANK = {FAILED: 2, FORMING: 1, UNDERCUT: 0}                    # same session: failed, then forming, then undercut
LEVEL_WHY = f"no undercut of a level on daily closes in the last {EVENT_SESSIONS} sessions"
# the 1-minute reader's stages (`luk/undercut.py`), furthest first, and what each means here; vwap and orl set no state
STAGE_STATE = {"invalidated": FAILED, "confirm_5m": FORMING, "unconfirmed_5m": FAILED, "reclaim_1m": FORMING,
               "breach": UNDERCUT}
STAGE_KINDS = ("ema50", "ema21", "ema9", PDL)
# the Mediocre check, one of these by LC.LUK_SECTOR_UC_MED_GATE: (positions in the row's `rs` legs, trend reader). None = no check
MED_GATES = {"off": None, "rs21_lead": ((-1,), "lead"), "rs21_slope50": ((-1,), "slope50"), "rs21_stack": ((-1,), "stack"),
             "rs5_lead": ((0,), "lead"), "rs_all_lead": ((0, 1, 2), "lead")}


class Bar(NamedTuple):
    day: str
    close: float
    low: float


# ── the sector tier ────────────────────────────────────────────────────────────────────────────────────────────
def sector_tier(sector, leaders, laggards, rows) -> Optional[str]:
    """The tier Hot Sectors itself stored: its Leading list, its Lagging list, any other of its rows "mediocre" (our
    word). None = not known: either list missing or empty, a sector in both, or a sector it has no row for."""
    if not sector or not leaders or not laggards:
        return None
    up, down = sector in leaders, sector in laggards
    if up and down:
        return None
    if up or down:
        return LEAD if up else LAG
    return MEDIOCRE if any((r.get("group") if isinstance(r, dict) else r) == sector for r in rows or []) else None


def rank_tier(rank, of, lead_n, lag_n) -> Optional[str]:
    """The tier this rank would have if Hot Sectors cut its two lists on it: its first `lead_n`, its last `lag_n`, else
    mediocre. None = not known: no rank, or a cut that is empty or overlaps."""
    if not rank or not of or not lead_n or not lag_n or lead_n + lag_n > of:
        return None
    return LEAD if rank <= lead_n else LAG if rank > of - lag_n else MEDIOCRE


# ── the Mediocre check ─────────────────────────────────────────────────────────────────────────────────────────
def _all(oks) -> Optional[bool]:
    """Any known False is False; else anything unknown is unknown; else True."""
    oks = list(oks)
    return False if False in oks else None if None in oks else True


def _trend_part(r: dict, how: str) -> tuple:
    """(key, None, value, ok) of the stock's own trend, by one existing reader."""
    if how == "lead":
        own = r.get("own_tier")
        return how, None, own, None if own is None else own == LEAD
    d = (r.get("reads") or {}).get(ER.DAILY) or {}
    slopes = {e["span"]: e["slope"] for e in d.get("emas") or []}

    def rising(span):
        s = slopes.get(span)
        return None if s in (None, ER.UNKNOWN) else s == ER.RISING
    if how == "slope50":
        slow = max(ER.EMA_READ_SPANS)
        return how, None, slopes.get(slow), rising(slow)
    order = d.get("order")
    stacked = None if not order else bool(order["strict"]) and order["spans"] == list(ER.EMA_READ_SPANS)
    return how, None, order and order["text"], _all([stacked, *(rising(n) for n in ER.EMA_READ_SPANS)])


def med_gate(r, which=None) -> Optional[dict]:
    """{"pass": True | False | None, "parts": [(key, n | None, value | None, ok)]} of a stock in a Mediocre sector: ahead of
    QQQ and of its sector's median over the chosen legs, and its own trend. A tie is not ahead. None = the check does not
    apply: another tier, a stale row, or no check chosen. An unknown choice raises. A view filter, never a state."""
    chosen = MED_GATES[LC.LUK_SECTOR_UC_MED_GATE if which is None else which]
    if chosen is None or r.get("tier") != MEDIOCRE or "stale" in r:
        return None
    at, how = chosen
    parts = [(k, leg["n"], leg[k], None if leg[k] is None else leg[k] > 0)
             for leg in (r["rs"][i] for i in at) for k in ("vs_qqq", "vs_sector")]
    parts.append(_trend_part(r, how))
    return {"pass": _all(p[3] for p in parts), "parts": parts}


# ── the levels ─────────────────────────────────────────────────────────────────────────────────────────────────
def _day(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def _monday(d) -> str:
    d = _day(d)
    return (d - timedelta(days=d.weekday())).isoformat()


def completed(weeks) -> list:
    """The complete weeks only, oldest first."""
    return [w for w in weeks if w["kind"] == COMPLETE]


def _weekly(weeks) -> dict:
    """{Monday of a COMPLETE week: (its weekly 9 EMA, its low, its last market day)}."""
    done = completed(weeks or [])
    line = ER.ema_series([w["c"] for w in done], LC.LUK_WEEKLY_EMA) if done else []
    return {w["start"]: (e, w["l"], w["end"]) for w, e in zip(done, line)}


def _week_before(d, table: dict) -> tuple:
    """(weekly EMA, low, end) of the week just before the week of `d`; unknown when that very week is not complete."""
    start = (_day(_monday(d)) - timedelta(days=7)).isoformat()
    return table.get(start, (None, None, None))


def _week_for_next(days, weeks, table: dict) -> tuple:
    """The same for the session AFTER the last bar: the week just finished once its last market day is in, else the
    week before the unfinished one."""
    last = (weeks or [None])[-1]
    if last is None:
        return None, None, None
    if _day(days[-1]).isoformat() >= str(last["end"]):
        return table.get(last["start"], (None, None, None))
    return _week_before(days[-1], table)


def levels_before(days, closes, weeks) -> dict:
    """{kind: [level | None, one per session]} for the last EVENT_SESSIONS + 1 sessions, oldest first. `weeks` = the
    output of `sector_undercuts_build._weeks`."""
    n = len(days)
    span = range(max(0, n - EVENT_SESSIONS - 1), n)
    out = {}
    for size, kind in zip(ER.EMA_READ_SPANS, EMA_KINDS):
        line = ER.ema_series(closes, size) if n else []
        out[kind] = [line[i - 1] if i else None for i in span]
    table = _weekly(weeks)
    prior = [_week_before(days[i], table) for i in span]
    out[WEMA], out[PWL] = [p[0] for p in prior], [p[1] for p in prior]
    return {k: out[k] for k in KINDS}


def next_levels(days, closes, lows, weeks) -> dict:
    """{kind: level | None} for the session after the last bar, with `pdl` = the last bar's own low."""
    if not days:
        return dict.fromkeys(KINDS + (PDL,))
    out = {kind: ER.ema_series(closes, size)[-1] for size, kind in zip(ER.EMA_READ_SPANS, EMA_KINDS)}
    out[WEMA], out[PWL], _end = _week_for_next(days, weeks, _weekly(weeks))
    return {**{k: out[k] for k in KINDS}, PDL: float(lows[-1])}


def known_day(kind: str, session, days, weeks) -> Optional[str]:
    """The day whose close fixed the level of `session` (None = the session after the last bar): the session before it,
    or the end of the week before its week."""
    iso = [_day(d).isoformat() for d in days]
    if kind in (WEMA, PWL):
        table = _weekly(weeks)
        return (_week_for_next(days, weeks, table) if session is None else _week_before(session, table))[2]
    if session is None:
        return iso[-1] if iso else None
    return max((d for d in iso if d < str(session)[:10]), default=None)


# ── the chain ──────────────────────────────────────────────────────────────────────────────────────────────────
def _event(bar: Bar, before: Bar, level: float, state: str, failed_before=None) -> dict:
    return {"state": state, "undercut_day": bar.day, "level": level, "level_day": before.day, "low": bar.low,
            "reclaim_day": bar.day if state == FORMING else None, "again_day": None, "failed_day": None,
            "failed_before": failed_before}


def chain(bars, levels, *, fixed: bool = False) -> Optional[dict]:
    """The newest undercut of one level inside the window and what became of it; {"state": "back_long"}; None = nothing.
    `bars` and `levels` run in step. `level` / `level_day` = the level of the undercut session and the session before it
    (a weekly kind's own date is `known_day`). `fixed` = the level is pinned for the event."""
    n = len(bars)
    start = max(1, n - EVENT_SESSIONS)
    ev, back = None, False
    lv = levels[start - 1] if n else None
    was_under = lv is not None and _D(bars[start - 1].close) < _D(lv)
    for i in range(start, n):
        bar, before, own = bars[i], bars[i - 1], levels[i]
        live = ev["level"] if ev and fixed else own
        above = live is not None and _D(bar.close) > _D(live)
        if was_under and own is not None and _D(before.close) >= _D(own):
            was_under = False                                   # the level stepped under the price (a new week's low): not under it
        if was_under and ev is None and above:
            was_under, back = False, True
            continue
        if ev and ev["state"] == UNDERCUT:
            ev["low"] = min(ev["low"], bar.low)
            if above:
                ev.update(state=FORMING, reclaim_day=bar.day)
            continue
        if ev and ev["state"] == FORMING and _D(bar.low) <= _D(ev["low"]):
            ev.update(state=FAILED, failed_day=bar.day)
        if ev and ev["state"] == FORMING and live is not None and not above:
            ev.update(state=UNDERCUT, again_day=bar.day, low=min(ev["low"], bar.low))
            continue
        failed = ev is not None and ev["state"] == FAILED
        new = own is not None and _D(bar.low) < _D(own) and _D(before.close) >= _D(own)
        if new and _D(bar.close) > _D(own):
            ev = _event(bar, before, own, FORMING, ev["failed_day"] if failed else None)
        elif new and not failed:
            ev = _event(bar, before, own, UNDERCUT)
    return ev or ({"state": BACK_LONG} if back else None)


def when(ev: dict) -> str:
    """The session an event last changed on."""
    if ev["state"] == FAILED:
        return ev["failed_day"]
    return ev["reclaim_day"] if ev["state"] == FORMING else (ev["again_day"] or ev["undercut_day"])


def approaching(closes, levels_now, levels_then) -> list:
    """[{"kind", "level", "dist_pct"}], nearest first: above the next session's level, above its level EVENT_SESSIONS
    sessions ago, and nearer now than then. `pwl` is not a moving level and is not read."""
    if len(closes) <= EVENT_SESSIONS:
        return []
    now, then, out = closes[-1], closes[-1 - EVENT_SESSIONS], []
    for kind in KINDS:
        a, b = (levels_now or {}).get(kind), (levels_then or {}).get(kind)
        if kind in FIXED or not a or not b or _D(now) < _D(a) or _D(then) < _D(b):
            continue
        dist = (now / a - 1.0) * 100.0
        if dist < (then / b - 1.0) * 100.0:
            out.append({"kind": kind, "level": a, "dist_pct": dist})
    return sorted(out, key=lambda r: (r["dist_pct"], KINDS.index(r["kind"])))


def daily_state(events, near) -> dict:
    """ONE state of the name from its kinds: the event that changed last; no event → back_long, approaching or quiet."""
    real = {k: e for k, e in (events or {}).items() if e and e["state"] != BACK_LONG}
    if real:
        kind = max(real, key=lambda k: (when(real[k]), _RANK[real[k]["state"]], -KINDS.index(k)))
        return {"state": real[kind]["state"], "kind": kind, "session": when(real[kind]),
                "others": [k for k in KINDS if k in real and k != kind]}
    if any(e for e in (events or {}).values()):
        return {"state": BACK_LONG, "kind": None, "session": None, "others": []}
    if near:
        return {"state": APPROACHING, "kind": near[0]["kind"], "session": None, "others": [r["kind"] for r in near[1:]]}
    return {"state": QUIET, "kind": None, "session": None, "others": []}


# ── words from signs ───────────────────────────────────────────────────────────────────────────────────────────
def trend(daily, weekly) -> dict:
    """{"key", "text", "warn"} from the SIGNS of the completed daily read; no size is judged. `weekly` is served beside
    it in its own words and changes none of these."""
    d = daily or {}
    emas = {r["span"]: r for r in d.get("emas") or []}
    fast, mid, slow = ER.EMA_READ_SPANS
    order, comp = d.get("order"), d.get("compression") or {}
    slope = {n: (emas.get(n) or {}).get("slope") for n in (fast, slow)}
    held = (emas.get(slow) or {}).get("side") in (ER.ABOVE, ER.AT)
    warn = (f"{fast} EMA {slope[fast]}: a warning, not a veto" if slope[fast] in (ER.FLAT, ER.FALLING) else None)
    if comp.get("vs_back") == ER.NARROWING and slope[slow] == ER.RISING and held:
        return {"key": "tightening", "text": f"EMAs tightening over a rising {slow}", "warn": warn}
    if slope[slow] == ER.FALLING:
        return {"key": "weakening", "text": f"{slow} EMA falling", "warn": warn}
    if order and order["strict"] and order["spans"] == [slow, mid, fast]:
        return {"key": "weakening", "text": f"{fast} under {mid} under {slow}", "warn": warn}
    return {"key": "plain", "text": order["text"] if order else None, "warn": warn}


def risk(ref, low, adr20) -> Optional[dict]:
    """How far `ref` is above the undercut low, and against which of Luk's two stop caps that is wide. None when either
    is unknown or `ref` is at or under the low: never a negative number."""
    if ref is None or low is None or _D(ref) <= _D(low):
        return None
    pct = (ref - low) / ref * 100.0
    wide = []
    if adr20 and pct > LC.LUK_STOP_ADR_FRAC * adr20:
        part = "half" if LC.LUK_STOP_ADR_FRAC == 0.5 else f"{LC.LUK_STOP_ADR_FRAC:g} of"
        wide.append(f"{part} its daily range ({LC.LUK_STOP_ADR_FRAC * adr20:.1f}%)")
    if pct > LC.LUK_STOP_MAX_PCT:
        wide.append(f"his {LC.LUK_STOP_MAX_PCT:g}% cap")
    return {"risk_pct": pct, "wide_text": "wider than " + " and ".join(wide) if wide else None}


# ── today, beside the daily facts ──────────────────────────────────────────────────────────────────────────────
def _hm(t) -> str:
    return str(t or "")[-5:]


def _minute(stages) -> Optional[dict]:
    """The one 1-minute row that speaks for the name: the furthest stage of each level, the newest of those."""
    order = list(STAGE_STATE)
    best: dict = {}
    for ev in stages or []:
        k, s = ev.get("kind"), ev.get("stage")
        if k in STAGE_KINDS and s in STAGE_STATE and (k not in best or order.index(s) < order.index(best[k]["stage"])):
            best[k] = ev
    return max(best.values(), default=None,
               key=lambda e: (e["bar_t"], _RANK[STAGE_STATE[e["stage"]]], -STAGE_KINDS.index(e["kind"])))


def _chips(aplus, luk_state, stages, on_list, last, session_has_own) -> list:
    label = {k: text for k, _e, text in LC.SUBS}
    out = [f"Luk A+ {label.get(a['setup'], a['setup'])} {a['session'][5:]} {a['at']} ET" for a in aplus
           if a.get("setup") != SETUP]
    if luk_state in ("forming", "triggered") and not session_has_own:
        out.append(f"Luk's own pullback read today: {luk_state}")
    if stages and not on_list:
        out.append("1-minute read stopped " + (_hm(last["at"]) if last else _hm(max(e["bar_t"] for e in stages))))
    return out


def merge_today(daily, *, aplus=(), luk_state=None, last=None, stages=None, on_list: bool = False) -> dict:
    """What today's stored reads add to the daily facts (spec §3.4, in its order: the A+, a stopped A+, today's price,
    the 1-minute stages, the daily state).

    `daily`  = a `daily_state` with its `events` {kind: chain} and `next` levels
    `aplus`  = Luk's stored A+ of the two sessions: {setup, session, at, price, trigger, stop, ema9, state}, `ema9` / `state`
               from Luk's own read of that session. No read (`state` None) = whether it was stopped is not known: the line
               stays and nothing is confirmed
    `last`   = {"price", "session", "at"}: a regular-session bar of today, else None
    The daily level is never changed, never copied from the A+ and never paired with it."""
    events, nxt = daily.get("events") or {}, daily.get("next") or {}
    is_event = daily["state"] in _RANK
    event = events.get(daily["kind"]) if is_event else None
    lines = []
    for a in sorted((a for a in aplus if a.get("setup") == SETUP), key=lambda a: (a["session"], a["at"] or ""), reverse=True):
        known = a.get("price") is not None and a.get("ema9") is not None
        lines.append({**a, "under9": _D(a["price"]) < _D(a["ema9"]) if known else None, "stopped": a.get("state") == STOPPED,
                      "unknown": a.get("state") is None})
    live = [a for a in lines if not a["stopped"] and not a["unknown"]]
    price = last["price"] if last else None
    fail_today = event is not None and price is not None and _D(price) <= _D(event["low"])
    if event is not None and daily["kind"] in FIXED:
        level_now = event["level"]
    else:
        level_now = nxt.get(daily["kind"]) if daily["kind"] else None
    minute = _minute(stages) if on_list else None

    out = {"state": daily["state"], "source": "daily", "session": daily["session"]}
    if live:
        out = {"state": CONFIRMED, "source": "aplus", "session": live[0]["session"]}
    elif lines and event is None and all(a["stopped"] for a in lines):
        out = {"state": FAILED, "source": STOPPED, "session": lines[0]["session"]}
    elif fail_today and daily["state"] != FAILED:
        out = {"state": FAILED, "source": "price", "session": last["session"]}
    elif minute is not None:
        out = {"state": STAGE_STATE[minute["stage"]], "source": "minute", "session": minute["bar_t"][:10]}
    has_level = event is not None or (daily["state"] == APPROACHING and out["source"] == "daily")
    return {**out, "kind": daily["kind"] if has_level else None, "event": event,
            "level_why": None if has_level or out["source"] == "minute" else LEVEL_WHY, "aplus": lines,
            "fail_today": fail_today, "level_now": level_now if has_level else None,
            "under_level": has_level and price is not None and level_now is not None and _D(price) < _D(level_now),
            "minute": minute if out["source"] == "minute" else None,
            "steps": sorted(stages or [], key=lambda e: e["bar_t"]) if on_list else [],
            "chips": _chips(list(aplus), luk_state, stages, on_list, last,
                            bool(last) and any(a["session"] == last["session"] for a in lines))}


__all__ = ["KINDS", "FIXED", "STATES", "EVENT_SESSIONS", "MED_GATES", "Bar", "sector_tier", "rank_tier", "med_gate",
           "levels_before", "next_levels", "known_day", "chain", "when", "approaching", "daily_state", "trend", "risk",
           "merge_today"]
