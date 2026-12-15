"""A+ / 🎓 multi-day patterns — the pre-registered BACKTEST (spec apluspat rev 1 §10). Research only; nothing here
changes a gate, writes Mongo, pushes or trades.

Reads the frozen prereg (prereg.md + prereg.sha256, refuses on any hash mismatch) and the engine output
(data/features.csv, data/manifest.json, data/controls.json) of scripts/aplus_multiday_patterns.py. One engine per
concept: costs = M.net_raw (house formula on as-traded prices), the GG walk mirrors chart_maps.gajjala.ledger._walk,
CI / p / Holm = scripts.doji_sweep_study.ci_from_boot / p_from_boot / holm.

Stages:
  backtest — offline read of the study cache (grouped raw day bars, splits, 1-minute bars; no network) to add the
             before-costs exits and the C1 twin's same-session GG exit, then every pre-registered rule × split ×
             row set, the placebos, Holm, words → backtest/results.json, backtest/results.md, charts/bt_*.png
  rerun    — the same in a fresh process → backtest/results_rerun.json; prints whether it is byte-identical

Run (throwaway container only; refused 09:30–16:00 ET weekdays and from 08:30 ET):
  docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default --env-file <key file> \\
    -e TZ=America/New_York -e PYTHONPATH=/pylibs:/app -e PYTHONDONTWRITEBYTECODE=1 -e MPLCONFIGDIR=/tmp/mpl \\
    -v <backend>:/app:ro -v <outdir>:/out -v <scratch cache>:/cache:ro -v <sf cache>:/sfcache:ro \\
    -v <pylibs>:/pylibs:ro -w /app cheetah-api:latest python -m scripts.aplus_multiday_backtest backtest --out /out
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import sys
import time
from collections import defaultdict
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import aplus_multiday_patterns as M  # noqa: E402

log = logging.getLogger("scripts.aplus_multiday_backtest")
UTC = timezone.utc

SEED = 20261215                 # prereg §2
BOOT_DRAWS = 10_000             # prereg §2
WORLDS = 1_000                  # prereg §2
ALPHA = 0.05                    # prereg §2
MIN_OOS_N = 30                  # prereg §2 criterion 1
MIN_OOS_DATES = 8               # prereg §2 criterion 1
NULL_SD_FRAC = 0.25             # spec §10.4
PREREG_SHA = "2dec83d583aed332f812f9e348a1a2d59f5ff9cc13d226a715bce2b731f24871"
LOOK_COUNT = 200                # prereg §2 (estimate)
SUB1 = 1.0                      # sub-$1 own row (prereg §1)


class Refused(RuntimeError):
    pass


# ── tiny helpers ───────────────────────────────────────────────────────────────────────────────────────────────────
def f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def truthy(x) -> bool:
    return str(x) in ("True", "1", "true")


def scale_clean(r: dict) -> bool:
    """prereg §1 scoring set (identical to aplus_multiday_prereg_gate_is.scale_clean)."""
    if truthy(r.get("split_unchecked")):
        return False
    c1, b = f(r.get("close_d1")), f(r.get("base_px"))
    if not c1 or not b or not (0.5 <= b / c1 <= 3.0):
        return False
    if r.get("cohort") == "S":
        k = f(r.get("raw_over_cache"))
        if k is None or not (0.5 <= k <= 2.0):
            return False
    return True


def _ge(k, c):
    return lambda r: f(r.get(k)) is not None and f(r.get(k)) >= c


def _gt(k, c):
    return lambda r: f(r.get(k)) is not None and f(r.get(k)) > c


def _le(k, c):
    return lambda r: f(r.get(k)) is not None and f(r.get(k)) <= c


def _and(*ps):
    return lambda r: all(p(r) for p in ps)


def _true(k):
    return lambda r: truthy(r.get(k))


ALWAYS = lambda r: True  # noqa: E731

# ── the FROZEN rules (prereg §4) ───────────────────────────────────────────────────────────────────────────────────
RULES = [
    {"key": "G-LIQ1", "n": 1, "kind": "filter", "coh": "G", "pred": _ge("px_t", 1.0), "exit": "net_a",
     "exit2": "net_c", "gate": "§9 PASS", "defn": "px_t ≥ $1.00"},
    {"key": "G-LIQ050", "n": 2, "kind": "filter", "coh": "G", "pred": _ge("px_t", 0.5), "exit": "net_a",
     "exit2": None, "gate": "§9 PASS", "defn": "px_t ≥ $0.50 (re-test of the live GG floor)"},
    {"key": "G-INPLAY", "n": 3, "kind": "filter", "coh": "G", "pred": _and(_ge("gap_pct", 5.0), _ge("chg_at_t", 10.0)),
     "exit": "net_a", "exit2": "net_c", "gate": "§9 gate waived", "defn": "gap_pct ≥ 5 AND chg_at_t ≥ 10"},
    {"key": "G-INPLAY-LIQ", "n": 4, "kind": "filter", "coh": "G",
     "pred": _and(_ge("gap_pct", 5.0), _ge("chg_at_t", 10.0), _ge("px_t", 1.0)), "exit": "net_a", "exit2": "net_c",
     "gate": "§9 gate waived", "defn": "gap_pct ≥ 5 AND chg_at_t ≥ 10 AND px_t ≥ $1"},
    {"key": "S-INPLAY", "n": 5, "kind": "filter", "coh": "S", "pred": _and(_ge("gap_pct", 5.0), _ge("chg_at_t", 10.0)),
     "exit": "net_b", "exit2": "net_c", "gate": "§9 gate waived", "defn": "gap_pct ≥ 5 AND chg_at_t ≥ 10 (SF entry)"},
    {"key": "S-NOCLIMAX", "n": 6, "kind": "filter", "coh": "S", "pred": _and(_le("clv_d1", 0.6), _gt("gap_pct", 0.0)),
     "exit": "net_b", "exit2": "net_c", "gate": "§9 gate waived", "defn": "clv_d1 ≤ 0.6 AND gap_pct > 0"},
    {"key": "G-NOCARRY", "n": 7, "kind": "carry", "coh": "G", "pred": ALWAYS, "exit": "net_c", "base_exit": "net_b",
     "exit2": "net_d", "gate": "exit comparison", "defn": "paired net_c − net_b, every filled A+ unit"},
    {"key": "S-NOCARRY", "n": 8, "kind": "carry", "coh": "S", "pred": ALWAYS, "exit": "net_c", "base_exit": "net_b",
     "exit2": "net_d", "gate": "exit comparison", "defn": "paired net_c − net_b, every 🎓 A unit"},
]

# printed descriptive rows (prereg §5: rejected forks / tags; no word)
DESCRIPTIVE = [
    ("G", "gap>0 & chg≥10 (fork)", _and(_gt("gap_pct", 0.0), _ge("chg_at_t", 10.0)), "net_a"),
    ("G", "chg≥25 (house, fork)", _ge("chg_at_t", 25.0), "net_a"),
    ("G", "has_rs_60 (tag)", _true("has_rs_60"), "net_a"),
    ("S", "gap>0 & chg≥10 (fork)", _and(_gt("gap_pct", 0.0), _ge("chg_at_t", 10.0)), "net_b"),
    ("S", "chg≥25 (house, fork)", _ge("chg_at_t", 25.0), "net_b"),
    ("S", "has_rs_60 (tag)", _true("has_rs_60"), "net_b"),
]


# ── prereg freeze ──────────────────────────────────────────────────────────────────────────────────────────────────
def check_freeze(out: Path, backend: Path, spec: Optional[Path]) -> dict:
    """Refuse unless prereg.md hashes to the frozen value and every file listed in prereg.sha256 still matches."""
    pm = out / "prereg.md"
    ps = out / "prereg.sha256"
    if not pm.exists() or not ps.exists():
        raise Refused("prereg.md / prereg.sha256 missing — the backtest runs only after the freeze")
    got = hashlib.sha256(pm.read_bytes()).hexdigest()
    if got != PREREG_SHA:
        raise Refused(f"prereg.md sha {got[:12]} ≠ frozen {PREREG_SHA[:12]}")
    where = {"prereg.md": pm}
    for p in (backend / "scripts").glob("aplus_multiday_*.py"):
        where[f"scripts/{p.name}"] = p
    for n in ("manifest.json", "describe_is.json", "features.csv", "labels.json", "controls.json"):
        where[f"data/{n}"] = out / "data" / n
    if spec is not None:
        where["spec.md"] = spec
    checked, skipped = [], []
    for line in ps.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        sha, name = line.split(None, 1)
        if name == "COMBINED":
            continue
        p = where.get(name)
        if p is None or not p.exists():
            skipped.append(name)
            continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            raise Refused(f"{name} changed after the freeze")
        checked.append(name)
    return {"prereg_sha": got, "checked": sorted(checked), "not_mounted": sorted(skipped)}


# ── GG walk for the C1 twin (mirrors chart_maps.gajjala.ledger._walk; R transplanted from the A+) ─────────────────
def twin_walk(bars: list, t_star: datetime, end: datetime, e: float, r_pct: float) -> Optional[dict]:
    """Enter at the twin's px at t* (`e`), stop e(1 − r_pct/100), target e + 1R. A low ≤ stop = loss (the fill minute
    counts; a bar with both = loss); a LATER high ≥ target = win; else the last eligible close."""
    if not e or not r_pct or r_pct <= 0:
        return None
    elig = [b for b in bars if t_star <= b[0] < end]
    if not elig:
        return None
    risk = e * r_pct / 100.0
    stop, target = e - risk, e + risk
    for i, b in enumerate(elig):
        if b[3] <= stop:
            return {"outcome": "loss", "x": stop}
        if i > 0 and b[2] >= target:
            return {"outcome": "win", "x": target}
    return {"outcome": "open", "x": elig[-1][4]}


def gg_same_exit_px(same: dict, e: float, stop: Optional[float]) -> Optional[float]:
    """The exit PRICE behind M.gg_same_net (win → target, loss → card stop, else the close mark)."""
    if not isinstance(same, dict) or same.get("entry") != "filled":
        return None
    o = same.get("outcome")
    if o == "win" and f(same.get("target_px")):
        return f(same["target_px"])
    if o == "loss" and stop:
        return stop
    cp = f(same.get("close_pct"))
    return e * (1 + cp / 100) if cp is not None else None


# ── enrichment (container: offline cache) ──────────────────────────────────────────────────────────────────────────
def enrich(out: Path, cache: Path, sfcache: Optional[Path], rows: list) -> dict:
    """Adds g_a / g_b / g_c / g_d (before-costs %) to G / S / C1 rows and twin_net_a to C1 rows; re-derives every net
    from the same exit price and counts parity misses against features.csv (must be 0)."""
    from chart_maps.stockfessor import rules as SFR  # noqa: F401  (M.net_raw imports it)
    man = M._read(out / "data" / "manifest.json")
    store = M.Store(cache, sfcache, offline=True)
    days = M.market_days(date(2025, 12, 15), M.WIN_TO)
    cal = M.Cal(days)
    last_day = days[-1]
    names = {r["symbol"] for r in rows if r["cohort"] in ("G", "S", "C1")}
    panel = M.Panel(store, days)
    panel.load(names)
    units = {u["uid"]: u for u in man["g_units"]}
    rpct = {r["uid"]: f(r.get("r_pct")) for r in rows if r["cohort"] == "G"}
    miss = defaultdict(int)
    n_twin = 0

    def exit_k(sym, D, k):
        raw = panel.raw(sym)
        if k == 0:
            b = raw.get(D)
            return (b[3], 1.0) if b else (None, None)
        dk = cal.shift(D, k)
        if dk is None or dk > last_day:
            return None, None
        have = [d for d in sorted(raw) if D < d <= dk]
        if not have:
            return None, None
        ratio = 1.0
        for s in store.splits(sym) or []:
            ex = str(s.get("execution_date") or "")[:10]
            if ex and D < M._d(ex) <= have[-1]:
                ratio *= (f(s.get("split_to")) or 1) / (f(s.get("split_from")) or 1)
        return raw[have[-1]][3], ratio

    for r in rows:
        coh = r["cohort"]
        if coh not in ("G", "S", "C1"):
            continue
        e = f(r.get("fill_px")) if coh == "G" else f(r.get("entry_px_raw")) if coh == "S" else f(r.get("base_px"))
        if not e:
            continue
        D = M._d(r["D"])
        for k, key in ((0, "b"), (1, "c"), (5, "d")):
            x, ratio = exit_k(r["symbol"], D, k)
            if x is None:
                continue
            r[f"g_{key}"] = (x * ratio / e - 1) * 100.0
            nr = M.net_raw(e, x, ratio)
            have = f(r.get(f"net_{key}"))
            if have is not None and (nr is None or abs(nr - have) > 1e-6):
                miss[f"{coh}_net_{key}"] += 1
        if coh == "G":
            u = units.get(r["uid"]) or {}
            x = gg_same_exit_px(u.get("same"), e, f(u.get("stop")))
            if x is not None:
                r["g_a"] = (x / e - 1) * 100.0
                have = f(r.get("net_a"))
                if have is not None and abs(M.net_raw(e, x) - have) > 1e-6:
                    miss["G_net_a"] += 1
        if coh == "C1":
            ts = M._t(r.get("t_star"))
            rp = rpct.get(r["of"])
            if ts is None or not rp:
                continue
            a, b = (cal.shift(D, -M.MIN_BACK) or D), min(cal.shift(D, M.MIN_FWD) or M.WIN_TO, M.WIN_TO)
            bars = M.rows_to_bars(store.minutes(r["symbol"], r["symbol"], a, b) or [])
            end = datetime.combine(D, dtime(16, 0), tzinfo=M.ET).astimezone(UTC)
            w = twin_walk(M.day_bars(bars, D), ts, end, e, rp)
            if w is not None:
                r["twin_net_a"] = M.net_raw(e, w["x"])
                r["twin_g_a"] = (w["x"] / e - 1) * 100.0
                r["twin_out_a"] = w["outcome"]
                n_twin += 1
    return {"parity_misses": dict(miss), "twin_net_a_n": n_twin}


# ── statistics ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _idx(rng, n, draws):
    return rng.integers(0, n, (draws, n))


def boot_mean(vals: np.ndarray, clusters: np.ndarray, *, draws: int = BOOT_DRAWS, seed: int = SEED) -> np.ndarray:
    """Cluster bootstrap of the mean (clusters resampled with replacement)."""
    keys = sorted(set(clusters.tolist()))
    if len(keys) < 2:
        return np.array([])
    pos = {k: i for i, k in enumerate(keys)}
    S = np.zeros(len(keys))
    C = np.zeros(len(keys))
    for v, c in zip(vals.tolist(), clusters.tolist()):
        S[pos[c]] += v
        C[pos[c]] += 1
    ix = _idx(np.random.default_rng(seed), len(keys), draws)
    with np.errstate(all="ignore"):
        return S[ix].sum(1) / C[ix].sum(1)


def boot_diff_sub(vals: np.ndarray, insub: np.ndarray, clusters: np.ndarray, *, draws: int = BOOT_DRAWS,
                  seed: int = SEED) -> np.ndarray:
    """Cluster bootstrap of mean(sub) − mean(all), sub ⊂ all (rule arm vs its BASE, resampled together)."""
    keys = sorted(set(clusters.tolist()))
    if len(keys) < 2:
        return np.array([])
    pos = {k: i for i, k in enumerate(keys)}
    Sa, Ca, Ss, Cs = (np.zeros(len(keys)) for _ in range(4))
    for v, s, c in zip(vals.tolist(), insub.tolist(), clusters.tolist()):
        j = pos[c]
        Sa[j] += v
        Ca[j] += 1
        if s:
            Ss[j] += v
            Cs[j] += 1
    ix = _idx(np.random.default_rng(seed), len(keys), draws)
    with np.errstate(all="ignore"):
        out = Ss[ix].sum(1) / Cs[ix].sum(1) - Sa[ix].sum(1) / Ca[ix].sum(1)
    return out[np.isfinite(out)]


def prand_demeaned(rule_vals: np.ndarray, rule_dates: np.ndarray, base_vals: np.ndarray,
                   base_dates: np.ndarray) -> np.ndarray:
    """Each rule trade minus its date's BASE mean: the mean of this = rule mean − E[P-rand mean] exactly (P-rand
    draws the same count per date from that date's BASE)."""
    m = defaultdict(list)
    for v, d in zip(base_vals.tolist(), base_dates.tolist()):
        m[d].append(v)
    md = {d: float(np.mean(v)) for d, v in m.items()}
    return np.array([v - md[d] for v, d in zip(rule_vals.tolist(), rule_dates.tolist())])


def prand_worlds(n_by_date: Dict[str, int], base_by_date: Dict[str, np.ndarray], *, worlds: int = WORLDS,
                 seed: int = SEED) -> np.ndarray:
    """P-rand: per date draw the rule's count from that date's BASE trades without replacement; world means."""
    rng = np.random.default_rng(seed)
    dates = sorted(d for d, k in n_by_date.items() if k > 0)
    out = np.full(worlds, np.nan)
    if not dates:
        return out
    for w in range(worlds):
        tot, cnt = 0.0, 0
        for d in dates:
            pool = base_by_date[d]
            k = min(n_by_date[d], pool.size)
            if k:
                tot += float(rng.choice(pool, k, replace=False).sum())
                cnt += k
        out[w] = tot / cnt if cnt else np.nan
    return out


def ci(b) -> Optional[list]:
    from scripts.doji_sweep_study import ci_from_boot
    return ci_from_boot(b) if b is not None and np.asarray(b).size else None


def pval(b) -> Optional[float]:
    from scripts.doji_sweep_study import p_from_boot
    return p_from_boot(b) if b is not None and np.asarray(b).size else None


def holm(ps: list) -> list:
    from scripts.doji_sweep_study import holm as H
    return H(ps)


def max_dd(vals: list) -> Optional[float]:
    if not vals:
        return None
    eq = np.cumsum(vals)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.min(eq - peak))


def _r(x, nd=2):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def arm_stats(rows: list, out: str, gross: Optional[str], *, r_of: Callable) -> dict:
    """Per-arm block: n, dates, symbols, mean / median net (+ before costs), mean R, win, stop, worst, max DD, CIs."""
    v = np.array([f(r[out]) for r in rows], dtype=float)
    if v.size == 0:
        return {"n": 0, "dates": 0, "symbols": 0}
    g = [f(r.get(gross)) for r in rows] if gross else []
    g = np.array([x for x in g if x is not None], dtype=float)
    lab = [r.get("label") for r in rows if r.get("label") in ("W", "L")]
    st = [truthy(r.get("stop_same")) for r in rows if r.get("stop_same") not in (None, "")]
    rr = [r_of(r) for r in rows]
    rr = [x for x in rr if x is not None]
    mae = [f(r.get("mae_pre_mfe")) for r in rows if f(r.get("mae_pre_mfe")) is not None]
    dts = np.array([r["D"] for r in rows])
    sy = np.array([r["symbol"] for r in rows])
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["D"], rows[i].get("t_star") or ""))
    return {"n": int(v.size), "dates": len(set(dts.tolist())), "symbols": len(set(sy.tolist())),
            "mean": _r(v.mean()), "median": _r(float(np.median(v))),
            "mean_gross": _r(g.mean()) if g.size else None, "median_gross": _r(float(np.median(g))) if g.size else None,
            "n_gross": int(g.size), "mean_R": _r(float(np.mean(rr)), 3) if rr else None,
            "win_rate": _r(sum(1 for x in lab if x == "W") / len(lab), 3) if lab else None, "n_labelled": len(lab),
            "stop_rate": _r(sum(st) / len(st), 3) if st else None, "worst": _r(float(v.min())),
            "best": _r(float(v.max())), "worst_mae_pre_mfe": _r(min(mae)) if mae else None,
            "max_dd_sum_pct": _r(max_dd([float(v[i]) for i in order])), "sd": _r(float(v.std(ddof=1))) if v.size > 1 else None,
            "ci_date": ci(boot_mean(v, dts)), "ci_symbol": ci(boot_mean(v, sy))}


def entry_px(r: dict) -> Optional[float]:
    return f(r.get("fill_px")) if r["cohort"] == "G" else f(r.get("entry_px_raw"))


def r_getter(coh: str, out: str) -> Callable:
    from chart_maps.stockfessor import rules as SFR
    if coh == "G":
        k = out.replace("net", "r")
        return lambda r: f(r.get(k))
    return lambda r: (f(r.get(out)) / SFR.SF_STOP_PCT) if f(r.get(out)) is not None else None


def filter_block(base: list, rule: dict, out: str, *, twins: Optional[dict], draws: int, worlds: int,
                 with_sub: bool) -> dict:
    """One filter rule on one split × row set: the rule arm, BASE, P-rand, P-twin (G), diffs with CIs, sub-rows."""
    base = [r for r in base if f(r.get(out)) is not None]
    arm = [r for r in base if rule["pred"](r)]
    gross = "g_" + out.split("_")[1]
    rg = r_getter(rule["coh"], out)
    res = {"arm": arm_stats(arm, out, gross, r_of=rg), "base": arm_stats(base, out, gross, r_of=rg)}
    if not arm:
        res["p_rand"] = None
        return res
    bv = np.array([f(r[out]) for r in base])
    bd = np.array([r["D"] for r in base])
    bs = np.array([r["symbol"] for r in base])
    ins = np.array([rule["pred"](r) for r in base])
    av = np.array([f(r[out]) for r in arm])
    ad = np.array([r["D"] for r in arm])
    asy = np.array([r["symbol"] for r in arm])
    res["diff_base"] = {"mean": _r(av.mean() - bv.mean()),
                        "ci_date": ci(boot_diff_sub(bv, ins, bd, draws=draws)),
                        "ci_symbol": ci(boot_diff_sub(bv, ins, bs, draws=draws))}
    dm = prand_demeaned(av, ad, bv, bd)
    bd_boot = boot_mean(dm, ad, draws=draws)
    nbd = defaultdict(int)
    for d in ad.tolist():
        nbd[d] += 1
    pools = defaultdict(list)
    for v, d in zip(bv.tolist(), bd.tolist()):
        pools[d].append(v)
    wm = prand_worlds(dict(nbd), {d: np.array(v) for d, v in pools.items()}, worlds=worlds)
    wm = wm[np.isfinite(wm)]
    gk = "g_" + out.split("_")[1]
    gb = [r for r in base if f(r.get(gk)) is not None]
    ga = [r for r in gb if rule["pred"](r)]
    if ga:
        gbv = np.array([f(r[gk]) for r in gb])
        gdm = prand_demeaned(np.array([f(r[gk]) for r in ga]), np.array([r["D"] for r in ga]), gbv,
                             np.array([r["D"] for r in gb]))
        res["before_costs"] = {"diff_base": _r(float(np.mean([f(r[gk]) for r in ga])) - gbv.mean()),
                               "diff_prand": _r(gdm.mean()),
                               "diff_prand_ci_date": ci(boot_mean(gdm, np.array([r["D"] for r in ga]), draws=draws))}
    res["p_rand"] = {"mean_expected": _r(av.mean() - dm.mean()), "worlds_mean": _r(wm.mean()) if wm.size else None,
                     "worlds_p2_5_97_5": [_r(np.percentile(wm, 2.5)), _r(np.percentile(wm, 97.5))] if wm.size else None,
                     "rank_pct": _r(float(np.mean(wm < av.mean()) * 100), 1) if wm.size else None,
                     "diff": _r(dm.mean()), "ci_date": ci(bd_boot),
                     "ci_symbol": ci(boot_mean(dm, asy, draws=draws)), "p_date": pval(bd_boot),
                     "dates_all_taken": sum(1 for d in nbd if nbd[d] == len(pools[d]))}
    if twins is not None:
        tkey = "twin_net_a" if out == "net_a" else out
        pairs = [(r, twins.get(r["uid"])) for r in arm]
        pairs = [(r, t) for r, t in pairs if t is not None and f(t.get(tkey)) is not None]
        if pairs:
            d = np.array([f(r[out]) - f(t[tkey]) for r, t in pairs])
            pd_ = np.array([r["D"] for r, _ in pairs])
            ps_ = np.array([r["symbol"] for r, _ in pairs])
            tv = np.array([f(t[tkey]) for _, t in pairs])
            b = boot_mean(d, pd_, draws=draws)
            res["p_twin"] = {"n_pairs": len(pairs), "twin_mean": _r(tv.mean()), "twin_median": _r(float(np.median(tv))),
                             "rule_mean_paired": _r(float(np.mean([f(r[out]) for r, _ in pairs]))),
                             "diff": _r(d.mean()), "ci_date": ci(b), "ci_symbol": ci(boot_mean(d, ps_, draws=draws)),
                             "p_date": pval(b)}
        else:
            res["p_twin"] = {"n_pairs": 0}
        # the same cut on the twins' OWN features (all twins of BASE units in this split)
        tw_all = [twins[r["uid"]] for r in base if r["uid"] in twins and f(twins[r["uid"]].get(tkey)) is not None]
        tw_in = [t for t in tw_all if rule["pred"](t)]
        res["twin_own_cut"] = {"n_all": len(tw_all), "mean_all": _r(float(np.mean([f(t[tkey]) for t in tw_all]))) if tw_all else None,
                               "n_cut": len(tw_in), "mean_cut": _r(float(np.mean([f(t[tkey]) for t in tw_in]))) if tw_in else None,
                               "median_cut": _r(float(np.median([f(t[tkey]) for t in tw_in]))) if tw_in else None}
    if with_sub:
        res["sub"] = sub_rows(arm, out)
    return res


def _mini(rows: list, out: str) -> dict:
    v = [f(r[out]) for r in rows if f(r.get(out)) is not None]
    lab = [r.get("label") for r in rows if r.get("label") in ("W", "L")]
    st = [truthy(r.get("stop_same")) for r in rows if r.get("stop_same") not in (None, "")]
    return {"n": len(v), "mean": _r(float(np.mean(v))) if v else None, "median": _r(float(np.median(v))) if v else None,
            "win_rate": _r(sum(1 for x in lab if x == "W") / len(lab), 3) if lab else None,
            "stop_rate": _r(sum(st) / len(st), 3) if st else None}


def sub_rows(arm: list, out: str) -> dict:
    """prereg §1 always-printed sub-rows (no word)."""
    s = {"sub_1": _mini([r for r in arm if (entry_px(r) or 0) < SUB1], out),
         "ge_1": _mini([r for r in arm if (entry_px(r) or 0) >= SUB1], out)}
    if arm and arm[0]["cohort"] == "G":
        s["t_a_le0945"] = _mini([r for r in arm if r.get("t_bucket") == "a_le0945"], out)
        s["t_later"] = _mini([r for r in arm if r.get("t_bucket") != "a_le0945"], out)
        hi = [r for r in arm if f(r.get("fill_px")) and f(r.get("base_px")) and f(r["fill_px"]) / f(r["base_px"]) > 1.10]
        s["fill_gt_1_10_base"] = _mini(hi, out)
        pre = [r for r in arm if f(r.get("px_t")) and f(r.get("base_px")) and f(r["px_t"]) >= 1.15 * f(r["base_px"])]
        s["already_15pct_at_t"] = _mini(pre, out)
        s["without_already_15pct"] = _mini([r for r in arm if r not in pre], out)
    return s


def carry_block(base: list, rule: dict, out: str, base_exit: str, *, ctrl: Optional[list], draws: int) -> dict:
    rows = [r for r in base if f(r.get(out)) is not None and f(r.get(base_exit)) is not None]
    if not rows:
        return {"n": 0}
    d = np.array([f(r[out]) - f(r[base_exit]) for r in rows])
    dts = np.array([r["D"] for r in rows])
    sy = np.array([r["symbol"] for r in rows])
    b = boot_mean(d, dts, draws=draws)
    contrib = defaultdict(float)
    for v, s in zip(d.tolist(), sy.tolist()):
        contrib[s] += v
    top2 = sorted(contrib, key=lambda s: -contrib[s])[:2]
    keep = np.array([s not in top2 for s in sy.tolist()])
    bnet = np.array([f(r[base_exit]) for r in rows])
    res = {"n": int(d.size), "dates": len(set(dts.tolist())), "symbols": len(set(sy.tolist())),
           "mean": _r(d.mean()), "median": _r(float(np.median(d))), "sd": _r(float(d.std(ddof=1))) if d.size > 1 else None,
           "share_pos": _r(float(np.mean(d > 0)), 3), "ci_date": ci(b), "ci_symbol": ci(boot_mean(d, sy, draws=draws)),
           "p_date": pval(b), "top2_dropped": top2,
           "mean_drop_top2": _r(d[keep].mean()) if keep.any() else None,
           "median_drop_top2": _r(float(np.median(d[keep]))) if keep.any() else None,
           "base_exit_sd": _r(float(bnet.std(ddof=1))) if bnet.size > 1 else None,
           "mean_exit": _r(float(np.mean([f(r[out]) for r in rows]))),
           "mean_base_exit": _r(float(bnet.mean())),
           "median_exit": _r(float(np.median([f(r[out]) for r in rows]))),
           "median_base_exit": _r(float(np.median(bnet)))}
    if ctrl is None:
        res["control"] = "none"
    else:
        cr = [c for c in ctrl if f(c.get(out)) is not None and f(c.get(base_exit)) is not None]
        cd = np.array([f(c[out]) - f(c[base_exit]) for c in cr])
        res["control"] = {"n": int(cd.size), "mean": _r(cd.mean()) if cd.size else None,
                          "median": _r(float(np.median(cd))) if cd.size else None,
                          "ci_date": ci(boot_mean(cd, np.array([c["D"] for c in cr]), draws=draws)) if cd.size else None}
    return res


# ── words (prereg §2) ──────────────────────────────────────────────────────────────────────────────────────────────
def word_filter(arm: dict, pr: Optional[dict], tw: Optional[dict], p_holm: Optional[float], base_sd: Optional[float],
                coh: str) -> str:
    if (arm.get("n") or 0) < MIN_OOS_N or (arm.get("dates") or 0) < MIN_OOS_DATES:
        return "TOO SMALL"
    lo_own = (arm.get("ci_date") or [None])[0]
    cpr = (pr or {}).get("ci_date")
    edge = (arm["mean"] is not None and arm["mean"] > 0 and lo_own is not None and lo_own > 0
            and arm["median"] is not None and arm["median"] > 0 and cpr is not None and cpr[0] > 0
            and p_holm is not None and p_holm < ALPHA)
    if coh == "G":
        edge = edge and tw is not None and (tw.get("diff") or -1) > 0
    if edge:
        return "EDGE"
    if cpr is not None and cpr[1] < 0:
        return "INVERTED"
    if cpr is not None and base_sd and abs(pr["diff"]) <= NULL_SD_FRAC * base_sd and cpr[0] <= 0 <= cpr[1]:
        return "NULL"
    return "NOT SHOWN"


def word_carry(c: dict, p_holm: Optional[float]) -> str:
    if (c.get("n") or 0) < MIN_OOS_N or (c.get("dates") or 0) < MIN_OOS_DATES:
        return "TOO SMALL"
    cd = c.get("ci_date")
    if (c["mean"] > 0 and cd and cd[0] > 0 and c["median"] > 0 and p_holm is not None and p_holm < ALPHA
            and (c.get("mean_drop_top2") or -1) > 0 and (c.get("median_drop_top2") or -1) > 0):
        return "CARRY PAYS"
    if cd and cd[1] < 0:
        return "INVERTED"
    if cd and c.get("base_exit_sd") and abs(c["mean"]) <= NULL_SD_FRAC * c["base_exit_sd"] and cd[0] <= 0 <= cd[1]:
        return "NULL"
    return "NOT SHOWN"


def four_word(word: str, kind: str, mean: Optional[float], diff: Optional[float]) -> str:
    """The orchestrator's EDGE / LEAN / NULL / TOO_SMALL reading of the prereg word (mapping printed in results.md)."""
    if word in ("EDGE", "CARRY PAYS"):
        return "EDGE"
    if word == "TOO SMALL":
        return "TOO_SMALL"
    if word == "NOT SHOWN" and (mean or 0) > 0 and (diff if diff is not None else (mean or 0)) > 0:
        return "LEAN"
    return "NULL"


# ── the run ────────────────────────────────────────────────────────────────────────────────────────────────────────
def load_rows(out: Path) -> list:
    with open(out / "data" / "features.csv", newline="") as fh:
        return list(csv.DictReader(fh))


def run(out: Path, cache: Path, sfcache: Optional[Path], backend: Path, spec: Optional[Path], *,
        draws: int = BOOT_DRAWS, worlds: int = WORLDS, offline_enrich: bool = True, charts: bool = True,
        name: str = "results") -> dict:
    M.refuse_check()
    freeze = check_freeze(out, backend, spec)
    rows = load_rows(out)
    enr = enrich(out, cache, sfcache, rows) if offline_enrich else {"skipped": True}
    by = defaultdict(list)
    for r in rows:
        by[r["cohort"]].append(r)
    twins = {r["of"]: r for r in by["C1"]}
    lab = M._read(out / "data" / "labels.json")
    res = {"study": "apluspat rev 1 backtest", "seed": SEED, "draws": draws, "worlds": worlds, "freeze": freeze,
           "enrich": enr, "split": lab.get("split"), "rules": [], "descriptive": [], "baseline": {}}

    def sets(coh, split):
        allr = [r for r in by[coh] if r["sample"] == split]
        return {"clean": [r for r in allr if scale_clean(r)], "all": allr}

    # baseline arms (take every A+ / every 🎓 entry)
    for coh, outs in (("G", ("net_a", "net_b", "net_c", "net_d")), ("S", ("net_b", "net_c", "net_d"))):
        for split in ("IS", "OOS"):
            for rs, rr in sets(coh, split).items():
                for o in outs:
                    rws = [r for r in rr if f(r.get(o)) is not None]
                    res["baseline"][f"{coh}|{split}|{rs}|{o}"] = arm_stats(rws, o, "g_" + o.split("_")[1],
                                                                          r_of=r_getter(coh, o))
                    rws1 = [r for r in rws if (entry_px(r) or 0) < SUB1]
                    res["baseline"][f"{coh}|{split}|{rs}|{o}|sub_1"] = _mini(rws1, o)
    # S with the 8% stop applied to (b) (robustness, no word)
    from chart_maps.stockfessor import rules as SFR
    for split in ("IS", "OOS"):
        for rs, rr in sets("S", split).items():
            v = []
            for r in rr:
                nb, e = f(r.get("net_b")), f(r.get("entry_px_raw"))
                if nb is None or not e:
                    continue
                v.append(M.net_raw(e, e * (1 - SFR.SF_STOP_PCT / 100)) if truthy(r.get("stop_same")) else nb)
            res["baseline"][f"S|{split}|{rs}|net_b_with_8pct_stop"] = {
                "n": len(v), "mean": _r(float(np.mean(v))) if v else None,
                "median": _r(float(np.median(v))) if v else None}

    prim_p = []
    for rule in RULES:
        rec = {k: rule[k] for k in ("key", "n", "kind", "coh", "exit", "exit2", "gate", "defn")}
        for split in ("IS", "OOS"):
            for rs, rr in sets(rule["coh"], split).items():
                tw = twins if rule["coh"] == "G" else None
                if rule["kind"] == "filter":
                    rec[f"{split}|{rs}"] = filter_block(rr, rule, rule["exit"], twins=tw, draws=draws, worlds=worlds,
                                                        with_sub=(rs == "clean"))
                    if rule["exit2"]:
                        rec[f"{split}|{rs}|exit2"] = filter_block(rr, rule, rule["exit2"], twins=tw, draws=draws,
                                                                  worlds=worlds, with_sub=False)
                else:
                    if rule["coh"] == "G":             # the twins of the SAME paired units (filled, net_b and net_c)
                        units = {r["uid"] for r in rr if f(r.get("net_c")) is not None and f(r.get("net_b")) is not None}
                        ctrl = [t for u, t in twins.items() if u in units]
                    else:
                        ctrl = None              # S-ctrl carries no net_c (prereg §2: "none")
                    rec[f"{split}|{rs}"] = carry_block(rr, rule, "net_c", "net_b", ctrl=ctrl, draws=draws)
                    rec[f"{split}|{rs}|exit2"] = carry_block(rr, rule, "net_d", "net_b", ctrl=ctrl, draws=draws)
                    if rule["coh"] == "G" and rs == "clean":
                        for sk, r2 in (("within_rule1", RULES[0]), ("within_rule3", RULES[2])):
                            rec[f"{split}|{rs}|{sk}"] = carry_block([r for r in rr if r2["pred"](r)], rule, "net_c",
                                                                   "net_b", ctrl=None, draws=draws)
        o = rec["OOS|clean"]
        if rule["kind"] == "filter":
            p = (o.get("p_rand") or {}).get("p_date")
        else:
            p = o.get("p_date")
        prim_p.append(1.0 if p is None else p)
        res["rules"].append(rec)
    ph = holm(prim_p)
    for rec, p, h in zip(res["rules"], prim_p, ph):
        o = rec["OOS|clean"]
        rec["p_primary"], rec["p_holm"] = _r(p, 4), _r(h, 4)
        if rec["kind"] == "filter":
            bsd = (o["base"] or {}).get("sd")
            w = word_filter(o["arm"], o.get("p_rand"), o.get("p_twin"), h, bsd, rec["coh"])
            rec["word"] = w
            rec["word4"] = four_word(w, "filter", o["arm"].get("mean"), (o.get("p_rand") or {}).get("diff"))
        else:
            w = word_carry(o, h)
            rec["word"] = w
            rec["word4"] = four_word(w, "carry", o.get("mean"), None)
        if rec["gate"] == "§9 gate waived":
            rec["word_tag"] = "§9 gate waived"
    # descriptive rows (no word)
    for coh, nm, pred, out_ in DESCRIPTIVE:
        rr = {"key": nm, "coh": coh, "pred": pred, "exit": out_}
        for split in ("IS", "OOS"):
            cl = sets(coh, split)["clean"]
            b = filter_block(cl, rr, out_, twins=None, draws=min(draws, 2000), worlds=min(worlds, 200), with_sub=False)
            res["descriptive"].append({"cohort": coh, "row": nm, "split": split, "arm": b["arm"],
                                       "p_rand_diff": (b.get("p_rand") or {}).get("diff"),
                                       "p_rand_ci_date": (b.get("p_rand") or {}).get("ci_date")})
    res["deflation"] = {"look_count": LOOK_COUNT, "expected_chance_hits_at_95": round(LOOK_COUNT * 0.05),
                        "deflated_sharpe": "n/a (scripts.doji_sweep_study has none)"}
    bdir = out / "backtest"
    bdir.mkdir(parents=True, exist_ok=True)
    M._write(bdir / f"{name}.json", res)
    if name == "results":
        (bdir / "results.md").write_text(render_md(res))
        if charts:
            res_files = render_charts(out / "charts", res, rows)
            log.info("charts: %s", res_files)
    return res


# ── render ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _n(x, nd=2):
    return "n/a" if x is None else f"{x:+.{nd}f}"


def _c(c):
    return "n/a" if not c else f"[{c[0]:+.2f}, {c[1]:+.2f}]"


def _p(x):
    return "n/a" if x is None else f"{x:.0%}"


def render_md(res: dict) -> str:
    L = ["# A+ / 🎓 multi-day patterns — pre-registered backtest (apluspat rev 1)", "",
         "Research only. No gate, rule or threshold changed. Prereg frozen: "
         f"`prereg.md` sha256 `{res['freeze']['prereg_sha'][:16]}…`; every file in `prereg.sha256` re-checked "
         f"({len(res['freeze']['checked'])} files) before the run.",
         f"Script: `backend/scripts/aplus_multiday_backtest.py` · seed {res['seed']} · {res['draws']:,} cluster draws · "
         f"{res['worlds']:,} P-rand worlds. Net % per trade after costs (0.001 + $0.01/price per side, as-traded); "
         "[before costs] in brackets. Scoring set = scale-clean rows (prereg §1). CIs are 95% bootstrap, "
         "date-cluster AND symbol-cluster.", "",
         f"Enrichment parity (every net re-derived from its exit price vs features.csv): misses "
         f"{res['enrich'].get('parity_misses')}; C1 twins with a GG same-session walk: {res['enrich'].get('twin_net_a_n')}.",
         "", "## Results table (OOS, scale-clean, primary exit)", "",
         "| # | rule | exit | n / dates | mean net [gross] | median | mean R | win | stop | worst | date CI | sym CI | "
         "BASE mean | − BASE [date CI] | P-rand mean (rank) | − P-rand [date CI] | − P-twin [date CI] | p | Holm p | word | 4-word |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for rec in res["rules"]:
        o = rec["OOS|clean"]
        if rec["kind"] == "filter":
            a, b, pr, tw, db = o["arm"], o["base"], o.get("p_rand") or {}, o.get("p_twin") or {}, o.get("diff_base") or {}
            L.append(f"| {rec['n']} | {rec['key']} | {rec['exit']} | {a.get('n', 0)} / {a.get('dates', 0)} | "
                     f"{_n(a.get('mean'))} [{_n(a.get('mean_gross'))}] | {_n(a.get('median'))} | {_n(a.get('mean_R'), 3)} | "
                     f"{_p(a.get('win_rate'))} | {_p(a.get('stop_rate'))} | {_n(a.get('worst'))} | {_c(a.get('ci_date'))} | "
                     f"{_c(a.get('ci_symbol'))} | {_n(b.get('mean'))} | {_n(db.get('mean'))} {_c(db.get('ci_date'))} | "
                     f"{_n(pr.get('worlds_mean'))} ({pr.get('rank_pct', 'n/a')}) | {_n(pr.get('diff'))} {_c(pr.get('ci_date'))} | "
                     + (f"{_n(tw.get('diff'))} {_c(tw.get('ci_date'))} (n {tw.get('n_pairs', 0)})" if rec["coh"] == "G" else "none (owed)")
                     + f" | {rec['p_primary']} | {rec['p_holm']} | **{rec['word']}**"
                     + (f" ({rec['word_tag']})" if rec.get("word_tag") else "") + f" | {rec['word4']} |")
        else:
            L.append(f"| {rec['n']} | {rec['key']} | net_c − net_b | {o.get('n', 0)} / {o.get('dates', 0)} | "
                     f"{_n(o.get('mean'))} (net_c {_n(o.get('mean_exit'))} vs net_b {_n(o.get('mean_base_exit'))}) | "
                     f"{_n(o.get('median'))} | — | — | — | — | {_c(o.get('ci_date'))} | {_c(o.get('ci_symbol'))} | — | — | — | "
                     f"drop top-2 {o.get('top2_dropped')}: {_n(o.get('mean_drop_top2'))} / med {_n(o.get('median_drop_top2'))} | "
                     f"control {_ctrl(o.get('control'))} | {rec['p_primary']} | {rec['p_holm']} | **{rec['word']}** | {rec['word4']} |")
    L += ["", "Word rules (prereg §2, frozen): TOO SMALL = < 30 OOS trades or < 8 OOS dates. EDGE = own mean > 0 with "
          "date CI > 0 AND median > 0 AND (mean − P-rand) date CI > 0 AND Holm p < 0.05 AND (G) mean − P-twin > 0. "
          "INVERTED = (mean − P-rand) CI < 0 (carry: paired CI < 0). NULL = |mean − P-rand| ≤ 0.25 × BASE SD and CI "
          "spans 0. NOT SHOWN = the rest. \"Loses less than BASE\" is never an edge. Carry: CARRY PAYS needs mean and "
          "median > 0, CI > 0, Holm p < 0.05, survival after dropping the top-2 symbols, n ≥ 30.",
          "4-word mapping (asked by the orchestrator; not in the prereg): EDGE/CARRY PAYS → EDGE; TOO SMALL → "
          "TOO_SMALL; NOT SHOWN with own mean > 0 and − P-rand > 0 → LEAN; everything else (NULL, INVERTED, NOT SHOWN "
          "otherwise) → NULL.", "", "## IS → OOS (scale-clean, primary exit)", "",
          "| # | rule | IS n | IS mean | IS − P-rand [date CI] | OOS n | OOS mean | OOS − P-rand [date CI] | OOS sym CI (− P-rand) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for rec in res["rules"]:
        i, o = rec["IS|clean"], rec["OOS|clean"]
        if rec["kind"] == "filter":
            pi, po = i.get("p_rand") or {}, o.get("p_rand") or {}
            L.append(f"| {rec['n']} | {rec['key']} | {i['arm'].get('n', 0)} | {_n(i['arm'].get('mean'))} | "
                     f"{_n(pi.get('diff'))} {_c(pi.get('ci_date'))} | {o['arm'].get('n', 0)} | {_n(o['arm'].get('mean'))} | "
                     f"{_n(po.get('diff'))} {_c(po.get('ci_date'))} | {_c(po.get('ci_symbol'))} |")
        else:
            L.append(f"| {rec['n']} | {rec['key']} | {i.get('n', 0)} | {_n(i.get('mean'))} | {_c(i.get('ci_date'))} | "
                     f"{o.get('n', 0)} | {_n(o.get('mean'))} | {_c(o.get('ci_date'))} | {_c(o.get('ci_symbol'))} |")
    L += ["", "## BASE arms (take every A+ / every 🎓 entry)", "",
          "| arm | split | rows | exit | n / dates | mean net [gross] | median | win | stop | date CI | sym CI | sub-$1 n / mean |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in res["baseline"].items():
        parts = k.split("|")
        if len(parts) != 4 or "with_8pct" in k:
            continue
        s1 = res["baseline"].get(k + "|sub_1") or {}
        L.append(f"| {parts[0]} | {parts[1]} | {parts[2]} | {parts[3]} | {v.get('n', 0)} / {v.get('dates', 0)} | "
                 f"{_n(v.get('mean'))} [{_n(v.get('mean_gross'))}] | {_n(v.get('median'))} | {_p(v.get('win_rate'))} | "
                 f"{_p(v.get('stop_rate'))} | {_c(v.get('ci_date'))} | {_c(v.get('ci_symbol'))} | "
                 f"{s1.get('n', 0)} / {_n(s1.get('mean'))} |")
    for k, v in res["baseline"].items():
        if "with_8pct" in k:
            L.append(f"| S | {k.split('|')[1]} | {k.split('|')[2]} | net_b + 8% stop (robustness) | {v['n']} | "
                     f"{_n(v['mean'])} | {_n(v['median'])} | | | | | |")
    L += ["", "## Per rule detail (OOS; robustness rows carry no word)", ""]
    for rec in res["rules"]:
        L.append(f"### {rec['n']}. {rec['key']} — {rec['defn']} ({rec['gate']})")
        o = rec["OOS|clean"]
        if rec["kind"] == "filter":
            for tag in ("OOS|all", "OOS|clean|exit2", "OOS|all|exit2"):
                x = rec.get(tag)
                if not x:
                    continue
                a, pr = x["arm"], x.get("p_rand") or {}
                ex = rec["exit2"] if "exit2" in tag else rec["exit"]
                L.append(f"- {tag} ({ex}): n {a.get('n', 0)} / {a.get('dates', 0)} dates, mean {_n(a.get('mean'))} "
                         f"[{_n(a.get('mean_gross'))}], median {_n(a.get('median'))}, stop {_p(a.get('stop_rate'))}, "
                         f"− P-rand {_n(pr.get('diff'))} {_c(pr.get('ci_date'))}")
            bc = o.get("before_costs") or {}
            if bc:
                L.append(f"- BEFORE costs: − BASE {_n(bc.get('diff_base'))}, − P-rand {_n(bc.get('diff_prand'))} "
                         f"{_c(bc.get('diff_prand_ci_date'))} (the after-costs − P-rand is {_n((o.get('p_rand') or {}).get('diff'))})")
            s = o.get("sub") or {}
            if s:
                L.append("- sub-rows (clean, primary): " + "; ".join(
                    f"{k} n {v['n']} mean {_n(v['mean'])} med {_n(v['median'])} win {_p(v['win_rate'])} stop {_p(v['stop_rate'])}"
                    for k, v in s.items()))
            if rec["coh"] == "G":
                t = o.get("twin_own_cut") or {}
                L.append(f"- the same cut on the C1 twins' own features: all twins n {t.get('n_all')} mean "
                         f"{_n(t.get('mean_all'))}; passing n {t.get('n_cut')} mean {_n(t.get('mean_cut'))} "
                         f"median {_n(t.get('median_cut'))}")
            L.append(f"- max adverse: worst trade {_n(o['arm'].get('worst'))}, worst MAE-before-MFE "
                     f"{_n(o['arm'].get('worst_mae_pre_mfe'))}, max drawdown of the summed % {_n(o['arm'].get('max_dd_sum_pct'))}; "
                     f"P-rand worlds 2.5–97.5%: {(o.get('p_rand') or {}).get('worlds_p2_5_97_5')}; dates where the "
                     f"rule took every BASE trade: {(o.get('p_rand') or {}).get('dates_all_taken')}")
        else:
            for tag in ("OOS|all", "OOS|clean|exit2", "OOS|clean|within_rule1", "OOS|clean|within_rule3"):
                x = rec.get(tag)
                if not x or not x.get("n"):
                    continue
                L.append(f"- {tag}: n {x['n']}, mean {_n(x['mean'])}, median {_n(x['median'])}, date CI "
                         f"{_c(x.get('ci_date'))}, control {_ctrl(x.get('control'))}")
        L.append("")
    L += ["## Descriptive rows (rejected forks / tags, prereg §5; no word)", "",
          "| cohort | row | split | n / dates | mean | median | − P-rand [date CI] |", "|---|---|---|---|---|---|---|"]
    for d in res["descriptive"]:
        a = d["arm"]
        L.append(f"| {d['cohort']} | {d['row']} | {d['split']} | {a.get('n', 0)} / {a.get('dates', 0)} | {_n(a.get('mean'))} | "
                 f"{_n(a.get('median'))} | {_n(d['p_rand_diff'])} {_c(d['p_rand_ci_date'])} |")
    L += ["", f"Deflation note: about {res['deflation']['look_count']} looks across the study, so about "
          f"{res['deflation']['expected_chance_hits_at_95']} chance 'CI excludes 0' cells are expected. Deflated "
          f"Sharpe: {res['deflation']['deflated_sharpe']}.",
          "Caveats: net_b / net_c / net_d are close-to-close from the entry with NO stop (as frozen in features.csv); "
          "net_a is the stored GG same-session grade (+1R target / card stop / close mark), and halt-through-stop "
          "fills are not modelled (optimistic). G OOS units from 12-10 on sit under the live $0.50 floor. S OOS is "
          "fresh for the features, not for the SF base rate. S has no twin placebo (owed). S has about one unit per date, so "
          "the per-date P-rand is near-degenerate for S: on a date where the rule takes the only BASE trade the "
          "difference is 0 by construction (the per-rule 'dates where the rule took every BASE trade' count says how "
          "often). The P-twin for G is the C1 scanner twin entered at the same minute with the A+'s R% transplanted and "
          "walked with GG's same-session math (+1R / stop / close mark); the carry control is the twins of the same "
          "paired units.", ""]
    return "\n".join(L)


def _ctrl(c):
    if c in (None, "none"):
        return "none"
    return f"n {c.get('n')} mean {_n(c.get('mean'))} med {_n(c.get('median'))} {_c(c.get('ci_date'))}"


def render_charts(cdir: Path, res: dict, rows: list) -> list:
    plt = M._plt()
    files: list = []
    by = defaultdict(list)
    for r in rows:
        by[r["cohort"]].append(r)
    BLUE, ORANGE, GREEN, GREY = "#0072B2", "#D55E00", "#009E73", "#999999"
    foot = "scripts/aplus_multiday_backtest.py · apluspat rev 1 · pre-registered backtest · scale-clean rows"
    # equity curve per rule, IS vs OOS
    for rule in RULES:
        rr = [r for r in by[rule["coh"]] if scale_clean(r)]
        if rule["kind"] == "filter":
            base = [r for r in rr if f(r.get(rule["exit"])) is not None]
            md = defaultdict(list)
            for r in base:
                md[(r["sample"], r["D"])].append(f(r[rule["exit"]]))
            arm = sorted([r for r in base if rule["pred"](r)], key=lambda r: (r["D"], r.get("t_star") or ""))
            y = [f(r[rule["exit"]]) for r in arm]
            yp = [float(np.mean(md[(r["sample"], r["D"])])) for r in arm]
            lab_r, lab_p = f"rule trades ({rule['exit']})", "P-rand expected (same dates)"
        else:
            arm = sorted([r for r in rr if f(r.get("net_c")) is not None and f(r.get("net_b")) is not None],
                         key=lambda r: (r["D"], r.get("t_star") or ""))
            y = [f(r["net_c"]) for r in arm]
            yp = [f(r["net_b"]) for r in arm]
            lab_r, lab_p = "carry to D+1 close (net_c)", "flat at D close (net_b)"
        fig, ax = plt.subplots(figsize=(9, 4.2))
        if arm:
            x = np.arange(1, len(arm) + 1)
            ax.plot(x, np.cumsum(y), color=BLUE, lw=1.8, label=lab_r)
            ax.plot(x, np.cumsum(yp), color=GREY, lw=1.4, ls="--", label=lab_p)
            n_is = sum(1 for r in arm if r["sample"] == "IS")
            ax.axvspan(n_is + 0.5, len(arm) + 0.5, color=ORANGE, alpha=0.08, lw=0)
            ax.axvline(n_is + 0.5, color=ORANGE, lw=1)
            ax.text(n_is + 0.8, ax.get_ylim()[1], " OOS →", color=ORANGE, va="top", fontsize=8)
        ax.axhline(0, color="#333333", lw=0.6)
        rec = next(x for x in res["rules"] if x["key"] == rule["key"])
        ax.set_title(f"{rule['n']}. {rule['key']} — {rule['defn']}  ·  OOS word: {rec['word']}", fontsize=9, loc="left")
        ax.set_xlabel("trade # (date order; IS then OOS)")
        ax.set_ylabel("cumulative net % per trade (sum, after costs)")
        ax.legend(fontsize=7, frameon=False, loc="lower left")
        ax.spines[["top", "right"]].set_visible(False)
        fig.text(0.01, 0.005, foot, fontsize=6, color="#666666")
        p = cdir / f"bt_equity_{rule['n']}_{rule['key'].replace('-', '_').lower()}.png"
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        files.append(p.name)
    # expectancy with CI bars vs placebo (filter rules) and the paired carry (carry rules)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
    for ax, split in zip(axes, ("IS", "OOS")):
        ys = []
        for i, rec in enumerate(res["rules"]):
            o = rec[f"{split}|clean"]
            if rec["kind"] == "filter":
                a, pr = o["arm"], o.get("p_rand") or {}
                m, c = a.get("mean"), a.get("ci_date")
                if m is not None:
                    ax.errorbar(m, i, xerr=[[m - c[0]], [c[1] - m]] if c else None, fmt="o", color=BLUE, capsize=3,
                                label="rule mean net [date CI]" if i == 0 else None)
                if pr.get("worlds_mean") is not None:
                    lo, hi = pr["worlds_p2_5_97_5"]
                    ax.plot([lo, hi], [i - 0.25, i - 0.25], color=GREY, lw=3, alpha=0.6,
                            label="P-rand worlds 2.5–97.5%" if i == 0 else None)
                    ax.plot(pr["worlds_mean"], i - 0.25, "|", color="#333333", ms=10)
                tw = o.get("p_twin") or {}
                if tw.get("twin_mean") is not None:
                    ax.plot(tw["twin_mean"], i + 0.25, "D", color=GREEN, ms=5,
                            label="P-twin mean (C1)" if i == 0 else None)
                lbl = None
            else:
                m, c = o.get("mean"), o.get("ci_date")
                if m is not None:
                    ax.errorbar(m, i, xerr=[[m - c[0]], [c[1] - m]] if c else None, fmt="s", color=ORANGE, capsize=3,
                                label="carry: net_c − net_b [date CI]" if rec["n"] == 7 else None)
                lbl = None
            nn = [(rec[f"{sp}|clean"]["arm"] if rec["kind"] == "filter" else rec[f"{sp}|clean"]).get("n", 0)
                  for sp in ("IS", "OOS")]
            ys.append(f"{rec['n']}. {rec['key']} (n IS {nn[0]} / OOS {nn[1]})")
        ax.axvline(0, color="#333333", lw=0.8)
        ax.set_yticks(range(len(ys)))
        ax.set_yticklabels(ys, fontsize=8)
        ax.invert_yaxis()
        ax.set_title(f"{split} · scale-clean · net % per trade after costs", fontsize=10, loc="left")
        ax.set_xlabel("net % per trade")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(1.05, -0.12), ncol=4)
    fig.text(0.01, 0.005, foot, fontsize=6, color="#666666")
    p = cdir / "bt_expectancy_ci_vs_placebo.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    files.append(p.name)
    # mean − P-rand forest, IS vs OOS, with Holm p
    fig, ax = plt.subplots(figsize=(9, 4.5))
    labels = []
    for i, rec in enumerate([r for r in res["rules"] if r["kind"] == "filter"]):
        for j, (split, col) in enumerate((("IS", GREY), ("OOS", BLUE))):
            pr = rec[f"{split}|clean"].get("p_rand") or {}
            d, c = pr.get("diff"), pr.get("ci_date")
            if d is None:
                continue
            ax.errorbar(d, i + (j - 0.5) * 0.3, xerr=[[d - c[0]], [c[1] - d]] if c else None, fmt="o", color=col,
                        capsize=3, label=split if i == 0 else None)
        labels.append(f"{rec['n']}. {rec['key']} · OOS {rec['word']} · Holm p {rec['p_holm']}")
    ax.axvline(0, color="#333333", lw=0.8)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("rule mean − P-rand mean (net %, date-cluster 95% CI)")
    ax.set_title("Does the filter beat taking the same number of trades at random on the same dates?", fontsize=10,
                 loc="left")
    ax.legend(fontsize=7, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.01, 0.005, foot, fontsize=6, color="#666666")
    p = cdir / "bt_diff_vs_prand.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    files.append(p.name)
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("backtest", "rerun"))
    ap.add_argument("--out", default="/out")
    ap.add_argument("--cache", default="/cache")
    ap.add_argument("--sfcache", default="/sfcache")
    ap.add_argument("--backend", default="/app")
    ap.add_argument("--spec", default="")
    ap.add_argument("--draws", type=int, default=BOOT_DRAWS)
    ap.add_argument("--worlds", type=int, default=WORLDS)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    out = Path(a.out)
    t0 = time.monotonic()
    try:
        name = "results" if a.stage == "backtest" else "results_rerun"
        run(out, Path(a.cache), Path(a.sfcache) if a.sfcache else None, Path(a.backend),
            Path(a.spec) if a.spec else None, draws=a.draws, worlds=a.worlds, name=name)
        if a.stage == "rerun":
            p1, p2 = out / "backtest" / "results.json", out / "backtest" / "results_rerun.json"
            same = p1.exists() and p1.read_bytes() == p2.read_bytes()
            log.info("rerun byte-identical: %s", same)
            if not same:
                return 4
    except (Refused, M.Refused) as exc:
        log.error("REFUSED: %s", exc)
        return 2
    log.info("done in %.0fs", time.monotonic() - t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
