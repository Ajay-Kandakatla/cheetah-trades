"""📖 Order book — six owner-only routes on the api (spec l2book §3.8, be-api, 2026-11-29; 🧱 rank 2026-12-07).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please".

🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book) — Ajay chose it anyway.
DISPLAY ONLY: no alert, no gate, no push, no size reads anything here, and no sort except the 🧱 Order Flow tab's
one rank (his call 2026-12-07; the service computes it, this module only passes its bytes through). UNMEASURED: no study says the book predicts
price. READ-ONLY: this module only READS the depth service; nothing here can send an order.

The api never holds the IB connection. A separate `depth` process (its own image, the compose service `depth`) owns it and keeps
the book; these routes forward to it over the compose network (`D.SERVICE_URL_DEFAULT`) and turn ANY failure into
`D.service_down_payload(...)` — the owner always gets words, never a 5xx and never an empty body.

  * `GET  /orderflow/depth/status`              -> the service status + `api_core_rev` / `core_match` (C9d)
  * `POST /orderflow/depth/{symbol}/subscribe`  -> subscribe (bounded to N, LRU in the service)
  * `GET  /orderflow/depth/{symbol}/book`       -> the full book payload
  * `GET  /orderflow/depth/{symbol}/history`    -> the heat columns, passed through as BYTES
  * `GET  /orderflow/depth/{symbol}/stream`     -> SSE: `book` frames (at most ~4 Hz) and a NAMED `hb` heartbeat (C3)
  * `POST /orderflow/depth/rank`                -> 🧱 Order Flow tab (spec orderflow_tab §3.3, WP-B, 2026-12-07): the
    request body goes to the service `POST /rank` as BYTES (it holds the tab's lease and replaces the universe), and
    the service's answer comes back as BYTES. UNMEASURED, 🔴 outside Gajjala; nothing alerts, gates, pushes or sizes
    on it. Service down -> `rank_down_payload()` words, never a 5xx.

Licensing: exchange depth is non-display / personal — a second viewer is redistribution. Every route is PRIMARY OWNER
ONLY through `require_primary_admin` (a DEPENDENCY: anyone else 404, no header 401, the service is never called), every
JSON answer is `Cache-Control: no-store, private`, and nothing goes on the house `/events` bus.

The stream keys on the service's `rev` (C1): the service bumps it on ANY visible change, a state-only change
included, and answers 204 only while `if_rev` still matches — so `no depth subscription on the IBKR account` on an
empty book reaches the panel instead of sitting behind a 204.

Imports: stdlib, fastapi, httpx, the owner gate, `SSE_HEADERS`, `orderflow.depth`. Never the IB client module and
never the service module (the api image carries neither).
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from typing import AsyncIterator, Awaitable, Callable, Optional, Tuple, Union

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from events.sse_headers import SSE_HEADERS
from ollama_chat.api import require_primary_admin

from . import depth as D

log = logging.getLogger("orderflow.depth_api")
router = APIRouter(tags=["orderflow"])

PATH_STATUS = "/orderflow/depth/status"
PATH_SUBSCRIBE = "/orderflow/depth/{symbol}/subscribe"
PATH_BOOK = "/orderflow/depth/{symbol}/book"
PATH_HISTORY = "/orderflow/depth/{symbol}/history"
PATH_STREAM = "/orderflow/depth/{symbol}/stream"
PATH_RANK = "/orderflow/depth/rank"                # 🧱 Order Flow tab (2026-12-07); a POST, so never a GET symbol route
RANK_PASS_STATUSES = (400, 422)                    # the service's own words about a bad body pass through as they are

HB_FRAME = b"event: hb\ndata: {}\n\n"            # [C3] a NAMED event (D.STREAM_HB_EVENT), never an SSE comment
CONNECTED_FRAME = b": connected\n\n"
TOO_MANY_STREAMS = "too many open book streams"

_client: Optional[httpx.AsyncClient] = None
_open_streams = 0


def service_url() -> str:
    return (os.environ.get(D.SERVICE_URL_ENV) or D.SERVICE_URL_DEFAULT).rstrip("/")


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=D.SERVICE_TIMEOUT_S)
    return _client


async def svc_get(path: str, params: Optional[dict] = None) -> Tuple[int, bytes]:
    """The ONE outbound GET to the depth service. Raises on any transport failure (the callers turn that into words)."""
    r = await _http().get(service_url() + path, params=params)
    return r.status_code, r.content


async def svc_post(path: str, body: Union[dict, bytes]) -> Tuple[int, bytes]:
    """The ONE outbound POST to the depth service. A dict goes as JSON; BYTES go as they are (the 🧱 rank body)."""
    if isinstance(body, (bytes, bytearray)):
        r = await _http().post(service_url() + path, content=bytes(body),
                               headers={"Content-Type": "application/json"})
    else:
        r = await _http().post(service_url() + path, json=body)
    return r.status_code, r.content


def _refuse_constant(tok: str):
    raise ValueError(f"non-JSON constant {tok}")


def parse_strict(body: bytes) -> Optional[dict]:
    """A JSON object or None. NaN / Infinity, junk, a non-object -> None."""
    try:
        out = json.loads(body, parse_constant=_refuse_constant)
    except Exception:
        return None
    return out if isinstance(out, dict) else None


def frame_key(payload: dict) -> object:
    """[C1] what decides whether a stream frame goes out: the service's `rev` when it carries one, else (an older
    service build) the tuple of everything a state-only change can move."""
    rev = payload.get("rev")
    if isinstance(rev, str) and rev:
        return rev
    return (payload.get("state"), payload.get("seq"), payload.get("col_seq"), payload.get("text"),
            payload.get("ib_text"), payload.get("venues_note"))


def _json(payload: dict) -> Response:
    return Response(content=D.dumps(payload), media_type="application/json", headers=dict(D.JSON_HEADERS))


def _sym_or_404(symbol: str) -> str:
    sym = D.norm_symbol(symbol)
    if sym is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return sym


async def _call_json(call: Callable[[], Awaitable[Tuple[int, bytes]]]) -> Optional[dict]:
    """Status 200 + a strict JSON object, or None for anything else (an exception included)."""
    try:
        status, body = await call()
    except Exception as e:                       # noqa: BLE001 — every failure is the same words for the owner
        log.info("depth service unreachable: %s", type(e).__name__)
        return None
    if status != 200:
        return None
    return parse_strict(body)


async def _fetch_book(symbol: str, last_rev: Optional[str]) -> Optional[dict]:
    """[C1] one read of the service's book. None = 204 (its `rev` still equals `last_rev`); any failure -> the
    service-down payload (rev `D.REV_DOWN`)."""
    params = {"if_rev": last_rev} if last_rev else None
    try:
        status, body = await svc_get(f"/book/{symbol}", params)
    except Exception as e:                       # noqa: BLE001
        log.info("depth service unreachable: %s", type(e).__name__)
        return D.service_down_payload(symbol)
    if status == 204:
        return None
    payload = parse_strict(body) if status == 200 else None
    return payload if payload is not None else D.service_down_payload(symbol)


def _book_frame(payload: dict) -> bytes:
    return b"event: book\ndata: " + D.dumps(payload).encode() + b"\n\n"


async def book_events(symbol: str, *, fetch: Callable[[str, Optional[str]], Awaitable[Optional[dict]]],
                      is_disconnected: Callable[[], Awaitable[bool]], now: Callable[[], float] = time.monotonic,
                      sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                      min_interval: float = D.STREAM_MIN_INTERVAL_S, down_interval: float = D.STREAM_DOWN_INTERVAL_S,
                      ping_s: float = D.STREAM_PING_S) -> AsyncIterator[bytes]:
    """[C1, C3] the throttled book stream. At most one `book` frame per `min_interval`, a frame only when
    `frame_key` moved, a NAMED `hb` event every `ping_s` while no book frame went out (an SSE comment never reaches
    the page's JavaScript, so a silent stall could not be told from a quiet book)."""
    global _open_streams
    _open_streams += 1
    try:
        yield CONNECTED_FRAME
        last_key: object = None
        last_rev: Optional[str] = None
        last_emit = now()
        down = False
        while not await is_disconnected():
            t0 = now()
            payload = await fetch(symbol, last_rev)
            sent = False
            if payload is not None:
                key = frame_key(payload)
                if key != last_key:
                    yield _book_frame(payload)
                    last_key = key
                    last_emit = now()
                    sent = True
                rev = payload.get("rev")
                last_rev = rev if isinstance(rev, str) and rev else None
                down = payload.get("state") == "service_down"
            if not sent and now() - last_emit >= ping_s:
                yield HB_FRAME
                last_emit = now()
            interval = down_interval if down else min_interval
            await sleep(max(0.0, interval - (now() - t0)))
    finally:
        _open_streams -= 1


def _num(raw: Optional[str]) -> Optional[float]:
    if raw is None:
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _pos_int(raw: Optional[str]) -> Optional[int]:
    if raw is None:
        return None
    try:
        v = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return v if v >= 1 else None


def _looks_like_object(body: bytes) -> bool:
    """The history pass-through's cheap check: no JSON parse on the api loop, but an nginx error page or an empty body
    is still words for the owner, never bytes the panel cannot read."""
    b = body.strip() if body else b""
    return b.startswith(b"{") and b.endswith(b"}")


def rank_down_payload() -> dict:
    """What the 🧱 tab gets when the service cannot answer (spec orderflow_tab §3.3): words and empty lists."""
    return {"state": D.STATE_SERVICE_DOWN, "text": D.state_words(D.STATE_SERVICE_DOWN), "rows": [], "rest": [],
            "not_ranked": []}


@router.get(PATH_STATUS)
async def depth_status(email: str = Depends(require_primary_admin)):
    status = await _call_json(lambda: svc_get("/status"))
    if status is None:
        return _json(D.service_down_payload(None))
    return _json(D.with_core_check(status))


@router.post(PATH_SUBSCRIBE)
async def depth_subscribe(symbol: str, request: Request, email: str = Depends(require_primary_admin)):
    sym = _sym_or_404(symbol)
    ref_price: Optional[float] = None
    try:
        raw = await request.body()
        body = parse_strict(raw) if raw else None
        rp = body.get("ref_price") if body else None
        if isinstance(rp, (int, float)) and not isinstance(rp, bool) and math.isfinite(rp) and rp > 0:
            ref_price = float(rp)
    except Exception:                            # noqa: BLE001 — a junk body is ref_price None, never a 422
        ref_price = None
    answer = await _call_json(lambda: svc_post("/subscribe", {"symbol": sym, "ref_price": ref_price}))
    return _json(answer if answer is not None else D.service_down_payload(sym))


@router.get(PATH_BOOK)
async def depth_book(symbol: str, email: str = Depends(require_primary_admin)):
    sym = _sym_or_404(symbol)
    book = await _call_json(lambda: svc_get(f"/book/{sym}"))
    return _json(book if book is not None else D.service_down_payload(sym))


@router.get(PATH_HISTORY)
async def depth_history(symbol: str, since: Optional[str] = None, step: Optional[str] = None,
                        email: str = Depends(require_primary_admin)):
    sym = _sym_or_404(symbol)
    params = {}
    s, k = _num(since), _pos_int(step)
    if s is not None:
        params["since"] = int(s) if s.is_integer() else s
    if k is not None:
        params["step"] = k
    try:
        status, body = await svc_get(f"/history/{sym}", params or None)
    except Exception as e:                       # noqa: BLE001
        log.info("depth service unreachable: %s", type(e).__name__)
        status, body = 0, b""
    if status != 200 or not _looks_like_object(body) or b"NaN" in body or b"Infinity" in body:
        return _json(D.service_down_payload(sym))
    return Response(content=body, media_type="application/json", headers=dict(D.JSON_HEADERS))


@router.post(PATH_RANK)
async def rank_route(request: Request, email: str = Depends(require_primary_admin)):
    """🧱 Order Flow tab. The body ({symbols, by}) goes to the service as bytes; a 200 answer that is a strict JSON
    object comes back byte for byte; a 400/422 object (the service's words about the body) keeps its status; anything
    else — a transport failure, a 5xx, a 404 from an older service build, junk, NaN — is `rank_down_payload()`."""
    try:
        raw = await request.body()
    except Exception:                            # noqa: BLE001 — an unreadable body is an empty one
        raw = b""
    try:
        status, body = await svc_post("/rank", raw)
    except Exception as e:                       # noqa: BLE001 — every failure is the same words for the owner
        log.info("depth service unreachable: %s", type(e).__name__)
        status, body = 0, b""
    if (status == 200 or status in RANK_PASS_STATUSES) and parse_strict(body) is not None:
        return Response(content=body, status_code=status, media_type="application/json",
                        headers=dict(D.JSON_HEADERS))
    return _json(rank_down_payload())


@router.get(PATH_STREAM)
async def depth_stream(symbol: str, request: Request, email: str = Depends(require_primary_admin)):
    sym = _sym_or_404(symbol)
    if _open_streams >= D.MAX_STREAMS:
        raise HTTPException(status_code=429, detail=TOO_MANY_STREAMS, headers=dict(D.JSON_HEADERS))
    return StreamingResponse(
        book_events(sym, fetch=_fetch_book, is_disconnected=request.is_disconnected),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


__all__ = ["router", "PATH_STATUS", "PATH_SUBSCRIBE", "PATH_BOOK", "PATH_HISTORY", "PATH_STREAM", "PATH_RANK",
           "service_url", "svc_get", "svc_post", "parse_strict", "frame_key", "book_events", "rank_down_payload"]
