"""🥇 Luk short research — the SAVED inputs: read-only handles, the ledger's own rows, daily frames, sessions (spec
§3.7, 2026-12-27). No fetch, no write, no index. UNMEASURED.

`ReadOnlyDb` lets three read methods through and raises on anything else, so a run cannot write by mistake. `FrozenDb`
serves the same three over a folder of `<collection>.jsonl` files (bson json_util, one doc a line, MANIFEST.json beside
them); its times come back naive UTC, as pymongo gives them, because a daily bar is dated by its UTC day.

Clocks. A saved 1-minute bar is stamped at its START (naive UTC); a stored 5-minute tile bar at its CLOSE (ET). The
regular session is cut by the house calendar (13:00 on a half day), never by a stored tag. How far bars reach is exact:
a minute doc through `cached_at`, a tile through `updated_at`, both less the house settle.

The claim's prices and the bars must be on one basis. The daily frame is re-adjusted when a stock splits, the claim is
not: a frame that no longer rebuilds the claim's stored close, or a split-sized close jump after the claim, blanks what
follows instead of being read as a price move. A jump that size is kept as a real move only when the stored split list,
read on or after that day, holds no split in the gap: a squeeze is a short's largest loss and must not be dropped. A
split the list names after the entry blanks what follows whatever its size, with or without a daily bar of that day.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from catalysts.medical.reaction import next_market_day
from chart_maps.gajjala import store as GS
from chart_maps.gajjala.ledger import ET, SETTLE, UTC, _D, _as_date, _aware, _num
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DL
from chart_maps.luk import ledger as LL
from chart_maps.luk import store as LS
from daytrading.data import ET_RTH_OPEN

from . import params as SP
from .exits import RES_MINUTES, SPLIT_OR_SQUEEZE, SPLIT_SEEN

log = logging.getLogger("chart_maps.luk.short_research.inputs")

READ_METHODS = ("find", "find_one", "count_documents")
REFUSED_TEXT = "short research is read-only: {name}.{attr}"
MINUTES, PRICES, EARNINGS, COMPANIES, SPLITS = ("intraday_cache", "price_cache", "earnings_calendar", "companies",
                                                "si_share_basis")
CONTEXTS = "luk_short_context"                        # the recorder's own collection; absent while the recorder is off
MANIFEST = "MANIFEST.json"
FILE = "{name}.jsonl"
MAY_BE_ABSENT = (CONTEXTS,)                           # a frozen folder without any other file is an error, never "empty"
RES_1M, RES_5M = tuple(RES_MINUTES)
RES_1D = "1d"
STOCK, SECTOR_ETF, ETF, INVERSE_ETF = "stock", "sector_etf", "etf", "inverse_etf"


# ── handles ──────────────────────────────────────────────────────────────────────────────────────────────────────
class _ReadOnlyColl:
    def __init__(self, name: str, coll):
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_coll", coll)

    def find(self, *a, **k) -> list:
        return list(self._coll.find(*a, **k))

    def find_one(self, *a, **k):
        return self._coll.find_one(*a, **k)

    def count_documents(self, *a, **k) -> int:
        return self._coll.count_documents(*a, **k)

    def __getattr__(self, attr):
        raise PermissionError(REFUSED_TEXT.format(name=self._name, attr=attr))

    def __setattr__(self, attr, value):
        raise PermissionError(REFUSED_TEXT.format(name=self._name, attr=attr))


class ReadOnlyDb:
    """`db["name"]` → a handle with find / find_one / count_documents only; any other method raises PermissionError."""

    def __init__(self, db):
        object.__setattr__(self, "_db", db)

    def __getitem__(self, name: str) -> _ReadOnlyColl:
        return _ReadOnlyColl(name, self._db[name])

    def __getattr__(self, attr):
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))

    def __setattr__(self, attr, value):
        raise PermissionError(REFUSED_TEXT.format(name="db", attr=attr))


_OPS = {"$in": lambda v, want: v in want, "$ne": lambda v, want: v != want,
        "$gte": lambda v, want: v is not None and v >= want, "$gt": lambda v, want: v is not None and v > want,
        "$lte": lambda v, want: v is not None and v <= want, "$lt": lambda v, want: v is not None and v < want}


def _matches(doc: dict, query: Optional[dict]) -> bool:
    """Equality and _OPS on top-level keys. Anything else raises: a query this cannot read must not look empty."""
    for key, want in (query or {}).items():
        if key.startswith("$") or "." in key:
            raise ValueError("a frozen folder cannot answer the query key %r" % key)
        have = doc.get(key)
        if isinstance(want, dict):
            for op, val in want.items():
                if op not in _OPS:
                    raise ValueError("a frozen folder cannot answer %r" % op)
                if not _OPS[op](have, val):
                    return False
        elif have != want:
            return False
    return True


class _FrozenColl:
    def __init__(self, docs: list):
        self._docs = docs

    def find(self, query=None, projection=None, **_k) -> list:
        return [dict(d) for d in self._docs if _matches(d, query)]

    def find_one(self, query=None, projection=None, **_k):
        return next((dict(d) for d in self._docs if _matches(d, query)), None)

    def count_documents(self, query=None, **_k) -> int:
        return sum(1 for d in self._docs if _matches(d, query))


class FrozenDb:
    """The three read methods over DIR/<collection>.jsonl. A file whose checksum is not the manifest's raises."""

    def __init__(self, folder):
        self.folder = Path(folder)
        man = self.folder / MANIFEST
        self.manifest = json.loads(man.read_text(encoding="utf-8")) if man.is_file() else {}
        self._colls: dict = {}

    @property
    def made_at(self) -> Optional[datetime]:
        """When the folder was made (aware UTC): the clock a run over it must use."""
        return LL._parse_at(self.manifest.get("made_at"))

    def __getitem__(self, name: str) -> _FrozenColl:
        if name not in self._colls:
            path = self.folder / FILE.format(name=name)
            if not path.is_file():
                if name not in MAY_BE_ABSENT:
                    raise FileNotFoundError("the frozen folder has no %s" % path.name)
                self._colls[name] = _FrozenColl([])
                return self._colls[name]
            from bson import json_util
            opts = json_util.JSONOptions(tz_aware=False)
            raw = path.read_bytes()
            want = ((self.manifest.get("collections") or {}).get(name) or {}).get("sha256")
            if want and hashlib.sha256(raw).hexdigest() != want:
                raise ValueError("%s does not match its manifest checksum" % path.name)
            self._colls[name] = _FrozenColl([json_util.loads(line, json_options=opts)
                                             for line in raw.decode("utf-8").splitlines() if line.strip()])
        return self._colls[name]


def luk_store(ro) -> LS.LukStore:
    """A LukStore on the four read-only handles the rows need. Every other Luk collection is a refusing stub, so none
    can open its own client."""
    colls = {n: LS._Refusing(phys) for n, phys in LS.LOGICAL.items()}
    colls[LS.SCREENS_KEY] = LS._Refusing(LS.SCREENS)
    colls.update({GS.LEDGER: ro[LS.LEDGER], GS.DAILY: ro[LS.DAILY], LS.SHORT_READS_KEY: ro[LS.SHORT_READS],
                  LS.SHORT_ALERTS_KEY: ro[LS.SHORT_ALERTS]})
    return LS.LukStore(colls=colls)


# ── the ledger's rows ────────────────────────────────────────────────────────────────────────────────────────────
def _facts(read: Optional[dict], daily: Optional[dict]) -> Optional[dict]:
    """The daily facts the pass itself stored for that session: on the read, else on the daily doc."""
    for doc in (read, daily):
        f = (doc or {}).get("facts")
        if isinstance(f, dict) and f:
            return f
    return None


def claims(ro, *, sessions, now) -> list:
    """Every stored short claim of `sessions` recorded by `now`, in the ledger's order, joined to its ledger doc and its
    read. Each = {id, date, symbol, setup, trigger, stop, fill_px, fill_t (what `simulate` takes; the fill is the
    ledger's own), at, row, doc, read, facts}. Raises LedgerReadError when the claims or the ledger cannot be read."""
    st, now = luk_store(ro), _aware(now)
    rows = [r for r in LL.rows_for(sessions, st, side=LL.SIDE_SHORT)
            if not isinstance(r.get("at_utc"), datetime) or r["at_utc"] <= now]
    if not rows:
        return []
    stored = st.ledger_docs(sorted({r["date"] for r in rows}))
    if stored is None:
        raise LL.LedgerReadError("luk_ledger could not be read")
    docs = {d.get("_id"): d for d in stored if isinstance(d, dict)}
    keys = {r["id"]: GS.key(r["date"], r["symbol"]) for r in rows}
    ids = sorted(set(keys.values()))
    reads = {d["_id"]: d for d in ro[LS.SHORT_READS].find({"_id": {"$in": ids}})}
    dailies = {d["_id"]: d for d in ro[LS.DAILY].find({"_id": {"$in": ids}})}
    out = []
    for r in rows:
        doc, read = docs.get(r["id"]), reads.get(keys[r["id"]])
        fill = doc.get("fill") if doc and doc.get("version") == LL.GRADE_VERSION else None
        fill = fill if isinstance(fill, dict) and fill.get("entry") == LL.FILLED else {}
        out.append({"id": r["id"], "date": r["date"], "symbol": r["symbol"], "setup": r["setup"],
                    "trigger": r["trigger"], "stop": r["stop"], "fill_px": _num(fill.get("fill_px")),
                    "fill_t": fill.get("fill_t"), "at": r.get("at_utc"), "row": r, "doc": doc, "read": read,
                    "facts": _facts(read, dailies.get(keys[r["id"]]))})
    return out


def recorded_contexts(ro, sessions) -> dict:
    """{claim id: the recorder's doc} — the one under today's context fingerprint, else the newest older one."""
    days = [d.isoformat() for d in LL.clip(sessions)]
    fp, out = SP.fingerprint("context"), {}
    for d in ro[CONTEXTS].find({"date": {"$in": days}}):
        cid, have = d.get("claim_id"), out.get(d.get("claim_id"))
        rank = (d.get("fingerprint") == fp, str(d.get("recorded_at") or ""))
        if cid and (have is None or rank > (have.get("fingerprint") == fp, str(have.get("recorded_at") or ""))):
            out[cid] = d
    return out


# ── daily bars ───────────────────────────────────────────────────────────────────────────────────────────────────
def daily_frame(symbol: str) -> tuple:
    """(daily bars | None, when the cache doc was written | None) — a read of the house cache, never a fetch."""
    from sepa import prices
    got = prices.cached_frame_meta(symbol)
    return (got["frame"], got["cached_at"]) if got else (None, None)


class PriceReadError(RuntimeError):
    """The price cache could not be asked. Never the same as "no daily bars on file"."""


def daily_frame_or_raise(symbol: str) -> tuple:
    """`daily_frame` for a caller that stores the answer for good: a failed read RAISES, (None, None) means the cache
    was read and holds no bars of the name. The house reader (`cached_frame_meta`) returns None for both, so its one
    query and its shaping are repeated here on the house's own handle; a test pins the two equal."""
    import pandas as pd
    from sepa import prices
    sym = str(symbol or "").strip().upper()
    coll = prices._get_mongo()
    if coll is None:
        raise PriceReadError("the price cache is not reachable")
    doc = coll.find_one({"symbol": sym})
    bars, cached_at = (doc or {}).get("bars") or [], _num((doc or {}).get("cached_at"))
    if not bars or cached_at is None:
        return None, None
    df = pd.DataFrame(bars)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
    df = prices._drop_phantom_tail(prices._cut_foreign_head(df, sym))
    return (None, None) if df is None or df.empty else (df, cached_at)


def on_claim_basis(frame, facts: Optional[dict]) -> Optional[bool]:
    """Does the frame still show the close the claim's facts were stored with? None without stored facts."""
    want, as_of = _num((facts or {}).get("close")), _as_date((facts or {}).get("as_of"))
    if want is None or not want > 0 or as_of is None:
        return None
    rows = DL._through(frame, as_of)
    if rows is None or not DL._holds(rows, as_of):
        return False
    got = _num(rows.sort_index()["close"].iloc[-1])
    return got is not None and abs(got / want - 1) <= SP.PARITY_TOL


def _daily_rows(frame, cached_at, since: date) -> dict:
    """{date: {o, h, l, c, ema9}} of every row from `since` on that the cache doc was written after the close of. The 9
    EMA is the house one over all the closes through that row."""
    if frame is None or not len(frame):
        return {}
    from orderflow.signals import ema
    df = frame.sort_index()
    span = int(LC.LUK_PULLBACK_DAILY_EMA)
    e9 = ema(df["close"].astype(float), span)
    out = {}
    for i, ts in enumerate(DL._dates(df)):
        d = ts.date()
        if d < since or not DL.trusted_through(cached_at, d):
            continue
        row = {k: _num(df[col].iloc[i]) for k, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"))}
        if any(v is None for v in row.values()):
            continue
        out[d] = dict(row, ema9=_num(e9.iloc[i]) if i + 1 >= span else None)
    return out


def _split_sized(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None or min(a, b) <= 0:
        return False
    return max(a, b) / min(a, b) >= SP.SPLIT_JUMP_RATIO


def _close_doubted(day: dict, bars: list) -> bool:
    """Is the daily close not the session's own? It is off the last regular minute by more than DAILY_CLOSE_TOL_PCT AND
    there is a second sign: the daily high or low does not cover the minutes (a half-session bar), or the two closes sit
    on opposite sides of the 9 EMA, so the exit rule would hang on which one is right. A gap alone is no sign: the
    closing print is not in the last minute bar, and on a thin or low-priced name one cent is over the tolerance."""
    last = bars[-1][4]
    if not last or abs(day["c"] / last - 1) * 100 <= SP.DAILY_CLOSE_TOL_PCT:
        return False
    covers = _D(day["h"]) >= max(_D(b[2]) for b in bars) and _D(day["l"]) <= min(_D(b[3]) for b in bars)
    ema9 = day["ema9"]
    return not covers or ema9 is None or (_D(day["c"]) > _D(ema9)) != (_D(last) > _D(ema9))


# ── intraday bars ────────────────────────────────────────────────────────────────────────────────────────────────
def _floor(t: datetime, minutes: int) -> datetime:
    return t.replace(minute=t.minute // minutes * minutes, second=0, microsecond=0)


def _bar(start: datetime, row: dict, names: tuple) -> Optional[tuple]:
    px = [_num(row.get(n)) for n in names[:4]]
    return None if any(v is None for v in px) else (start,) + tuple(px) + (_num(row.get(names[4])) or 0.0,)


def _keep(rows: list, width: timedelta, open_t, close_t, through_t) -> list:
    """Regular-session bars finished by `through_t`, oldest first, one per start."""
    out = {b[0]: b for b in rows if b is not None and open_t <= b[0] < close_t and b[0] + width <= through_t}
    return [out[t] for t in sorted(out)]


def minute_bars(doc: Optional[dict], open_t: datetime, close_t: datetime) -> Optional[tuple]:
    """(bars, through_t) of a saved minute doc — its stamps are bar STARTS, naive UTC. Whole only when it was cached
    after the close; else it ends at the last minute finished by then. None without a doc or its time."""
    at = (doc or {}).get("cached_at")
    if not (doc or {}).get("bars") or not isinstance(at, datetime):
        return None
    width = timedelta(minutes=RES_MINUTES[RES_1M])
    through = min(close_t, _floor(_aware(at) - SETTLE, RES_MINUTES[RES_1M]))
    rows = []
    for b in doc["bars"]:
        t = LL._parse_at(b.get("ts_utc"))
        rows.append(None if t is None else _bar(t, b, ("open", "high", "low", "close", "volume")))
    return _keep(rows, width, open_t, close_t, through), through


def tile_bars(read: Optional[dict], open_t: datetime, close_t: datetime) -> Optional[tuple]:
    """(bars, through_t) of a read's 5-minute tile — its stamps are bar CLOSES, ET. The pass re-reads the whole day, so
    a tile is whole through `updated_at`. None without bars or that time."""
    bars = ((read or {}).get("tile") or {}).get("bars5")
    at = (read or {}).get("updated_at")
    if not bars or not isinstance(at, datetime):
        return None
    n = RES_MINUTES[RES_5M]
    width = timedelta(minutes=n)
    through = min(close_t, _floor(_aware(at) - SETTLE, n))
    rows = []
    for b in bars:
        try:
            end = datetime.strptime(str(b.get("t"))[:16], "%Y-%m-%d %H:%M").replace(tzinfo=ET).astimezone(UTC)
        except ValueError:
            continue
        rows.append(_bar(end - width, b, ("o", "h", "l", "c", "v")))
    return _keep(rows, width, open_t, close_t, through), through


def session_reads(ro, symbol: str, day: str) -> tuple:
    """(the saved minute doc | None, the session's short read | None)."""
    return (ro[MINUTES].find_one({"symbol": symbol, "date": day}),
            ro[LS.SHORT_READS].find_one({"_id": GS.key(day, symbol)}))


def _best(minute: Optional[tuple], tile: Optional[tuple]) -> tuple:
    """(res, bars, through_t): the minutes, unless they stop early and the 5-minute tile reaches further."""
    if minute is not None and (tile is None or minute[1] >= tile[1]):
        return RES_1M, minute[0], minute[1]
    if tile is not None:
        return RES_5M, tile[0], tile[1]
    return None, [], None


def closed_sessions(first: date, now: datetime) -> list:
    """The market days from `first` that have closed and settled by `now`."""
    out, d = [], first
    while _aware(now) >= LL.close_utc(d) + SETTLE:
        out.append(d)
        d = next_market_day(d)
    return out


def sessions_for(ro, claim: dict, frame, cached_at, now) -> list:
    """Every closed session from the claim's own on, oldest first, as `exits.simulate` reads them. Minutes, else the
    5-minute tile, else the daily bar alone, else nothing. Intraday bars are read through the first session that closes
    over its 9 EMA (every variant is out there); later sessions carry their daily bar only.

    The daily close and its 9 EMA are dropped when `_close_doubted`: the house cache can hold a half-session bar. After
    the entry session nothing is served, and `blind` says why, from a split the stored list names on, or from a
    split-sized jump off the last known close on unless that list rules a split out. The jump is read to the daily close,
    or to the first regular bar when the daily cache has no row of that session."""
    first = _as_date(claim["date"])
    basis = on_claim_basis(frame, claim.get("facts")) if frame is not None else None
    before = DL._prev_market_day(first)
    rows = {} if basis is False else _daily_rows(frame, cached_at, before)
    prev = rows.get(before)
    known = (before, prev["c"]) if prev else (first, None)     # the last close seen, and its day
    out, over, broken, blind = [], False, basis is False, None
    for i, d in enumerate(closed_sessions(first, now)):
        day = rows.get(d)
        open_t = datetime.combine(d, ET_RTH_OPEN, tzinfo=ET).astimezone(UTC)
        s = {"date": d.isoformat(), "res": None, "bars": [], "open_t": open_t, "close_t": LL.close_utc(d),
             "through_t": None, "day": None, "close": None, "ema9_close": None, "prior_low": None, "blind": None}
        if not over and not (broken and i):
            minute, read = session_reads(ro, claim["symbol"], s["date"])
            s["res"], s["bars"], s["through_t"] = _best(minute_bars(minute, open_t, s["close_t"]),
                                                        tile_bars(read, open_t, s["close_t"]))
        if not broken:
            px = day["c"] if day else s["bars"][0][1] if i and s["bars"] else None
            jump = _split_sized(known[1], px)
            if jump or (i and not over):                        # a split on the entry day is in the claim's own prices
                split = split_between(ro, claim["symbol"], max(known[0], first) if i else before, d)
                if split or (jump and split is None):
                    broken, blind = True, SPLIT_SEEN if split else SPLIT_OR_SQUEEZE
                    if i:
                        s.update(res=None, bars=[], through_t=None)
        s.update(prior_low=None if broken else (prev or {}).get("l"), blind=blind)
        if day is not None and not broken:
            whole = s["res"] == RES_1M and s["bars"] and s["through_t"] >= s["close_t"]
            if whole and _close_doubted(day, s["bars"]):
                day = None
            else:
                s.update(day={k: day[k] for k in ("o", "h", "l", "c")}, close=day["c"], ema9_close=day["ema9"],
                         res=s["res"] or RES_1D)
        over = over or (s["close"] is not None and s["ema9_close"] is not None
                        and _D(s["close"]) > _D(s["ema9_close"]))
        prev = day if not broken else None
        if prev or s["bars"]:
            known = (d, prev["c"] if prev else s["bars"][-1][4])
        out.append(s)
    return out


# ── what the context reads beside the bars ───────────────────────────────────────────────────────────────────────
def company_groups(ro, symbols) -> dict:
    """{SYM: (industry, sector)} off the stored company docs with the house corrections (what
    `sepa.group_leadership._industry_map` returns, read through this handle)."""
    from companies import sector_overrides
    syms = sorted({str(s).upper() for s in symbols or [] if s})
    docs = [sector_overrides.apply(d) for d in ro[COMPANIES].find({"symbol": {"$in": syms}})] if syms else []
    return {d["symbol"]: (d.get("industry"), d.get("sector")) for d in docs}


def split_rows(ro, symbol: str) -> Optional[list]:
    """The stored split list; None when it was not read whole (never "no splits")."""
    sp = (ro[SPLITS].find_one({"_id": symbol}) or {}).get("splits")
    if not isinstance(sp, dict) or sp.get("status") != "ok" or not isinstance(sp.get("rows"), list):
        return None
    return sp["rows"]


def split_between(ro, symbol: str, after: date, day: date) -> Optional[bool]:
    """Does the stored list hold a split dated after `after` and through `day`? None = it cannot say: not read whole,
    read before `day`, starting later than the gap, or holding a row without a date."""
    rows = split_rows(ro, symbol)
    if rows is None:
        return None
    dates = [_as_date((r or {}).get("execution_date")) for r in rows]
    if any(e is not None and after < e <= day for e in dates):
        return True
    sp = ro[SPLITS].find_one({"_id": symbol})["splits"]
    read, since = LL._parse_at(sp.get("read_at")), _as_date(sp.get("since"))
    if None in dates or read is None or read.astimezone(ET).date() < day or since is None or since > after:
        return None
    return False


def earnings_doc(ro, symbol: str) -> Optional[dict]:
    return ro[EARNINGS].find_one({"_id": symbol})


def instrument_of(symbol: str, read: Optional[dict]) -> str:
    """stock | sector_etf (he reads its chart for his shorts) | inverse_etf (he buys it) | etf."""
    if symbol in LC.LUK_SHORT_ETFS_HIS:
        return SECTOR_ETF
    if (read or {}).get("inverse_of") or symbol in LC.LUK_SHORT_VEHICLES.values():
        return INVERSE_ETF
    return ETF if (read or {}).get("etf") or symbol in LC.LUK_SHORT_ETFS else STOCK


__all__ = ["ReadOnlyDb", "FrozenDb", "luk_store", "claims", "recorded_contexts", "daily_frame", "on_claim_basis",
           "daily_frame_or_raise", "PriceReadError", "split_between", "minute_bars", "tile_bars", "session_reads", "closed_sessions", "sessions_for",
           "company_groups", "split_rows", "earnings_doc", "instrument_of", "READ_METHODS"]
