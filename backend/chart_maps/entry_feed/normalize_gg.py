"""🧭 Entry feed — 🚩 Gajjala (GG5) reads → candidates (BUILD SPEC entry-quality 2026-12-23 §4, §5 B1).

Reads ONLY (through readonly.read_store_gg): `gajjala_reads` (the session's read docs), `gajjala_passes` "latest_cron"
(unless the hook hands its own pass block in `extra["pass"]`), `gajjala_alerts` (the claim of each row),
`gajjala_ledger` (🏁 modeled fills of the session) — and the GG pass's own halt read, handed in `extra["halts"]` (B2).
Never a fetch, never a write.

State (§4): `aplus` AND `GA.pushable(read, frames, now)` (the A+ gate's own test, alerts.py:230) → current_aplus;
any other `aplus` and `triggered` → previous_aplus; `stopped` → stopped; `invalid` / `partial` → invalidated (the
failed K rule kept); `none` → watching; `forming` → forming; anything else → unknown.

Numbers, all by name:
  fresh_until = bar_close_t + GA.max_entry_age_sec(GG5) (alerts.py:138 — the house 330 s, not the lane's cap);
  expiry_t    = min(fresh_until, the GG lane's last-order time = rth_close_time − GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN,
                gajjala_entry.py:102, MINE HIS CALL #22 there); a bar GA.window_reason refuses expires at its close;
  max_entry   = trigger + GAJJALA_MISSED_R × R (gajjala_entry.py:101, MINE HIS CALL #9 there), R = ledger.plan_of.
The GG lane's constants are read lazily (the chart_maps.gajjala.latency precedent); unreadable → max_entry null and
expiry null, so nothing passes. UNMEASURED.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from catalysts.medical.reaction import rth_close_time
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV

from . import build as B
from . import constants as EC
from . import schema as SC

log = logging.getLogger("chart_maps.entry_feed.normalize_gg")

SIDE = "long"
STOP_SOURCE = "gg_alert"
STOP_CITE = "the read's own stop — his base / prior-bar low (GG S8 34:45 \"stop loss would be the low of the base\")"
MAX_ENTRY_RULE = "trigger + GAJJALA_MISSED_R × R"
MAX_ENTRY_CITE = "trading/gajjala_entry.py GAJJALA_MISSED_R — MINE, HIS CALL #9 of the GG lane; UNMEASURED"
LANE_UNREADABLE = "the GG lane's constants could not be read — no bound, nothing passes"
NO_PLAN_WHY = "no plan — ledger.plan_of is not ok for this trigger and stop"
TILE_BARS = {"5m": "bars5", "15m": "bars15"}
LEDGER_KIND = LG.KINDS[1]                                    # "aplus" — the 🚩 A+ rows (never a 🧠 potential row)
OK_ERRORS = ("halts",)                                       # a halts fault → halts.read_ok False, not a failed pass


def _fatal(errors: list) -> list:
    return [e for e in errors if e not in OK_ERRORS]


def lane_numbers() -> Optional[tuple]:
    """(GAJJALA_MISSED_R, GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN) read off the GG lane module at CALL time; None when it
    cannot be read."""
    try:
        from trading import gajjala_entry as GE                     # lazy: chart_maps.gajjala.latency does the same
        return float(GE.GAJJALA_MISSED_R), float(GE.GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("entry feed: GG lane constants unreadable: %s", type(exc).__name__)
        return None


def lane_end(session, cutoff_min) -> Optional[dict]:
    """The GG lane's last-order time on `session`: the house regular close (13:00 on a half day) − cutoff."""
    try:
        d = date.fromisoformat(str(session)[:10])
        close = datetime.combine(d, rth_close_time(d), tzinfo=GA.ET)
        return B.stamp(close - timedelta(minutes=float(cutoff_min)))
    except Exception:                                               # noqa: BLE001
        return None


def max_entry(trigger, stop, lane) -> tuple:
    """({px, rule, cite}, None) | (None, why)."""
    if lane is None:
        return None, LANE_UNREADABLE
    plan, r = LG.plan_of(trigger, stop)
    if plan != LG.PLANS[0] or not r:
        return None, NO_PLAN_WHY
    px = LG._D(trigger) + LG._D(lane[0]) * LG._D(r)
    return {"px": float(px), "rule": MAX_ENTRY_RULE, "cite": MAX_ENTRY_CITE}, None


def claim_of(alerts: Optional[dict], iso: str, sym: str, setup: str) -> dict:
    """The row's claim in `gajjala_alerts`: SHADOW:GG:… → shadow; GG:… → pushed when it rang, else refused (the native
    word kept); a `{key}#{state}` refusal record → refused; nothing → none. Unreadable alerts → none ("read_failed")."""
    if alerts is None:
        return {"id": None, "state": "none", "native": "read_failed"}
    live = GA.claim_key(iso, sym, setup, GV.GG5)
    sk = GA.shadow_key(iso, sym, setup, GV.GG5)
    if sk in alerts:
        return {"id": sk, "state": "shadow", "native": (alerts[sk] or {}).get("state")}
    if live in alerts:
        nat = (alerts[live] or {}).get("state")
        return {"id": live, "state": "pushed" if nat == "pushed" else "refused", "native": nat}
    refused = sorted(k for k in alerts if isinstance(k, str) and k.startswith(live + "#"))
    if refused:
        return {"id": refused[0], "state": "refused", "native": refused[0].split("#", 1)[1]}
    return {"id": None, "state": "none", "native": None}


def _alerts(st, iso: str) -> Optional[dict]:
    try:
        coll = st.alerts_coll()
        docs = coll.find({"date": iso}) if coll is not None else None
    except Exception:                                               # noqa: BLE001 — logged by the ReadLog
        return None
    if docs is None:
        return None
    return {d.get("_id"): d for d in docs if isinstance(d, dict) and d.get("_id")}


def _pass_id(extra: dict, pass_doc, iso: str, now, cron: bool) -> Optional[str]:
    """The pass this row was published from: extra["pass_id"]; else, on a cron pass, the id GS.record_pass gives it
    ("{date}|{ET HH:MM}" of the pass clock — INFERENCE: the hook runs before the pass doc is written); else None."""
    if isinstance(extra.get("pass_id"), str):
        return extra["pass_id"]
    n = B.aware(now)
    if cron and n is not None:
        return f"{iso}|{n.astimezone(GA.ET).strftime('%H:%M')}"
    return None


def _invalidation(native, r: dict, wr: Optional[str], plan_ok: bool, pc: dict, state: str, at) -> Optional[dict]:
    if native == "stopped":
        return {"reason": "stop_printed", "at": at, "detail": r.get("entry_bar_t")}
    if native in ("invalid", "partial"):
        miss = [m for m in (r.get("missed") or []) if isinstance(m, str)]
        return {"reason": "rule_failed", "at": at, "detail": miss or (r.get("reason") or None)}
    if state in ("current_aplus", "previous_aplus"):
        if wr is not None:
            return {"reason": "window_ended", "at": at, "detail": wr}
        if not plan_ok:
            return {"reason": "no_plan", "at": at, "detail": None}
        if state == "current_aplus" and pc.get("failed"):
            return {"reason": "pass_failed", "at": at, "detail": pc.get("status")}
    return None


def one(doc: dict, setup: str, r, *, iso: str, now, cron: bool, pc: dict, halts: dict, alerts, lane, mode: str,
        pass_id) -> dict:
    """One read row → one candidate (unpublished — build.finish stamps published_t and signal_ok)."""
    v = GV.GG5
    r = r if isinstance(r, dict) else {}
    sym = str(doc.get("symbol") or "").upper()
    native = r.get("state") if "state" in r else None
    frame = r.get("frame") or v.primary
    entry_t = r.get("entry_bar_t") or None
    frames = {"5m": doc.get("as_of_bar_t5"), "15m": doc.get("as_of_bar_t15")}
    try:
        push = bool(GA.pushable(dict(r, setup=setup), frames, now=now, variant=v))
    except Exception:                                               # noqa: BLE001
        push = False
    state = SC.feed_state(EC.GG, SIDE, native, pushable=push)
    bar_close = B.bar_stamp(entry_t) if entry_t else None
    fresh = B.plus(bar_close, GA.max_entry_age_sec(v)) if bar_close else None
    wr = GA.window_reason(entry_t, iso, frame) if entry_t else None
    if bar_close is None or lane is None:
        expiry = None
    elif wr is not None:
        expiry = bar_close                                          # a bar the A+ gate's window refuses expires at once
    else:
        expiry = B.earliest(fresh, lane_end(iso, lane[1]))
    trig, stop_px = B.num(r.get("trigger")), B.num(r.get("stop"))
    me, me_why = max_entry(trig, stop_px, lane)
    plan_ok = LG.plan_of(trig, stop_px)[0] == LG.PLANS[0]
    observed = B.stamp(doc.get("updated_at"))
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    evidence = B.evidence_of(r, ("reason",))
    miss = [m for m in (r.get("missed") or []) if isinstance(m, str)]
    if miss:
        evidence.append({"key": "why:missed", "label": "missed", "ok": False, "value_text": ", ".join(miss),
                         "need_text": ""})
    return B.make(
        strategy=EC.GG, variant=v.key, setup=setup, side=SIDE,
        vehicle={"symbol": sym, "direction": "long", "underlying": None}, symbol=sym, session=iso,
        state=state, native_state=native, trigger=trig,
        stop={"px": stop_px, "source": STOP_SOURCE, "structural": stop_px is not None, "cap_applied": False,
              "cite": STOP_CITE},
        frame=frame, _entry_bar_t=entry_t, bar_close_t=bar_close, observed_t=observed, published_t=None,
        publish_lag_s=None, fresh_until=fresh, expiry_t=expiry, max_entry=me, max_entry_why=me_why,
        latest_bar=B.latest_bar(tile.get(TILE_BARS.get(frame, "bars5"))), evidence=evidence,
        basis={"collection": GS.READS, "doc_id": doc.get("_id") or GS.key(iso, sym), "pass_id": pass_id,
               "cron": bool(cron) and not doc.get("on_demand"), "read_at": observed, "push_mode": mode,
               "claim": claim_of(alerts, iso, sym, setup), "modeled": False},
        coverage=B.coverage(pc, read_doc=doc, now=now, bars_through=frames.get(frame), halts=halts,
                            on_demand=bool(doc.get("on_demand"))),
        invalidation=_invalidation(native, r, wr, plan_ok, pc, state, observed),
        signal_ok=None)


def fill(doc: dict, *, iso: str, pc: dict, mode: str) -> Optional[dict]:
    """One 🏁 ledger row of the session (a modeled fill, gross) → a history candidate; never a signal."""
    if not isinstance(doc, dict) or doc.get("kind") != LEDGER_KIND:
        return None
    a = doc.get("alert") if isinstance(doc.get("alert"), dict) else {}
    sym = str(doc.get("symbol") or "").upper()
    setup = doc.get("setup")
    trig, stop_px = B.num(a.get("trigger")), B.num(a.get("stop"))
    return B.make(
        strategy=EC.GG, variant=GV.GG5.key, setup=setup, side=SIDE,
        vehicle={"symbol": sym, "direction": "long", "underlying": None}, symbol=sym, session=iso,
        state="modeled_fill", native_state=doc.get("line") or LEDGER_KIND, trigger=trig,
        stop={"px": stop_px, "source": STOP_SOURCE, "structural": stop_px is not None, "cap_applied": False,
              "cite": STOP_CITE},
        frame=None, _entry_bar_t=a.get("at") or EC.ID_PENDING, bar_close_t=None, observed_t=B.stamp(a.get("at")),
        published_t=None, publish_lag_s=None, fresh_until=None, expiry_t=None, max_entry=None,
        max_entry_why="a 🏁 modeled fill is history, never an entry", latest_bar=None, evidence=[],
        basis={"collection": GS.LEDGER, "doc_id": doc.get("_id"), "pass_id": None, "cron": False,
               "read_at": B.stamp(doc.get("graded_at")), "push_mode": mode,
               "claim": {"id": None, "state": "none", "native": None}, "modeled": True},
        coverage={"pass_at": pc.get("pass_at"), "pass_stale": bool(pc.get("pass_stale")), "bars_through": None,
                  "halts": None, "reason": None},
        invalidation=None, signal_ok=None)


def candidates(st, session, now, *, cron: bool, extra: dict, log_=None) -> dict:
    """{"candidates": {"long": [...]}, "coverage": {"long": pass block}, "critical": [...]} — `st` = the read-only GG5
    store (readonly.read_store_gg)."""
    iso = str(session)[:10] if not isinstance(session, (date, datetime)) else session.isoformat()[:10]
    docs = st.reads(iso) or []
    critical = [GS.READS] if (log_ is not None and log_.faulted(GS.READS)) else []
    pass_doc = extra.get("pass") if isinstance(extra.get("pass"), dict) else st.latest_cron_pass()
    pc = B.pass_cov(pass_doc, now, iso, GV.stale_after_sec(GV.GG5), fatal=_fatal)
    alerts = _alerts(st, iso)
    halts = B.halts_block(extra)
    mode = GA.push_mode(GV.GG5)
    lane = lane_numbers()
    pid = _pass_id(extra, pass_doc, iso, now, cron)
    rows = []
    for doc in docs:
        if not isinstance(doc, dict) or not doc.get("symbol"):
            continue
        setups = doc.get("setups")
        if not isinstance(setups, dict):
            continue
        for setup in sorted(setups, key=lambda s: (GC.SETUPS.index(s) if s in GC.SETUPS else len(GC.SETUPS), s)):
            rows.append(one(doc, setup, setups[setup], iso=iso, now=now, cron=cron, pc=pc, halts=halts,
                            alerts=alerts, lane=lane, mode=mode, pass_id=pid))
    for d in st.ledger_docs([iso]) or []:
        c = fill(d, iso=iso, pc=pc, mode=mode)
        if c is not None:
            rows.append(c)
    block = {k: pc.get(k) for k in ("pass_at", "pass_stale", "failed", "status", "errors")}
    block["halts"] = halts
    return {"candidates": {SIDE: rows}, "coverage": {SIDE: block}, "critical": critical}


__all__ = ["candidates", "one", "fill", "claim_of", "max_entry", "lane_numbers", "lane_end"]
