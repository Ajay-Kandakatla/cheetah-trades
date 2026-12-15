"""Skeptic re-cut of aplus_multiday_patterns features.csv, IN-SAMPLE rows only (sample == IS).
Per cohort (G, S, C1): label rate, net_a/b/c/d, md_winner, stop rates for candidate cuts, mean with a
95% symbol-cluster bootstrap (4000 draws, seed 1). EXPLORATORY: cuts chosen after reading IS medians.
Usage: python3 -m scripts.aplus_multiday_quant_recut <features.csv> <G|S|C1>
"""
import csv, random, statistics as st, sys
rows=[r for r in csv.DictReader(open(sys.argv[1])) if r['sample']=='IS']
def f(x):
    try: return float(x)
    except: return None
def boot(vals, syms, n=4000, seed=1):
    random.seed(seed); by={}
    for v,s in zip(vals,syms): by.setdefault(s,[]).append(v)
    keys=list(by); out=[]
    for _ in range(n):
        smp=[v for k in random.choices(keys,k=len(keys)) for v in by[k]]
        out.append(sum(smp)/len(smp))
    out.sort(); return out[int(.025*n)], out[int(.975*n)]
def summ(name, rs):
    res=[name, f"n={len(rs)}"]
    for k in ('label','net_a','md_winner','net_b','net_c','net_d','stop_by_d5','stop_same'):
        vals=[];sy=[]
        for r in rs:
            v=r[k]
            if k=='label': v=1.0 if v=='W' else (0.0 if v=='L' else None)
            elif k in('stop_by_d5','stop_same','md_winner'): v={'True':1.0,'False':0.0,'1':1.0,'0':0.0}.get(v)
            else: v=f(v)
            if v is not None: vals.append(v); sy.append(r['symbol'])
        if len(vals)>=3:
            lo,hi=boot(vals,sy); res.append(f"{k} {sum(vals)/len(vals):+.2f}[{lo:+.2f},{hi:+.2f}] n{len(vals)} med{st.median(vals):+.2f}")
    print(" | ".join(res))
coh=sys.argv[2]
R=[r for r in rows if r['cohort']==coh]
print(coh, len(R), set(r['label'] for r in R))
summ('ALL',R)
conds={
 'has_rs_60=1':lambda r:r['has_rs_60']=='1','has_rs_60=0':lambda r:r['has_rs_60']=='0',
 'gap>=5':lambda r:(f(r['gap_pct']) or -99)>=5,'gap<5':lambda r:f(r['gap_pct']) is not None and f(r['gap_pct'])<5,
 'chg_t>=10':lambda r:(f(r['chg_at_t']) or -99)>=10,'chg_t<10':lambda r:f(r['chg_at_t']) is not None and f(r['chg_at_t'])<10,
 'pmhi>=20':lambda r:(f(r['pm_high_pct']) or -99)>=20,'pmhi<20':lambda r:f(r['pm_high_pct']) is not None and f(r['pm_high_pct'])<20,
 'ema9gt21=0':lambda r:r['ema9_gt_21'] in('0','0.0','False'),'ema9gt21=1':lambda r:r['ema9_gt_21'] in('1','1.0','True'),
 'dist_hi50<=-15':lambda r:(f(r['dist_hi50']) or 0)<=-15,'dist_hi50>-15':lambda r:f(r['dist_hi50']) is not None and f(r['dist_hi50'])>-15,
 'gap>=5&chg>=10':lambda r:(f(r['gap_pct']) or -99)>=5 and (f(r['chg_at_t']) or -99)>=10,
 'rang=ah':lambda r:r['rang']=='ah','rang=rth':lambda r:r['rang']=='rth',
 'float<=5':lambda r:f(r['float_m']) is not None and f(r['float_m'])<=5,
}
for n,c in conds.items():
    rs=[r for r in R if c(r)]
    if rs: summ(n,rs)
