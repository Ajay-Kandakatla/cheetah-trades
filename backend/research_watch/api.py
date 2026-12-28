"""🔬 Research Watch List: the two routes (build spec 2026-12-28 §3.5).

GET /chart-maps/research-watch reads the list; POST /chart-maps/research-watch/edit is one edit by the owner. Research / watch only.

Both are the primary owner's alone, through the gate that exists already (`require_primary_admin`): 401 without a login, 404 for
everyone else, a co-owner too, before the body is looked at and before any store is opened. Neither is in `/openapi.json`, which
every signed-in user can read. There is no DELETE, PUT or PATCH: an edit archives, it never removes.

`store` and `tab` are called through their modules, so a patch of either reaches these routes. The edit answers `off` while
`store.WRITES_ON` is False: nothing is opened, read or written.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from chart_maps.api import _news_fud_reader
from ollama_chat.api import require_primary_admin

from . import store, tab

router = APIRouter()

BODY_MAX = 4096                                     # bytes of one edit (spec §3.5)
JSON_TYPE = "application/json"
NOT_JSON_TEXT = "An edit is sent as JSON. Nothing was saved."
TOO_BIG_TEXT = "This edit is too long. Nothing was saved."
NOT_AN_OBJECT_TEXT = "This edit could not be read. Nothing was saved."


def _answer(body: Any, status_code: int = 200) -> JSONResponse:
    from rotation.api import _scrub
    return JSONResponse(_scrub(body), status_code=status_code, headers={"Cache-Control": "no-store"})


async def _body(request: Request) -> Optional[bytes]:
    """The body, or None once it is over BODY_MAX. Counted as it arrives: a missing or false length header changes nothing."""
    raw = b""
    async for part in request.stream():
        raw += part
        if len(raw) > BODY_MAX:
            return None
    return raw


@router.get(tab.API_PATH, include_in_schema=False)
async def chart_maps_research_watch(group: Optional[str] = Query(None), status: Optional[str] = Query(None),
                                    page: Optional[str] = Query(None), symbol: Optional[str] = Query(None),
                                    email: str = Depends(require_primary_admin)):
    """🔬 Research Watch List (Dot, for Ajay, 2026-12-28: a "persistent owner-scoped cumulative research roster"). 🔴 Outside
    Gajjala, research only, not measured (research_watch.tab.served): the pins and what the app already stores beside them, at the
    last stored close. No provider call. No parameter carries a validator: junk = the default. A list that cannot be read answers
    200 with `status: "error"`, never an empty list. GET only; writes nothing, gates nothing, pushes nothing."""
    fud_reader = _news_fud_reader(email)
    return _answer(await asyncio.to_thread(lambda: tab.served(group=group, status=status, page=page, symbol=symbol, fud_reader=fud_reader)))


@router.post(tab.EDIT_PATH, include_in_schema=False)
async def chart_maps_research_watch_edit(request: Request, email: str = Depends(require_primary_admin)):
    """🔬 One edit of the list: `{"act": "add" | "archive" | "review" | "reason" | "add_group", …}` (research_watch.store.act).
    415 — not JSON. 413 — over BODY_MAX bytes. 422 — not a JSON object. Every state of `act`, a refusal too, is 200 with its text."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != JSON_TYPE:
        return _answer({"detail": NOT_JSON_TEXT}, 415)
    raw = await _body(request)
    if raw is None:
        return _answer({"detail": TOO_BIG_TEXT}, 413)
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        return _answer({"detail": NOT_AN_OBJECT_TEXT}, 422)
    return _answer(await asyncio.to_thread(lambda: store.act(body, now=datetime.now(timezone.utc))))
