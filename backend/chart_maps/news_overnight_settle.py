"""🌙 Overnight news — settle step (2026-12-20, spec §3.2b).

IO shell: writes one APPEND-ONLY reaction doc per (session, symbol) from
Massive's FINAL daily bars (`sepa.prices.grouped_daily`), D-1 and D fetched in
the same call so both sit on one adjustment basis, and stores the live-coverage
census on the settle run doc. Never reads the price cache, never calls a model.

A session on or after today (ET) is refused (`C.settle_due`, the
`settle_closed_bars` rule). No lease: the unique (session, symbol) index makes
two settles harmless.

CLI (one JSON line; exit 0 ok / 2 bad args / 3 store down):
    python -m chart_maps.news_overnight_settle settle --session YYYY-MM-DD
    python -m chart_maps.news_overnight_settle settle --from YYYY-MM-DD --to YYYY-MM-DD
    python -m chart_maps.news_overnight_settle settle --pending
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from . import news_overnight_core as C

log = logging.getLogger(__name__)

_LOCK = threading.Lock()

BASIS = "massive_grouped_adjusted"
STATE_FINAL, STATE_NO_BARS = "final", "no_bars"
EXIT_OK, EXIT_ARGS, EXIT_STORE = 0, 2, 3
_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def _as_date(d) -> date:
    """A `date` / datetime / `YYYY-MM-DD` string -> date. Raises ValueError on anything else."""
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, str) and _DAY_RE.match(d.strip()):
        return date.fromisoformat(d.strip())
    raise ValueError("not a YYYY-MM-DD date")


def _now_utc(now) -> datetime:
    return datetime.now(timezone.utc) if now is None else now


def _dup_error():
    try:
        from pymongo.errors import DuplicateKeyError
        return DuplicateKeyError
    except Exception:                                          # pragma: no cover
        return KeyError


def ensure_indexes(reactions) -> None:
    """Unique (session, symbol) on the reactions collection. Never raises."""
    try:
        reactions.create_index([("session", 1), ("symbol", 1)], unique=True,
                               name="session_symbol_unique")
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news_overnight_settle: create_index failed: %s", type(exc).__name__)


def _lookup(bars: dict, sym: str) -> Optional[dict]:
    """As tagged first (day D's bar is printed under day D's ticker), then through
    `symbols.resolve` — the `sepa/prices.py` grouped-map rule."""
    from sepa import symbols
    if not isinstance(bars, dict) or not sym:
        return None
    for k in (symbols.for_massive(sym), symbols.for_massive(symbols.resolve(sym))):
        row = bars.get(k)
        if isinstance(row, dict):
            return row
    return None


def _field(bar, k):
    return bar.get(k) if isinstance(bar, dict) else None


def _get_final_maps(final, session: date) -> tuple:
    """(prev_map, day_map, ok). Both days in the SAME call; a raising `final` is not ok."""
    try:
        prev_map, ok1 = final(C.prev_session(session))
        day_map, ok2 = final(session)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news_overnight_settle: final bars failed: %s", type(exc).__name__)
        return {}, {}, False
    ok = bool(ok1) and bool(ok2) and isinstance(prev_map, dict) and isinstance(day_map, dict)
    return (prev_map if ok else {}), (day_map if ok else {}), ok


def _census(session: date, s_iso: str, label_docs: list, *, fetch, names) -> Optional[dict]:
    """`C.census` of the CLOSED window, or None (fetch failed / no name map under attribution)."""
    if names is None:
        try:
            from sepa.company_names import all_names
            names = all_names()
        except Exception as exc:                               # noqa: BLE001
            log.warning("news_overnight_settle: names failed: %s", type(exc).__name__)
            names = {}
    if not names and C.NO_ATTRIBUTION != "off":
        return None
    if fetch is None:
        from chart_maps import news_overnight as R
        fetch = R.fetch_window
    start, end = C.window_for(session)
    try:
        got = fetch(start, end)
        articles = got[0] if isinstance(got, tuple) else got
        fcounts = got[1] if isinstance(got, tuple) and len(got) > 1 else {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news_overnight_settle: census fetch failed: %s", type(exc).__name__)
        return None
    if not articles:
        return None
    from chart_maps import news_overnight as R
    if R._fetch_partial(fcounts):
        return None
    rows, _counts = C.eligible(list(articles), session, names=names)
    live = [d for d in label_docs if d.get("prompt_version") == C.NO_PROMPT_VERSION]
    return C.census(rows, live)


def settle(session, *, now=None, final=None, fetch=None, names=None,
           labels=None, reactions=None, runs=None) -> dict:
    """Write the session's missing reaction docs from final bars + the census. Never raises."""
    try:
        session = _as_date(session)
    except ValueError:
        return {"ran": False, "reason": "bad_session"}
    now = _now_utc(now)
    if not C.settle_due(session, now):
        return {"ran": False, "reason": "not_closed", "session": session.isoformat()}

    if labels is None:
        labels = C.coll(C.LABELS)
    if reactions is None:
        reactions = C.coll(C.REACTIONS)
    if runs is None:
        runs = C.coll(C.RUNS)
    if labels is None or reactions is None or runs is None:
        return {"ran": False, "reason": "store_down", "session": session.isoformat()}

    if not _LOCK.acquire(blocking=False):
        return {"ran": False, "reason": "busy_in_process", "session": session.isoformat()}
    try:
        return _settle_locked(session, now, final=final, fetch=fetch, names=names,
                              labels=labels, reactions=reactions, runs=runs)
    finally:
        _LOCK.release()


def _settle_locked(session: date, now: datetime, *, final, fetch, names, labels, reactions, runs) -> dict:
    s_iso = session.isoformat()
    t0 = time.monotonic()
    started = float(now.timestamp())
    out = {"ran": True, "ok": False, "reason": None, "session": s_iso,
           "n_final": 0, "n_no_bars": 0, "census": None}
    run_doc_due = False
    try:
        label_docs = [d for d in labels.find({"session": s_iso}) if isinstance(d, dict)]
        symbols_ = {str(d.get("ticker")).strip().upper() for d in label_docs if d.get("ticker")}
        have = {d.get("symbol") for d in reactions.find({"session": s_iso}, {"symbol": 1})
                if isinstance(d, dict)}
        missing = sorted(symbols_ - have)
        if not missing:
            return {"ran": False, "reason": "nothing_missing", "session": s_iso}

        run_doc_due = True
        if final is None:
            from sepa.prices import grouped_daily
            final = grouped_daily
        prev_map, day_map, ok = _get_final_maps(final, session)
        if not ok:
            out["reason"] = "no_final_bars"
            return out

        ensure_indexes(reactions)
        dup = _dup_error()
        for sym in missing:
            bar = _lookup(day_map, sym)
            prev_bar = _lookup(prev_map, sym)
            gap, oc = C.reaction_raw(prev_bar, bar)
            doc = {"session": s_iso, "symbol": sym,
                   "state": STATE_FINAL if oc is not None else STATE_NO_BARS,
                   "open": _field(bar, "open"), "close": _field(bar, "close"),
                   "prev_close": _field(prev_bar, "close"),
                   "gap": gap, "oc": oc, "basis": BASIS,
                   "settled_at_epoch": started, "settled_at": C.iso_z(started)}
            try:
                reactions.insert_one(doc)
            except dup:
                continue
            if oc is not None:
                out["n_final"] += 1
            else:
                out["n_no_bars"] += 1
        out["ok"] = True

        prior = [d for d in runs.find({"kind": "settle", "session": s_iso}) if isinstance(d, dict)]
        if not any(d.get("census") for d in prior):
            out["census"] = _census(session, s_iso, label_docs, fetch=fetch, names=names)
        return out
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news_overnight_settle: settle %s failed: %s", s_iso, type(exc).__name__)
        out["ok"] = False
        out["reason"] = "error"
        return out
    finally:
        if run_doc_due:
            ended = started + (time.monotonic() - t0)
            run = {"kind": "settle", "session": s_iso, "started_at_epoch": started,
                   "ended_at_epoch": ended, "ended_at": C.iso_z(ended), "ok": bool(out["ok"]),
                   "reason": out["reason"], "n_final": out["n_final"], "n_no_bars": out["n_no_bars"],
                   "census": out["census"]}
            try:
                runs.insert_one(run)
            except Exception as exc:                           # noqa: BLE001
                log.warning("news_overnight_settle: run doc failed: %s", type(exc).__name__)


def settle_range(date_from, date_to, **io) -> dict:
    """One `settle` per market day in [date_from, date_to], ascending. Never raises on a bad range."""
    try:
        d0, d1 = _as_date(date_from), _as_date(date_to)
    except ValueError:
        return {"ok": False, "reason": "bad_range", "sessions": []}
    results = []
    d = d0
    while d <= d1:
        if C.is_session(d):
            res = settle(d, **io)
            res.setdefault("session", d.isoformat())
            results.append(res)
        d += timedelta(days=1)
    store_down = any(r.get("reason") == "store_down" for r in results)
    return {"ok": not store_down, "reason": "store_down" if store_down else None,
            "from": d0.isoformat(), "to": d1.isoformat(), "sessions": results}


def settle_pending(*, now=None, labels=None, reactions=None, runs=None, **io) -> dict:
    """One `settle` per closed session that has a labelled symbol without a reaction doc, ascending (spec 3.7).

    Two reads (labels, reactions); nothing pending -> no `settle` call, so no network. Never raises."""
    now = _now_utc(now)
    if labels is None:
        labels = C.coll(C.LABELS)
    if reactions is None:
        reactions = C.coll(C.REACTIONS)
    if runs is None:
        runs = C.coll(C.RUNS)
    if labels is None or reactions is None or runs is None:
        return {"ok": False, "reason": "store_down", "pending": [], "sessions": []}
    try:
        labelled: dict = {}
        for d in labels.find({}, {"session": 1, "ticker": 1}):
            if not isinstance(d, dict) or not d.get("ticker"):
                continue
            try:
                s = _as_date(d.get("session"))
            except ValueError:
                continue
            labelled.setdefault(s, set()).add(str(d.get("ticker")).strip().upper())
        have = {(d.get("session"), d.get("symbol"))
                for d in reactions.find({}, {"session": 1, "symbol": 1}) if isinstance(d, dict)}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news_overnight_settle: pending read failed: %s", type(exc).__name__)
        return {"ok": False, "reason": "error", "pending": [], "sessions": []}

    pending = sorted(s for s, syms in labelled.items()
                     if C.settle_due(s, now) and any((s.isoformat(), x) not in have for x in syms))
    results = []
    for s in pending:
        res = settle(s, now=now, labels=labels, reactions=reactions, runs=runs, **io)
        res.setdefault("session", s.isoformat())
        results.append(res)
    store_down = any(r.get("reason") == "store_down" for r in results)
    return {"ok": not store_down, "reason": "store_down" if store_down else None,
            "pending": [s.isoformat() for s in pending], "sessions": results}


class _ArgError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):                                  # one JSON line, never argparse's exit
        raise _ArgError(message)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="python -m chart_maps.news_overnight_settle")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("settle")
    s.add_argument("--session")
    s.add_argument("--from", dest="date_from")
    s.add_argument("--to", dest="date_to")
    s.add_argument("--pending", action="store_true")
    return p


def _emit(stdout, obj) -> None:
    stdout.write(json.dumps(obj, default=str, sort_keys=True) + "\n")


def main(argv=None, stdout=None) -> int:
    stdout = sys.stdout if stdout is None else stdout
    try:
        args = _parser().parse_args(argv)
        if args.cmd != "settle":
            raise _ArgError("command must be settle")
        one = args.session is not None
        rng = args.date_from is not None or args.date_to is not None
        pending = bool(args.pending)
        if int(one) + int(rng) + int(pending) != 1:
            raise _ArgError("give --session, or --from and --to, or --pending")
        if rng and (args.date_from is None or args.date_to is None):
            raise _ArgError("--from needs --to")
        days = [args.session] if one else [args.date_from, args.date_to] if rng else []
        for d in days:
            _as_date(d)
    except (_ArgError, ValueError) as exc:
        _emit(stdout, {"ok": False, "reason": "bad_args", "error": str(exc)[:160]})
        return EXIT_ARGS

    if pending:
        res = settle_pending()
        _emit(stdout, res)
        return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK
    if one:
        res = settle(args.session)
        _emit(stdout, res)
        return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK
    res = settle_range(args.date_from, args.date_to)
    _emit(stdout, res)
    return EXIT_STORE if res.get("reason") == "store_down" else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
