"""Synthetic geometry with the cited SNOW pivot/reclaim sequence. Market OHLC
verification is a separate read against the authorized local cache and SIP."""
from datetime import date
import pandas as pd
import pytest
from chart_maps.luk import early_recovery as E, early_recovery_build as B, early_recovery_view as V
from catalysts.medical.reaction import prev_market_day

def fixture():
    # Synthetic earlier bars, then actual cited close/low geometry (not a
    # claimed historical recording). Stops at the completed Dec30 bar.
    dates=[date(2026,12,30)]
    for _ in range(279): dates.append(prev_market_day(dates[-1]))
    dates=list(reversed(dates))
    special={
    "2026-11-10":(295.76,286.193),"2026-11-11":(301.22,300.44),"2026-11-12":(298.70,288.75),
    "2026-11-13":(291,283.41),"2026-11-16":(280.54,278.69),"2026-11-17":(272.94,263.84),
    "2026-11-18":(279.62,269.20),"2026-11-19":(268.59,268.08),"2026-11-20":(254.82,252.755),
    "2026-11-23":(271.27,268.50),"2026-11-24":(271.09,268.51),"2026-11-25":(267.72,251.08),
    "2026-11-27":(276.29,267.845),"2026-11-30":(291.21,280.82),"2026-12-01":(299.72,290.94),
    "2026-12-02":(298.75,291.25),"2026-12-03":(283.61,280.553),"2026-12-04":(293.19,279.25),
    "2026-12-07":(282.53,281.74),"2026-12-08":(298.28,285),"2026-12-09":(292.24,288.19),
    "2026-12-10":(279.39,278.57),"2026-12-11":(265,262.36),"2026-12-14":(278.10,267),
    "2026-12-15":(281.93,275.03),"2026-12-16":(280.84,272.87),"2026-12-17":(285.05,282.45),
    "2026-12-18":(294.88,280.5),"2026-12-21":(296.92,293.08),"2026-12-22":(294.59,290.26),
    "2026-12-23":(292.95,292.18),"2026-12-24":(298.45,293.03),"2026-12-28":(302.31,295.445),
    "2026-12-29":(303.62,302.23),"2026-12-30":(306.89,304.455)}
    rows=[]
    for i,d in enumerate(dates):
        c,l=special.get(d.isoformat(),(340-i*.12,338-i*.12))
        rows.append((c,c+2,l,c,1000000))
    return pd.DataFrame(rows,index=pd.to_datetime(dates),columns=["open","high","low","close","volume"])

def test_sequence_without_strict_stack():
    r=E.read(fixture())
    assert r["state"]=="early_recovery"
    values={x["span"]:x for x in r["ema"]}
    assert values[9]["value"]>values[50]["value"]>values[21]["value"]
    assert all(x["slope_pct"]>0 for x in values.values())
    assert r["tight_day"] in ("2026-12-28","2026-12-29")
    assert r["phase"]=="early_expansion"
    events={round(e["level"],2):e for e in r["events"] if e["kind"]=="pivot"}
    assert events[263.84]["known_day"]=="2026-11-19"
    assert events[263.84]["sweep_day"]==events[263.84]["reclaim_day"]=="2026-12-11"
    assert events[279.25]["reclaim_day"]=="2026-12-15"
    assert events[279.25]["next_close_day"]=="2026-12-16"
    assert len(r["chart"]["bars"])==252
    assert all(len(x["values"])==252 for x in r["chart"]["curves"])

def test_missing_history_or_invalid_frame():
    d=fixture()
    assert E.read(d.iloc[-50:])["state"]=="unknown"
    d.iloc[-1,2]=999
    assert E.read(d)["state"]=="unknown"

def test_later_developing_bar_excluded(monkeypatch):
    d=fixture()
    d.loc[pd.Timestamp("2026-12-31")]=[308.8,316.285,306.56,312,200]
    d.index=d.index.tz_localize("UTC")+pd.Timedelta(hours=2)
    monkeypatch.setattr(B.ER,"split_reason",lambda *a:None)
    out,err=B.closed({"frame":d,"cached_at":2e9},date(2026,12,30),[])
    assert err is None and len(out)==len(d)-1
    assert E.read(out)["as_of"]=="2026-12-30"

def test_no_sector_hard_gate():
    # Direct view result: default display, all sectors still scanned and stored.
    from datetime import datetime
    now=datetime(2026,12,31,12,tzinfo=E.ER.ET)
    result={"state":"ready","as_of":"2026-12-30","rows":[
        {"symbol":"A","sector_tier":"lead","chart":{},"high_beta_categories":["b15"]},{"symbol":"B","sector_tier":"lag","chart":{}},
        {"symbol":"C","sector_tier":None,"chart":{}}],"total":3}
    old=dict(V._state)
    try:
        V._state.clear();V._state.update(result)
        assert [x["symbol"] for x in V.results(now=now)["rows"]]==["A"]
        assert V.results(scope="all",now=now)["matched"]==3
        assert V.results(scope="all",high_beta=True,now=now)["matched"]==1
    finally:
        V._state.clear();V._state.update(old)

def test_build_scans_entire_reference_before_sector_filter(monkeypatch):
    monkeypatch.setattr(B.ER,"split_reason",lambda *a:None)
    d=fixture()
    calls=[]
    def frames(names):
        calls.extend(names)
        return {s:{"frame":d,"cached_at":2e9} for s in names if s!="MISS"}
    payload={"members":{"by_symbol":{"A":{"sector":"Technology"},"B":{"sector":"Lag"}}},
             "sectors":[{"group":"Technology"},{"group":"Lag"}],"leaders":["Technology"],"laggards":["Lag"]}
    r=B.build(date(2026,12,30),reference_fn=lambda:(["A","B","UNKNOWN","MISS"],"2026-12-31"),
              frames_fn=frames,rotation_fn=lambda:{"payload":payload},splits_fn=lambda s:{})
    assert r["state"]=="ready"
    assert set(calls)=={"SPY","A","B","UNKNOWN","MISS"}
    assert r["total"]==4 and r["read"]==3 and r["unknown"]==1
    assert {x["symbol"] for x in r["rows"]}=={"A","B","UNKNOWN"}
    assert {x["sector_tier"] for x in r["rows"]}=={"lead","lag",None}
