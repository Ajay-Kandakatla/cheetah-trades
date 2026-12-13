"""Resilience traits study (2026-12-07) - ROWS: cohort, features, outcomes,
contamination flags, forward panels (design 3.3-3.5, 3.7 panels, 3.13 `rows`).

Every feature reads sessions strictly before the window start `j`; the
outcome starts at close[j]. Read-only research; nothing is served.
"""
from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Optional

import numpy as np
import pandas as pd

from catalysts import promo_curate as PCU
from scripts import high_beta_study as HBS
from scripts import resil_traits_data as D
from scripts import resiliency_study as RS
from sepa import rs_rank
from sepa import stage as STG
from sepa import symbols
from sepa import trend_template as TT
from sepa import volume as VOL

# the screen's window (design 1.1, `resil_growth.json` key `window`): the in-sample leg
SCREEN_PEAK = "2026-10-06"

# ---------------------------------------------------------------------------
# 3.3 the trait family (as data)
# ---------------------------------------------------------------------------
PIT = "point_in_time_listed"
SURV = "survivors_only"
TRAITS = {
    "beta_low": {"col": "beta", "side_a": "low", "cells": ("sigma",), "cohort": PIT},
    "sigma_low": {"col": "sigma", "side_a": "low", "cells": ("beta",), "cohort": PIT},
    "cap_large": {"col": "mcap", "side_a": "high", "cells": ("sigma", "beta"), "cohort": SURV},
    "dvol_high": {"col": "dvol", "side_a": "high", "cells": ("sigma", "beta"), "cohort": PIT},
    "ret3m_high": {"col": "ret_3m", "side_a": "high", "cells": ("sigma", "beta"), "cohort": PIT},
    "ret6m_high": {"col": "ret_6m", "side_a": "high", "cells": ("sigma", "beta"), "cohort": PIT},
    "ret12m_high": {"col": "ret_12m", "side_a": "high", "cells": ("sigma", "beta"), "cohort": PIT},
    "rs_high": {"col": "rs_rank", "side_a": "high", "cells": ("sigma", "beta"), "cohort": PIT},
    "near_high": {"col": "pct_below_high", "side_a": "low", "cells": ("sigma", "beta"), "cohort": PIT},
    "stage2": {"col": "stage", "side_a": "stage2", "cells": ("sigma", "beta"), "cohort": PIT},
    "tt_pass": {"col": "tt_pass_all", "side_a": "true", "cells": ("sigma", "beta"), "cohort": PIT},
    "net_cash_pos": {"col": "net_cash_pos", "side_a": "true", "cells": ("sigma", "beta"), "cohort": SURV},
    "fcf_pos": {"col": "fcf_pos", "side_a": "true", "cells": ("sigma", "beta"), "cohort": SURV},
    "both_cash_pos": {"col": "both_cash_pos", "side_a": "true", "cells": ("sigma", "beta"), "cohort": SURV},
}
_BINS = {"sigma": D.SIGMA_BINS, "beta": D.BETA_BINS}


def trait_spec(key: str) -> dict:
    if key.startswith("sector:"):
        return {"col": "sector", "side_a": "in:" + key.split(":", 1)[1], "cells": ("sigma", "beta"),
                "cohort": SURV}
    return TRAITS[key]


def family_keys(sectors) -> list:
    return list(D.PRICE_TRAITS) + ["sector:" + s for s in sectors] + list(D.FUND_TRAITS)


def bins_known(values, k, tiebreak=None) -> np.ndarray:
    """-1 where the value is not finite; RS.quantile_bins over the finite ones."""
    v = np.asarray(values, dtype=float)
    out = np.full(len(v), -1, dtype=int)
    ok = np.isfinite(v)
    if ok.any():
        tb = None if tiebreak is None else np.asarray(tiebreak)[ok]
        out[ok] = RS.quantile_bins(v[ok], k, tb)
    return out


def _num(df, col) -> np.ndarray:
    if col not in df.columns:
        return np.full(len(df), np.nan)
    return pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)


def _syms(df) -> np.ndarray:
    return np.asarray([str(s) for s in df.index])


def labels(names_df, key) -> np.ndarray:
    """1.0 = side A, 0.0 = side B, NaN = neither (middle tercile, or unknown)."""
    sp = trait_spec(key)
    n = len(names_df)
    out = np.full(n, np.nan)
    if n == 0:
        return out
    side = sp["side_a"]
    col = sp["col"]
    if side in ("low", "high"):
        b = bins_known(_num(names_df, col), D.TERCILES, _syms(names_df))
        top, bot = D.TERCILES - 1, 0
        a_bin, b_bin = (bot, top) if side == "low" else (top, bot)
        out[b == a_bin] = 1.0
        out[b == b_bin] = 0.0
    elif side == "stage2":
        v = _num(names_df, col)
        out[np.isfinite(v) & (v == 2)] = 1.0
        out[np.isfinite(v) & (v != 2)] = 0.0
    elif side == "true":
        vals = names_df[col].tolist() if col in names_df.columns else [None] * n
        for i, x in enumerate(vals):
            if x is None or (isinstance(x, float) and math.isnan(x)):
                continue
            out[i] = 1.0 if bool(x) else 0.0
    elif side.startswith("in:"):
        name = side[3:]
        vals = names_df[col].tolist() if col in names_df.columns else [None] * n
        if sum(1 for x in vals if x == name) < D.MIN_SESSIONS:
            return out                                  # too thin in this window: no label
        for i, x in enumerate(vals):
            if isinstance(x, str) and x:
                out[i] = 1.0 if x == name else 0.0
    return out


def n_unknown(names_df, key) -> int:
    sp = trait_spec(key)
    col = sp["col"]
    if col not in names_df.columns:
        return len(names_df)
    if sp["side_a"] in ("low", "high", "stage2"):
        return int((~np.isfinite(_num(names_df, col))).sum())
    return int(sum(1 for x in names_df[col].tolist()
                   if x is None or (isinstance(x, float) and math.isnan(x)) or x == ""))


def cells(names_df, key) -> np.ndarray:
    """Matching cell per name; -1 when beta or sigma is not finite."""
    sp = trait_spec(key)
    n = len(names_df)
    out = np.full(n, -1, dtype=int)
    if n == 0:
        return out
    b, s = _num(names_df, "beta"), _num(names_df, "sigma")
    ok = np.isfinite(b) & np.isfinite(s)
    if not ok.any():
        return out
    known = pd.DataFrame({"w": 0, "sigma": s[ok], "beta": b[ok], "sym": _syms(names_df)[ok]})
    covs = [(c, _BINS[c]) for c in sp["cells"]]
    out[ok] = RS.assign_cells(known, "w", covs)
    return out


# ---------------------------------------------------------------------------
# the RS percentile map + the scanner's gate (pinned to their sources by test)
# ---------------------------------------------------------------------------
def rs_rank_asof(scores: dict) -> dict:
    """`rs_rank.rs_ranks`'s percentile map (rs_rank.py:93-104)."""
    sc = {s: v for s, v in scores.items() if v is not None and math.isfinite(v)}
    if not sc:
        return {}
    pct = pd.Series(sc).rank(pct=True)
    out = {}
    for sym in sc:
        p = pct[sym]
        if p is None or (isinstance(p, float) and math.isnan(p)):
            continue
        out[sym] = max(1, min(99, int(round(p * 99))))
    return out


def apply_rs_gate(tr, rs) -> None:
    """`sepa/scanner.py:607-609`."""
    tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= D.RS_GATE)
    tr.pass_all = all(tr.checks.values())
    tr.passed = sum(1 for v in tr.checks.values() if v)


# ---------------------------------------------------------------------------
# arrays and frames
# ---------------------------------------------------------------------------
def frame_before(store, row, j) -> pd.DataFrame:
    """The row's bars at day indices < j, after its last missing session."""
    c = store.c[row, :j]
    miss = np.where(~np.isfinite(c))[0]
    a = int(miss[-1]) + 1 if miss.size else 0
    sl = slice(a, j)
    idx = pd.DatetimeIndex(pd.to_datetime(store.days[sl]))
    return pd.DataFrame({"open": store.o[row, sl].astype(float), "high": store.h[row, sl].astype(float),
                         "low": store.l[row, sl].astype(float), "close": store.c[row, sl].astype(float),
                         "volume": store.v[row, sl].astype(float)}, index=idx)


def _lr(c) -> np.ndarray:
    c = np.asarray(c, dtype=float)
    prev = np.concatenate([[np.nan], c[:-1]])
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.log(c / prev)


def _rpct(c) -> np.ndarray:
    c = np.asarray(c, dtype=float)
    prev = np.concatenate([[np.nan], c[:-1]])
    with np.errstate(invalid="ignore", divide="ignore"):
        return (c / prev - 1.0) * 100.0


def beta_at(c_row, spy_c, idx) -> float:
    """HBS.rolling_beta(lr, spy_lr, BETA_N)[idx] on a slice ending at idx."""
    if idx < D.BETA_N or idx >= len(c_row):
        return float("nan")
    sl = slice(idx - D.BETA_N, idx + 1)
    lr, sl_r = _lr(c_row[sl])[1:], _lr(spy_c[sl])[1:]
    return float(HBS.rolling_beta(lr, sl_r, D.BETA_N)[-1])


def sigma_at(c_row, idx) -> float:
    """HBS.rolling_sigma(r_pct, SIGMA_N)[idx] on a slice ending at idx."""
    if idx < D.SIGMA_N or idx >= len(c_row):
        return float("nan")
    r = _rpct(np.asarray(c_row[idx - D.SIGMA_N: idx + 1], dtype=float))[1:]
    return float(HBS.rolling_sigma(r, D.SIGMA_N)[-1])


def pct_below_high_at(c_row, idx) -> Optional[float]:
    """trend_template's `pct_below_high` formula on the closes through idx."""
    w = np.asarray(c_row[max(0, idx - 251): idx + 1], dtype=float)
    w = w[np.isfinite(w)]
    if not w.size:
        return None
    hi = float(w.max())
    return (1 - float(c_row[idx]) / hi) * 100 if hi else None


# ---------------------------------------------------------------------------
# 3.3 cohort
# ---------------------------------------------------------------------------
def map_day_index(store, date_iso) -> int:
    for i, d in enumerate(store.days):
        if d >= date_iso:
            return i
    return len(store.days) - 1


def cohort_candidates(store, window_map, map_idx) -> tuple:
    """Step 0 + the type part of step 1: {row: ticker}, drops. The type is
    tested BEFORE the row (fix 2026-12-07): a ticker that is not CS/ADRC is
    never stored, so it counts as `type`, and `no_bars` is a CS/ADRC ticker
    with no stored row."""
    drops = {"no_bars": 0, "same_company": 0, "type": 0, "bench": 0}
    out = {}
    for t, typ in sorted((window_map.get("types") or {}).items()):
        t = str(t).upper()
        if typ not in D.TYPES_OK:
            drops["type"] += 1
            continue
        r = D.row_of(store, t, map_idx)
        if r is None:
            drops["no_bars"] += 1
            continue
        if t in (D.BENCH, D.QQQ):
            drops["bench"] += 1
            continue
        if r in out:
            drops["same_company"] += 1
            continue
        out[r] = t
    return out, drops


def member_check(store, row, j, *, etf_rows=frozenset(), today=False, events=None) -> tuple:
    """Steps 1 (ETF part) - 3 for one row. -> (ok, reason, F, close, dvol).
    The price floor reads the close AS IT PRINTED (fix 2026-12-07): the
    split-adjusted close x prod(split_to / split_from) of the row's splits
    executed after that session (`events` = `D.split_events`), so a later
    reverse split cannot lift a sub-floor name over `MIN_PRICE`."""
    if row in etf_rows:
        return False, "etf", None, None, None
    lo = j - D.BETA_N - D.FEATURE_END_OFFSET
    hi = j if today else j + 1                      # today: the start is the next session
    if lo < 0 or hi > len(store.days):
        return False, "short_history", None, None, None
    if not np.isfinite(store.c[row, lo:hi]).all():
        return False, "short_history", None, None, None
    F = frame_before(store, row, j)
    close, dvol = PCU._close_and_dvol(F)
    if close is None or close * D.raw_close_mult(events, row, j - 1) < D.MIN_PRICE:
        return False, "floor_price", None, close, dvol
    if dvol is None or dvol < D.MIN_DVOL:
        return False, "floor_dvol", None, close, dvol
    return True, "", F, close, dvol


# ---------------------------------------------------------------------------
# 3.3 features of one member at one start
# ---------------------------------------------------------------------------
def features_one(store, row, j, sym, F, spy_c) -> dict:
    c_row = store.c[row]
    e = j - D.FEATURE_END_OFFSET
    HBS.check_no_leak(j, [e], [j + 1])
    vol = VOL.analyze(F)
    stg = STG.classify(F, vol=vol)
    tr = TT.evaluate(sym, F)
    close, dvol = PCU._close_and_dvol(F)
    return {
        "beta": beta_at(c_row, spy_c, e), "sigma": sigma_at(c_row, e),
        "ret_3m": rs_rank._return(F, D.RET_3M), "ret_6m": rs_rank._return(F, D.RET_6M),
        "ret_12m": rs_rank._return(F, D.RET_12M), "rs_score": rs_rank.rs_score(F),
        "accumulation_strength": (vol or {}).get("accumulation_strength"),
        "cmf_signal": (vol or {}).get("cmf_signal"),
        "stage": (stg or {}).get("stage"),
        "stage_vol_downgrade": bool((stg or {}).get("volume_disagreement")),
        "tr": None if tr is None else {"checks": dict(tr.checks), "pass_all": tr.pass_all, "passed": tr.passed,
                                       "pct_below_high": tr.pct_below_high, "pct_above_low": tr.pct_above_low},
        "dvol": dvol, "close_prev": close,
    }


def finish_features(df: pd.DataFrame) -> pd.DataFrame:
    """RS rank inside the window's cohort, then the scanner's RS gate."""
    ranks = rs_rank_asof({s: v for s, v in zip(df.index, df["rs_score"]) if v is not None})
    rr, pa, ps, pbh, pal = [], [], [], [], []
    for s, tr in zip(df.index, df["tr"]):
        r = ranks.get(s)
        rr.append(r)
        if tr is None:
            pa.append(None), ps.append(None), pbh.append(None), pal.append(None)
            continue
        tr = SimpleNamespace(checks=dict(tr["checks"]), pass_all=tr["pass_all"], passed=tr["passed"],
                             pct_below_high=tr["pct_below_high"], pct_above_low=tr["pct_above_low"])
        apply_rs_gate(tr, r)
        pa.append(bool(tr.pass_all)), ps.append(int(tr.passed))
        pbh.append(tr.pct_below_high), pal.append(tr.pct_above_low)
    df = df.copy()
    df["rs_rank"] = [np.nan if r is None else float(r) for r in rr]
    df["tt_pass_all"], df["tt_passed"] = pa, ps
    df["pct_below_high"] = [np.nan if v is None else float(v) for v in pbh]
    df["pct_above_low"] = [np.nan if v is None else float(v) for v in pal]
    return df.drop(columns=["tr"])


# ---------------------------------------------------------------------------
# 3.4 outcomes + 3.5 flags for one window
# ---------------------------------------------------------------------------
def _sd(x) -> Optional[float]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    return float(np.std(x, ddof=1)) if x.size >= 2 else None


def panel_of(store, rows_idx, j, t, spy_c, beta) -> dict:
    """Y_raw / Y_adj [n, L] (NaN after a name's last print), last_k, holes."""
    L = t - j
    C = store.c[np.asarray(rows_idx, dtype=int), j:t + 1].astype(float) if len(rows_idx) else \
        np.zeros((0, L + 1))
    fin = np.isfinite(C)
    n = C.shape[0]
    last_k = np.full(n, -1, dtype=int)
    hole = np.zeros(n, dtype=bool)
    for i in range(n):
        ks = np.where(fin[i])[0]
        if not ks.size or ks[0] != 0:
            hole[i] = True
            continue
        last_k[i] = int(ks[-1])
        if not fin[i, :ks[-1] + 1].all():
            hole[i] = True
    with np.errstate(invalid="ignore", divide="ignore"):
        Y_raw = 100.0 * np.log(C[:, 1:] / C[:, :-1])
        x = 100.0 * np.log(np.asarray(spy_c[j + 1:t + 1], dtype=float) / np.asarray(spy_c[j:t], dtype=float))
    Y_raw[~np.isfinite(Y_raw)] = np.nan
    Y_adj = Y_raw - np.asarray(beta, dtype=float)[:, None] * x[None, :]
    return {"C": C, "Y_raw": Y_raw, "Y_adj": Y_adj, "x": x, "last_k": last_k, "hole": hole}


def window_outcomes(store, names: pd.DataFrame, row_of_sym: dict, win: dict, spy_c, spy_sigma_prev) -> tuple:
    """-> (names_df with outcome + flag columns, panel dict)."""
    j, t = int(win["j"]), int(win["t"])
    L = t - j
    syms = list(names.index)
    rows_idx = [row_of_sym[s] for s in syms]
    P = panel_of(store, rows_idx, j, t, spy_c, _num(names, "beta"))
    df = names.copy()
    df["in_panel"] = ~P["hole"]
    df["hole_in_window"] = P["hole"]
    df["last_k"] = P["last_k"]
    df["ended_in_window"] = (~P["hole"]) & (P["last_k"] < L)
    keep = ~P["hole"]
    C = P["C"]
    c0 = C[:, 0]
    through = keep & (P["last_k"] == L)
    with np.errstate(invalid="ignore", divide="ignore"):
        held = np.where(through, (C[:, -1] / c0 - 1) * 100, np.nan)
        mins = np.nanmin(np.where(np.isfinite(C), C, np.inf), axis=1)
        maxdd = np.where(through, (mins / c0 - 1) * 100, np.nan)
        lastc = np.array([C[i, P["last_k"][i]] if P["last_k"][i] >= 0 else np.nan for i in range(len(syms))])
        ended = keep & (P["last_k"] < L)
        held_last = np.where(ended, (lastc / c0 - 1) * 100, np.nan)
        maxdd_last = np.where(ended, (mins / c0 - 1) * 100, np.nan)
    df["held_pct"], df["maxdd_pct"] = held, maxdd
    df["held_pct_last"], df["maxdd_pct_last"] = held_last, maxdd_last
    Ya, Yr, x = P["Y_adj"], P["Y_raw"], P["x"]
    df["held_adj_pp"] = np.where(keep, np.nansum(Ya, axis=1), np.nan)
    cs = np.nancumsum(np.where(np.isfinite(Ya), Ya, 0.0), axis=1)
    df["maxdd_adj_pp"] = np.where(keep, np.minimum(0.0, cs.min(axis=1) if L else 0.0), np.nan)
    ex = []
    for i in range(len(syms)):
        ok = np.isfinite(Yr[i])
        if ok.sum() >= 2 and np.var(x[ok]) > 0:
            b = float(np.cov(Yr[i, ok], x[ok], ddof=0)[0, 1] / np.var(x[ok]))
            ex.append(float(np.sum(Yr[i, ok] - b * x[ok])))
        else:
            ex.append(np.nan)
    df["held_adj_expost_pp"] = np.where(keep, ex, np.nan)
    # book reads (legs only)
    spy_dd = win.get("spy_dd_pct")
    is_leg = win["kind"] == "selloff" and spy_dd is not None and spy_dd < 0
    if is_leg:
        dd_mult = maxdd / spy_dd
        df["dd_mult"] = dd_mult
        for m, col in zip(D.BOOK_DD_MULTS, ("within_2x", "within_2_5x", "within_3x")):
            df[col] = np.where(np.isfinite(dd_mult), dd_mult <= m, np.nan)
        df["off_radar"] = np.where(np.isfinite(maxdd), maxdd <= -D.BOOK_OFF_RADAR_PCT, np.nan)
    else:
        for col in ("dd_mult", "within_2x", "within_2_5x", "within_3x", "off_radar"):
            df[col] = np.nan
    # trim
    with np.errstate(invalid="ignore", divide="ignore"):
        simple = C[:, 1:] / C[:, :-1] - 1.0
    simple[~np.isfinite(simple)] = np.nan
    has = np.isfinite(simple).any(axis=1) if L else np.zeros(len(syms), bool)
    best_k = np.where(has, np.nanargmax(np.where(np.isfinite(simple), simple, -np.inf), axis=1), -1) \
        if L else np.full(len(syms), -1)
    worst_k = np.where(has, np.nanargmin(np.where(np.isfinite(simple), simple, np.inf), axis=1), -1) \
        if L else np.full(len(syms), -1)
    rb = np.array([simple[i, best_k[i]] if best_k[i] >= 0 else np.nan for i in range(len(syms))])
    rw = np.array([simple[i, worst_k[i]] if worst_k[i] >= 0 else np.nan for i in range(len(syms))])
    h = held / 100.0
    with np.errstate(invalid="ignore", divide="ignore"):
        df["held_ex_best_pct"] = ((1 + h) / (1 + rb) - 1) * 100
        df["held_ex_worst_pct"] = ((1 + h) / (1 + rw) - 1) * 100
        df["held_trim_pct"] = ((1 + h) / ((1 + rb) * (1 + rw)) - 1) * 100
    df["best_day_pct"] = rb * 100
    # flags (3.5)
    sy = _syms(df)
    ht = bins_known(held, D.TERCILES, sy)
    hb = bins_known(df["held_ex_best_pct"].to_numpy(dtype=float), D.TERCILES, sy)
    hw = bins_known(df["held_ex_worst_pct"].to_numpy(dtype=float), D.TERCILES, sy)
    top = D.TERCILES - 1
    df["held_tercile"] = ht
    df["jump_made_it"] = (ht == top) & (hb != top)
    df["crash_made_it"] = (ht == 0) & (hw != 0)
    sig = _num(df, "sigma")
    df["pinned_at_start"] = np.isfinite(sig) & (sig < spy_sigma_prev) if math.isfinite(spy_sigma_prev) \
        else np.zeros(len(syms), bool)
    spy_r = _rpct(spy_c)
    piw, pre, rev, plp = [], [], [], []
    for i, s in enumerate(syms):
        r_i = rows_idx[i]
        cr = store.c[r_i].astype(float)
        rp = _rpct(cr)
        # pinned_in_window: sessions after best_k to t
        if keep[i] and best_k[i] >= 0 and P["last_k"][i] == L:
            a0 = j + best_k[i] + 2
            seg = list(range(a0, t + 1))
            if len(seg) >= D.PIN_MIN_SESSIONS:
                s1, s2 = _sd(rp[seg]), _sd(spy_r[seg])
                piw.append(bool(s1 is not None and s2 is not None and s1 < s2))
            else:
                piw.append(None)
        else:
            piw.append(None)
        lo = max(1, j - D.PRECRASH_LOOKBACK)
        crash_days = [k for k in range(lo, j + 1) if np.isfinite(rp[k]) and rp[k] <= -D.PRECRASH_DROP_PCT]
        pre.append(bool(crash_days))
        if crash_days and np.isfinite(held[i]):
            worst_day = min(crash_days, key=lambda k: rp[k])
            rev.append(bool(held[i] > 0 and C[i, -1] < cr[worst_day - 1]))
        else:
            rev.append(False)
        plp.append(pinned_at_last_print(cr, spy_c, j + int(P["last_k"][i])) if bool(df["ended_in_window"].iloc[i])
                   else False)
    df["pinned_in_window"] = piw
    df["pre_window_crash"] = pre
    df["reversal_of_precrash"] = rev
    df["pinned_at_last_print"] = plp
    df = clean_sets(df)
    panel = {"syms": [s for s, k in zip(syms, keep) if k], "days": list(store.days[j + 1:t + 1]),
             "x": P["x"].astype(np.float32), "Y_raw": P["Y_raw"][keep].astype(np.float32),
             "Y_adj": P["Y_adj"][keep].astype(np.float32),
             "best_k": best_k[keep], "worst_k": worst_k[keep]}
    return df, panel


def pinned_at_last_print(c_row, spy_c, last_idx) -> bool:
    """`pinned_in_window`'s rule over the SIGMA_N sessions ending at the last print."""
    lo = max(1, last_idx - D.SIGMA_N + 1)
    rp = _rpct(np.asarray(c_row, dtype=float))
    seg = [k for k in range(lo, last_idx + 1) if np.isfinite(rp[k])]
    if not seg:
        return False
    best = max(seg, key=lambda k: rp[k])
    after = [k for k in seg if k > best]
    if len(after) < D.PIN_MIN_SESSIONS:
        return False
    s1, s2 = _sd(rp[after]), _sd(_rpct(spy_c)[after])
    return bool(s1 is not None and s2 is not None and s1 < s2)


def clean_sets(df) -> pd.DataFrame:
    df = df.copy()
    pas = df["pinned_at_start"].astype(bool).to_numpy()
    pre = df["pre_window_crash"].astype(bool).to_numpy()
    df["clean_ex_ante"] = ~pas & ~pre
    post = np.zeros(len(df), bool)
    for col in ("jump_made_it", "crash_made_it", "pinned_in_window"):
        post |= np.asarray([bool(x) if x is not None and x == x else False for x in df[col]])
    df["clean_ex_post"] = df["clean_ex_ante"].to_numpy() & ~post
    return df


# ---------------------------------------------------------------------------
# 3.7 forward panels
# ---------------------------------------------------------------------------
def fwd_panel(store, names: pd.DataFrame, row_of_sym: dict, win: dict, c: int, spy_c, in_leg) -> Optional[dict]:
    j = int(win["j"])
    n_days = len(store.days)
    hmax = min(max(D.H_FWD), n_days - 1 - c)
    if hmax <= 0:
        return None
    base = names[names["in_panel"].astype(bool)] if "in_panel" in names.columns else names
    syms, beta_c, sigma_c, pbh, plp = [], [], [], [], []
    for s in base.index:
        r = row_of_sym[s]
        if not np.isfinite(store.c[r, j:c + 1]).all():
            continue
        cr = store.c[r].astype(float)
        syms.append(s)
        beta_c.append(beta_at(cr, spy_c, c))
        sigma_c.append(sigma_at(cr, c))
        pbh.append(pct_below_high_at(cr, c))
    sel = base.loc[syms]
    held = _num(sel, "held_pct")                      # peak to low for a leg, start to end for a tile
    sy = np.asarray(syms)
    C = store.c[np.asarray([row_of_sym[s] for s in syms], dtype=int), c:c + hmax + 1].astype(float) \
        if syms else np.zeros((0, hmax + 1))
    Cf = C.copy()
    for i in range(Cf.shape[0]):                       # NaN after the last print (a hole ends the name)
        bad = np.where(~np.isfinite(Cf[i]))[0]
        if bad.size:
            Cf[i, bad[0]:] = np.nan
    with np.errstate(invalid="ignore", divide="ignore"):
        Y_raw = 100.0 * np.log(Cf[:, 1:] / Cf[:, :-1])
        x = 100.0 * np.log(np.asarray(spy_c[c + 1:c + hmax + 1], dtype=float) / np.asarray(spy_c[c:c + hmax], dtype=float))
    Y_raw[~np.isfinite(Y_raw)] = np.nan
    Y_adj = Y_raw - np.asarray(beta_c, dtype=float)[:, None] * x[None, :]
    ended = np.isnan(Y_raw).any(axis=1) if hmax else np.zeros(len(syms), bool)
    for i, s in enumerate(syms):
        if ended[i]:
            k = int(np.where(~np.isfinite(Y_raw[i]))[0][0])
            plp.append(pinned_at_last_print(store.c[row_of_sym[s]].astype(float), spy_c, c + k))
        else:
            plp.append(False)
    return {"c": int(c), "syms": syms, "beta_c": np.asarray(beta_c, float), "sigma_c": np.asarray(sigma_c, float),
            "held_tercile": bins_known(held, D.TERCILES, sy),
            "held_adj_tercile": bins_known(_num(sel, "held_adj_pp"), D.TERCILES, sy),
            "pct_below_high_c": np.asarray([np.nan if v is None else v for v in pbh], float),
            "start_beta_tercile": bins_known(_num(sel, "beta"), D.TERCILES, sy),
            "within_2x": _num(sel, "within_2x"), "dd_mult": _num(sel, "dd_mult"),
            "pinned_at_last_print": np.asarray(plp, bool), "n_fwd": hmax,
            "x": x.astype(np.float32), "in_later_leg": np.asarray(in_leg[c + 1:c + hmax + 1], bool),
            "Y_raw": Y_raw.astype(np.float32), "Y_adj": Y_adj.astype(np.float32)}


# ---------------------------------------------------------------------------
# build (3.13 `rows`)
# ---------------------------------------------------------------------------
_CTX: dict = {}


def _worker(item):
    row, jobs = item
    st, spy_c, etf_rows, events = _CTX["store"], _CTX["spy_c"], _CTX["etf_rows"], _CTX.get("events")
    out = {}
    cache = {}
    for wid, j, sym, today in jobs:
        if (j, today) not in cache:
            ok, why, F, close, dvol = member_check(st, row, j, etf_rows=etf_rows, today=today, events=events)
            cache[(j, today)] = features_one(st, row, j, sym, F, spy_c) if ok else why
        out[wid] = cache[(j, today)]
    return row, out


def map_on_or_before(maps, date_iso) -> dict:
    """A placebo tile's map (fix 2026-12-07, replaces `nearest`): the latest
    map dated on or before the tile start, so a list dated after the tile
    cannot remove the names that stopped trading inside it. A start before
    every map falls back to the earliest map."""
    before = [m for m in maps if m["date"] <= date_iso]
    if before:
        return max(before, key=lambda m: m["date"])
    return min(maps, key=lambda m: m["date"])


def drop_inconsistent(store, cand: dict, w: dict, inconsistent) -> tuple:
    """Rows that failed a data gate: a cache-disagreeing name in every window;
    a flagged split only in windows whose feature or outcome span holds it."""
    if not inconsistent:
        return cand, 0
    names = set(inconsistent.get("names") or ())
    splits = list(inconsistent.get("splits") or ())
    j = int(w["j"])
    end = int(w.get("t") or j)
    if w.get("c") is not None:
        end = int(w["c"]) + max(D.H_FWD)
    lo = j - D.BETA_N - D.FEATURE_END_OFFSET
    out, bad = {}, 0
    for r, sym in cand.items():
        tks = set(store.row_tickers[r])
        if tks & names or any(t in tks and lo <= i <= end for t, i in splits):
            bad += 1
            continue
        out[r] = sym
    return out, bad


def stride_rows(rows, limit, must=()) -> list:
    """A stride sample (never the first N) plus the named rows."""
    rows = sorted(rows)
    if not limit or limit >= len(rows):
        return rows
    k = max(1, int(math.ceil(len(rows) / float(limit))))
    return sorted(set(rows[::k]) | set(must))


def build(store, *, windows, maps, screen_massive=frozenset(), etf_massive=frozenset(),
          sector_map=None, mcap_fn=None, as_of=None, cohort_mode="point_in_time_listed",
          workers=1, limit=None, legs_lowest=(), stitch=None, typical_sessions=None, inconsistent=None,
          log=print) -> dict:
    """windows = [{"id", "kind", "tier", "j", "t", "start", "end", "sessions", "spy_ret_pct",
    "spy_dd_pct", "open", "confirmed_on", "c", "year", "role", "first_after_low", "map_date"}]."""
    sector_map = sector_map or {}
    spy_row = D.row_of(store, D.BENCH, len(store.days) - 1)
    spy_c = store.c[spy_row].astype(float)
    spy_sig = {}
    n_days = len(store.days)
    in_leg = D.in_leg_mask(n_days, list(legs_lowest))
    maps_by_date = {m["date"]: m for m in maps}
    etf_rows = set()
    for r, tks in enumerate(store.row_tickers):
        if any(t in etf_massive for t in tks):
            etf_rows.add(r)
    jobs, cands, drops = {}, {}, {}
    must_rows = set()
    for t in D.WATCH:
        r = D.row_of(store, D.massive_spelling(t), n_days - 1)
        if r is not None:
            must_rows.add(r)
    for w in windows:
        m = maps_by_date.get(w.get("map_date")) or map_on_or_before(maps, w["start"])
        midx = map_day_index(store, m["date"])
        cand, dr = cohort_candidates(store, m, midx)
        mapped = {D.row_of(store, t, midx) for t in (m.get("types") or {})}
        at_j = np.where(np.isfinite(store.c[:, min(int(w["j"]), n_days - 1)]))[0]
        dr["not_in_map"] = int(sum(1 for r in at_j if int(r) not in mapped))
        cand, n_bad = drop_inconsistent(store, cand, w, inconsistent)
        dr["data_inconsistent"] = n_bad
        cands[w["id"]] = cand
        drops[w["id"]] = dict(dr)
        for r, sym in cand.items():
            jobs.setdefault(r, []).append((w["id"], int(w["j"]), sym, bool(w.get("today"))))
    keep_rows = stride_rows(list(jobs), limit, must_rows) if limit else sorted(jobs)
    items = [(r, jobs[r]) for r in keep_rows]
    _CTX.update({"store": store, "spy_c": spy_c, "etf_rows": frozenset(etf_rows),
                 "events": D.split_events(store, getattr(store, "splits", None) or [])})
    log(f"rows: {len(items)} candidate rows across {len(windows)} windows (workers {workers})")
    if workers and workers > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(workers) as pool:
            res = pool.map(_worker, items, chunksize=64)
    else:
        res = [_worker(it) for it in items]
    per_win = {w["id"]: {} for w in windows}
    for row, out in res:
        for wid, f in out.items():
            per_win[wid][row] = f
    rows = {"meta": {"as_of": as_of, "cohort": cohort_mode, "smoke": bool(limit), "tiers": D.TIERS,
                     "typical_sessions": typical_sessions or {},
                     "sectors": sorted(set(sector_map.values())),
                     "windows_by_year": {}, "stitch": stitch or {}, "n_days": n_days},
            "windows": [], "names": {}, "panel": {}, "fwd": {}, "fwd_low": {}, "drops": {}}
    rows["meta"]["family_keys"] = family_keys(rows["meta"]["sectors"])
    for w in windows:
        wid = w["id"]
        got = per_win[wid]
        dr = drops[wid]
        recs, row_of_sym = {}, {}
        for r, f in got.items():
            if isinstance(f, str):
                dr[f] = dr.get(f, 0) + 1
                continue
            sym = cands[wid][r]
            rec = dict(f)
            latest = store.tickers[r]
            app = symbols.for_yahoo(latest)
            rec["row"] = r
            rec["latest_ticker"] = latest
            rec["in_screen_universe"] = any(t in screen_massive for t in store.row_tickers[r])
            rec["sector"] = sector_map.get(app)
            recs[sym] = rec
            row_of_sym[sym] = r
        w2 = {k: v for k, v in w.items() if k not in ("map_date",)}
        rows["windows"].append(w2)
        rows["drops"][wid] = dr
        if not recs:
            rows["names"][wid] = pd.DataFrame()
            continue
        df = pd.DataFrame.from_dict(recs, orient="index")
        df = finish_features(df)
        caps = (mcap_fn or _default_mcap)([symbols.for_yahoo(x) for x in df["latest_ticker"]],
                                           {symbols.for_yahoo(x): c for x, c in zip(df["latest_ticker"], df["close_prev"])})
        df["mcap"] = [caps.get(symbols.for_yahoo(x)) for x in df["latest_ticker"]]
        df["mcap"] = pd.to_numeric(df["mcap"], errors="coerce")
        if w.get("today"):
            rows["names"][wid] = df
            continue
        e = int(w["j"]) - D.FEATURE_END_OFFSET
        if e not in spy_sig:
            spy_sig[e] = sigma_at(spy_c, e)
        df, panel = window_outcomes(store, df, row_of_sym, w, spy_c, spy_sig[e])
        rows["names"][wid] = df
        rows["panel"][wid] = panel
        if w.get("c") is not None:
            fp = fwd_panel(store, df, row_of_sym, w, int(w["c"]), spy_c, in_leg)
            if fp is not None:
                rows["fwd"][wid] = fp
        if w["kind"] == "selloff":
            fl = fwd_panel(store, df, row_of_sym, w, int(w["t"]), spy_c, in_leg)
            if fl is not None:
                rows["fwd_low"][wid] = fl
    legs = [w for w in windows if w["kind"] == "selloff"]
    tiles = [w for w in windows if w["kind"] == "placebo"]
    rows["meta"]["windows_by_year"] = {
        tier: D.windows_by_year([g for g in legs if g["tier"] == tier], [p for p in tiles if p["tier"] == tier])
        for tier in D.TIERS}
    return rows


def _default_mcap(app_syms, closes) -> dict:
    from catalysts import promo_circuit as PC
    try:
        return PC.market_caps_for(list(app_syms), closes, cap=0) or {}
    except Exception:                                              # noqa: BLE001
        return {}


def window_list(days, closes, legs_by_tier, tiles_by_tier, *, as_of=None) -> list:
    """The `rows["windows"]` list (design 3.13) from the legs and tiles."""
    out = []
    for tier, legs in legs_by_tier.items():
        for g in D.usable(legs):
            out.append({"id": f"S:{tier}:{g['peak']}", "kind": "selloff", "tier": tier, "start": g["peak"],
                        "end": g["trough"], "j": g["j"], "t": g["t"], "sessions": g["sessions"],
                        "spy_ret_pct": g["spy_dd_pct"], "spy_dd_pct": g["spy_dd_pct"], "open": g["open"],
                        "confirmed_on": g["confirmed_on"], "c": g["c"], "year": g["year"],
                        "role": "is" if g["peak"] == SCREEN_PEAK else "oos", "first_after_low": None,
                        "map_date": g["peak"]})
    for tier, tiles in tiles_by_tier.items():
        for p in tiles:
            out.append({"id": f"P:{tier}:{p['start']}", "kind": "placebo", "tier": tier, "start": p["start"],
                        "end": p["end"], "j": p["j"], "t": p["t"], "sessions": p["sessions"],
                        "spy_ret_pct": p["spy_ret_pct"], "spy_dd_pct": None, "open": False,
                        "confirmed_on": None, "c": p["t"], "year": p["year"], "role": None,
                        "first_after_low": p["first_after_low"], "map_date": None})
    return out
