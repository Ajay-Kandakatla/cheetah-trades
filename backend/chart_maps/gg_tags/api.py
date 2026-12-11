"""🏷 GG tape + premarket tags — the owner-only routes (spec tapetags §3.6; tapetap rev 2 §3.6, package be-on-tap,
2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags". His pick 2026-12-10:
"🅿️ now, tape on tap".

  * `GET /chart-maps/gajjala/tape-tags?symbols=A,B,C` (PATH) — PRIMARY OWNER ONLY, the loud_api.py pattern:
    `maybe_current_user` + `ollama_chat.api.is_primary_admin`. Anyone else — another email, no email, or a direct call
    that receives the `Depends` OBJECT — gets exactly {"state": "owner_only", "rows": {}} and NOTHING is read.
  * The owner's body is `serve.payload` (🅿️ only: ONE stored-read find + ONE pass-doc read, scrubbed, never a fetch,
    never a 500), built inside ONE `asyncio.to_thread`, served with `Cache-Control: no-store`.
  * `GET /chart-maps/gajjala/tape-tags/read?symbol=SYM` (PATH_READ) — the SAME owner gate; ONE name's tape tags, read
    now by `on_tap.read` inside ONE `asyncio.to_thread` (one on-tap name at a time, single-flight per name, kept for
    the 5-minute bucket). Anyone else gets owner_only and on_tap is never imported or called. A client that
    disconnects does not stop the thread: the read finishes and is kept, so the next open is a cache hit.
  * INFO ONLY — never a filter, sort, gate, push, alert, lane or Auto-Pilot input. The router is included by main.py.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import maybe_current_user

from chart_maps.gg_tags import serve as SV

PATH = "/chart-maps/gajjala/tape-tags"
PATH_READ = PATH + "/read"           # == FE lib/ggTapeTags.GG_TAPE_READ_PATH (contract)
NO_STORE = {"Cache-Control": "no-store"}

router = APIRouter(tags=["chart-maps"])


def owner_only() -> dict:
    return {"state": "owner_only", "rows": {}}


def _is_owner(email) -> bool:
    if not isinstance(email, str) or not email.strip():
        return False
    from ollama_chat.api import is_primary_admin                 # lazy: tests monkeypatch it
    try:
        return bool(is_primary_admin(email))
    except Exception:                                           # noqa: BLE001
        return False


@router.get(PATH)
async def tape_tags(symbols: Optional[str] = None, email: Optional[str] = Depends(maybe_current_user)):
    """🏷 the stored tags of `symbols`. A direct call (container smoke test) receives the Depends OBJECT → owner_only."""
    if not _is_owner(email):
        return owner_only()
    body = await asyncio.to_thread(SV.payload, symbols if isinstance(symbols, str) else "")
    return JSONResponse(body, headers=dict(NO_STORE))


@router.get(PATH_READ)
async def tape_read_one(symbol: Optional[str] = None, email: Optional[str] = Depends(maybe_current_user)):
    """🏷 ONE name's tape tags, read now. Not the owner (another email, none, the Depends OBJECT) → owner_only();
    on_tap is never imported or called for them."""
    if not _is_owner(email):
        return owner_only()
    from chart_maps.gg_tags import on_tap as OT
    body = await asyncio.to_thread(OT.read, symbol if isinstance(symbol, str) else "")
    return JSONResponse(body, headers=dict(NO_STORE))
