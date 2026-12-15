import csv
import random
import statistics
import sys

SEED = 20261215


def f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def load(path):
    rows = [r for r in csv.DictReader(open(path)) if r["sample"] == "IS"]
    return rows


def cluster_ci(rows, col, draws=2000, rng=None):
    by = {}
    for r in rows:
        v = f(r[col])
        if v is not None:
            by.setdefault(r["symbol"], []).append(v)
    syms = list(by)
    if len(syms) < 3:
        return None
    out = []
    for _ in range(draws):
        pick = [rng.choice(syms) for _ in syms]
        vals = [v for s in pick for v in by[s]]
        out.append(sum(vals) / len(vals))
    out.sort()
    return out[int(0.025 * draws)], out[int(0.975 * draws)]


def summ(name, rows, rng):
    n = len(rows)
    if n == 0:
        print(f"{name}: n 0")
        return
    w = sum(1 for r in rows if r["label"] == "W")
    stop = [f(r["stop_same"]) for r in rows if f(r["stop_same"]) is not None]
    parts = [f"{name}: n {n} sym {len({r['symbol'] for r in rows})} W {w}"]
    if stop:
        parts.append(f"stop {sum(stop)/len(stop):.0%}")
    for col in ("net_a", "net_b", "net_c", "net_d"):
        vals = [f(r[col]) for r in rows if f(r[col]) is not None]
        if vals:
            ci = cluster_ci(rows, col, rng=rng)
            cis = f"[{ci[0]:+.2f},{ci[1]:+.2f}]" if ci else ""
            parts.append(f"{col} n{len(vals)} mean {statistics.mean(vals):+.2f}{cis} med {statistics.median(vals):+.2f}")
    print(" | ".join(parts))


def main(path):
    rng = random.Random(SEED)
    rows = load(path)
    G = [r for r in rows if r["cohort"] == "G"]
    S = [r for r in rows if r["cohort"] == "S"]
    C1 = [r for r in rows if r["cohort"] == "C1"]

    def gap(r, k):
        v = f(r["gap_pct"])
        return v is not None and v >= k

    def chg(r, k):
        v = f(r["chg_at_t"])
        return v is not None and v >= k

    print("== t_bucket counts G ==")
    from collections import Counter
    print(Counter(r["t_bucket"] for r in G))
    print(Counter(r["t_bucket"] for r in S))

    for coh, rr in (("G", G), ("S", S), ("C1", C1)):
        print(f"\n== {coh} ==")
        summ("all", rr, rng)
        summ("gap>=5", [r for r in rr if gap(r, 5)], rng)
        summ("gap<5", [r for r in rr if not gap(r, 5)], rng)
        summ("gap>=5&chg>=10", [r for r in rr if gap(r, 5) and chg(r, 10)], rng)
        summ("gap>=5&chg<10", [r for r in rr if gap(r, 5) and not chg(r, 10)], rng)
        summ("gap<5&chg>=10", [r for r in rr if not gap(r, 5) and chg(r, 10)], rng)
        summ("gap>=10", [r for r in rr if gap(r, 10)], rng)
        for b in sorted({r["t_bucket"] for r in rr}):
            summ(f"gap>=5 tb={b}", [r for r in rr if gap(r, 5) and r["t_bucket"] == b], rng)
        summ("gap>=5 px_t<1", [r for r in rr if gap(r, 5) and (f(r["px_t"]) or 0) < 1], rng)
        summ("gap>=5 px_t>=1", [r for r in rr if gap(r, 5) and (f(r["px_t"]) or 0) >= 1], rng)
        dv = sorted(f(r["dollar_vol_t"]) for r in rr if f(r["dollar_vol_t"]) is not None)
        if dv:
            print("dollar_vol_t quartiles", [round(dv[int(q * (len(dv) - 1))]) for q in (0, .25, .5, .75, 1)])
        summ("gap>=5 dvol_t>=1M", [r for r in rr if gap(r, 5) and (f(r["dollar_vol_t"]) or 0) >= 1e6], rng)
        summ("gap>=5 dvol_t<1M", [r for r in rr if gap(r, 5) and (f(r["dollar_vol_t"]) or 0) < 1e6], rng)

        def scale_ok(r):
            ro = f(r["raw_over_cache"])
            return ro is None or 0.5 <= ro <= 2

        rs = [r for r in rr if r["has_rs_60"] == "1"]
        summ("has_rs_60", rs, rng)
        summ("has_rs_60 scale_ok", [r for r in rs if scale_ok(r)], rng)
        summ("has_rs_60 & gap>=5", [r for r in rs if gap(r, 5)], rng)
        summ("has_rs_60 & gap<5", [r for r in rs if not gap(r, 5)], rng)
        summ("no_rs & gap>=5", [r for r in rr if r["has_rs_60"] != "1" and gap(r, 5)], rng)
        print("rs syms", sorted(r["symbol"] for r in rs))

    print("\n== S extension cuts ==")
    def dh(r, k):
        v = f(r["dist_hi50"])
        return v is not None and v <= k
    def clv(r, k):
        v = f(r["clv_d1"])
        return v is not None and v <= k
    summ("S dist<=-10", [r for r in S if dh(r, -10)], rng)
    summ("S dist>-10", [r for r in S if not dh(r, -10)], rng)
    summ("S clv<=0.6", [r for r in S if clv(r, .6)], rng)
    summ("S dist<=-10&clv<=0.6", [r for r in S if dh(r, -10) and clv(r, .6)], rng)
    summ("S gap>=5&dist<=-10", [r for r in S if gap(r, 5) and dh(r, -10)], rng)
    summ("S gap>=5&dist>-10", [r for r in S if gap(r, 5) and not dh(r, -10)], rng)
    summ("S gap>=5&clv<=0.6", [r for r in S if gap(r, 5) and clv(r, .6)], rng)
    print("\nG gap>=5 symbols:", sorted(r["symbol"] for r in G if gap(r, 5)))
    print("S gap>=5 symbols:", sorted(r["symbol"] for r in S if gap(r, 5)))


if __name__ == "__main__":
    main(sys.argv[1])


def final_arms(path):
    rng = random.Random(SEED + 1)
    rows = load(path)

    def ok(r, col, op, k):
        v = f(r[col])
        if v is None:
            return False
        return v >= k if op == ">=" else v <= k

    def f1(r):
        return ok(r, "gap_pct", ">=", 5) and ok(r, "chg_at_t", ">=", 10)

    print("\n== FINAL ARMS (IS) ==")
    for coh in ("G", "S", "C1"):
        rr = [r for r in rows if r["cohort"] == coh]
        summ(f"{coh} F1", [r for r in rr if f1(r)], rng)
        summ(f"{coh} not F1", [r for r in rr if not f1(r)], rng)
        summ(f"{coh} F1&px>=1", [r for r in rr if f1(r) and ok(r, "px_t", ">=", 1)], rng)
        summ(f"{coh} F1&px<1", [r for r in rr if f1(r) and not ok(r, "px_t", ">=", 1)], rng)
        summ(f"{coh} px>=1 all", [r for r in rr if ok(r, "px_t", ">=", 1)], rng)
        summ(f"{coh} px<1 all", [r for r in rr if not ok(r, "px_t", ">=", 1)], rng)
        summ(f"{coh} F1&dist<=-10", [r for r in rr if f1(r) and ok(r, "dist_hi50", "<=", -10)], rng)
        summ(f"{coh} F1&dist>-10", [r for r in rr if f1(r) and not ok(r, "dist_hi50", "<=", -10)], rng)
    g = [r for r in rows if r["cohort"] == "G" and f1(r) and ok(r, "px_t", ">=", 1)]
    print("G F1&px>=1 syms", sorted((r["symbol"], r["D"], r["t_bucket"], r["label"], r["net_a"]) for r in g))
    s = [r for r in rows if r["cohort"] == "S" and f1(r) and ok(r, "dist_hi50", "<=", -10)]
    print("S F1&dist syms", sorted((r["symbol"], r["D"], r["label"], r["net_b"]) for r in s))


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[2] == "final":
    final_arms(sys.argv[1])
