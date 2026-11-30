"""📑 Playbook cheat sheet — the ONE picture route (spec vpa cheat sheet §3.3, WP-be, 2026-11-29).

Ajay 2026-11-29 (Sun), verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next to
the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · then: "So on
thie table I wanna see what the Candle is like and volume is like".

  * `GET|HEAD /chart-maps/replays/playbook/sheet/{film}/{name}` — the bytes of a picture of the SERVED build only
    (`playbook_sheet.resolve_sheet`), through Starlette's own `FileResponse` with `C.PLAYBOOK_SHEET_HEADERS` (identity +
    private, no-transform + nosniff). The cheat sheet itself rides inside the existing listing (`film["cheatsheet"]`).

Its own module so `playbook_api.py` keeps its two routes and `api.py` its four; included from `api.py`. PRIMARY OWNER ONLY
through the ONE gate `require_primary_admin` (a dependency, resolved before the path is looked at): anyone else gets the
stealth 404, no header → 401. The admin email is never typed here. Read-only; UNMEASURED.
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ollama_chat.api import require_primary_admin

from . import constants as C
from . import playbook_sheet as PS

router = APIRouter(tags=["chart-maps"])


@router.api_route(C.PLAYBOOK_SHEET_PATH, methods=["GET", "HEAD"])
async def replay_playbook_sheet(film: str, name: str, email: str = Depends(require_primary_admin)):
    path = await asyncio.to_thread(PS.resolve_sheet, film, name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return FileResponse(str(path), media_type="image/png", headers=C.PLAYBOOK_SHEET_HEADERS)
