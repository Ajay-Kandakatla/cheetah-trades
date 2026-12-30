"""Common Watch: three GET routes (contract 2, decisions D8 and D9, 2026-12-26), DISPLAY ONLY, and one list-only DELETE.

  * `GET /chart-maps/common-watch` : the page's one answer.
  * `GET /chart-maps/common-watch/chart/{source}/{symbol}?setup=` : one card's chart, for the sources with no chart route.
    `&rich=1` (2026-12-29) keeps the house overlays on a Gajjala chart; on any other source it changes nothing.
  * `GET /chart-maps/common-watch/mine` (2026-12-29) : Ajay's Watch List, the names he added, newest first.
  * `DELETE /chart-maps/common-watch/mine/{symbol}` (2026-12-29) : the ONE write here. Takes one name off his own list and
    touches nothing else: no app seat is cleared and no name is kept off the app's own lists (the old board's remove still
    does both). The old remove route's own gate: 404 for anyone else, before the handler. Not behind the switch.

The three GETs ask in this order: the primary owner (the SAME gate as `GET /chart-maps/gajjala-watch`; anyone else gets exactly its
`owner_only_payload()` and nothing is read), then the switch `constants.COMMON_WATCH_ON`, read per call (off = `{"state":
"off"}`, no adapter imported, and the page draws today's board). Never a 500: a fault is `state: error` with the
exception's class name. No GET writes; there is no POST and nothing is sent."""
from __future__ import annotations

import asyncio
import gzip
import logging
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from auth import maybe_current_user
from chart_maps.gajjala_watch import api as WA
from chart_maps.gajjala_watch import payload as PL

from . import constants as CC

log = logging.getLogger("common_watch.api")
ET = ZoneInfo("America/New_York")
NO_STORE = {"Cache-Control": "no-store"}

router = APIRouter(tags=["common-watch"])


def _body(make) -> tuple:
    """(json bytes, gzip bytes), built off the event loop. A fault anywhere is an answer, not a 500."""
    try:
        body = JSONResponse(make()).body
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: answer failed: %s", type(exc).__name__)
        body = JSONResponse({"state": "error", "reason": type(exc).__name__}).body
    return body, gzip.compress(body, compresslevel=6)


async def _send(request: Optional[Request], make) -> Response:
    body, gz = await asyncio.to_thread(_body, make)
    accept = (request.headers.get("accept-encoding") or "") if request is not None else ""
    if "gzip" in accept.lower():
        return Response(content=gz, media_type="application/json",
                        headers={**NO_STORE, "Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(content=body, media_type="application/json", headers=dict(NO_STORE))


def _closed(email) -> Optional[Response]:
    """The two gates, in order; None = go on."""
    if not WA._is_owner(email):
        return JSONResponse(PL.owner_only_payload(), headers=NO_STORE)
    if CC.COMMON_WATCH_ON is not True:
        return JSONResponse({"state": "off"}, headers=NO_STORE)
    return None


def _snapshot() -> dict:
    from . import build
    return build.snapshot(datetime.now(ET))


@router.get(CC.API_PATH)
async def common_watch(request: Request = None, email: Optional[str] = Depends(maybe_current_user)):
    """The owner's Common Watch. A direct call receives the Depends OBJECT and is served as a stranger."""
    closed = _closed(email)
    return closed if closed is not None else await _send(request, _snapshot)


@router.get(CC.CHART_PATH)
async def common_watch_chart(source: str, symbol: str, request: Request = None,
                             email: Optional[str] = Depends(maybe_current_user), setup: Optional[str] = Query(None),
                             rich: Optional[str] = Query(None, alias=CC.RICH_PARAM)):
    """One card's chart. Bad symbol = 404. Only `rich=1` is rich."""
    closed = _closed(email)
    if closed is not None:
        return closed
    from chart_maps.gajjala.store import broker_symbol
    sym = broker_symbol(symbol)
    if sym is None:
        raise HTTPException(status_code=404, detail="unknown symbol")

    def make() -> dict:
        from . import build
        return build.chart(source, sym, setup if isinstance(setup, str) else None, datetime.now(ET), rich=(rich == "1"))
    return await _send(request, make)


def _mine() -> dict:
    from . import mine
    return mine.payload(datetime.now(ET))


@router.get(CC.MINE_PATH)
async def common_watch_mine(request: Request = None, email: Optional[str] = Depends(maybe_current_user)):
    """The names the owner added with ➕ Watch. Read only: ➕ uses the old board's own route, ✕ the DELETE below."""
    closed = _closed(email)
    return closed if closed is not None else await _send(request, _mine)


def _mine_remove(symbol: str, email: str) -> dict:
    """ONLY the list store's own remove (reached through the old board's api module, as the gate is), its answer unchanged.
    The store answers its faults itself; anything else that raises is the same `error` answer the old route serves."""
    sym = None
    try:
        sym = WA.ST.normalize(symbol)
        return WA.ST.remove(symbol, by=email)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("common_watch: list remove failed: %s", type(exc).__name__)
        return {"state": "error", "symbols": WA.CO.owner_symbols(None), "symbol": sym, "text": PL.store_text("error", sym)}


@router.delete(CC.MINE_SYMBOL_PATH)
async def common_watch_mine_remove(symbol: str, email: str = Depends(WA.require_primary_admin)):
    """✕ on Ajay's Watch List: the name leaves HIS list only. {state: removed | absent | error, symbols, symbol, text}."""
    return await asyncio.to_thread(_mine_remove, symbol, email)
