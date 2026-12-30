"""Daily Shortlist: the two routes. GET reads one stored report; POST takes one sent report.

Both are the primary owner's alone, through the gate that exists already (`require_primary_admin`): 401 without a login, 404 for
everyone else, a co-owner too, before the body is looked at and before any store is opened. Neither is in `/openapi.json`.
The POST answers `off` while `constants.WRITES_ON` is False: nothing is opened, read or written.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from ollama_chat.api import require_primary_admin

from daily_shortlist import constants as C
from daily_shortlist import serve, store

log = logging.getLogger("daily_shortlist.api")
router = APIRouter()
JSON_TYPE = "application/json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _answer(body: Any, status_code: int = 200) -> JSONResponse:
    from rotation.api import _scrub
    return JSONResponse(_scrub(body), status_code=status_code, headers={"Cache-Control": "no-store"})


async def _body(request: Request) -> Optional[bytes]:
    """The body, or None once it is over BODY_MAX. Counted as it arrives: a missing or false length header changes nothing."""
    raw = b""
    async for part in request.stream():
        raw += part
        if len(raw) > C.BODY_MAX:
            return None
    return raw


@router.get(C.API_PATH, include_in_schema=False)
async def daily_shortlist(report: Optional[str] = Query(None), email: str = Depends(require_primary_admin)):
    """The newest stored report, or `?report=<id>`. Reads only. A fault is 200 with state `error`, never an empty report."""
    if C.SERVE_ON is not True:
        return _answer(serve.closed("off"))
    try:
        return _answer(await asyncio.to_thread(lambda: serve.payload(_now(), report)))
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("daily shortlist: not served: %s", type(exc).__name__)
        return _answer(serve.closed("error"))


@router.post(C.REPORT_PATH, include_in_schema=False)
async def daily_shortlist_report(request: Request, email: str = Depends(require_primary_admin)):
    """One report (check.read_report). 415: not JSON. 413: over BODY_MAX bytes. 422: not a JSON object. Every state of
    `store.put`, a refusal too, is 200 with its text."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != JSON_TYPE:
        return _answer({"detail": C.NOT_JSON_TEXT}, 415)
    raw = await _body(request)
    if raw is None:
        return _answer({"detail": C.TOO_BIG_TEXT}, 413)
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        return _answer({"detail": C.NOT_AN_OBJECT_TEXT}, 422)
    return _answer(await asyncio.to_thread(lambda: store.put(body, _now())))
