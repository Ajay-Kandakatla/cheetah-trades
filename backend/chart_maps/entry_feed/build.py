"""🧭 Entry feed — the candidate builder and THE signal rule (BUILD SPEC entry-quality 2026-12-23 §5 B1).

`signal_ok(c, now)` is pure and is computed TWICE: at publish (the publisher's wall clock) and again at serve (the
request's wall clock, `recompute`). The planner (Phase C) computes it a third time with its own clock and then applies
what the feed never does: the Pounce allow-list (`POUNCE_ELIGIBLE`, HIS CALL #1) and the lane's tighter signal age
(`POUNCE_SIGNAL_MAX_AGE_SEC`, HIS CALL #12). The feed reads neither.

THE SIGNAL RULE — True only when ALL hold (`now` = the caller's wall clock, an aware datetime):
  state == "current_aplus";
  bar_close_t is in `session`, and `now` is the same ET date (owner_5m.fresh_5m's same-session test);
  0 <= now − bar_close_t <= fresh_until − bar_close_t (a future bar is never fresh — owner_5m's `0 <= age`);
  stop.structural is True (and stop.px is a number);
  max_entry is not null;
  coverage.reason is None and coverage.pass_stale is False;
  basis.modeled is False and basis.cron is True.
Added here, the most conservative reading of the spec (nothing new can pass): the trigger is a number, expiry_t is
known and `now` is not past it, and the row carries no invalidation. Every missing input reads NOT ok — never ok.

Merge point M6 (spec §8b): when owner_5m lands, the same-session / age checks may import `owner_5m.fresh_5m`'s.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from chart_maps.gajjala import alerts as GA

from . import constants as EC
from . import schema as SC

log = logging.getLogger("chart_maps.entry_feed.build")

UTC = timezone.utc
ET = GA.ET


# ── clocks ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def aware(x) -> Optional[datetime]:
    """A datetime (naive = UTC, the Mongo client's habit), an ISO string, or a {"utc": …} stamp → an aware UTC datetime.
    Anything else → None."""
    if isinstance(x, dict):
        x = x.get("utc")
    if isinstance(x, str):
        try:
            x = datetime.fromisoformat(x)
        except ValueError:
            return None
    if isinstance(x, datetime):
        return (x.replace(tzinfo=UTC) if x.tzinfo is None else x).astimezone(UTC)
    return None


def stamp(x) -> Optional[dict]:
    """{"utc": ISO, "et": ISO} of any spelling `aware` reads; None when it reads nothing."""
    d = aware(x)
    if d is None:
        return None
    return {"utc": d.isoformat(), "et": d.astimezone(ET).isoformat()}


def bar_stamp(entry_bar_t) -> Optional[dict]:
    """An ET bar stamp ("YYYY-MM-DD HH:MM" = the bar's CLOSE, the house rule — GA.bar_close_et) → stamp()."""
    d = GA.bar_close_et(entry_bar_t)
    return stamp(d) if d is not None else None


def plus(st: Optional[dict], seconds) -> Optional[dict]:
    d = aware(st)
    if d is None or not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
        return None
    return stamp(d + timedelta(seconds=float(seconds)))


def earliest(*stamps) -> Optional[dict]:
    """The earliest of the stamps; ANY missing one → None (an unknown window end never widens a window)."""
    ds = [aware(s) for s in stamps]
    if not ds or any(d is None for d in ds):
        return None
    return stamp(min(ds))


def lag_s(later, earlier) -> Optional[float]:
    a, b = aware(later), aware(earlier)
    if a is None or b is None:
        return None
    return round((a - b).total_seconds(), 3)


def et_at(session, hhmm) -> Optional[dict]:
    """The ET wall time `hhmm` ("HH:MM" or a time) on `session` → stamp()."""
    try:
        d = date.fromisoformat(str(session)[:10])
        if isinstance(hhmm, str):
            h, m = hhmm.split(":")[:2]
            t = datetime(d.year, d.month, d.day, int(h), int(m), tzinfo=ET)
        else:
            t = datetime.combine(d, hhmm, tzinfo=ET)
    except Exception:                                               # noqa: BLE001
        return None
    return stamp(t)


def num(x) -> Optional[float]:
    """A finite number (never a bool) → float; anything else → None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


# ── shared parts of a candidate ────────────────────────────────────────────────────────────────────────────────────
def evidence_of(read: dict, why_keys=("reason", "listed_why")) -> list:
    """The source's own criteria rows {key, label, ok, value_text, need_text} + its *_why strings as rows keyed
    "why:<name>" (ok None). No score, no ranking."""
    rows = []
    for c in (read or {}).get("criteria") or []:
        if not isinstance(c, dict):
            continue
        ok = c.get("ok")
        rows.append({"key": c.get("key"), "label": c.get("label"), "ok": ok if ok in (True, False) else None,
                     "value_text": c.get("value") if c.get("value") is not None else c.get("value_text"),
                     "need_text": c.get("need") if c.get("need") is not None else c.get("need_text")})
    for k in why_keys:
        v = (read or {}).get(k)
        if isinstance(v, str) and v:
            rows.append({"key": f"why:{k}", "label": k, "ok": None, "value_text": v, "need_text": ""})
    return rows


def latest_bar(bars) -> Optional[dict]:
    """The last stored tile bar {t,o,h,l,c,v} (never fetched); None when the tile has none."""
    if not isinstance(bars, list) or not bars:
        return None
    b = bars[-1]
    if not isinstance(b, dict):
        return None
    return {k: b.get(k) for k in SC.BAR_KEYS}


def pass_cov(pass_doc, now: datetime, session, stale_sec, *, fatal) -> dict:
    """The coverage block of one pass doc (the pass the feed was published from). `fatal(errors)` → the errors that
    make the pass a failure for this side. -> {pass_at, pass_stale, failed, status, errors}. A missing doc, a missing
    `at`, another session's doc, a doc from the future or one older than `stale_sec` → stale; a status other than "ok"
    or any fatal error → failed."""
    p = pass_doc if isinstance(pass_doc, dict) else None
    at = aware((p or {}).get("at"))
    n = aware(now)
    iso = str(session)[:10]
    this = p is not None and str(p.get("date") or p.get("session") or "")[:10] == iso
    age = (n - at).total_seconds() if (at is not None and n is not None) else None
    stale = (p is None or at is None or not this or age is None or age < 0
             or not isinstance(stale_sec, (int, float)) or age > stale_sec)
    errors = [str(e) for e in ((p or {}).get("errors") or []) if e is not None]
    bad = list(fatal(errors)) if callable(fatal) else errors
    status = (p or {}).get("status") if p is not None else None
    return {"pass_at": stamp(at), "pass_stale": bool(stale), "failed": p is None or status != "ok" or bool(bad),
            "status": status, "errors": errors}


def coverage(pc: dict, *, read_doc, now, bars_through, halts=None, on_demand=False) -> dict:
    """The candidate's coverage block. reason: the read is from an on-demand pass → "on_demand"; not written by the
    pass at `now` (updated_at within 1 s, gajjala.tab.read_of_pass's rule) → "not_reread"; the pass failed →
    "missing_data"; the pass is stale → "stale"; else None."""
    upd = aware((read_doc or {}).get("updated_at"))
    n = aware(now)
    this = upd is not None and n is not None and abs((n - upd).total_seconds()) < 1
    if on_demand:
        reason = "on_demand"
    elif not this:
        reason = "not_reread"
    elif pc.get("failed"):
        reason = "missing_data"
    elif pc.get("pass_stale"):
        reason = "stale"
    else:
        reason = None
    return {"pass_at": pc.get("pass_at"), "pass_stale": bool(pc.get("pass_stale")), "bars_through": bars_through,
            "halts": halts, "reason": reason}


def halts_block(extra) -> dict:
    """The GG pass's own halt read (B2 hands `extra.halts`): {read_ok, read_at, session_date}. Absent → read_ok False
    (no stamp = unknown, never "clear")."""
    h = (extra or {}).get("halts") if isinstance(extra, dict) else None
    if not isinstance(h, dict):
        return {"read_ok": False, "read_at": None, "session_date": None}
    return {"read_ok": h.get("read_ok") is True, "read_at": stamp(h.get("read_at")),
            "session_date": str(h.get("session_date"))[:10] if h.get("session_date") else None}


def make(**parts) -> dict:
    """One candidate: the id + setup_day_key from the parts, every CANDIDATE_KEY present (missing → None)."""
    c = dict(parts)
    c["id"] = SC.candidate_id(c.get("strategy"), c.get("variant"), c.get("side"), c.get("setup"), c.get("symbol"),
                              c.get("session"), c.get("frame"), c.pop("_entry_bar_t", None))
    c["setup_day_key"] = SC.setup_day_key(c.get("session"), c.get("symbol"), c.get("strategy"), c.get("side"),
                                          c.get("setup"))
    c["history_kind"] = SC.history_kind(c.get("state"))
    return SC.ordered(c)


def finish(c: dict, published_t, *, now=None) -> dict:
    """Stamp `published_t` (the WALL clock at publish — owner_5m.dispatch_now's pattern), `publish_lag_s` =
    published_t − bar_close_t, and `signal_ok` judged at published_t (or `now`)."""
    out = dict(c)
    out["published_t"] = stamp(published_t)
    out["publish_lag_s"] = lag_s(published_t, out.get("bar_close_t"))
    out["signal_ok"] = signal_ok(out, now if now is not None else published_t)
    return SC.ordered(out)


# ── THE signal rule ────────────────────────────────────────────────────────────────────────────────────────────────
def signal_ok(c, now) -> dict:
    """{ok, why_not} — see the module docstring. Pure; never raises."""
    try:
        return _signal_ok(c, now)
    except Exception as exc:                                        # noqa: BLE001 — a malformed row is never ok
        return {"ok": False, "why_not": [f"error:{type(exc).__name__}"]}


def _signal_ok(c, now) -> dict:
    if not SC.is_candidate(c):
        return {"ok": False, "why_not": ["not_a_candidate"]}
    why: list = []
    n = aware(now) if isinstance(now, datetime) and now.tzinfo is not None else None
    if n is None:
        why.append("no_clock")
    if c.get("state") != "current_aplus":
        why.append(f"state:{c.get('state')}")
    bc = aware(c.get("bar_close_t"))
    fu = aware(c.get("fresh_until"))
    ex = aware(c.get("expiry_t"))
    if bc is None:
        why.append("no_bar_close")
    elif n is not None:
        bc_day = bc.astimezone(ET).date().isoformat()
        if bc_day != str(c.get("session") or "")[:10]:
            why.append("bar_not_in_session")
        if n.astimezone(ET).date().isoformat() != bc_day:
            why.append("not_same_session")
        age = (n - bc).total_seconds()
        if age < 0:
            why.append("future_bar")
        if fu is None:
            why.append("no_fresh_until")
        elif age > (fu - bc).total_seconds():
            why.append("not_fresh")
    if ex is None:
        why.append("no_expiry")
    elif n is not None and n > ex:
        why.append("expired")
    stop = c.get("stop") if isinstance(c.get("stop"), dict) else {}
    if num(stop.get("px")) is None:
        why.append("no_stop")
    if stop.get("structural") is not True:
        why.append("stop_not_structural")
    if num(c.get("trigger")) is None:
        why.append("no_trigger")
    me = c.get("max_entry")
    if not isinstance(me, dict) or num(me.get("px")) is None:
        why.append("no_max_entry")
    cov = c.get("coverage") if isinstance(c.get("coverage"), dict) else None
    if cov is None:
        why.append("no_coverage")
    else:
        if cov.get("reason") is not None:
            why.append(f"coverage:{cov.get('reason')}")
        if cov.get("pass_stale") is not False:
            why.append("pass_stale")
    basis = c.get("basis") if isinstance(c.get("basis"), dict) else {}
    if basis.get("modeled") is not False:
        why.append("modeled")
    if basis.get("cron") is not True:
        why.append("not_cron")
    inv = c.get("invalidation")
    if inv is not None:
        why.append(f"invalidated:{(inv or {}).get('reason') if isinstance(inv, dict) else inv}")
    return {"ok": not why, "why_not": why}


def recompute(c: dict, now) -> dict:
    """Serve time: a copy with `age_s` (now − bar_close_t) and `signal_ok` judged with the REQUEST's clock."""
    out = dict(c) if isinstance(c, dict) else {}
    out["age_s"] = lag_s(now, out.get("bar_close_t"))
    out["signal_ok"] = signal_ok(c, now)
    return {k: out.get(k) for k in SC.SERVE_KEYS}


# ── one strategy's candidates ──────────────────────────────────────────────────────────────────────────────────────
def build(strategy: str, src, session, now: datetime, *, cron: bool, extra=None, published_t=None, log_=None) -> dict:
    """{"candidates": {side: [candidate…]}, "coverage": {side: pass block}, "critical": [coll…]} for one strategy.
    `src` = the READ-ONLY store / db (readonly.py). `published_t` (the wall clock) stamps every row; None → `now`."""
    from . import normalize_gg, normalize_luk, normalize_sf
    mod = {EC.GG: normalize_gg, EC.LUK: normalize_luk, EC.SF: normalize_sf}.get(strategy)
    if mod is None:
        raise ValueError(f"unknown strategy {strategy!r}")
    out = mod.candidates(src, session, now, cron=cron, extra=extra if isinstance(extra, dict) else {}, log_=log_)
    pub = published_t if published_t is not None else now
    out["candidates"] = {side: [finish(c, pub) for c in rows] for side, rows in out["candidates"].items()}
    return out


__all__ = ["aware", "stamp", "bar_stamp", "plus", "earliest", "lag_s", "et_at", "num", "evidence_of", "latest_bar",
           "pass_cov", "coverage", "halts_block", "make", "finish", "signal_ok", "recompute", "build"]
