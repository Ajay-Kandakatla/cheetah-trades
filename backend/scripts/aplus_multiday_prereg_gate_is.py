"""Prereg gate check for the A+ / Stock Fessor multi-day pattern debate (IS rows only).

Reads features.csv, keeps sample == IS BEFORE any outcome column is touched, and for every candidate rule prints the
spec §9 selection numbers: IS trades, IS dates, mean / median net after costs, stop rate, and the date-cluster
bootstrap CI of (rule mean - BASE mean). Also prints the IS tercile / quartile points of the rule features, and the
row counts of the frozen scale audit. Stdlib only; host python -I; writes nothing.

Usage: python3 -I aplus_multiday_prereg_gate_is.py <features.csv>
"""
import csv
import math
import random
import statistics
import sys

SEED = 20261215
DRAWS = 4000


def f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def scale_clean(r):
    if r.get("split_unchecked") in ("True", "1"):
        return False
    c1, b = f(r.get("close_d1")), f(r.get("base_px"))
    if not c1 or not b or not (0.5 <= b / c1 <= 3.0):
        return False
    if r["cohort"] == "S":
        k = f(r.get("raw_over_cache"))
        if k is None or not (0.5 <= k <= 2.0):
            return False
    return True


def q(vals, p):
    v = sorted(vals)
    i = (len(v) - 1) * p
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def date_ci(rows, inrule, out):
    by = {}
    for r in rows:
        by.setdefault(r["D"], []).append(r)
    dates = sorted(by)
    rng = random.Random(SEED)
    diffs = []
    for _ in range(DRAWS):
        pick = [by[rng.choice(dates)] for _ in dates]
        allv = [f(r[out]) for g in pick for r in g]
        inv = [f(r[out]) for g in pick for r in g if inrule(r)]
        if inv:
            diffs.append(statistics.fmean(inv) - statistics.fmean(allv))
    diffs.sort()
    return diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]


def rd(x):
    return "n/a" if x is None else f"{x:+.2f}"


def report(name, rows, inrule, out):
    rows = [r for r in rows if f(r[out]) is not None]
    ins = [r for r in rows if inrule(r)]
    if not ins:
        print(f"{name:52s} n 0")
        return
    v = [f(r[out]) for r in ins]
    base = statistics.fmean([f(r[out]) for r in rows])
    stop = sum(1 for r in ins if r.get("stop_same") in ("True", "1")) / len(ins)
    lo, hi = date_ci(rows, inrule, out)
    gate = "PASS" if (len(ins) >= 30 and lo > 0) else "FAIL"
    print(f"{name:52s} n {len(ins):3d} dates {len(set(r['D'] for r in ins)):2d} mean {rd(statistics.fmean(v))} "
          f"med {rd(statistics.median(v))} stop {stop:.0%} | BASE {rd(base)} diff {rd(statistics.fmean(v) - base)} "
          f"dateCI [{lo:+.2f}, {hi:+.2f}] -> spec9 {gate}")


def main(path):
    allr = list(csv.DictReader(open(path)))
    isr = [r for r in allr if r["sample"] == "IS"]          # OOS rows dropped before any outcome read
    G = [r for r in isr if r["cohort"] == "G"]
    S = [r for r in isr if r["cohort"] == "S"]
    for nm, rows in (("G", G), ("S", S)):
        print(f"== {nm} IS quantiles (feature columns only)")
        for k in ("gap_pct", "chg_at_t", "px_t", "dollar_vol_t", "clv_d1"):
            v = [f(r[k]) for r in rows if f(r[k]) is not None]
            print(f"  {k:14s} n {len(v)} T1 {q(v, 1/3):.3f} Q1 {q(v, .25):.3f} med {q(v, .5):.3f} "
                  f"T2 {q(v, 2/3):.3f} Q3 {q(v, .75):.3f}")
        print(f"  scale-clean {sum(scale_clean(r) for r in rows)} of {len(rows)}")

    gap, chg, px, clv = (lambda r: f(r["gap_pct"])), (lambda r: f(r["chg_at_t"])), (lambda r: f(r["px_t"])), \
        (lambda r: f(r["clv_d1"]))

    def ge(fn, c):
        return lambda r: fn(r) is not None and fn(r) >= c

    def gt(fn, c):
        return lambda r: fn(r) is not None and fn(r) > c

    def le(fn, c):
        return lambda r: fn(r) is not None and fn(r) <= c

    def AND(*ps):
        return lambda r: all(p(r) for p in ps)

    cands = {
        "G": [("gap>=5 & chg>=10", AND(ge(gap, 5), ge(chg, 10))),
              ("gap>0 & chg>=10", AND(gt(gap, 0), ge(chg, 10))),
              ("chg>=25 (house SCAN_MIN_CHANGE_PCT)", ge(chg, 25)),
              ("gap>0 & chg>=25", AND(gt(gap, 0), ge(chg, 25))),
              ("px>=1 (house $1)", ge(px, 1.0)),
              ("px>=0.50 (house SCAN_MIN_PRICE)", ge(px, 0.5)),
              ("gap>0 & chg>=10 & px>=0.50", AND(gt(gap, 0), ge(chg, 10), ge(px, 0.5))),
              ("gap>=5 & chg>=10 & px>=1", AND(ge(gap, 5), ge(chg, 10), ge(px, 1.0))),
              ("gap>0 & chg>=10 & px>=1", AND(gt(gap, 0), ge(chg, 10), ge(px, 1.0)))],
        "S": [("gap>=5 & chg>=10", AND(ge(gap, 5), ge(chg, 10))),
              ("gap>0 & chg>=10", AND(gt(gap, 0), ge(chg, 10))),
              ("chg>=25 (house)", ge(chg, 25)),
              ("clv_d1<=0.6", le(clv, 0.6)),
              ("clv_d1<=0.6 & gap>0", AND(le(clv, 0.6), gt(gap, 0)))],
    }
    for nm, rows, out in (("G", G, "net_a"), ("S", S, "net_b")):
        for tag, rr in (("all", rows), ("scale-clean", [r for r in rows if scale_clean(r)])):
            print(f"== {nm} {tag} rows, outcome {out}")
            for cn, p in cands[nm]:
                report(cn, rr, p, out)
    print("== G carry check, all IS filled units: mean(net_c - net_b)")
    pairs = [(f(r["net_b"]), f(r["net_c"])) for r in G if f(r["net_b"]) is not None and f(r["net_c"]) is not None]
    d = [c - b for b, c in pairs]
    print(f"  n {len(d)} mean {statistics.fmean(d):+.2f} median {statistics.median(d):+.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
