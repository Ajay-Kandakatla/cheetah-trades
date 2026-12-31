"""One read-only, bounded-child cache scan; no provider requests."""
from __future__ import annotations
import argparse
import contextlib
from datetime import date, timedelta
import json
import sys
from collections import Counter
from chart_maps import ema_reads as ER
from chart_maps.luk import early_recovery as E
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import sector_undercuts_build as SB

BATCH=250

def reference():
    from chart_maps.gajjala.store import default
    from sepa.levered_etf import STOCK_TYPES
    from sepa.symbols import is_delisted
    doc=default().types_map() or {}
    if not doc.get("complete") or not doc.get("as_of"):
        raise RuntimeError("Complete saved active-stock reference unavailable")
    pairs=dict(doc.get("pairs") or doc.get("types") or {})
    names=sorted(s for s,t in pairs.items() if t in STOCK_TYPES and not is_delisted(s))
    if not names:
        raise RuntimeError("No active classified stock reference")
    return names,str(doc["as_of"])[:10]

def closed(meta, as_of, splits):
    from sepa.prices import _day_index
    if not meta or meta.get("frame") is None:
        return None,"missing_history"
    frame=meta["frame"].copy()
    frame.index=_day_index(frame)
    got=SB._closed({**meta,"frame":frame},as_of)
    df=got.get("closed")
    if df is None or len(df)==0 or got.get("as_of")!=as_of:
        return None,"missing_completed_session"
    part=got.get("partial")
    if isinstance(part,dict) and str(part.get("date") or "")[:10]==as_of.isoformat():
        return None,"unproven_final_bar"
    why=ER.split_reason(df,splits)
    if why:
        return None,"split_or_scale_unverified"
    from catalysts.medical.reaction import is_market_day, prev_market_day
    # Require the recent 100 sessions used for the sequence to be contiguous.
    if len(df)<100:
        return None,"short_history"
    days=[x.date() for x in df.index]
    expected=[as_of]
    for _ in range(99):
        expected.append(prev_market_day(expected[-1]))
    if days[-100:]!=list(reversed(expected)) or days!=sorted(set(days)) or not is_market_day(as_of):
        return None,"missing_or_duplicate_session"
    return df,None

def build(as_of, *, reference_fn=reference, frames_fn=SB._saved_bars, rotation_fn=SB._rotation, splits_fn=None):
    from sepa import beta as BETA
    from chart_maps.luk.undercut_run import stored_splits
    names,source=reference_fn()
    # Current saved active-stock reference can postdate the completed daily
    # cutoff by one session. It is not a point-in-time historical universe.
    if not (as_of-timedelta(days=7) <= date.fromisoformat(source) <= as_of+timedelta(days=4)):
        return {"state":"unavailable","reason":"Saved active-stock reference stale or inconsistent","as_of":as_of.isoformat(),"reference_day":source}
    try:
        doc=rotation_fn() or {}
    except Exception:
        doc={}
    payload=doc.get("payload") or {}
    members=(payload.get("members") or {}).get("by_symbol") or {}
    sectors=payload.get("sectors") or []
    leader,laggard=payload.get("leaders"),payload.get("laggards")
    splits_fn=splits_fn or stored_splits
    try:
        splits=splits_fn(names+["SPY"]) or {}
    except Exception:
        return {"state":"unavailable","reason":"split store unavailable","as_of":as_of.isoformat(),"reference_day":source}
    spy,_=closed(frames_fn(["SPY"]).get("SPY"),as_of,splits.get("SPY"))
    bench_lr=BETA.log_returns(spy.iloc[:-1]) if spy is not None else None
    counts=Counter()
    rated={}
    results=[]
    for start in range(0,len(names),BATCH):
        batch=names[start:start+BATCH]
        frames=frames_fn(batch)
        for s in batch:
            df,why=closed(frames.get(s),as_of,splits.get(s))
            if df is None:
                counts[why]+=1;continue
            try:
                b=BETA.beta_from_frame(df.iloc[:-1],bench_lr) if bench_lr is not None else None
                if b is not None:rated[s]=b
                rec=E.read(df)
            except Exception:
                counts["calculation_unknown"]+=1;continue
            if rec["state"]=="unknown":
                counts[rec["reason"]]+=1;continue
            counts["read"]+=1
            if rec["state"]!="early_recovery":
                continue
            sector=(members.get(s) or {}).get("sector")
            tier=SU.sector_tier(sector,leader,laggard,sectors)
            results.append({"symbol":s,"sector":sector,"sector_tier":tier,"beta":b,**rec})
    from chart_maps import high_beta_tab as HB
    cats, _ = HB.categories(rated)
    for r in results:
        r["high_beta_categories"]=cats.get(r["symbol"],[]) if r["beta"] is not None else None
    results.sort(key=lambda r:({"lead":0,"mediocre":1,"lag":2,None:3}.get(r["sector_tier"],3),
                               r["spread_pct"],r["symbol"]))
    return {"state":"ready","as_of":as_of.isoformat(),"reference_day":source,
            "rotation_as_of":payload.get("as_of"),"total":len(names),"read":counts["read"],
            "unknown":len(names)-counts["read"],"coverage":dict(counts),"beta_rated":len(rated),
            "rules":E.asdict(E.RULES),"rows":results}

def main():
    p=argparse.ArgumentParser();p.add_argument("--as-of",type=date.fromisoformat,required=True);a=p.parse_args()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            out=build(a.as_of)
        print(json.dumps(SB._plain(out),allow_nan=False))
    except Exception:
        print(json.dumps({"state":"unavailable","reason":"Saved universe or price cache not readable","as_of":a.as_of.isoformat()}))

if __name__=="__main__":main()
