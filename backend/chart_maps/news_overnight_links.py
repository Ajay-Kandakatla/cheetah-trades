"""🌙 Overnight news — the StockTwits-linked source (spec news_cron/spec.md §3.5, WP links).

Ajay 2026-12-20, verbatim: "Look for Stockwitz too they actually have good new from various sources". The proposal
he said yes to: "for each stock, take its StockTwits posts that link to a real news site (Politico, Reuters,
Bloomberg, CNBC, Yahoo Finance, the SEC, press-release wires). Label only the linked article's headline, with the
same model and prompt, and ignore the poster's own words and their bull/bear tag. These get their own source tag,
so their win rate is tracked separately from the current feed."

What this module does, and only this:
  harvest()   read the `?filter=links` stream of each name in scope (the feed's names first, then the scan
              candidates), keep a link only when its host is on `C.NO_HARVEST_DOMAINS`, store ONE doc per
              (symbol, canonical URL) with the URL, the article title and the earliest post time. At most
              `C.NO_ST_PER_RUN` requests a run, `C.NO_ST_PAUSE_SEC` between reads, and ANY failed page ends the
              run — no retry inside a run. Called from the CLI (cron) only, never from a page request.
  articles()  the window's stored link docs as article dicts for `C.eligible` (`feed = C.NO_FEED_ST`). Mongo read
              only.

From a post this module reads ONLY its time (`_epoch`) and its `links`; from a link ONLY `url` and `title`. Nothing
about the poster is read or stored: no message id, no post text, no tag, no account name, no post count.

Engines reused, never retyped: `chart_maps.news_overnight_core` (`C`: the outlet lists, URL helpers, the session
clock, the kill switch, the store getter, the read-budget constants), `stocktwits_client.fetch_stream` (the only
code that passes the TLS-fingerprint wall), `chart_maps.news_overnight.fetch_window` (the ONE Massive market-wide
reader), `sepa.scanner.load_latest` (the latest scan's candidates — never a scan). The ledger table of
`after_read` mirrors `filing_tracker.feed._refresh`. UNMEASURED; display only — gates nothing, pushes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import re
import sys
import time
from datetime import date, datetime, timezone
from typing import Callable, Optional

from . import news_overnight_core as C

log = logging.getLogger("chart_maps.news_overnight_links")

EXIT_OK, EXIT_ARGS, EXIT_STORE = 0, 2, 3
SCOPE_MODES = ("all", "feed", "candidates")
PHASE_ONE_FOR_ONE, PHASE_FEED_FIRST = "one_for_one", "feed_first"
LINK_ROW_COUNT_KEYS = ("messages", "undated", "links", "no_url", "not_outlet", "kept")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _finite(x) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return math.isfinite(float(x))


def _sym(raw) -> str:
    return str(raw or "").upper().strip()


def _link_id(symbol: str, key: str) -> str:
    return "l|%s|%s" % (symbol, key)


def _fetch_id(session: date, symbol: str) -> str:
    return "f|%s|%s" % (session.isoformat(), symbol)


def _window_epochs(session: date) -> tuple:
    start, end = C.window_for(session)
    return start.timestamp(), end.timestamp()


# ---------------------------------------------------------------------------
# PURE: one stream read → link rows
# ---------------------------------------------------------------------------
def link_rows(messages, symbol) -> tuple:
    """Posts of one stream → one row per (symbol, canonical URL) on a harvest outlet.

    Reads from each post ONLY `_epoch` and `links`, and from each link ONLY `url` and `title`. A link's own
    `created_at` is the post's time (spec M19) and is never read. Row: `{"symbol", "url_key", "url" (canonical),
    "outlet", "title" (the first non-blank title, earliest post first), "first_post_epoch", "last_post_epoch"}`.
    Counts: messages · undated · links · no_url · not_outlet · kept (= rows)."""
    sym = _sym(symbol)
    counts = {k: 0 for k in LINK_ROW_COUNT_KEYS}
    seen: dict = {}
    for m in messages or ():
        counts["messages"] += 1
        if not isinstance(m, dict):
            counts["undated"] += 1
            continue
        ep = m.get("_epoch")
        if not _finite(ep):
            counts["undated"] += 1
            continue
        ep = float(ep)
        lks = m.get("links")
        if not isinstance(lks, list):
            continue
        for lk in lks:
            if not isinstance(lk, dict):
                continue
            counts["links"] += 1
            url = C.safe_url(lk.get("url"))
            if url is None:
                counts["no_url"] += 1
                continue
            outlet = C.outlet_of(url)
            if outlet is None:
                counts["not_outlet"] += 1
                continue
            key = C.url_key(url)
            if not key:
                counts["no_url"] += 1
                continue
            title = C.sanitize_text(lk.get("title"))
            seen.setdefault(key, {"url": C.canonical_url(url), "outlet": outlet, "posts": []})["posts"].append(
                (ep, title))
    rows = []
    for key, v in seen.items():
        posts = sorted(v["posts"], key=lambda p: p[0])
        title = next((t for _e, t in posts if t), "")
        rows.append({"symbol": sym, "url_key": key, "url": v["url"], "outlet": v["outlet"], "title": title,
                     "first_post_epoch": posts[0][0], "last_post_epoch": posts[-1][0]})
    rows.sort(key=lambda r: (r["first_post_epoch"], r["url_key"]))
    counts["kept"] = len(rows)
    return rows, counts


# ---------------------------------------------------------------------------
# scope: the feed's names (rank 0) and the latest scan's candidates (rank 1)
# ---------------------------------------------------------------------------
def _default_fetch():
    from .news_overnight import fetch_window
    return fetch_window


def _scan_candidates() -> list:
    """`is_candidate` symbols of `sepa.scanner.load_latest()` — the `long_term_list.sources.read_scan` reader
    pattern. Reads the stored scan file; never runs a scan."""
    from sepa import scanner as SC
    doc = SC.load_latest()
    if not isinstance(doc, dict):
        return []
    out = []
    for r in doc.get("candidates") or ():
        if isinstance(r, dict) and r.get("is_candidate") and _sym(r.get("symbol")):
            out.append(_sym(r.get("symbol")))
    return out


def _feed_names(session: date, now: datetime, fetch) -> list:
    start, end = C.window_for(session)
    try:
        res = fetch(start, min(now, end))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_links: feed read failed: %s", type(exc).__name__)
        return []
    arts = res[0] if isinstance(res, tuple) else res
    out = []
    for a in arts or ():
        if not isinstance(a, dict):
            continue
        tickers = []
        for t in a.get("tickers_tagged") or ():
            t = _sym(t)
            if t and t not in tickers:
                tickers.append(t)
        if len(tickers) == 1:
            out.append(tickers[0])
    return out


def scope(session, *, now, fetch=None, candidates=None, include_candidates=C.NO_ST_SCOPE_CANDIDATES) -> list:
    """[(SYMBOL, rank)]: rank 0 = every ticker of the window's Massive rows that tag exactly one ticker (any
    publisher — NVDA's own rows are all opinion pages and it still gets its linked news), from ONE
    `fetch(start, min(now, end))` call; rank 1 = the `is_candidate` symbols of the latest scan, only when
    `include_candidates`. Upper-cased, de-duplicated; a name in both lists keeps rank 0. `candidates`: a callable
    returning symbols, or a list of symbols (tests); default the latest scan file."""
    out: list = []
    seen: set = set()
    for s in _feed_names(session, now, fetch or _default_fetch()):
        if s not in seen:
            seen.add(s)
            out.append((s, 0))
    if include_candidates:
        try:
            src = candidates if candidates is not None else _scan_candidates
            syms = src() if callable(src) else src
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight_links: candidates read failed: %s", type(exc).__name__)
            syms = []
        for s in syms or ():
            s = _sym(s)
            if s and s not in seen:
                seen.add(s)
                out.append((s, 1))
    return out


# ---------------------------------------------------------------------------
# PURE: the read order  [fixed: C1]
# ---------------------------------------------------------------------------
def turn_key(session: date, symbol: str) -> str:
    """Tie-break among names read equally long ago: changes with the session, so a short night does not leave
    the same alphabetical tail unread every night."""
    return hashlib.sha1(("%s|%s" % (session.isoformat(), symbol)).encode("utf-8")).hexdigest()


def read_order(scope_rows, ledger_by_symbol, session, *, now) -> list:
    """Two queues, never one. a = rank-0 names, b = rank-1 names, each sorted by (ledger `fetched_at_epoch` or 0,
    `turn_key`) — never-read first, then the longest ago. Before `C.premarket_start(session)` (04:00 ET of the
    session day) → one-for-one a[0], b[0], a[1], b[1], …, the rest of the longer queue after; from then on → a + b
    (every request to the feed's names first). A symbol appears once."""
    ledger = ledger_by_symbol or {}
    a, b, seen = [], [], set()
    for row in scope_rows or ():
        try:
            sym, rank = _sym(row[0]), row[1]
        except (TypeError, IndexError):
            continue
        if not sym or sym in seen:
            continue
        seen.add(sym)
        (a if rank == 0 else b).append(sym)

    def _key(sym):
        doc = ledger.get(sym) or {}
        at = doc.get("fetched_at_epoch") if isinstance(doc, dict) else None
        return (float(at) if _finite(at) else 0.0, turn_key(session, sym))

    a.sort(key=_key)
    b.sort(key=_key)
    if now >= C.premarket_start(session):
        return a + b
    out = []
    for i in range(max(len(a), len(b))):
        if i < len(a):
            out.append(a[i])
        if i < len(b):
            out.append(b[i])
    return out


def phase_of(session, now) -> str:
    return PHASE_FEED_FIRST if now >= C.premarket_start(session) else PHASE_ONE_FOR_ONE


# ---------------------------------------------------------------------------
# PURE: where a read stops, and the ledger after it  [fixed: C3, C9]
# ---------------------------------------------------------------------------
def first_stop(session, prev_ledger_doc) -> float:
    """Where a symbol's FIRST read of a session stops walking back: the prior session's ledger doc's
    `newest_epoch` when finite, else the prior session's 09:30 ET open (`C.window_for(C.prev_session(session))[1]`).
    Never later than this window's start — so a post made during the prior regular session is stored with its
    own time and an article first posted then is out of this window."""
    w_start = C.window_for(session)[0].timestamp()
    doc = prev_ledger_doc if isinstance(prev_ledger_doc, dict) else {}
    ne = doc.get("newest_epoch")
    if _finite(ne):
        stop = float(ne)
    else:
        stop = C.window_for(C.prev_session(session))[1].timestamp()
    return min(stop, w_start)


def _dated(res) -> list:
    return [float(m.get("_epoch")) for m in (res.get("messages") or ()) if isinstance(m, dict)
            and _finite(m.get("_epoch"))]


def after_read(ledger_doc, res, *, stop, now_epoch) -> tuple:
    """(new ledger doc, hole?) — the Filings reader's table (`filing_tracker.feed._refresh`), on the walk's `end`.

    | read result                                        | ledger after                                   | hole |
    | ok False (the first page failed)                   | stop_epoch = stop used; the rest as it was     | no   |
    | end stop / exhausted                               | moved                                          | no   |
    | end max_pages, pages == C.NO_ST_MAX_PAGES          | moved; holes += 1; hole_until = oldest dated   | yes  |
    | end max_pages, fewer pages (the run's budget cut)  | newest updated; stop kept                      | no   |
    | end page_failed, strikes + 1 < C.NO_ST_GAP_STRIKES | newest updated; stop kept; strikes += 1        | no   |
    | end page_failed otherwise                          | moved; holes += 1; hole_until = oldest dated   | yes  |

    "Moved" = stop_epoch = newest_epoch = the newest dated post of this read (the stop used when it has none),
    strikes = 0. Every row writes fetched_at_epoch, ok, reason_code, end, pages, messages, kept, and adds this
    read to the running `reads` / `requests` totals (a failed page is one request)."""
    old = dict(ledger_doc) if isinstance(ledger_doc, dict) else {}
    res = res if isinstance(res, dict) else {}
    ok = bool(res.get("ok"))
    end = res.get("end") if ok else None
    pages = int(res.get("pages") or 0)
    dated = _dated(res) if ok else []
    newest_read = max(dated) if dated else None
    oldest_read = min(dated) if dated else None
    strikes = int(old.get("strikes") or 0)
    holes = int(old.get("holes") or 0)
    old_newest = old.get("newest_epoch") if _finite(old.get("newest_epoch")) else None
    failed = (not ok) or end == "page_failed"
    doc = dict(old)
    doc.update({
        "fetched_at_epoch": float(now_epoch), "ok": ok,
        "reason_code": (res.get("end_reason_code") if end == "page_failed" else res.get("reason_code")),
        "end": end, "pages": pages,
        "messages": len(res.get("messages") or ()) if ok else 0,
        "kept": int(res.get("kept") or 0) if ok else 0,
        "reads": int(old.get("reads") or 0) + 1,
        "requests": int(old.get("requests") or 0) + pages + (1 if failed else 0),
    })
    doc.setdefault("hole_until_epoch", None)

    def _moved():
        nw = newest_read if newest_read is not None else float(stop)
        doc.update(stop_epoch=nw, newest_epoch=nw, strikes=0, holes=holes)

    def _kept(new_strikes):
        nw = old_newest
        if newest_read is not None:
            nw = newest_read if nw is None else max(nw, newest_read)
        doc.update(stop_epoch=float(stop), newest_epoch=nw, strikes=new_strikes, holes=holes)

    hole = False
    if not ok:
        doc.update(stop_epoch=float(stop), newest_epoch=old_newest, strikes=strikes, holes=holes)
    elif end in ("stop", "exhausted"):
        _moved()
    elif end == "max_pages":
        if pages >= C.NO_ST_MAX_PAGES:
            _moved()
            doc["holes"] = holes + 1
            doc["hole_until_epoch"] = oldest_read
            hole = True
        else:
            _kept(strikes)
    elif end == "page_failed":
        if strikes + 1 < C.NO_ST_GAP_STRIKES:
            _kept(strikes + 1)
        else:
            _moved()
            doc["holes"] = holes + 1
            doc["hole_until_epoch"] = oldest_read
            hole = True
    else:
        _kept(strikes)                                          # an `end` this table does not know: lose nothing
    return doc, hole


# ---------------------------------------------------------------------------
# store
# ---------------------------------------------------------------------------
def _store(coll):
    return coll if coll is not None else C.coll(C.LINKS)


def ensure_indexes(coll) -> None:
    try:
        coll.create_index([("kind", 1), ("first_post_epoch", 1)])
        coll.create_index([("kind", 1), ("session", 1)])
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_links: index build failed: %s", type(exc).__name__)


def _upsert_link(coll, row: dict, now_epoch: float) -> None:
    _id = _link_id(row["symbol"], row["url_key"])
    coll.update_one({"_id": _id}, {
        "$min": {"first_post_epoch": row["first_post_epoch"]},
        "$max": {"last_post_epoch": row["last_post_epoch"], "seen_at_epoch": float(now_epoch)},
        "$setOnInsert": {"kind": "link", "symbol": row["symbol"], "url_key": row["url_key"], "url": row["url"],
                         "outlet": row["outlet"], "title": row["title"]},
    }, upsert=True)
    if row["title"]:
        coll.update_one({"_id": _id, "title": ""}, {"$set": {"title": row["title"]}})


def _ledger_docs(coll, session: date) -> dict:
    out = {}
    if coll is None:
        return out
    for d in coll.find({"kind": "fetch", "session": session.isoformat()}) or ():
        if isinstance(d, dict) and d.get("symbol"):
            out[_sym(d["symbol"])] = d
    return out


def _write_ledger(coll, session: date, symbol: str, doc: dict) -> None:
    _id = _fetch_id(session, symbol)
    fields = {k: v for k, v in doc.items() if k != "_id"}
    fields.update(kind="fetch", session=session.isoformat(), symbol=symbol)
    coll.replace_one({"_id": _id}, fields, upsert=True)


# ---------------------------------------------------------------------------
# harvest — the CLI's (cron's) only entry; never from a page request
# ---------------------------------------------------------------------------
def _default_stream():
    import stocktwits_client
    return stocktwits_client.fetch_stream


def _not_ran(reason: str) -> dict:
    return {"ran": False, "reason": reason}


def harvest(session=None, *, now=None, cap=None, scope_mode="all", check=False, fetch=None, stream=None,
            candidates=None, coll=None, sleep=None) -> dict:
    """One harvest run. At most `C.NO_ST_PER_RUN` REQUESTS (pages); a larger `cap` is clamped. `C.NO_ST_PAUSE_SEC`
    between two reads. ANY failed page — the first or a later one, whatever its code — ends the run at once with
    `stopped` = that code; no retry inside a run. `check=True` reads and writes nothing. Never raises."""
    try:
        return _harvest(session, now=now, cap=cap, scope_mode=scope_mode, check=check, fetch=fetch,
                        stream=stream, candidates=candidates, coll=coll, sleep=sleep)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_links: harvest failed: %s", type(exc).__name__)
        return {"ran": False, "reason": "error", "error": type(exc).__name__}


def _harvest(session, *, now, cap, scope_mode, check, fetch, stream, candidates, coll, sleep) -> dict:
    now = _utcnow() if now is None else now
    session = C.current_session(now) if session is None else session
    if scope_mode not in SCOPE_MODES:
        return _not_ran("bad_scope")
    if now >= C.window_for(session)[1]:
        return _not_ran("window_closed")
    if C.kill_switch_on():
        return _not_ran("kill_switch")
    store = _store(coll)
    if store is None and not check:
        return _not_ran("store_down")
    stream = stream or _default_stream()
    sleep = time.sleep if sleep is None else sleep

    if scope_mode == "candidates":
        rows = [(s, 1) for s, _r in scope(session, now=now, fetch=lambda _s, _e: ([], {}), candidates=candidates,
                                          include_candidates=True)]
    else:
        rows = scope(session, now=now, fetch=fetch, candidates=candidates,
                     include_candidates=(scope_mode == "all" and C.NO_ST_SCOPE_CANDIDATES))
    ledger = _ledger_docs(store, session)
    prev = _ledger_docs(store, C.prev_session(session))
    order = read_order(rows, ledger, session, now=now)
    budget = min(cap or C.NO_ST_PER_RUN, C.NO_ST_PER_RUN)
    if store is not None and not check:
        ensure_indexes(store)

    requests = read = links = kept = truncated = write_errors = 0
    stopped = "done"
    for sym in order:
        if requests >= budget:
            stopped = "cap"
            break
        if read:
            sleep(C.NO_ST_PAUSE_SEC)
        led = ledger.get(sym)
        stop = led.get("stop_epoch") if isinstance(led, dict) else None
        stop = float(stop) if _finite(stop) else first_stop(session, prev.get(sym))
        pages_allowed = min(C.NO_ST_MAX_PAGES, budget - requests)
        try:
            res = stream(sym, max_pages=pages_allowed, stop_before_epoch=stop, links_only=True)
        except Exception as exc:                                # noqa: BLE001
            log.warning("news_overnight_links: stream raised for %s: %s", sym, type(exc).__name__)
            res = {"ok": False, "reason_code": "unreachable", "messages": [], "pages": 0}
        res = res if isinstance(res, dict) else {"ok": False, "reason_code": "http_other", "messages": [],
                                                 "pages": 0}
        read += 1
        ok = bool(res.get("ok"))
        page_failed = ok and res.get("end") == "page_failed"
        requests += int(res.get("pages") or 0) + (0 if ok and not page_failed else 1)
        found = []
        if ok:
            found, lc = link_rows(res.get("messages") or [], sym)
            links += lc["links"]
            kept += len(found)
        at = now.timestamp()
        new_doc, hole = after_read(led, dict(res, kept=len(found)), stop=stop, now_epoch=at)
        truncated += 1 if hole else 0
        if not check and store is not None:
            try:
                for row in found:
                    _upsert_link(store, row, at)
                _write_ledger(store, session, sym, new_doc)
            except Exception as exc:                            # noqa: BLE001
                write_errors += 1
                log.warning("news_overnight_links: write failed for %s: %s", sym, type(exc).__name__)
        if not ok:
            stopped = str(res.get("reason_code") or "unreachable")
            break
        if page_failed:
            stopped = str(res.get("end_reason_code") or "http_other")
            break
    return {"ran": True, "session": session.isoformat(), "phase": phase_of(session, now),
            "scope": {"feed": sum(1 for _s, r in rows if r == 0), "candidates": sum(1 for _s, r in rows if r == 1),
                      "total": len(rows)},
            "read": read, "requests": requests, "links": links, "kept": kept, "truncated": truncated,
            "left_unread": len(order) - read, "stopped": stopped, "write_errors": write_errors}


# ---------------------------------------------------------------------------
# articles — what the counted chain reads (Mongo read only)
# ---------------------------------------------------------------------------
def articles(session, *, coll=None) -> list:
    """The window's stored link docs whose EARLIEST post is inside the window, as article dicts:
    `{"key": "st:" + url_key, "title", "url", "source": outlet, "published": first_post_epoch,
    "tickers_tagged": [symbol], "context": "", "feed": C.NO_FEED_ST}`. Store down or any error → []."""
    try:
        store = _store(coll)
        if store is None:
            return []
        t0, t1 = _window_epochs(session)
        out = []
        for d in store.find({"kind": "link", "first_post_epoch": {"$gte": t0, "$lt": t1}}) or ():
            if not isinstance(d, dict) or not d.get("url_key") or not _finite(d.get("first_post_epoch")):
                continue
            fp = float(d["first_post_epoch"])
            if not (t0 <= fp < t1):
                continue
            out.append({"key": "st:" + str(d["url_key"]), "title": d.get("title") or "", "url": d.get("url"),
                        "source": d.get("outlet"), "published": fp, "tickers_tagged": [_sym(d.get("symbol"))],
                        "context": "", "feed": C.NO_FEED_ST})
        out.sort(key=lambda a: (a["published"], a["key"], a["tickers_tagged"][0]))
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_links: articles read failed: %s", type(exc).__name__)
        return []


# ---------------------------------------------------------------------------
# show — the window's link rows + ledger totals (reads only)
# ---------------------------------------------------------------------------
def show(session, *, coll=None) -> dict:
    store = _store(coll)
    if store is None:
        return {"ok": False, "reason": "store_down"}
    rows = [{"symbol": a["tickers_tagged"][0], "outlet": a["source"], "title": a["title"], "url": a["url"],
             "first_post": C.iso_z(a["published"])} for a in articles(session, coll=store)]
    led = _ledger_docs(store, session)
    holes = sorted(s for s, d in led.items() if int(d.get("holes") or 0) > 0)
    failed = sorted(s for s, d in led.items() if d.get("ok") is False or d.get("end") == "page_failed")
    return {"ok": True, "session": session.isoformat(), "link_count": len(rows), "links": rows,
            "ledger": {"symbols_read": len(led), "requests": sum(int(d.get("requests") or 0) for d in led.values()),
                       "holes": holes, "failed": failed}}


# ---------------------------------------------------------------------------
# CLI — one JSON line; exit 0 ok / 2 bad args / 3 store down
# ---------------------------------------------------------------------------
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
    p = _Parser(prog="python -m chart_maps.news_overnight_links", add_help=False)
    sub = p.add_subparsers(dest="cmd")
    hv = sub.add_parser("harvest", add_help=False)
    hv.add_argument("--session")
    hv.add_argument("--max", type=_positive)
    hv.add_argument("--scope", choices=SCOPE_MODES, default="all")
    hv.add_argument("--check", action="store_true")
    sh = sub.add_parser("show", add_help=False)
    sh.add_argument("--session")
    for sp in (hv, sh):
        sp.error = p.error
    return p


def _emit(stdout, obj: dict) -> None:
    try:
        from rotation.api import _scrub
        obj = _scrub(obj)
    except Exception:                                           # noqa: BLE001
        pass
    stdout.write(json.dumps(obj, default=str, ensure_ascii=False) + "\n")
    stdout.flush()


_HARVEST_IO = ("fetch", "stream", "candidates", "coll", "sleep")


def main(argv=None, stdout=None, **io) -> int:
    """harvest [--session D] [--max N] [--scope all|feed|candidates] [--check] · show [--session D]. `now` and the
    io keywords (fetch, stream, candidates, coll, sleep) exist for tests."""
    stdout = sys.stdout if stdout is None else stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        a = _parser().parse_args(argv)
        if not a.cmd:
            raise _BadArgs("a command is required: harvest | show")
        now = io.get("now") or _utcnow()
        if a.session is not None:
            sess = _day(a.session)
            if not C.is_session(sess):
                raise _BadArgs("not a market day: %s" % a.session)
        else:
            sess = C.current_session(now)
    except _BadArgs as exc:
        _emit(stdout, {"ok": False, "reason": "bad_args", "error": str(exc)[:160]})
        return EXIT_ARGS

    if a.cmd == "show":
        out = show(sess, coll=io.get("coll"))
        _emit(stdout, {"command": "show", **out})
        return EXIT_OK if out.get("ok") else EXIT_STORE

    res = harvest(sess, now=now, cap=a.max, scope_mode=a.scope, check=a.check,
                  **{k: v for k, v in io.items() if k in _HARVEST_IO})
    _emit(stdout, {"command": "harvest", **res})
    return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK


if __name__ == "__main__":                                     # pragma: no cover
    sys.exit(main())
