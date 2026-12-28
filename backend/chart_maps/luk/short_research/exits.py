"""🥇 Luk short research — the exit variants, replayed on SAVED bars from the ledger's own fill (spec §3.4, 2026-12-27).
Pure: no I/O, no clock. UNMEASURED.

`simulate(claim, sessions, levels, variant_key)` walks one claim through one row of params.EXIT_VARIANTS. The entry is
never recomputed: `fill_px` / `fill_t` are the ledger's. Every variant keeps the original stop and the first daily close
over the 9 EMA, so none of them ends later than `base_replay`. `base_replay` is NOT the ledger: a bar that opens over the
stop is out at that open here, at the stop there.

Per bar the worst order is taken: a stop beats a target in the same bar, a target never fills on the entry bar, needs a
trade strictly THROUGH its price and never fills better than it, and a gap cover pays the close of the first bar, never
the open print. A target still resting when that first bar trades through it fills at its own price; the gap cover takes
only the rest. What the saved bars cannot show is "not_observable" with the reason, never a guess.

Shapes. Bar = (t START aware UTC, o, h, l, c, v). Session = {"date", "res" "1m"|"5m"|"1d"|None, "bars", "open_t",
"close_t" (13:00 on a half day), "through_t", "day" {o,h,l,c}|None, "close", "ema9_close", "prior_low", "blind": why
nothing is served from this session on | None}. LevelSet =
levels.levels_at(...). Times go out as aware ISO strings and dates as "YYYY-MM-DD", like the ledger's own walk.
"""
from __future__ import annotations

from datetime import timedelta
from fractions import Fraction
from typing import Optional

from chart_maps.gajjala.ledger import _D, _as_date, _aware, _iso_t, _num, _parse_at

from . import params as SP
from .levels import nearest_below

RES_MINUTES = {"1m": 1, "5m": 5}                      # the bar widths the house saves; "1d" and None carry no bars
CLOSED, OPEN, NOT_OBSERVABLE = "closed", "open", "not_observable"

STOP, STOP_GAP, TARGET = "stop", "stop_gap", "target"
GAP_COVER, EMA9_CLOSE, TIME_LIMIT = "gap_cover", "ema9_close", "time_limit"
WHYS = (STOP, STOP_GAP, TARGET, GAP_COVER, EMA9_CLOSE, TIME_LIMIT)

F_ENTRY_ORDER = "entry_bar_order_unknown"             # 5m entry bar over the stop: before or after the fill is not saved
F_TIE = "same_bar_tie"                                # the stop and a cover in one bar: counted as the stop
F_NO_LOW = "no_prior_low"                             # levels are on file and none is far enough under the fill
FLAGS = (F_ENTRY_ORDER, F_TIE, F_NO_LOW)

NO_LEVELS = "prior lows not known"
NO_ENTRY_SESSION = "entry session not saved"
NO_ENTRY_BARS = "no intraday bars for the entry session"
NO_FILL_BAR = "no saved bar at the fill"
ENTRY_CUT = "entry session cut short"
NO_GAP_PRICE = "opened under the prior low, first price after the open not saved"
NO_PRIOR_LOW = "prior session's low not known"
NO_OPEN = "opening price not saved"
SESSION_CUT = "session not fully saved"
NO_DAILY = "daily close or 9 EMA not usable"            # not saved, or off the last regular minute (inputs drops it)
SPLIT_OR_SQUEEZE = "split or squeeze, not known"        # a split-sized move and no split list that settles it
SPLIT_SEEN = "split after the entry"
NOT_OBSERVABLE_WHYS = (NO_LEVELS, NO_ENTRY_SESSION, NO_ENTRY_BARS, NO_FILL_BAR, ENTRY_CUT, NO_GAP_PRICE, NO_PRIOR_LOW,
                       NO_OPEN, SESSION_CUT, NO_DAILY, SPLIT_OR_SQUEEZE, SPLIT_SEEN)

_ROUND = 4                                            # the ledger's own R rounding


def variant_of(key: str) -> dict:
    """The named row of params.EXIT_VARIANTS; an unlisted key raises."""
    for k, label, target, gap, max_sessions in SP.EXIT_VARIANTS:
        if k == key:
            return {"key": k, "label": label, "target": target, "gap": gap, "max_sessions": max_sessions}
    raise ValueError("no such exit variant: %r" % (key,))


def _q(x) -> Optional[Fraction]:
    """A price as an exact number (the decimal the float prints as); None when it is not a finite number."""
    v = _num(x)
    return None if v is None else Fraction(_D(v))


def _day_iso(x) -> str:
    d = _as_date(x)
    if d is None:
        raise ValueError("not a date: %r" % (x,))
    return d.isoformat()


def _check_levels(levels: Optional[dict], claim_day: str) -> None:
    for lv in (levels or {}).get("levels") or []:
        known = _as_date(lv.get("known_on"))
        if known is None or known.isoformat() >= claim_day:
            raise ValueError("a level must be known before the claim date (known_on %r)" % (lv.get("known_on"),))


class _Trade:
    """The open short: what is covered, what is left, and the R of both."""

    def __init__(self, claim: dict):
        trigger, stop, fill = _q(claim.get("trigger")), _q(claim.get("stop")), _q(claim.get("fill_px"))
        if trigger is None or stop is None or fill is None or stop <= trigger or fill >= stop:
            raise ValueError("a short needs trigger < stop and a fill under the stop")
        self.stop, self.fill, self.r = stop, fill, stop - trigger
        self.left = Fraction(1)
        self.legs, self._covered = [], Fraction(0)

    def cover(self, px: Fraction, t, why: str, res: str, frac: Optional[Fraction] = None) -> None:
        f = self.left if frac is None else min(frac, self.left)
        self.legs.append({"frac": float(f), "px": float(px), "t": _iso_t(t), "why": why, "res": res})
        self._covered += f * (self.fill - px) / self.r
        self.left -= f

    def value(self, px: Optional[Fraction] = None) -> float:
        """R of the covered legs, plus what is left at `px`."""
        rest = self.left * (self.fill - px) / self.r if self.left else Fraction(0)
        return round(float(self._covered + rest), _ROUND)


def _bars(s: dict) -> tuple:
    """(regular bars that had finished by `through_t`, the bar width). The clock cuts, never a session tag."""
    minutes = RES_MINUTES.get(s.get("res"))
    if minutes is None:
        return [], None
    width = timedelta(minutes=minutes)
    lo, hi, through = _aware(s["open_t"]), _aware(s["close_t"]), _parse_at(s.get("through_t"))
    if through is None:
        return [], width
    rows = [(_aware(b[0]),) + tuple(b[1:]) for b in s.get("bars") or []]
    return sorted((b for b in rows if lo <= b[0] < hi and b[0] + width <= through), key=lambda b: b[0]), width


def _covered_to_close(s: dict) -> bool:
    through = _parse_at(s.get("through_t"))
    return s.get("res") in RES_MINUTES and through is not None and through >= _aware(s["close_t"])


def _seen_to_close(s: dict) -> bool:
    return _q(s.get("close")) is not None and (_covered_to_close(s) or bool(s.get("day")))


def _first_target(claim: dict, trade: _Trade, levels: dict) -> Optional[Fraction]:
    lv = nearest_below(levels.get("levels") or [], float(trade.fill), min_dist=float(SP.EXIT_L1_MIN_R * trade.r))
    return None if lv is None else _q(lv["price"])


def _walk_session(trade: _Trade, s: dict, i: int, fill_t, v: dict, target: Optional[Fraction], frac, flags: list):
    """One session's price path. -> (the target still resting | None, a not-observable reason | None)."""
    bars, width = _bars(s)
    res, first_after_gap = s.get("res"), False
    entry_t = None
    if i == 1:
        if width is None:
            return target, NO_ENTRY_BARS
        entry_t = next((b[0] for b in bars if b[0] <= fill_t < b[0] + width), None)
        if entry_t is None:
            return target, (NO_FILL_BAR if _covered_to_close(s) else ENTRY_CUT)
        bars = [b for b in bars if b[0] >= entry_t]
    elif v["gap"]:
        open_px = _q(bars[0][1]) if bars else _q((s.get("day") or {}).get("o"))
        if open_px is None:
            return target, NO_OPEN
        if open_px < trade.fill:                                # at or over the fill it is no gap cover, whatever the low
            prior_low = _q(s.get("prior_low"))
            if prior_low is None:
                return target, NO_PRIOR_LOW
            if open_px < prior_low:
                if not bars:
                    return target, NO_GAP_PRICE
                first_after_gap = True

    for b in bars:
        t, o, h, lo, c = b[0], _q(b[1]), _q(b[2]), _q(b[3]), _q(b[4])
        if t == entry_t:                                        # only the stop is looked at on the entry bar
            if h >= trade.stop:
                if res != "1m":
                    flags.append(F_ENTRY_ORDER)
                trade.cover(trade.stop, t, STOP, res)
                return target, None
            continue
        if o >= trade.stop:
            trade.cover(o, t, STOP_GAP, res)
            return target, None
        if h >= trade.stop:
            if first_after_gap or (target is not None and lo < target):
                flags.append(F_TIE)
            trade.cover(trade.stop, t, STOP, res)
            return target, None
        if target is not None and lo < target:                  # a resting limit, on the gap bar too: its own price
            trade.cover(target, t, TARGET, res, frac)
            target = None
            if not trade.left:
                return target, None
        if first_after_gap:
            trade.cover(c, t + width, GAP_COVER, res)           # the bar's close is the first price one can act on
            return target, None

    if not _covered_to_close(s):
        if i == 1:
            return target, ENTRY_CUT
        day = s.get("day") or {}
        high, low = _q(day.get("h")), _q(day.get("l"))
        quiet = high is not None and high < trade.stop and (target is None or (low is not None and low >= target))
        if not quiet:
            return target, SESSION_CUT
    return target, None


def simulate(claim: dict, sessions: list, levels: dict, variant_key: str) -> dict:
    """ExitResult = {"variant", "state", "legs", "gross_r", "remaining", "exit_t", "exit_date", "sessions", "why",
    "flags", "known_through", "marks"}. `gross_r` only when closed. `marks` = [(date, R at that close)] for every session
    seen to its close, constant after the exit. A level known on or after the claim date raises ValueError."""
    v = variant_of(variant_key)
    claim_day = _day_iso(claim.get("date"))
    _check_levels(levels, claim_day)
    trade = _Trade(claim)
    fill_t = _parse_at(claim.get("fill_t"))
    if fill_t is None:
        raise ValueError("a claim needs its fill time")
    days = [_day_iso(s.get("date")) for s in sessions or []]
    if any(b <= a for a, b in zip(days, days[1:])):
        raise ValueError("sessions must run oldest first, one per date")

    flags, marks = [], []
    state, why, exit_date, held = OPEN, None, None, 0
    target, frac = None, None
    if v["target"]:
        if (levels or {}).get("state") != "ok":
            state, why = NOT_OBSERVABLE, NO_LEVELS
        else:
            frac = SP.EXIT_TARGET_FRAC[claim["setup"]]
            target = _first_target(claim, trade, levels)
            if target is None:
                flags.append(F_NO_LOW)
    if state == OPEN and (not days or days[0] != claim_day):
        state, why = NOT_OBSERVABLE, NO_ENTRY_SESSION

    for i, (d, s) in enumerate(zip(days, sessions or []), start=1):
        if state == NOT_OBSERVABLE:
            break
        if state == CLOSED:
            if not _seen_to_close(s):
                break
            marks.append((d, trade.value()))
            continue
        if i > 1 and s.get("blind"):                            # the entry session's own bars are on the claim's basis
            state, why = NOT_OBSERVABLE, s["blind"]
            break
        target, blind = _walk_session(trade, s, i, fill_t, v, target, frac, flags)
        if blind:
            state, why = NOT_OBSERVABLE, blind
            break
        if trade.left:
            close, ema = _q(s.get("close")), _q(s.get("ema9_close"))
            if close is None or ema is None:
                state, why = NOT_OBSERVABLE, s.get("blind") or NO_DAILY
                break
            if close > ema:
                trade.cover(close, _aware(s["close_t"]), EMA9_CLOSE, "1d")
            elif v["max_sessions"] is not None and i >= v["max_sessions"]:
                trade.cover(close, _aware(s["close_t"]), TIME_LIMIT, "1d")
            marks.append((d, trade.value(close)))
        elif _seen_to_close(s):
            marks.append((d, trade.value()))
        held = i
        if not trade.left:
            state, why, exit_date = CLOSED, trade.legs[-1]["why"], d
            if not marks or marks[-1][0] != d:                  # its own session was not seen to the close: no later mark
                break

    return {"variant": v["key"], "state": state, "legs": trade.legs,
            "gross_r": trade.value() if state == CLOSED else None, "remaining": float(trade.left),
            "exit_t": trade.legs[-1]["t"] if state == CLOSED else None, "exit_date": exit_date, "sessions": held,
            "why": why, "flags": flags, "known_through": marks[-1][0] if marks else None, "marks": marks}


__all__ = ["simulate", "variant_of", "RES_MINUTES", "CLOSED", "OPEN", "NOT_OBSERVABLE", "WHYS", "FLAGS",
           "NOT_OBSERVABLE_WHYS"]
