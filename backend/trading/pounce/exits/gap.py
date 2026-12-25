"""Pounce gap / halt / overnight fill model (spec_CDE rev 4 §C5 gap.py; HIS-A7 governs it). Pure: no I/O, no clock.

HIS-A7 (verbatim, 2026-12-23): "for Luk's overnight gaps, model the first executable bid/ask plus adverse slippage,
rather than assuming the opening price is always obtainable". The same rule covers every gap / halt-resume fill in
Pounce (GG carried_overnight, SF halts, resting partial limits, Luk next_open), not only Luk.

  * The FIRST EXECUTABLE quote is the first one, in time order, that has a quote_t, is not crossed (bid ≤ ask), has
    bid > 0 and ask > 0, a size > 0 on the side it trades against (bid_size for a sell, ask_size for a buy), and is not
    on the `bar_synth` basis (a synthesized quote never fills: every gap under bar_synth is gap_no_quote).
  * A stop gapped through fills at that first bid (long) × (1 − POUNCE_GAP_SLIPPAGE_PCT/100), or that first ask
    (short) × (1 + …). Never at S, never at the open print: no function here takes a bar, so no open can be read.
  * No executable quote → px None, why gap_no_quote: the position stays open, flagged, and is retried on every later
    quote. It is never filled at a made-up price.
  * Halt: no resume → no fill (halted_hold); unknown → no fill (halt_unknown_hold); on resume the first executable
    quote, with the gap slippage (halt_resume).
  * Pre-market / after-hours quotes through S are recorded (ah_breach), never filled (POUNCE_STOP_SESSION "rth").
  * A resting partial limit gapped through fills at the first executable bid (≥ the sell limit) / ask (≤ the cover
    limit): that quote's price, with no favourable slippage.
  * An intraday touch (long bid ≤ S / short ask ≥ S) fills at that quote × the POUNCE_INTRADAY_SLIPPAGE_PCT against
    the trade (a copy of broker_sim.SIM_SLIPPAGE_PCT, parity test).

Slippage-adjusted prices are kept to 4 decimals, rounded AGAINST the trade (down on a sell, up on a buy) — the
conservative side; the house sim rounds its slipped stop fill to 4 decimals (broker_sim.py:574).

`side` is always the POSITION side ("long" exits by selling at the bid, "short" covers by buying at the ask).
Python 3.9.
"""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Optional

from trading.pounce import params as P
from trading.pounce.exits import D, _aware

KINDS = ("intraday", "gap_open", "halt_resume")
GAP_OPEN = "gap_open"
GAP_NO_QUOTE = "gap_no_quote"
HALT_RESUME = "halt_resume"
HALTED = "halted_hold"
HALT_UNKNOWN = "halt_unknown_hold"
INTRADAY = "intraday_touch"
NOT_TOUCHED = "not_touched"
OPEN_NOT_THROUGH = "open_not_through"
RESUME_NOT_THROUGH = "resume_not_through"
LIMIT_FILL = "limit_fill"
LIMIT_NOT_REACHED = "limit_not_reached"
AH_BREACH = "ah_breach"
SYNTH_BASIS = P.POUNCE_REPLAY_QUOTE_FALLBACK      # "bar_synth" by name: never executable, never fills a gap [C3]
PLACES = Decimal("0.0001")                         # 4 decimals, the house sim's slipped-fill rounding (broker_sim.py:574)
RESULT_KEYS = ("px", "why", "quote_t", "gap_r", "basis", "ah_breaches")


def _need(side: str) -> str:
    if side == "long":
        return "bid"
    if side == "short":
        return "ask"
    raise ValueError("side must be long or short, got %r" % (side,))


def executable(q: Optional[dict], need: str) -> bool:
    """The first-executable test above. need "bid" (a sell hits the bid) | "ask" (a buy lifts the ask)."""
    if not isinstance(q, dict) or q.get("quote_t") is None or q.get("basis") == SYNTH_BASIS:
        return False
    try:
        _aware(q["quote_t"])
    except ValueError:
        return False
    bid, ask = D(q.get("bid")), D(q.get("ask"))
    if bid is None or ask is None or bid <= 0 or ask <= 0 or bid > ask:
        return False
    size = D(q.get("bid_size" if need == "bid" else "ask_size"))
    return size is not None and size > 0


def _after(quotes, not_before: Optional[datetime], until: Optional[datetime] = None) -> list:
    out = []
    for q in quotes or []:
        t = (q or {}).get("quote_t")
        if t is None:
            out.append(q)
            continue
        if not_before is not None and t < not_before:
            continue
        if until is not None and t >= until:
            continue
        out.append(q)
    return out


def first_executable(quotes, need: str, not_before: Optional[datetime] = None,
                     until: Optional[datetime] = None) -> Optional[dict]:
    for q in _after(quotes, not_before, until):
        if executable(q, need):
            return q
    return None


def adverse(px, side: str, slippage_pct) -> Decimal:
    """px made worse for the trade: a long's sell × (1 − pct/100) rounded down, a short's cover × (1 + pct/100) up."""
    k = D(slippage_pct) / Decimal(100)
    if side == "long":
        return (D(px) * (Decimal(1) - k)).quantize(PLACES, rounding=ROUND_FLOOR)
    return (D(px) * (Decimal(1) + k)).quantize(PLACES, rounding=ROUND_CEILING)


def gap_r(side: str, px, fill_px, r_ps) -> Optional[Decimal]:
    """The exit's R from the fill: long (px − fill)/R, short (fill − px)/R. None when R is unknown or not positive."""
    if px is None or fill_px is None or r_ps is None or D(r_ps) <= 0:
        return None
    d = D(px) - D(fill_px) if side == "long" else D(fill_px) - D(px)
    return (d / D(r_ps)).quantize(PLACES)


def _through(side: str, q: dict, S) -> bool:
    return D(q["bid"]) <= D(S) if side == "long" else D(q["ask"]) >= D(S)


def _res(px=None, why="", q=None, side=None, fill_px=None, r=None, breaches=None) -> dict:
    return {"px": px, "why": why, "quote_t": (q or {}).get("quote_t"),
            "gap_r": gap_r(side, px, fill_px, r) if px is not None else None,
            "basis": (q or {}).get("basis"), "ah_breaches": list(breaches or [])}


def ah_breaches(side: str, S, quotes, rth_window: Optional[tuple]) -> list:
    """Quotes OUTSIDE [rth_open, rth_close) whose bid (long) / ask (short) is through S: recorded, never filled."""
    if rth_window is None:
        return []
    o, c = rth_window
    return _breaches(side, S, [q for q in quotes or [] if (q or {}).get("quote_t") is not None
                               and not (o <= q["quote_t"] < c)])


def _breaches(side: str, S, quotes) -> list:
    need = _need(side)
    out = []
    for q in quotes or []:
        t = (q or {}).get("quote_t")
        if t is None:
            continue
        px = D(q.get(need))
        if px is not None and px > 0 and (px <= D(S) if side == "long" else px >= D(S)):
            out.append({"why": AH_BREACH, "quote_t": t, "px": px, "basis": q.get("basis")})
    return out


def stop_fill(side: str, S, quotes_after, kind: str, slippage_pct=None, *, not_before: Optional[datetime] = None,
              fill_px=None, r_ps=None, rth_window: Optional[tuple] = None) -> dict:
    """The fill of a stop at S -> {px|None, why, quote_t, gap_r, basis, ah_breaches}.

    kind "intraday":    the first executable quote inside rth_window (if given) and at/after not_before that is
                        through S → that quote × POUNCE_INTRADAY_SLIPPAGE_PCT against the trade; none → not_touched.
    kind "gap_open":    not_before (the next RTH open) is REQUIRED. The first executable quote at or after it: through
                        S → that quote × POUNCE_GAP_SLIPPAGE_PCT (gap_open); above S (long) → open_not_through (the
                        stop keeps resting); none → gap_no_quote.
    kind "halt_resume": not_before = the resume time (required); as gap_open with why halt_resume."""
    if kind not in KINDS:
        raise ValueError("kind must be one of %s" % (KINDS,))
    need = _need(side)
    if slippage_pct is None:
        slippage_pct = P.POUNCE_INTRADAY_SLIPPAGE_PCT if kind == "intraday" else P.POUNCE_GAP_SLIPPAGE_PCT
    qs = list(quotes_after or [])
    if kind == "intraday":
        breaches = ah_breaches(side, S, _after(qs, not_before), rth_window)
        for q in _after(qs, not_before):
            if rth_window is not None and q.get("quote_t") is not None and \
                    not (rth_window[0] <= q["quote_t"] < rth_window[1]):
                continue
            if executable(q, need) and _through(side, q, S):
                return _res(adverse(q[need], side, slippage_pct), INTRADAY, q, side, fill_px, r_ps, breaches)
        return _res(None, NOT_TOUCHED, None, side, breaches=breaches)
    if not_before is None:
        raise ValueError("%s needs not_before (the next RTH open / the resume time)" % kind)
    _aware(not_before)
    pre = [q for q in qs if (q or {}).get("quote_t") is not None and q["quote_t"] < not_before]
    breaches = _breaches(side, S, pre) if kind == "gap_open" else []
    q = first_executable(qs, need, not_before)
    if q is None:
        return _res(None, GAP_NO_QUOTE, None, side, breaches=breaches)
    if not _through(side, q, S):
        return _res(None, OPEN_NOT_THROUGH if kind == "gap_open" else RESUME_NOT_THROUGH, q, side, breaches=breaches)
    why = GAP_OPEN if kind == "gap_open" else HALT_RESUME
    return _res(adverse(q[need], side, slippage_pct), why, q, side, fill_px, r_ps, breaches)


def market_fill(side: str, quotes_after, slippage_pct=None, *, not_before: datetime, why: str,
                fill_px=None, r_ps=None) -> dict:
    """A market exit on a gap / halt resume (GG carried_overnight, Luk next_open, SF rest): the first executable quote
    at or after not_before × POUNCE_GAP_SLIPPAGE_PCT against the trade, whatever S is; none → gap_no_quote."""
    _aware(not_before)
    need = _need(side)
    if slippage_pct is None:
        slippage_pct = P.POUNCE_GAP_SLIPPAGE_PCT
    q = first_executable(quotes_after, need, not_before)
    if q is None:
        return _res(None, GAP_NO_QUOTE, None, side)
    return _res(adverse(q[need], side, slippage_pct), why, q, side, fill_px, r_ps)


def limit_fill(side: str, limit, quotes_after, *, not_before: Optional[datetime] = None,
               rth_window: Optional[tuple] = None) -> dict:
    """A resting exit limit (a long's sell partial / a short's cover partial): the first executable quote at or after
    not_before (inside rth_window if given) with bid ≥ limit (long) / ask ≤ limit (short) fills AT THAT QUOTE — the
    bid / ask itself, never the limit, never the open print, no favourable slippage."""
    need = _need(side)
    for q in _after(quotes_after, not_before):
        if rth_window is not None and q.get("quote_t") is not None and \
                not (rth_window[0] <= q["quote_t"] < rth_window[1]):
            continue
        if not executable(q, need):
            continue
        if (D(q["bid"]) >= D(limit)) if side == "long" else (D(q["ask"]) <= D(limit)):
            return _res(D(q[need]), LIMIT_FILL, q, side)
    return _res(None, LIMIT_NOT_REACHED, None, side)


def halt_fill(side: str, S, quotes_after, halt: Optional[dict], slippage_pct=None, *, fill_px=None,
              r_ps=None) -> dict:
    """A stop across a halt. halt = {halted: True|False|None, resume_t}. Unknown (halted None, or no dict) → no fill,
    halt_unknown_hold; halted with no resume → no fill, halted_hold; resumed → stop_fill(kind "halt_resume")."""
    if not isinstance(halt, dict) or halt.get("halted") is None:
        return _res(None, HALT_UNKNOWN, None, side)
    if halt.get("resume_t") is None:
        if halt.get("halted"):
            return _res(None, HALTED, None, side)
        return _res(None, HALT_UNKNOWN, None, side)
    return stop_fill(side, S, quotes_after, "halt_resume", slippage_pct, not_before=halt["resume_t"],
                     fill_px=fill_px, r_ps=r_ps)


def walk_resting(side: str, stop_px, stop_qty: int, limits: list, quotes, slippage_pct=None, *,
                 not_before: Optional[datetime] = None, rth_window: Optional[tuple] = None) -> list:
    """The resting stop and partial limits over an intraday quote stream, for the mock / replay. limits =
    [(k, limit_px, qty)]. Per CLOSED-minute bucket of quote_t: if any executable quote in the minute is through the
    stop, the stop fills (intraday slippage) and no limit fills in that minute — stop first on a minute that holds
    both (the 🏁 grader's rule, stockfessor/ledger.py:1-10), the conservative order. Otherwise each limit fills at the
    first quote in the minute reaching it. The stop qty drops by every partial filled before it. Returns the events
    in order: {kind "stop"|"partial", k, qty, px, quote_t}."""
    need = _need(side)
    if slippage_pct is None:
        slippage_pct = P.POUNCE_INTRADAY_SLIPPAGE_PCT
    by_min: dict = {}
    order = []
    for q in _after(quotes, not_before):
        t = (q or {}).get("quote_t")
        if t is None or not executable(q, need):
            continue
        if rth_window is not None and not (rth_window[0] <= t < rth_window[1]):
            continue
        m = t.replace(second=0, microsecond=0)
        if m not in by_min:
            by_min[m] = []
            order.append(m)
        by_min[m].append(q)
    left = int(stop_qty)
    pending = [(k, D(px), int(n)) for k, px, n in limits]
    out = []
    for m in order:
        qs = by_min[m]
        hit = next((q for q in qs if _through(side, q, stop_px)), None)
        if hit is not None:
            if left > 0:
                out.append({"kind": "stop", "k": None, "qty": left, "px": adverse(hit[need], side, slippage_pct),
                            "quote_t": hit["quote_t"]})
            return out
        still = []
        for k, px, n in pending:
            q = next((q for q in qs if (D(q["bid"]) >= px if side == "long" else D(q["ask"]) <= px)), None)
            if q is not None and n > 0:
                n = min(n, left)
                out.append({"kind": "partial", "k": k, "qty": n, "px": D(q[need]), "quote_t": q["quote_t"]})
                left -= n
            else:
                still.append((k, px, n))
        pending = still
    return out
