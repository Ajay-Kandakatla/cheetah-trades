"""BNF (Takashi Kotegawa) 25-day deviation reversal — QUICK backtest, daily bars. The shipped, re-runnable port of
eod-audits/research/2026-12-09_bnf_25dma_quick/ (bnf.py + checks.py + diff.py + dump.py) for the 🇯🇵 BNF dip tab.

THE RULES, verbatim from bnf.py:1-12 (fixed BEFORE any outcome, from the video's own four steps, Ajay 2026-12-09 paste):
 1. Close at least DEV below its 25-day SMA (primary 20%; 15% / 25% / 30% reported).
 2. Signal candle that day: volume >= VOLX x its 20-day average (primary 2.0; 1.5 reported) AND lower wick
    (min(open,close) - low) >= WICK of the day's range (primary 0.5; 0.4 reported). Buy at that day's close.
 3. Stop = the signal day's low. A later day with low <= stop exits at min(open, stop) (gap-through honoured).
 4. Target = the 25-day SMA as of the prior close; a day with high >= it exits at max(open, target).
    Not hit in MAXH=20 sessions -> exit at that close. Same-day stop and target -> stop (worst case).
One open position per symbol. Cost 0.2% round trip. Universe = today's liquid scan names, 2 years of daily bars
(SURVIVORSHIP: delisted names are missing, which flatters any buy-the-crash rule).
PLACEBOS: (A) same deviation day, NO signal candle (stop = that day's low, same exits) -> does the candle add anything?
(matched) the same dip with no candle, the stop width drawn from the signals' own stop widths.

THE DETECTOR is imported (chart_maps.bnf_dip, the tab's own engine): this file computes no average itself and drops no
row. The calendar helpers and the scan read come from chart_maps.bnf_dip_tab (BT).

FOUR DIFFERENCES from the 12-09 scripts:
  * 12-09 removed every row with no average (pandas dropna) and then walked positions, so the bars either side of a
    removed stretch became neighbours. Here no row is removed: `usable` is a MASK, and a trade walks the true next bar.
  * 12-09 read a zero prior average volume as an infinite ratio, which passes ">= 2". Here it is unknown, never a
    signal (the detector's guard; a zero-range or inverted day likewise has no wick).
  * 12-09 read the frames as cached. Here every frame goes through the tab's clean_frame first (finite close > 0),
    so the tab and the study see one population.
  * 12-09 used raw length >= 85 bars in the checks and 60 prepped rows in the run. Here `eligible` (60 usable
    sessions) is the one rule for both.

NEW in the port (2026-12-10): ONE generator for placebo draws 1-4 in the 12-09 order, with draw 4's own line printed
(the 12-09 diff line was made against a fourth, unprinted draw); `many_draws` over MATCH_SEED_N fresh generators; a
path check that marks every trade whose path crosses a missing session (the house calendar starts at BT.calendar_from();
an earlier path is "not checked").

FIXED 2026-12-10 (re-run audit): the many-draw block is ALSO computed on the clean trades only (exit on consecutive
sessions) — the full set holds a trade whose fill across a missing session is unknown — and written as
`multi_seed_clean`; the placebo side is the same draw per seed (the same stop widths), only the BNF side drops the
crossing trades. And a frame the tab holds out as "suspect" (FAL._suspect, the tab's own rule, read by
BT.read_one) is skipped here too and counted (`suspect_skipped_n`).

RUN IT in a THROWAWAY container only — never in the live api / cron containers, never 09:30–16:00 ET (refused):

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e SEPA_UNIVERSE_MODE=full -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -v <tree>/backend:/app:ro -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro \\
      -v <outdir>:/out -w /app cheetah-api:latest \\
      python -m scripts.bnf_25dma_quick_study --dump /out/daily.pkl
    ... python -m scripts.bnf_25dma_quick_study --frames /out/daily.pkl --end YYYY-MM-DD \\
          --out /out/bnf_25dma_rerun_results.txt --json /out/bnf_25dma_rerun.json

The 12-09 artefact is parsed (never typed) into scripts/bnf_25dma_measured.json with:

    python -m scripts.bnf_25dma_quick_study --from-results scripts/bnf_25dma_quick_results_2026_12_09.txt \\
      --json scripts/bnf_25dma_measured.json
"""
from __future__ import annotations

import argparse
import ast
import json
import pickle
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from chart_maps import bnf_dip as BD
from chart_maps import bnf_dip_tab as BT
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT

ET = ZoneInfo("America/New_York")

COST, MAX_HOLD, MIN_ROWS = 0.002, 20, 60            # bnf.py:15, :48 — study harness, not tab rules
BOOT_DRAWS, BOOT_SEED = 1000, 3                     # bnf.py:64-65
MATCH_SEED, DIFF_DRAWS, DIFF_SEED = 9, 2000, 21     # checks.py:12, diff.py:5, :9
MATCH_SEED_N = 20                                   # study harness — MINE, new 2026-12-10: draws in the many-draw block
MATCH_SEEDS = tuple(range(MATCH_SEED, MATCH_SEED + MATCH_SEED_N))
VARIANTS = ((0.20, 2.0, 0.5), (0.15, 2.0, 0.5), (0.25, 2.0, 0.5), (0.30, 2.0, 0.5), (0.20, 1.5, 0.4))   # bnf.py:79
PRIMARY = VARIANTS[0]
LOOSE = VARIANTS[-1]
LINE_MIN_N = 5                                      # bnf.py:70 — `line` prints no average under 5 trades
TOP_K = (5, 10)                                     # checks.py:31-32
SCRIPT_PATH = "backend/scripts/bnf_25dma_quick_study.py"
COLS = ["sym", "d", "ret", "R", "why", "held", "hole"]

# The 12-09 run's facts that are NOT in its results text — from its README (eod-audits/research/
# 2026-12-09_bnf_25dma_quick/README.md:2-3) and the ask. Passed as `run_facts` for the 12-09 artefact only.
RUN_2026_12_09 = {
    "study": "bnf_25dma_quick_2026_12_09", "verdict": "lead", "run_date": "2026-12-09",
    "ask": "can you back test this strategey",
    "results": "backend/scripts/bnf_25dma_quick_results_2026_12_09.txt",
    "universe_n": 2096,                      # README.md:3 "2,096 names from today's liquid scan universe"
    "universe_source": "README — the frames read and the names with 60+ usable sessions were not saved",
    "years_max": 2,                          # README.md:3 "2 years (12-2024 → 12-2026)"
}
RERUN_FACTS = {"study": "bnf_25dma_quick_rerun", "verdict": None, "universe_source": "the dump"}


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
def _now_et() -> datetime:
    return datetime.now(ET)


def _refused() -> bool:
    from scripts.gajjala_study import refused_window
    return bool(refused_window(_now_et()))


def dump(out_path) -> dict:
    """dump.py: the latest scan's rows -> cached frames (a find, never a fetch) -> pickle {"frames", "universe_n"}."""
    scan = OT._scan_source()  # preserve the old SEPA study population; the BNF display universe is wider
    rows_by_sym, _skipped, _meta = OT.scan_universe(scan)
    syms = sorted(rows_by_sym)
    frames: dict = {}
    for i in range(0, len(syms), OT.FRAMES_CHUNK):
        frames.update(OT._frames_source(syms[i:i + OT.FRAMES_CHUNK]) or {})
    obj = {"frames": frames, "universe_n": len(syms)}
    with open(out_path, "wb") as fh:
        pickle.dump(obj, fh)
    print("scan syms", len(syms), "frames", len(frames))
    return obj


def cut_to(frames: dict, end: Optional[date]) -> dict:
    """Every frame cut to bars dated <= `end` (None -> unchanged)."""
    if end is None:
        return dict(frames)
    out = {}
    for s, f in frames.items():
        if f is None or len(f) == 0:
            out[s] = f
            continue
        keep = np.array([d <= end for d in BT.bar_dates(f)], dtype=bool)
        out[s] = f[keep]
    return out


def prep(f):
    """OT.clean_frame(f) -> BD.prep(...). NO row dropped. None when no clean row."""
    g = OT.clean_frame(f)
    return None if g is None else BD.prep(g)


def usable(p) -> np.ndarray:
    """The rows bnf.py:27 kept (an average price and an average volume), as a MASK."""
    return np.isfinite(p["sma"].to_numpy(float)) & np.isfinite(p["av20"].to_numpy(float))


def eligible(p) -> bool:
    """bnf.py:48 — one rule for the run AND the checks."""
    return p is not None and int(usable(p).sum()) >= MIN_ROWS


def suspect(f) -> Optional[dict]:
    """The tab's own suspect rule — FAL._suspect on the clean frame, as BT.read_one reads it. None = not suspect."""
    g = OT.clean_frame(f) if f is not None and len(f) else None
    return None if g is None else FAL._suspect(g)


def split_frames(frames: dict) -> tuple:
    """(eligible prepped frames, [(sym, date of the impossible move)] for every suspect frame skipped)."""
    out, skipped = {}, []
    for s, f in frames.items():
        pair = suspect(f)
        if pair is not None:
            skipped.append((str(s), str(pair["date"])))
            continue
        p = prep(f) if f is not None and len(f) else None
        if eligible(p):
            out[s] = p
    return out, sorted(skipped)


def prepped_all(frames: dict) -> dict:
    return split_frames(frames)[0]


# ---------------------------------------------------------------------------
# one trade (bnf.py:29-42)
# ---------------------------------------------------------------------------
def _fin(x) -> bool:
    try:
        return bool(np.isfinite(float(x)))
    except (TypeError, ValueError):
        return False


def trade(f, i, stop, tgt_fixed=None):
    """(ret, R, why, held) or None. Also None when a bar it reads, or its exit price, is not finite."""
    e = f["close"].iat[i]
    if not (_fin(e) and _fin(stop) and e > stop > 0):
        return None
    O, H, L, C, S = (f[k].to_numpy(float) for k in ("open", "high", "low", "close", "sma"))
    n = len(f)
    for j in range(i + 1, min(i + 1 + MAX_HOLD, n)):
        tgt = tgt_fixed if tgt_fixed else S[j - 1]
        if not (_fin(L[j]) and _fin(O[j]) and _fin(H[j]) and _fin(tgt)):
            return None
        if L[j] <= stop:
            x, why = min(O[j], stop), "stop"
        elif tgt > e and H[j] >= tgt:
            x, why = max(O[j], tgt), "target"
        else:
            continue
        if not _fin(x):
            return None
        return x / e - 1 - COST, (x - e) / (e - stop), why, j - i
    if i + MAX_HOLD < n:
        x = C[i + MAX_HOLD]
        if not _fin(x):
            return None
        return x / e - 1 - COST, (x - e) / (e - stop), "time", MAX_HOLD
    return None


def path_dates(p, i, held) -> list:
    """The bar dates from the signal bar to the exit bar, inclusive."""
    return BT.bar_dates(p.iloc[i:i + int(held) + 1])


def _hole(p, i, held) -> Optional[bool]:
    cs = BT.consecutive_sessions(path_dates(p, i, held))
    return None if cs is None else (cs is False)


# ---------------------------------------------------------------------------
# the run (bnf.py:44-61) — usable rows only, masks from the detector
# ---------------------------------------------------------------------------
def run(frames, dev, volx, wick, prepped: Optional[dict] = None):
    P = prepped if prepped is not None else prepped_all(frames)
    ev, pa = [], []
    for sym, p in P.items():
        busy_e = busy_p = -1
        u = usable(p)
        dip = BD.dip_mask(p, dev).to_numpy(bool)
        sig = BD.signal_mask(p, dev, volx, wick).to_numpy(bool)
        Lo = p["low"].to_numpy(float)
        for i in range(len(p) - 1):
            if not u[i] or not dip[i]:
                continue
            if sig[i] and i > busy_e:
                r = trade(p, i, Lo[i])
                if r:
                    ev.append((sym, p.index[i], *r, _hole(p, i, r[3])))
                    busy_e = i + r[3]
            elif not sig[i] and i > busy_p:
                r = trade(p, i, Lo[i])
                if r:
                    pa.append((sym, p.index[i], *r, None))
                    busy_p = i + r[3]
    return pd.DataFrame(ev, columns=COLS), pd.DataFrame(pa, columns=COLS)


def boot(df, col, key):
    g = df.groupby(key)[col]
    s = g.sum()
    n = g.size()
    ks = s.index.values
    rng = np.random.default_rng(BOOT_SEED)
    bs = []
    for _ in range(BOOT_DRAWS):
        p = rng.choice(len(ks), len(ks))
        bs.append(s.values[p].sum() / n.values[p].sum())
    return np.percentile(bs, [2.5, 97.5])


def line(df, name) -> str:
    """bnf.py:69-76 — the SAME format string."""
    if len(df) < LINE_MIN_N:
        return f"  {name:34} n={len(df)}"
    df = df.copy()
    df["wk"] = pd.to_datetime(df["d"]).dt.to_period("W").astype(str)
    lo, hi = boot(df, "ret", "wk")
    w = df["why"].value_counts(normalize=True)
    return (f"  {name:34} n={len(df):5} names={df.sym.nunique():4} weeks={df.wk.nunique():3} "
            f"avg/trade={100*df.ret.mean():+.2f}% "
            f"[week-clustered {100*lo:+.2f},{100*hi:+.2f}] median={100*df.ret.median():+.2f}% "
            f"won={100*(df.ret>0).mean():.0f}% "
            f"target={100*w.get('target',0):.0f}% stop={100*w.get('stop',0):.0f}% time={100*w.get('time',0):.0f}% "
            f"R={df.R.mean():+.2f} held={df.held.mean():.1f}d")


# ---------------------------------------------------------------------------
# checks (checks.py) and the diff (diff.py)
# ---------------------------------------------------------------------------
def signal_risk(prepped: dict, ev) -> list:
    """checks.py:7-8 — each signal's stop distance, 1 - low / close on its own bar."""
    out = []
    for s, d in zip(ev.sym, ev.d):
        p = prepped[s]
        i = p.index.get_loc(d)
        out.append(1 - p["low"].iat[i] / p["close"].iat[i])
    return out


def placebo_matched(prepped, risk, kind, rng):
    """checks.py:13-26 — the same dip with no signal candle, the stop width drawn from `risk`. `rng` is an ARGUMENT."""
    dev, vm, wk = PRIMARY
    out = []
    for s, p in prepped.items():
        u = usable(p)
        dip = BD.dip_mask(p, dev).to_numpy(bool)
        V, W = p["volx"].to_numpy(float), p["wick"].to_numpy(float)
        busy = -1
        for i in range(len(p) - 1):
            if not u[i] or not dip[i] or i <= busy:
                continue
            v_ok, w_ok = bool(V[i] >= vm), bool(W[i] >= wk)
            if v_ok and w_ok:
                continue
            if kind == "volume_only" and not v_ok:
                continue
            if kind == "wick_only" and not w_ok:
                continue
            rk = risk[rng.integers(len(risk))]
            r = trade(p, i, p["close"].iat[i] * (1 - rk))
            if r:
                out.append((s, p.index[i], *r, None))
                busy = i + r[3]
    return pd.DataFrame(out, columns=COLS)


def diff_ci(ev, placebo) -> tuple:
    """diff.py:4-12 -> (diff, lo, hi) as fractions."""
    ev = ev.copy()
    pl = placebo.copy()
    for df in (ev, pl):
        df["wk"] = pd.to_datetime(df.d).dt.to_period("W").astype(str)
    wks = sorted(set(ev.wk) | set(pl.wk))
    rng = np.random.default_rng(DIFF_SEED)
    es = ev.groupby("wk").ret.sum().reindex(wks, fill_value=0)
    en = ev.groupby("wk").size().reindex(wks, fill_value=0)
    ps = pl.groupby("wk").ret.sum().reindex(wks, fill_value=0)
    pn = pl.groupby("wk").size().reindex(wks, fill_value=0)
    bs = []
    for _ in range(DIFF_DRAWS):
        p = rng.choice(len(wks), len(wks))
        bs.append(es.values[p].sum() / max(en.values[p].sum(), 1) - ps.values[p].sum() / max(pn.values[p].sum(), 1))
    return float(ev.ret.mean() - pl.ret.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def diff_line(ev, placebo) -> str:
    d, lo, hi = diff_ci(ev, placebo)
    return (f"BNF − matched placebo = {100*d:+.2f}% per trade, week-clustered 95% "
            f"[{100*lo:+.2f}, {100*hi:+.2f}]")


def many_draws(prepped, ev, risk) -> dict:
    """Per seed in MATCH_SEEDS: a FRESH default_rng(seed), ONE "any" draw, its diff and its diff_ci."""
    diffs, above = [], 0
    for seed in MATCH_SEEDS:
        rng = np.random.default_rng(seed)
        pl = placebo_matched(prepped, risk, "any", rng)
        d, lo, _hi = diff_ci(ev, pl)
        diffs.append(d)
        above += int(lo > 0)
    return {"seeds": len(MATCH_SEEDS), "first_seed": MATCH_SEEDS[0], "last_seed": MATCH_SEEDS[-1], "diffs": diffs,
            "mean": float(np.mean(diffs)), "min": float(np.min(diffs)), "max": float(np.max(diffs)),
            "above_zero": above}


# ---------------------------------------------------------------------------
# the report — one pass, nothing printed twice
# ---------------------------------------------------------------------------
L_SIG = "BNF signal (wick + volume)"
L_PLA = "placebo A: same dip, no signal candle"
L_H1, L_H2 = "  BNF first half of dates", "  BNF second half of dates"
L_PH1, L_PH2 = "  placebo A first half", "  placebo A second half"
L_MATCH = "placebo, same dip, stop width matched to signals, {kind}"
L_REF = "BNF signal (for reference)"
L_MINUS = "BNF minus its {k} best trades"
L_APR = "BNF without April 2025 (tariff crash)"
L_PX5 = "BNF, names priced >= $5 today"
L_DRAW4 = "placebo, stop width matched, any — draw 4 (the diff line's own)"
L_CLEAN = "BNF signal, exit on consecutive sessions"
L_HOLE = "BNF signal, exit across a missing session"
L_MD_CLEAN = "exit on consecutive sessions only"


def _hole_is(h, want) -> bool:
    """`hole` is True / False / None; a bool column hands back numpy bools, so compare by value, never identity."""
    unknown = h is None or (isinstance(h, float) and h != h)
    if want is None:
        return unknown
    return (not unknown) and bool(h) == want


def _header_line(name_dev, volx, wick) -> str:
    return (f"\n=== {int(round(name_dev*100))}% under SMA25 · volume >= {volx}x · lower wick >= "
            f"{int(round(wick*100))}% of range")


def report(frames, facts) -> str:
    facts = facts or {}
    P, skipped = split_frames(frames)
    out = [f"# run {facts.get('run_date')} end {facts.get('end')} universe={facts.get('universe_n')} "
           f"frames={sum(1 for f in frames.values() if f is not None and len(f))} eligible={len(P)} "
           f"min_rows={MIN_ROWS}"]
    out.append(f"suspect frames skipped: n={len(skipped)} {[list(x) for x in skipped]}")
    ev20 = pa20 = None
    for dev, volx, wick in VARIANTS:
        ev, pa = run(frames, dev, volx, wick, prepped=P)
        out.append(_header_line(dev, volx, wick))
        out.append(line(ev, L_SIG))
        out.append(line(pa, L_PLA))
        if (dev, volx, wick) == PRIMARY:
            ev20, pa20 = ev, pa
            if len(ev):
                cut = sorted(ev.d)[len(ev) // 2]
                out.append(line(ev[ev.d < cut], L_H1))
                out.append(line(ev[ev.d >= cut], L_H2))
                out.append(line(pa[pa.d < cut], L_PH1) if len(pa) else line(pa, L_PH1))
                out.append(line(pa[pa.d >= cut], L_PH2) if len(pa) else line(pa, L_PH2))
                mo = pd.to_datetime(ev.d).dt.to_period("M").astype(str)
                by = ev.assign(mo=mo).groupby("mo").ret.agg(["size", "mean"])
                by = by.assign(mean=lambda x: (100 * x["mean"]).round(1))
                out.append(f"  BNF trades by month: {by.to_dict('index')}")
    ev = ev20
    # checks — ONE generator for draws 1-4, in the 12-09 order
    risk = signal_risk(P, ev) if len(ev) else []
    if risk:
        out.append(f"signal stop distance: median {100*float(np.median(risk)):.1f}%  "
                   f"p25 {100*np.percentile(risk, 25):.1f}%  p75 {100*np.percentile(risk, 75):.1f}%")
    rng = np.random.default_rng(MATCH_SEED)
    draws = {}
    for kind in ("any", "volume_only", "wick_only"):
        draws[kind] = placebo_matched(P, risk, kind, rng) if risk else pd.DataFrame(columns=COLS)
        out.append(line(draws[kind], L_MATCH.format(kind=kind)))
    out.append(line(ev, L_REF))
    e2 = ev.sort_values("ret")
    for k in TOP_K:
        out.append(line(e2.iloc[:-k] if len(e2) > k else e2.iloc[:0], L_MINUS.format(k=k)))
    mo = pd.to_datetime(ev.d).dt.to_period("M").astype(str) if len(ev) else pd.Series([], dtype=str)
    out.append(line(ev[mo != "2025-04"] if len(ev) else ev, L_APR))
    out.append(line(ev[ev.sym.map(lambda s: P[s]["close"].iloc[-1]) >= 5] if len(ev) else ev, L_PX5))
    out.append(f"top 10 trades: {[(s, str(d)[:10], round(100*r, 1)) for s, d, r in e2[['sym', 'd', 'ret']].tail(10).values]}")
    # the 12-09 diff line, reproduced as it was made: draw 4 on the SAME generator
    draw4 = placebo_matched(P, risk, "any", rng) if risk else pd.DataFrame(columns=COLS)
    if len(ev) and len(draw4):
        out.append(diff_line(ev, draw4))
    out.append(line(draw4, L_DRAW4))
    # path check
    holes = list(ev["hole"]) if len(ev) else []
    clean = ev[[_hole_is(h, False) for h in holes]] if len(ev) else ev
    crossed = ev[[_hole_is(h, True) for h in holes]] if len(ev) else ev
    unchecked = sum(1 for h in holes if _hole_is(h, None))
    out.append("path check")
    out.append(line(clean, L_CLEAN))
    out.append(line(crossed, L_HOLE))
    out.append(f"crosses a missing session: "
               f"{[(s, str(d)[:10], round(100*r, 1)) for s, d, r in crossed[['sym', 'd', 'ret']].values]}")
    out.append(f"not checked (before {BT.calendar_from().isoformat()}): n={unchecked}")
    # many draws
    if len(ev) and risk:
        md = many_draws(P, ev, risk)
        out.append(f"matched placebo over {md['seeds']} draws (seeds {md['first_seed']}-{md['last_seed']}): "
                   f"BNF − placebo mean={100*md['mean']:+.2f}% min={100*md['min']:+.2f}% "
                   f"max={100*md['max']:+.2f}% above_zero={md['above_zero']}/{md['seeds']}")
    if len(clean) and risk:
        mc = many_draws(P, clean, risk)
        out.append(f"matched placebo over {mc['seeds']} draws (seeds {mc['first_seed']}-{mc['last_seed']}), "
                   f"{L_MD_CLEAN} n={len(clean)}: "
                   f"BNF − placebo mean={100*mc['mean']:+.2f}% min={100*mc['min']:+.2f}% "
                   f"max={100*mc['max']:+.2f}% above_zero={mc['above_zero']}/{mc['seeds']}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# parse a results text (labels, FIRST occurrence)
# ---------------------------------------------------------------------------
_NUM = r"[+-]?\d+(?:\.\d+)?"
_LINE_TAIL = (rf"\s+n=\s*(?P<n>\d+) names=\s*(?P<names>\d+) weeks=\s*(?P<weeks>\d+) avg/trade=(?P<avg>{_NUM})% "
              rf"\[week-clustered (?P<lo>{_NUM}),(?P<hi>{_NUM})\] median=(?P<med>{_NUM})% won=(?P<won>\d+)% "
              rf"target=(?P<tgt>\d+)% stop=(?P<stop>\d+)% time=(?P<time>\d+)% R=(?P<R>{_NUM}) held=(?P<held>{_NUM})d")
_HDR = re.compile(r"^=== (\d+)% under SMA25 · volume >= ([\d.]+)x · lower wick >= (\d+)% of range$", re.M)


def _find_line(text: str, label: str, required: bool = True) -> Optional[dict]:
    """The FIRST line printed for `label`: the full line's fields, or {"n": k} for a short (n < 5) line."""
    full = re.search(r"^ {2}" + re.escape(label) + _LINE_TAIL + r"\s*$", text, re.M)
    short = re.search(r"^ {2}" + re.escape(label) + r"\s+n=(\d+)\s*$", text, re.M)
    hit = min([m for m in (full, short) if m is not None], key=lambda m: m.start(), default=None)
    if hit is None:
        if required:
            raise ValueError(f"results text: no line for {label!r}")
        return None
    if hit is short:
        return {"n": int(hit.group(1))}
    g = hit.groupdict()
    return {"n": int(g["n"]), "names": int(g["names"]), "weeks": int(g["weeks"]), "avg_pct": float(g["avg"]),
            "ci_pct": [float(g["lo"]), float(g["hi"])], "median_pct": float(g["med"]), "won_pct": int(g["won"]),
            "target_pct": int(g["tgt"]), "stop_pct": int(g["stop"]), "time_pct": int(g["time"]), "r": float(g["R"]),
            "held_days": float(g["held"])}


def _blocks(text: str) -> dict:
    """{(dev_pct, vol_mult, wick_pct): block text} — a variant block runs to the next header or the first
    column-zero line (the checks start there)."""
    out = {}
    heads = list(_HDR.finditer(text))
    for k, h in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(text)
        body = text[h.end():end]
        stop = re.search(r"^\S", body, re.M)
        if stop is not None:
            body = body[:stop.start()]
        key = (int(h.group(1)), float(h.group(2)), int(h.group(3)))
        out.setdefault(key, body)
    return out


def _vkey(v) -> tuple:
    dev, vm, wk = v
    return (int(round(dev * 100)), float(vm), int(round(wk * 100)))


def _need(d: Optional[dict], *keys) -> dict:
    if d is None or any(k not in d for k in keys):
        raise ValueError(f"results text: a required line has no {keys}")
    return d


def parse_results(text: str, run_facts: Optional[dict] = None) -> dict:
    blocks = _blocks(text)
    pk = _vkey(PRIMARY)
    if pk not in blocks:
        raise ValueError("results text: no primary block")
    pb = blocks[pk]
    prim = _need(_find_line(pb, L_SIG), "avg_pct")
    pla = _need(_find_line(pb, L_PLA), "avg_pct")
    halves = []
    for half, lab in (("first", L_H1), ("second", L_H2)):
        h = _need(_find_line(pb, lab), "avg_pct")
        halves.append({"half": half, "n": h["n"], "avg_pct": h["avg_pct"], "ci_pct": h["ci_pct"]})
    ladder = []
    for v in VARIANTS:
        if v[1:] != PRIMARY[1:]:
            continue
        b = blocks.get(_vkey(v))
        if b is None:
            raise ValueError(f"results text: no block for {v}")
        s = _need(_find_line(b, L_SIG), "avg_pct")
        pa = _need(_find_line(b, L_PLA), "avg_pct")
        ladder.append({"dev_pct": _vkey(v)[0], "n": s["n"], "avg_pct": s["avg_pct"], "ci_pct": s["ci_pct"],
                       "placebo_n": pa["n"], "placebo_avg_pct": pa["avg_pct"], "placebo_ci_pct": pa["ci_pct"]})
    ladder.sort(key=lambda x: x["dev_pct"])
    lb = blocks.get(_vkey(LOOSE))
    if lb is None:
        raise ValueError("results text: no loose block")
    ls = _need(_find_line(lb, L_SIG), "avg_pct")
    lp = _need(_find_line(lb, L_PLA), "avg_pct")
    loose = {"vol_mult": _vkey(LOOSE)[1], "wick_pct": _vkey(LOOSE)[2], "n": ls["n"], "avg_pct": ls["avg_pct"],
             "ci_pct": ls["ci_pct"], "placebo_avg_pct": lp["avg_pct"], "placebo_ci_pct": lp["ci_pct"]}
    sd = re.search(rf"^signal stop distance: median ({_NUM})%\s+p25 ({_NUM})%\s+p75 ({_NUM})%\s*$", text, re.M)
    if sd is None:
        raise ValueError("results text: no stop-distance line")
    matched = _need(_find_line(text, L_MATCH.format(kind="any")), "avg_pct")
    minus = []
    for k in TOP_K:
        m = _need(_find_line(text, L_MINUS.format(k=k)), "avg_pct")
        minus.append({"k": k, "n": m["n"], "avg_pct": m["avg_pct"], "ci_pct": m["ci_pct"]})
    dl = re.search(rf"^BNF − matched placebo = ({_NUM})% per trade, week-clustered 95% \[({_NUM}), ({_NUM})\]\s*$",
                   text, re.M)
    if dl is None:
        raise ValueError("results text: no diff line")
    diff = float(dl.group(1))
    # optional: header, path check, many draws
    hdr = re.search(r"^# run (\S+) end (\S+) universe=(\S+) frames=(\d+) eligible=(\d+) min_rows=(\d+)\s*$",
                    text, re.M)
    path_check = None
    if re.search(r"^path check\s*$", text, re.M):
        cl = _find_line(text, L_CLEAN)
        ho = _find_line(text, L_HOLE)
        lst = re.search(r"^crosses a missing session: (\[.*\])\s*$", text, re.M)
        nc = re.search(r"^not checked \(before (\d{4}-\d{2}-\d{2})\): n=(\d+)\s*$", text, re.M)
        if lst is None or nc is None:
            raise ValueError("results text: a damaged path check")
        trades = [[str(s), str(d), float(r)] for s, d, r in ast.literal_eval(lst.group(1))]
        path_check = {"crosses_hole_n": ho["n"], "unchecked_n": int(nc.group(2)), "calendar_from": nc.group(1),
                      "clean": {"n": cl["n"], "avg_pct": cl.get("avg_pct"), "ci_pct": cl.get("ci_pct")},
                      "trades": trades}
    multi = None
    ms = re.search(rf"^matched placebo over (\d+) draws \(seeds (\d+)-(\d+)\): BNF − placebo mean=({_NUM})% "
                   rf"min=({_NUM})% max=({_NUM})% above_zero=(\d+)/(\d+)\s*$", text, re.M)
    if ms is not None:
        multi = {"seeds": int(ms.group(1)), "first_seed": int(ms.group(2)), "diff_mean_pct": float(ms.group(4)),
                 "diff_min_pct": float(ms.group(5)), "diff_max_pct": float(ms.group(6)),
                 "above_zero": int(ms.group(7))}
    multi_clean = None
    mc = re.search(rf"^matched placebo over (\d+) draws \(seeds (\d+)-(\d+)\), {re.escape(L_MD_CLEAN)} n=(\d+): "
                   rf"BNF − placebo mean=({_NUM})% min=({_NUM})% max=({_NUM})% above_zero=(\d+)/(\d+)\s*$", text, re.M)
    if mc is not None:
        multi_clean = {"seeds": int(mc.group(1)), "first_seed": int(mc.group(2)), "n": int(mc.group(4)),
                       "diff_mean_pct": float(mc.group(5)), "diff_min_pct": float(mc.group(6)),
                       "diff_max_pct": float(mc.group(7)), "above_zero": int(mc.group(8))}
    suspect_n = suspect_list = None
    sk = re.search(r"^suspect frames skipped: n=(\d+) (\[.*\])\s*$", text, re.M)
    if sk is not None:
        suspect_n = int(sk.group(1))
        suspect_list = [[str(a), str(b)] for a, b in ast.literal_eval(sk.group(2))]
        if len(suspect_list) != suspect_n:
            raise ValueError("results text: a damaged suspect line")

    def _opt(s):
        return None if s in (None, "None") else s

    facts = {"study": None, "verdict": None, "run_date": None, "ask": None, "results": None, "universe_n": None,
             "universe_source": None, "frames_read": None, "eligible_names": None, "end": None, "years_max": None}
    min_rows = MIN_ROWS
    if hdr is not None:
        facts.update(RERUN_FACTS)
        un = _opt(hdr.group(3))
        facts.update({"run_date": _opt(hdr.group(1)), "end": _opt(hdr.group(2)),
                      "universe_n": int(un) if un is not None and un.isdigit() else None,
                      "frames_read": int(hdr.group(4)), "eligible_names": int(hdr.group(5))})
        min_rows = int(hdr.group(6))
    facts.update(run_facts or {})
    primary = {"dev_pct": pk[0], "vol_mult": pk[1], "wick_pct": pk[2], **prim}
    return {
        "study": facts["study"], "verdict": facts["verdict"], "run_date": facts["run_date"], "ask": facts["ask"],
        "source_video": BD.SOURCE_URL, "script": SCRIPT_PATH, "results": facts["results"],
        "universe_n": facts["universe_n"], "universe_source": facts["universe_source"],
        "frames_read": facts["frames_read"], "eligible_names": facts["eligible_names"],
        "suspect_skipped_n": suspect_n, "suspect_skipped": suspect_list, "end": facts["end"],
        "years_max": facts["years_max"], "cost_pct": round(COST * 100, 6), "max_hold_sessions": MAX_HOLD,
        "min_rows": min_rows, "variants_looked_at": len(VARIANTS), "survivorship": True, "out_of_sample": False,
        "primary": primary,
        "placebo_no_candle": {k: pla[k] for k in ("n", "avg_pct", "ci_pct", "median_pct", "won_pct", "stop_pct")},
        "placebo_matched_stop": {k: matched[k] for k in ("n", "avg_pct", "ci_pct", "median_pct", "won_pct",
                                                         "stop_pct")},
        "diff_vs_matched_pct": diff, "diff_vs_matched_ci_pct": [float(dl.group(2)), float(dl.group(3))],
        "diff_placebo_avg_pct": round(prim["avg_pct"] - diff, 2),
        "diff_vs_printed_placebo_pct": round(prim["avg_pct"] - matched["avg_pct"], 2),
        "diff_single_draw": multi is None,
        "minus_top": minus, "halves": halves, "depth_ladder": ladder, "loose": loose,
        "stop_distance_pct": {"median": float(sd.group(1)), "p25": float(sd.group(2)), "p75": float(sd.group(3))},
        "path_check": path_check, "multi_seed": multi, "multi_seed_clean": multi_clean,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _last_bar(frames: dict) -> Optional[str]:
    last = None
    for f in frames.values():
        ds = BT.bar_dates(f) if f is not None and len(f) else []
        if ds and (last is None or ds[-1] > last):
            last = ds[-1]
    return last.isoformat() if last else None


def _write_json(path, obj) -> None:
    Path(path).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bnf_25dma_quick_study")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dump", metavar="PATH")
    g.add_argument("--frames", metavar="PATH")
    g.add_argument("--from-results", metavar="PATH")
    ap.add_argument("--end", metavar="YYYY-MM-DD")
    ap.add_argument("--out", metavar="PATH")
    ap.add_argument("--json", metavar="PATH")
    a = ap.parse_args(argv)
    if a.from_results:
        if not a.json:
            ap.error("--from-results needs --json")
        text = Path(a.from_results).read_text(encoding="utf-8")
        _write_json(a.json, parse_results(text, RUN_2026_12_09))
        return 0
    if _refused():
        print("refused: never 09:30–16:00 ET on a weekday", file=sys.stderr)
        return 2
    if a.dump:
        dump(a.dump)
        return 0
    if not a.out:
        ap.error("--frames needs --out")
    with open(a.frames, "rb") as fh:
        obj = pickle.load(fh)
    frames, universe_n = (obj.get("frames") or {}), obj.get("universe_n")
    end = date.fromisoformat(a.end) if a.end else None
    frames = cut_to(frames, end)
    facts = {"run_date": _now_et().date().isoformat(), "end": end.isoformat() if end else _last_bar(frames),
             "universe_n": universe_n}
    text = report(frames, facts)
    Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    if a.json:
        _write_json(a.json, parse_results(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
