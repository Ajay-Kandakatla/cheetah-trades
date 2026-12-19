"""⏭️ Next in line — the sessions ledger (Ajay 2026-12-19, "for 2 Yes").

Collection `dm_next_sessions`: ONE doc per closed session, the band the ONE
ranking engine served at the scan after that close —
`{_id: "YYYY-MM-DD", session, lo, hi, symbols: [rank order], n, universe_size,
by, scan_generated_at, built_at}`. No TTL: it is the record.

WHO WRITES. Only `record_after_scan`, called from the fenced hook at the end
of every CLI scan (`sepa.context_refresh.after_scan`) and from this module's
own `__main__`. The API never writes; the tab only reads (`streaks`).

THE DAY OF A DOC = the MODAL last-bar day of the cached frames of the names
the engine just ranked (`session_of`: ONE `prices.bulk_cached_frames` find,
never a fetch). No benchmark frame is read: the scan does not refresh it, so
it can sit a session behind the ranked names. A session whose bar is still
printing (`session_open`) is never recorded. A scan over a smaller universe
never replaces a session's doc built from a larger one (`--symbols` scans).

THE COUNT (`streaks`) = recorded closes in a row in the band, read from ONE
find and walked back on the house calendar (`key_levels.prev_market_day`)
from the last recorded close. No price frame is read; the live build adds
nothing, so a session can never be counted twice. A hole (a missed scan) ends
every run.

Display plumbing only: it gates, sorts, pushes and alerts nothing.
"""
from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from chart_maps import dm_next as DN
from chart_maps import dual_momentum_tab as DMT
from sepa import dual_momentum as DM
from sepa import prices

log = logging.getLogger("chart_maps.dm_next_store")

COLL = "dm_next_sessions"
READ_SESSIONS = DM.LOOKBACKS["return_12m"]      # read window — I/O sizing, NOT a rule
OPEN_SESSIONS = ("premarket", "rth")            # prices.trade_session answers under which today's bar is not a close


def _coll(coll=None):
    """The ledger collection, or None when Mongo is down. Never raises."""
    if coll is not None:
        return coll
    try:
        m = prices._get_mongo()
        if m is None:
            return None
        return m.database[COLL]
    except Exception as exc:                                    # noqa: BLE001
        log.debug("dm next store: no collection: %s", exc)
        return None


def _syms(symbols) -> list:
    out = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in out:
            out.append(s)
    return out


def session_of(symbols, *, frames_fn=None) -> Optional[str]:
    """The MODAL last-bar day (ISO) of the cached frames of `symbols`; a tie
    goes to the newest day. No frame / any failure -> None."""
    try:
        frames = (frames_fn or prices.bulk_cached_frames)(_syms(symbols))
        if not isinstance(frames, dict):
            return None
        days: Counter = Counter()
        for df in frames.values():
            try:
                if df is None or len(df) == 0:
                    continue
                days[prices._day_index(df)[-1].date().isoformat()] += 1
            except Exception:                                   # noqa: BLE001
                continue
        if not days:
            return None
        return max(days.items(), key=lambda kv: (kv[1], kv[0]))[0]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next store: session day unreadable: %s", exc)
        return None


def session_open(session, *, now=None) -> bool:
    """True when `session` is today (ET) and today's bar is still printing."""
    et = DMT._et(now)
    return session == et.date().isoformat() and prices.trade_session(et) in OPEN_SESSIONS


def calendar_days(now=None, n=READ_SESSIONS + 1) -> list:
    """Market days newest first (ISO), from the market day on or before today (ET)."""
    from supply_demand import key_levels as KL
    today = DMT._et(now).date()
    d = KL.prev_market_day(today + timedelta(days=1))
    out = [d.isoformat()]
    while len(out) < int(n):
        d = KL.prev_market_day(d)
        out.append(d.isoformat())
    return out


def _iso_day(session) -> Optional[date]:
    if not isinstance(session, str) or len(session) != 10:
        return None
    try:
        return date.fromisoformat(session)
    except ValueError:
        return None


def _num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def record(session, symbols, *, lo, hi, universe_size, scan_generated_at=None, by="scan",
           coll=None) -> dict:
    """Write the session's doc. {"written": bool, "reason": None | "bad_session" |
    "not_a_market_day" | "smaller_universe" | "store_unavailable" | "write_failed"}.
    Never raises."""
    from supply_demand import key_levels as KL
    d = _iso_day(session)
    if d is None:
        return {"written": False, "reason": "bad_session"}
    try:
        if not KL._is_market_day(d):
            return {"written": False, "reason": "not_a_market_day"}
    except Exception:                                           # noqa: BLE001
        return {"written": False, "reason": "bad_session"}
    c = _coll(coll)
    if c is None:
        return {"written": False, "reason": "store_unavailable"}
    syms = _syms(symbols)
    try:
        held = c.find_one({"_id": session}, {"universe_size": 1})
        held_u = _num((held or {}).get("universe_size")) if isinstance(held, dict) else None
        new_u = _num(universe_size)
        if held_u is not None and (new_u is None or new_u < held_u):
            return {"written": False, "reason": "smaller_universe"}
        doc = {"_id": session, "session": session, "lo": lo, "hi": hi, "symbols": syms,
               "n": len(syms), "universe_size": universe_size, "by": by,
               "scan_generated_at": scan_generated_at,
               "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        c.replace_one({"_id": session}, doc, upsert=True)
        return {"written": True, "reason": None}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next store: write of %s failed: %s", session, exc)
        return {"written": False, "reason": "write_failed"}


def record_after_scan(kind, *, compute_fn=None, frames_fn=None, coll=None, write=True,
                      now=None) -> Optional[dict]:
    """ONE engine pass + ONE cached-frame read, then the session's doc.
    {"session", "n", "universe_size", "sec", "written", "reason"} or None
    (store down — the engine is never called — or an engine error). Never raises."""
    t0 = time.time()
    try:
        c = _coll(coll)
        if c is None:
            return None
        pool = DN.pool_n()
        res = (compute_fn or DM.compute)(top_n=DN.engine_top_n(pool))
        if not isinstance(res, dict) or res.get("error"):
            return None
        picks = res.get("picks")
        if not isinstance(res.get("rows"), list) or not res.get("rows") or not isinstance(picks, list):
            return None
        top, near = DN.split(picks, pool)
        ranked = [DN._sym(p) for p in top] + [DN._sym(p) for p in near]
        s0 = session_of(ranked, frames_fn=frames_fn)
        lo, hi = DN.band(pool)
        out = {"session": s0, "n": len(near), "universe_size": res.get("universe_size"),
               "sec": None, "written": False, "reason": None}
        if s0 is None:
            out["reason"] = "no_session"
        elif session_open(s0, now=now):
            out["reason"] = "session_open"
        elif not write:
            out["reason"] = "dry_run"
        else:
            r = record(s0, [DN._sym(p) for p in near], lo=lo, hi=hi,
                       universe_size=res.get("universe_size"),
                       scan_generated_at=res.get("scan_generated_at"), by=kind, coll=c)
            out.update(written=bool(r.get("written")), reason=r.get("reason"))
        out["sec"] = round(time.time() - t0, 2)
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next store: record after %s failed: %s", kind, exc)
        return None


def _unavailable(reason: str, asof=None) -> dict:
    return {"available": False, "reason": reason, "sessions": {}, "capped": [],
            "asof": asof, "since": None}


def streaks(symbols, *, lo, hi, coll=None, now=None) -> dict:
    """Recorded closes in a row in the band (lo, hi], per symbol, from ONE find.
    {"available", "reason", "sessions": {SYM: n}, "capped": [SYM], "asof", "since"}.
    Never raises; reads no price frame."""
    c = _coll(coll)
    if c is None:
        return _unavailable("store_unavailable")
    try:
        days = calendar_days(now)
        today = DMT._et(now).date().isoformat()
        have: dict = {}
        for doc in c.find({"_id": {"$in": days}, "lo": lo, "hi": hi}, {"symbols": 1}):
            have[str(doc.get("_id"))] = set(_syms(doc.get("symbols") or []))
        if days[0] in have:
            a = 0
        elif days[0] == today and len(days) > 1 and days[1] in have:
            a = 1
        elif not have:
            return _unavailable("no_record")
        else:
            return _unavailable("missed", asof=max(have))
        window = days[a:a + READ_SESSIONS]
        since = window[0]
        for d in window:
            if d not in have:
                break
            since = d
        sessions: dict = {}
        capped = []
        for sym in _syms(symbols):
            n = 0
            for d in window:
                if d in have and sym in have[d]:
                    n += 1
                else:
                    break
            sessions[sym] = n
            if n >= READ_SESSIONS:
                capped.append(sym)
        return {"available": True, "reason": None, "sessions": sessions, "capped": capped,
                "asof": days[a], "since": since}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next store: streak read failed: %s", exc)
        return _unavailable("read_failed")


if __name__ == "__main__":                                     # pragma: no cover
    import argparse
    import json

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description="Record the ⏭️ Next in line band for the last closed session.")
    ap.add_argument("--dry-run", action="store_true", help="rank and date the session, write nothing")
    args = ap.parse_args()
    print(json.dumps(record_after_scan("manual", write=not args.dry_run), indent=2, default=str))
