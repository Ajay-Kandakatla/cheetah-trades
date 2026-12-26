"""High Beta strong / weak price action: pure maths on cached daily bars.

The High Beta memo supplies its eligible members (no independent stock list).
No network, database, or order calls; a watch-only research view, not a gate.
OFF by default: `PRICE_ACTION_ON` is read per call, and while it is off the
High Beta tab neither computes nor serves anything from this module.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import math

from supply_demand import key_levels as KL
from sepa import prices

PRICE_ACTION_ON = False                       # default off pending Ajay's review

HISTORY = 100
FAST, SLOW = 20, 50
REL_FAST, REL_SLOW = 5, 21
STRUCTURE = 5
SCALE_RATIO = 2.0
DISPLAY_LIMIT = 20
BENCHMARK = "SPY"
VIEWS = [{"key": "strong", "label": "Strong price action — watch only", "order": "strongest first"},
         {"key": "weak", "label": "Weak price action — watch only", "order": "weakest first"}]
NOTE = "Watch only. No validated entry or short edge. Borrow and intraday are not read."
REASON_SESSION = "session_not_current"
RULES = (f"Strong: {REL_FAST}- and {REL_SLOW}-session returns exceed {BENCHMARK}, "
         f"close above the prior {STRUCTURE} session highs, close > EMA{FAST} > EMA{SLOW}. "
         f"Weak: strict reverse, below the prior {STRUCTURE} session lows. "
         f"EMAs seed at the first close of {HISTORY} consecutive completed sessions. "
         f"Order: {REL_SLOW}-session excess return, then {REL_FAST}-session excess return, then symbol.")
SOURCE = ("Every High Beta name, before the red-only view, the boxes and the chart limit. "
          "Daily bars from the adjusted-price cache; final prints and split history are not "
          "checked here. Sector relative strength is not read. "
          f"Jumps of {SCALE_RATIO:g}x or more between a close and the next open are held out.")


def enabled() -> bool:
    """The one switch, read per call."""
    return PRICE_ACTION_ON is True


def market_days(end: date) -> list[str]:
    if not KL._is_market_day(end):
        raise ValueError("not_market_session")
    dates = [end]
    for _ in range(HISTORY - 1):
        earlier = KL.prev_market_day(dates[-1])
        if earlier >= dates[-1] or not KL._is_market_day(earlier):
            raise ValueError("invalid_market_calendar")
        dates.append(earlier)
    return [d.isoformat() for d in reversed(dates)]

def _positive(value) -> bool:
    try:
        return math.isfinite(float(value)) and float(value) > 0
    except (TypeError, ValueError, OverflowError):
        return False

def aligned(frame, dates):
    """(OHLC tuples, reason) on the exact exchange calendar. Never forward-fill."""
    if frame is None or len(frame) == 0:
        return None, "missing_frame"
    try:
        expected = set(dates)
        indexed = {}
        # Price-cache timestamps are nominal calendar sessions, not instants to convert
        # into ET (the 02:00 UTC provider change would shift them back a date).
        for d, row in zip(prices._day_index(frame), frame[["open", "high", "low", "close"]].itertuples(index=False, name=None)):
            day = d.date().isoformat()
            if day not in expected:
                continue
            if day in indexed:
                return None, "duplicate_session"
            if not all(_positive(v) for v in row):
                return None, "invalid_ohlc"
            o, h, lo, c = (float(v) for v in row)
            if h < max(o, c) or lo > min(o, c):
                return None, "invalid_ohlc"
            indexed[day] = (o, h, lo, c)
        if any(d not in indexed for d in dates):
            return None, "missing_session"
        bars = [indexed[d] for d in dates]
        for i in range(1, len(bars)):
            ratio = bars[i][0] / bars[i - 1][3]
            if ratio >= SCALE_RATIO or ratio <= (1.0 / SCALE_RATIO):
                return None, "suspect_scale"
        return bars, None
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError, IndexError):
        return None, "invalid_frame"

def _ema(closes, span):
    e = closes[0]
    a = 2.0 / (span + 1)
    prev = e
    for c in closes[1:]:
        prev = e
        e = a * c + (1 - a) * e
    return e, prev

def _ret(closes, n):
    return 100.0 * (closes[-1] / closes[-n - 1] - 1.0)

def weekly_context(bars, dates):
    """Two fully closed exchange weeks only; never label a developing week final."""
    d = date.fromisoformat(dates[-1])
    monday = d - timedelta(days=d.weekday())
    end = KL.prev_market_day(monday + timedelta(days=7))
    if end > d:
        end = KL.prev_market_day(monday)
    prev_end = KL.prev_market_day(end - timedelta(days=end.weekday()))
    try:
        i, j = dates.index(end.isoformat()), dates.index(prev_end.isoformat())
        return {"end": end.isoformat(), "previous_end": prev_end.isoformat(),
                "return_pct": 100.0 * (bars[i][3] / bars[j][3] - 1)}
    except (ValueError, IndexError, ZeroDivisionError):
        return None

def classify(bars, benchmark, dates):
    """The research rule: strict inequalities on unrounded numbers."""
    close = [b[3] for b in bars]
    spy = [b[3] for b in benchmark]
    rs5, rs21 = _ret(close, REL_FAST) - _ret(spy, REL_FAST), _ret(close, REL_SLOW) - _ret(spy, REL_SLOW)
    fast, fast_prev = _ema(close, FAST)
    slow, _ = _ema(close, SLOW)
    prior_high = max(b[1] for b in bars[-STRUCTURE-1:-1])
    prior_low = min(b[2] for b in bars[-STRUCTURE-1:-1])
    last = close[-1]
    state = "mixed"
    if rs5 > 0 and rs21 > 0 and last > prior_high and last > fast > slow:
        state = "strong"
    elif rs5 < 0 and rs21 < 0 and last < prior_low and last < fast < slow:
        state = "weak"
    reclaim = "above EMA20"
    if close[-2] <= fast_prev < last and last > fast:
        reclaim = "EMA20 close reclaim"
    elif close[-2] >= fast_prev and last < fast:
        reclaim = "EMA20 close loss"
    elif last <= fast:
        reclaim = "at/below EMA20"
    return {"state": state, "last_close": last, "relative_5d_pp": rs5, "relative_21d_pp": rs21,
            "ema20": fast, "ema50": slow, "prior_5_high": prior_high, "prior_5_low": prior_low,
            "ema20_context": reclaim, "weekly": weekly_context(bars, dates),
            "intraday_state": "not_read", "borrow_state": "not_read",
            "execution_eligibility": "not_evaluated"}

def unavailable(end, listed, reason, beta_session):
    return {"state": "unavailable", "as_of_session": end, "beta_reference_session": beta_session,
            "coverage": {"listed": listed, "strong": 0, "weak": 0, "mixed": 0, "unknown": listed},
            "unknown_reasons": {reason: listed}, "strong": [], "weak": [],
            "display_limit": DISPLAY_LIMIT, "views": VIEWS, "note": NOTE, "rules": RULES,
            "source": SOURCE, "reason": reason}

def build(rows, frames, *, end: date, beta_session: date, benchmark_symbol=BENCHMARK):
    """Classify all rated High Beta members, before ranking/truncation."""
    cutoff, beta_date = end.isoformat(), beta_session.isoformat()
    try:
        dates = market_days(end)
    except (ValueError, TypeError, RuntimeError, ImportError):
        return unavailable(cutoff, len(rows), "invalid_market_calendar", beta_date)
    benchmark, reason = aligned(frames.get(benchmark_symbol), dates)
    if benchmark is None:
        return unavailable(cutoff, len(rows), "benchmark_" + reason, beta_date)
    counts = {"strong": 0, "weak": 0, "mixed": 0, "unknown": 0}
    reasons = Counter()
    matched = {"strong": [], "weak": []}
    for symbol, member in rows.items():
        bars, reason = aligned(frames.get(symbol), dates)
        if bars is None:
            counts["unknown"] += 1
            reasons[reason] += 1
            continue
        try:
            result = classify(bars, benchmark, dates)
        except (ArithmeticError, ValueError, TypeError, IndexError):
            counts["unknown"] += 1
            reasons["invalid_calculation"] += 1
            continue
        state = result["state"]
        counts[state] += 1
        if state in matched:
            matched[state].append({"symbol": symbol, "beta": member.get("beta"),
                                   "categories": list(member.get("cats") or []),
                                   "adv50": member.get("adv50"), **result})
    for state, items in matched.items():
        sign = -1 if state == "strong" else 1
        items.sort(key=lambda r: (sign * r["relative_21d_pp"], sign * r["relative_5d_pp"], r["symbol"]))
        matched[state] = items[:DISPLAY_LIMIT]
    return {"state": "ready", "as_of_session": cutoff, "beta_reference_session": beta_date,
            "coverage": {"listed": len(rows), **counts}, "unknown_reasons": dict(reasons),
            **matched, "display_limit": DISPLAY_LIMIT, "views": VIEWS, "note": NOTE,
            "rules": RULES, "source": SOURCE, "reason": None}

def served(block, expected_session: str):
    """The block, or an unavailable one when its bars end on another session than
    the one expected now. Memo age plays no part: a refreshing or expired memo
    whose session is right still describes the same completed bars."""
    if not isinstance(block, dict):
        return None
    if block.get("as_of_session") != expected_session:
        return {**unavailable(block.get("as_of_session"), (block.get("coverage") or {}).get("listed", 0),
                              REASON_SESSION, block.get("beta_reference_session")),
                "expected_session": expected_session}
    return block
