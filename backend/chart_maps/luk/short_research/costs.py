"""🥇 Luk short research — what one replayed or graded short pays, in R (spec §3.5, 2026-12-27). Pure. UNMEASURED.

Two parts, kept apart: fees at the house rates (scalping.costs through P.POUNCE_COST_MODEL; that model's own slippage is
not used) and ASSUMED slippage, charged once per fill. The spread is not stored, so it is always listed under "unknown"
and never read as zero; `grid` shows what a few assumed spreads would do. A short held overnight lists its borrow under
"unknown" too: no rate is looked up. There is no sum of everything and no bound here.
"""
from __future__ import annotations

from typing import Optional

from chart_maps.gajjala.ledger import ET, _D, _as_date, _num, _parse_at
from trading.pounce import params as P

from . import params as SP
from .exits import EMA9_CLOSE, GAP_COVER, STOP, STOP_GAP, TARGET, TIME_LIMIT

SPREAD, BORROW = "spread", "borrow"
OPEN_COVER = "open_cover"                             # what is left, covered at the mark
NOT_MODELLED_TEXT = "Locate fee, recall and the uptick rule are not modelled."
_EPS = 1e-9                                           # float noise on the leg fractions
_PCT = 100.0


def _slip_pct(why: str) -> float:
    """Assumed slippage of one cover, % of its price. A resting limit fills at its price or not at all."""
    table = {STOP: SP.EXIT_SLIP_PCT, EMA9_CLOSE: SP.EXIT_SLIP_PCT, TIME_LIMIT: SP.EXIT_SLIP_PCT,
             OPEN_COVER: SP.EXIT_SLIP_PCT, STOP_GAP: SP.GAP_SLIP_PCT, GAP_COVER: SP.GAP_SLIP_PCT, TARGET: 0.0}
    if why not in table:
        raise ValueError("no slippage rule for a cover of kind %r" % (why,))
    return table[why]


def _claim_numbers(claim: dict) -> tuple:
    fill, trigger, stop = _num(claim.get("fill_px")), _num(claim.get("trigger")), _num(claim.get("stop"))
    if fill is None or trigger is None or stop is None or fill <= 0 or stop <= trigger:
        raise ValueError("a short needs a fill and trigger < stop")
    return fill, float(_D(stop) - _D(trigger))


def _session_of(t):
    """The ET session of a cover time (aware datetime / ISO); a bare date is that date; nothing → None."""
    if isinstance(t, str) and len(t.strip()) == 10:
        return _as_date(t.strip())
    at = _parse_at(t)
    return None if at is None else at.astimezone(ET).date()


def cost_of(claim: dict, legs: list, *, open_px: Optional[float] = None) -> dict:
    """{"fees_r", "slip_r", "after_r", "unknown": ["spread", "borrow"?], "parts": [{"key", "label", "r"}]}, all in R.
    `open_px` = the mark: what is left is charged as a market cover there. Size left and no mark → `slip_r` and `after_r`
    are None. A cover with no time cannot prove a same-day exit, so its borrow stays unknown."""
    fill, r = _claim_numbers(claim)
    covers = [(float(x["frac"]), float(x["px"]), x["why"]) for x in legs or []]
    left = 1.0 - sum(f for f, _px, _why in covers)
    if left < -_EPS:
        raise ValueError("the legs cover more than the whole short")
    has_left = left > _EPS
    mark = _num(open_px)
    if has_left and mark is not None:
        covers.append((left, mark, OPEN_COVER))

    bd = P.POUNCE_COST_MODEL(fill)["breakdown"]
    fees_r = (bd["commission_pct"] + bd["fees_pct"]) / _PCT * fill / r
    parts = [{"key": "fees", "label": "commission and fees, house rates", "r": fees_r},
             {"key": "slip_entry", "label": "entry slippage, assumed", "r": SP.ENTRY_SLIP_PCT / _PCT * fill / r}]
    for f, px, why in covers:
        parts.append({"key": "slip_" + why, "label": "cover slippage, assumed", "r": f * _slip_pct(why) / _PCT * px / r})

    slip_r = after_r = None
    if not has_left or mark is not None:
        slip_r = sum(p["r"] for p in parts[1:])
        after_r = sum(f * (fill - px) / r for f, px, _why in covers) - fees_r - slip_r

    entry = _as_date(claim.get("date"))
    same_day = not has_left and entry is not None and all(_session_of(x.get("t")) == entry for x in legs or [])
    return {"fees_r": fees_r, "slip_r": slip_r, "after_r": after_r,
            "unknown": [SPREAD] if same_day else [SPREAD, BORROW], "parts": parts}


def grid(claim: dict, legs: list, *, open_px: Optional[float] = None) -> list:
    """[{"spread_pct", "after_r"}] — `after_r` less one ASSUMED full spread for the whole trade, in % of the fill."""
    fill, r = _claim_numbers(claim)
    after = cost_of(claim, legs, open_px=open_px)["after_r"]
    return [{"spread_pct": s, "after_r": None if after is None else after - s / _PCT * fill / r}
            for s in SP.COST_SPREAD_GRID_PCT]


__all__ = ["cost_of", "grid", "NOT_MODELLED_TEXT", "SPREAD", "BORROW"]
