"""Pounce per-strategy exit engines (spec_CDE rev 4 §C5). Pure: no I/O, no wall clock, no order is ever placed here.

`step(position, bars_closed, quote, now, ctx) -> [action]` dispatches on `position["exit_profile"]` (one of PROFILES).
The executor (D2) turns each action into orders; an engine only decides. There is no universal flatten (HIS-A5):
GG flattens at the actual close − 5, SF by 10:30, Luk never (swing). Every clock is read from `trading.pounce.session`.

Inputs (the shape D2 feeds; docs/pounce/exits.md has the field table):
  position     the lane doc's exit view: exit_profile, strategy, side, symbol, session (entry session ISO date), qty
               (held now), entry_qty, fill_px, fill_t, trigger, stop_px (S), stop (the venue read-back
               {px, qty, active} or None), setup (GG), partials {k: {status}}, add / add_leg (GG), mgmt (D2 notes).
  bars_closed  {frame: Bars} with frame in FRAME_MIN ("1m", "5m"); CLOSED bars only — assert_closed_by raises on a
               bar whose close + GC.BAR_SETTLE_SEC is after `now`, or a through_t after `now`.
  quote        the tick's current Quote (types.py) or None.
  ctx          quotes: the time-ordered Quote stream at or after the event times (sim: the quotes the tick read;
               replay: POUNCE_REPLAY_QUOTE_SOURCE rows); halt: {halted: True|False|None, resume_t} (None / absent =
               no halt known, {halted: None} = unknown); facts (Luk daily facts); corp_action (Luk); mode
               "live" | "replay"; luk_exit_exec (one of POUNCE_LUK_EXIT_EXEC_MODES; default the param).

Action = {do, qty, px, why, cite} (types.ACTION_KEYS) plus, where they apply: flag (a journal flag such as
gap_no_quote / carried_overnight), quote_t, gap_r, basis, k (partial index), side (order side), tif.

LOCAL COPY (spec_CDE M9): `assert_closed_by` below is the one-line pit check D3b ships in trading/pounce/pit.py. It is
removed at merge in favour of pit.assert_closed_by. `r_ps` is sizing.r_ps (C3), imported. Python 3.9.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from chart_maps.gajjala import constants as GC
from trading.broker import round_price
from trading.pounce import params as P
from trading.pounce import session as S
from trading.pounce.sizing import r_ps                # the ONE side-aware R helper (C3, [C6] [C10]); re-exported
from trading.pounce.types import ACTION_DOS, ACTION_KEYS

PROFILES = {"gg", "sf", "luk_long", "luk_short"}
PROFILE_SIDE = {"gg": "long", "sf": "long", "luk_long": "long", "luk_short": "short"}   # spec_CDE §C4 adapters
FRAME_MIN = {"1m": 1, "5m": 5}                     # the bar frames an engine reads, in minutes
SETTLE_SEC = GC.BAR_SETTLE_SEC                     # = GC.BAR_SETTLE_SEC by name (30, gajjala/constants.py:201): the closed_only rule
ET = S.ET

# why words shared by every engine (the journal reads them; never the b-word)
WHY_PLACE_STOP = "stop_missing_replaced"
WHY_STOP_QTY = "stop_qty_to_position"
WHY_HALTED = "halted_hold"
WHY_HALT_UNKNOWN = "halt_unknown_hold"
WHY_FLATTEN_BLOCKED = "flatten_blocked"
WHY_CARRIED = "carried_overnight"
WHY_NOT_MARKET_DAY = "not_market_day_hold"
WHY_CALENDAR_UNKNOWN = "calendar_unknown_protect_only"
WHY_PREMARKET = "before_rth_open_hold"


class FutureBar(ValueError):
    """A bar (or a through_t) that is not closed + settled at `now`: point-in-time violation."""


# ─────────────────────────────────────────────── pit (local copy of pit.assert_closed_by, removed at merge — M9)
def assert_closed_by(bars: Optional[dict], now: datetime, settle_sec, minutes: int) -> None:
    """Raise FutureBar on any bar whose close (start + minutes) + settle_sec is after `now` (the gajjala/bars.py
    closed_only rule :168), or on a through_t after `now`. Bars = {bars: [(t_start, o, h, l, c, v)], through_t}."""
    if bars is None:
        return
    _aware(now)
    tt = bars.get("through_t")
    if tt is not None and _aware(tt) > now:
        raise FutureBar("through_t %s is after now %s" % (tt.isoformat(), now.isoformat()))
    lim = now - timedelta(seconds=float(settle_sec))
    for b in bars.get("bars") or []:
        if _aware(b[0]) + timedelta(minutes=minutes) > lim:
            raise FutureBar("bar starting %s is not closed + settled at %s" % (b[0].isoformat(), now.isoformat()))


def check_bars(bars_closed: Optional[dict], now: datetime) -> dict:
    """pit-check every frame; an unknown frame key raises (fail closed). Returns {frame: [Bar]} sorted by start."""
    out = {}
    for frame, bars in (bars_closed or {}).items():
        if frame not in FRAME_MIN:
            raise ValueError("unknown bar frame %r (one of %s)" % (frame, sorted(FRAME_MIN)))
        assert_closed_by(bars, now, SETTLE_SEC, FRAME_MIN[frame])
        out[frame] = sorted((bars or {}).get("bars") or [], key=lambda b: b[0])
    return out


def bar_close(bar: tuple, frame: str) -> datetime:
    return _aware(bar[0]) + timedelta(minutes=FRAME_MIN[frame])


# ─────────────────────────────────────────────── numbers
def D(x) -> Optional[Decimal]:
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, (int, str)):
        return Decimal(x)
    return Decimal(repr(float(x)))


def grid(px, how: str) -> Decimal:
    """`px` on the house broker grid (trading.broker.round_price: 4 decimals under $1, 2 at or over)."""
    return Decimal(repr(round_price(D(px), how)))


def frac_qty(qty, frac) -> int:
    """floor(qty × frac), exact (frac a Fraction / Decimal / float by repr)."""
    from fractions import Fraction
    f = frac if isinstance(frac, Fraction) else Fraction(str(D(frac)))
    return int((Fraction(int(qty)) * f) // 1)


def pct_dec(pct) -> Decimal:
    return D(pct) / Decimal(100)


# ─────────────────────────────────────────────── time
def _aware(t) -> datetime:
    if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("an aware datetime is required, got %r" % (t,))
    return t


def et_day(now: datetime) -> date:
    return _aware(now).astimezone(ET).date()


def entry_session(position: dict) -> date:
    s = position.get("session")
    if isinstance(s, str) and s:
        return date.fromisoformat(s[:10])
    if isinstance(s, date) and not isinstance(s, datetime):
        return s
    return et_day(position["fill_t"])


def rth_open_t(d: date) -> Optional[datetime]:
    """d's own regular open (session.next_rth_open of the day before), None when d is not a market day."""
    o = S.next_rth_open(d - timedelta(days=1))
    return o if o.date() == d else None


def session_state(d: date) -> str:
    """"market" | "calendar_unknown" | "not_market_day" (session.py raises; the engines never guess)."""
    try:
        S.close_t(d)
        return "market"
    except S.CalendarUnknown:
        return "calendar_unknown"
    except S.NotMarketDay:
        return "not_market_day"


# ─────────────────────────────────────────────── quotes / halts
def quotes_of(quote: Optional[dict], ctx: Optional[dict]) -> list:
    qs = (ctx or {}).get("quotes")
    if qs is None:
        qs = [quote] if quote is not None else []
    return sorted([q for q in qs if q is not None and q.get("quote_t") is not None], key=lambda q: q["quote_t"]) + \
        [q for q in qs if q is not None and q.get("quote_t") is None]


def halt_of(ctx: Optional[dict]) -> Optional[dict]:
    """None = no halt known; else {halted: True|False|None, resume_t}. halted None = unknown."""
    h = (ctx or {}).get("halt")
    return h if isinstance(h, dict) else None


def halted_now(ctx) -> Optional[bool]:
    """True halted (no resume), None unknown, False not halted / resumed / no halt known."""
    h = halt_of(ctx)
    if h is None:
        return False
    if h.get("halted") is None:
        return None
    return bool(h.get("halted")) and h.get("resume_t") is None


# ─────────────────────────────────────────────── actions
def act(do: str, qty=None, px=None, why: str = "", cite: str = "", **extra) -> dict:
    if do not in ACTION_DOS:
        raise ValueError("unknown action %r" % (do,))
    a = dict(zip(ACTION_KEYS, (do, qty, px, why, cite)))
    a.update({k: v for k, v in extra.items() if v is not None})
    return a


def protect(position: dict, target_px: Decimal, cite: str) -> list:
    """The stop invariant first on every step: a missing / inactive stop → place_stop at target for the held qty; a
    stop whose qty differs from the held qty, or that sits under (long) / over (short) the target → move_stop. A stop
    is never loosened: the target only ratchets toward the trade."""
    qty = int(position.get("qty") or 0)
    if qty <= 0:
        return []
    side = position["side"]
    st = position.get("stop") or {}
    order_side = "sell" if side == "long" else "buy_to_cover"
    if not st or not st.get("active") or D(st.get("px")) is None:
        return [act("place_stop", qty, target_px, WHY_PLACE_STOP, cite, side=order_side, tif="gtc")]
    cur = D(st["px"])
    tighter = target_px > cur if side == "long" else target_px < cur
    px = target_px if tighter else cur
    if tighter or int(st.get("qty") or 0) != qty:
        return [act("move_stop", qty, px, "stop_to_target" if tighter else WHY_STOP_QTY, cite, side=order_side,
                    tif="gtc")]
    return []


def validate(position: dict, profile: str) -> None:
    if position.get("exit_profile") != profile:
        raise ValueError("position exit_profile %r is not %r" % (position.get("exit_profile"), profile))
    if position.get("side") != PROFILE_SIDE[profile]:
        raise ValueError("profile %s trades %s, position side is %r"
                         % (profile, PROFILE_SIDE[profile], position.get("side")))
    for k in ("fill_px", "stop_px"):
        if D(position.get(k)) is None:
            raise ValueError("position %s is missing" % k)


# ─────────────────────────────────────────────── dispatch
def step(position: dict, bars_closed: Optional[dict], quote: Optional[dict], now: datetime,
         ctx: Optional[dict] = None) -> list:
    """Dispatch to the engine of position["exit_profile"]. An unknown profile raises (fail closed)."""
    prof = (position or {}).get("exit_profile")
    if prof not in PROFILES:
        raise ValueError("unknown exit_profile %r (one of %s)" % (prof, sorted(PROFILES)))
    if prof == "gg":
        from trading.pounce.exits import gg as eng
    elif prof == "sf":
        from trading.pounce.exits import sf as eng
    else:
        from trading.pounce.exits import luk as eng
    return eng.step(position, bars_closed, quote, now, ctx or {})


__all__ = ["PROFILES", "step", "assert_closed_by", "FutureBar", "act", "protect", "P"]
