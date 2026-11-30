"""🔊 Loud Mac alerts — the owner's feed route (SPEC loudmac REV 2 §3.2, 2026-11-30).

Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
example.. I need special attention on such stocks... But the timing is very short for such stocks".

  * `GET /chart-maps/gajjala/loud` (loud.FEED_PATH) — PRIMARY OWNER ONLY through `maybe_current_user` +
    `is_primary_admin`. Anyone else — another email, no email, or a direct call that receives the `Depends` OBJECT —
    gets exactly {"state": "owner_only"} and nothing is read. The owner's body (loud.feed, scrubbed) is built inside ONE
    `asyncio.to_thread`, served with `Cache-Control: no-store`. It READS ONLY (two Mongo finds + at most one
    push_history read); it never writes, never sends.
  * The host script ops/loud_alerts.py polls it at the served `poll_sec` (1 s in the pass window) — `_QuietFeed`
    drops ONLY this route's uvicorn access-log lines (≈57,600 a day otherwise, no docker log rotation).
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from auth import maybe_current_user

from chart_maps.gajjala import loud as LOUD

log = logging.getLogger("chart_maps.gajjala.loud_api")
ET = ZoneInfo("America/New_York")
OWNER_ONLY = {"state": "owner_only"}
NO_STORE = {"Cache-Control": "no-store"}
_FEED_LINE = re.compile(r"(^|\s)" + re.escape(LOUD.FEED_PATH) + r"(\?|\s|$)")

router = APIRouter(tags=["chart-maps"])


class _QuietFeed(logging.Filter):
    """Drops ONLY the uvicorn access records whose request path is loud.FEED_PATH (any query); every other line kept."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args if isinstance(record.args, tuple) else ()
        if len(args) >= 3 and isinstance(args[2], str):
            return args[2].split("?", 1)[0] != LOUD.FEED_PATH
        try:
            msg = record.getMessage()
        except Exception:                                       # noqa: BLE001
            return True
        return not _FEED_LINE.search(msg)


def install_quiet_filter() -> None:
    """Once per process: a second call never stacks a second filter."""
    lg = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _QuietFeed) for f in lg.filters):
        lg.addFilter(_QuietFeed())


install_quiet_filter()


def _is_owner(email) -> bool:
    if not isinstance(email, str) or not email.strip():
        return False
    from ollama_chat.api import is_primary_admin                 # lazy: tests monkeypatch it
    try:
        return bool(is_primary_admin(email))
    except Exception:                                           # noqa: BLE001
        return False


def build_body() -> dict:
    from growth.api import _scrub
    try:
        return _scrub(LOUD.feed(datetime.now(ET)))
    except Exception as exc:                                    # noqa: BLE001 — unknown is never "nothing"
        log.warning("gajjala loud: feed failed: %s", type(exc).__name__)
        return {"state": "unreadable", "events": [], "poll_sec": LOUD.POLL_SEC_OUT}


@router.get(LOUD.FEED_PATH)
async def loud_feed(email: Optional[str] = Depends(maybe_current_user)):
    """🔊 the loud events. A direct call (container smoke test) receives the Depends OBJECT → owner_only."""
    if not _is_owner(email):
        return dict(OWNER_ONLY)
    body = await asyncio.to_thread(build_body)
    return JSONResponse(body, headers=dict(NO_STORE))
