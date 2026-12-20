"""📅 Long Term — `GET /chart-maps/long-term` (spec §3.10, WP-RUN, 2026-11-12).

Ajay 2026-11-12, verbatim: "Save this entire list for me. In a New tab - Long Term - …" and "Yeah I wanna find out the
ones that are actually great in fundamentals and growth and sales and no debt but not growing in price action yet.."

PRIMARY OWNER ONLY (critique C10, HIS CALL §7 #11): `ollama_chat.api.is_primary_admin` of the forwarded X-User-Email
(`auth.maybe_current_user`), the `chart_maps/api.py` gajjala pattern. Anyone else — another email, no email, or a
direct call that receives the `Depends` OBJECT — gets exactly `{state: "owner_only", reason, title}` with HTTP 200 and
nothing is read for them: no seed, no Mongo, no cached close.

The owner's GET reads stored docs only (the weekly runs + the forward record) plus ONE request-time cache read: the 🧭
names' closed cached closes (`sources.pankaj_closes`, a single `bulk_cached_frames` find, never a fetch). It never
builds a week (`weekly.run` / `sources.load_all` are not called here). Every failure answers HTTP 200 with a reason.

🔔 2026-11-12 (pkzone spec §3.7): the owner's GET also reads the zone pass's stored session doc
(`long_term_zone_state`, one find) for the `zones.alert` block — still never a fetch, never a snapshot; the latch
collection is never touched here. Ajay 2026-11-12: "add an alert list when stocks reach Pankaj's zones …".

🎯 2026-11-14 (ltenter spec §3.4): the ONE closes read now covers Pankaj's names ∪ every saved name with a Gabbar band
(`zones.zone_symbols`); the 🧭 strip / 🔔 block get the Pankaj subset only, the per-row `zone` block gets all of it.
Ajay 2026-11-14: "Make a enterable check box in longterm stocks with zone and filters please".

🧭 2026-12-20: Pankaj's CURRENT zones are his ZonesTrader app's (`zonestrader.load` beside the seed; a fault of that
file is an error payload, never the 2026-11-12 zones). The ONE closes read covers every name he lists ∪ every row name
with a zone (`zones.zone_symbols(seed, pk, order, row_names)`). Ajay 2026-12-20, verbatim: "match pankaj's new zones
please from his app".
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends

from auth import maybe_current_user

from . import constants as C

log = logging.getLogger("long_term_list.api")
ET = ZoneInfo("America/New_York")

router = APIRouter(tags=["chart-maps"])


def _owner_only() -> dict:
    from . import payload as PL
    return PL.owner_only_payload()


def _is_owner(email) -> bool:
    if not isinstance(email, str) or not email.strip():
        return False
    from ollama_chat.api import is_primary_admin                 # lazy: tests monkeypatch it
    try:
        return bool(is_primary_admin(email))
    except Exception:                                           # noqa: BLE001
        return False


def _is_shared_viewer(email) -> bool:
    """👥 2026-11-18: one of C.SHARED_VIEWER_EMAILS (case-insensitive, trimmed). Anything else → False."""
    if not isinstance(email, str) or not email.strip():
        return False
    return email.strip().lower() in C.SHARED_VIEWER_EMAILS


def owner_payload(now: Optional[datetime] = None, *, db=None) -> dict:
    """The owner's payload. Never raises (state "error" + reason)."""
    from . import payload as PL
    from . import seed as SEED
    from . import sources as SRC
    from . import store as ST
    from . import zonestrader as ZT
    now = now or datetime.now(ET)
    try:
        try:
            seed = SEED.load()
        except SEED.SeedChanged as exc:
            return PL.error_payload(f"The saved list file changed: {exc}")
        except Exception as exc:                                # noqa: BLE001
            return PL.error_payload(f"The saved list file could not be read: {type(exc).__name__}")
        try:
            zt = ZT.load()
            pk, order = ZT.current(seed, zt)
        except SEED.SeedChanged as exc:                         # ZT.ZtSeedChanged is a SeedChanged
            return PL.error_payload(f"Pankaj's zones file could not be used: {exc}")
        baseline = SEED.load_baseline()
        cs = ST.colls(db)
        runs = ST.runs_desc(cs["runs"]) if cs else []
        fwd = ST.forward_docs(cs["forward"]) if cs else []
        pankaj = set(pk)                                         # 2026-12-20: every name he lists now
        try:
            from . import zones as Z
            names = ZT.row_names(seed, pk)
            syms = sorted(pankaj | set(Z.zone_symbols(seed, pk, order, names)))   # ONE read over Pankaj ∪ Gabbar names
            closes = SRC.pankaj_closes(syms, now)
        except Exception as exc:                                # noqa: BLE001
            log.warning("chart-maps/long-term: 🧭 closes unreadable: %s", exc)
            closes = {}
        closes = closes if isinstance(closes, dict) else {}
        pk_closes = {s: c for s, c in closes.items() if s in pankaj}
        zone_live = zone_day = ls = None
        try:
            from . import zone_watch as ZW
            ls = ZW.log_session(now)
            zc = ST.zone_colls(db)
            zone_day = ST.zone_state(zc["state"], ls) if zc else None
            zone_live = ZW.serve_state(zone_day, now)
        except Exception as exc:                                # noqa: BLE001
            log.warning("chart-maps/long-term: 🔔 zone state unreadable: %s", exc)
        return PL.build_payload(seed, baseline, runs, fwd, pk_closes, now=now, owner=True, zone_live=zone_live,
                                zone_day=zone_day, log_session=ls, zone_closes_all=closes, zt=zt)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("chart-maps/long-term: payload failed: %s", exc)
        return PL.error_payload(f"The Long Term list could not be built: {type(exc).__name__}")


@router.get(C.API_PATH)
async def long_term(email: Optional[str] = Depends(maybe_current_user)):
    """📅 Long Term — the owner + C.SHARED_VIEWER_EMAILS (2026-11-18), stored docs + the 🧭 request-time close read. UNMEASURED; none of these lists is a
    signal. A direct call (container smoke test) receives the Depends OBJECT and is served as a non-owner."""
    if not (_is_owner(email) or _is_shared_viewer(email)):      # 👥 2026-11-18: + C.SHARED_VIEWER_EMAILS (read-only)
        return _owner_only()
    from growth.api import _scrub
    return _scrub(await asyncio.to_thread(owner_payload))
