"""🔌 ONE envelope for the three read-only tools (BUILD SPEC mcp 2026-12-24 §4.4).

    { schema_version, tool, as_of, status, error, source, freshness, coverage, data, limits, notes, null_reasons }

`unavailable`, `partial` and `fault` are never reported as `empty`: `empty` = a valid read with zero rows and zero read
faults. NaN / ±Inf → null (the rule of rotation.api._scrub, which is NOT imported: it is a route module); datetimes →
ISO UTC strings; the result always passes `json.dumps(allow_nan=False)`.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from typing import Optional

SCHEMA_VERSION = "1"
STATUSES = ("ok", "stale", "empty", "partial", "fault", "unavailable", "unsupported_sub", "not_on_board",
            "bad_argument")
ERROR_STATUSES = ("unavailable", "fault", "bad_argument")
DATA_CAP_BYTES = 200_000                # MINE (no source) — the serialized `data` cap; HIS CALL #10
LIVE_PREFIX = "live"                    # any key starting with it (live_price, live_level, live_fold …) is dropped

# The fixed plain-words limits (proposal 2026-12-23 §3 "Hard limits"; each source line cited beside it).
LIMITS = (
    "stale trips only inside the window",                       # PS gajjala/tab.py:494 (_pass_block `stale`), luk/tab.py:339
    "Gajjala window closes 20:05, Luk 16:05; after close `stale` is always false",   # gajjala/constants.py:197, luk/constants.py:47
    "Luk longs cap 40, no capped_n served",                     # luk/constants.py:52 LUK_SHORTLIST_MAX
    "names not on the board were not necessarily screened",     # proposal §3: earlier coverage audit §3.4 (NL)
    "a Luk pass whose loads all failed can still read ok",      # proposal §3: earlier audit §3.18, luk/run.py:919 (INF)
    "Mongo can drop mid-build after a good ping",               # proposal §3: §2 accessor (INF)
    "no live price is served",                                  # proposal §3: board.py:8679-8682 (live prices undated)
    "pass age is computed by this server at serve time",        # proposal §3 "pass_age_sec is computed by the MCP"
)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(d: datetime) -> str:
    """An aware datetime in UTC ISO; a naive one is read as UTC (the live Mongo client's naive stamps)."""
    d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    return d.isoformat()


def scrub(o):
    """NaN / ±Inf → None, datetimes → ISO UTC, dates → ISO, tuples / sets → lists, dict keys → str (recursive)."""
    if o is None or isinstance(o, (bool, str)):
        return o
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, int):
        return o
    if isinstance(o, datetime):
        return iso_utc(o)
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, dict):
        return {str(k): scrub(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [scrub(v) for v in o]
    if isinstance(o, (set, frozenset)):
        return [scrub(v) for v in sorted(o, key=str)]
    return str(o)


def drop_live(o, dropped: Optional[set] = None):
    """A copy without any `live*` key (recursive). `dropped` collects the key names."""
    dropped = dropped if dropped is not None else set()
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if isinstance(k, str) and k.startswith(LIVE_PREFIX):
                dropped.add(k)
                continue
            out[k] = drop_live(v, dropped)
        return out
    if isinstance(o, (list, tuple)):
        return [drop_live(v, dropped) for v in o]
    return o


def size_of(o) -> int:
    return len(json.dumps(o, allow_nan=False, ensure_ascii=False).encode("utf-8"))


def err(code: str, message: str) -> dict:
    return {"code": str(code), "message": str(message)}


def is_error(env: dict) -> bool:
    return isinstance(env, dict) and env.get("status") in ERROR_STATUSES


def make(tool: str, status: str, *, error: Optional[dict] = None, source: Optional[dict] = None,
         freshness: Optional[dict] = None, coverage: Optional[dict] = None, data: Optional[dict] = None,
         notes=None, null_reasons: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    """The envelope, scrubbed and JSON-safe. An unknown status is a programming error (ValueError)."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    src = {"board": None, "sub": None, "side": None}
    src.update(source or {})
    env = {"schema_version": SCHEMA_VERSION, "tool": tool, "as_of": iso_utc(now or now_utc()), "status": status,
           "error": error, "source": src, "freshness": freshness, "coverage": coverage, "data": data,
           "limits": list(LIMITS), "notes": list(notes or []), "null_reasons": dict(null_reasons or {})}
    env = scrub(env)
    json.dumps(env, allow_nan=False)                                # the contract: never NaN on the wire
    return env


__all__ = ["SCHEMA_VERSION", "STATUSES", "ERROR_STATUSES", "DATA_CAP_BYTES", "LIMITS", "scrub", "drop_live",
           "size_of", "err", "is_error", "make", "iso_utc", "now_utc"]
