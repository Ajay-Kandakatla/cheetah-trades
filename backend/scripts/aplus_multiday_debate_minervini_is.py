"""Minervini-persona debate helper: IS-ONLY reads of candidate selection cuts on features.csv.

Reads ONLY rows with sample == "IS" (OOS rows are dropped before any outcome column is touched).
stdlib only. Usage: python3 aplus_multiday_debate_minervini_is.py <features.csv>
Outputs per cut: n, winner rate (Wilson 95%), mean net_b (fill -> D close, after costs), mean net_d (fill -> D+5
close), mean net_a (G as traded with the card stop), stop_same rate, md_winner rate (hi_d5 >= win), and a
symbol-cluster bootstrap 95% CI of the in-minus-out difference of mean net_b, plus a random-subset placebo rank.
"""
import csv
import math
import random
import sys

SEED = 20261215


def f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return (sum(xs) / len(xs), len(xs)) if xs else (None, 0)


def med(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def boot_diff(rows_in, rows_out, key, draws=4000):
    rng = random.Random(SEED)
    syms = sorted({r["symbol"] for r in rows_in + rows_out})
    by = {s: [r for r in rows_in + rows_out if r["symbol"] == s] for s in syms}
    ids_in = {id(r) for r in rows_in}
    out = []
    for _ in range(draws):
        pick = [rng.choice(syms) for _ in syms]
        a, b = [], []
        for s in pick:
            for r in by[s]:
                v = f(r[key])
                if v is None:
                    continue
                (a if id(r) in ids_in else b).append(v)
        if a and b:
            out.append(sum(a) / len(a) - sum(b) / len(b))
    out.sort()
    if not out:
        return (None, None)
    return (out[int(0.025 * len(out))], out[int(0.975 * len(out)) - 1])


def placebo_rank(rows, n_in, key, real, draws=2000):
    rng = random.Random(SEED + 1)
    vals = [f(r[key]) for r in rows]
    vals = [v for v in vals if v is not None]
    if real is None or n_in == 0 or n_in >= len(vals):
        return None
    tot = sum(vals)
    cnt = 0
    for _ in range(draws):
        s = rng.sample(vals, n_in)
        mi = sum(s) / n_in
        mo = (tot - sum(s)) / (len(vals) - n_in)
        if mi - mo < real:
            cnt += 1
    return 100 * cnt / draws


def report(name, rows, pred):
    rin = [r for r in rows if pred(r) is True]
    rout = [r for r in rows if pred(r) is False]
    print(f"\n## {name}  (n in {len(rin)}, n out {len(rout)}, n unknown {len(rows) - len(rin) - len(rout)})")
    for tag, rs in (("IN ", rin), ("OUT", rout)):
        k = sum(1 for r in rs if r["label"] == "W")
        lo, hi = wilson(k, len(rs))
        nb, nnb = mean([f(r["net_b"]) for r in rs])
        nd, nnd = mean([f(r["net_d"]) for r in rs])
        na, nna = mean([f(r["net_a"]) for r in rs])
        st = [r["stop_same"] for r in rs if r["stop_same"] not in ("", None)]
        sr = 100 * sum(1 for s in st if s in ("True", "1", "true")) / len(st) if st else float("nan")
        md = [f(r["md_winner"]) for r in rs if f(r["md_winner"]) is not None]
        mdr = 100 * sum(md) / len(md) if md else float("nan")
        fmt = lambda v: "—" if v is None else f"{v:+.2f}"
        print(f"  {tag} n={len(rs):3d} W={k:2d} win {100 * k / max(1, len(rs)):5.1f}% [{lo:4.1f},{hi:4.1f}] "
              f"net_b {fmt(nb)} (n{nnb}) net_d {fmt(nd)} (n{nnd}) net_a {fmt(na)} (n{nna}) "
              f"stop_same {sr:4.1f}% (n{len(st)}) md_winner {mdr:4.1f}% (n{len(md)})")
        print(f"      median net_b {fmt(med([f(r['net_b']) for r in rs]))} median net_d {fmt(med([f(r['net_d']) for r in rs]))}"
              f" median net_c {fmt(med([f(r['net_c']) for r in rs]))}")
    ma, _ = mean([f(r["net_b"]) for r in rin])
    mb, _ = mean([f(r["net_b"]) for r in rout])
    if ma is not None and mb is not None:
        lo, hi = boot_diff(rin, rout, "net_b")
        n_in = len([r for r in rin if f(r["net_b"]) is not None])
        pr = placebo_rank(rin + rout, n_in, "net_b", ma - mb)
        print(f"  Δ net_b in−out {ma - mb:+.2f}  sym-cluster CI [{lo:+.2f}, {hi:+.2f}]  placebo rank {pr:.1f}")


def main(path):
    rows = [r for r in csv.DictReader(open(path)) if r["sample"] == "IS"]
    G = [r for r in rows if r["cohort"] == "G"]
    S = [r for r in rows if r["cohort"] == "S"]
    print(f"IS rows only: G {len(G)}, S {len(S)}")

    def power(r, gap=5.0, chg=10.0):
        g, c = f(r["gap_pct"]), f(r["chg_at_t"])
        if g is None or c is None:
            return None
        return g >= gap and c >= chg

    def not_extended(r):
        e = f(r["ema9_gt_21"])
        return None if e is None else e == 0

    def rsplit(r):
        h = f(r["has_rs_60"])
        return None if h is None else h == 1

    for cname, cr in (("G", G), ("S", S)):
        report(f"{cname} R1 power open: gap_pct>=5 AND chg_at_t>=10", cr, power)
        report(f"{cname} R1b chg_at_t>=10 only", cr, lambda r: None if f(r["chg_at_t"]) is None else f(r["chg_at_t"]) >= 10)
        report(f"{cname} R1c gap_pct>=5 only", cr, lambda r: None if f(r["gap_pct"]) is None else f(r["gap_pct"]) >= 5)
        report(f"{cname} R2 not extended: daily 9EMA<=21EMA at D-1", cr, not_extended)
        report(f"{cname} R3 reverse split within 60 sessions", cr, rsplit)
        report(f"{cname} R2b extension guard: dist_hi50 at D-1 <= -10", cr, lambda r: None if f(r["dist_hi50"]) is None else f(r["dist_hi50"]) <= -10)
        report(f"{cname} R2c clv_d1 <= 0.6", cr, lambda r: None if f(r["clv_d1"]) is None else f(r["clv_d1"]) <= 0.6)
        report(f"{cname} R1+R2", cr, lambda r: None if power(r) is None or not_extended(r) is None else (power(r) and not_extended(r)))


if __name__ == "__main__":
    main(sys.argv[1])
