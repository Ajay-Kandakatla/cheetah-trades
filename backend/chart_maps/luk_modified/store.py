"""Files and collections of LUK-MODIFIED: three own collections, and the study's files when somebody has copied them here.

Nothing here writes outside `luk_modified_state`, `luk_modified_rows` and `luk_modified_events`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Optional

log = logging.getLogger("chart_maps.luk_modified")
HERE = Path(__file__).resolve().parent
CUTPOINTS, MEASURED, CASES = "cutpoints.json", "measured.json", "chart_cases.json"
STATE, ROWS, EVENTS = "luk_modified_state", "luk_modified_rows", "luk_modified_events"
BUCKETS = {"lowest": "worst", "highest": "best", "random": "random"}  # the study's list names → the served ones


class StoreDown(RuntimeError):
    """The database cannot be reached."""


def collection(name: str):
    from chart_maps.gajjala.store import _coll
    coll = _coll(name)
    if coll is None:
        raise StoreDown("storage is not reachable")
    return coll


def saved_bars(symbols) -> dict:
    """{SYM: {"frame", "cached_at"}} from the price cache: one find, never a fetch. A name that is not saved is an absent key."""
    from chart_maps.luk.sector_undercuts_build import _saved_bars
    try:
        return _saved_bars(symbols)
    except RuntimeError as exc:
        raise StoreDown(str(exc)) from None


def completed(meta: dict):
    """The completed bars of one saved history, by the house closed-bar rule: a bar saved before its close is dropped. None when
    the history is marked bad."""
    from mcp_rs.bars_ro import closed_split
    return closed_split(meta["frame"], meta.get("cached_at"))["closed"]


def _file(name: str):
    """(parsed JSON, its bytes), or (None, None) when it is not there or not readable."""
    try:
        raw = (HERE / name).read_bytes()
        return json.loads(raw), raw
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError) as exc:
        log.warning("%s not read: %s", name, type(exc).__name__)
        return None, None


def tau() -> tuple:
    """(the gap limit in ranges, where it came from), or (None, None) until the study's cutpoints.json is copied here."""
    got, raw = _file(CUTPOINTS)
    x = got.get("tau") if isinstance(got, dict) else None
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
        return None, None
    return float(x), f"study {CUTPOINTS}, sha256 {hashlib.sha256(raw).hexdigest()[:12]}"


def _case(t: dict, arm: str, bucket: str) -> dict:
    return {"symbol": t["symbol"], "signal_date": t["signal_day"], "entry_date": t["entry_day"], "entry": t["entry"], "stop": t["stop"],
            "exit_date": t["exit_day"], "exit": t["exit"], "r_net": t["R"], "bucket": bucket, "arm": arm}


def study() -> dict:
    """{available, measured, cases}. `measured` passes through untouched; the cases keep the study's own order."""
    measured, cases = _file(MEASURED)[0], []
    got = _file(CASES)[0]
    if got is not None:
        try:
            cases = [_case(t, arm, BUCKETS[name]) for arm, lists in got["arms"].items() for name, trades in lists.items() for t in trades]
        except (KeyError, TypeError, AttributeError) as exc:
            log.warning("%s is not in the study's shape: %s", CASES, type(exc).__name__)
            got = None
    return {"available": measured is not None or got is not None, "measured": measured, "cases": cases}


def universe() -> Optional[dict]:
    """{symbols, as_of, complete} of the STORED type map, whatever its date: common stock and ADRs, as the market-wide
    intraday scan filters it. Never asks the provider. None when no map is stored."""
    from chart_maps.gajjala.store import default
    from sepa.levered_etf import STOCK_TYPES
    doc = default().types_map() or {}
    symbols = sorted({p[0] for p in doc.get("pairs") or [] if p[1] in STOCK_TYPES})
    return {"symbols": symbols, "as_of": doc.get("as_of"), "complete": bool(doc.get("complete"))} if symbols else None
