"""A+ / 🧠 minimum-volume floor + 3-base caution — the PURE feature + outcome library (study volbase, 2026-12-08, WP-F).

The ask (Ajay 2026-12-08 ~17:30 ET, verbatim, in the design §0): "I wanna create a new rule for A+ unless there is a
minimum volume with in an hour so I do not want to treat it as a an A+ or potential. Also if a stock had already formed
3 bases warn me.. That is a Gajjalas caution too. Can you please check on the 3 base rule please and also derive a rate
of volume from past winners to apply to potential and A+".

PURE: no clock, network, Mongo or file I/O. Every engine is the house one (ledger.grade / session_bounds / r_past,
runseat.from_trigger, run_bases.count / claim_fields, bars.build_frames, gajjala_study.walk_exit / placebo_candidates /
matched_stop, divergence.net_pct). Every number is a constant imported by name; the only typed ones are the design's
own (WINDOWS_MIN, the D0-D3 switch table built from existing constants). CLOSED bars only: every window reads 1-minute
bars whose START is in [lo, hi) with hi <= the ring's last closed 5-minute label T.

Research only — nothing here gates, pushes or trades. UNMEASURED until the study's results stage runs.
"""
from __future__ import annotations

import math
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

import numpy as np
import pandas as pd

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import divergence as DV
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala import run_bases as RB
from chart_maps.gajjala import time_windows as TW
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runseat as RS_
from daytrading.data import ET_AFTERHOURS_CLOSE, ET_PREMARKET_OPEN, ET_RTH_OPEN
from scripts import gajjala_study as S

UTC = timezone.utc
RVOL_SESSIONS = GC.DIVERGING_BAR_VOL_LOOKBACK            # his "last 20" pick, reused for sessions (HIS CALL 15)
WINDOWS_MIN = (60, 30)                                   # design A15: his "within an hour" and its half (typed)
CLOCK_STRATA = ("first_hour", "h15", "rest")             # design §3.1 [C4] — bounds read from time_windows
WIN_PCT = WC.RUNNERS_SEAT_APLUS_PCT                      # the owner's one typed number (+15% from the trigger)
RB_SWITCHES = ("RUN_BASE_MIN_BARS", "RUN_BASE_RESTART")
RB_DEFS = {                                              # design §3.3: the engine's own switches, existing constants only
    "D0": {"RUN_BASE_MIN_BARS": GC.K4_HF_BASE_MIN, "RUN_BASE_RESTART": True},     # SHIPPED (his 11-15 answers)
    "D1": {"RUN_BASE_MIN_BARS": GC.K4_BF_PULL_MIN, "RUN_BASE_RESTART": True},     # "a flag counts"
    "D2": {"RUN_BASE_MIN_BARS": GC.K4_HF_BASE_MIN, "RUN_BASE_RESTART": False},    # the count runs the whole window
    "D3": {"RUN_BASE_MIN_BARS": GC.K4_BF_PULL_MIN, "RUN_BASE_RESTART": False},    # min 1, no restart
}
FILL_PX_DP = 4                                           # audit 2026-12-09 defect 3: Alpaca's sub-$1 price grid
_HOUR = timedelta(hours=1)                               # a unit, not a threshold: "the hour starting at" W2_HOURS[0]


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ratio(a, b) -> Optional[float]:
    a, b = _fin(a), _fin(b)
    if a is None or b is None or b == 0:
        return None
    return _fin(a / b)


def _ts(x) -> pd.Timestamp:
    """Any clock → a naive-UTC Timestamp (S.utc_naive)."""
    return S.utc_naive(x)


def _et_naive(session, t) -> pd.Timestamp:
    """(session date, ET clock time) → naive UTC."""
    return S.utc_naive(S.at_et(session, t))


def _minute_of_day(t_et: str) -> int:
    return TW._hm(str(t_et)[11:16])


def _bucket(F) -> pd.Timedelta:
    return pd.Timedelta(B.RULE_OF[getattr(F, "frame", "5m")])


def _win(minutes: int) -> pd.Timedelta:
    return pd.Timedelta(minutes=int(minutes))


# ── the clock of a row (§3.2) ────────────────────────────────────────────────────────────────────────────────────
def ring_frames(sym, session, at_utc, raw_prev_u, raw_today_u, variant):
    """bars.build_frames at the ring clock (closed bars only: label + BAR_SETTLE_SEC <= at)."""
    return B.build_frames(sym, session, at_utc, raw_prev_u, raw_today_u, variant=variant)


def clock_stratum(t_et) -> str:
    """first_hour = TW.W1_BUCKET's clock (start <= clock < end) · h15 = the hour starting at TW.W2_HOURS[0] · rest =
    any other clock. `t_et` = "YYYY-MM-DD HH:MM" (a frame stamp) or "HH:MM"."""
    s = str(t_et)
    m = TW._hm(s[11:16] if len(s) >= 16 else s[:5])
    lo, hi = TW._clock(TW.W1_BUCKET)
    if lo <= m < hi:
        return CLOCK_STRATA[0]
    h0 = TW._hm(TW.W2_HOURS[0])
    if h0 <= m < h0 + int(_HOUR.total_seconds() // 60):
        return CLOCK_STRATA[1]
    return CLOCK_STRATA[2]


def clock_at(F, j: int, kind: str, session, entry_bar_t=None) -> dict:
    """The clock dict at bar j of a counting frame F (the ring's last closed bar, or a matched bar's label)."""
    T = pd.Timestamp(F.df.index[j])
    T_et = F.t[j]
    T0 = T - _bucket(F) if kind == L.KINDS[1] else T
    open_ = _et_naive(session, ET_RTH_OPEN)
    return {"j": int(j), "T": T, "T_et": T_et, "T0": T0, "clock_hour": int(T_et[11:13]),
            "stratum": clock_stratum(T_et), "crosses_open": bool(T0 - _win(WINDOWS_MIN[0]) < open_),
            "entry_bar_ok": (None if not entry_bar_t else bool(T_et == entry_bar_t))}


def ring_clock(fr, kind: str, entry_bar_t=None) -> Optional[dict]:
    """{j, T, T_et, T0, clock_hour, stratum, crosses_open, entry_bar_ok} — T = the counting frame's last CLOSED
    label (naive UTC), T0 = T − one bucket for an A+ (the START of the entry bar: "before the trigger"), T for a 🧠."""
    F = RB.frame_of(fr)
    if F is None or not len(F.t):
        return None
    return clock_at(F, len(F.t) - 1, kind, fr.session, entry_bar_t)


# ── windows (§3.3) ───────────────────────────────────────────────────────────────────────────────────────────────
class _Cum:
    """Cumulative volume / $-volume over a minute frame (minute STARTs, naive UTC) for O(log n) window sums."""

    def __init__(self, mins):
        if mins is None or len(mins) == 0:
            self.t = np.array([], dtype="int64")
            self.v = self.dv = np.array([0.0])
            return
        idx = pd.DatetimeIndex(mins.index)
        vol = pd.to_numeric(mins["volume"], errors="coerce").fillna(0.0).to_numpy(float) \
            if "volume" in mins.columns else np.zeros(len(mins))
        px = pd.to_numeric(mins["close"], errors="coerce").to_numpy(float)
        if "vwap_bar" in mins.columns:
            vw = pd.to_numeric(mins["vwap_bar"], errors="coerce").to_numpy(float)
            px = np.where(np.isfinite(vw), vw, px)
        dv = np.where(np.isfinite(px), px, 0.0) * vol
        order = np.argsort(idx.asi8, kind="stable")
        self.t = idx.asi8[order]
        self.v = np.concatenate([[0.0], np.cumsum(vol[order])])
        self.dv = np.concatenate([[0.0], np.cumsum(dv[order])])

    def sum(self, lo, hi) -> dict:
        a = int(np.searchsorted(self.t, pd.Timestamp(lo).value, side="left"))
        b = int(np.searchsorted(self.t, pd.Timestamp(hi).value, side="left"))
        if b < a:
            b = a
        return {"v": float(self.v[b] - self.v[a]), "dv": float(self.dv[b] - self.dv[a]), "n_min": int(b - a)}


def window_sum(mins, lo, hi) -> dict:
    """{v, dv, n_min} over the 1-minute bars whose START is in [lo, hi) (naive UTC). dv = Σ (vwap_bar when finite,
    else close) × volume. A minute starting exactly at `hi` is OUT."""
    return _Cum(mins).sum(lo, hi)


def volume_features(today_u, clock, session, *, flt=None, kind, first_T=None, cum=None) -> dict:
    """The measures of §3.3 that read the ring session's AS-PRINTED minutes (`today_u`). Every value a finite float or
    None. `first_T` = the 🧠 tracker's first-sighting label (naive UTC) when that is an earlier bar than the ring."""
    c = cum if cum is not None else _Cum(today_u)
    T, T0 = clock["T"], clock["T0"]
    w60, w30 = _win(WINDOWS_MIN[0]), _win(WINDOWS_MIN[1])
    pm, open_ = _et_naive(session, ET_PREMARKET_OPEN), _et_naive(session, ET_RTH_OPEN)
    a60, a30, a30p = c.sum(T0 - w60, T0), c.sum(T0 - w30, T0), c.sum(T0 - w60, T0 - w30)
    sess, rth, pmw = c.sum(pm, T0), c.sum(open_, T0), c.sum(pm, min(T0, open_))
    f = _fin(flt)
    f = f if f is not None and f > 0 else None
    m = {"v60": a60["v"], "v30": a30["v"], "v30p": a30p["v"], "dv60": a60["dv"], "dv30": a30["dv"],
         "rot60": _ratio(a60["v"], f) if f else None, "rot_sess": _ratio(sess["v"], f) if f else None,
         "acc": _ratio(a30["v"], a30p["v"]),
         "v_rth": rth["v"] if T0 > open_ else None,
         "rate_rth": (_ratio(rth["v"], (T0 - open_).total_seconds() / 60) if T0 > open_ else None),
         "v_pm": pmw["v"], "dv_pm": pmw["dv"], "v_sess": sess["v"], "dv_sess": sess["dv"]}
    peak = 0.0
    step = pd.Timedelta(B.RULE_OF["5m"])
    L_ = pm + step
    while L_ <= T0:
        peak = max(peak, c.sum(L_ - w60, L_)["v"])
        L_ += step
    m["peak60"] = peak
    m["dry60"] = _ratio(a60["v"], peak)
    if kind == L.KINDS[1]:
        brk = c.sum(T0, T)
        m["v_break"] = brk["v"]
        m["brk_x"] = _ratio(brk["v"], a60["v"] / (w60 / step)) if a60["v"] > 0 else None
    else:
        m["v_break"] = m["brk_x"] = None
    if kind == L.KINDS[0] and first_T is not None and pd.Timestamp(first_T) < T:
        fT = pd.Timestamp(first_T)
        m["fs_v60"] = c.sum(fT - w60, fT)["v"]
    else:
        m["fs_v60"] = None
    m["n_min60"] = float(a60["n_min"])
    return {k: _fin(v) for k, v in m.items()}


def listed_prior(prior_a: list, first_print) -> list:
    """Drop the sessions before the symbol's first print on file (2026-12-09 audit, finding 4): a session before a
    listing is not a zero-volume session, so it never enters the baseline. `first_print` None (no print at all) →
    []. What is left goes to rvol_features unchanged — fewer than RVOL_SESSIONS → None there."""
    if first_print is None:
        return []
    fp = str(first_print)[:10]
    return [(d, df) for d, df in (prior_a or []) if d is not None and str(d)[:10] >= fp]


def rvol_features(today_a, prior_a: list, clock, session) -> dict:
    """rvol60 / rvol30 = the window ÷ the mean of the SAME ET clock window over the prior RVOL_SESSIONS sessions (a
    session with no print counts 0); rvol_day = W(pm, T0) ÷ the mean 04:00–20:00 volume of those sessions. `prior_a` =
    [(date, DataFrame | None)] newest last, sessions BEFORE the ring only. Fewer than RVOL_SESSIONS → every key None."""
    keys = ("rvol60", "rvol30", "rvol_day")
    prior = [(d, df) for d, df in (prior_a or []) if d is not None and str(d)[:10] < str(session)[:10]]
    if len(prior) < RVOL_SESSIONS:
        return {k: None for k in keys}
    prior = prior[-RVOL_SESSIONS:]
    T0 = clock["T0"]
    t0_et = S.et_of(T0)
    c = _Cum(today_a)
    pm = _et_naive(session, ET_PREMARKET_OPEN)
    out = {}
    for key, wmin in (("rvol60", WINDOWS_MIN[0]), ("rvol30", WINDOWS_MIN[1])):
        lo_et = (t0_et - _win(wmin)).timetz().replace(tzinfo=None)
        hi_et = t0_et.timetz().replace(tzinfo=None)
        num = c.sum(T0 - _win(wmin), T0)["v"]
        den = []
        for d, df in prior:
            cd = _Cum(df)
            den.append(cd.sum(_et_naive(d, lo_et), _et_naive(d, hi_et))["v"])
        out[key] = _ratio(num, float(np.mean(den)))
    full = []
    for d, df in prior:
        full.append(_Cum(df).sum(_et_naive(d, ET_PREMARKET_OPEN), _et_naive(d, ET_AFTERHOURS_CLOSE))["v"])
    out["rvol_day"] = _ratio(c.sum(pm, T0)["v"], float(np.mean(full)))
    return {k: _fin(out.get(k)) for k in keys}


# ── base counts (§3.3) ───────────────────────────────────────────────────────────────────────────────────────────
@contextmanager
def rb_definition(key: str):
    """Set GC.RUN_BASE_MIN_BARS / RUN_BASE_RESTART to RB_DEFS[key] for the block and restore them in `finally`. The
    engine reads GC.NAME at call time. Process-global → main thread only (RuntimeError elsewhere, nothing touched)."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("rb_definition mutates process-global GC.* — main thread only")
    spec = RB_DEFS[key]
    saved = {k: getattr(GC, k) for k in RB_SWITCHES}
    try:
        for k in RB_SWITCHES:
            setattr(GC, k, spec[k])
        yield spec
    finally:
        for k, v in saved.items():
            setattr(GC, k, v)


def _base_of(fr, F, clock) -> dict:
    st = RB.claim_fields(fr, clock["T_et"])
    blk = RB.count(F, last=clock["j"]) or {}
    n, forming = st.get("run_base_n"), st.get("run_base_forming")
    runs = blk.get("runs") or []
    cur = runs[-1] if runs else None
    last_b = (cur or {}).get("bases") or []
    day = sum(int(r.get("n") or 0) for r in runs) + (1 if blk.get("forming") else 0)
    return {"n": n, "forming": forming,
            "card": (n + (1 if forming else 0)) if isinstance(n, int) and isinstance(forming, bool) else None,
            "day": day if blk else None,
            "quiet": (bool(last_b[-1].get("quiet")) if last_b else None)}


def base_features(fr, clock) -> dict:
    """{D: {n, forming, card, day, quiet}} — card = the 📶 chip's ordinal (forming → n + 1, else n); day = every base
    counted that session (Σ broke over every run + 1 when forming)."""
    F = RB.frame_of(fr)
    out = {}
    for key in RB_DEFS:
        with rb_definition(key):
            out[key] = _base_of(fr, F, clock) if F is not None else {"n": None, "forming": None, "card": None,
                                                                       "day": None, "quiet": None}
    return out


def struct_features(fr, setup, variant, flt) -> dict:
    """The optional structure block (design §3.3) — NOT BUILT in this run (its absence is stated in the doc)."""
    return {"built": False}


# ── outcomes (§3.4) ──────────────────────────────────────────────────────────────────────────────────────────────
def net_R(exit_px, fill_px, stop) -> Optional[float]:
    """DV.net_pct(exit, fill) / 100 × fill / (fill − stop) — the house cost line, fill-based R."""
    x, e, s = _fin(exit_px), _fin(fill_px), _fin(stop)
    if x is None or e is None or s is None or e <= 0 or x <= 0 or e - s <= 0:
        return None
    return _fin(DV.net_pct(x, e) / 100 * e / (e - s))


def _gross_R(exit_px, fill_px, stop) -> Optional[float]:
    x, e, s = _fin(exit_px), _fin(fill_px), _fin(stop)
    if x is None or e is None or s is None or e - s <= 0:
        return None
    return _fin((x - e) / (e - s))


def _frame_of_bars(bars_u) -> pd.DataFrame:
    if not bars_u:
        return pd.DataFrame(columns=["open", "high", "low", "close"], index=pd.DatetimeIndex([]))
    idx = pd.DatetimeIndex([S.utc_naive(b[0]) for b in bars_u])
    return pd.DataFrame({"open": [b[1] for b in bars_u], "high": [b[2] for b in bars_u],
                         "low": [b[3] for b in bars_u], "close": [b[4] for b in bars_u]}, index=idx)


def same_fill_px(a, b) -> bool:
    """Regrade parity on the fill price at FILL_PX_DP decimals (a difference past the 4th decimal is not a mismatch);
    None equals only None."""
    if a is None or b is None:
        return a is None and b is None
    x, y = _fin(a), _fin(b)
    if x is None or y is None:
        return False
    return round(x, FILL_PX_DP) == round(y, FILL_PX_DP)


def outcomes(alert, bars_u, today_u=None, stored_same=None, stored_win30=None) -> dict:
    """The Track record's grade (unchanged), the +15% read, X1 / gap twin / X3 in gross and net R. `bars_u` =
    ledger.bars_from_frame rows over the ring's session + its play day (as printed)."""
    at = alert.get("at_utc")
    bounds = L.session_bounds(alert["date"], at) if isinstance(at, datetime) else None
    g = L.grade(alert, bars_u, bounds, GC.LEDGER_HORIZONS[0])
    out = {"g": g, "regrade_equal": None, "win30_equal": None, "entry": g.get("entry"),
           "filled": g.get("entry") == "filled",
           "outcome": g.get("outcome"), "fill_px": g.get("fill_px"), "fill_t": g.get("fill_t"),
           "exit_t": g.get("exit_t"), "risk_f": None, "R_gross": None, "R_net": None, "stop_out": None,
           "R_gap_gross": None, "R_gap_net": None, "x3_R_gross": None, "x3_R_net": None, "x3_mfe_R": None,
           "x3_stop": None, "win15": None, "run_pct": None, "mfe_pct": None, "close_pct": None, "giveback": None,
           "mfe_R": None}
    if isinstance(stored_same, dict) and stored_same:
        out["regrade_equal"] = (all(g.get(k) == stored_same.get(k) for k in ("entry", "outcome", "exit_t"))
                                and same_fill_px(g.get("fill_px"), stored_same.get("fill_px")))
    if isinstance(at, datetime) and alert.get("trigger") is not None:
        w = RS_.from_trigger(bars_u, RS_.play_day(alert["date"], at), at, alert["trigger"])
        if w.get("measured"):
            out["win15"] = bool(w.get("passed"))
            out["run_pct"] = _fin(w.get("run_pct"))
    if isinstance(stored_win30, dict) and stored_win30.get("passed") is not None:
        out["win30_equal"] = (out["win15"] == bool(stored_win30.get("passed"))
                              and _fin(stored_win30.get("run_pct")) == out["run_pct"])
    if not out["filled"]:
        return out
    fill, stop = _fin(g.get("fill_px")), _fin(alert.get("stop"))
    if fill is None or stop is None or fill - stop <= 0:
        return out
    risk_f = fill - stop
    out["risk_f"] = risk_f
    elig = [b for b in bars_u if bounds["fill_from"] <= b[0] < bounds["same_end"]]
    oc = g.get("outcome")
    if oc == "win":
        x = _fin(g.get("target_px"))
    elif oc == "loss":
        x = stop
    else:
        x = _fin(elig[-1][4]) if elig else None
    out["R_gross"], out["R_net"] = _gross_R(x, fill, stop), net_R(x, fill, stop)
    out["stop_out"] = oc == "loss"
    xg = x
    if oc == "loss" and g.get("exit_t"):
        et = L._parse_at(g["exit_t"])
        o = next((b[1] for b in bars_u if b[0] == et), None)
        xg = min(stop, o) if o is not None else stop
    out["R_gap_gross"], out["R_gap_net"] = _gross_R(xg, fill, stop), net_R(xg, fill, stop)
    fdf = _frame_of_bars(bars_u)
    ft = S.utc_naive(L._parse_at(g["fill_t"]))
    after = fdf[fdf.index > ft]
    w3 = S.walk_exit(after, fill, stop, GC.STUDY_EXIT_RULES[0], session_end=S.utc_naive(bounds["same_end"]))
    out["x3_R_gross"] = _fin(w3["r"])
    out["x3_R_net"] = net_R(w3["exit_px"], fill, stop)
    out["x3_mfe_R"] = _fin(w3["mfe_r"])
    out["x3_stop"] = w3["reason"] == "stop"
    best, close = _fin(g.get("best_pct")), _fin(g.get("close_pct"))
    out["mfe_pct"], out["close_pct"] = best, close
    out["giveback"] = _fin((best - close) / best) if best is not None and close is not None and best > 0 else None
    out["mfe_R"] = _fin(best / 100 * fill / risk_f) if best is not None else None
    return out


# ── the matched bars, the defer line, base breaks (§3.5) ─────────────────────────────────────────────────────────
def matched_bars(unit, F_full, today_u, ring_labels, *, kind=None, session=None, clock_T=None) -> list:
    """Every S.placebo_candidates bar of the SAME symbol-day whose entry bar is in the unit's ET clock hour (none →
    within ± S.STUDY_PLACEBO_FALLBACK_MIN minutes of the unit's clock) and more than one bar away from every ring
    label of that symbol-day, capped at S.PLACEBO_PER_EVENT (nearest first). Stop = S.matched_stop(trigger,
    S.event_risk_pct(unit)). Each {bar_t, entry_bar_t, trigger, stop, label, alert}."""
    kind = kind or unit.get("kind")
    session = session or unit["date"]
    T = pd.Timestamp(clock_T if clock_T is not None else unit["T"])
    step = _bucket(F_full)
    q = _et_naive(session, ET_PREMARKET_OPEN)
    cands = S.placebo_candidates(unit["symbol"], session, F_full, today_u, q)
    rings = [pd.Timestamp(x) for x in ring_labels or []]
    pos = {t: i for i, t in enumerate(F_full.t)}

    def far(c) -> bool:
        lab = pd.Timestamp(c["entry_label"])
        return all(abs(lab - r) > step for r in rings)

    cands = [c for c in cands if far(c)]
    hour = S.et_of(T).hour
    pick = [c for c in cands if S.parse_bar_t(c["entry_bar_t"]).hour == hour]
    if not pick:
        near = pd.Timedelta(minutes=S.STUDY_PLACEBO_FALLBACK_MIN)
        pick = [c for c in cands if abs(pd.Timestamp(c["entry_label"]) - T) <= near]
    pick = sorted(pick, key=lambda c: (abs(pd.Timestamp(c["entry_label"]) - T), c["entry_bar_t"]))
    pick = pick[:S.PLACEBO_PER_EVENT]
    rp = S.event_risk_pct({"trigger": unit["trigger"], "stop": unit["stop"]})
    stamp = {k: unit[k] for k in (BR.STAMP_KEY, BR.CLOSE_KEY) if unit.get(k) is not None}
    out = []
    for c in pick:
        stop = S.matched_stop(c["trigger"], rp)
        jl = pd.Timestamp(c["entry_label"])
        lab = jl if kind == L.KINDS[1] else jl - step
        at = lab.tz_localize("UTC").to_pydatetime() + timedelta(seconds=GC.BAR_SETTLE_SEC)
        plan, r = L.plan_of(c["trigger"], stop)
        al = {"id": f"MB:{unit['id']}:{c['entry_bar_t']}", "date": str(session)[:10], "symbol": unit["symbol"],
              "setup": unit.get("setup"), "kind": kind, "at_utc": at, "trigger": float(c["trigger"]),
              "stop": float(stop), "plan": plan, "r": r, **stamp}
        if kind == L.KINDS[1] and stamp:
            al["entry_bar_t"] = c["entry_bar_t"]
        j = pos.get(c["entry_bar_t"] if kind == L.KINDS[1] else c["bar_t"])
        out.append({"bar_t": c["bar_t"], "entry_bar_t": c["entry_bar_t"], "trigger": float(c["trigger"]),
                    "stop": float(stop), "label": lab, "j": j, "alert": al})
    return out


def _fill_label_ok(F_full, session):
    hi = L.fill_window(S._as_date(session))[1]
    return _et_naive(session, hi)


def defer(clock, kind, F_full, today_u, cut, *, trigger, stop, session, fill_t=None, exit_t=None, cum=None) -> dict:
    """What a HOLD-type floor does to a removed ring (design §3.5 step 4) — facts, NOT graded. The first 5-minute
    label L of F_full with T < L <= the fill window's end of the ring's session where the hour's as-printed volume
    before T0(L) (L for a 🧠, L − one bucket for an A+) clears `cut`; the close there vs the trigger (% and
    ledger.r_past R)."""
    out = {"defer_t": None, "never": True, "wait_min": None, "px": None, "px_vs_trigger_pct": None,
           "px_vs_trigger_R": None, "past_trigger": None, "past_target": None, "under_stop": None,
           "after_fill": None, "after_exit": None}
    c = cum if cum is not None else _Cum(today_u)
    T = pd.Timestamp(clock["T"])
    hi = _fill_label_ok(F_full, session)
    step = _bucket(F_full)
    w60 = _win(WINDOWS_MIN[0])
    cutv = _fin(cut)
    if cutv is None:
        return out
    for i in F_full.today:
        Lb = pd.Timestamp(F_full.df.index[i])
        if not (T < Lb <= hi):
            continue
        T0 = Lb - step if kind == L.KINDS[1] else Lb
        if c.sum(T0 - w60, T0)["v"] >= cutv:
            px = _fin(F_full.c[i])
            out.update(defer_t=F_full.t[i], never=False, wait_min=_fin((Lb - T).total_seconds() / 60), px=px)
            out["px_vs_trigger_pct"] = _fin((px - trigger) / trigger * 100) if px is not None and trigger else None
            out["px_vs_trigger_R"] = L.r_past(trigger, stop, px)
            out["past_trigger"] = bool(px is not None and px > trigger)
            out["past_target"] = (bool(out["px_vs_trigger_R"] >= GC.LEDGER_R_MULT)
                                  if out["px_vs_trigger_R"] is not None else None)
            out["under_stop"] = bool(px is not None and px <= stop)
            for key, t in (("after_fill", fill_t), ("after_exit", exit_t)):
                if t:
                    tt = S.utc_naive(L._parse_at(t) if isinstance(t, str) else t)
                    out[key] = bool(Lb > tt)
            break
    return out


def base_breaks(F_full, session) -> list:
    """Every base that BROKE on the full-day frame, per definition: {D, run_i, n, broke_t, c0, lo, hi, label}."""
    out = []
    pos = {t: i for i, t in enumerate(F_full.t)}
    for key in RB_DEFS:
        with rb_definition(key):
            blk = RB.count(F_full) or {}
        for ri, run in enumerate(blk.get("runs") or []):
            for b in run.get("bases") or []:
                if b.get("state") != RB.BROKE or b.get("broke_t") not in pos:
                    continue
                i = pos[b["broke_t"]]
                out.append({"D": key, "run_i": ri, "n": int(b["n"]), "broke_t": b["broke_t"],
                            "c0": _fin(F_full.c[i]), "lo": _fin(b.get("lo")), "hi": _fin(b.get("hi")),
                            "label": pd.Timestamp(F_full.df.index[i])})
    return out


def forward_path(today_u, label, session, *, horizon_min, c0=None, lo=None) -> dict:
    """From a break bar's close (`c0`, at `label`): return / MFE / MAE (%) over `horizon_min` minutes and to the regular
    close, give-back to the close, and whether the first trade under the base's low came before the day's best high."""
    keys = ("ret_h", "mfe_h", "mae_h", "ret_close", "mfe_close", "mae_close", "giveback", "under_low_first")
    out = {k: None for k in keys}
    c0 = _fin(c0)
    if today_u is None or len(today_u) == 0 or c0 is None or c0 <= 0:
        return out
    lab = pd.Timestamp(label)
    close_u = S.utc_naive(L._close_utc(S._as_date(session)))
    for suf, end in (("h", lab + _win(horizon_min)), ("close", close_u)):
        w = today_u[(today_u.index >= lab) & (today_u.index < end)]
        if not len(w):
            continue
        out[f"ret_{suf}"] = _fin((float(w["close"].iloc[-1]) / c0 - 1) * 100)
        out[f"mfe_{suf}"] = _fin((float(w["high"].max()) / c0 - 1) * 100)
        out[f"mae_{suf}"] = _fin((float(w["low"].min()) / c0 - 1) * 100)
        if suf == "close":
            mfe, ret = out["mfe_close"], out["ret_close"]
            out["giveback"] = _fin((mfe - ret) / mfe) if mfe is not None and ret is not None and mfe > 0 else None
            lo_v = _fin(lo)
            if lo_v is not None:
                under = w.index[w["low"].astype(float).to_numpy() < lo_v]
                top = w["high"].astype(float).idxmax()
                out["under_low_first"] = bool(len(under) and under[0] < top)
    return out
