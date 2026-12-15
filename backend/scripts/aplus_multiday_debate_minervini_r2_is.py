import csv, sys, random, statistics as st
from collections import Counter
path = sys.argv[1]
rows = [r for r in csv.DictReader(open(path)) if r["sample"] == "IS" and r["cohort"] in ("G", "S")]
def f(r, k):
    v = r.get(k, "")
    try:
        x = float(v)
        return x if x == x else None
    except ValueError:
        return None
def summ(name, sub):
    nb = [f(r, "net_b") for r in sub if f(r, "net_b") is not None]
    na = [f(r, "net_a") for r in sub if f(r, "net_a") is not None]
    w = sum(1 for r in sub if r["label"] == "W")
    stp = [f(r, "stop_same") for r in sub if f(r, "stop_same") is not None]
    px = [f(r, "px_t") for r in sub if f(r, "px_t") is not None]
    dv = [f(r, "dollar_vol_t") for r in sub if f(r, "dollar_vol_t") is not None]
    syms = Counter(r["symbol"] for r in sub)
    pos = sum(1 for x in nb if x > 0)
    print(f"{name}: n {len(sub)} W {w} stop {sum(stp)/len(stp) if stp else float('nan'):.2f} "
          f"net_b n {len(nb)} med {st.median(nb) if nb else float('nan'):+.2f} mean {st.mean(nb) if nb else float('nan'):+.2f} pos {pos} "
          f"net_a med {st.median(na) if na else float('nan'):+.2f} | px_t med {st.median(px) if px else float('nan'):.2f} "
          f"px<1 {sum(1 for x in px if x<1)} dv_t med {st.median(dv) if dv else float('nan'):.0f} | syms {len(syms)} top {syms.most_common(3)}")
    return nb
def loo(name, sub):
    nb = [(r["symbol"], f(r, "net_b")) for r in sub if f(r, "net_b") is not None]
    if not nb: return
    best = sorted(nb, key=lambda t: -t[1])[:3]
    rest = [x for s, x in nb if s not in {b[0] for b in best}]
    print(f"   drop top-3 names {[b[0] for b in best]} -> mean {st.mean(rest) if rest else float('nan'):+.2f} med {st.median(rest) if rest else float('nan'):+.2f} n {len(rest)}")
for coh in ("G", "S"):
    c = [r for r in rows if r["cohort"] == coh]
    print(f"== {coh} IS n {len(c)}  t_bucket {Counter(r['t_bucket'] for r in c)}")
    summ("all", c)
    r1 = [r for r in c if (f(r,"gap_pct") or -99) >= 5 and (f(r,"chg_at_t") or -99) >= 10]
    nb = summ("R1 gap>=5 & chg>=10", r1); loo("R1", r1)
    summ("R1 out", [r for r in c if r not in r1])
    print("   R1 t_bucket", Counter(r["t_bucket"] for r in r1))
    r1r = [r for r in r1 if r["t_bucket"] not in ("ah", "pm", "AH", "PM", "post", "pre")]
    summ("R1 non-AH/PM bucket", r1r)
    g0 = [r for r in c if (f(r,"gap_pct") or -99) > 0 and (f(r,"pm_high_pct") or -99) >= 25]
    summ("gap>0 & pm>=25", g0)
    rs = [r for r in c if f(r,"has_rs_60") == 1]
    summ("has_rs_60", rs); loo("rs", rs)
    rs_ok = [r for r in rs if f(r,"raw_over_cache") is not None and 0.5 <= f(r,"raw_over_cache") <= 2]
    summ("has_rs_60 & raw_over_cache in [0.5,2]", rs_ok)
    bad = [r for r in c if f(r,"raw_over_cache") is not None and not (0.5 <= f(r,"raw_over_cache") <= 2)]
    print(f"   scale-bad rows (raw_over_cache outside 0.5-2): {len(bad)} of {len(c)}; in R1 {sum(1 for r in bad if r in r1)}")
    r1ok = [r for r in r1 if r not in bad]
    summ("R1 scale-clean", r1ok)
    if coh == "S":
        r3 = [r for r in c if f(r,"clv_d1") is not None and f(r,"clv_d1") <= 0.6]
        summ("clv<=0.6", r3); loo("clv", r3)
        summ("clv>0.6", [r for r in c if f(r,"clv_d1") is not None and f(r,"clv_d1") > 0.6])
        r13 = [r for r in r1 if f(r,"clv_d1") is not None and f(r,"clv_d1") <= 0.6]
        summ("R1 & clv<=0.6", r13)
        e = [r for r in c if f(r,"ema9_gt_21") == 0]
        summ("ema9<=21", e); loo("ema", e)
    r1px = [r for r in r1 if (f(r,"px_t") or 0) >= 1]
    summ("R1 & px_t>=1", r1px)
    r1dv = [r for r in r1 if (f(r,"dollar_vol_t") or 0) >= 1e6]
    summ("R1 & dollar_vol_t>=1M", r1dv)

def boot_ci(sub, key, draws=4000, seed=20261215):
    rng = random.Random(seed)
    by = {}
    for r in sub:
        v = f(r, key)
        if v is not None:
            by.setdefault(r["symbol"], []).append(v)
    syms = list(by)
    if len(syms) < 3:
        return None
    ms = []
    for _ in range(draws):
        pick = [x for s in (rng.choice(syms) for _ in syms) for x in by[s]]
        ms.append(st.mean(pick))
    ms.sort()
    return ms[int(0.025 * draws)], ms[int(0.975 * draws)]

def placebo_rank(pool, sub, key, draws=4000, seed=20261215):
    rng = random.Random(seed)
    vals = [f(r, key) for r in pool if f(r, key) is not None]
    obs = [f(r, key) for r in sub if f(r, key) is not None]
    if not obs:
        return None
    m = st.mean(obs)
    k = len(obs)
    hits = sum(1 for _ in range(draws) if st.mean(rng.sample(vals, k)) < m)
    return 100.0 * hits / draws

print("== placebo / CI block")
for coh, key in (("G", "net_a"), ("G", "net_b"), ("S", "net_b")):
    c = [r for r in rows if r["cohort"] == coh]
    r1 = [r for r in c if (f(r,"gap_pct") or -99) >= 5 and (f(r,"chg_at_t") or -99) >= 10]
    r1t = [r for r in r1 if (f(r,"px_t") or 0) >= 1 and (f(r,"dollar_vol_t") or 0) >= 1e6]
    for nm, sub in (("R1", r1), ("R1T px>=1 & dv>=1M", r1t)):
        v = [f(r, key) for r in sub if f(r, key) is not None]
        print(f"{coh} {nm} {key}: n {len(v)} mean {st.mean(v):+.2f} med {st.median(v):+.2f} "
              f"symCI {boot_ci(sub, key)} placebo_rank {placebo_rank(c, sub, key):.1f}")
