"""Stock-wide, on-demand pattern discovery. No Gajjala listing, float, price,
gap, or session-volume eligibility; reuse its closed-bar geometry unchanged.
A scan is a timestamped research snapshot, never an alert or trading command.
"""
from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from chart_maps.gajjala import bars, detectors, scanner
from sepa.levered_etf import STOCK_TYPES

log = logging.getLogger(__name__)
ET = ZoneInfo("America/New_York")
SETUPS = ("horizontal_fade", "intraday_vcp", "reversal_squeeze")
RULES = (("5m", "5min"), ("15m", "15min"), ("1m", "1min"))
# Transport limits, not pattern criteria. No cap on the stock universe.
WORKERS = 4
BATCH_SIZE = 32
MINUTE_CHART_BARS = 240
VISIBLE_STATES = {"forming", "partial", "aplus", "triggered", "stopped"}
STATE_ORDER = {"aplus": 0, "triggered": 0, "forming": 2, "partial": 3, "stopped": 4}


def session_for(now: datetime) -> date:
    from catalysts.medical.reaction import is_market_day, prev_market_day
    et = now.astimezone(ET)
    d = et.date()
    return d if is_market_day(d) and et.time() >= time(4) else prev_market_day(d)


def universe(session: date) -> list[str]:
    """Complete current reference stock map, not the Gajjala screened list."""
    from chart_maps.gajjala.store import default
    doc = default().types_map() or {}
    if doc.get("complete") and doc.get("as_of") == session.isoformat():
        types = dict(doc.get("pairs") or [])
    else:
        types, complete, _ = scanner.fetch_type_map()
        if not complete:
            raise RuntimeError("Stock reference coverage incomplete; no narrower fallback")
    result = sorted(s for s, typ in types.items() if typ in STOCK_TYPES)
    if not result:
        raise RuntimeError("No classified stocks in reference map")
    return result


def _finite(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def read_patterns(frames) -> list[dict]:
    """No K11 gate, and only the independent reversal read skips float.
    Criteria within the pattern (leg, EMA, contraction, dry volume, break, stop)
    are not loosened. Map strategy labels to geometry-only discovery.
    """
    f5, f15 = frames.f5, frames.f15
    if f5 is None:
        return []
    calls = (
        lambda: detectors.horizontal_fade(f15, f5, frames.minutes15, frames.minutes5),
        lambda: detectors.intraday_vcp(f5, frames.minutes5),
        lambda: detectors.reversal_squeeze(f5, frames.minutes5, float_binding=False),
    )
    out = []
    for setup, fn in zip(SETUPS, calls):
        r = fn()
        if r.get("state") not in VISIBLE_STATES:
            continue
        f = frames.frame(r.get("frame") or "5m")
        last = f.today.stop - 1
        if last < f.today.start:
            continue
        label = ("breakout" if r["state"] in ("aplus", "triggered")
                 else "ready" if r["state"] == "forming" and r.get("ready")
                 else r["state"])
        out.append({
            "symbol": frames.symbol, "setup": setup, "status": label,
            "rank": 1 if label == "ready" else STATE_ORDER[r["state"]],
            "frame": r.get("frame"), "bar_as_of": r.get("as_of_bar_t"),
            "trigger": _finite(r.get("trigger")), "stop": _finite(r.get("stop")),
            "risk_pct": _finite(r.get("risk_pct")), "price": _finite(f.c[last]),
            "cycles": r.get("cycles"), "entry_bar_t": r.get("entry_bar_t"),
            "reason": r.get("reason"), "criteria": r.get("criteria") or [],
            "missed": r.get("missed") or [], "unjudged": r.get("unjudged") or [],
            "volume": _finite(sum(f.v[i] for i in f.today)),
        })
    return out


def chart_payload(frames) -> dict:
    """Persist only charts for hits; return one ticker on expansion, not all."""
    out = {}
    for tf, _ in RULES:
        f = frames.by.get(tf)
        if f is None or not len(f.today):
            continue
        cap = MINUTE_CHART_BARS if tf == "1m" else None
        payload = bars.tile_payload(frames, tf, max_bars=cap)
        start = max(f.today.start, f.today.stop - cap) if cap else f.today.start
        ema50 = bars._masked_ema(f.df["close"], 50)
        if any(x is not None for x in ema50[start:f.today.stop]):
            payload["curves"].append({"tone": "ema50", "label": "50 EMA",
                                      "values": ema50[start:f.today.stop]})
        out[tf] = payload
    return out


def read_symbol(symbol: str, session: date, now: datetime) -> dict:
    from catalysts.medical.reaction import prev_market_day
    from daytrading import data
    from sepa.symbols import for_massive
    msym = for_massive(symbol)
    try:
        data.clear_fetch_failed()
        today = data.load_intraday(msym, session, include_premarket=True, include_afterhours=True)
        if today is None or today.empty:
            return {"symbol": symbol, "coverage": "failed" if data.last_fetch_failed() else "no_bars"}
        data.clear_fetch_failed()
        prior = data.load_intraday(msym, prev_market_day(session),
                                   include_premarket=True, include_afterhours=True)
        frames = bars.build_frames(symbol, session, now, prior, today, rules=RULES[:2])
        if frames is None:
            return {"symbol": symbol, "coverage": "no_closed_bars"}
        reads = read_patterns(frames)
        coverage = "read" if prior is not None and not prior.empty else "no_prior"
        for read in reads:
            read["coverage"] = coverage
        if reads:
            one = bars.build_frames(symbol, session, now, prior, today, rules=(RULES[2],))
            if one:
                frames.by.update(one.by)
        return {"symbol": symbol, "coverage": coverage,
                "patterns": reads, "charts": chart_payload(frames) if reads else {}}
    except Exception:
        log.warning("Intraday pattern read failed for %s", symbol)
        return {"symbol": symbol, "coverage": "failed"}


def batches(symbols, session, now, *, reader=read_symbol):
    """All symbols attempted once; capped concurrency and visible coverage."""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for i in range(0, len(symbols), BATCH_SIZE):
            yield list(pool.map(lambda s: reader(s, session, now), symbols[i:i+BATCH_SIZE]))
