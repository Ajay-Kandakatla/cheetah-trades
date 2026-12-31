"""Read-only cache result, one isolated process on demand, never a cron job."""
from datetime import datetime
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from chart_maps import ema_reads as ER
from . import constants as LC

_lock=threading.Lock()
_state={}
_job=None
_BACKEND=Path(__file__).resolve().parents[2]

def _run(day):
    global _job
    try:
        r=subprocess.run([sys.executable,"-m","chart_maps.luk.early_recovery_build","--as-of",day],
                         cwd=str(_BACKEND),capture_output=True,text=True,timeout=240)
        result=json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode==0 else {"state":"unavailable"}
        if result.get("as_of")!=day: raise ValueError("date mismatch")
    except Exception:
        result={"state":"unavailable","reason":"Saved market cache read failed or timed out","as_of":day}
    with _lock:
        _state.clear();_state.update(result,received_at=time.monotonic());_job=None

def results(*, scope="preferred", high_beta=False, offset=0, limit=40, symbol=None, now=None):
    if not LC.LUK_SECTOR_UC_ON:return {"state":"off"}
    global _job
    day=ER.expected_session(now or datetime.now(ER.ET)).isoformat()
    with _lock:
        valid=_state.get("as_of")==day
        retry=_state.get("state")=="unavailable" and time.monotonic()-_state.get("received_at",0)>300
        if (not valid or retry) and _job is None:
            _job=day
            threading.Thread(target=_run,args=(day,),daemon=True,name="luk-early-recovery").start()
        if not valid:
            return {"state":"warming","as_of":day}
        if _state.get("state")!="ready":
            return {k:v for k,v in _state.items() if k!="received_at"}
        rows=_state["rows"]
        if symbol:
            row=next((r for r in rows if r["symbol"]==symbol),None)
            return {"state":"ready","as_of":day,"chart":row["chart"] if row else None}
        show=[r for r in rows if (scope=="all" or r["sector_tier"] in ("lead","mediocre")) and (not high_beta or bool(r.get("high_beta_categories")))]
        return {**{k:v for k,v in _state.items() if k not in ("rows","received_at")},
                "matched":len(show),"total_matches":len(rows),
                "rows":[{k:v for k,v in r.items() if k!="chart"} for r in show[offset:offset+limit]]}
