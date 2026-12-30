"""The observation log behind the boards (2026-12-30). Imported only when constants.MODE is "shadow"; it ships "off".

It sees a crossing only when someone OPENS one of the three boards: there is no job behind it, so a day with no visit
leaves no record. A session's volume is final only after the next day's price update, so every open looks at two
sessions: the board's own close and the one before it, each recorded under its own date and only once settled.

What a board shows is cut to that board: its own names, its own tags. A name on another board is never said, to anyone.
"""
from __future__ import annotations

import logging
from datetime import date

from rvol_obs import constants as C
from rvol_obs import engine as EN
from rvol_obs import events as EV
from rvol_obs import read as RR
from rvol_obs import store
from supply_demand.timeframes import HALF_DAYS

log = logging.getLogger("rvol_obs.log")

ITEM_KEYS = ("session", "symbol", "kind", "threshold", "rvol", "prior_session", "prior_rvol", "delta", "context",
             "half_day")


def _norm(sym) -> str:
    return str(sym or "").strip().upper()


def _before(fresh: dict, day: date, as_of: date) -> dict:
    """The reads of `day`, the market day before `as_of`, from the frames in hand."""
    days, half = RR.prior_days(day), frozenset(HALF_DAYS)
    return {s: RR.read_frame(df, written_epoch=epoch, cut=as_of, as_of=day, days=days, half_days=half)
            for s, (df, epoch) in fresh.items()}


def run(board: str, *, as_of: date, rows, reads: dict, fresh: dict) -> dict:
    """The block's `events`. `rows` = [(symbol, section)] of this payload, `reads` = its served reads, `fresh` =
    {SYM: (stored frame, save time)} of the names read just now ({} when the reads came from the memo)."""
    tags = {_norm(s): C.tag(board, sec) for s, sec in rows}
    prev = RR.prior_days(as_of)[-1]
    if fresh:
        now_reads = {_norm(s): r for s, r in reads.items() if _norm(s) in fresh}
        found = (EV.events_for(_before(fresh, prev, as_of), tags=tags, session=prev.isoformat())
                 + EV.events_for(now_reads, tags=tags, session=as_of.isoformat()))
        got = store.record(found)
        if found:
            log.info("rvol_obs %s: %d observations, %s", board, len(found), got)
    ok, docs = store.listing([prev, as_of], tags)
    items = []
    for d in docs:
        own = [t for t in (d.get("cohorts") or []) if C.board_of(t) == board]
        if own:                                                 # none of its own -> only another board saw it: not said
            items.append({**{k: d.get(k) for k in ITEM_KEYS}, "tags": sorted(own)})
    items.sort(key=lambda x: (x["symbol"], x["kind"]))
    items.sort(key=lambda x: x["session"], reverse=True)
    return {"mode": C.mode(), "state": "ready" if ok else "unreadable", "items": items}
