"""🚦 QQQ flow — two owner-only GET routes (spec qqqflow rev 2 §3.7, be-ledger, 2026-12-07).

🔴 OUTSIDE Gajjala's playbook. DISPLAY ONLY, UNMEASURED. Mongo reads only: no Massive call, no Invesco call, no write.

  * `GET /orderflow/qqq-flow/read`    -> `qqq_flow.latest_read()` (the read as of the last FINISHED pass)
  * `GET /orderflow/qqq-flow/ledger`  -> `qqq_flow_ledger.payload()` (the forward record)

Anyone but the primary admin gets 404 (`require_primary_admin`, a dependency). Any exception becomes
`{"ok": false, "state": "error"}` with the same headers — never a 500 with a stack. The no-data cases are NOT
exceptions: the engine serves them as `ok: true` with their own words. Every non-finite float is scrubbed to null
and the body is dumped with `allow_nan=False`.
"""
from __future__ import annotations

import json
import logging
import math

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from ollama_chat.api import require_primary_admin

log = logging.getLogger("orderflow.qqq_flow_api")
router = APIRouter(tags=["orderflow"])

PATH_READ = "/orderflow/qqq-flow/read"
PATH_LEDGER = "/orderflow/qqq-flow/ledger"
JSON_HEADERS = {"Cache-Control": "no-store, private"}      # own literal — the order-book module's copy is fenced (G5)
ERROR_PAYLOAD = {"ok": False, "state": "error"}


def scrub(x):
    """Every non-finite float (numpy floats included) → None, recursively."""
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [scrub(v) for v in x]
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    kind = getattr(getattr(x, "dtype", None), "kind", None)
    if kind == "f":
        f = float(x)
        return f if math.isfinite(f) else None
    if kind in ("i", "u"):
        return int(x)
    if kind == "b":
        return bool(x)
    return x


def dumps(payload) -> str:
    """The exact body both routes serve (and the report script prints)."""
    return json.dumps(scrub(payload), allow_nan=False, default=str)


def _respond(build) -> Response:
    try:
        body = dumps(build())
    except Exception as exc:                                           # noqa: BLE001 — words, never a 500
        log.warning("qqq_flow route failed: %s", type(exc).__name__)
        body = dumps(ERROR_PAYLOAD)
    return Response(content=body, media_type="application/json", headers=dict(JSON_HEADERS))


def _read():
    from . import qqq_flow
    return qqq_flow.latest_read()


def _ledger():
    from . import qqq_flow_ledger
    return qqq_flow_ledger.payload()


@router.get(PATH_READ)
def qqq_flow_read(_: str = Depends(require_primary_admin)) -> Response:
    """The read as of the last finished pass. Owner only."""
    return _respond(_read)


@router.get(PATH_LEDGER)
def qqq_flow_ledger(_: str = Depends(require_primary_admin)) -> Response:
    """The forward ledger. Owner only."""
    return _respond(_ledger)


__all__ = ["router", "PATH_READ", "PATH_LEDGER", "JSON_HEADERS", "scrub", "dumps"]
