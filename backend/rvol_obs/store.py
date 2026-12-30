"""The one writer of the relative-volume observations (2026-12-30). Ships OFF: with constants.MODE "off" no function here
touches the database.

Insert-once by `_id`, like the demand alerts' claim, with one difference on purpose: it fails CLOSED. A write that did not
answer is counted `failed`, never recorded; the next build tries the same key, and if the first write had landed it reads
`dup`. Either way one document. No delete, no expiry, no index of its own.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

from chart_maps import bnf_dip_tab as BT
from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import engine as EN
from rvol_obs import events as EV
from rvol_obs import sources as SRC

log = logging.getLogger("rvol_obs.store")


def _coll():
    try:
        d = SRC.db()
        return None if d is None else d[C.COLL]
    except Exception:                                           # noqa: BLE001
        return None


def _recorded_sessions(coll, events: list) -> dict:
    """{(symbol, kind): the recorded sessions up to the newest of these events}. Only with a cooldown set."""
    newest = max(e["session"] for e in events)
    out: dict = {}
    for d in coll.find({"symbol": {"$in": sorted({e["symbol"] for e in events})},
                        "kind": {"$in": sorted({e["kind"] for e in events})}},
                       {"symbol": 1, "kind": 1, "session": 1}):
        k, s = (d.get("symbol"), d.get("kind")), d.get("session")
        if s and s <= newest:
            out.setdefault(k, set()).add(s)
    return out


def _blocked(e: dict, seen: dict) -> bool:
    n, sessions = C.COOLDOWN_SESSIONS, seen.get((e["symbol"], e["kind"]), ())
    before = [s for s in sessions if s < e["session"]]
    if n is None or not before or e["session"] in sessions:     # already recorded: the write only adds a board's tag
        return False
    days = [d.isoformat() for d in BT.session_days(date.fromisoformat(e["session"]), int(n) + 1)]
    return EV.cooldown_blocks(max(before), e["session"], days, int(n))


def record(events: list, *, coll=None, now: Optional[datetime] = None) -> dict:
    """{"recorded", "dup", "failed"}. An observation held back by a cooldown is in none of the three."""
    out = {"recorded": 0, "dup": 0, "failed": 0}
    if C.mode() != "shadow" or not events:
        return out
    coll = _coll() if coll is None else coll
    if coll is None:
        out["failed"] = len(events)
        return out
    seen: dict = {}
    if C.COOLDOWN_SESSIONS is not None:
        try:
            seen = _recorded_sessions(coll, events)
        except Exception as exc:                                # noqa: BLE001 — unknown is not "none"
            log.warning("rvol_obs: cooldown read failed: %s", type(exc).__name__)
            out["failed"] = len(events)
            return out
    stamp = (now or datetime.now(BR.ET)).isoformat(timespec="seconds")
    for e in sorted(events, key=lambda x: (x["session"], x["_id"])):
        if _blocked(e, seen):
            continue
        doc = {k: v for k, v in e.items() if k != "cohorts"}
        try:
            res = coll.update_one({"_id": e["_id"]}, {"$setOnInsert": dict(doc, claimed_at=stamp),
                                                      "$addToSet": {"cohorts": e["cohorts"][0]}}, upsert=True)
        except Exception as exc:                                # noqa: BLE001
            log.warning("rvol_obs: an observation was not written: %s", type(exc).__name__)
            out["failed"] += 1
            continue
        if getattr(res, "upserted_id", None) is not None:
            out["recorded"] += 1
        elif getattr(res, "matched_count", 0):
            out["dup"] += 1
        else:
            out["failed"] += 1
            continue
        seen.setdefault((e["symbol"], e["kind"]), set()).add(e["session"])
    return out


def listing(sessions, symbols, *, coll=None) -> tuple:
    """(could it be read, the stored documents of `sessions` for `symbols`) — by `_id` range, so it needs no index."""
    if C.mode() != "shadow":
        return True, []
    want = set(symbols)
    if not want or not sessions:
        return True, []
    coll = _coll() if coll is None else coll
    if coll is None:
        return False, []
    out = []
    try:
        for s in sorted({EN.iso_day(x) for x in sessions}, reverse=True):
            head = f"{C.KEY_PREFIX}:{s}"
            out += [d for d in coll.find({"_id": {"$gte": head + "|", "$lt": head + "}"}})      # "}" follows "|"
                    if d.get("symbol") in want]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs: the observations could not be listed: %s", type(exc).__name__)
        return False, []
    return True, out
