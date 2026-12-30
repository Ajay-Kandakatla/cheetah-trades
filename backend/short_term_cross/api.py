"""Short-Term Cross: its one route (2026-12-30, spec st_cross rev 2 §3.9, WP-3). GET only; writes nothing, gates nothing,
pushes nothing. Off, or for anyone but the owner, the answer is {"status": "off"} and nothing is read."""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import is_admin_email, maybe_current_user

from . import tab

router = APIRouter()


@router.get(tab.API_PATH, include_in_schema=False)
async def chart_maps_short_term_cross(email: Optional[str] = Depends(maybe_current_user)):
    """Names whose EMA9 closed over the EMA30 or the EMA21 in the last sessions, on saved closed daily bars. Research only,
    not measured, outside Gajjala's method (Ajay via Dot, 2026-12-30)."""
    from rotation.api import _scrub
    body = await asyncio.to_thread(tab.served) if tab.ST_CROSS_ON and is_admin_email(email) else tab.OFF
    return JSONResponse(_scrub(body), headers={"Cache-Control": "no-store"})
