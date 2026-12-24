"""Research context — the entry block at the signal and the study's execution primitives (spec 2026-12-24 §3.2, §3.3,
§4.4, §4.4a, §4.5; WP-5).

RESEARCH ONLY. PURE: no I/O, no fetch, no write, no order. Every number is an UNMEASURED research hypothesis; nothing
here is a gate, a filter or a score. A study fill is a SIMULATED fill and says so; it never enters a snapshot row or a
ledger.

`read(alert, quote, levels, liquidity, flags, T, P)` builds the §3.2 fields:
  * `risk_ps` — long trigger − stop, short stop − trigger. 0 → `zero_risk`, negative / missing → `invalid_stop`; every
    ratio in R is then null with the same reason and the row is still kept.
  * The feature quote is the last one stamped at or before `P`. A quote stamped after `P` is REFUSED (raises). In a
    `rebuilt` row there is no quote: null, `not_captured_live` (the study fetches history later — HIS CALL #10, not
    approved). No quote is never filled from a bar close, a midpoint, an average spread or zero.
  * `obstacle_r` — the nearest rebuilt level beyond the trigger in the trade's direction ÷ `risk_ps`; none →
    `no_obstacle_found`, never "clear". A zone source is refused there; zones go to `zone_obstacle_r` only (logged).

The cost model (§4.5, amended 2026-12-24): per side, in dollars per share, half-spread from the real quote at the fill
plus slippage = max(depth, volume); `cost_unknown` when the quote, the displayed-size unit or `V5$` is missing — never
zero, never filled in from 5 bps. The old fixed 30 s / 5 bps assumption is ONE sensitivity row (`fixed_row_cost_ps`).
Latency comes from the OBSERVED distribution (`fill_delays`), not one fixed number.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, List, Optional, Sequence

import numpy as np

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS
from research_context.sources import LookAheadError, closed_by, ONE_MIN
from scalping import costs as _COSTS

QUOTE_BASES = ("live_nbbo", "historical_nbbo")
SIZE_UNITS = {"shares": 1, "round_lots": 100}     # the displayed-size unit must be CONFIRMED per date (§4.5)
SIMULATED = "simulated"
R_FIELDS = ("spread_over_risk", "extension_r", "close_extension_r", "obstacle_r", "zone_obstacle_r")


class RefusedError(ValueError):
    """A refused study input (a delay ≤ 0, a zone in obstacle_r, …)."""


def _num(x: Any) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def quote_t(q: Optional[dict]) -> Optional[datetime]:
    """The quote's OWN exchange time (`sip_timestamp` ns / ms / s, or `t` / ISO) → aware UTC; None when absent."""
    if not isinstance(q, dict):
        return None
    raw = q.get("sip_timestamp", q.get("t"))
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 1e17:
        return datetime.fromtimestamp(float(raw) / 1e9, tz=timezone.utc)
    return SS.parse_ts(raw)


def _risk(side: str, trigger: Optional[float], stop: Optional[float]):
    """(risk_ps or None, null reason or None)."""
    if trigger is None or stop is None or trigger <= 0 or stop <= 0:
        return None, "invalid_stop"
    r = (trigger - stop) if side == "long" else (stop - trigger)
    if r == 0:
        return None, "zero_risk"
    if r < 0:
        return None, "invalid_stop"
    return r, None


def check_quote(q: Optional[dict], P: datetime, *, missing_reason: str = "not_captured_live"):
    """(quote dict with bid / ask / t / age, or None, null reason). Refuses (raises) a quote stamped after `P`."""
    if q is None:
        return None, S.check_reason(missing_reason)
    t = quote_t(q)
    if t is None:
        return None, "quote_no_timestamp"
    if t > P:
        raise LookAheadError(f"quote stamped {t.isoformat()} is after the feature moment {P.isoformat()}")
    bid, ask = _num(q.get("bid", q.get("bid_price"))), _num(q.get("ask", q.get("ask_price")))
    if bid is None or ask is None or bid <= 0 or ask <= 0:
        return None, "no_quote"
    if bid > ask:
        return None, "quote_crossed"
    age = (P - t).total_seconds()
    out = {"bid": bid, "ask": ask, "t": t, "age_s": age,
           "bid_size": _num(q.get("bid_size")), "ask_size": _num(q.get("ask_size")),
           "basis": q.get("basis")}
    if age > C.QUOTE_MAX_AGE_SEC:
        return out, "stale_quote"
    return out, None


def _f(name, value, *, kind="measured", source="research_context.execution", as_of=None, inputs=None, reason=None):
    return S.field(name, value, kind=kind, source=source, as_of=as_of, inputs=inputs,
                   reason=None if value is not None else reason)


def read(alert: dict, quote: Optional[dict], levels: Sequence[dict], liquidity: dict, flags: dict, T, P, *,
         quote_missing_reason: str = "not_captured_live", zone_levels: Optional[Sequence[dict]] = None,
         level_gaps: Optional[dict] = None) -> dict:
    """The §3.2 entry block as rc1 fields. `alert` = `snapshot.signal_of(...)` (side, trigger, stop, optional
    `entry_bar_close`); `T` = the entry bar's close; `P` = `claimed_at`, the one feature moment. `P` before `T` raises.

    `level_gaps` = `sources.level_gaps(...)`: a level group that could not be built makes `obstacles` / `obstacle_r`
    null with its reason (the missing source could be the nearest — a partial set is never the answer), and a split
    inside the daily levels' span makes them null, `split_suspect` (§2.2 #6). An unread split list keeps the value
    with `split: "unchecked"`. None = the caller built no gap report (the levels are taken as complete).

    Every bar-built field is stamped `as_of` = the latest moment its inputs may carry (≤ `T`); quote-built fields carry
    the quote's own time; a field with no provable time keeps `as_of` None (the store never lets such a field fill
    late)."""
    t_close = SS.parse_ts(T)
    p = SS.parse_ts(P)
    if t_close is None or p is None:
        raise ValueError("T and P must be moments")
    if p < t_close:
        raise LookAheadError("P (publication) cannot be before T (the entry bar's close)")
    side = alert.get("side")
    if side not in ("long", "short"):
        raise ValueError(f"unknown side {side!r}")
    trig, stop = _num(alert.get("trigger")), _num(alert.get("stop"))
    risk, rreason = _risk(side, trig, stop)
    out = {}
    out["risk_ps"] = _f("risk_ps", risk, as_of=p, reason=rreason, inputs={"side": side, "trigger": trig, "stop": stop})

    q, qreason = check_quote(quote, p, missing_reason=quote_missing_reason)
    basis = None
    if q is not None:
        basis = q["basis"] if q["basis"] in QUOTE_BASES else None
    usable = q is not None and qreason is None
    qin = {"bid": q["bid"], "ask": q["ask"], "t": q["t"]} if q is not None else {}
    out["quote"] = _f("quote", dict(qin) if q is not None and basis is not None else None, kind="copied",
                      source=basis or "quote", as_of=q["t"] if q is not None else None,
                      reason=qreason if qreason else (None if basis else "no_quote"))
    out["quote_age_s"] = _f("quote_age_s", q["age_s"] if q is not None else None, as_of=p,
                            reason=qreason or "no_quote")
    for k in ("bid_size", "ask_size"):
        out[k] = _f(k, q[k] if q is not None else None, kind="copied", source=basis or "quote",
                    as_of=q["t"] if q is not None else None,
                    reason=(qreason or "no_quote") if q is None or q[k] is None else None)
    if q is not None and basis is None:
        usable, qreason = False, "no_quote"
    out["quote_basis"] = _f("quote_basis", basis if q is not None else None, kind="copied", source="quote",
                            reason=qreason or "no_quote")

    exec_px = (q["ask"] if side == "long" else q["bid"]) if usable else None
    out["exec_px"] = _f("exec_px", exec_px, kind="copied", source=basis or "quote", as_of=q["t"] if q else None,
                        reason=qreason or "no_quote")

    def r_of(num: Optional[float], fallback: str) -> tuple:
        if risk is None:
            return None, rreason
        if num is None:
            return None, fallback
        return num / risk, None

    spread = (q["ask"] - q["bid"]) if usable else None
    v, why = r_of(spread, qreason or "no_quote")
    q_as_of = q["t"] if usable else None
    out["spread_over_risk"] = _f("spread_over_risk", v, as_of=q_as_of, reason=why,
                                 inputs={"spread": spread, "risk_ps": risk})
    ext = None
    if usable and trig is not None:
        ext = (q["ask"] - trig) if side == "long" else (trig - q["bid"])
    v, why = r_of(ext, qreason or "no_quote")
    out["extension_r"] = _f("extension_r", v, as_of=q_as_of, reason=why, inputs={"exec_px": exec_px, "trigger": trig})
    close = _num(alert.get("entry_bar_close"))
    cext = None
    if close is not None and trig is not None:
        cext = (close - trig) if side == "long" else (trig - close)
    v, why = r_of(cext, "minutes_not_cached")
    out["close_extension_r"] = _f("close_extension_r", v, as_of=t_close, reason=why,
                                  inputs={"entry_bar_close": close, "trigger": trig})

    lv = []
    for x in levels or []:
        src = str(x.get("source") or "")
        if "zone" in src.lower():
            raise RefusedError("a zone never enters obstacle_r (zones are kept 7 days; logged as zone_obstacle_r)")
        px = _num(x.get("price"))
        if px is None or trig is None:
            continue
        if (side == "long" and px > trig) or (side == "short" and px < trig):
            lv.append({"price": px, "source": src, "date": x.get("date"), "dist": abs(px - trig)})
    lv.sort(key=lambda d: (d["dist"], d["source"]))
    seen = sorted({str(x.get("source")) for x in levels or []})
    gap_in = {"sources_built": seen}
    gap_reason = None
    if level_gaps is not None:
        from research_context.market import SPLIT_SUSPECT
        from research_context.sources import DAILY_LEVEL_SOURCES, LEVEL_GROUPS
        missing = [(g, level_gaps.get(g)) for g in LEVEL_GROUPS if level_gaps.get(g)]
        split = level_gaps.get("split") or {}
        gap_in.update({"gaps": {g: r for g, r in missing}, "split": split.get("split"),
                       "split_events": split.get("events") or []})
        if missing:
            gap_reason = S.check_reason(missing[0][1])
        elif split.get("split") == SPLIT_SUSPECT and any(x.get("source") in DAILY_LEVEL_SOURCES for x in levels or []):
            gap_reason = "split_suspect"
    if gap_reason is not None:
        out["obstacles"] = _f("obstacles", None, as_of=t_close, reason=gap_reason, inputs=gap_in)
        v, why = (None, rreason) if risk is None else (None, gap_reason)
    else:
        out["obstacles"] = _f("obstacles", [{k: d[k] for k in ("price", "source", "date")} for d in lv] or None,
                              as_of=t_close, reason="no_obstacle_found", inputs=gap_in)
        v, why = r_of(lv[0]["dist"] if lv else None, "no_obstacle_found")
    out["obstacle_r"] = _f("obstacle_r", v, as_of=t_close, reason=why,
                           inputs=dict(gap_in, nearest=lv[0]["price"] if lv and gap_reason is None else None,
                                       nearest_source=lv[0]["source"] if lv and gap_reason is None else None))
    if zone_levels is None:
        out["zone_obstacle_r"] = _f("zone_obstacle_r", None, reason="not_covered")
    else:
        zl = [_num(z.get("price")) for z in zone_levels]
        zl = sorted(abs(z - trig) for z in zl if z is not None and trig is not None
                    and ((side == "long" and z > trig) or (side == "short" and z < trig)))
        v, why = r_of(zl[0] if zl else None, "no_obstacle_found")
        out["zone_obstacle_r"] = _f("zone_obstacle_r", v, reason=why, inputs={"logged_only": True})

    for k in ("adv_usd_50", "session_usd"):
        f = (liquidity or {}).get(k)
        if not S.is_field(f):
            raise ValueError(f"liquidity[{k!r}] must be an rc1 field")
        out[k] = f
    for k, f in (flags or {}).items():
        if not S.is_field(f):
            raise ValueError(f"flags[{k!r}] must be an rc1 field")
        out[k] = f
    return out


# ── the study's execution primitives (§4.4, §4.5) ─────────────────────────────────────────────────────────────────
def quantiles(values: Iterable[float], points: Sequence[int]) -> List[float]:
    """numpy linear percentiles (the house default, `chart_maps/gajjala/latency.py`) of the OBSERVED values."""
    xs = [v for v in (_num(x) for x in values) if v is not None]
    if not xs:
        raise RefusedError("no observed values")
    return [float(np.percentile(np.array(xs, dtype=float), p)) for p in points]


def fill_delays(observed_s: Iterable[float]) -> List[float]:
    """The five fill delays d (s) = the p10 / p25 / p50 / p75 / p90 of the OBSERVED time-to-fill (§4.4). A delay of 0 or
    less is refused: the fill quote must be a different, later read than the feature quote."""
    ds = quantiles(observed_s, C.FILL_DELAY_QUANTILES)
    if any(d <= 0 for d in ds):
        raise RefusedError("a fill delay of 0 s or less is refused")
    return ds


def feature_quote(quotes: Sequence[dict], P) -> Optional[dict]:
    """The last quote stamped at or before `P` (the feature read)."""
    p = SS.parse_ts(P)
    best = None
    for q in quotes or []:
        t = quote_t(q)
        if t is not None and t <= p and (best is None or t >= quote_t(best)):
            best = q
    return best


def simulated_fill(quotes: Sequence[dict], P, d: float, side: str) -> dict:
    """The first real, uncrossed ask (long) / bid (short) stamped at or after `P + d`, waiting at most
    `C.FILL_QUOTE_WAIT_SEC`. None → `no_quote` (counted, never dropped). Labelled `simulated`."""
    dd = _num(d)
    if dd is None or dd <= 0:
        raise RefusedError("a fill delay of 0 s or less is refused")
    if side not in ("long", "short"):
        raise ValueError(f"unknown side {side!r}")
    p = SS.parse_ts(P)
    at = p + timedelta(seconds=dd)
    until = at + timedelta(seconds=C.FILL_QUOTE_WAIT_SEC)
    rows = sorted(((quote_t(q), q) for q in quotes or [] if quote_t(q) is not None), key=lambda x: x[0])
    for t, q in rows:
        if t < at or t > until:
            continue
        bid, ask = _num(q.get("bid", q.get("bid_price"))), _num(q.get("ask", q.get("ask_price")))
        if bid is None or ask is None or bid <= 0 or ask <= 0 or bid > ask:
            continue
        return {"px": ask if side == "long" else bid, "t": t, "delay_s": dd, "basis": SIMULATED, "quote": q,
                "reason": None}
    return {"px": None, "t": None, "delay_s": dd, "basis": SIMULATED, "quote": None, "reason": "no_quote"}


def half_spread(bid, ask) -> Optional[float]:
    b, a = _num(bid), _num(ask)
    if b is None or a is None or b <= 0 or a <= 0 or b > a:
        return None
    return (a - b) / 2.0


def depth_slip(hs: float, order_shares: float, displayed_shares: float) -> float:
    """half-spread × max(0, Q ÷ S − 1) × `C.SLIP_DEPTH_MULT` (MINE, UNMEASURED). An order inside the size pays 0."""
    return hs * max(0.0, order_shares / displayed_shares - 1.0) * C.SLIP_DEPTH_MULT


def volume_slip(h5: float, l5: float, order_usd: float, v5_usd: float) -> float:
    """(H5 − L5) × √(Q$ ÷ V5$) × `C.SLIP_VOLUME_MULT` (MINE, UNMEASURED)."""
    return (h5 - l5) * math.sqrt(order_usd / v5_usd) * C.SLIP_VOLUME_MULT


def _unknown(why: str, **inputs) -> dict:
    return {"value": None, "reason": S.check_reason("cost_unknown"), "why": why, "inputs": inputs}


def side_cost_ps(quote: Optional[dict], taken: str, order_usd, bars_1m: Sequence[tuple], fill_t, *,
                 size_unit: Optional[str]) -> dict:
    """The primary §4.5 cost of ONE side, $/share beyond the midpoint: half-spread + max(depth, volume) slippage.

    `taken` = "ask" (buying) or "bid" (selling); `bars_1m` = `(t_start, o, h, l, c, v)`; the last `C.SLIP_VOLUME_BARS`
    bars CLOSED by `fill_t` give H5 / L5 / V5$. `size_unit` must be confirmed ("shares" / "round_lots"). Any missing
    piece → `cost_unknown` (never zero, never 5 bps)."""
    if taken not in ("ask", "bid"):
        raise ValueError(f"taken must be 'ask' or 'bid', not {taken!r}")
    if not isinstance(quote, dict):
        return _unknown("no_quote")
    hs = half_spread(quote.get("bid"), quote.get("ask"))
    if hs is None:
        return _unknown("no_quote")
    q_usd = _num(order_usd)
    if q_usd is None or q_usd <= 0:
        return _unknown("no_order_size")
    unit = SIZE_UNITS.get(size_unit) if isinstance(size_unit, str) else None
    if unit is None:
        return _unknown("size_unit_unconfirmed", size_unit=size_unit)
    disp = _num(quote.get(f"{taken}_size"))
    if disp is None or disp <= 0:
        return _unknown("no_displayed_size")
    px = _num(quote.get(taken))
    shares = q_usd / px
    depth = depth_slip(hs, shares, disp * unit)
    ft = SS.parse_ts(fill_t)
    if ft is None:
        return _unknown("no_fill_time")
    rows = sorted((b for b in bars_1m or [] if SS.parse_ts(b[0]) is not None),
                  key=lambda b: SS.parse_ts(b[0]))
    rows = [(SS.parse_ts(b[0]),) + tuple(_num(x) for x in b[1:6]) for b in rows]
    last = closed_by(rows, ft)[-C.SLIP_VOLUME_BARS:]
    if len(last) < C.SLIP_VOLUME_BARS or any(b[2] is None or b[3] is None or b[4] is None or b[5] is None
                                             for b in last):
        return _unknown("v5_short", bars=len(last))
    v5 = sum(b[4] * b[5] for b in last)
    if v5 <= 0:
        return _unknown("zero_v5")
    h5, l5 = max(b[2] for b in last), min(b[3] for b in last)
    vol = volume_slip(h5, l5, q_usd, v5)
    slip = max(depth, vol)
    return {"value": hs + slip, "reason": None, "why": None,
            "inputs": {"half_spread": hs, "depth": depth, "volume": vol, "slippage": slip, "order_shares": shares,
                       "displayed_shares": disp * unit, "h5": h5, "l5": l5, "v5_usd": v5,
                       "order_over_v5": q_usd / v5}}


def fees_ps(price, *, selling: bool) -> Optional[float]:
    """Commission + (sell side) SEC fee and FINRA TAF per share, from `scalping/costs.py` (imported, never retyped)."""
    px = _num(price)
    if px is None or px <= 0:
        return None
    out = _COSTS.COMMISSION_PER_SHARE
    if selling:
        out += px * _COSTS.SEC_FEE_PCT_SELL / 100.0 + _COSTS.FINRA_TAF_PER_SHARE_SELL
    return out


def fixed_row_cost_ps(quote: Optional[dict]) -> dict:
    """SENSITIVITY ROW (1) only — the old fixed assumption: real half-spread + `C.SENS_FIXED_BPS_PER_SIDE` bps of the
    midpoint per side (fill at `P + C.SENS_FIXED_DELAY_SEC`). Never a verdict; a missing quote is `cost_unknown`."""
    if not isinstance(quote, dict):
        return _unknown("no_quote")
    hs = half_spread(quote.get("bid"), quote.get("ask"))
    if hs is None:
        return _unknown("no_quote")
    mid = (float(quote["bid"]) + float(quote["ask"])) / 2.0
    return {"value": hs + mid * C.SENS_FIXED_BPS_PER_SIDE / 1e4, "reason": None, "why": None,
            "inputs": {"half_spread": hs, "bps": C.SENS_FIXED_BPS_PER_SIDE, "delay_s": C.SENS_FIXED_DELAY_SEC,
                       "row": "sensitivity"}}


__all__ = ["read", "check_quote", "quote_t", "fill_delays", "feature_quote", "simulated_fill", "half_spread",
           "depth_slip", "volume_slip", "side_cost_ps", "fees_ps", "fixed_row_cost_ps", "quantiles", "RefusedError",
           "LookAheadError", "QUOTE_BASES", "SIZE_UNITS", "R_FIELDS"]
