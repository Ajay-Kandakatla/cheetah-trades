"""Daily Gainers: two GET routes, the primary owner only. DISPLAY ONLY: nothing is built, fetched or written here.

Order: the owner (anyone else gets `owner_only` and nothing is read), then the switch `constants.SERVE_ON`, read per call.
Built off the event loop. A fault is `state: error` with HTTP 200, never a 500; only an impossible symbol is a 404."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Optional

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import maybe_current_user

from daily_gainers import constants as C

log = logging.getLogger("daily_gainers.api")
NO_STORE = {"Cache-Control": "no-store"}

router = APIRouter(tags=["daily-gainers"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_owner(email) -> bool:
    if not isinstance(email, str) or not email.strip():
        return False
    from ollama_chat.api import is_primary_admin                 # lazy: tests monkeypatch it
    try:
        return bool(is_primary_admin(email))
    except Exception:                                           # noqa: BLE001
        return False


def _closed(email) -> Optional[str]:
    """The two gates, in order; None = go on."""
    if not _is_owner(email):
        return "owner_only"
    return None if C.SERVE_ON is True else "off"


async def _send(make: Callable[[], dict], fault: Callable[[], dict]) -> JSONResponse:
    def body() -> JSONResponse:
        from rotation.api import _scrub
        try:
            out = make()
            return JSONResponse(_scrub(out), status_code=404 if out["state"] == "bad_symbol" else 200, headers=NO_STORE)
        except Exception as exc:                                # noqa: BLE001
            log.warning("daily gainers: the answer failed: %s", type(exc).__name__)
            return JSONResponse(_scrub(fault()), headers=NO_STORE)
    return await asyncio.to_thread(body)


@router.get(C.API_PATH)
async def daily_gainers(email: Optional[str] = Depends(maybe_current_user)):
    """The previous session's list. A direct call receives the Depends OBJECT and is served as a stranger."""
    from daily_gainers import serve
    gate = _closed(email)
    return await _send(lambda: serve.closed(gate, _now()) if gate else serve.payload(_now()),
                       lambda: serve.closed(serve.ERROR, _now()))


@router.get(C.CHART_PATH)
async def daily_gainers_chart(symbol: str, email: Optional[str] = Depends(maybe_current_user)):
    """One ranked name's stored charts."""
    from daily_gainers import chart, serve
    gate = _closed(email)
    return await _send(lambda: chart.closed(gate, None) if gate else chart.chart(symbol, _now()),
                       lambda: chart.closed(serve.ERROR, None))
