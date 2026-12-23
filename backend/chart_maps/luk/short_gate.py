"""🥇 Luk ↓ shorts — the whole short "alert" path: every short A+ is RECORDED in shadow, and that is all (2026-12-22,
spec luk-shorts §3.5).

Ajay 2026-12-22: "Build the short section, display only? [yes]". This module rings nothing and has no sender: it
composes no payload, reads no delivery mode and imports nothing that delivers. It is shadow by construction — no
setting anywhere can make a short A+ leave this module as anything but one `luk_short_alerts` doc. The records live
in their own collection (never `luk_alerts`), so the /alerts shadow count, the long gate and every reader of the long
records cannot see them.

For each A+ read of the pass, in (entry bar, LC.LUK_SHORT_SETUPS order, symbol) order:
  not fresh (`gajjala.alerts.is_fresh` under the Luk variant)   → `late`, nothing written
  no plan (`plan_of(stop, trigger)` not ok: a short's stop sits ABOVE its trigger) → `no_risk`, nothing written
  a dry / on-demand pass                                         → `dry`, nothing written
  else ONE `store.claim_short_alert(shadow id, doc)`:
     True  (this call inserted it)  → `shadow`
     False (already on file)        → `claimed_before`
     None  (it did not land)        → `failed` — a record that did not land is never counted as recorded [C12]
The id is `gajjala.alerts.shadow_key(session, SYM, setup, LUK)`; the setup name keeps it apart from every long id.
UNMEASURED: nothing here trades, sizes or enters a lane.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala.ledger import plan_of

from . import constants as LC
from .variant import LUK

log = logging.getLogger("chart_maps.luk.short_gate")

COUNT_KEYS = ("aplus", "shadow", "claimed_before", "late", "no_risk", "dry", "failed")
SIDE = "short"
STATE = "shadow"
NOTE = GA.SHADOW_NOTE


def _candidates(reads: dict) -> list:
    """Every A+ of the pass: (entry bar, short-setup order, symbol, setup, read)."""
    order = {s: i for i, s in enumerate(LC.LUK_SHORT_SETUPS)}
    out = []
    for sym, by_setup in (reads or {}).items():
        for setup, r in (by_setup or {}).items():
            if setup in order and isinstance(r, dict) and r.get("state") == "aplus":
                out.append((str(r.get("entry_bar_t") or ""), order[setup], str(sym).upper(), setup, r))
    out.sort(key=lambda x: x[:4])
    return out


def run_pass(reads: dict, now: datetime, session, *, store, dry: bool = False, ctx: Optional[dict] = None) -> dict:
    """Record every fresh short A+ of this pass in shadow. `reads` = {SYM: {short setup: Read}}; `ctx` = {SYM: {"price"}};
    `store` = the LukStore (`claim_short_alert`). `dry` → nothing written (every recordable A+ counted `dry`).
    -> counts (COUNT_KEYS)."""
    ctx = ctx or {}
    counts = {k: 0 for k in COUNT_KEYS}
    session_iso = GA._session_iso(session)
    for entry_t, _o, sym, setup, r in _candidates(reads):
        counts["aplus"] += 1
        if not GA.is_fresh(r, now, LUK):
            counts["late"] += 1
            continue
        plan, _r = plan_of(r.get("stop"), r.get("trigger"))
        if plan != "ok":
            counts["no_risk"] += 1
            continue
        if dry:
            counts["dry"] += 1
            continue
        doc = {"date": session_iso, "symbol": sym, "setup": setup, "side": SIDE, "state": STATE,
               "at": now.isoformat(), "claimed_at": datetime.now(timezone.utc).isoformat(),
               "trigger": r.get("trigger"), "stop": r.get("stop"), "price": (ctx.get(sym) or {}).get("price"),
               "frame": r.get("frame"), "entry_bar_t": entry_t, "note": NOTE}
        got = None
        try:
            got = store.claim_short_alert(GA.shadow_key(session, sym, setup, LUK), doc) if store is not None else None
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk short record failed for %s %s: %s", sym, setup, type(exc).__name__)
            got = None
        if got is True:
            counts["shadow"] += 1
        elif got is False:
            counts["claimed_before"] += 1
        else:
            counts["failed"] += 1
    return counts


__all__ = ["COUNT_KEYS", "run_pass"]
