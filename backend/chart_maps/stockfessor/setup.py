"""🎓 Stock Fessor — the PURE detector (spec rev 5 §3.3). pandas + KL + BR + LG types only; no clock, no I/O.

Day 1 = the NIGHTLY regular-hours bar (one source for "held ½" and every day-1 number); the closed daily frame only
supplies yesterday's high (KL "PDH", parity-checked against the nightly bar) and the 52-week high. Day 2 (`read`): the
first push over yesterday's high P must fail (HIS 2026-12-13 Q4: a red 5-min close back at or under P), then a 5-min
body close over L (= P unless SF_ROUND_LIFTS_TRIGGER) is the reclaim; the entry is the next minute's open after the
settle. Premarket prints never start, fail or reclaim anything. Every number comes from `rules` (SFR) or a house
constant by name; nothing here trades, pushes or gates a GG row. UNMEASURED.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from supply_demand import key_levels as KL

from . import rules as SFR

ET = KL.ET
_LABEL_FMT = "%Y-%m-%d %H:%M"                                  # GB.Frame.t — the bucket's ET CLOSE stamp
_HM = "%H:%M"
_RTH = "rth"


@dataclass(frozen=True)
class Day1:
    day1: str
    o: float
    h: float
    l: float                                                    # noqa: E741 — the spec's name
    c: float                                                    # the NIGHTLY bar (regular hours) — the ONE source for held + day-1 numbers
    prev_close: float                                           # the nightly row's prior close
    run_pct: float                                              # the nightly row's run_pct (RN._pct(h, prev_close))
    pdh: float                                                  # KL "PDH" of the closed daily frame; |pdh − h| ≤ KL._HALF_CENT else no Day1
    w52_high: Optional[float]
    w52_set_on: Optional[str]                                   # KL "52wH" member; None under SF_W52_BARS rows
    n_daily: int


DAY1_WHY = ("no_daily", "as_of", "bars_disagree")              # APPEND only — why day1_from returns no Day1
READ_KEYS = ("state", "level", "holds", "half_px", "w52", "round", "skip_px", "day1_gain_pct", "push_t", "push_high",
             "fail_t", "reclaim_t", "entry_t", "entry_px", "gain_pct")
STATES = ("no_facts", "split", "not_held", "waiting", "first_push", "push_failed", "triggered", "late", "too_extended",
          "closed", "held_over", "no_push")                     # APPEND only; no_facts / split set by run.py, never by read()
FINAL = ("not_held", "split", "late", "too_extended", "closed", "held_over", "no_push")

(_NO_FACTS, _SPLIT, NOT_HELD, WAITING, FIRST_PUSH, PUSH_FAILED, TRIGGERED, LATE, TOO_EXTENDED, CLOSED, HELD_OVER,
 NO_PUSH) = STATES
MID_RANGE, HALF_HIGH, OPEN_HIGH = SFR.SF_HOLD_RULES
RED_CLOSE_AT_OR_UNDER, CLOSE_AT_OR_UNDER, OVER_THEN_RED_CLOSE = SFR.SF_PUSH_FAILS


# ── numbers ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _q(x) -> Fraction:
    """Exact: the decimal the float prints as (repr), as a Fraction — the LG._D rule, Fraction-typed."""
    return Fraction(repr(float(x)))


def _pos(x) -> float:
    """A finite float > 0, else ValueError (a nightly row is validated upstream; junk never reads as 'not held')."""
    if isinstance(x, bool):
        raise ValueError("not a price")
    v = float(x)
    if not math.isfinite(v) or v <= 0:
        raise ValueError("not a price")
    return v


def _half(o, h, l, rule: str) -> Fraction:                     # noqa: E741
    half = SFR.SF_HOLD_FRACTION
    if rule == MID_RANGE:
        return _q(l) + half * (_q(h) - _q(l))
    if rule == HALF_HIGH:
        return half * _q(h)
    if rule == OPEN_HIGH:
        return _q(o) + half * (_q(h) - _q(o))
    raise ValueError("unknown hold rule")


def half_px(o: float, h: float, l: float, rule: str) -> float:   # noqa: E741
    """Fraction-exact: mid_range l + ½(h − l) · half_high ½h · open_high o + ½(h − o)."""
    return float(_half(o, h, l, rule))


def holds_bar(row: dict) -> dict:
    """{rule: close >= half_px(o, h, l, rule)} for EVERY rule in SF_HOLD_RULES — a nightly row, no fetch. A row whose
    o / h / l / c is not a finite price > 0 raises ValueError."""
    o, h, l, c = (_pos(row[k]) for k in ("o", "h", "l", "c"))   # noqa: E741
    return {rule: _q(c) >= _half(o, h, l, rule) for rule in SFR.SF_HOLD_RULES}


def holds(d: Day1) -> dict:
    """== holds_bar on d's bar."""
    return holds_bar({"o": d.o, "h": d.h, "l": d.l, "c": d.c})


# ── day 1 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def day1_from(closed, session: date, row: dict) -> tuple:
    """(Day1, None) | (None, why ∈ DAY1_WHY). `closed` = the daily frame (rows dated `session` or later are cut, the
    house closed-bar cut); no rows → "no_daily"; KL PDH as_of ≠ KL.prev_market_day(session) → "as_of"; |KL PDH − row h|
    or |daily close − row c| > KL._HALF_CENT → "bars_disagree"."""
    no_daily, as_of, disagree = DAY1_WHY
    cut = KL.closed_frame(closed, session) if closed is not None else None
    if cut is None or len(cut) == 0:
        return None, no_daily
    members = KL.period_levels(cut, session, ("day", "year"))
    pdh = next((m for m in members if m.get("label") == SFR.SF_LEVEL), None)
    if pdh is None:
        return None, no_daily
    day1 = KL.prev_market_day(session)
    if pdh.get("as_of") != day1.isoformat():
        return None, as_of
    o, h, l, c = (_pos(row[k]) for k in ("o", "h", "l", "c"))   # noqa: E741
    try:
        close = float(cut["close"].iloc[-1])
    except Exception:                                           # noqa: BLE001
        return None, no_daily
    if not math.isfinite(close) or abs(float(pdh["price"]) - h) > KL._HALF_CENT or abs(close - c) > KL._HALF_CENT:
        return None, disagree
    w52 = next((m for m in members if m.get("label") == KL.LABELS[("year", "high")]), None)
    return Day1(day1=day1.isoformat(), o=o, h=h, l=l, c=c, prev_close=float(row["prev_close"]),
                run_pct=float(row["run_pct"]), pdh=float(pdh["price"]),
                w52_high=(float(w52["price"]) if w52 else None), w52_set_on=(w52.get("set_on") if w52 else None),
                n_daily=len(cut)), None


def w52_stack(d: Day1) -> Optional[bool]:
    """Yesterday's (regular-hours) high IS the 52-week high (same price to the cent); None when w52_high is None."""
    if d.w52_high is None:
        return None
    return abs(d.w52_high - d.pdh) <= KL._HALF_CENT


def round_above(level: float, step: float = SFR.SF_ROUND_STEP) -> float:
    """The first multiple of `step` at or above `level` (4.60 → 5.00)."""
    st = _q(step)
    return float(math.ceil(_q(level) / st) * st)


def level_of(d: Day1) -> float:
    """The reclaim level L: yesterday's high; round_above(it) only if SF_ROUND_LIFTS_TRIGGER."""
    return round_above(d.pdh) if SFR.SF_ROUND_LIFTS_TRIGGER else d.pdh


def skip_px(d: Day1) -> float:
    """d.c × (1 + SF_MAX_DAY_GAIN_PCT/100) — a criteria row, never a chart line [D10]."""
    return float(LG._D(d.c) * (1 + LG._D(SFR.SF_MAX_DAY_GAIN_PCT) / 100))


def _gain(entry_px, c):
    return (LG._D(entry_px) / LG._D(c) - 1) * 100


def _float_figure(x) -> Optional[float]:
    """A share count the float filter can read: an int / float (never a bool), finite and > 0 → float(x); else None.
    No comparison here — it cannot raise."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        f = float(x)
    except (OverflowError, TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def float_ok(shares) -> Optional[bool]:
    """His float filter (SF S3 [3:40] "float under 20 million"; Ajay 2026-12-14: "Yes make it hard filter please"):
    True under SFR.SF_FLOAT_MAX · False at or over · None when `shares` is no share count (None, a bool, a string, 0 or
    less, NaN, inf). THE one comparison — `checks` (the card's Float row) and run._float_ok (the pass's filter) both
    call it. The screen is load-bearing: without it 0, −1 and "9" would read as under the cap. Never read by read()."""
    fig = _float_figure(shares)
    return None if fig is None else fig < SFR.SF_FLOAT_MAX


def checks(d: Day1, rd: dict, *, float_shares, spx_pct, price) -> dict:
    """His other videos' numbers, each True / False / None (input missing). NEVER read by read(). `float_ok` is
    float_ok(float_shares) — his float filter (a HARD FILTER since Ajay 2026-12-14: the pass applies it, run._float_step;
    here it is the card's Float row). The other rows are shown only, never a gate. up_pct == rd["gain_pct"] — the gain
    AT ENTRY, None before one [D7]."""
    rd = rd if isinstance(rd, dict) else {}
    up = _fin(rd.get("gain_pct"))
    spx = _fin(spx_pct)
    px = _fin(price)
    lo, hi = SFR.SF_PRICE_BAND
    return {"float_ok": float_ok(float_shares),
            "up_pct": up,
            "cap_s3_ok": None if up is None else up < SFR.SF_UP_AT_ENTRY_S3_PCT,
            "cap_s8_ok": None if up is None else up <= SFR.SF_UP_AT_ENTRY_S8_PCT,
            "cap_t_ok": None if up is None else up <= SFR.SF_MAX_DAY_GAIN_PCT,
            "price_ok": None if px is None else lo <= px <= hi,
            "spx_ok": None if spx is None else spx >= -SFR.SF_SPX_DOWN_PCT}


def _fin(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ── day 2 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _hm(label: str) -> str:
    return datetime.strptime(label, _LABEL_FMT).strftime(_HM)


def _close_utc(label: str) -> datetime:
    return datetime.strptime(label, _LABEL_FMT).replace(tzinfo=ET).astimezone(LG.UTC)


def _red_at_or_under(F, i: int, P: float) -> bool:
    return F.c[i] < F.o[i] and F.c[i] <= P


def _fail_index(F, rth: list, P: float, push_pos: Optional[int]) -> Optional[int]:
    """The position (in `rth`) of the first push's fail under SF_PUSH_FAIL."""
    mode = SFR.SF_PUSH_FAIL
    if mode == OVER_THEN_RED_CLOSE:
        if push_pos is None:
            return None
        start = push_pos if SFR.SF_PUSH_WICK_IN_FAIL_BAR else push_pos + 1
        return next((k for k in range(start, len(rth)) if _red_at_or_under(F, rth[k], P)), None)
    if mode == RED_CLOSE_AT_OR_UNDER:
        return next((k for k in range(len(rth)) if _red_at_or_under(F, rth[k], P)), None)
    if mode == CLOSE_AT_OR_UNDER:
        return next((k for k in range(len(rth)) if F.c[rth[k]] <= P), None)
    raise ValueError("unknown push-fail rule")


def read(d: Day1, F, bars1: list) -> dict:
    """READ_KEYS. F = the closed 5-min GB.Frame of today; bars1 = LG.bars_from_frame(raw_today) [(t_utc, o, h, l, c)].
    P = d.pdh (push / fail, ALWAYS yesterday's high); L = level_of(d) (the reclaim)."""
    P, L = d.pdh, level_of(d)
    hl = holds(d)
    out = {k: None for k in READ_KEYS}
    out.update(level=L, holds=hl, half_px={r: half_px(d.o, d.h, d.l, r) for r in SFR.SF_HOLD_RULES},
               w52=w52_stack(d), round=round_above(d.pdh), skip_px=skip_px(d), day1_gain_pct=d.run_pct)
    if not hl[SFR.SF_HOLD_RULE]:
        return dict(out, state=NOT_HELD)
    rth = [i for i in F.today if F.session[i] == _RTH]           # the 09:30-label bucket (09:25–09:29) is premarket
    if not rth:
        return dict(out, state=WAITING)
    to = SFR.SF_WINDOW_TO_ET
    past = _hm(F.t[rth[-1]]) >= to                               # the newest closed RTH label
    push_pos = next((k for k in range(len(rth)) if F.h[rth[k]] > P), None)
    if push_pos is not None:
        out["push_t"] = F.t[rth[push_pos]]
    fail_pos = _fail_index(F, rth, P, push_pos)
    if fail_pos is None:
        if push_pos is None:
            return dict(out, state=NO_PUSH if past else WAITING)
        out["push_high"] = max(F.h[rth[k]] for k in range(push_pos, len(rth)))
        return dict(out, state=HELD_OVER if past else FIRST_PUSH)
    out["fail_t"] = F.t[rth[fail_pos]]
    if push_pos is not None and push_pos <= fail_pos:
        out["push_high"] = max(F.h[rth[k]] for k in range(push_pos, fail_pos + 1))
    rec_pos = next((k for k in range(fail_pos + 1, len(rth)) if BR.bar_over(F, rth[k], L, mode=SFR.SF_RECLAIM_MODE)),
                   None)
    if rec_pos is None:
        return dict(out, state=CLOSED if past else PUSH_FAILED)
    label = F.t[rth[rec_pos]]
    out["reclaim_t"] = label
    settle = _close_utc(label) + timedelta(seconds=GC.BAR_SETTLE_SEC)
    entry = next((b for b in (bars1 or ()) if LG._aware(b[0]) >= settle), None)
    if entry is None:
        return dict(out, state=TRIGGERED)
    et = LG._aware(entry[0])
    out.update(entry_t=LG._iso_t(et), entry_px=float(entry[1]))
    gain = _gain(entry[1], d.c)
    out["gain_pct"] = float(gain)
    if et.astimezone(ET).strftime(_HM) >= to:
        return dict(out, state=LATE)
    if gain > LG._D(SFR.SF_MAX_DAY_GAIN_PCT):
        return dict(out, state=TOO_EXTENDED)
    return dict(out, state=TRIGGERED)
