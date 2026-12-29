"""🔌 ONE envelope for the read-only tools (BUILD SPEC mcp 2026-12-24 §4.4; SPEC v2 mcp-ctx 2026-12-24 §2.0).

    { schema_version, tool, as_of, status, error, source, freshness, coverage, market_session, data, limits, notes,
      null_reasons }

2026-12-24 (SPEC v2 §2.0): schema "2"; the status `no_data` (the source has nothing stored for the question — never a
no-signal; `empty` stays "a valid read with zero rows"); the `market_session` block; `DATA_CAP_BYTES` 24,000 of
serialized `data` and `WIRE_CAP_BYTES` 60,000 of the serialized tool result (`wire_size`, the CallToolResult shape:
the envelope as JSON text AND as structured content).

`unavailable`, `partial` and `fault` are never reported as `empty`: `empty` = a valid read with zero rows and zero read
faults. NaN / ±Inf → null (the rule of rotation.api._scrub, which is NOT imported: it is a route module); datetimes →
ISO UTC strings; the result always passes `json.dumps(allow_nan=False)`.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from typing import Optional

SCHEMA_VERSION = "2"
STATUSES = ("ok", "stale", "empty", "partial", "fault", "unavailable", "unsupported_sub", "not_on_board",
            "bad_argument", "no_data")
ERROR_STATUSES = ("unavailable", "fault", "bad_argument")
DATA_CAP_BYTES = 24_000                 # MINE (SPEC v2 §2.0 rule 4, §7 #7) — the serialized `data` cap (was 200,000)
WIRE_CAP_BYTES = 60_000                 # SPEC v2 §2.0 rule 4 / §3.4 — the whole serialized tool result
NO_DATA_NOTE = "nothing stored — this is not a no-signal"   # SPEC v2 §2.0 rule 2
LIVE_PREFIX = "live"                    # any key starting with it (live_price, live_level, live_fold …) is dropped

# The fixed plain-words limits (proposal 2026-12-23 §3 "Hard limits"; each source line cited beside it).
LIMITS = (
    "stale trips only inside the window",                       # PS gajjala/tab.py:494 (_pass_block `stale`), luk/tab.py:339
    "Gajjala window closes 20:05, Luk 16:05; after close `stale` is always false",   # gajjala/constants.py:197, luk/constants.py:47
    "Luk longs cap 40; capped_n is served from the pass doc of the served session only",   # luk/constants.py:52, SPEC v2 §2.1
    "no_data = nothing stored for the question — this is not a no-signal",   # SPEC v2 §2.0 rule 2
    "names not on the board were not necessarily screened",     # proposal §3: earlier coverage audit §3.4 (NL)
    "a Luk pass whose loads all failed can still read ok",      # proposal §3: earlier audit §3.18, luk/run.py:919 (INF)
    "Mongo can drop mid-build after a good ping",               # proposal §3: §2 accessor (INF)
    # proposal §3: board.py:8679-8682 (live prices undated); 2026-12-29: get_quote serves the last stored trade
    "no live quote is served; get_quote is the last stored trade with its age, no bid / ask",
    "pass age is computed by this server at serve time",        # proposal §3 "pass_age_sec is computed by the MCP"
)

# 2026-12-29: the limits of the stock-info tools in the open profile (no board there; tools._finish swaps them in).
LIMITS_OPEN = (
    "no_data = nothing stored for the question — this is not a no-signal",
    "no live quote is served; get_quote is the last stored trade with its age, no bid / ask",
    "bars are stored daily bars and the weekly bars built from them, each with its own date",
    "nothing here is an entry signal or advice",
    "the store can drop in the middle of a read",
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


def wire_size(env: dict) -> int:
    """The serialized tool result as the server sends it (server.result_of): the envelope as JSON text (ASCII, the
    `json.dumps` default) inside `content`, AND the envelope again as `structuredContent` — measured here without the
    SDK (the 3.9 venv has none). SPEC v2 §2.0 rule 4: the result is ≤ WIRE_CAP_BYTES."""
    text = json.dumps(env, allow_nan=False)
    wire = {"meta": None, "content": [{"type": "text", "text": text, "annotations": None, "meta": None}],
            "structuredContent": env, "isError": env.get("status") in ERROR_STATUSES}
    return len(json.dumps(wire, allow_nan=False, ensure_ascii=False).encode("utf-8"))


def err(code: str, message: str, **extra) -> dict:
    """{code, message} + any extra keys (e.g. `allowed`, `did_you_mean`, `retry_after_sec`), as given."""
    out = {"code": str(code), "message": str(message)}
    out.update(extra)
    return out


def is_error(env: dict) -> bool:
    return isinstance(env, dict) and env.get("status") in ERROR_STATUSES


def make(tool: str, status: str, *, error: Optional[dict] = None, source: Optional[dict] = None,
         freshness: Optional[dict] = None, coverage: Optional[dict] = None, data: Optional[dict] = None,
         notes=None, null_reasons: Optional[dict] = None, now: Optional[datetime] = None,
         market_session: Optional[dict] = None) -> dict:
    """The envelope, scrubbed and JSON-safe. An unknown status is a programming error (ValueError)."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status!r}")
    src = {"board": None, "sub": None, "side": None}
    src.update(source or {})
    env = {"schema_version": SCHEMA_VERSION, "tool": tool, "as_of": iso_utc(now or now_utc()), "status": status,
           "error": error, "source": src, "freshness": freshness, "coverage": coverage,
           "market_session": market_session, "data": data,
           "limits": list(LIMITS), "notes": list(notes or []), "null_reasons": dict(null_reasons or {})}
    env = scrub(env)
    json.dumps(env, allow_nan=False)                                # the contract: never NaN on the wire
    return env


__all__ = ["SCHEMA_VERSION", "STATUSES", "ERROR_STATUSES", "DATA_CAP_BYTES", "WIRE_CAP_BYTES", "NO_DATA_NOTE", "LIMITS",
           "LIMITS_OPEN",
           "scrub", "drop_live", "size_of", "wire_size", "err", "is_error", "make", "iso_utc", "now_utc"]
