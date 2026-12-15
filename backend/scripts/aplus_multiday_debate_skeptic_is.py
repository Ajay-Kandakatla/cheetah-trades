import csv, sys, random, statistics as st

PATH = sys.argv[1]
SEED = 20261215

def f(x):
    try:
        v = float(x)
        return v if v == v else None
    except Exception:
        return None

rows = [r for r in csv.DictReader(open(PATH)) if r['sample'] == 'IS']

def tstar_h(r):
    t = r.get('t_star') or ''
    try:
        hh = int(t[11:13]); mm = int(t[14:16])
        return hh + mm / 60
    except Exception:
        return None

def scale_ok(r):
    c = f(r['close_d1']); fp = f(r['fill_px']) or f(r['base_px']); ro = f(r['raw_over_cache'])
    if ro is not None and not (0.5 <= ro <= 2):
        return False
    if c and fp and not (0.5 <= fp / c <= 3.0):
        return False
    return True

def stats(sub, key):
    v = [f(r[key]) for r in sub if f(r[key]) is not None]
    if not v:
        return 'n0'
    return f"n{len(v)} mean {st.mean(v):+.2f} med {st.median(v):+.2f} pos {sum(x>0 for x in v)}/{len(v)}"

def clboot(sub, key, n=4000):
    rnd = random.Random(SEED)
    by = {}
    for r in sub:
        v = f(r[key])
        if v is not None:
            by.setdefault(r['symbol'], []).append(v)
    syms = list(by)
    if len(syms) < 3:
        return None
    ms = []
    for _ in range(n):
        s = [x for k in (rnd.choice(syms) for _ in syms) for x in by[k]]
        ms.append(st.mean(s))
    ms.sort()
    return ms[int(.025*n)], ms[int(.975*n)]

def placebo_rank(sub, pool, key, n=2000):
    rnd = random.Random(SEED)
    v = [f(r[key]) for r in sub if f(r[key]) is not None]
    pv = [f(r[key]) for r in pool if f(r[key]) is not None]
    if not v or len(pv) <= len(v):
        return None
    real = st.mean(v)
    sims = [st.mean(rnd.sample(pv, len(v))) for _ in range(n)]
    return 100 * sum(s < real for s in sims) / n

def show(name, sub, pool, keys=('net_a', 'net_b', 'net_c', 'net_d')):
    w = sum(r['label'] == 'W' for r in sub)
    stop = [r['stop_same'] for r in sub if r['stop_same'] not in ('', 'None')]
    sp = sum(s in ('1', 'True', 'true', '1.0') for s in stop)
    syms = {}
    for r in sub:
        syms[r['symbol']] = syms.get(r['symbol'], 0) + 1
    top = sorted(syms.items(), key=lambda x: -x[1])[:3]
    print(f"\n== {name}: n {len(sub)} syms {len(syms)} W {w} stop_same {sp}/{len(stop)} top {top}")
    for k in keys:
        ci = clboot(sub, k)
        pr = placebo_rank(sub, pool, k) if k == 'net_b' else None
        print(f"  {k}: {stats(sub, k)} CIsym {None if ci is None else (round(ci[0],2), round(ci[1],2))}" + (f" placebo {pr:.1f}" if pr is not None else ''))
    lo = []
    for s in syms:
        v = [f(r['net_b']) for r in sub if r['symbol'] != s and f(r['net_b']) is not None]
        if v:
            lo.append((st.mean(v), s))
    if lo:
        lo.sort()
        print(f"  net_b leave-one-symbol-out mean range {lo[0][0]:+.2f} (drop {lo[0][1]}) .. {lo[-1][0]:+.2f} (drop {lo[-1][1]})")
    dv = [f(r['dollar_vol_t']) for r in sub if f(r['dollar_vol_t']) is not None]
    px = [f(r['px_t']) for r in sub if f(r['px_t']) is not None]
    if dv:
        print(f"  dollar_vol_t med {st.median(dv):,.0f} min {min(dv):,.0f}; px_t med {st.median(px):.2f}; sub-$1 {sum(p<1 for p in px)}/{len(px)}")

for coh in ('G', 'S'):
    pool = [r for r in rows if r['cohort'] == coh]
    print(f"\n######## cohort {coh} IS n {len(pool)}")
    if coh == 'G':
        ah = [r for r in pool if (tstar_h(r) or 10) >= 16 or (tstar_h(r) or 10) < 9.5]
        print(f"AH/PM rings (t* outside 09:30-16:00): {len(ah)}/{len(pool)}; W among them {sum(r['label']=='W' for r in ah)}")
    bad = [r for r in pool if not scale_ok(r)]
    print(f"scale-audit fails: {len(bad)} -> {sorted({r['symbol'] for r in bad})}")
    R1 = lambda r: (f(r['gap_pct']) or -99) >= 5 and (f(r['chg_at_t']) or -99) >= 10
    show('ALL', pool, pool)
    show('R1 gap>=5 & chg>=10', [r for r in pool if R1(r)], pool)
    show('R1 complement', [r for r in pool if not R1(r)], pool)
    show('R1 scale-ok only', [r for r in pool if R1(r) and scale_ok(r)], [r for r in pool if scale_ok(r)])
    if coh == 'G':
        rth = lambda r: 9.5 <= (tstar_h(r) or 0) < 16
        show('R1 RTH rings only', [r for r in pool if R1(r) and rth(r)], [r for r in pool if rth(r)])
        show('R1 RTH complement', [r for r in pool if (not R1(r)) and rth(r)], [r for r in pool if rth(r)])
        c1 = [r for r in rows if r['cohort'] == 'C1']
        show('PLACEBO C1 twins with R1', [r for r in c1 if R1(r)], c1)
        show('PLACEBO C1 twins all', c1, c1)
    rs = lambda r: r['has_rs_60'] in ('1', '1.0', 'True')
    show('has_rs_60', [r for r in pool if rs(r)], pool)
    show('has_rs_60 scale-ok', [r for r in pool if rs(r) and scale_ok(r)], [r for r in pool if scale_ok(r)])
    fl = lambda r: (f(r['float_m']) or 99) <= 10
    show('has_rs_60 & float<=10M', [r for r in pool if rs(r) and fl(r)], [r for r in pool if fl(r)])
    show('no rs & float<=10M', [r for r in pool if (not rs(r)) and fl(r)], [r for r in pool if fl(r)])
    if coh == 'S':
        D = lambda r: (f(r['dist_hi50']) or 0) <= -15
        show('S dist_hi50<=-15', [r for r in pool if D(r)], pool)
        C = lambda r: (f(r['clv_d1']) if f(r['clv_d1']) is not None else 9) <= 0.6
        show('S clv_d1<=0.6', [r for r in pool if C(r)], pool)
        sc = [r for r in rows if r['cohort'] == 'S-ctrl' or r['cohort'] == 'SC']
        print('S-ctrl rows', len(sc))


def diff_boot(a_rows, b_rows, key, n=4000):
    rnd = random.Random(SEED)
    def by(rr):
        d = {}
        for r in rr:
            v = f(r[key])
            if v is not None:
                d.setdefault(r['symbol'], []).append(v)
        return d
    A, B = by(a_rows), by(b_rows)
    ka, kb = list(A), list(B)
    out = []
    for _ in range(n):
        sa = [x for k in (rnd.choice(ka) for _ in ka) for x in A[k]]
        sb = [x for k in (rnd.choice(kb) for _ in kb) for x in B[k]]
        out.append(st.mean(sa) - st.mean(sb))
    out.sort()
    return out[int(.025*n)], out[int(.975*n)]

print("\n######## G net_a / r_pct confound check")
g = [r for r in rows if r['cohort'] == 'G']
R1 = lambda r: (f(r['gap_pct']) or -99) >= 5 and (f(r['chg_at_t']) or -99) >= 10
a = [r for r in g if R1(r)]; b = [r for r in g if not R1(r)]
for k in ('net_a', 'net_b', 'r_pct', 'risk_pct'):
    va = [f(r[k]) for r in a if f(r[k]) is not None]; vb = [f(r[k]) for r in b if f(r[k]) is not None]
    if va and vb:
        print(f"  {k}: R1 med {st.median(va):+.2f} mean {st.mean(va):+.2f} | out med {st.median(vb):+.2f} mean {st.mean(vb):+.2f} | diff CI {tuple(round(x,2) for x in diff_boot(a,b,k))}")
med_r = st.median([f(r['r_pct']) for r in g if f(r['r_pct']) is not None])
for lab, cond in (('wide stop', lambda r: (f(r['r_pct']) or 0) >= med_r), ('tight stop', lambda r: (f(r['r_pct']) or 0) < med_r)):
    for nm, rr in (('R1', a), ('out', b)):
        s = [r for r in rr if cond(r)]
        stp = sum(r['stop_same'] in ('1', 'True', '1.0') for r in s)
        na = [f(r['net_a']) for r in s if f(r['net_a']) is not None]
        print(f"  {lab} (r_pct med {med_r:.2f}) {nm}: n {len(s)} W {sum(r['label']=='W' for r in s)} stop {stp} net_a mean {st.mean(na) if na else float('nan'):+.2f}")

print("\n######## primary-threshold choice: gap>0 & chg>=10 (zero line + published pillar) vs 5/10")
R0 = lambda r: (f(r['gap_pct']) or -99) > 0 and (f(r['chg_at_t']) or -99) >= 10
for coh in ('G', 'S'):
    pool = [r for r in rows if r['cohort'] == coh]
    a = [r for r in pool if R0(r)]; b = [r for r in pool if not R0(r)]
    show(f'{coh} R0 gap>0&chg>=10', a, pool)
    show(f'{coh} R0 complement', b, pool)
    key = 'net_a' if coh == 'G' else 'net_b'
    print(f"  {coh} {key} diff in-out CI {tuple(round(x,2) for x in diff_boot(a,b,key))}")
    show(f'{coh} R0 scale-ok', [r for r in a if scale_ok(r)], [r for r in pool if scale_ok(r)])
c1 = [r for r in rows if r['cohort'] == 'C1']
show('PLACEBO C1 with R0', [r for r in c1 if R0(r)], c1)
sc = [r for r in rows if r['cohort'] == 'SC']
show('PLACEBO S-ctrl with R0', [r for r in sc if R0(r)], sc)
show('PLACEBO S-ctrl all', sc, sc)
