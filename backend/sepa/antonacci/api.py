"""Antonacci tab: the read-only route (spec antonacci 2026-12-24 §3, WP-I). The router line in `main.py` is WP-K's.

  GET /sepa/antonacci   switch off (`ANTONACCI_ON`, False, read at call time) -> {"state": "off"}; nothing is read
                        and the build module is not even imported. Switch on -> the board (`build.build_reply`),
                        built in a worker thread. `industry_filter` (default off) adds "beats its industry ETF" as an
                        extra gate; the industry comparison is shown either way.

Signed-out requests are refused like the neighbouring /sepa routes (`auth.current_user_email`). NaN never reaches a
reply (SEPA Short Term's `clean`, imported). Never writes, pushes or trades.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from auth import current_user_email
from sepa.antonacci import constants as K

router = APIRouter()

OFF = {"state": "off"}


def antonacci_reply(*, now: Optional[datetime] = None, industry_filter: bool = False, readers=None) -> dict:
    """The body of GET /sepa/antonacci (sync; the route runs it in a thread)."""
    if not K.antonacci_on():
        return dict(OFF)
    from sepa.antonacci import build as BLD
    from sepa.short_term.api import clean
    return clean(BLD.build_reply(now=now, industry_filter=bool(industry_filter), readers=readers))


@router.get("/sepa/antonacci")
async def sepa_antonacci(
    industry_filter: bool = Query(False, description="also require beating the industry ETF (default off)"),
    email: str = Depends(current_user_email),
):
    """Antonacci industry trends: research, unmeasured, no proven edge. Read-only."""
    if not K.antonacci_on():
        return JSONResponse(dict(OFF))
    body = await asyncio.to_thread(antonacci_reply, industry_filter=industry_filter)
    return JSONResponse(body)


__all__ = ["router", "antonacci_reply", "OFF"]
