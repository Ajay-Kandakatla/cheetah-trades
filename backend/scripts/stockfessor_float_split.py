"""🎓 Stock Fessor — the study's primary trades split by the float ON FILE at the read (spec sf_float rev 2 §3.6, WP-D).

The critic's throwaway (`float_split_sensitivity.py`, 2026-12-14) made re-runnable from the repo, same seeds and draws.
NOT point-in-time: the float is the `shares_cache` row as read 2026-12-14 (lookahead in the float). A sensitivity, no
verdict — the filter ships on Ajay's word (12-14: "Yes make it hard filter please"), not on this split.

Pure: json + stdlib + `chart_maps.stockfessor.rules` (the cap by name, `SFR.SF_FLOAT_MAX`). No Mongo, no network, and
nothing is written unless `--out` is given.

Re-run (from the repo root): `backend/.venv/bin/python backend/scripts/stockfessor_float_split.py`
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chart_maps.stockfessor import rules as SFR  # noqa: E402

RULES = ("float_only_over", "shares_out_counts")      # APPEND only. [0] = the live filter's rule (spec 3.1 step 3); [1] = rev 1 / his call 7.3
BUCKETS = ("under", "over", "unknown")
ARMS = ("A", "N")                                     # the study's arms as filed in the input (A = the primary arm)
DIFF_ARM = "A"                                        # the critic's under − over is read on arm A
BOOT_SEED = 20261214                                  # the critic's seed
PLACEBO_SEED = 1                                      # the critic's seed
DRAWS = 5000                                          # the critic's draws
TTL_DAYS = 7                                          # spec 3.6 default for --ttl-days
NOT_PIT = ("NOT point-in-time — the float is the figure on file on the read date (lookahead in the float). "
           "A sensitivity, no verdict.")

_FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "stockfessor"
DEFAULT_ARMS = _FIXTURES / "float_split_arms_primary_2026_12_14.json"
DEFAULT_CACHE = _FIXTURES / "float_split_cache_rows_2026_12_14.json"


def _figure(v) -> Optional[float]:
    """A usable share count: a finite number > 0 (never a bool). Anything else → None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return v


def bucket(row, *, rule=RULES[0], cap=None) -> str:
    """One shares_cache row ({"float_shares", "shares_outstanding"}) → under / over / unknown. No row, neither number,
    or float > shares out (suspect) → unknown. A float figure decides both ways. Shares outstanding only: under the cap →
    under; at or over → unknown under RULES[0], over under RULES[1]. cap defaults to SFR.SF_FLOAT_MAX (read at call time)."""
    if rule not in RULES:
        raise ValueError(f"unknown rule {rule!r}")
    cap = SFR.SF_FLOAT_MAX if cap is None else cap
    if not isinstance(row, dict):
        return "unknown"
    f, so = _figure(row.get("float_shares")), _figure(row.get("shares_outstanding"))
    if f is not None and so is not None and f > so:
        return "unknown"
    if f is not None:
        return "under" if f < cap else "over"
    if so is not None:
        if so < cap:
            return "under"
        return "over" if rule == RULES[1] else "unknown"
    return "unknown"


def groups(trades: list, rows: dict, *, rule=RULES[0]) -> dict:
    """bucket → the trades in it, in file order."""
    out = {b: [] for b in BUCKETS}
    for t in trades:
        out[bucket(rows.get(t["symbol"]), rule=rule)].append(t)
    return out


def _stats(xs: list) -> dict:
    if not xs:
        return {"n": 0, "symbols": 0, "mean": None, "median": None, "stop": None, "win": None}
    nets = [r["net"] for r in xs]
    return {
        "n": len(xs),
        "symbols": len({r["symbol"] for r in xs}),
        "mean": st.mean(nets),
        "median": st.median(nets),
        "stop": sum(1 for r in xs if r["stopped"]) / len(xs),
        "win": sum(1 for v in nets if v > 0) / len(xs),
    }


def split(arms: dict, rows: dict, *, rule=RULES[0]) -> dict:
    """Per arm, per bucket (plus "all"): n, symbols, mean, median, stop rate, win rate."""
    res = {}
    for arm in ARMS:
        trades = arms.get(arm) or []
        g = groups(trades, rows, rule=rule)
        res[arm] = {"all": _stats(trades), **{b: _stats(g[b]) for b in BUCKETS}}
    return res


def boot_diff(a, b, *, draws=DRAWS, seed=BOOT_SEED) -> tuple:
    """Symbol-cluster bootstrap 95% CI of mean(a) − mean(b) (the critic's `boot`, same draw order)."""
    rnd = random.Random(seed)

    def clusters(x):
        c = {}
        for r in x:
            c.setdefault(r["symbol"], []).append(r["net"])
        return list(c.values())

    ca, cb = clusters(a), clusters(b)
    out = []
    for _ in range(draws):
        xa = [v for c in rnd.choices(ca, k=len(ca)) for v in c]
        xb = [v for c in rnd.choices(cb, k=len(cb)) for v in c]
        out.append(st.mean(xa) - st.mean(xb))
    out.sort()
    return out[int(.025 * draws)], out[int(.975 * draws)]


def placebo_p(under, over, *, draws=DRAWS, seed=PLACEBO_SEED) -> float:
    """Label shuffle, two-sided: the share of random under/over splits (same sizes) whose |diff| ≥ the real |diff|."""
    real = st.mean(r["net"] for r in under) - st.mean(r["net"] for r in over)
    rnd = random.Random(seed)
    known = list(under) + list(over)
    k = len(over)
    hits = 0
    for _ in range(draws):
        rnd.shuffle(known)
        o, u = known[:k], known[k:]
        if abs(st.mean(r["net"] for r in u) - st.mean(r["net"] for r in o)) >= abs(real):
            hits += 1
    return hits / draws


def old_rows(cache: dict, *, ttl_days=TTL_DAYS) -> tuple:
    """(rows at least ttl_days old at the read, rows). A row with no as_of counts as old."""
    rows = cache.get("rows") or {}
    now = cache.get("now") or 0
    ttl = ttl_days * 86400
    old = sum(1 for r in rows.values() if now - ((r or {}).get("as_of") or 0) >= ttl)
    return old, len(rows)


def measure(arms: dict, cache: dict, *, rule=RULES[0], draws=DRAWS, ttl_days=TTL_DAYS) -> dict:
    rows = cache.get("rows") or {}
    g = groups(arms.get(DIFF_ARM) or [], rows, rule=rule)
    u, o = g["under"], g["over"]
    diff = ci = p = None
    if u and o:
        diff = st.mean(r["net"] for r in u) - st.mean(r["net"] for r in o)
        ci = boot_diff(u, o, draws=draws)
        p = placebo_p(u, o, draws=draws)
    n_old, n_rows = old_rows(cache, ttl_days=ttl_days)
    return {"rule": rule, "split": split(arms, rows, rule=rule), "diff": diff, "ci": ci, "p": p,
            "draws": draws, "ttl_days": ttl_days, "n_old": n_old, "n_rows": n_rows}


def _pct(v) -> str:
    return "—" if v is None else f"{v:+.2f}%"


def _rate(v) -> str:
    return "—" if v is None else f"{v:.2f}"


def render(res: dict) -> str:
    """The markdown table + the two lines; NO verdict word."""
    out = [f"### rule `{res['rule']}`", "", NOT_PIT, "",
           "| arm | bucket (float on file) | n | symbols | mean net | median | stop rate | win rate |",
           "|---|---|---|---|---|---|---|---|"]
    for arm, per in res["split"].items():
        for b in ("all",) + BUCKETS:
            s = per[b]
            out.append(f"| {arm} | {b} | {s['n']} | {s['symbols']} | {_pct(s['mean'])} | {_pct(s['median'])} | "
                       f"{_rate(s['stop'])} | {_rate(s['win'])} |")
    out.append("")
    if res["diff"] is None:
        out.append(f"{DIFF_ARM} under − over: too small (an empty bucket).")
    else:
        lo, hi = res["ci"]
        out.append(f"{DIFF_ARM} under − over = {_pct(res['diff'])}, 95% CI symbol-cluster [{lo:+.2f}, {hi:+.2f}], "
                   f"label-shuffle placebo p = {res['p']:.2f} ({res['draws']} draws).")
    out.append(f"Rows older than {res['ttl_days']} days at the read: {res['n_old']} of {res['n_rows']}.")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--arms", default=str(DEFAULT_ARMS))
    ap.add_argument("--cache", default=str(DEFAULT_CACHE))
    ap.add_argument("--rule", action="append", choices=RULES, help="repeatable; default every rule")
    ap.add_argument("--draws", type=int, default=DRAWS)
    ap.add_argument("--ttl-days", type=int, default=TTL_DAYS)
    ap.add_argument("--out", default=None, help="write the printout to this file (nothing is written without it)")
    a = ap.parse_args(argv)
    with open(a.arms) as fh:
        arms = json.load(fh)
    with open(a.cache) as fh:
        cache = json.load(fh)
    text = "\n".join(render(measure(arms, cache, rule=r, draws=a.draws, ttl_days=a.ttl_days))
                     for r in (a.rule or RULES))
    print(text, end="")
    if a.out:
        Path(a.out).write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
