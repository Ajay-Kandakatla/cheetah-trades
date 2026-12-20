"""🧾 Track record — the two coverage simulations behind its interval rule (spec news_track/build/spec.md §1.3, §3.3).

Ajay 2026-12-20, verbatim: "... also maintaing a track record... of if the reaction is actual winrate"

Why the 🧾 fold puts an interval ONLY on "vs the same day's names" (a side's win rate minus that day's base rate):
  1. REJECTED — a symbol-clustered bootstrap on a POOLED one-sided rate (the first pass, critic probe1.py §3–4).
     It is zero-width on day two (one session, 4 of 4 wins → 100% to 100%) and on one symbol over 10 sessions, and
     under a shared day move it covers the truth far less often than its nominal level.
  2. SERVED — the within-session excess through M.long_only on a win-indicator copy of the rows, M.boot_ci under
     both of M's clusters, the wider pair (planner probe2.py `sim`). This script calls the SHIPPED code:
     chart_maps.news_overnight_track._excess_ci and _win_rows.

No store, no network, fixed seeds. The two volatilities and the label mix are ASSUMED (no reaction history exists
yet); re-run with measured ones once ~20 sessions of reactions are settled:
  python -m studies.news_overnight_track_interval_probe
  python -m studies.news_overnight_track_interval_probe --shared-sd 0.008 --own-sd 0.03 --reps 200 --draws 300
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Tuple

import numpy as np

from chart_maps import news_overnight_core as C
from chart_maps import news_overnight_track as T
from studies import news_overnight_measure as M

ASSUMED_SHARED_SD = 0.008          # ASSUMED — sd of the day's move every name shares (0.8%)
ASSUMED_OWN_SD = 0.03              # ASSUMED — sd of a name's own open→close move (3%)
ASSUMED_SIDE_MIX = (0.15, 0.10, 0.75)    # ASSUMED — share of bullish / bearish / no-read names in a session
UNIVERSE = 3000                    # symbols names are drawn from (no repeat inside a session)
SIM_SEED, DEGENERATE_SEED = 11, M.SEED
DEFAULT_SESSIONS, DEFAULT_NAMES, DEFAULT_REPS, DEFAULT_DRAWS = (10, 60), 60, 200, 300
TRUE_RATE, TRUE_EXCESS = 0.5, 0.0  # labels drawn independent of the move, the move symmetric about 0
_POOLED_TAG = 101                  # the first pass's own stream tag (probe1.py)


# ── the REJECTED interval, as the first pass specified it (probe1.py §3) ──────────────────────────────────────
def pooled_symbol_ci(rows, pick, good, *, seed, draws=M.BOOT_DRAWS, level=1.0 - M.ALPHA) -> Tuple[Optional[float], Optional[float]]:
    """Percentile interval of the POOLED rate good(oc) among rows with pick(row), resampling symbols."""
    syms = sorted({r["symbol"] for r in rows})
    if not syms:
        return None, None
    ix = {s: i for i, s in enumerate(syms)}
    y = np.array([ix[r["symbol"]] for r in rows])
    mask = np.array([1.0 if pick(r) else 0.0 for r in rows])
    x = np.array([1.0 if good(r["oc"]) else 0.0 for r in rows])
    rng = np.random.default_rng([int(seed), _POOLED_TAG])
    out, done = [], 0
    while done < draws:
        k = min(M._CHUNK, draws - done)
        p = rng.integers(0, len(syms), size=(k, len(syms)))
        cnt = np.bincount((p + np.arange(k)[:, None] * len(syms)).ravel(),
                          minlength=k * len(syms)).reshape(k, len(syms))
        w = cnt[:, y].astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (w * x * mask).sum(1) / (w * mask).sum(1)
        out.append(v[np.isfinite(v)])
        done += k
    return M._ci(np.concatenate(out), level)


def _bull(r) -> bool:
    return r["total"] > 0


def _up(v) -> bool:
    return v > 0


# ── the two degenerate cases (probe1.py §3a / §3b) through BOTH intervals ────────────────────────────────────
def _days(n: int, start="2026-12-21") -> list:
    from datetime import date
    d = date.fromisoformat(start)
    out = []
    while len(out) < n:
        if C.is_session(d):
            out.append(d.isoformat())
        d = C.next_session(d)
    return out


def _row(sess, sym, total, oc) -> dict:
    return {"session": sess, "symbol": sym, "total": total, "score": float(total), "gap": 0.0, "oc": oc,
            "prev_close": 10.0, "live": True, "pub_key": ""}


def degenerate_cases(seed=DEGENERATE_SEED) -> dict:
    s0 = _days(1)[0]
    a = [_row(s0, y, 1, 0.01) for y in ("AAPL", "JACK", "MCD", "TSM")]          # day two: 4 of 4 bullish wins
    b = [_row(s, "AAPL", 1, 0.01 if i < 6 else -0.01) for i, s in enumerate(_days(10))]   # one symbol, 6 of 10
    out = {}
    for key, rows in (("one_session_4_of_4", a), ("one_symbol_6_of_10", b)):
        out[key] = {"pooled_symbol_ci": list(pooled_symbol_ci(rows, _bull, _up, seed=seed)),
                    "served_excess_ci": T._excess_ci(T._win_rows(rows, "bull"), seed=seed)}
    return out


# ── coverage (probe1.py §4 and probe2.py `sim`, on the SAME simulated rows) ───────────────────────────────────
def _sim_rows(g, n_sess, per, shared_sd, own_sd) -> list:
    rows = []
    for s in range(n_sess):
        m = g.normal(0, shared_sd)
        for y in g.choice(UNIVERSE, size=per, replace=False):
            t = int(g.choice([1, -1, 0], p=list(ASSUMED_SIDE_MIX)))
            rows.append({"session": "s%03d" % s, "symbol": "N%05d" % y, "total": t,
                         "oc": float(m + g.normal(0, own_sd)), "pub_key": ""})
    return rows


def _covers(pair, truth) -> bool:
    return pair[0] is not None and pair[1] is not None and pair[0] <= truth <= pair[1]


def simulate(n_sess, per=DEFAULT_NAMES, shared_sd=ASSUMED_SHARED_SD, own_sd=ASSUMED_OWN_SD, reps=DEFAULT_REPS,
             seed=SIM_SEED, draws=DEFAULT_DRAWS) -> dict:
    """Share of reps whose nominal (1 − M.ALPHA) interval covers the truth: the served excess (wider pair, and each
    cluster alone) against 0, the rejected pooled symbol bootstrap on base ↑ and on the bullish win rate against 0.5."""
    g = np.random.default_rng(seed)
    level = 1.0 - M.ALPHA
    k = served = ex_sym = ex_sess = pool_base = pool_bull = 0
    w_served, w_pool = [], []
    for _ in range(int(reps)):
        rows = _sim_rows(g, n_sess, per, shared_sd, own_sd)
        rs = int(g.integers(1, 10 ** 6))
        wr = T._win_rows(rows, "bull")
        pair = T._excess_ci(wr, seed=rs, draws=draws)
        if pair == [None, None]:
            continue
        k += 1
        served += _covers(pair, TRUE_EXCESS)
        a = M.boot_ci(wr, "long_only", M._rng(rs, "lo_boot_sym"), cluster="symbol", level=level, draws=draws)
        b = M.boot_ci(wr, "long_only", M._rng(rs, "lo_boot_sess"), cluster="session", level=level, draws=draws)
        ex_sym += _covers(a, TRUE_EXCESS)
        ex_sess += _covers(b, TRUE_EXCESS)
        pb = pooled_symbol_ci(rows, lambda r: True, _up, seed=rs, draws=draws, level=level)
        pu = pooled_symbol_ci(rows, _bull, _up, seed=rs, draws=draws, level=level)
        pool_base += _covers(pb, TRUE_RATE)
        pool_bull += _covers(pu, TRUE_RATE)
        w_served.append(pair[1] - pair[0])
        w_pool.append(pb[1] - pb[0])
    f = (lambda x: (x / k) if k else None)
    return {"sessions": int(n_sess), "names": int(per), "reps": int(reps), "reps_with_interval": k,
            "draws": int(draws), "seed": int(seed), "level": level,
            "shared_sd": float(shared_sd), "own_sd": float(own_sd),
            "excess_cover": f(served), "excess_symbol_cover": f(ex_sym), "excess_session_cover": f(ex_sess),
            "pooled_base_cover": f(pool_base), "pooled_bull_cover": f(pool_bull),
            "excess_mean_width_pts": (float(np.mean(w_served)) * 100 if w_served else None),
            "pooled_base_mean_width_pts": (float(np.mean(w_pool)) * 100 if w_pool else None)}


def _p(x) -> str:
    return "—" if x is None else "%.0f%%" % (100 * x)


def table(results) -> str:
    lines = ["| sessions × names | reps | SERVED excess (wider) | excess, symbol only | excess, session only | "
             "REJECTED pooled base ↑ | REJECTED pooled bullish win rate | width excess / pooled (pts) |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append("| %d × %d | %d | %s | %s | %s | %s | %s | %.1f / %.1f |" % (
            r["sessions"], r["names"], r["reps_with_interval"], _p(r["excess_cover"]), _p(r["excess_symbol_cover"]),
            _p(r["excess_session_cover"]), _p(r["pooled_base_cover"]), _p(r["pooled_bull_cover"]),
            r["excess_mean_width_pts"] or 0.0, r["pooled_base_mean_width_pts"] or 0.0))
    return "\n".join(lines)


def main(argv=None, stdout=None) -> int:
    out = stdout or sys.stdout
    ap = argparse.ArgumentParser(prog="python -m studies.news_overnight_track_interval_probe")
    ap.add_argument("--sessions", type=int, nargs="+", default=list(DEFAULT_SESSIONS))
    ap.add_argument("--names", type=int, default=DEFAULT_NAMES)
    ap.add_argument("--shared-sd", type=float, default=ASSUMED_SHARED_SD, help="ASSUMED shared day move sd")
    ap.add_argument("--own-sd", type=float, default=ASSUMED_OWN_SD, help="ASSUMED own move sd")
    ap.add_argument("--reps", type=int, default=DEFAULT_REPS)
    ap.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    ap.add_argument("--seed", type=int, default=SIM_SEED)
    ap.add_argument("--json", dest="json_path")
    try:
        a = ap.parse_args(list(argv) if argv is not None else None)
    except SystemExit:
        out.write(json.dumps({"ok": False, "reason": "bad_args"}) + "\n")
        return 2
    deg = degenerate_cases()
    res = [simulate(n, a.names, a.shared_sd, a.own_sd, a.reps, a.seed, a.draws) for n in a.sessions]
    out.write("# 🧾 Track record interval probe — coverage of a nominal %d%% interval\n\n" % round(100 * (1 - M.ALPHA)))
    out.write("ASSUMED: shared day move sd %.2f%% · own move sd %.2f%% · label mix bullish / bearish / no read %s · "
              "seed %d · %d draws a bootstrap\n\n" % (100 * a.shared_sd, 100 * a.own_sd,
                                                     " / ".join("%.0f%%" % (100 * x) for x in ASSUMED_SIDE_MIX),
                                                     a.seed, a.draws))
    out.write("## Degenerate cases (day two of the record)\n\n| case | REJECTED pooled symbol bootstrap | SERVED excess "
              "interval |\n|---|---|---|\n")
    for key, v in deg.items():
        out.write("| %s | %s | %s |\n" % (key, v["pooled_symbol_ci"], v["served_excess_ci"]))
    out.write("\n## Coverage (truth: excess 0, rate 0.5)\n\n" + table(res) + "\n")
    if a.json_path:
        with open(a.json_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"degenerate": deg, "coverage": res}, indent=1))
    return 0


if __name__ == "__main__":                                     # pragma: no cover
    sys.exit(main())
