"""🔌 Cursors, page fitting and the in-process page snapshots of the read-only MCP (SPEC v2 mcp-ctx 2026-12-24 §2.0
rules 4 + 7, §2.2 "Order and cursor", §2.7).

A cursor is base64url JSON `{v, t, f, c, …body}`: `v` the cursor version, `t` the tool, `f` a hash of the filters it
was made under, `c` a checksum of everything else. It carries NO authority — it only says where the next page
starts — and it is strictly validated: anything malformed, edited, made by another tool or longer than
MAX_CURSOR_CHARS → `CursorError("bad_cursor")`; filters changed between pages → `CursorError("cursor_mismatch")`.

`fit` = how many rows of a page fit both the asked `limit` and `envelope.DATA_CAP_BYTES` of serialized `data`
(at least one, so a page always moves forward). `SnapshotStore` = the page snapshots (boards, one `get_setup` tile):
a random build id per entry, at most `max_entries`, each dropped after `ttl_sec`; a lookup of a gone entry is None
(the tool answers `cursor_expired`). Pure: no Mongo, no logging, no envelope.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import threading
import time
from collections import OrderedDict
from typing import Callable, Optional

from . import envelope as E

CURSOR_VERSION = 1
MAX_CURSOR_CHARS = 12_000               # SPEC v2 §2.2 — "max 12,000 chars"
_RESERVED = ("v", "t", "f", "c")
_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")    # strict: b64decode alone skips foreign characters
BAD_CURSOR_TEXT = "the cursor is not one this server made, or it was changed; start again without a cursor"
MISMATCH_TEXT = "the cursor was made for other arguments; keep the arguments of the first page or start again"


class CursorError(Exception):
    """A coded cursor refusal: `code` ∈ bad_cursor | cursor_mismatch | cursor_expired (+ any reader's own code)."""

    def __init__(self, code: str, message: str = "", **extra):
        super().__init__(message or code)
        self.code = str(code)
        self.message = str(message or code)
        self.extra = dict(extra)


def _canon(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True, default=str)


def filters_hash(filters: dict) -> str:
    """16 hex of sha256 over the canonical JSON of the filters (key order never matters)."""
    return hashlib.sha256(_canon(filters or {}).encode("utf-8")).hexdigest()[:16]


def _check(payload: dict) -> str:
    return hashlib.sha256(_canon({k: v for k, v in payload.items() if k != "c"}).encode("utf-8")).hexdigest()[:12]


def encode(tool: str, filters: dict, body: dict) -> str:
    """The cursor of `tool` under `filters` carrying `body` (a dict with none of the keys v / t / f / c)."""
    if not isinstance(body, dict) or any(k in body for k in _RESERVED):
        raise ValueError("cursor body must be a dict without v / t / f / c")
    payload = dict(body)
    payload.update(v=CURSOR_VERSION, t=str(tool), f=filters_hash(filters))
    payload["c"] = _check(payload)
    raw = _canon(payload).encode("utf-8")
    out = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    if len(out) > MAX_CURSOR_CHARS:
        raise ValueError("cursor over MAX_CURSOR_CHARS")
    return out


def decode(tool: str, filters: dict, cursor: str) -> dict:
    """The body of a cursor this server made for `tool` under `filters` — else CursorError(bad_cursor |
    cursor_mismatch). Never echoes the cursor."""
    if (not isinstance(cursor, str) or not cursor or len(cursor) > MAX_CURSOR_CHARS
            or not _B64URL.match(cursor)):
        raise CursorError("bad_cursor", BAD_CURSOR_TEXT)
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        payload = json.loads(raw.decode("utf-8"))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        raise CursorError("bad_cursor", BAD_CURSOR_TEXT) from None
    if not isinstance(payload, dict) or payload.get("v") != CURSOR_VERSION or payload.get("t") != tool:
        raise CursorError("bad_cursor", BAD_CURSOR_TEXT)
    if payload.get("c") != _check(payload):
        raise CursorError("bad_cursor", BAD_CURSOR_TEXT)
    if payload.get("f") != filters_hash(filters):
        raise CursorError("cursor_mismatch", MISMATCH_TEXT)
    return {k: v for k, v in payload.items() if k not in _RESERVED}


def fit(rows: list, make_data: Callable[[list], dict], limit: int) -> int:
    """How many of `rows` (from the front) the page serves: ≤ `limit`, and `make_data(rows[:n])` serialized ≤
    E.DATA_CAP_BYTES (read at call time) — but at least 1 when there is a row (one row over the cap is still served;
    the page must move). 0 only for no rows."""
    n_max = min(len(rows or []), max(0, int(limit)))
    if n_max <= 0:
        return 0
    if E.size_of(make_data(rows[:n_max])) <= E.DATA_CAP_BYTES:
        return n_max
    lo, hi = 1, n_max                                   # size grows with n: the largest n that fits, binary search
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if E.size_of(make_data(rows[:mid])) <= E.DATA_CAP_BYTES:
            lo = mid
        else:
            hi = mid - 1
    return lo


def page_block(limit: int, returned_n: int, total_n: Optional[int], has_more: bool,
               next_cursor: Optional[str]) -> dict:
    """SPEC v2 §2.1 `page`."""
    return {"limit": limit, "returned_n": returned_n, "total_n": total_n, "has_more": bool(has_more),
            "next_cursor": next_cursor}


def new_build_id() -> str:
    return secrets.token_hex(6)


class SnapshotStore:
    """The in-process page snapshots: `put(key, value)` → a NEW build id (every first-page call makes its own entry,
    even inside one pass — SPEC v2 C10); `get(key, build_id)` → the value or None (never there, evicted past
    `max_entries`, or older than `ttl_sec`). `clock` = a monotonic seconds source (the test seam)."""

    def __init__(self, max_entries: int, ttl_sec: float, clock: Optional[Callable[[], float]] = None):
        self.max_entries = int(max_entries)
        self.ttl_sec = float(ttl_sec)
        self.clock = clock or time.monotonic
        self._items: "OrderedDict[tuple, tuple]" = OrderedDict()
        self._lock = threading.Lock()

    def _expire(self, now: float) -> None:
        for k in [k for k, (t0, _v) in self._items.items() if now - t0 > self.ttl_sec]:
            self._items.pop(k, None)

    def put(self, key: tuple, value) -> str:
        bid = new_build_id()
        with self._lock:
            now = self.clock()
            self._expire(now)
            self._items[tuple(key) + (bid,)] = (now, value)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
        return bid

    def get(self, key: tuple, build_id: str):
        with self._lock:
            self._expire(self.clock())
            hit = self._items.get(tuple(key) + (str(build_id),))
        return None if hit is None else hit[1]

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)


__all__ = ["CURSOR_VERSION", "MAX_CURSOR_CHARS", "CursorError", "filters_hash", "encode", "decode", "fit",
           "page_block", "new_build_id", "SnapshotStore"]
