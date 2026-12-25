"""🥇 Entry feed — Luk long and ↓ short reads → candidates (BUILD SPEC entry-quality 2026-12-23 §4, §5 B1).

Reads ONLY (through readonly.read_store_luk): `luk_reads`, `luk_short_reads`, `luk_alerts`, `luk_short_alerts`,
`luk_passes` "latest_cron" (unless the hook hands `extra["pass"]`), `luk_ledger`. Never a fetch, never a write. Long and
short rows are two lists (two snapshot docs), never pooled.

State (§4): `aplus` AND `GA.pushable(read, frames, now, variant=LUK)` → current_aplus (the frames = the read doc's own
`as_of_bar_t1` / `as_of_bar_t5`; a 1-minute A+ that is not the latest closed 1-minute bar reads previous_aplus — the
most conservative reading of "the same test"); other `aplus` and `triggered` → previous_aplus; `stopped` → stopped;
`listed` for his chase (detectors.chase_why) → missed, any other listing → invalidated; `none` → watching.

Claims (merge point M2): today's `SHADOW:LUK:…` docs → shadow; a doc on the plain key with `mode == "owner_5m"` (the
owner_5m worktree's luk/alerts.py) → "owner_5m:<its state>"; a short's `luk_short_alerts` doc → shadow.

Numbers, all by name:
  fresh_until = bar_close_t + GA.max_entry_age_sec(LUK);
  expiry_t    = min(fresh_until, the regular open + LUK_TRIGGER_WINDOW_END_MIN (pullback / ORH / pullback short) or
                + LUK_PARABOLIC_WINDOW_MIN (parabolic short); the inside-day PDH (LUK_PDH_WINDOW "rth") ends at the
                house regular close); an entry bar luk.alerts.outside_rth refuses expires at its close;
  the session's close (2026-12-25): an entry bar luk.alerts.outside_rth refuses, or a clock at / after the session's
              regular close (the house calendar), is never current_aplus — an A+ reads previous_aplus with the
              invalidation "window_ended". That is the watch ending, never a stop and never a trade exit;
  max_entry   long: the low of day × (1 + LUK_NO_CHASE_PCT / 100) (his 3%, constants.py:100);
              short: null — no chase bound in his words (HIS CALL #13), so a short is never ok.
UNMEASURED.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from catalysts.medical.reaction import rth_close_time
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import variant as GV
from chart_maps.luk import alerts as LA
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as LDT
from chart_maps.luk import shorts as LSH
from chart_maps.luk import store as LS
from chart_maps.luk import variant as LV
from chart_maps.luk.variant import LUK
from daytrading.data import ET_RTH_OPEN

from . import build as B
from . import constants as EC
from . import schema as SC

log = logging.getLogger("chart_maps.entry_feed.normalize_luk")

LONG, SHORT = "long", "short"
STRUCTURAL_SOURCES = (LDT.SRC_LOD, LDT.SRC_ENTRY_5M, LSH.SRC_HOD)   # "lod", "entry_candle_5m_low", "hod"
STOP_CITE = {LDT.SRC_LOD: "the low of day (lS9zbnLi1Gg 0:38:40)",
             LDT.SRC_ENTRY_5M: "the entry 5-minute candle's low (lS9zbnLi1Gg 0:38:02, his 5% switch)",
             LSH.SRC_HOD: "the high of day (-XRflzsd2H0 1:32:55 \"set the stop at at the high of the day\")"}
MAX_ENTRY_RULE = "low of day × (1 + LUK_NO_CHASE_PCT / 100)"
MAX_ENTRY_CITE = "LUK VKNEJA5r8zw [0:24:39] \"more than 3% from the low of day\" — luk/constants.py LUK_NO_CHASE_PCT"
SHORT_NO_BOUND_WHY = "no chase bound in his words for a short (HIS CALL #13) — never an execution candidate"
NO_LOD_WHY = "no low of day on the read — no bound"
OWNER_5M_MODE = "owner_5m"
SESSION_CLOSED = "session_closed"                              # the window_ended detail once the session is over
PER_SYMBOL_ERRORS = ("read:", "short:")
OK_ERRORS = {LONG: ("shorts",), SHORT: ("alerts",)}          # the other side's step failing never fails this side
SETUP_WINDOW = {"pullback_reversal": "LUK_TRIGGER_WINDOW_END_MIN", "opening_range_high": "LUK_TRIGGER_WINDOW_END_MIN",
                "pullback_short": "LUK_TRIGGER_WINDOW_END_MIN", "parabolic_short": "LUK_PARABOLIC_WINDOW_MIN",
                "inside_day_pdh": None}                       # None = LC.LUK_PDH_WINDOW ("rth") — ends at the close


def _fatal_for(side: str):
    def f(errors: list) -> list:
        return [e for e in errors if not e.startswith(PER_SYMBOL_ERRORS) and e not in OK_ERRORS[side]]
    return f


def window_end(setup: str, session) -> Optional[dict]:
    """The setup's entry-window end on `session` (constants by NAME, read at call time); an unknown setup → None."""
    if setup not in SETUP_WINDOW:
        return None
    try:
        d = date.fromisoformat(str(session)[:10])
    except ValueError:
        return None
    name = SETUP_WINDOW[setup]
    if name is None:
        return B.stamp(datetime.combine(d, rth_close_time(d), tzinfo=GA.ET))
    mins = getattr(LC, name, None)
    if B.num(mins) is None:
        return None
    return B.stamp(datetime.combine(d, ET_RTH_OPEN, tzinfo=GA.ET) + timedelta(minutes=float(mins)))


def session_closed(session, now) -> bool:
    """`now` is at or after the session's regular close (13:00 on a half day). An unreadable clock / session → True
    (nothing is current on an unknown clock)."""
    n = B.aware(now)
    try:
        d = date.fromisoformat(str(session)[:10])
    except ValueError:
        return True
    return n is None or n >= datetime.combine(d, rth_close_time(d), tzinfo=GA.ET)


def max_entry(side: str, r: dict) -> tuple:
    if side == SHORT:
        return None, SHORT_NO_BOUND_WHY
    lod = B.num(r.get("lod"))
    pct = B.num(LC.LUK_NO_CHASE_PCT)
    if lod is None or lod <= 0 or pct is None:
        return None, NO_LOD_WHY
    px = LG._D(lod) * (1 + LG._D(pct) / 100)
    return {"px": float(px), "rule": MAX_ENTRY_RULE, "cite": MAX_ENTRY_CITE}, None


def claim_of(side: str, alerts: Optional[dict], iso: str, sym: str, setup: str) -> dict:
    if alerts is None:
        return {"id": None, "state": "none", "native": "read_failed"}
    live = GA.claim_key(iso, sym, setup, LUK)
    sk = GA.shadow_key(iso, sym, setup, LUK)
    if sk in alerts:
        return {"id": sk, "state": "shadow", "native": (alerts[sk] or {}).get("state")}
    if side == LONG and live in alerts:
        d = alerts[live] or {}
        nat = d.get("state")
        if d.get("mode") == OWNER_5M_MODE:
            return {"id": live, "state": f"{SC.OWNER_5M_PREFIX}{nat}", "native": nat}
        return {"id": live, "state": "pushed" if nat == "pushed" else "refused", "native": nat}
    refused = sorted(k for k in alerts if isinstance(k, str) and (k.startswith(live + "#") or k.startswith(sk + "#")))
    if refused:
        return {"id": refused[0], "state": "refused", "native": refused[0].split("#", 1)[1]}
    return {"id": None, "state": "none", "native": None}


def _by_id(coll_fn, iso: str) -> Optional[dict]:
    try:
        coll = coll_fn()
        docs = coll.find({"date": iso}) if coll is not None else None
    except Exception:                                               # noqa: BLE001 — logged by the ReadLog
        return None
    if docs is None:
        return None
    return {d.get("_id"): d for d in docs if isinstance(d, dict) and d.get("_id")}


def _invalidation(native, r: dict, state: str, chase: bool, outside: bool, pc: dict, at,
                  closed: bool = False) -> Optional[dict]:
    if native == "stopped":
        return {"reason": "stop_printed", "at": at, "detail": r.get("entry_bar_t")}
    if native == "listed":
        return {"reason": "chase" if chase else "not_aplus", "at": at, "detail": r.get("listed_why")}
    if state in ("current_aplus", "previous_aplus"):
        if outside:
            return {"reason": "window_ended", "at": at, "detail": LA.SUPPRESSED_OUTSIDE_RTH}
        if closed:
            return {"reason": "window_ended", "at": at, "detail": SESSION_CLOSED}
        if r.get("r_usd") is None and LG.plan_of(*_plan_args(r))[0] != LG.PLANS[0]:
            return {"reason": "no_plan", "at": at, "detail": None}
        if state == "current_aplus" and pc.get("failed"):
            return {"reason": "pass_failed", "at": at, "detail": pc.get("status")}
    return None


def _plan_args(r: dict) -> tuple:
    """(high, low) for ledger.plan_of: a long's (trigger, stop), a short's (stop, trigger)."""
    t, s = B.num(r.get("trigger")), B.num(r.get("stop"))
    return (s, t) if r.get("side") == SHORT else (t, s)


def vehicle_of(side: str, sym: str, doc: dict) -> dict:
    if side == LONG:
        return {"symbol": sym, "direction": "long", "underlying": None}
    inv = doc.get("vehicle") if isinstance(doc.get("vehicle"), str) else LC.LUK_SHORT_VEHICLES.get(sym)
    if inv:
        return {"symbol": str(inv).upper(), "direction": "long_inverse_etf", "underlying": sym}
    return {"symbol": sym, "direction": "short", "underlying": None}


def one(doc: dict, setup: str, r, side: str, *, iso: str, now, cron: bool, pc: dict, alerts, mode: str,
        pass_id) -> dict:
    r = r if isinstance(r, dict) else {}
    r = dict(r, side=r.get("side") or side)
    sym = str(doc.get("symbol") or "").upper()
    native = r.get("state") if "state" in r else None
    frame = r.get("frame") or LUK.primary
    entry_t = r.get("entry_bar_t") or None
    frames = {"1m": doc.get("as_of_bar_t1"), "5m": doc.get("as_of_bar_t5")}
    try:
        push = bool(GA.pushable(dict(r, setup=setup), frames, now=now, variant=LUK))
    except Exception:                                               # noqa: BLE001
        push = False
    outside = bool(entry_t) and LA.outside_rth(entry_t, iso, frame)
    closed = session_closed(iso, now)
    push = push and not outside and not closed                      # 2026-12-25: never current after the close
    chase = native == "listed" and r.get("listed_why") == LDT.chase_why()
    state = SC.feed_state(EC.LUK, side, native, pushable=push, chase=chase)
    bar_close = B.bar_stamp(entry_t) if entry_t else None
    fresh = B.plus(bar_close, GA.max_entry_age_sec(LUK)) if bar_close else None
    if bar_close is None:
        expiry = None
    elif outside:
        expiry = bar_close
    else:
        expiry = B.earliest(fresh, window_end(setup, iso))
    trig, stop_px = B.num(r.get("trigger")), B.num(r.get("stop"))
    src = r.get("stop_src")
    me, me_why = max_entry(side, r)
    observed = B.stamp(doc.get("updated_at"))
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    cov = B.coverage(pc, read_doc=doc, now=now, bars_through=frames.get(frame), halts=None,
                     on_demand=bool(doc.get("on_demand")))
    if doc.get("refresh_only") and cov["reason"] is None:
        cov["reason"] = "not_reread"                                # a board re-read's setups were never gated
    return B.make(
        strategy=EC.LUK, variant=LUK.key, setup=setup, side=side, vehicle=vehicle_of(side, sym, doc), symbol=sym,
        session=iso, state=state, native_state=native, trigger=trig,
        stop={"px": stop_px, "source": src if src in SC.STOP_SOURCES else None,
              "structural": stop_px is not None and src in STRUCTURAL_SOURCES, "cap_applied": False,
              "cite": STOP_CITE.get(src)},
        frame=frame, _entry_bar_t=entry_t, bar_close_t=bar_close, observed_t=observed, published_t=None,
        publish_lag_s=None, fresh_until=fresh, expiry_t=expiry, max_entry=me, max_entry_why=me_why,
        latest_bar=B.latest_bar(tile.get("bars5")) if frame == "5m" else None,
        evidence=B.evidence_of(r, ("reason", "listed_why")),
        basis={"collection": LS.SHORT_READS if side == SHORT else LS.READS,
               "doc_id": doc.get("_id") or f"{iso}|{sym}", "pass_id": pass_id,
               "cron": bool(cron) and not doc.get("on_demand"), "read_at": observed, "push_mode": mode,
               "claim": claim_of(side, alerts, iso, sym, setup), "modeled": False},
        coverage=cov, invalidation=_invalidation(native, r, state, chase, outside, pc, observed, closed),
        signal_ok=None)


def fill(doc: dict, *, iso: str, pc: dict, mode: str) -> Optional[dict]:
    """One 🏁 luk_ledger row of the session (a modeled fill) → a history candidate on its own side; never a signal."""
    if not isinstance(doc, dict) or not doc.get("setup"):
        return None
    side = SHORT if doc.get("setup") in LC.LUK_SHORT_SETUPS else LONG
    a = doc.get("alert") if isinstance(doc.get("alert"), dict) else {}
    sym = str(doc.get("symbol") or "").upper()
    trig, stop_px = B.num(a.get("trigger")), B.num(a.get("stop"))
    return B.make(
        strategy=EC.LUK, variant=LUK.key, setup=doc.get("setup"), side=side,
        vehicle=vehicle_of(side, sym, {}), symbol=sym, session=iso, state="modeled_fill",
        native_state=doc.get("kind") or "ledger", trigger=trig,
        stop={"px": stop_px, "source": None, "structural": False, "cap_applied": False, "cite": None},
        frame=a.get("frame"), _entry_bar_t=a.get("at") or EC.ID_PENDING, bar_close_t=None,
        observed_t=B.stamp(a.get("at")), published_t=None, publish_lag_s=None, fresh_until=None, expiry_t=None,
        max_entry=None, max_entry_why="a 🏁 modeled fill is history, never an entry", latest_bar=None, evidence=[],
        basis={"collection": LS.LEDGER, "doc_id": doc.get("_id"), "pass_id": None, "cron": False,
               "read_at": B.stamp(doc.get("graded_at")), "push_mode": mode,
               "claim": {"id": None, "state": "none", "native": None}, "modeled": True},
        coverage={"pass_at": pc.get("pass_at"), "pass_stale": bool(pc.get("pass_stale")), "bars_through": None,
                  "halts": None, "reason": None},
        invalidation=None, signal_ok=None)


def candidates(st, session, now, *, cron: bool, extra: dict, log_=None) -> dict:
    """{"candidates": {"long": [...], "short": [...]}, "coverage": {side: block}, "critical": [...]} — `st` = the
    read-only LukStore (readonly.read_store_luk). `extra["sides"]` (optional) limits the sides built (B3's short hook
    publishes the short side only)."""
    iso = session.isoformat()[:10] if isinstance(session, (date, datetime)) else str(session)[:10]
    sides = tuple(s for s in (extra.get("sides") or (LONG, SHORT)) if s in (LONG, SHORT))
    pass_doc = extra.get("pass") if isinstance(extra.get("pass"), dict) else st.latest_cron_pass()
    stale = GV.stale_after_sec(LUK)
    pid = extra.get("pass_id") if isinstance(extra.get("pass_id"), str) else (
        f"{iso}|{B.aware(now).astimezone(GA.ET).strftime('%H:%M')}" if cron and B.aware(now) is not None else None)
    out = {"candidates": {}, "coverage": {}, "critical": []}
    fills = [c for c in (fill(d, iso=iso, pc={}, mode=LV.push_mode()) for d in (st.ledger_docs([iso]) or []))
             if c is not None]
    for side in sides:
        pc = B.pass_cov(pass_doc, now, iso, stale, fatal=_fatal_for(side))
        if side == LONG:
            docs, phys = st.reads(iso) or [], LS.READS
            alerts, mode = _by_id(st.alerts_coll, iso), LV.push_mode()
            order = LC.SETUPS
        else:
            docs, phys = st.short_reads(iso) or [], LS.SHORT_READS
            alerts, mode = _by_id(st.short_alerts_coll, iso), "shadow"   # short_gate: shadow by construction
            order = LC.LUK_SHORT_SETUPS
        if log_ is not None and log_.faulted(phys):
            out["critical"].append(phys)
        rows = []
        for doc in docs:
            if not isinstance(doc, dict) or not doc.get("symbol"):
                continue
            setups = doc.get("setups")
            if not isinstance(setups, dict):
                continue
            for setup in sorted(setups, key=lambda s: (order.index(s) if s in order else len(order), s)):
                rows.append(one(doc, setup, setups[setup], side, iso=iso, now=now, cron=cron, pc=pc,
                                alerts=alerts, mode=mode, pass_id=pid))
        for c in fills:
            if c["side"] == side:
                c = dict(c, coverage=dict(c["coverage"], pass_at=pc.get("pass_at"),
                                          pass_stale=bool(pc.get("pass_stale"))))
                rows.append(c)
        out["candidates"][side] = rows
        out["coverage"][side] = {k: pc.get(k) for k in ("pass_at", "pass_stale", "failed", "status", "errors")}
    return out


__all__ = ["candidates", "one", "fill", "claim_of", "max_entry", "window_end", "session_closed", "vehicle_of"]
