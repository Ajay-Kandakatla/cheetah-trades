"""🇸🇪 Qullamaggie study (2026-12-13) — the trade walker. PURE: no file, no clock, no network.

PORTED from `eod-audits/research/2026-11-22_hold_rules_k_l/hr_sim.py` (outside the repo; the hold-rules study):
`find_entry` (fixed opening-range high only), `adr_ok`, `stop_bar`, `walk_entry_day`, `walk_stop_day`, `hold_k`,
`cost_side`, `_net`, `settle` and their helpers — the same logic line for line, proved by the Y4 parity test.

REMOVED GG-only pieces (deviations from hr_sim, listed in the prereg):
  * `LG.plan_of` (the GG ledger plan check) in `find_entry` -> a plain `E > S0 > 0` test ("no_risk" otherwise).
  * `FW.floors_ok` (GG's price / volume floors at the fill) in `ep_ok` -> not applied (he states no EP floor).
  * the GG instrument-type test in `ep_ok` -> not applied here (the study keeps point-in-time CS / ADRC upstream).
  * `SC._at_least` (the GG scanner's gap test) in `ep_ok` -> a plain `>=` on the house EP detector's expression
    `(open - prior close) / prior close * 100 >= QR.EP_GAP_MIN_PCT`.
  * `walk_entry_day`'s profit-target branch (GG's 1R arm, Decimal math via `LG._D`) -> dropped; no target arm here.
  * the L (Lance) walker, the G arms and the float helpers -> not ported (not his rules).
ADDED:
  * `ladder_entry` — the Chat With Traders timing ladder (SECONDARY, HIS CALL #25). NEW code, NOT a port: parity
    does not cover it; Y1 proves it. It dispatches onto the ported `find_entry` for its 1 / 5 / 30-minute legs.
  * `hold_k(..., ma_gate_s0=False)` — the CWT twin "MA trail only once the MA is above the initial stop". The
    default (False) is the verbatim hr_sim path.

Every number is his (qulla_rules, read at CALL time) or a house constant read BY NAME.
"""
from __future__ import annotations

import math
from datetime import date, datetime, time as dtime, timedelta
from fractions import Fraction
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import numpy as np

from catalysts.medical import reaction as RX
from chart_maps import qulla_rules as QR
from chart_maps.gajjala import constants as GC
from daytrading import data as DT
from scripts import si_cradle_squeeze_study as CR
from scripts import strategy_lab_2026_10_29 as LAB

ET = ZoneInfo("America/New_York")
MS_PER_S = int(timedelta(seconds=1) / timedelta(milliseconds=1))
MS_PER_MIN = int(timedelta(minutes=1) / timedelta(milliseconds=1))
COSTS = ("house", "lab", "zero")
PRIMARY_COST = COSTS[0]
REASONS = ("stop_fill_minute", "stop_gap", "stop", "close", "gap_through_stop", "breakeven_stop", "partial",
           "ma_exit_open", "ma_exit_close", "gone", "end_mark")
STOP_REASONS = ("stop_fill_minute", "stop_gap", "stop", "gap_through_stop", "breakeven_stop")

# His opening-range candles: "the first 1-minute, 5-minute or 60-minute candle" — his "60-minute" candle is the
# 9:30-10:00 range (report :114), i.e. 30 one-minute bars. STATED; HIS CALL #25 (the entry choice).
ORH_MINUTES = (1, 5, 30)


# ── time + arrays ───────────────────────────────────────────────────────────────────────────────────────────────
def _num(x) -> Optional[float]:
    if isinstance(x, bool) or x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _day(day) -> date:
    return day if isinstance(day, date) else date.fromisoformat(str(day)[:10])


def et_epoch(day, t) -> int:
    return int(datetime.combine(_day(day), t, tzinfo=ET).timestamp())


def bounds_ms(day) -> dict:
    d = _day(day)
    return {"pre": et_epoch(d, DT.ET_PREMARKET_OPEN) * MS_PER_S,
            "open": et_epoch(d, DT.ET_RTH_OPEN) * MS_PER_S,
            "close": et_epoch(d, RX.rth_close_time(d)) * MS_PER_S}


def minute_arrays(frame) -> Optional[dict]:
    """A 1-minute frame (open/high/low/close/volume; index naive UTC or tz-aware) -> {t (int64 ms, ascending), o, h,
    l, c, v}; a row with a missing price is dropped; missing volume -> 0. None for no rows."""
    if frame is None or getattr(frame, "empty", True):
        return None
    import pandas as pd
    idx = pd.DatetimeIndex(frame.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    t = (idx.tz_convert("UTC").asi8 // 1_000_000).astype(np.int64)
    cols = [pd.to_numeric(frame[k], errors="coerce").to_numpy(dtype=float) for k in ("open", "high", "low", "close")]
    vol = pd.to_numeric(frame["volume"], errors="coerce").to_numpy(dtype=float) if "volume" in frame else \
        np.zeros(len(t))
    keep = np.all([np.isfinite(c) for c in cols], axis=0)
    order = np.argsort(t[keep], kind="stable")
    out = {"t": t[keep][order]}
    for name, c in zip(("o", "h", "l", "c"), cols):
        out[name] = c[keep][order]
    out["v"] = np.nan_to_num(vol[keep][order], nan=0.0)
    return out if len(out["t"]) else None


def rth_of(a, bounds) -> Optional[dict]:
    if a is None or not len(a["t"]):
        return None
    m = (a["t"] >= bounds["open"]) & (a["t"] < bounds["close"])
    if not m.any():
        return None
    return {"t": a["t"][m], "o": a["o"][m], "h": a["h"][m], "l": a["l"][m]}


# ── entries ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _no(why, **kw) -> dict:
    return {"ok": False, "why": why, **kw}


def find_entry(a, day, *, orh_min: int, pc) -> dict:
    """PORT of hr_sim.find_entry: the first bar at/after OPEN + orh_min whose high reaches the opening-range high;
    E = max(ORH, that bar's open); S0 = the low of the RTH bars before it. `LG.plan_of` -> a plain E > S0 > 0."""
    pc = _num(pc)
    if pc is None or pc <= 0:
        return _no("no_prior_session")
    if a is None or not len(a["t"]):
        return _no("no_minutes")
    b = bounds_ms(day)
    t = a["t"]
    rth = (t >= b["open"]) & (t < b["close"])
    first = np.nonzero(t == b["open"])[0]
    if not len(first) or not rth[first[0]]:
        return _no("no_opening_range")
    k0 = int(first[0])
    or_end = b["open"] + int(orh_min) * MS_PER_MIN
    rng = rth & (t < or_end)
    orh = float(a["h"][rng].max())
    or_open = float(a["o"][k0])
    cand = np.nonzero(rth & (t >= or_end) & (a["h"] >= orh))[0]
    if not len(cand):
        return _no("no_break", or_open=or_open, orh=orh)
    j = int(cand[0])
    E = max(orh, float(a["o"][j]))
    before = rth & (t < t[j])
    S0 = float(a["l"][before].min())
    if not (E > S0 > 0):
        return _no("no_risk", or_open=or_open, orh=orh, j=j, E=E, S0=S0)
    vol_before = float(a["v"][(t >= b["pre"]) & (t < t[j])].sum())
    return {"ok": True, "why": None, "j": j, "t_ms": int(t[j]), "E": E, "S0": S0, "or_open": or_open, "orh": orh,
            "gap_pct": (or_open / pc - 1) * 100, "vol_before": vol_before, "risk_pct": (E - S0) / E * 100}


def ladder_entry(a, day, *, pivot, pc) -> dict:
    """NEW (not a port) — the CWT ladder (SECONDARY, HIS CALL #25) on the entry day's 1-minute bars:
      gap over the pivot (first RTH open >= pivot)         -> ORH1: the 1-minute high from 9:31;
      else the first 1-minute bar whose high >= pivot:
        it starts before OPEN + ORH_MINUTES[1] (9:35)      -> the 5-minute high from 9:35;
        it starts before OPEN + ORH_MINUTES[2] (10:00)     -> the 9:30-9:59 high from 10:00;
        later                                              -> that bar, E = max(pivot, its open).
    S0 = the low of the RTH bars before the entry bar (as find_entry)."""
    pc, pv = _num(pc), _num(pivot)
    if pc is None or pc <= 0:
        return _no("no_prior_session")
    if pv is None or pv <= 0:
        return _no("no_pivot")
    if a is None or not len(a["t"]):
        return _no("no_minutes")
    b = bounds_ms(day)
    t = a["t"]
    rth = (t >= b["open"]) & (t < b["close"])
    first = np.nonzero(t == b["open"])[0]
    if not len(first) or not rth[first[0]]:
        return _no("no_opening_range")
    k0 = int(first[0])
    m1, m5, m30 = ORH_MINUTES
    if float(a["o"][k0]) >= pv:
        return dict(find_entry(a, day, orh_min=m1, pc=pc), leg="gap_orh1")
    cross = np.nonzero(rth & (a["h"] >= pv))[0]
    if not len(cross):
        return _no("no_break", pivot=pv)
    jc = int(cross[0])
    tc = int(t[jc])
    if tc < b["open"] + m5 * MS_PER_MIN:
        return dict(find_entry(a, day, orh_min=m5, pc=pc), leg="orh5")
    if tc < b["open"] + m30 * MS_PER_MIN:
        return dict(find_entry(a, day, orh_min=m30, pc=pc), leg="orh30")
    E = max(pv, float(a["o"][jc]))
    before = rth & (t < t[jc])
    S0 = float(a["l"][before].min())
    if not (E > S0 > 0):
        return _no("no_risk", j=jc, E=E, S0=S0, leg="pivot")
    vol_before = float(a["v"][(t >= b["pre"]) & (t < t[jc])].sum())
    return {"ok": True, "why": None, "j": jc, "t_ms": tc, "E": E, "S0": S0, "or_open": float(a["o"][k0]),
            "orh": None, "gap_pct": (float(a["o"][k0]) / pc - 1) * 100, "vol_before": vol_before,
            "risk_pct": (E - S0) / E * 100, "leg": "pivot"}


def ep_ok(ent, *, pc, adv, vol_rule=True) -> tuple:
    """PORT of hr_sim.ep_ok without the GG floors / type test: the gap on the RTH open (the house EP detector's
    expression, plain >=) and K's big volume — shares 04:00 -> the break bar >= the average day."""
    pcn = _num(pc)
    if pcn is None or pcn <= 0 or not ((ent["or_open"] - pcn) / pcn * 100.0 >= QR.EP_GAP_MIN_PCT):
        return False, "no_gap"
    if vol_rule:
        if adv is None:
            return False, "adv_unknown"
        if ent["vol_before"] < adv:
            return False, "no_big_volume"
    return True, None


def adr_ok(ent, adr, mult):
    """PORT: the stop distance (E - S0) / E in % must be <= mult x ADR%; mult None -> no cap; ADR unknown -> None."""
    if mult is None:
        return True
    if adr is None:
        return None
    return bool(ent["risk_pct"] <= mult * adr)


def extended_ok(E, prev_close, adr, mult=None):
    """His "skip if up more than 1 x ADR on the day": E <= prev close x (1 + mult x ADR%). ADR unknown -> None."""
    m = QR.EXTENDED_ADR_MULT if mult is None else float(mult)
    pcn, an = _num(prev_close), _num(adr)
    if pcn is None or an is None:
        return None
    return bool(E <= pcn * (1 + m * an / 100))


# ── the walkers ─────────────────────────────────────────────────────────────────────────────────────────────────
def stop_bar(o, l, S):
    """PORT: open <= S -> the open (a reopen through the stop); else low <= S -> S; else None."""
    if o <= S:
        return float(o)
    if l <= S:
        return float(S)
    return None


def walk_entry_day(a, j, E, S, close_ms) -> dict:
    """PORT (no target): the fill minute's low <= S -> S; later RTH bars by stop_bar. -> {px, k, reason, low_min};
    reason None = not out."""
    t = a["t"]
    last = int(np.searchsorted(t, close_ms, side="left"))
    if a["l"][j] <= S:
        return {"px": float(S), "k": j, "reason": "stop_fill_minute", "low_min": float(a["l"][j])}
    hit = np.nonzero(a["l"][j + 1:last] <= S)[0]
    if len(hit):
        k = j + 1 + int(hit[0])
        px = stop_bar(a["o"][k], a["l"][k], S)
        return {"px": px, "k": k, "reason": "stop_gap" if a["o"][k] <= S else "stop",
                "low_min": float(min(a["l"][j:k].min(), px))}
    seg = a["l"][j:last]
    return {"px": None, "k": None, "reason": None, "low_min": float(seg.min()) if len(seg) else float(a["l"][j])}


def walk_stop_day(r, S):
    """PORT: one later session's RTH bars r = {o, l} -> {px, k, reason} or None (not out); r None -> None."""
    if r is None:
        return None
    hit = np.nonzero(r["l"] <= S)[0]
    if not len(hit):
        return None
    k = int(hit[0])
    px = stop_bar(r["o"][k], r["l"][k], S)
    if r["o"][k] <= S:
        reason = "gap_through_stop" if k == 0 else "stop_gap"
    else:
        reason = "stop"
    return {"px": px, "k": k, "reason": reason}


def _pos(D) -> dict:
    p = D.get("_pos")
    if p is None or len(p) != len(D["i"]):
        p = {int(x): k for k, x in enumerate(D["i"])}
        D["_pos"] = p
    return p


def _num_at(arr, k):
    return _num(arr[k])


def _trade(E, S0, i0, low_min) -> dict:
    return {"E": float(E), "S0": float(S0), "i0": int(i0), "legs": [], "censored": False, "gone": False,
            "no_print_days": 0, "d_fallback_days": 0, "d_open_missing": 0, "trail_low_basis_diff": 0,
            "partial_under_entry": False, "low_min": float(low_min)}


def _leg(tr, f, px, i, reason) -> None:
    tr["legs"].append({"f": float(f), "px": float(px), "i": int(i), "reason": reason})


def _last_listed(D, upto):
    return int(np.searchsorted(D["i"], upto, side="right")) - 1


def _gone_or_none(D, t, gone_px):
    gi = D.get("gone_i")
    if gi is None or t < gi:
        return None
    k = _last_listed(D, t)
    return (float(D["c"][k]) if gone_px != "zero" else 0.0), int(D["i"][k])


def _open_of(D, k, r, tr):
    o = _num_at(D["o"], k)
    if o is None:
        tr["d_open_missing"] += 1
        if r is not None:
            return float(r["o"][0])
    return o


def _session_stop(D, k, t, r, S, tr):
    """PORT: the session's stop on its RTH minute bars; the daily low only without them (d_fallback)."""
    if r is not None:
        w = walk_stop_day(r, S)
        lows = r["l"] if w is None else r["l"][:w["k"]]
        if len(lows):
            tr["low_min"] = min(tr["low_min"], float(lows.min()))
        if w is not None:
            tr["low_min"] = min(tr["low_min"], w["px"])
        return w
    tr["d_fallback_days"] += 1
    lo = _num_at(D["l"], k)
    if lo is None:
        return None
    tr["low_min"] = min(tr["low_min"], lo)
    if lo <= S:
        return {"px": float(S), "k": None, "reason": "stop"}
    return None


def sma_last(closes, n):
    c = [] if closes is None else [float(x) for x in closes]
    if len(c) < n:
        return None
    return math.fsum(c[len(c) - n:]) / n


def _ma_below(D, k, n, kind, gate_s0=None):
    if kind != "sma":
        raise ValueError(kind)
    m = sma_last(D["c"][:k + 1], n)
    if m is None:
        return False
    if gate_s0 is not None and not m > gate_s0:
        return False
    return bool(float(D["c"][k]) < m)


def same_day(D, i0, E, S0, day0) -> dict:
    tr = _trade(E, S0, i0, day0["low_min"])
    if day0["reason"] is not None:
        _leg(tr, 1, day0["px"], i0, day0["reason"])
        return tr
    _leg(tr, 1, D["c"][_pos(D)[int(i0)]], i0, "close")
    return tr


def hold_k(D, i0, E, S0, day0, *, rth, days, frac, ma, ma_kind="sma", ma_fill="next_open", gone_px="last_close",
           end_i, ma_gate_s0=False) -> dict:
    """PORT of hr_sim.hold_k: sell `frac` at the close of the first listed session >= i0 + days, stop to breakeven,
    the rest out on the first close under the `ma`-row average (sold at the next listed open, or at that close). Per
    later session: gone -> no print -> the open (<= S = the overnight gap, judged BEFORE a pending exit) -> the
    session's stop -> the close. `ma_gate_s0` (ADDED, CWT twin): the average exit counts only once the average is
    above the initial stop S0."""
    tr = _trade(E, S0, i0, day0["low_min"])
    if day0["reason"] is not None:
        _leg(tr, 1, day0["px"], i0, day0["reason"])
        return tr
    gate = float(S0) if ma_gate_s0 else None
    p = Fraction(str(frac))
    f, S, sold, pending = Fraction(1), float(S0), False, False
    pos = _pos(D)
    k0 = pos[int(i0)]
    if _ma_below(D, k0, ma, ma_kind, gate):
        if ma_fill == "close":
            _leg(tr, f, D["c"][k0], i0, "ma_exit_close")
            return tr
        pending = True
    for t in range(int(i0) + 1, int(end_i) + 1):
        g = _gone_or_none(D, t, gone_px)
        if g is not None:
            _leg(tr, f, g[0], g[1], "gone")
            tr["gone"] = True
            return tr
        k = pos.get(t)
        if k is None:
            tr["no_print_days"] += 1
            continue
        r = rth(t)
        o = _open_of(D, k, r, tr)
        if o is not None and o <= S:
            tr["low_min"] = min(tr["low_min"], o)
            _leg(tr, f, o, t, "gap_through_stop")
            return tr
        if pending and o is not None:
            _leg(tr, f, o, t, "ma_exit_open")
            return tr
        w = _session_stop(D, k, t, r, S, tr)
        if w is not None:
            reason = "breakeven_stop" if (w["reason"] == "stop" and sold and S == float(E)) else w["reason"]
            _leg(tr, f, w["px"], t, reason)
            return tr
        c = float(D["c"][k])
        if not sold and t >= int(i0) + int(days):
            _leg(tr, p, c, t, "partial")
            f -= p
            S = max(S, float(E))
            sold = True
            tr["partial_under_entry"] = bool(c < float(E))
        if _ma_below(D, k, ma, ma_kind, gate):
            if ma_fill == "close":
                _leg(tr, f, c, t, "ma_exit_close")
                return tr
            pending = True
    k = _last_listed(D, end_i)
    _leg(tr, f, D["c"][k], int(D["i"][k]), "end_mark")
    tr["censored"] = True
    return tr


# ── costs + settlement ──────────────────────────────────────────────────────────────────────────────────────────
def cost_side(model, px_adj, factor) -> float:
    """PORT: house = GC.DIVERGENCE_COST_BPS + GC.DIVERGENCE_SLIP_USD / the printed price, per side; lab = the
    Strategy Lab tier-2 cost; zero."""
    if model == "zero":
        return 0.0
    if model == "lab":
        return float(LAB.cost_side(CR.COST_RANK))
    if model != "house":
        raise ValueError(model)
    raw = float(px_adj) * float(factor)
    return GC.DIVERGENCE_COST_BPS + GC.DIVERGENCE_SLIP_USD / raw


def _net(tr, model, factor_of) -> float:
    E = tr["E"]
    cE = cost_side(model, E, factor_of(tr["i0"]))
    got = math.fsum(leg["f"] * leg["px"] * (1 - cost_side(model, leg["px"], factor_of(leg["i"])))
                    for leg in tr["legs"] if leg["px"] > 0)
    return (got - E * (1 + cE)) / E * 100


def settle(trade, *, factor_of: Callable) -> dict:
    """PORT of hr_sim.settle: net % per cost model, R = net / risk %, thin R under GC.LEDGER_MIN_R_PCT."""
    tr = dict(trade)
    E, S0, i0 = tr["E"], tr["S0"], tr["i0"]
    risk = (E - S0) / E * 100
    net = {m: _net(tr, m, factor_of) for m in COSTS}
    gross = net["zero"]
    legs = tr["legs"]
    hold = max(leg["i"] for leg in legs) - i0
    hold_wtd = math.fsum(leg["f"] * (leg["i"] - i0) for leg in legs)
    reasons = [leg["reason"] for leg in legs]
    tr.update({"net": net, "gross": gross, "risk_pct": risk, "thin_r": bool(risk < GC.LEDGER_MIN_R_PCT),
               "r": {m: (net[m] / risk if risk > 0 else None) for m in COSTS}, "hold": int(hold),
               "hold_wtd": hold_wtd, "net_per_session": {m: net[m] / (hold_wtd + 1) for m in COSTS},
               "stop_out": any(x in STOP_REASONS for x in reasons), "gap_through": "gap_through_stop" in reasons,
               "intraday_gap": "stop_gap" in reasons,
               "later_stop_gap": any(leg["reason"] == "stop_gap" and leg["i"] > i0 for leg in legs),
               "mae_pct": (tr["low_min"] / E - 1) * 100, "exit": reasons[-1]})
    return tr


# ── the primary hold and its twins (spec §3.10 Exit) ────────────────────────────────────────────────────────────
def primary_hold() -> dict:
    """hr_sim PRIMARY, read from his numbers at CALL time: sell 1/2 (PARTIAL_FRACS[1]) at the close of day 3
    (PARTIAL_DAYS[0]), the rest on the first close under the 10-day SMA (TRAIL_SMAS[0]), filled at the next open."""
    return {"days": QR.PARTIAL_DAYS[0], "frac": QR.PARTIAL_FRACS[1], "ma": QR.TRAIL_SMAS[0], "ma_kind": "sma",
            "ma_fill": "next_open", "gone_px": "last_close", "ma_gate_s0": False}


def hold_twins() -> dict:
    """The exit twins (no word): 1/3; day 5; SMA20; fill at the close; MA trail only once MA > S0 (CWT); gone = 0."""
    p = primary_hold()
    return {"frac_1_3": dict(p, frac=QR.PARTIAL_FRACS[0]), "day_5": dict(p, days=QR.PARTIAL_DAYS[1]),
            "sma20": dict(p, ma=QR.TRAIL_SMAS[1]), "fill_close": dict(p, ma_fill="close"),
            "ma_over_stop": dict(p, ma_gate_s0=True), "gone_zero": dict(p, gone_px="zero")}


def run_trade(a_min, day, j, E, S0, D, i0, *, end_i, factor_of, spec, rth=None) -> dict:
    """One fill -> the settled trade under one hold spec. Later sessions read the daily bars (no minute bars after the
    entry day) unless `rth` is given."""
    close_ms = bounds_ms(day)["close"]
    day0 = walk_entry_day(a_min, j, E, S0, close_ms) if a_min is not None else \
        {"px": None, "k": None, "reason": None, "low_min": float(S0)}
    tr = hold_k(D, i0, E, S0, day0, rth=rth or (lambda _t: None), days=spec["days"], frac=spec["frac"],
                ma=spec["ma"], ma_kind=spec["ma_kind"], ma_fill=spec["ma_fill"], gone_px=spec["gone_px"],
                end_i=end_i, ma_gate_s0=spec.get("ma_gate_s0", False))
    return settle(tr, factor_of=factor_of)
