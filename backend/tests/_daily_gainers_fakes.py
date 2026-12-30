"""An in-memory database for the Daily Gainers tests. No Mongo, no network; made-up names and prices only.

`Db` records every collection read (`db.reads`) and written (`db.writes`) and can raise on a named one (`db.fail`). It speaks
the few query words the package uses and REFUSES any other, so a query it cannot answer is an error, never an empty result.
`market()` = one made-up session (2026-12-29) whose build gives a short list; `Spec` rows bend it."""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

ET = ZoneInfo("America/New_York")
S, P = date(2026, 12, 29), date(2026, 12, 28)
S_ISO, P_ISO = S.isoformat(), P.isoformat()
NIGHT = datetime(2026, 12, 29, 20, 16, 2, tzinfo=ET)                       # the nightly's minute
GOOD_AT = datetime(2026, 12, 29, 16, 30, 12, tzinfo=ET).timestamp()        # the 16:30 scan
NOON_AT = datetime(2026, 12, 29, 13, 0, 4, tzinfo=ET).timestamp()          # before the close
_MISSING = object()


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    """Imported by every Daily Gainers test module: any outside connection is an error."""
    import socket

    def refuse(*a, **k):
        raise AssertionError("a Daily Gainers test tried to open a connection")
    monkeypatch.setattr(socket.socket, "connect", refuse)


# ── the database ─────────────────────────────────────────────────────────────────────────────────────────────────
def _get(doc, path):
    for part in path.split("."):
        if not isinstance(doc, dict) or part not in doc:
            return _MISSING
        doc = doc[part]
    return doc


def _hit(value, cond) -> bool:
    v = None if value is _MISSING else value                    # Mongo: a missing field equals null
    if not (isinstance(cond, dict) and any(k.startswith("$") for k in cond)):
        return v == cond
    for op, arg in cond.items():
        if op == "$in":
            ok = v in arg
        elif op == "$nin":
            ok = v not in arg
        elif op == "$ne":
            ok = v != arg
        elif op == "$lte":
            ok = v is not None and v <= arg
        else:
            raise NotImplementedError(op)
        if not ok:
            return False
    return True


def _match(doc, q) -> bool:
    return all(_hit(_get(doc, k), c) for k, c in (q or {}).items())


def _project(doc, proj):
    doc = copy.deepcopy(doc)
    if not proj:
        return doc
    slices = {k: v["$slice"] for k, v in proj.items() if isinstance(v, dict)}
    for k, n in slices.items():
        if n >= 0:
            raise NotImplementedError("$slice from the head")
        doc[k] = doc[k][n:] if isinstance(doc.get(k), list) else doc.get(k)
    plain = {k: v for k, v in proj.items() if k not in slices}
    keep = [k for k, v in plain.items() if v]
    if not keep:
        for k in plain:
            doc.pop(k, None)
        return doc
    out = {"_id": doc["_id"]} if "_id" in doc and plain.get("_id", 1) else {}
    for k in keep + list(slices):
        v = _get(doc, k)
        if v is _MISSING:
            continue
        at, parts = out, k.split(".")
        for part in parts[:-1]:
            at = at.setdefault(part, {})
        at[parts[-1]] = v
    return out


class Cursor(list):
    def sort(self, key, direction=1):
        return Cursor(sorted(self, key=lambda d: _get(d, key), reverse=direction == -1))

    def limit(self, n):
        return Cursor(self[:n]) if n else self


class Coll:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def _docs(self):
        return self.db.data.get(self.name, [])

    def _read(self):
        self.db.reads.append(self.name)
        if self.name in self.db.fail:
            raise RuntimeError(f"{self.name} is down")

    def find(self, q=None, projection=None):
        self._read()
        got = Cursor(_project(d, projection) for d in self._docs() if _match(d, q))
        if self.name in self.db.after_read:
            self.db.after_read.pop(self.name)(self.db)
        return got

    def find_one(self, q=None, projection=None):
        self._read()
        return next((_project(d, projection) for d in self._docs() if _match(d, q)), None)

    def replace_one(self, q, doc, upsert=False):
        from pymongo.errors import DuplicateKeyError
        if self.name in self.db.fail_write:
            raise RuntimeError(f"{self.name} refused the write")
        docs = self.db.data.setdefault(self.name, [])
        for i, d in enumerate(docs):
            if _match(d, q):
                self.db.writes.append(self.name)
                docs[i] = copy.deepcopy(doc)
                return
        if any(d.get("_id") == doc["_id"] for d in docs):
            raise DuplicateKeyError("duplicate _id")
        if upsert:
            self.db.writes.append(self.name)
            docs.append(copy.deepcopy(doc))


class Db:
    """`after_read` = {collection: fn(db)}: run once after that collection's next find (a write between two reads)."""

    def __init__(self, data=None):
        self.data = copy.deepcopy(data or {})
        self.reads, self.writes, self.fail, self.fail_write, self.after_read = [], [], set(), set(), {}

    def __getitem__(self, name):
        return Coll(self, name)

    def dump(self):
        return copy.deepcopy(self.data)


# ── made-up bars ─────────────────────────────────────────────────────────────────────────────────────────────────
def days_to(last: date, n: int) -> list:
    """The `n` market days that end on `last`, oldest first."""
    from catalysts.medical import reaction as RX
    out = [last]
    while len(out) < n:
        out.append(RX.prev_market_day(out[-1]))
    return out[::-1]


def bar(d: date, o, h, l, c, v, hour=5) -> dict:
    return {"date": datetime(d.year, d.month, d.day, hour), "open": o, "high": h, "low": l, "close": c, "volume": v}


# The spec's AAAA, 25 bars to 12-29: one intact block (3.30-3.60, 12-17) and one broken (4.10-4.35, 12-08).
AAAA = [[5.1, 5.15, 4.95, 5.0, 4e5], [5.0, 5.05, 4.85, 4.9, 4e5], [4.9, 4.95, 4.75, 4.8, 4e5], [4.8, 4.95, 4.75, 4.9, 4e5],
        [4.9, 4.95, 4.65, 4.7, 4e5], [4.7, 4.75, 4.55, 4.6, 4e5], [4.6, 4.65, 4.45, 4.5, 4e5], [4.5, 4.65, 4.45, 4.6, 4e5],
        [4.6, 4.65, 4.35, 4.4, 4e5], [4.4, 4.45, 4.25, 4.3, 4e5], [4.3, 4.35, 4.1, 4.15, 5e5], [4.15, 4.9, 4.1, 4.8, 9e5],
        [4.8, 4.85, 4.3, 4.4, 6e5], [4.4, 4.45, 3.9, 4.0, 7e5], [4.0, 4.05, 3.7, 3.8, 5e5], [3.8, 3.85, 3.6, 3.7, 4.5e5],
        [3.7, 3.75, 3.5, 3.55, 4.5e5], [3.55, 3.6, 3.3, 3.4, 5e5], [3.4, 4.2, 3.35, 4.1, 1.2e6], [4.1, 4.2, 3.95, 4.0, 6e5],
        [4.0, 4.1, 3.5, 3.55, 6e5], [3.55, 3.7, 3.45, 3.6, 4e5], [3.6, 3.9, 3.55, 3.85, 4e5], [3.85, 4.05, 3.8, 4.0, 5e5],
        [4.05, 6.2, 4.0, 6.0, 2e6]]


def frame(rows, last: date = S):
    import pandas as pd
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"],
                        index=pd.to_datetime(days_to(last, len(rows)))).astype(float)


def price_doc(sym, close, prev_close, volume=2e6, *, cached_at=GOOD_AT, n=25, last=S) -> dict:
    """`n` daily bars to `last`; flat at `prev_close` until the last one."""
    ds, p = days_to(last, n), prev_close
    bars = [bar(d, p, p * 1.01, p * 0.99, p, 1e6 + i) for i, d in enumerate(ds[:-1])]
    bars.append(bar(ds[-1], p, max(p, close) * 1.01, min(p, close) * 0.99, close, volume))
    return {"_id": f"pc-{sym}", "symbol": sym, "cached_at": cached_at, "bars": bars}


def aaaa_doc(**kw) -> dict:
    return {"_id": "pc-AAAA", "symbol": "AAAA", "cached_at": GOOD_AT, **kw,
            "bars": [bar(d, *r) for d, r in zip(days_to(S, len(AAAA)), AAAA)]}


def basis_doc(sym, *, read_at="2026-12-29T23:00:00Z", since="2026-08-01", rows=(), status="ok", ref="CS") -> dict:
    return {"_id": sym, "ref": {"status": "ok", "type": ref},
            "splits": {"status": status, "since": since, "rows": list(rows), "read_at": read_at}}


def split(day, a, b) -> dict:
    return {"execution_date": day, "split_from": a, "split_to": b}


def levered_doc(as_of="2026-12-29") -> dict:
    return {"_id": "latest", "as_of": as_of, "counts": {}, "rows": [
        {"etf": "BBBB", "underlying": "AAAA", "factor": 2.0, "direction": "long", "name": "Made-up 2x", "dollar_vol": 1}]}


def market(*extra, drop=()) -> dict:
    """{collection: docs}. AAAA +50%, BBBB +10% (a 2x fund) pass; CCCC was stored at 13:00; EEEE / FFFF have no 12-29 bar."""
    prices_ = [aaaa_doc(), price_doc("BBBB", 24.75, 22.5, 1e6), price_doc("CCCC", 1.75, 1.18, 3e7, cached_at=NOON_AT),
               price_doc("DOWN", 9.0, 10.0), price_doc("EEEE", 5.0, 4.9, last=P), price_doc("FFFF", 5.0, 4.9, last=P, cached_at=0),
               *extra]
    return {
        "price_cache": [d for d in prices_ if d["symbol"] not in drop],
        "si_share_basis": [basis_doc("AAAA"), basis_doc("BBBB", ref="ETF"), basis_doc("CCCC")],
        "levered_etf_map": [levered_doc()],
        "etf_info_cache": [{"_id": "BBBB", "payload": {"is_etf": True, "category": "Trading--Leveraged Equity"}}],
        "promo_universe_adds": [{"_id": s, "exchange": "XNAS"} for s in ("AAAA", "BBBB", "DOWN", "FFFF")],
        "gajjala_reads": [{"_id": f"{S_ISO}|EEEE", "date": S_ISO, "symbol": "EEEE", "ctx": {"reg_gain_pct": 61.0}}],
        "gajjala_watch_list": [{"_id": "owner", "symbols": [f"W{i:02d}" for i in range(18)]},
                               {"_id": "auto", "symbols": [f"X{i:02d}" for i in range(18)]}],
        "watchlist": [{"_id": "wl", "symbols": ["AAAA", "ZZZZ"]}]}


def prices_of(db, sym) -> dict:
    return next(d for d in db.data["price_cache"] if d["symbol"] == sym)


def next_day(db) -> None:
    """The next session's first price patch: one bar appended to every doc, `cached_at` re-stamped."""
    d = S + timedelta(days=1)
    for doc in db.data["price_cache"]:
        c = doc["bars"][-1]["close"]
        doc["bars"].append(bar(d, c, c, c, c, 1e5))
        doc["cached_at"] = datetime(2026, 12, 30, 9, 45, tzinfo=ET).timestamp()


def grouped_http(by_day: dict):
    """A provider stand-in for `prices.grouped_daily`: {ISO day: {WIRE: (close, volume)} or None = HTTP 500}."""
    class Answer:
        def __init__(self, rows):
            self.status_code, self._rows = (200, rows) if rows is not None else (500, None)

        def json(self):
            return {"results": [{"T": s, "o": c, "h": c, "l": c, "c": c, "v": v} for s, (c, v) in self._rows.items()]}

    class Http:
        def __init__(self):
            self.calls = []

        def get(self, url, params=None, timeout=None):
            self.calls.append(url[-10:])
            return Answer(by_day[url[-10:]])
    return Http()


def utc(*a) -> datetime:
    return datetime(*a, tzinfo=timezone.utc)
