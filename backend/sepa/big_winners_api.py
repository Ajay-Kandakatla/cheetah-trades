"""🏆 Big winners — `GET /sepa/big-winners` (spec 3.6, 2026-12-18).

Serves the payload the offline job (`sepa.big_winners_job`) built: one projection read per request, the full doc only
when it was rebuilt. Computes nothing, calls no provider. Always HTTP 200 with a `state` (422 only from the Query
bounds). No per-user dependency (same as `/sepa/dual-momentum`); the charts on the page stay owner-only through the
bars route.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from sepa import big_winners as BW
from sepa import big_winners_store as BWS

API_PATH = "/sepa/big-winners"
router = APIRouter(tags=["sepa"])


@router.get(API_PATH)
async def sepa_big_winners(year: Optional[int] = Query(None, ge=BW.FIRST_YEAR, le=2100),
                           all: int = Query(0, ge=0, le=1)):            # noqa: A002 — the served query name
    body = await asyncio.to_thread(BWS.served, year, bool(all))
    return JSONResponse(BW.scrub(body))
