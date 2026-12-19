"""🏆 Big winners — the feature-owned store (spec 3.4, 2026-12-18).

Two collections, nothing else is ever written:

* ``sepa_big_winners_sessions`` — ``_id = "YYYY-MM-DD"``: one replayed session (dates and symbols only, no prices:
  ``{year, date, s2, dm, row_syms, pool, rows, ranked, cand, spy_12m, v, built_at, by}``). ``by`` is
  ``"nightly"`` (read on its own night) or ``"rebuild"`` (re-read later). The carry session (the prior year's last
  session) lives here under its own date and its own year.
* ``sepa_big_winners`` — ``_id = year`` (int): ``{year, built_at, asof, v, winners, payload}``: the built page.

The page request (``served``) makes ONE projection read per call; the full doc is read and scrubbed only when its
``built_at`` moved (module memo). No provider call, no compute. Never raises. No TTL index: it is the record.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from sepa import big_winners as BW

log = logging.getLogger("sepa.big_winners_store")

ET = ZoneInfo("America/New_York")

COLL_SESSIONS = "sepa_big_winners_sessions"
COLL_BUILT = "sepa_big_winners"
BY_VALUES = ("rebuild", "nightly")

_LOCK = threading.Lock()
_VIEWS: dict = {}              # {year: (built_at, {"all": payload, "winners": view})}
_LIVE_FROM: dict = {}          # {ET date iso: chart_live_from iso}


# ---------------------------------------------------------------------------
# access
# ---------------------------------------------------------------------------
def _db(db=None):
    """The database handle; `db` when given (tests), else the price cache's database. None when Mongo is down
    (the `chart_maps.ath_history._coll` pattern)."""
    if db is not None:
        return db
    try:
        from sepa import prices
        price_coll = prices._get_mongo()
        if price_coll is None:
            return None
        return price_coll.database
    except Exception:                                           # noqa: BLE001
        return None


def _coll(name: str, db=None):
    h = _db(db)
    if h is None:
        return None
    try:
        return h[name]
    except Exception:                                           # noqa: BLE001
        return None


def _plain(o):
    """numpy scalars -> python, recursively (BSON refuses numpy ints)."""
    if isinstance(o, dict):
        return {k: _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    item = getattr(o, "item", None)
    if item is not None and type(o).__module__ == "numpy":
        try:
            return item()
        except Exception:                                       # noqa: BLE001
            return o
    return o


# ---------------------------------------------------------------------------
# sessions
# ---------------------------------------------------------------------------
def stamped(doc: dict, *, by: str, built_at: Optional[float] = None) -> dict:
    """The stored form of one replayed session doc (a copy; the input is not mutated)."""
    if by not in BY_VALUES:
        raise ValueError(f"by must be one of {BY_VALUES}")
    d = str(doc["date"])
    out = _plain(dict(doc))
    out.update({"_id": d, "date": d, "year": int(d[:4]), "by": by,
                "built_at": float(time.time() if built_at is None else built_at)})
    return out


def load_sessions(year: int, *, db=None) -> list[dict]:
    """Every stored session doc of `year`, by date. [] when Mongo is down."""
    c = _coll(COLL_SESSIONS, db)
    if c is None:
        return []
    try:
        docs = list(c.find({"year": int(year)}))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: load_sessions failed: %s", type(exc).__name__)
        return []
    return sorted(docs, key=lambda d: str(d.get("date") or d.get("_id")))


def load_session(date_iso: Optional[str], *, db=None) -> Optional[dict]:
    """One stored session doc by `_id` (the carry session lives in the prior year). None when absent."""
    if not date_iso:
        return None
    c = _coll(COLL_SESSIONS, db)
    if c is None:
        return None
    try:
        return c.find_one({"_id": str(date_iso)})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: load_session failed: %s", type(exc).__name__)
        return None


def save_session(doc: dict, *, by: str, db=None) -> bool:
    """Upsert one session doc by `_id` (its date), stamped `by` ("rebuild" | "nightly")."""
    out = doc if (doc.get("_id") and doc.get("by") == by) else stamped(doc, by=by)
    c = _coll(COLL_SESSIONS, db)
    if c is None:
        return False
    try:
        c.replace_one({"_id": out["_id"]}, out, upsert=True)
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: save_session failed: %s", type(exc).__name__)
        return False


# ---------------------------------------------------------------------------
# built payloads
# ---------------------------------------------------------------------------
def load_built(year: int, *, db=None) -> Optional[dict]:
    """The stored payload of `year` (all rows), None when absent."""
    c = _coll(COLL_BUILT, db)
    if c is None:
        return None
    try:
        doc = c.find_one({"_id": int(year)})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: load_built failed: %s", type(exc).__name__)
        return None
    p = (doc or {}).get("payload")
    return p if isinstance(p, dict) else None


def save_built(year: int, payload: dict, *, db=None) -> bool:
    """Upsert the built doc of `year`; top-level `winners` = payload["counts"]["winners"] (the landing read)."""
    c = _coll(COLL_BUILT, db)
    if c is None:
        return False
    try:
        winners = int(((payload or {}).get("counts") or {}).get("winners") or 0)
        doc = {"_id": int(year), "year": int(year), "built_at": payload.get("built_at"),
               "asof": payload.get("asof"), "v": payload.get("v"), "winners": winners,
               "payload": _plain(payload)}
        c.replace_one({"_id": int(year)}, doc, upsert=True)
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: save_built failed: %s", type(exc).__name__)
        return False


def _index(db=None) -> Optional[list[dict]]:
    """ONE projection read over the built docs: [{_id, winners, built_at}]. None when Mongo is down."""
    c = _coll(COLL_BUILT, db)
    if c is None:
        return None
    try:
        return [d for d in c.find({}, {"_id": 1, "winners": 1, "built_at": 1}) if isinstance(d.get("_id"), int)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: index read failed: %s", type(exc).__name__)
        return None


def _years_of(idx) -> list[int]:
    return sorted({int(d["_id"]) for d in idx or []})


def _landing_of(idx) -> Optional[int]:
    ys = _years_of(idx)
    if not ys:
        return None
    with_winner = [int(d["_id"]) for d in idx if int(d.get("winners") or 0) >= 1]
    return max(with_winner) if with_winner else ys[-1]


def years(*, db=None) -> list[int]:
    return _years_of(_index(db))


def landing_year(*, db=None) -> Optional[int]:
    """[C7] The NEWEST built year with at least one winner; none has one -> the newest built year; no doc -> None."""
    return _landing_of(_index(db))


# ---------------------------------------------------------------------------
# the page read
# ---------------------------------------------------------------------------
def _et_date(now=None) -> date:
    if now is None:
        return datetime.now(ET).date()
    if isinstance(now, datetime):
        return (now.astimezone(ET) if now.tzinfo is not None else now).date()
    if isinstance(now, date):
        return now
    return datetime.now(ET).date()


def _chart_live_from(now=None) -> Optional[str]:
    """[C9] `tvc_bars.live_from("1D", <ET date of now>)` — the chart's live window. Memoised per ET date; any fault
    -> None (not memoised)."""
    try:
        today = _et_date(now)
        key = today.isoformat()
        with _LOCK:
            hit = _LIVE_FROM.get(key)
        if hit is not None:
            return hit
        from chart_maps import tvc_bars
        iso = tvc_bars.live_from("1D", today).isoformat()
        with _LOCK:
            _LIVE_FROM.clear()
            _LIVE_FROM[key] = iso
        return iso
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: chart_live_from fault: %s", type(exc).__name__)
        return None


def _views(year: int, built_at, db=None) -> Optional[dict]:
    with _LOCK:
        hit = _VIEWS.get(year)
    if hit is not None and hit[0] == built_at:
        return hit[1]
    c = _coll(COLL_BUILT, db)
    if c is None:
        return None
    doc = c.find_one({"_id": int(year)})
    payload = (doc or {}).get("payload")
    if not isinstance(payload, dict):
        return None
    full = BW.scrub(payload)
    views = {"all": full, "winners": BW.winners_view(full)}
    with _LOCK:
        _VIEWS[year] = (built_at, views)
    return views


def served(year: Optional[int], all_rows: bool, *, db=None, now=None) -> dict:
    """The answer of `GET /sepa/big-winners`. Never raises."""
    try:
        idx = _index(db)
        ys = _years_of(idx)
        if not ys:
            return {"state": "none", "text": BW.API_NONE, "years": []}
        y = _landing_of(idx) if year is None else int(year)
        row = next((d for d in idx if int(d["_id"]) == y), None)
        views = _views(y, row.get("built_at"), db) if row is not None else None
        if views is None:
            return {"state": "none", "text": BW.API_NO_YEAR.format(year=y), "years": ys}
        body = dict(views["all"] if all_rows else views["winners"])
        body["years"] = ys
        body["chart_live_from"] = _chart_live_from(now)
        return body
    except Exception as exc:                                    # noqa: BLE001
        log.warning("big_winners_store: served failed: %s", type(exc).__name__)
        return {"state": "none", "text": BW.API_NONE, "years": []}
