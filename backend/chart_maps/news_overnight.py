"""🌙 Overnight news view — the IO shell: score, backfill, serve (spec news_llm/build/spec.md §3.2, WP be-run).

Ajay 2026-12-20, verbatim: "I need you to look in to Alejandro lopez lira research he is a Finance Phd from Floria and
writted new around over night new and reaction.. I need you to tell me bullish and bearish news related workflow on how
other are using it and create a tab for me or add it to the existing news tab and share me the link".

Each overnight single-ticker headline that names its company is labelled YES / NO / UNKNOWN by the LOCAL model with the
Lopez-Lira & Tang prompt (news_overnight_core.NO_PROMPT_V1); the app counts the labels. Every rule, word and number
lives in news_overnight_core (`C`); this module only moves data:

  score()     one run for one session: nine early exits that write NOTHING, then a lease, a budget clock that starts
              at the lease claim, the paged Massive fetch, the counted filter chain, one model call per headline.
              A failed call (raised · ok False · an empty reply · an unclosed think block) writes NO label, records the
              pair as `failed_pair`, sets a backoff and ends the run; the pair goes to the BACK of the next run's
              queue and is never retired.
  backfill()  closed sessions in a range under one lease, one budget clock and one call cap; ONE run doc per session
              worked on; a session whose backfill run already ended `done` is skipped with no fetch.
  served()    the GET's payload: Mongo reads only (labels, runs, reactions, verdicts) + at most ONE background kick
              (settle first, then score). The request thread never imports the model client or a price engine.

The settle step (final gap and open→close) lives in news_overnight_settle; it is reached ONLY through a lazy import
inside a function, or an injected `settle=` keyword. UNMEASURED; display only — gates nothing, pushes nothing.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import os
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from . import news_overnight_core as C

log = logging.getLogger("chart_maps.news_overnight")

_LOCK = threading.Lock()                 # one scoring run per process
_KICK_LOCK = threading.Lock()            # one background kick per process

EXIT_OK, EXIT_ARGS, EXIT_STORE = 0, 2, 3
FILTER_KEYS = ("fetched", "multi_ticker", "opinion", "solicitation", "mover", "not_attributed", "dup", "eligible")
FETCH_ERROR_KEYS = ("errors", "massive_http_status", "massive_bad_next_url", "massive_no_key")
NOTE = ("Each headline was labelled good, bad or unknown by the local model with the Lopez-Lira & Tang prompt; the app "
        "counts the labels. UNMEASURED on this app's data — a label, not a forecast. The gap and the open→close move are "
        "Massive's final daily bars, printed from the day after the session, as a record. Nothing here gates a scan, "
        "pushes a phone, sorts another board, sizes a position or enters a lane. Not advice.")
STATE_STORE_DOWN = "overnight news store unavailable"
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _epoch(dt: datetime) -> float:
    return dt.timestamp()


def _redact(text) -> str:
    try:
        from observability.logsetup import redact
        return (redact(str(text)) or "")[:160]
    except Exception:                                           # noqa: BLE001
        return str(text)[:160]


def _is_dup(exc) -> bool:
    try:
        from pymongo.errors import DuplicateKeyError
        if isinstance(exc, DuplicateKeyError):
            return True
    except Exception:                                           # noqa: BLE001
        pass
    return type(exc).__name__ == "DuplicateKeyError"


def _finite(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _int_or_none(v) -> Optional[int]:
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return int(v)


def _newest(coll, flt: dict, key: str) -> Optional[dict]:
    """The newest doc of `flt` by `key` (one find, sort, limit 1). None on any failure."""
    try:
        for d in coll.find(flt).sort(key, -1).limit(1):
            return d
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: read failed: %s", _redact(exc))
    return None


def _live_backoff(doc: Optional[dict], now: datetime) -> Optional[float]:
    """The backoff end of a run doc when it is still in force, else None."""
    b = _finite((doc or {}).get("backoff_until_epoch"))
    return b if b is not None and b > _epoch(now) else None


def _slot_busy(at: datetime, timeout: int) -> Optional[str]:
    return C.slot_busy_reason(at) or C.slot_busy_reason(at + timedelta(seconds=timeout))


def _default_settle():
    from . import news_overnight_settle                       # lazy: the two shells never import each other at top
    return news_overnight_settle.settle


def _default_chat():
    import llm                                                 # lazy: never on the request thread
    return llm.chat


def _default_names() -> dict:
    from sepa import company_names
    return company_names.all_names() or {}


def _default_links() -> Callable:
    """The stored StockTwits-linked rows of a session (news_overnight_links.articles — a Mongo read, never a
    StockTwits call). The links module missing → a callable returning []."""
    try:
        from . import news_overnight_links as L                # lazy: the shells never import each other at top
        return L.articles
    except ImportError:
        return lambda session: []


def _default_harvest() -> Callable:
    """news_overnight_links.harvest — reached from `main` ONLY, never from score / served / a page request (F3)."""
    try:
        from . import news_overnight_links as L
        return L.harvest
    except ImportError:
        return lambda *a, **k: {"ran": False, "reason": "unavailable"}


# ---------------------------------------------------------------------------
# fetch + indexes
# ---------------------------------------------------------------------------
def fetch_window(start_utc: datetime, end_utc: datetime, *, get=None, key=None) -> tuple:
    """Every Massive market-wide headline published in [start_utc, end_utc) — the ONE market-wide reader
    (catalysts.medical.sources.massive_marketwide), windowed and paged up to C.NO_MAX_PAGES. Never raises."""
    from catalysts.medical import sources as SRC
    counts: dict = {}
    if key is None:
        try:
            from massive_keys import stocks_key
            key = stocks_key()
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight: no Massive key: %s", _redact(exc))
            key = ""
    if not key:
        counts["massive_no_key"] = 1
        return [], counts
    try:
        arts = asyncio.run(SRC.massive_marketwide(start_utc, until_utc=end_utc, max_pages=C.NO_MAX_PAGES,
                                                  get=get, key=key, counts=counts))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: fetch failed: %s", _redact(exc))
        counts["errors"] = counts.get("errors", 0) + 1
        arts = []
    return list(arts or []), counts


def _fetch_error(counts: dict) -> bool:
    return any((counts or {}).get(k) for k in FETCH_ERROR_KEYS)


def _fetch_partial(counts: dict) -> bool:
    """True when any page of the window failed or was cut, so the rows are not the whole window."""
    c = counts if isinstance(counts, dict) else {}
    return _fetch_error(c) or "massive_http_status" in c or bool(c.get("massive_truncated"))


def ensure_indexes(labels, runs) -> None:
    try:
        labels.create_index([("article_id", 1), ("ticker", 1), ("prompt_version", 1)], unique=True)
        labels.create_index([("session", 1), ("prompt_version", 1)])
        runs.create_index([("kind", 1), ("session", 1), ("started_at_epoch", 1)])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: index build failed: %s", _redact(exc))


# ---------------------------------------------------------------------------
# one session's pass (shared by score and backfill)
# ---------------------------------------------------------------------------
def _new_run_doc(session: date, pv: str, trigger: str, now: datetime) -> dict:
    return {"kind": "run", "session": session.isoformat(), "prompt_version": pv, "trigger": trigger,
            "started_at_epoch": _epoch(now), "started_at": C.iso_z(_epoch(now)),
            "ended_at_epoch": None, "ended_at": None, "counts": {}, "already_scored": 0, "scored": 0,
            "refused": 0, "remaining": None, "stopped": None, "backoff_until_epoch": None, "failed_pair": None,
            "fail_kind": None, "model": os.getenv("LLM_MODEL") or None, "latencies_ms": [],
            "latency_ms_median": None, "latency_ms_max": None, "output_tokens_max": None, "error": None}


def _finish_run_doc(doc: dict, ended: datetime) -> dict:
    lat = sorted(int(x) for x in doc.get("latencies_ms") or [])
    if lat:
        mid = len(lat) // 2
        doc["latency_ms_median"] = lat[mid] if len(lat) % 2 else int(round((lat[mid - 1] + lat[mid]) / 2))
        doc["latency_ms_max"] = lat[-1]
    doc["ended_at_epoch"] = _epoch(ended)
    doc["ended_at"] = C.iso_z(_epoch(ended))
    if doc.get("stopped") is None:
        doc["stopped"] = "error"
    return doc


def _label_doc(row: dict, *, session: date, pv: str, label: str, reason: Optional[str], resp: dict,
               latency_ms: Optional[int], at: datetime, window_end: datetime, cutoff_unknown: bool,
               trigger: str) -> dict:
    return {"article_id": row["article_id"], "ticker": row["ticker"], "prompt_version": pv,
            "session": session.isoformat(), "published_epoch": int(row["published_epoch"]),
            "published_iso": C.iso_z(row["published_epoch"]), "publisher": row.get("publisher"),
            "title": row.get("title"), "url": row.get("url"), "name": row.get("name"),
            "name_source": row.get("name_source"), "label": label, "reason": reason, "provider": C.PROVIDER,
            "model": resp.get("model") or os.getenv("LLM_MODEL") or None, "latency_ms": latency_ms,
            "output_tokens": _int_or_none(resp.get("output_tokens")), "scored_at_epoch": _epoch(at),
            "scored_at": C.iso_z(_epoch(at)), "scored_before_open": at < window_end,
            "cutoff_unknown": bool(cutoff_unknown), "trigger": trigger, "measured": False,
            "feed": row.get("feed") or C.NO_FEED_MASSIVE}


def _session_pass(doc: dict, session: date, *, now: datetime, t_claim: float, clock: Callable, calls_left: int,
                  pv: str, trigger: str, cutoff_unknown: bool, fetch: Callable, chat: Callable, names: dict,
                  labels, runs, links: Optional[Callable] = None) -> int:
    """Score one session into `doc` (mutated). Returns the number of model calls made. The stored StockTwits-linked
    rows join the feed rows in ONE counted chain; while the feed's fetch is not whole they are held (C.eligible
    `hold_links`). The plain rows (opinion pages, listed outlets) are kept in one state doc per session — only after a
    whole fetch."""
    start, end = C.window_for(session)
    s_iso = session.isoformat()
    _, timeout = C.call_budget()
    max_tokens = C.call_budget()[0]
    ensure_indexes(labels, runs)
    try:
        articles, fcounts = fetch(start, min(now, end))
    except Exception as exc:                                    # noqa: BLE001
        articles, fcounts = [], {"errors": 1}
        doc["error"] = _redact(exc)
    fcounts = dict(fcounts or {})
    link_arts = []
    try:
        link_arts = list((links or _default_links())(session) or [])
    except Exception as exc:                                    # noqa: BLE001
        fcounts["link_errors"] = 1                              # not a FETCH_ERROR_KEYS key: the feed rows go on
        log.warning("news_overnight: links read failed: %s", _redact(exc))
    partial = _fetch_partial(fcounts)
    plain = []
    rows, ecounts = C.eligible(list(articles or []) + link_arts, session, names=names, plain=plain,
                               hold_links=partial)
    doc["counts"] = {**fcounts, **dict(ecounts or {})}
    if not partial:
        try:
            runs.replace_one({"_id": "plain|%s|%s" % (s_iso, pv)},
                             {"kind": "plain", "session": s_iso, "prompt_version": pv, "rows": plain,
                              "count": len(plain), "at_epoch": _epoch(now)}, upsert=True)
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight: plain state write failed: %s", _redact(exc))
    done = set()
    for d in labels.find({"session": s_iso, "prompt_version": pv}, {"article_id": 1, "ticker": 1}):
        done.add((d.get("article_id"), d.get("ticker")))
    deferred = set()
    for d in runs.find({"kind": "run", "session": s_iso, "prompt_version": pv}, {"failed_pair": 1}):
        fp = d.get("failed_pair") or None
        if isinstance(fp, dict) and fp.get("article_id") is not None:
            deferred.add((fp.get("article_id"), fp.get("ticker")))
    doc["already_scored"] = sum(1 for r in rows if (r["article_id"], r["ticker"]) in done)
    todo = C.order_todo([r for r in rows if (r["article_id"], r["ticker"]) not in done], deferred)
    finished = 0
    calls = 0
    tokens_max = None
    if not articles and _fetch_error(fcounts):
        doc["stopped"] = "fetch_failed"
    for row in todo[:max(0, calls_left)]:
        elapsed = clock() - t_claim
        if elapsed >= C.NO_RUN_BUDGET_SEC:
            doc["stopped"] = "budget"
            break
        live = now + timedelta(seconds=elapsed)
        if _slot_busy(live, timeout):
            doc["stopped"] = "slot_window"
            break
        if C.kill_switch_on():
            doc["stopped"] = "kill_switch"
            break
        t0 = clock()
        calls += 1
        resp, fail_kind, err = None, None, None
        try:
            resp = chat(C.build_prompt(row["name"], row["title"]), system=C.NO_SYSTEM_V1, provider=C.PROVIDER,
                        temperature=0, max_tokens=max_tokens, timeout=timeout)
        except Exception as exc:                                # noqa: BLE001
            fail_kind, err = "call_failed", _redact(exc)
        resp = resp if isinstance(resp, dict) else {}
        lat_sec = _finite(resp.get("latency_sec"))
        latency_ms = int(round((lat_sec if lat_sec is not None else max(0.0, clock() - t0)) * 1000))
        doc["latencies_ms"].append(latency_ms)
        tok = _int_or_none(resp.get("output_tokens"))
        if tok is not None:
            tokens_max = tok if tokens_max is None else max(tokens_max, tok)
        label, reason = None, None
        if fail_kind is None:
            if not resp.get("ok"):
                fail_kind, err = "call_failed", _redact(resp.get("error") or "not ok")
            else:
                label, reason = C.parse_label(resp.get("text"))
                if reason in C.TRANSIENT_REASONS:
                    fail_kind = reason
        at = now + timedelta(seconds=clock() - t_claim)
        if fail_kind is not None:
            doc.update(stopped="backoff", fail_kind=fail_kind, error=err,
                       failed_pair={"article_id": row["article_id"], "ticker": row["ticker"]},
                       backoff_until_epoch=_epoch(at) + C.NO_BACKOFF_SEC)
            break
        try:
            labels.insert_one(_label_doc(row, session=session, pv=pv, label=label, reason=reason, resp=resp,
                                         latency_ms=latency_ms, at=at, window_end=end,
                                         cutoff_unknown=cutoff_unknown, trigger=trigger))
            doc["scored"] += 1
            if label == C.REFUSED:
                doc["refused"] += 1
        except Exception as exc:                                # noqa: BLE001
            if not _is_dup(exc):
                doc.update(stopped="store_down", error=_redact(exc))
                break
        finished += 1
    doc["output_tokens_max"] = tokens_max
    doc["remaining"] = max(0, len(todo) - finished)
    if doc.get("stopped") is None:
        if doc["remaining"] == 0 and _fetch_partial(fcounts):
            doc["stopped"] = "fetch_partial"
        else:
            doc["stopped"] = "done" if doc["remaining"] == 0 else "cap"
    return calls


# ---------------------------------------------------------------------------
# score
# ---------------------------------------------------------------------------
def score(session=None, *, now=None, trigger="cli", max_calls=None, backfill=False, prompt_version=None,
          fetch=None, chat=None, names=None, labels=None, runs=None, clock=None, links=None) -> dict:
    """One scoring run for one session. Never raises. Every early exit returns {"ran": False, "reason": …} and
    writes nothing."""
    try:
        return _score(session, now=now, trigger=trigger, max_calls=max_calls, backfill=backfill,
                      prompt_version=prompt_version, fetch=fetch, chat=chat, names=names, labels=labels,
                      runs=runs, clock=clock, links=links)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: score failed: %s", _redact(exc))
        return {"ran": False, "reason": "error", "error": _redact(exc)}


def _score(session, *, now, trigger, max_calls, backfill, prompt_version, fetch, chat, names, labels, runs,
           clock, links=None) -> dict:
    now = _utcnow() if now is None else now
    clock = time.time if clock is None else clock
    pv = prompt_version or C.NO_PROMPT_VERSION
    if C.kill_switch_on():                                                         # 1
        return {"ran": False, "reason": "kill_switch"}
    if isinstance(session, str):                                                   # 2
        session = C.parse_session(session, now)
    session = session if isinstance(session, date) else C.current_session(now)
    _, end = C.window_for(session)
    if not backfill and now >= end:
        return {"ran": False, "reason": "window_closed"}
    _, timeout = C.call_budget()                                                   # 3
    if _slot_busy(now, timeout):
        return {"ran": False, "reason": "slot_window"}
    allowed, _why, cutoff_unknown = C.cutoff_guard(os.getenv("LLM_MODEL"), session, backfill=backfill)   # 4
    if not allowed:
        return {"ran": False, "reason": "cutoff_guard"}
    labels = C.coll(C.LABELS) if labels is None else labels                        # 5
    runs = C.coll(C.RUNS) if runs is None else runs
    if labels is None or runs is None:
        return {"ran": False, "reason": "store_down"}
    names = _default_names() if names is None else names                           # 6
    if not names and C.NO_ATTRIBUTION != "off":
        return {"ran": False, "reason": "names_down"}
    if _live_backoff(_newest(runs, {"kind": "run"}, "started_at_epoch"), now) is not None:   # 7
        return {"ran": False, "reason": "backoff"}
    if not _LOCK.acquire(blocking=False):                                          # 8
        return {"ran": False, "reason": "busy_in_process"}
    from catalysts.medical import store as ST
    try:
        claimed = ST.claim_lease(runs, now, lease_sec=C.lease_sec(), min_gap_sec=0, pid=os.getpid())   # 9
    except Exception:                                                              # noqa: BLE001
        claimed = False
    if not claimed:
        _LOCK.release()
        return {"ran": False, "reason": "lease_held"}
    doc = _new_run_doc(session, pv, trigger, now)
    t_claim = clock()                                         # the budget clock starts at the claim, before the fetch
    try:
        cap = C.NO_MAX_PER_RUN if max_calls is None else min(max_calls or C.NO_MAX_PER_RUN, C.NO_MAX_PER_RUN)
        _session_pass(doc, session, now=now, t_claim=t_claim, clock=clock, calls_left=cap, pv=pv,
                      trigger=trigger, cutoff_unknown=cutoff_unknown, fetch=fetch or fetch_window,
                      chat=chat or _default_chat(), names=names, labels=labels, runs=runs, links=links)
    except Exception as exc:                                    # noqa: BLE001
        doc["error"] = _redact(exc)
    finally:
        ended = now + timedelta(seconds=max(0.0, clock() - t_claim))
        _finish_run_doc(doc, ended)
        try:
            runs.insert_one(dict(doc))
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight: run doc write failed: %s", _redact(exc))
        try:
            ST.release_lease(runs, ended)
        finally:
            _LOCK.release()
    out = {k: doc.get(k) for k in ("session", "prompt_version", "trigger", "stopped", "scored", "refused",
                                   "remaining", "already_scored", "fail_kind", "failed_pair",
                                   "backoff_until_epoch", "latencies_ms", "error")}
    out.update(ran=True, counts=doc.get("counts"))
    return out


# ---------------------------------------------------------------------------
# backfill
# ---------------------------------------------------------------------------
def _sessions_between(date_from: date, date_to: date) -> list:
    out, d = [], date_from
    while d <= date_to:
        if C.is_session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def backfill(date_from, date_to, *, now=None, max_calls=None, prompt_version=None, settle=None, **io) -> dict:
    """Closed sessions in [date_from, date_to], ascending, under ONE lease, ONE budget clock and ONE call cap.
    One run doc per session worked on (trigger "backfill"); a session whose backfill run ended `done` is skipped
    with no fetch; `settle(session)` once per session worked on. Never raises."""
    try:
        return _backfill(date_from, date_to, now=now, max_calls=max_calls, prompt_version=prompt_version,
                         settle=settle, **io)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: backfill failed: %s", _redact(exc))
        return {"ran": False, "reason": "error", "error": _redact(exc)}


def _backfill(date_from, date_to, *, now, max_calls, prompt_version, settle, fetch=None, chat=None, names=None,
              labels=None, runs=None, clock=None, links=None) -> dict:
    now = _utcnow() if now is None else now
    clock = time.time if clock is None else clock
    pv = prompt_version or C.NO_PROMPT_VERSION
    if C.kill_switch_on():
        return {"ran": False, "reason": "kill_switch"}
    model = os.getenv("LLM_MODEL")
    work, skipped_guard, skipped_open = [], [], []
    for s in _sessions_between(date_from, date_to):
        if now < C.window_for(s)[1]:
            skipped_open.append(s.isoformat())
            continue
        allowed, _why, _unknown = C.cutoff_guard(model, s, backfill=True)
        if not allowed:
            skipped_guard.append(s.isoformat())
            continue
        work.append(s)
    base = {"skipped_guard": skipped_guard, "skipped_open": skipped_open}
    if not work:
        return {"ran": False, "reason": "cutoff_guard" if skipped_guard else "no_sessions", **base}
    _, timeout = C.call_budget()
    if _slot_busy(now, timeout):
        return {"ran": False, "reason": "slot_window", **base}
    labels = C.coll(C.LABELS) if labels is None else labels
    runs = C.coll(C.RUNS) if runs is None else runs
    if labels is None or runs is None:
        return {"ran": False, "reason": "store_down", **base}
    names = _default_names() if names is None else names
    if not names and C.NO_ATTRIBUTION != "off":
        return {"ran": False, "reason": "names_down", **base}
    if _live_backoff(_newest(runs, {"kind": "run"}, "started_at_epoch"), now) is not None:
        return {"ran": False, "reason": "backoff", **base}
    done_sessions = set()
    try:
        for d in runs.find({"kind": "run", "trigger": "backfill", "prompt_version": pv, "stopped": "done",
                            "session": {"$in": [s.isoformat() for s in work]}}, {"session": 1}):
            done_sessions.add(d.get("session"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: backfill run read failed: %s", _redact(exc))
    skipped_done = [s.isoformat() for s in work if s.isoformat() in done_sessions]
    work = [s for s in work if s.isoformat() not in done_sessions]
    base["skipped_done"] = len(skipped_done)
    if not work:
        return {"ran": True, "sessions": [], "settled": [], **base}
    if not _LOCK.acquire(blocking=False):
        return {"ran": False, "reason": "busy_in_process", **base}
    from catalysts.medical import store as ST
    try:
        claimed = ST.claim_lease(runs, now, lease_sec=C.lease_sec(), min_gap_sec=0, pid=os.getpid())
    except Exception:                                                              # noqa: BLE001
        claimed = False
    if not claimed:
        _LOCK.release()
        return {"ran": False, "reason": "lease_held", **base}
    t_claim = clock()
    calls_left = C.NO_MAX_PER_RUN if max_calls is None else min(max_calls or C.NO_MAX_PER_RUN, C.NO_MAX_PER_RUN)
    chat = chat or _default_chat()
    worked, results = [], []
    try:
        for s in work:
            if calls_left <= 0:
                break
            if clock() - t_claim >= C.NO_RUN_BUDGET_SEC:
                break
            _allowed, _why, unknown = C.cutoff_guard(model, s, backfill=True)
            doc = _new_run_doc(s, pv, "backfill", now + timedelta(seconds=max(0.0, clock() - t_claim)))
            worked.append(s)
            try:
                calls_left -= _session_pass(doc, s, now=now, t_claim=t_claim, clock=clock, calls_left=calls_left,
                                            pv=pv, trigger="backfill", cutoff_unknown=unknown,
                                            fetch=fetch or fetch_window, chat=chat, names=names, labels=labels,
                                            runs=runs, links=links)
            except Exception as exc:                            # noqa: BLE001
                doc["error"] = _redact(exc)
            finally:
                _finish_run_doc(doc, now + timedelta(seconds=max(0.0, clock() - t_claim)))
                try:
                    runs.insert_one(dict(doc))
                except Exception as exc:                        # noqa: BLE001
                    log.warning("news_overnight: run doc write failed: %s", _redact(exc))
            results.append({"session": s.isoformat(), "stopped": doc["stopped"], "scored": doc["scored"],
                            "refused": doc["refused"], "remaining": doc["remaining"], "fail_kind": doc["fail_kind"],
                            "latencies_ms": doc["latencies_ms"]})
            if doc["stopped"] in ("backoff", "budget", "slot_window", "kill_switch", "store_down", "error"):
                break
    finally:
        try:
            ST.release_lease(runs, now + timedelta(seconds=max(0.0, clock() - t_claim)))
        finally:
            _LOCK.release()
    settle_fn = settle or _default_settle()
    settled = []
    for s in worked:
        try:
            r = settle_fn(s)
        except Exception as exc:                                # noqa: BLE001
            r = {"ran": False, "reason": "error", "error": _redact(exc)}
        settled.append({"session": s.isoformat(), "result": r if isinstance(r, dict) else None})
    return {"ran": True, "sessions": results, "settled": settled, **base}


# ---------------------------------------------------------------------------
# serve
# ---------------------------------------------------------------------------
def should_kick(session, now, last_run, *, lock_held) -> bool:
    """PURE. True only when ALL hold: kill switch off · the current session · its window still open · the slot free
    at now and at now + the call timeout · no run for this session, or one that ended NO_REFRESH_SEC ago or more ·
    no live backoff on it · the scoring lock free."""
    if C.kill_switch_on() or lock_held:
        return False
    if session != C.current_session(now):
        return False
    if now >= C.window_for(session)[1]:
        return False
    _, timeout = C.call_budget()
    if _slot_busy(now, timeout):
        return False
    if last_run:
        ended = _finite(last_run.get("ended_at_epoch"))
        if ended is not None and _epoch(now) - ended < C.NO_REFRESH_SEC:
            return False
        if _live_backoff(last_run, now) is not None:
            return False
    return True


def _kick(session: date, do_settle: bool, do_score: bool, settle) -> None:
    try:
        if do_settle:
            try:
                (settle or _default_settle())(session)
            except Exception as exc:                            # noqa: BLE001
                log.warning("news_overnight: kick settle failed: %s", _redact(exc))
        if do_score:
            score(session, trigger="get")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: kick failed: %s", _redact(exc))
    finally:
        _KICK_LOCK.release()


def _find_list(coll, flt: dict) -> tuple:
    try:
        return [d for d in coll.find(flt)], True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: read failed: %s", _redact(exc))
        return [], False


def _row_out(r: dict, reaction: Optional[dict]) -> dict:
    rv = C.reaction_view(reaction)
    sc = _finite(r.get("score"))
    return {"symbol": r.get("symbol"), "name": r.get("name"), "score": None if sc is None else round(sc, 2),
            "n": r.get("n"), "gap_pct": rv.get("gap_pct"), "oc_pct": rv.get("oc_pct"),
            "reaction_state": rv.get("reaction_state"),
            "headlines": [{k: h.get(k) for k in ("published_iso", "publisher", "title", "url", "label", "feed")}
                          for h in (r.get("headlines") or [])]}


def _excluded_line(n: int) -> Optional[str]:
    if not n:
        return None
    return ("%d stored label%s %s no longer counted: opinion pages, law-firm notices, or an outlet that is not "
            "labelled." % (n, "" if n == 1 else "s", "is" if n == 1 else "are"))


def _unlabelled_note() -> str:
    if C.NO_LISTED_DOMAINS:
        return ("Listed without a label: opinion pages (%s) and StockTwits links to %s."
                % (", ".join(C.NO_OPINION_DOMAINS), ", ".join(C.NO_LISTED_DOMAINS)))
    return "Listed without a label: opinion pages (%s)." % ", ".join(C.NO_OPINION_DOMAINS)


_EXCLUDED_WHY = {"opinion": "opinion", "not_outlet": "listed"}      # read_excluded reason → the plain list's why


def _unlabelled(run_docs, label_docs, pv: str) -> list:
    """The plain rows (no label anywhere): the session's state doc rows (kind `plain`, this prompt version) UNION the
    stored labels that no longer count as an opinion page or a listed outlet; one row per (symbol, canonical URL) —
    two rows with no URL are the same only with the same title; ordered (published_epoch, symbol)."""
    cands = []
    for d in run_docs or ():
        if isinstance(d, dict) and d.get("kind") == "plain" and d.get("prompt_version") == pv:
            for r in d.get("rows") or ():
                if isinstance(r, dict) and r.get("why") in C.PLAIN_WHY:
                    cands.append((r.get("symbol"), r, r.get("why")))
    for d in label_docs or ():
        why = _EXCLUDED_WHY.get(C.read_excluded(d)) if isinstance(d, dict) else None
        if why:
            cands.append((d.get("ticker"), d, why))
    seen, out = set(), []
    for sym, r, why in cands:
        curl = C.canonical_url(r.get("url"))
        key = (sym, curl if curl is not None else ("title", r.get("title")))
        if key in seen:
            continue
        seen.add(key)
        ep = _finite(r.get("published_epoch"))
        out.append((ep or 0.0, str(sym or ""), {
            "symbol": sym, "published_iso": C.iso_z(ep) if ep is not None else r.get("published_iso"),
            "publisher": r.get("publisher"), "title": r.get("title"), "url": C.safe_url(r.get("url")),
            "why": why, "why_label": C.PLAIN_WHY[why], "feed": C.feed_of(r)}))
    out.sort(key=lambda x: (x[0], x[1]))
    return [row for _ep, _sym, row in out]


def _down_payload(session: date, now: datetime, pv: str, model: Optional[str]) -> dict:
    start, end = C.window_for(session)
    return {"ok": False, "reason": STATE_STORE_DOWN, "session": session.isoformat(),
            "is_current": session == C.current_session(now), "prev_session": None, "next_session": None,
            "window_start_iso": C.iso_z(_epoch(start)), "window_end_iso": C.iso_z(_epoch(end)),
            "window_label": C.window_label(session), "window_open": start <= now < end,
            "generated_at_iso": C.iso_z(_epoch(now)), "as_of_scored_iso": None, "bullish": [], "bearish": [],
            "no_read_count": 0, "refused_count": 0, "scored": 0, "unscored": None, "filter_counts": None,
            "refreshing": _KICK_LOCK.locked() or _LOCK.locked(), "state_line": STATE_STORE_DOWN, "last_run": None,
            "provider": C.PROVIDER, "model": model, "prompt_version": pv,
            "cutoff_unknown": bool(C.cutoff_guard(model, session)[2]), "kill_switch": C.kill_switch_on(),
            "verdict": None, "badge": "UNMEASURED", "measured": False, "note": NOTE, "info": C.info_block(model),
            "link_counts": None, "excluded_count": 0, "excluded_line": None, "unlabelled": [],
            "unlabelled_count": 0, "unlabelled_note": None, "feed_labels": dict(C.NO_FEED_LABEL)}


def served(session=None, *, now=None, start=True, prompt_version=None, labels=None, runs=None, verdicts=None,
           reactions=None, settle=None) -> dict:
    """The GET's payload. Reads labels, runs, reactions and verdicts — nothing else; at most ONE background kick
    (settle when due, then score when due). Never raises."""
    now = _utcnow() if now is None else now
    pv = prompt_version or C.NO_PROMPT_VERSION
    model = os.getenv("LLM_MODEL") or None
    try:
        sess = C.parse_session(session, now)
    except Exception:                                           # noqa: BLE001
        sess = C.current_session(now)
    try:
        return _served(sess, now=now, start=start, pv=pv, model=model, labels=labels, runs=runs,
                       verdicts=verdicts, reactions=reactions, settle=settle)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight: served failed: %s", _redact(exc))
        return _down_payload(sess, now, pv, model)


def _served(session: date, *, now, start, pv, model, labels, runs, verdicts, reactions, settle) -> dict:
    labels = C.coll(C.LABELS) if labels is None else labels
    runs = C.coll(C.RUNS) if runs is None else runs
    reactions = C.coll(C.REACTIONS) if reactions is None else reactions
    verdicts = C.coll(C.VERDICTS) if verdicts is None else verdicts
    if labels is None or runs is None:
        return _down_payload(session, now, pv, model)
    s_iso = session.isoformat()
    w_start, w_end = C.window_for(session)
    label_docs, ok = _find_list(labels, {"session": s_iso, "prompt_version": pv})
    if not ok:
        return _down_payload(session, now, pv, model)
    run_docs, _ = _find_list(runs, {"session": s_iso})
    key = lambda d: _finite(d.get("started_at_epoch")) or 0.0                        # noqa: E731
    pv_runs = sorted((d for d in run_docs if d.get("kind") == "run" and d.get("prompt_version") == pv),
                     key=key, reverse=True)
    settles = sorted((d for d in run_docs if d.get("kind") == "settle"), key=key, reverse=True)
    last_run = pv_runs[0] if pv_runs else None
    last_settle = settles[0] if settles else None
    newest_any = _newest(runs, {"kind": "run"}, "started_at_epoch")
    reaction_docs = []
    if reactions is not None:
        reaction_docs, _ = _find_list(reactions, {"session": s_iso})
    by_symbol = {}
    for d in reaction_docs:
        if isinstance(d, dict) and d.get("symbol") and d.get("symbol") not in by_symbol:
            by_symbol[d["symbol"]] = d
    vdoc = None if verdicts is None else _newest(verdicts, {"prompt_version": C.NO_PROMPT_VERSION},
                                                 "written_at_iso")
    try:
        verdict = C.verdict_view(vdoc) if vdoc else None
    except Exception:                                           # noqa: BLE001
        verdict = None

    agg = C.aggregate(label_docs)
    symbols = {d.get("ticker") for d in label_docs if d.get("ticker")}
    missing = len(symbols - set(by_symbol))
    backoff_end = _live_backoff(newest_any, now)

    if start and _KICK_LOCK.acquire(blocking=False):
        started = False
        try:
            do_settle = C.should_settle(session, now, last_settle, missing, lock_held=False)
            do_score = (pv == C.NO_PROMPT_VERSION and backoff_end is None
                        and should_kick(session, now, last_run, lock_held=_LOCK.locked()))
            if do_settle or do_score:
                threading.Thread(target=_kick, args=(session, bool(do_settle), bool(do_score), settle),
                                 daemon=True, name="news-overnight-kick").start()
                started = True
        finally:
            if not started:
                _KICK_LOCK.release()

    refreshing = _KICK_LOCK.locked() or _LOCK.locked()
    kill = C.kill_switch_on()
    window_open = w_start <= now < w_end
    if kill:
        state_line = "scoring is switched off"
    elif refreshing:
        state_line = "scoring new headlines now"
    elif backoff_end is not None:
        state_line = "local model busy — scoring paused until %s ET" % (
            datetime.fromtimestamp(backoff_end, tz=timezone.utc).astimezone(C.ET).strftime("%H:%M"))
    elif not agg.get("scored"):
        state_line = ("no headlines scored yet for this session" if window_open
                      else "no scored headlines for this session")
    else:
        state_line = None

    guard = C.NO_MODEL_CUTOFF_GUARD.get(model) if model else None
    prev_s = C.prev_session(session)
    next_s = C.next_session(session)
    cur = C.current_session(now)
    counted = [d for d in label_docs if isinstance(d, dict) and C.read_excluded(d) is None]
    scored_at = [e for e in (_finite(d.get("scored_at_epoch")) for d in counted) if e is not None]
    fc = (last_run or {}).get("counts")
    filter_counts = ({k: int(fc.get(k) or 0) for k in FILTER_KEYS} if isinstance(fc, dict) else None)
    link_counts = ({k: int(fc.get(k) or 0) for k in C.LINK_COUNT_KEYS}
                   if isinstance(fc, dict) and any(k in fc for k in C.LINK_COUNT_KEYS) else None)
    excluded = int(agg.get("excluded") or 0)
    unlabelled = _unlabelled(run_docs, label_docs, pv)
    return {
        "ok": True, "reason": None, "session": s_iso, "is_current": session == cur,
        "prev_session": prev_s.isoformat() if (guard is None or prev_s.isoformat() >= guard) else None,
        "next_session": next_s.isoformat() if next_s <= cur else None,
        "window_start_iso": C.iso_z(_epoch(w_start)), "window_end_iso": C.iso_z(_epoch(w_end)),
        "window_label": C.window_label(session), "window_open": window_open,
        "generated_at_iso": C.iso_z(_epoch(now)),
        "as_of_scored_iso": C.iso_z(max(scored_at)) if scored_at else None,
        "bullish": [_row_out(r, by_symbol.get(r.get("symbol"))) for r in agg.get("bullish") or []],
        "bearish": [_row_out(r, by_symbol.get(r.get("symbol"))) for r in agg.get("bearish") or []],
        "no_read_count": agg.get("no_read_count") or 0, "refused_count": agg.get("refused_count") or 0,
        "scored": agg.get("scored") or 0,
        "unscored": (last_run or {}).get("remaining") if last_run else None,
        "filter_counts": filter_counts, "refreshing": refreshing, "state_line": state_line,
        "last_run": ({"stopped": last_run.get("stopped"), "ended_at_iso": last_run.get("ended_at"),
                      "fail_kind": last_run.get("fail_kind")} if last_run else None),
        "provider": C.PROVIDER, "model": model, "prompt_version": pv,
        "cutoff_unknown": bool(C.cutoff_guard(model, session)[2]), "kill_switch": kill,
        "verdict": verdict, "badge": (verdict or {}).get("badge") or "UNMEASURED",
        "measured": bool(verdict) and verdict.get("verdict") != "too_small",
        "note": NOTE, "info": C.info_block(model),
        "link_counts": link_counts, "excluded_count": excluded, "excluded_line": _excluded_line(excluded),
        "unlabelled": unlabelled, "unlabelled_count": len(unlabelled), "unlabelled_note": _unlabelled_note(),
        "feed_labels": dict(C.NO_FEED_LABEL),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
_SCORE_IO = ("fetch", "chat", "names", "labels", "runs", "clock", "links")


class _BadArgs(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):                                  # never sys.exit / stderr: one JSON line, exit 2
        raise _BadArgs(message)


def _day(raw: str) -> date:
    if not isinstance(raw, str) or not _DATE_RE.fullmatch(raw):
        raise _BadArgs("bad date %r" % (raw,))
    try:
        return date(int(raw[:4]), int(raw[5:7]), int(raw[8:10]))
    except ValueError:
        raise _BadArgs("bad date %r" % (raw,))


def _positive(raw: str) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("not an integer")
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def _parser() -> _Parser:
    p = _Parser(prog="python -m chart_maps.news_overnight", add_help=False)
    sub = p.add_subparsers(dest="cmd")
    sc = sub.add_parser("score", add_help=False)
    sc.add_argument("--session")
    sc.add_argument("--max", type=_positive)
    sc.add_argument("--check", action="store_true")
    sc.add_argument("--no-links", dest="no_links", action="store_true")      # the StockTwits part alone off
    bf = sub.add_parser("backfill", add_help=False)
    bf.add_argument("--from", dest="date_from", required=True)
    bf.add_argument("--to", dest="date_to", required=True)
    bf.add_argument("--max", type=_positive)
    bf.add_argument("--check", action="store_true")
    sh = sub.add_parser("show", add_help=False)
    sh.add_argument("--session")
    sh.add_argument("--check", action="store_true")
    for sp in (sc, bf, sh):
        sp.error = p.error                                     # subparsers fail the same way
    return p


def _emit(stdout, obj: dict) -> None:
    from rotation.api import _scrub
    stdout.write(json.dumps(_scrub(obj), default=str, ensure_ascii=False, allow_nan=False) + "\n")
    stdout.flush()


def _since(clock: Callable, t_start: float) -> float:
    """Seconds since `t_start` on `clock` (never negative) — the shift that puts the settle and the harvest on the
    clock `score` uses.  [C5]"""
    return max(0.0, float(clock()) - t_start)


def main(argv=None, stdout=None, *, now=None, settle=None, harvest=None, **io) -> int:
    """score [--session D] [--max N] [--check] [--no-links] · backfill --from D --to D [--max N] [--check] · show
    [--session D] [--check]. ONE JSON line for every outcome; exit 0 ok / 2 bad args / 3 store down. `score` runs:
    settle the prior session → harvest the StockTwits links (not with --check / --no-links) → score; the harvest and
    `score` each get `now` + the seconds already spent (the JSON line's `pre_score_sec`). The harvest is reached from
    here ONLY. `now`, `settle`, `harvest` and the io keywords exist for tests."""
    tick = io.get("clock")
    if tick is None:
        tick = time.time if now is None else (lambda: 0.0)       # an injected `now` with no clock: no shift
    t_start = float(tick())
    stdout = sys.stdout if stdout is None else stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        a = _parser().parse_args(argv)
        if not a.cmd:
            raise _BadArgs("a command is required: score | backfill | show")
        now = _utcnow() if now is None else now
        pv = C.NO_CHECK_VERSION if a.check else None
        if a.cmd in ("score", "show") and a.session is not None:
            sess = _day(a.session)
            if not C.is_session(sess):
                raise _BadArgs("not a market day: %s" % a.session)
        else:
            sess = None
        if a.cmd == "backfill":
            d0, d1 = _day(a.date_from), _day(a.date_to)
            if d1 < d0:
                raise _BadArgs("--to is before --from")
    except _BadArgs as exc:
        _emit(stdout, {"ok": False, "reason": "bad_args", "error": str(exc)[:160]})
        return EXIT_ARGS

    if a.cmd == "show":
        body = served(session=sess.isoformat() if sess else None, now=now, start=False, prompt_version=pv,
                      **{k: v for k, v in io.items() if k in ("labels", "runs", "verdicts", "reactions")})
        _emit(stdout, body)
        return EXIT_OK if body.get("ok") else EXIT_STORE

    if a.cmd == "backfill":
        res = backfill(d0, d1, now=now, max_calls=a.max, prompt_version=pv, settle=settle,
                       **{k: v for k, v in io.items() if k in _SCORE_IO})
        _emit(stdout, {"command": "backfill", **res})
        return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK

    settled = None
    if not a.check:
        try:
            settled = (settle or _default_settle())(C.prev_session(C.current_session(now)))
        except Exception as exc:                                # noqa: BLE001
            settled = {"ran": False, "reason": "error", "error": _redact(exc)}
    harvested = None
    if not a.check and not a.no_links:
        try:
            harvested = (harvest or _default_harvest())(sess, now=now + timedelta(seconds=_since(tick, t_start)))
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight: harvest failed: %s", _redact(exc))
            harvested = {"ran": False, "reason": "error"}
    shift = _since(tick, t_start)
    res = score(sess, now=now + timedelta(seconds=shift), trigger="check" if a.check else "cli", max_calls=a.max,
                prompt_version=pv, **{k: v for k, v in io.items() if k in _SCORE_IO})
    _emit(stdout, {"command": "score", "settle": settled if isinstance(settled, dict) else None,
                   "harvest": harvested if isinstance(harvested, dict) else None,
                   "pre_score_sec": round(shift, 1), **res})
    return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK


if __name__ == "__main__":                                     # pragma: no cover
    sys.exit(main())
