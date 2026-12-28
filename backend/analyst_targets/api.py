"""🔭 Analyst targets — the two read-only routes (spec analyst-targets rev 4, §3.4-§3.5; the follow-up spec §4; 2026-12-27).

GET /chart-maps/analyst-targets (the tab) and GET /chart-maps/analyst-targets/map (the chip). Research / watch only. They
live outside `chart_maps/` because that folder is frozen by tests/test_sst_live_unchanged.py.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from auth import current_user_email
from chart_maps.api import _news_fud_reader

router = APIRouter()


@router.get("/chart-maps/analyst-targets")
async def chart_maps_analyst_targets(band: Optional[str] = Query(None), sort: Optional[str] = Query(None),
                                     dir: Optional[str] = Query(None), rating: Optional[str] = Query(None),
                                     sales: Optional[str] = Query(None), symbol: Optional[str] = Query(None),
                                     view: Optional[str] = Query(None), section: Optional[str] = Query(None),
                                     page: Optional[str] = Query(None), ov_score: Optional[str] = Query(None),
                                     ov_adr: Optional[str] = Query(None), ov_price: Optional[str] = Query(None),
                                     ov_cap: Optional[str] = Query(None), ov_ratio: Optional[str] = Query(None),
                                     ov_target: Optional[str] = Query(None),
                                     email: str = Depends(current_user_email)):
    """🔭 Analyst Targets (Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per
    analyst rating yet? create a tab for me in chart maps like Gajjala"). 🔴 Outside Gajjala, research only, not measured
    (analyst_targets.tab.served): stored copies through a read-only handle + at most ONE whole-market quote call a
    minute. One list and one page of it per answer; `view=overlap` = the High ADR overlap at the `ov_*` limits, a research
    filter. Every signed-in user gets the rows; `fud` is added only for the news reports' own readers
    (_news_fud_reader, checked here before any report is read), so the answer is `no-store`. No parameter carries a validator:
    junk = the default. GET only; gates nothing, pushes nothing."""
    from rotation.api import _scrub
    from . import tab as AT
    fud_reader = _news_fud_reader(email)
    limits = {"ov_score": ov_score, "ov_adr": ov_adr, "ov_price": ov_price, "ov_cap": ov_cap, "ov_ratio": ov_ratio,
              "ov_target": ov_target}
    out = await asyncio.to_thread(lambda: AT.served(view=view, section=section, page=page, band=band, sort=sort, direction=dir,
                                                    rating=rating, sales=sales, symbol=symbol, limits=limits, fud_reader=fud_reader))
    return JSONResponse(_scrub(out), headers={"Cache-Control": "no-store"})


@router.get("/chart-maps/analyst-targets/map")
async def chart_maps_analyst_targets_map(symbols: str = Query("")):
    """🔭 The analyst chip of the asked names (Ajay 2026-12-27: "Also to explosive growth and High BETA and BNF and all the
    other tabs add the actual analyst rating"): analyst_targets.tab.map_payload — four finds on a read-only handle, the
    last stored close with its date, no network. Display only.

    422 — no usable ticker. 413 — over the cap, refused whole. 503 — a store is unreachable, so "no analyst data" is
    never said of a name we could not look up."""
    from rotation.api import _scrub
    from . import read as ATR
    from . import tab as AT
    syms = AT.parse(symbols)                                     # a direct call passes the Query object → []
    if not syms:
        return JSONResponse({"detail": AT.BAD_QUERY_TEXT}, status_code=422)
    if len(syms) > AT.MAP_MAX_SYMBOLS:
        return JSONResponse({"detail": AT.too_many_text(len(syms))}, status_code=413)
    try:
        out = await asyncio.to_thread(AT.map_payload, syms)
    except ATR.StoreDown:
        return JSONResponse({"detail": ATR.STORE_DOWN_TEXT}, status_code=503)
    return JSONResponse(_scrub(out))
