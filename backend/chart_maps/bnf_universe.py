"""BNF-only cached stock universe. No provider request or database mutation.

The independently maintained instrument-reference map is reused as data only.
SEPA's rank/price/liquidity filters do not select this universe. Each request
reads Mongo projections and uses the existing price-layer sanitizers.
"""
from __future__ import annotations

from datetime import date
import os
import threading

import pandas as pd

from sepa import prices
from sepa.levered_etf import STOCK_TYPES

TYPE_COLLECTION = "gajjala_state"
TYPE_DOC = "types"
PRICE_COLLECTION = "price_cache"
_client_lock = threading.Lock()
_mongo_client = None


def _client():
    global _mongo_client
    with _client_lock:
        if _mongo_client is None:
            from pymongo import MongoClient
            _mongo_client = MongoClient(os.getenv("MONGO_URL", "mongodb://localhost:27017"), serverSelectionTimeoutMS=2000)
        return _mongo_client


def _db(client):
    return client[os.getenv("MONGO_DB", "cheetah")]


def _symbol(value):
    return value.strip().upper() if isinstance(value, str) else ""


def classify(cached, ref) -> tuple[dict, dict]:
    """Pure cache/reference intersection. Missing or ambiguous type is not a stock."""
    ref = ref or {}
    types = {}
    for pair in ref.get("pairs") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        sym, typ = _symbol(pair[0]), _symbol(pair[1])
        if sym and typ:
            types[sym] = typ if sym not in types or types[sym] == typ else "AMBIGUOUS"
    if not types:
        raise RuntimeError("BNF instrument reference is unavailable")
    cache = {_symbol(s) for s in cached} - {""}
    if not cache:
        raise RuntimeError("BNF daily price cache is unavailable")
    stocks = {s for s, t in types.items() if t in STOCK_TYPES}
    known = cache & stocks
    unknown = {s for s in cache if s not in types or types[s] == "AMBIGUOUS"}
    rows = {s: {"symbol": s, "is_etf": False, "instrument_type": types[s]} for s in sorted(known)}
    try:
        as_of = date.fromisoformat(str(ref.get("as_of"))[:10]).isoformat()
    except ValueError:
        as_of = None
    return rows, {
        "cached_symbols": len(cache), "eligible": len(known),
        "unknown_type": len(unknown), "excluded_type": len(cache - known - unknown),
        "reference_without_cache": len(stocks - cache),
        "type_as_of": as_of, "type_complete": ref.get("complete") is True,
    }


def scan_source() -> dict:
    """Return an independent read-only stock universe in the tab's input shape."""
    db = _db(_client())
    ref = db[TYPE_COLLECTION].find_one({"_id": TYPE_DOC}, {"pairs": 1, "as_of": 1, "complete": 1})
    rows, coverage = classify(db[PRICE_COLLECTION].distinct("symbol"), ref)
    if not rows:
        raise RuntimeError("BNF has no cached symbols with a known stock type")
    return {"all_results": list(rows.values()), "bnf_coverage": coverage}


def frames_source(symbols) -> dict:
    """One bounded Mongo read per tab chunk; same sanitizers as bulk_cached_frames."""
    out = {}
    db = _db(_client())
    for doc in db[PRICE_COLLECTION].find({"symbol": {"$in": list(symbols)}}, {"symbol": 1, "bars": 1, "_id": 0}):
        symbol = _symbol(doc.get("symbol"))
        try:
            bars = doc.get("bars") or []
            if not symbol or not bars:
                continue
            df = pd.DataFrame(bars)
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
            df = prices._drop_phantom_tail(prices._cut_foreign_head(df, symbol))
            if df is not None and len(df):
                out[symbol] = df
        except (KeyError, ValueError, TypeError, IndexError):
            continue
    return out
