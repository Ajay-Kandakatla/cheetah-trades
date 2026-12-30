"""🔔 The setup watch — what it reads (spec §3.2 / §3.6, 2026-12-30): the docs the two passes stored in this 5-minute step
and the last trades of the Luk pass's own whole-market snapshot. No provider call of its own.

Own projected finds, so a FAULT is None and never an empty list (the engines' own readers soften one into []).
"""
from __future__ import annotations

import logging
import platform
from datetime import datetime
from typing import Callable, Optional

from chart_maps.gajjala import store as GS

from . import classify as CL

log = logging.getLogger("chart_maps.setup_watch.sources")

LUK_FIELDS = ("symbol", "setups", "facts", "refresh_only", "updated_at", "as_of_bar_t1", "as_of_bar_t5")
GG_FIELDS = ("symbol", "listed", "setups", "updated_at")
_PROC_1 = "/proc/1/stat"                              # the container's first process: field 22 = its start time


def _find(c, q: dict, fields) -> Optional[list]:
    if c is None:
        return None
    try:
        return [d for d in c.find(q, {f: 1 for f in fields}) if isinstance(d, dict)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: a source read failed: %s", type(exc).__name__)
        return None


def _coll(store, name: str):
    try:
        return store.coll(name)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: no handle for %s: %s", name, type(exc).__name__)
        return None


def luk_docs(st, session, now) -> Optional[list]:
    """The Luk reads THIS pass wrote (`updated_at` = its clock). None on a fault; [] = the pass wrote none."""
    docs = _find(_coll(st, GS.READS), {"date": CL._iso(session)}, LUK_FIELDS)
    return None if docs is None else [d for d in docs if CL.same_pass(d.get("updated_at"), now)]


def luk_latest(st, session, symbols) -> Optional[dict]:
    """{SYM: read doc} of these names, whatever pass wrote it. None on a fault."""
    docs = _find(_coll(st, GS.READS), {"_id": {"$in": [GS.key(session, s) for s in symbols]}}, LUK_FIELDS)
    return None if docs is None else {str(d.get("symbol")).upper(): d for d in docs if d.get("symbol")}


def luk_screens(st, session, now) -> Optional[dict]:
    """The screens doc THIS pass wrote. None on a fault, none on file, or another pass's."""
    try:
        d = st.screens.find_one({"_id": CL._iso(session)})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: screens read failed: %s", type(exc).__name__)
        return None
    return d if isinstance(d, dict) and CL.same_pass(d.get("at"), now) else None


def gajjala(gg, session) -> dict:
    """{"at": the latest cron pass of this session | None, "list": its read docs | None, "pots": its potentials | None,
    "problem": words | None}. An empty list is a fault here too: that board is never empty once its pass has read."""
    out: dict = {"at": None, "list": None, "pots": None, "problem": None}
    try:
        iso = CL._iso(session)
        latest = gg.latest_cron_pass()
        if isinstance(latest, dict) and latest.get("date") == iso and isinstance(latest.get("at"), datetime):
            out["at"] = CL.utc(latest["at"])
        out["list"] = _find(_coll(gg, GS.READS), {"date": iso}, GG_FIELDS) or None
        out["pots"] = gg.potentials(session)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch: gajjala read failed: %s", type(exc).__name__)
    gone = [w for w, k in (("pass", "at"), ("list", "list"), ("potentials", "pots")) if out[k] is None]
    if gone:
        out["problem"] = "Gajjala's " + ", ".join(gone) + " not read"
    return out


def quotes_of(rows) -> Callable:
    """SYM → its last trade in the pass's snapshot (`sepa.prices.extended_print`), read once and only when asked."""
    memo: dict = {}

    def one(sym: str) -> CL.Quote:
        from sepa import prices
        sym = (sym or "").upper()
        if sym not in memo:
            q = CL.NO_QUOTE
            try:
                ep = prices.extended_print((rows or {}).get(sym))
                if ep:
                    q = CL.Quote(CL.num(ep.get("price")), datetime.fromtimestamp(float(ep["epoch"]), tz=CL.ET))
            except Exception as exc:                            # noqa: BLE001
                log.debug("setup watch: no last trade for %s: %s", sym, type(exc).__name__)
            memo[sym] = q
        return memo[sym]
    return one


def boot_token() -> str:
    """This container's identity: host name and the start time of its first process. "" when unreadable."""
    try:
        with open(_PROC_1, encoding="ascii", errors="replace") as f:
            started = f.read().rsplit(")", 1)[1].split()[19]
        return f"{platform.node()}:{started}"
    except Exception:                                           # noqa: BLE001
        return ""
