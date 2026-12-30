"""Which reads are an observation (2026-12-30). PURE. Ships unused: constants.MODE is "off".

One observation per (session, name, kind). The boards a name is on are tags on it, never part of its key. Only a SETTLED
read counts: a session's volume that can still change is never recorded.
"""
from __future__ import annotations

from typing import Optional, Sequence

from rvol_obs import constants as C
from rvol_obs import engine as EN


def event_key(session: str, symbol: str, kind: str) -> str:
    """"RV:2026-12-28|CCC|cross"."""
    return f"{C.KEY_PREFIX}:{session}|{symbol}|{kind}"


def events_for(reads: dict, *, tags: dict, session: str) -> list:
    """One document per observation (all but `claimed_at`). `reads` = {SYM: a read of `session`}, `tags` = {SYM: tag};
    a name without a tag is on no board and is not recorded."""
    out = []
    for sym in sorted(reads):
        r, tag = reads[sym], tags.get(sym)
        if tag is None or r["state"] != EN.OK or r["settled"] is not True or r["as_of"] != session:
            continue
        for kind, hit, level in (("cross", r["crossed"], EN.spike_mult()),
                                 ("accel", r["accelerated"], C.ACCEL_DELTA_MIN)):
            if hit is not True or level is None:
                continue
            out.append({"_id": event_key(session, sym, kind), "v": C.VERSION, "session": session, "symbol": sym,
                        "kind": kind, "cohorts": [tag], "threshold": level, "rvol": r["rvol"],
                        "prior_session": r["prior_as_of"], "prior_rvol": r["prior_rvol"], "delta": r["delta"],
                        "volume": r["volume"], "dollar_turnover": r["dollar_turnover"], "context": r["context"],
                        "close_loc_pct": r["close_loc_pct"], "half_day": dict(r["half_day"]), "settled": True,
                        "bar_written_at": r["written_at"], "mode": C.mode(), "observation_only": True})
    return out


def cooldown_blocks(last: Optional[str], session: str, days: Sequence[str], n: Optional[int]) -> bool:
    """True when `session` is one of the `n` market days after `last`. `days` = market days, oldest first, holding both
    unless `last` is older than all of them. None (as shipped) never blocks; the same session is the same observation,
    never a repeat."""
    if n is None or last is None or last >= session:
        return False
    after = [d for d in days if last < d <= session]
    return len(after) <= n and (last in days)
