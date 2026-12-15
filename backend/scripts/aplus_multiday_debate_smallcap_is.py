"""Small-cap debater round-2 IS-only cut reads on features.csv (stdlib only, host python, writes nothing).

Usage: python3 -I aplus_multiday_debate_smallcap_is.py <features.csv>
Reads ONLY rows with sample == IS (OOS dropped before any outcome column is read). Seed 20261215.
Tradability screens tested: RTH ring (t* at/after 09:30 ET), price at t* >= $0.50 (GG floor), dollar volume at t* >= $1M,
scale-clean (close_d1 / base_px within 0.25..4, i.e. no later-split back-adjustment on the D-1 bar).
"""
import csv
import math
import random
import statistics as st
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SEED = 20261215
B = 2000


def f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def rth(x):
    t = x["t_star"]
    if not t:
        return False
    dt = datetime.fromisoformat(t).astimezone(ET)
    return dt.strftime("%Y-%m-%d") == x["D"] and (dt.hour, dt.minute) >= (9, 30)


def scale_ok(x):
    a, b = f(x["close_d1"]), f(x["base_px"]) or f(x["fill_px"])
    return bool(a and b) and 0.25 <= a / b <= 4


def cluster_ci(rows, key):
    rng = random.Random(SEED)
    by = {}
    for x in rows:
        v = f(x[key])
        if v is not None:
            by.setdefault(x["symbol"], []).append(v)
    syms = list(by)
    if len(syms) < 3:
        return None
    ms = []
    for _ in range(B):
        vals = [v for s in (rng.choice(syms) for _ in syms) for v in by[s]]
        ms.append(st.mean(vals))
    ms.sort()
    return ms[int(0.025 * B)], ms[int(0.975 * B)]


def placebo_rank(pool, n_in, key, obs):
    rng = random.Random(SEED + 1)
    vals = [f(x[key]) for x in pool]
    vals = [v for v in vals if v is not None]
    if n_in < 2 or n_in > len(vals):
        return None
    hits = sum(st.mean(rng.sample(vals, n_in)) < obs for _ in range(B))
    return 100 * hits / B


def row(name, rows, pool, key):
    n = len(rows)
    if n == 0:
        print(f"{name:46s} n 0")
        return
    w = sum(x["label"] == "W" for x in rows)
    lo, hi = wilson(w, n)
    stop = sum(x["stop_same"] in ("1", "True", "true") for x in rows)
    v = [f(x[key]) for x in rows if f(x[key]) is not None]
    vc = [f(x["net_c"]) for x in rows if f(x["net_c"]) is not None]
    m = st.mean(v) if v else float("nan")
    ci = cluster_ci(rows, key)
    pr = placebo_rank(pool, len(v), key, m) if v else None
    syms = len({x["symbol"] for x in rows})
    print(f"{name:46s} n {n:3d} sym {syms:3d} W {w:2d} {100*w/n:5.1f}% [{lo:4.1f},{hi:4.1f}] stop {100*stop/n:5.1f}% "
          f"{key} mean {m:+6.2f} med {st.median(v) if v else float('nan'):+6.2f} CI "
          f"{'[%+.2f,%+.2f]' % ci if ci else 'na'} plc {pr if pr is None else round(pr,1)} | net_c med "
          f"{st.median(vc) if vc else float('nan'):+6.2f}")


def main(path):
    allr = [x for x in csv.DictReader(open(path)) if x["sample"] == "IS"]
    for coh, key in (("G", "net_a"), ("S", "net_b")):
        base = [x for x in allr if x["cohort"] == coh]
        print(f"\n=== {coh} (IS n {len(base)}), outcome {key} ===")
        gap0 = lambda x: (f(x["gap_pct"]) or 0) > 0
        gap5 = lambda x: (f(x["gap_pct"]) or -1) >= 5
        chg10 = lambda x: (f(x["chg_at_t"]) or -1) >= 10
        rs = lambda x: x["has_rs_60"] == "1"
        px50 = lambda x: (f(x["px_t"]) or 0) >= 0.5
        dv1m = lambda x: (f(x["dollar_vol_t"]) or 0) >= 1e6
        tradable = lambda x: px50(x) and dv1m(x) and scale_ok(x)
        if coh == "G":
            tradable_rth = lambda x: tradable(x) and rth(x)
        else:
            tradable_rth = tradable
        row("ALL", base, base, key)
        row("not scale_ok (flag)", [x for x in base if not scale_ok(x)], base, key)
        row("not RTH ring", [x for x in base if coh == "G" and not rth(x)], base, key)
        row("px_t < 0.50", [x for x in base if not px50(x)], base, key)
        row("$vol_t < 1M", [x for x in base if not dv1m(x)], base, key)
        T = [x for x in base if tradable_rth(x)]
        row("TRADABLE (px>=.5,$1M,scale,RTH)", T, base, key)
        for nm, fn in (("gap>0 & chg>=10", lambda x: gap0(x) and chg10(x)),
                       ("gap>=5 & chg>=10", lambda x: gap5(x) and chg10(x)),
                       ("gap>0", gap0), ("chg>=10", chg10), ("has_rs_60", rs),
                       ("rs60 & gap>0&chg>=10", lambda x: rs(x) and gap0(x) and chg10(x))):
            row(nm + " [all]", [x for x in base if fn(x)], base, key)
            row(nm + " [TRADABLE]", [x for x in T if fn(x)], T, key)
            row("  NOT " + nm + " [TRADABLE]", [x for x in T if not fn(x)], T, key)
        if coh == "S":
            for nm, fn in (("dist_hi50<=-15", lambda x: (f(x["dist_hi50"]) or 0) <= -15),
                           ("clv_d1<=0.6", lambda x: (f(x["clv_d1"]) or 1) <= 0.6),
                           ("ema9<=21", lambda x: x["ema9_gt_21"] == "0")):
                row(nm + " [TRADABLE]", [x for x in T if fn(x)], T, key)
                row("  NOT " + nm + " [TRADABLE]", [x for x in T if not fn(x)], T, key)


if __name__ == "__main__":
    main(sys.argv[1])
