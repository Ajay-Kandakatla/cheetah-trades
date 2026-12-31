"""Daily early-recovery research; no A+ state, broker, alert, or provider calls."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import math
from chart_maps import ema_reads as ER

@dataclass(frozen=True)
class Rules:
    pivot_wing: int = 2
    event_sessions: int = 25
    pivot_sessions: int = 60
    reclaim_sessions: int = 5
    slope_sessions: int = 5
    compression_sessions: int = 5
    tight_pct: float = 2.0
    expansion_pct: float = 3.0
    chart_bars: int = 252

RULES = Rules()

def read(df, *, rules=RULES):
    """All rows must be completed and truncated by caller. Pivot is known only
    after its right-hand wing closes; EMA level is fixed on prior close.
    Reclaim and compression may occur on distinct later sessions."""
    n = len(df)
    if n < 100:
        return {"state": "unknown", "reason": "short_history"}
    try:
        days = [x.date().isoformat() for x in df.index]
        o,h,l,c,v = ([float(x) for x in df[k]] for k in ("open","high","low","close","volume"))
        if days != sorted(set(days)) or any(not all(math.isfinite(x) and x > 0 for x in (a,b,d,e))
            or b < max(a,e) or d > min(a,e) or b < d or not math.isfinite(f) or f < 0
            for a,b,d,e,f in zip(o,h,l,c,v)):
            return {"state": "unknown", "reason": "invalid_ohlcv"}
    except (TypeError, ValueError, AttributeError, KeyError):
        return {"state": "unknown", "reason": "invalid_frame"}
    spans = (9,21,50)
    ema = {s: ER.ema_series(c,s) for s in spans}
    spreads = [None if any(ema[s][i] is None for s in spans) else
               100*(max(ema[s][i] for s in spans)-min(ema[s][i] for s in spans))/c[i] for i in range(n)]
    last = n-1
    slopes = {s: 100*(ema[s][-1]/ema[s][-1-rules.slope_sessions]-1) for s in spans}
    tight_i = min(range(n-rules.compression_sessions,n),key=lambda i:spreads[i])
    peak_i = max(range(max(49,n-rules.event_sessions),tight_i+1),key=lambda i:spreads[i])
    stable = (all(x>0 for x in slopes.values()) and c[-1]>max(ema[s][-1] for s in spans)
              and spreads[tight_i]<=rules.tight_pct and spreads[-1]<=rules.expansion_pct
              and spreads[peak_i]>spreads[tight_i])
    if not stable:
        return {"state":"none"}
    events = []
    wing=rules.pivot_wing
    pivots=[(i,l[i]) for i in range(max(wing,n-rules.event_sessions-rules.pivot_sessions),n-wing)
            if all(l[i]<l[j] for j in range(i-wing,i+wing+1) if j!=i)]
    for i in range(max(1,n-rules.event_sessions),n):
        levels=[("pivot",p,p+wing,x) for p,x in pivots if p+wing<i and i-p<=rules.pivot_sessions]
        levels += [(f"ema{s}",i-1,i-1,ema[s][i-1]) for s in spans if ema[s][i-1] is not None]
        for kind,p,known,x in levels:
            if l[i]>=x or c[i-1]<x:
                continue
            j=next((j for j in range(i,min(n,i+rules.reclaim_sessions+1)) if c[j]>x),None)
            if j is None or j>tight_i or min(l[i:j+1])<l[i] or (j+1<n and min(l[j+1:])<=l[i]):
                continue
            if any(z<=x for z in c[j:]):
                continue
            events.append({"kind":kind,"level":x,"pivot_day":days[p],"known_day":days[known],
                           "sweep_day":days[i],"sweep_low":l[i],"reclaim_day":days[j],"reclaim_close":c[j],
                           "reclaim_spread_pct":spreads[j],"held_close_sessions":last-j,
                           "next_close_day":days[j+1] if j<last else None,
                           "next_close":c[j+1] if j<last else None})
    if not events:
        return {"state":"none"}
    # Show all retained distinct pivot evidence; prefer the freshest and highest.
    latest={}
    for e in events:
        key=(e["kind"],e["pivot_day"]) if e["kind"]=="pivot" else (e["kind"],None)
        # Earlier surviving reclaim of a pivot is the event; repeat sweeps
        # while the closes hold do not rewrite its first recovery date.
        prev=latest.get(key)
        # A sweep on the session immediately after the first reclaim
        # that closes above the same level is evidence of a held reclaim,
        # not a replacement of the dated recovery event. A later distinct
        # sweep can start a new event.
        if e["kind"]=="pivot" and prev and days.index(e["sweep_day"])<=days.index(prev["reclaim_day"])+1:
            continue
        latest[key]=e
    events=sorted(latest.values(),key=lambda e:(e["kind"]!="pivot",e["sweep_day"],-e["level"]))
    i0=max(0,n-rules.chart_bars)
    bars=[{"t":days[i],"o":o[i],"h":h[i],"l":l[i],"c":c[i],"v":v[i]} for i in range(i0,n)]
    curves=[{"tone":f"ema{s}","label":f"EMA {s}","values":ema[s][i0:n]} for s in spans]
    return {"state":"early_recovery","as_of":days[-1],"close":c[-1],"ema":[{"span":s,"value":ema[s][-1],"slope_pct":slopes[s]} for s in spans],
            "spread_pct":spreads[-1],"tight_pct":spreads[tight_i],"tight_day":days[tight_i],
            "prior_spread_pct":spreads[peak_i],"prior_spread_day":days[peak_i],
            "phase":"early_expansion" if spreads[-1]>spreads[tight_i] else "compression",
            "events":events,"chart":{"bars":bars,"curves":curves},"rules":asdict(rules)}
