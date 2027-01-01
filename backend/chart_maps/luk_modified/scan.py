"""The manual scan of LUK-MODIFIED and what is served from it. Saved daily bars in, our own collections out.

One scan at a time, in its own process (`python -m chart_maps.luk_modified.scan <run id>`), started by the owner's POST only.
It reads Mongo and nothing else: no price request, no message, no order, no schedule. A fresh state is written to our log
once per name, variant, state and merge episode; that log is the whole of its "alert".
"""
from __future__ import annotations

import hashlib
import logging
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from . import formula as F
from . import states as S
from . import store as ST

log = logging.getLogger("chart_maps.luk_modified")
STATE_ID = "latest"
INDEX = "QQQ"
CHUNK = 200                                                           # a memory bound on one read, not a rule
KEEP_DAYS = 30                                                        # stored rows, as patterns/intraday_job.py
BUSY = "a scan is already running"
NO_UNIVERSE = "universe not stored"
NO_TAU = "threshold not copied from the study yet"
WORKER_LOST = "the scan stopped before it finished"
GOOD = ("complete", "partial")                                        # a run whose rows are a list
LISTED = ("run_id", "status", "finished_at", "as_of", "counts", "tau", "tau_source")
DROPPED = ("short_history", "stale", "no_bars", "failed")
_BACKEND = Path(__file__).resolve().parents[2]


class Busy(RuntimeError):
    """A scan is running."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _lease() -> timedelta:
    from patterns.intraday_job import LEASE
    return LEASE


def _stamp(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


# ── start ───────────────────────────────────────────────────────────────────────────────────────────────────────
def start() -> dict:
    """Claim the one run and start its process. `Busy` while another one holds the claim."""
    state, now, rid = ST.collection(ST.STATE), _now(), uuid4().hex
    record = {"run_id": rid, "status": "running", "started_at": _stamp(now), "heartbeat": _stamp(now), "finished_at": None, "as_of": None,
              "total": 0, "done": 0, "coverage": {}, "counts": {}, "tau": None, "tau_source": None, "error": None}
    if (prior := last_run()).get("status") in GOOD:                   # one that stopped half way never wrote its own
        record["listed"] = _as_listed(prior)
    free = {"_id": STATE_ID, "$or": [{"status": {"$ne": "running"}}, {"heartbeat": {"$lt": _stamp(now - _lease())}}]}
    try:
        got = state.find_one_and_update(free, {"$set": record}, upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        raise Busy(BUSY) from None
    if not got or got.get("run_id") != rid:
        raise Busy(BUSY)
    try:
        subprocess.Popen([sys.executable, "-m", "chart_maps.luk_modified.scan", rid], cwd=str(_BACKEND), start_new_session=True)
    except OSError:
        state.update_one({"_id": STATE_ID, "run_id": rid}, {"$set": {"status": "failed", "finished_at": _stamp(_now()),
                                                                     "error": "the scan could not start"}})
        return {"run_id": rid, "status": "failed"}
    return {"run_id": rid, "status": "running"}


# ── the run ─────────────────────────────────────────────────────────────────────────────────────────────────────
def index_returns(meta) -> dict:
    """{date: the index's 21-session return at that close}; empty when they cannot be read."""
    from short_term_cross import vendor as V
    b = S.bars_of(ST.completed(meta)) if meta else None
    closes = b.c.tolist() if b else []
    return {d: V.trailing_return(closes, i) for i, d in enumerate(b.days)} if b else {}


def read_symbol(symbol: str, meta, tau, qqq: dict) -> dict:
    """{"why"} for a name that is not read, else {"bar_date", "rows"}: its state under every variant."""
    if meta is None:
        return {"why": "no_bars"}
    from supply_demand.quick_bounce import avg_dollar_vol
    df = ST.completed(meta)
    if df is None:
        return {"why": "failed"}                                      # the house marks this history bad
    b = S.bars_of(df)
    if b is None:
        return {"why": "no_bars"}
    a, z = S.clean_runs(b.days, b.c)[-1]
    if z - a < F.MIN_BARS:
        return {"why": "short_history"}
    r = S.read_run(b.cut(a, z), tau)
    held = {v: row for v in S.VARIANTS if (tau is not None or v not in S.NEED_TAU) and (row := S.variant_row(r, v))}
    if not held:
        return {"bar_date": b.days[-1].isoformat(), "rows": []}
    shared = S.shared_of(r)
    context = {**S.context_of(r, qqq.get(b.days[-1])), "avg_dollar_vol_50": avg_dollar_vol(df)}
    return {"bar_date": shared["bar_date"], "rows": [{"symbol": symbol, "variant": v, **row, **shared, "context": context} for v, row in held.items()]}


def event_id(symbol: str, variant: str, state: str, merge_date: str) -> str:
    return hashlib.sha1("|".join((symbol, variant, state, merge_date)).encode()).hexdigest()


def log_fresh(rows, events, when: str) -> None:
    """One log row per fresh state. A second scan of the same episode finds its id and changes nothing."""
    for r in rows:
        if r["fresh"]:
            eid = event_id(r["symbol"], r["variant"], r["state"], r["merge_date"])
            doc = {"event_id": eid, **{k: r[k] for k in ("symbol", "state", "kind", "variant", "bar_date", "merge_date", "close", "invalidation")},
                   "logged_at": when}
            events.update_one({"_id": eid}, {"$setOnInsert": doc}, upsert=True)


def _sectors(symbols) -> dict:
    from growth.tracker import _sectors as read
    return {s: sector for s, (sector, _) in read(symbols).items()} if symbols else {}


def _read_chunk(symbols, tau, qqq) -> tuple:
    """({symbol: why it was not read}, {bar date: names}, rows)."""
    saved, why, dates, rows = ST.saved_bars(symbols), {}, Counter(), []
    for s in symbols:
        try:
            got = read_symbol(s, saved.pop(s, None), tau, qqq)
        except Exception as exc:                                      # noqa: BLE001 - one bad history never ends the scan
            log.warning("luk_modified: %s not read: %s", s, type(exc).__name__)
            got = {"why": "failed"}
        if "why" in got:
            why[s] = got["why"]
        else:
            dates[got["bar_date"]] += 1
            rows += got["rows"]
    sector = _sectors(sorted({r["symbol"] for r in rows}))
    for r in rows:
        r["context"] = {**r["context"], "sector": sector.get(r["symbol"])}
    return why, dates, rows


def _coverage(universe: dict, why: Counter, dates: Counter) -> dict:
    """Every name once. `read` = current; `stale` = read, but its last completed bar is older than the newest one."""
    stale = sum(n for d, n in dates.items() if d != max(dates))
    return {"universe": len(universe["symbols"]), "read": sum(dates.values()) - stale, **dict.fromkeys(DROPPED, 0), **why, "stale": stale,
            "universe_as_of": universe["as_of"], "universe_complete": universe["complete"]}


def run(rid: str) -> None:
    state = ST.collection(ST.STATE)
    key = {"_id": STATE_ID, "run_id": rid, "status": "running"}
    if not state.find_one(key):
        return
    put = lambda **k: state.update_one(key, {"$set": {**k, "heartbeat": _stamp(_now())}})      # noqa: E731
    try:
        rows_coll, events = ST.collection(ST.ROWS), ST.collection(ST.EVENTS)
        rows_coll.create_index([("run_id", 1), ("variant", 1)])
        rows_coll.create_index("expires_at", expireAfterSeconds=0)
        events.create_index([("logged_at", -1)])
        universe, (tau, source) = ST.universe(), ST.tau()
        if universe is None:
            put(status="failed", error=NO_UNIVERSE, finished_at=_stamp(_now()))
            return
        names = universe["symbols"]
        put(total=len(names), tau=tau, tau_source=source)
        qqq = index_returns(ST.saved_bars([INDEX]).get(INDEX))
        why, dates, counts = Counter(), Counter(), {v: dict.fromkeys(S.STATES, 0) for v in S.VARIANTS}
        for i in range(0, len(names), CHUNK):
            if not state.find_one(key, {"_id": 1}):
                return                                                # another run has taken over
            dropped, seen, rows = _read_chunk(names[i:i + CHUNK], tau, qqq)
            why.update(dropped.values())
            dates.update(seen)
            for r in rows:
                counts[r["variant"]][r["state"]] += 1
            if rows:
                expires = _now() + timedelta(days=KEEP_DAYS)
                rows_coll.insert_many([{"_id": f"{rid}:{r['variant']}:{r['symbol']}", "run_id": rid, "expires_at": expires, **r} for r in rows])
                log_fresh(rows, events, _stamp(_now()))
            put(done=min(i + CHUNK, len(names)), coverage=_coverage(universe, why, dates), counts=counts, as_of=max(dates, default=None))
        end = {"status": "partial" if why["failed"] else "complete", "finished_at": _stamp(_now())}
        put(**end, listed=_as_listed({**(state.find_one(key) or {}), **end}))
    except Exception as exc:                                          # noqa: BLE001
        log.exception("luk_modified: the scan failed")
        put(status="failed", finished_at=_stamp(_now()), error=f"the scan stopped: {type(exc).__name__}")


# ── what is served ──────────────────────────────────────────────────────────────────────────────────────────────
def last_run() -> dict:
    """The stored run, or {}. A run whose process went quiet reads partial (some names done) or failed (none)."""
    doc = ST.collection(ST.STATE).find_one({"_id": STATE_ID}) or {}
    if doc.get("status") == "running" and doc.get("heartbeat", "") < _stamp(_now() - _lease()):
        doc = {**doc, "status": "partial" if doc.get("done") else "failed", "error": WORKER_LOST}
    return doc


def _as_listed(doc: dict) -> dict:
    return {k: doc.get(k) for k in LISTED}


def listed_run(doc=None) -> dict:
    """The run whose rows are served: the last one that finished (complete or partial), also while a newer one runs and after it
    failed. With none, the run itself; {} before any scan."""
    doc = last_run() if doc is None else doc
    return doc if doc.get("status") in GOOD else doc.get("listed") or doc


def row_bar(symbol: str):
    """The bar date of the name's row in the served list, or None. Every variant's row stands on the same bar."""
    rid = listed_run().get("run_id")
    return ((ST.collection(ST.ROWS).find_one({"run_id": rid, "symbol": symbol}) if rid else None) or {}).get("bar_date")


ROW_KEYS = ("symbol", "state", "kind", "fresh", "bar_date", "close", "e9", "e21", "e50", "atr14", "gap_pct", "gap_pct_5ago", "gap_atr",
            "gap_atr_5ago", "dwell", "slopes", "merge_date", "turn_date", "invalidation", "context")
EVENT_KEYS = ("event_id", "symbol", "state", "kind", "variant", "bar_date", "logged_at", "close", "invalidation")


def results(variant=None) -> dict:
    """The list of one variant. The default is ND once the study's limit is known, else S; the answer names the one it holds.
    `status` … `coverage` tell of the last run; rows, counts and tau belong to `list`, the run they were read in (`listed_run`)."""
    doc = last_run()
    held = listed_run(doc)
    tau, source = (held.get("tau"), held.get("tau_source")) if doc else ST.tau()
    variant = variant or S.default_variant(tau)
    as_of, no_tau = held.get("as_of"), tau is None and variant in S.NEED_TAU
    out = {"variant": variant, "run_id": doc.get("run_id"), "status": doc.get("status", "not_run"), "started_at": doc.get("started_at"),
           "finished_at": doc.get("finished_at"), "as_of": doc.get("as_of"), "total": doc.get("total"), "done": doc.get("done"),
           "coverage": doc.get("coverage") or {}, "tau": tau, "tau_source": source,
           "list": {k: held.get(k) for k in ("run_id", "status", "finished_at", "as_of")} if doc else None,
           "counts": (held.get("counts") or {}).get(variant) or dict.fromkeys(S.STATES, 0), "rows": []}
    if doc.get("error"):
        out["error"] = doc["error"]
    if no_tau:
        out["unavailable"] = NO_TAU
    elif doc:
        found = ST.collection(ST.ROWS).find({"run_id": held["run_id"], "variant": variant})
        out["rows"] = sorted(({**{k: r.get(k) for k in ROW_KEYS}, "stale": r["bar_date"] < as_of if as_of else None} for r in found),
                             key=lambda r: r["symbol"])
    return out


def events(limit: int) -> dict:
    found = ST.collection(ST.EVENTS).find({}).sort([("logged_at", -1), ("_id", 1)]).limit(limit)
    return {"rows": [{k: e.get(k) for k in EVENT_KEYS} for e in found]}


if __name__ == "__main__":
    run(sys.argv[1])
