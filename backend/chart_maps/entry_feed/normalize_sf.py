"""🎓 Entry feed — Stock Fessor day docs → candidates (BUILD SPEC entry-quality 2026-12-23 §4, §5 B1).

Reads ONLY (through readonly.read_db + Stock Fessor's own readers): `stockfessor_days` (store.days_for) and
`stockfessor_pass` (store.last_pass). Never a fetch, never a write.

State (§4): `triggered` WITH its modeled entry (`entry_t`) → current_aplus, labelled MODELED and never eligible — the
entry is the open of the first 1-minute bar at or after the reclaim close + BAR_SETTLE_SEC (setup.py:271-277), a
modeled price that is NEVER a fill, and the stop is an INFERRED 8% (rules.py:88 SF_STOP_PCT), never structural;
`triggered` without an entry yet → forming; `waiting` → watching; `first_push` / `push_failed` → forming; `late` →
missed; `not_held` / `split` / `too_extended` → invalidated; `closed` / `held_over` / `no_push` → expired; `no_facts`
and anything unknown → unknown. SF stays ineligible by HIS CALL #39 (the planner's side) AND by this feed's own rule.

Numbers, all by name: fresh_until = bar_close_t + SF_PASS_CADENCE_SEC + BAR_SETTLE_SEC (the house formula, own
cadence); expiry_t = min(fresh_until, SF_WINDOW_TO_ET on the session); max_entry = the read's own `skip_px` = day-1 close
× (1 + SF_MAX_DAY_GAIN_PCT / 100) (his "not more than 100% on the day", rules.py:71). UNMEASURED.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SFS
from chart_maps.stockfessor import store as SFST

from . import build as B
from . import constants as EC
from . import schema as SC

log = logging.getLogger("chart_maps.entry_feed.normalize_sf")

SIDE = "long"
STOP_SOURCE = "inferred_pct"
STOP_CITE = "stockfessor/rules.py SF_STOP_PCT — INFERRED (SF S9 \"5 to 8% below the entry\"), never structural"
MAX_ENTRY_RULE = "day-1 close × (1 + SF_MAX_DAY_GAIN_PCT / 100)"
MAX_ENTRY_CITE = "SF T [9:45] \"I try not to buy tickers up more than 100% uh on the day\" — rules.py SF_MAX_DAY_GAIN_PCT"
NO_SKIP_WHY = "no day-1 bound on the read — no bound"
MODELED_TEXT = "modeled next-minute open — a model, never a fill"
WHY_COVERAGE = {"over_limit": "capped", "no_bars": "missing_data", "card_fault": "missing_data"}
EVIDENCE_KEYS = (("push_t", "first push over yesterday's high"), ("fail_t", "the push failed"),
                 ("reclaim_t", "the reclaim close"), ("entry_t", MODELED_TEXT), ("entry_px", MODELED_TEXT),
                 ("gain_pct", "gain on day 1's close at the modeled entry"))


def _fatal(errors: list) -> list:
    return errors                                                   # every SF fault counts (SF is never eligible)


def stop_of(read: dict) -> dict:
    epx = B.num((read or {}).get("entry_px"))
    pct = B.num(SFR.SF_STOP_PCT)
    px = float(LG._D(epx) * (1 - LG._D(pct) / 100)) if (epx is not None and pct is not None) else None
    return {"px": px, "source": STOP_SOURCE, "structural": False, "cap_applied": False, "cite": STOP_CITE}


def max_entry(read: dict) -> tuple:
    skip = B.num((read or {}).get("skip_px"))
    if skip is None or skip <= 0:
        return None, NO_SKIP_WHY
    return {"px": skip, "rule": MAX_ENTRY_RULE, "cite": MAX_ENTRY_CITE}, None


def _evidence(read: dict, doc: dict) -> list:
    rows = []
    for k, label in EVIDENCE_KEYS:
        v = (read or {}).get(k)
        if v is None:
            continue
        rows.append({"key": k, "label": label, "ok": None, "value_text": str(v), "need_text": ""})
    if isinstance(doc.get("why"), str) and doc["why"]:
        rows.append({"key": "why:why", "label": "why", "ok": None, "value_text": doc["why"], "need_text": ""})
    return rows


def _pass_doc(p) -> Optional[dict]:
    """Stock Fessor's pass doc in the shape build.pass_cov reads: date = `session`, status = `state`, errors = `faults`."""
    if not isinstance(p, dict):
        return None
    faults = p.get("faults")
    return {"date": p.get("session"), "at": p.get("at"), "status": p.get("state"),
            "errors": [str(f) for f in faults] if isinstance(faults, list) else ([] if not faults else [str(faults)]),
            "_id": p.get("_id")}


def one(doc: dict, *, iso: str, now, cron: bool, pc: dict, pass_id) -> dict:
    read = doc.get("read") if isinstance(doc.get("read"), dict) else None
    sym = str(doc.get("symbol") or "").upper()
    if read is not None and "state" in read:
        native = read.get("state")
    elif doc.get("why") in SFS.STATES:
        native = doc.get("why")
    else:
        native = None
    read = read or {}
    entry_t = read.get("entry_t")
    state = SC.feed_state(EC.SF, SIDE, native, has_entry=bool(entry_t))
    trig_bar = read.get("reclaim_t") or None
    bar_close = B.bar_stamp(trig_bar) if trig_bar else None
    fresh = B.plus(bar_close, SFR.SF_PASS_CADENCE_SEC + GC.BAR_SETTLE_SEC) if bar_close else None
    expiry = B.earliest(fresh, B.et_at(iso, SFR.SF_WINDOW_TO_ET)) if bar_close else None
    me, me_why = max_entry(read)
    observed = B.stamp(doc.get("updated_at"))
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    cov = B.coverage(pc, read_doc=doc, now=now, bars_through=None, halts=None)
    if cov["reason"] is None and WHY_COVERAGE.get(doc.get("why")):
        cov["reason"] = WHY_COVERAGE[doc.get("why")]
    modeled = bool(entry_t) or native == SFS.TRIGGERED
    inv = None
    if native in ("not_held", "split", "too_extended"):
        inv = {"reason": native, "at": observed, "detail": doc.get("why")}
    elif native == "late":
        inv = {"reason": "window_ended", "at": observed, "detail": native}
    ring = doc.get("ring")
    return B.make(
        strategy=EC.SF, variant=EC.SF_VARIANT, setup=SFR.SF_SUB, side=SIDE,
        vehicle={"symbol": sym, "direction": "long", "underlying": None}, symbol=sym, session=iso,
        state=state, native_state=native, trigger=B.num(read.get("level")), stop=stop_of(read),
        frame=SFR.SF_FRAME, _entry_bar_t=trig_bar, bar_close_t=bar_close, observed_t=observed, published_t=None,
        publish_lag_s=None, fresh_until=fresh, expiry_t=expiry, max_entry=me, max_entry_why=me_why,
        latest_bar=B.latest_bar(tile.get("bars")), evidence=_evidence(read, doc),
        basis={"collection": SFST.COLL_DAYS, "doc_id": doc.get("_id") or SFST.day_id(iso, sym), "pass_id": pass_id,
               "cron": bool(cron), "read_at": observed, "push_mode": SFR.SF_PUSH_MODE,
               "claim": ({"id": doc.get("_id"), "state": "shadow", "native": "ring"} if ring
                         else {"id": None, "state": "none", "native": None}),
               "modeled": modeled},
        coverage=cov, invalidation=inv, signal_ok=None)


def candidates(db, session, now, *, cron: bool, extra: dict, log_=None) -> dict:
    """{"candidates": {"long": [...]}, "coverage": {"long": block}, "critical": [...]} — `db` = the read-only database
    (readonly.read_db). A day-docs read fault → critical (the caller writes no snapshot)."""
    iso = session.isoformat()[:10] if isinstance(session, (date, datetime)) else str(session)[:10]
    docs = SFST.days_for(iso, db=db)
    critical = [SFST.COLL_DAYS] if docs is None else []
    ok, p = SFST.last_pass(iso, db=db)
    pass_doc = extra.get("pass") if isinstance(extra.get("pass"), dict) else (_pass_doc(p) if ok else None)
    pc = B.pass_cov(pass_doc, now, iso, GC.STALE_AFTER_SEC, fatal=_fatal)
    pid = extra.get("pass_id") if isinstance(extra.get("pass_id"), str) else (
        str((pass_doc or {}).get("_id")) if (pass_doc or {}).get("_id") is not None else None)
    rows = [one(d, iso=iso, now=now, cron=cron, pc=pc, pass_id=pid)
            for d in sorted(docs or [], key=lambda d: str(d.get("symbol") or "")) if isinstance(d, dict)]
    block = {k: pc.get(k) for k in ("pass_at", "pass_stale", "failed", "status", "errors")}
    return {"candidates": {SIDE: rows}, "coverage": {SIDE: block}, "critical": critical}


__all__ = ["candidates", "one", "stop_of", "max_entry"]
