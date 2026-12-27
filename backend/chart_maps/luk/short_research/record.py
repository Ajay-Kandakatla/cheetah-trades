"""🔬 The at-trigger recorder (spec §3.8). OFF: `flags.RECORD_ON` is False and only `luk.run._short_context_hook` calls it.

After a finished cron pass, each of today's short claims that has no doc under the current context fingerprint is judged
from saved data only (the same claims and the same `pipeline.judge` as a run) and stored ONCE in `luk_short_context`
(own collection, no TTL). `_id` = "{date}|{SYM}|{setup}|{fingerprint}": a rule change writes a new doc beside the first,
which stays as it was. The one write is `update_one({_id}, {"$setOnInsert": doc}, upsert=True)`; nothing here edits,
deletes or indexes, and no other collection is written. A name whose reads raise is left for the next pass (no half doc):
prices come through `inputs.daily_frame_or_raise`, because the house reader answers a failed read like a missing name;
a doc stored later than the house entry age is kept and flagged `late`. Nothing sends, trades, sizes or gates.
UNMEASURED."""
from __future__ import annotations

import logging
import math
import time
from datetime import date, datetime
from fractions import Fraction
from typing import Callable, Optional

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import run as GR
from chart_maps.gajjala.ledger import _as_date
from chart_maps.luk import store as LS

from . import inputs as IN
from . import params as SP
from . import pipeline as PL

log = logging.getLogger("chart_maps.luk.short_research.record")

COLL = IN.CONTEXTS
COUNT_KEYS = ("claims", "on_file", "recorded", "late", "failed", "over_budget")
_MS = 1000


def doc_id(date_iso: str, symbol: str, setup: str) -> str:
    """"{date}|{SYM}|{setup}|{context fingerprint}" — read at call time, so a moved number is a new id."""
    return f"{date_iso}|{str(symbol).upper()}|{setup}|{SP.fingerprint('context')}"


def _db():
    from portfolio.store import _get_db
    return _get_db()


def _limit(seconds: float):
    """A server-side and socket deadline on every Mongo read inside the block (the shared readers included)."""
    import pymongo
    return pymongo.timeout(max(0.0, seconds))


def plain(o):
    """A storable copy: dates and times → ISO text, a Fraction or a numpy number → a plain number, NaN / inf → None,
    tuples → lists, keys → text."""
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, dict):
        return {str(k): plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [plain(v) for v in o]
    if isinstance(o, Fraction):
        return float(o)
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):
        try:
            o = o.item()
        except Exception:                                       # noqa: BLE001
            return str(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def evidence(read: Optional[dict], bars5) -> dict:
    """What the entry rule saw, as stored: the touch and entry candles, the levels, its rows, and the 5-minute candles
    closed by the entry candle (`t` is the candle's CLOSE stamp) — nothing later."""
    read = read if isinstance(read, dict) else {}
    entry = read.get("entry_bar_t")
    seen = [b for b in bars5 or [] if entry and isinstance(b, dict) and b.get("t") and str(b["t"]) <= str(entry)]
    return {"touch_bar_t": (read.get("facts") or {}).get("touch_bar_t"), "entry_bar_t": entry,
            "trigger": read.get("trigger"), "stop": read.get("stop"), "criteria": read.get("criteria") or [],
            "bars5": seen}


def build_doc(claim: dict, context: dict, price_cached_at, now: datetime) -> dict:
    """The whole stored doc of one `inputs.claims` entry. `claim_at` = the pass clock the claim was made on."""
    read = claim.get("read") or {}
    lag = (now - claim["at"]).total_seconds()
    return plain({
        "_id": doc_id(claim["date"], claim["symbol"], claim["setup"]), "date": claim["date"], "symbol": claim["symbol"],
        "setup": claim["setup"], "claim_id": claim["id"], "claim_at": claim["at"], "recorded_at": now,
        "lag_sec": round(lag, 3), "late": lag > GA.MAX_ENTRY_AGE_SEC, "fingerprint": SP.fingerprint("context"),
        "context": context, "facts": claim.get("facts"),
        "evidence": evidence((read.get("setups") or {}).get(claim["setup"]), (read.get("tile") or {}).get("bars5")),
        "price_cached_at": price_cached_at,
        "sources": {"claim": LS.SHORT_ALERTS, "read": LS.SHORT_READS if read else None, "prices": IN.PRICES,
                    "earnings": IN.EARNINGS, "splits": IN.SPLITS, "sector": IN.COMPANIES,
                    "read_updated_at": read.get("updated_at"), "sector_etf": context.get("sector_etf")}})


def _insert(coll, doc: dict) -> bool:
    """ONE insert-if-absent. True = this call stored it. An existing doc is never changed."""
    res = coll.update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
    return getattr(res, "upserted_id", None) is not None


def after_pass(st, out: dict, now: Optional[datetime], *, db=None, clock: Callable = time.monotonic) -> dict:
    """Store the at-trigger context of today's new short claims → counts (COUNT_KEYS, logged only). `st` is only asked
    whether it is a dry one; `out` is read, never changed. `now` None (a cron run) = the clock at each write. Budget
    RECORD_BUDGET_SEC, checked per name and set as a deadline on every read; a name left over is counted and tried
    again on the next pass."""
    counts = {k: 0 for k in COUNT_KEYS}
    day = _as_date((out or {}).get("session"))
    if getattr(st, "dry", False) or day is None:
        return counts
    t0 = clock()
    db = db if db is not None else _db()
    if db is None:
        return counts
    ro, own, each = IN.ReadOnlyDb(db), db[COLL], SP.RECORD_MAX_TIME_MS / _MS
    with _limit(SP.RECORD_BUDGET_SEC):
        with _limit(each):
            items = {doc_id(c["date"], c["symbol"], c["setup"]): c
                     for c in IN.claims(ro, sessions=[day], now=GR._utc(now)) if c.get("at") is not None}
        counts["claims"] = len(items)
        if not items:
            return counts
        with _limit(each):
            have = {d["_id"] for d in ro[COLL].find({"_id": {"$in": sorted(items)}}, {"_id": 1})}
        counts["on_file"] = len(have)
        todo = sorted((k for k in items if k not in have), key=lambda k: (items[k]["at"], k))
        frames, groups = PL._Frames(IN.daily_frame_or_raise), {}
        if todo:
            with _limit(each):
                groups = IN.company_groups(ro, [items[k]["symbol"] for k in todo])
        for i, key in enumerate(todo):
            if clock() - t0 >= SP.RECORD_BUDGET_SEC:
                counts["over_budget"] = len(todo) - i
                break
            c = items[key]
            try:
                with _limit(each):
                    context, _levels, _gate = PL.judge(ro, symbol=c["symbol"], setup=c["setup"], session=c["date"],
                                                       at=c["at"], facts=c["facts"], read=c["read"],
                                                       trigger=PL._trigger(c), frames=frames, groups=groups)
                    doc = build_doc(c, context, frames.get(c["symbol"])[1], GR._utc(now))
                    stored = _insert(own, doc)
            except Exception as exc:                            # noqa: BLE001 — one name never costs the others
                counts["failed"] += 1
                log.warning("luk short context: %s failed: %s", key, type(exc).__name__)
                continue
            counts["recorded" if stored else "on_file"] += 1
            counts["late"] += 1 if stored and doc["late"] else 0
    log.info("luk short context: %s", counts)
    return counts


__all__ = ["COLL", "COUNT_KEYS", "after_pass", "build_doc", "doc_id", "evidence", "plain"]
