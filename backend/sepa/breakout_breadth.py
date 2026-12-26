"""Breakout breadth — the book's market thermometer, counted and graded.

WHAT (all book-anchored; Ajay asked 2026-07-10 "a few breakouts a day to
gauge the market — lmk if I'm going against Minervini"):
  * COUNT the volume-confirmed breakouts per exchange session (TLSW p.164: "you should
    see multiple waves of stocks emerging into new high ground"; TTLAC §7
    ebook p.131: "your list of leaders expands, this should be viewed as a
    sign of strength").
  * GRADE each breakout afterwards — the inverse read is his loudest tell:
    "Rarely does a correct pivot point fail coming out of a sound
    consolidation in a healthy market" (TTLAC §6 ebook p.117); mass failures
    = hostile tape (TLSW p.303, p.165).
  * The read governs EXPOSURE ONLY — pilot buys first, pyramid on wins
    (TLSW p.307; TTLAC §5 ebook p.91-92). It NEVER gates an entry: "if you
    concentrate on the general market solely for timing your individual
    stock purchases, you're likely to miss many of the really great
    selections" (TLSW p.165); a lone leader with no confirming names is
    "normal" (TTLAC §7 ebook p.124). Nothing in this module is consumed by
    the scanner, the auto-entry funnel, or the Market Gauge score.

GRADING DEFINITIONS (book concepts; the window length is a HOUSE VALUE):
  failed          any close within FT_WINDOW_BARS back BELOW the level the
                  stock broke out over (volume.recent_high at breakout) —
                  the failed-pivot signature (TTLAC §6 p.117, §1 p.37).
  followed_through no such undercut AND the T+FT_WINDOW close is above the
                  breakout-day close — "multiple days of followthrough
                  action" (TTLAC §1 ebook p.29).
  stalled         neither (held the level but went nowhere).
  FT_WINDOW_BARS = 5 — the book quantifies no exact day count; 5 trading
  days is the configured house value (same convention as the candle ledger).

EVENT DATES (2026-12-26). A scan's own date is not the day of the breakout: the
09:01 scan and every weekend scan still flag the session before. So each flag is
dated to the session of the bar it was read from, kept only when that session's
CLOSED stored bar has the same close and closed above the stored bar before it,
and counted once per (symbol, session).
Grading needs the exact breakout candle and the next FT_WINDOW_BARS exchange
sessions, each finished and each present: `pending` = the window is not over
yet; `stale` = a session is over and its bar is missing. Never the bar before.

Data: candidate_snapshots (one doc per symbol per scan) where
volume.days_since_breakout == 0 — the scanner's p.203 volume-confirmed flag.
Rollups persist to `breakout_breadth` (_id = session date, `shape` = SHAPE,
never pruned). Docs without that shape were counted by scan date; they are left
alone and never read.
"""
from __future__ import annotations

import logging
import math
import os
import time
from datetime import date, datetime, timezone
from typing import Callable, Iterable, Optional

log = logging.getLogger("sepa.breakout_breadth")

FT_WINDOW_BARS = 5
SERIES_DAYS_DEFAULT = 30
# Exposure-read thresholds — HOUSE VALUES (the book says "expanding" /
# "failing wholesale", not numbers). Documented in the methodology doc.
EXPANDING_MIN_RATIO = 1.25       # today+yesterday vs the prior 10-day mean
FAILURE_RATE_HOSTILE = 0.5       # >=50% of graded recent breakouts failed
FAILURE_RATE_HEALTHY = 0.25

# The rollup doc's shape. The reader takes only docs that carry it.
SHAPE = "event_session_v2"

VOLUME_NOTE = ("Volume is the whole day's shares, pre-market and after-hours included. "
               "It is not regular-hours volume.")

# grade states
GRADED, PENDING, STALE = "graded", "pending", "stale"


def _db():
    try:
        from pymongo import MongoClient
        url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
        c = MongoClient(url, serverSelectionTimeoutMS=2000)
        c.admin.command("ping")
        return c[os.getenv("MONGO_DB", "cheetah")]
    except Exception:
        return None


# ── Trade dates and the exchange calendar ────────────────────────────────────
def _utc_date(stamp) -> date:
    """Epoch milliseconds -> the UTC calendar date."""
    return datetime.fromtimestamp(float(stamp) / 1000.0, tz=timezone.utc).date()


def _wall_date(stamp) -> date:
    """A stored stamp -> the date it is written with, never converted to ET (02:00 UTC is 21:00 ET the evening
    before). A stamp at or after 16:00 is refused: it can be that evening stamp already turned into ET, and then the
    date it shows is one day early."""
    import pandas as pd
    from catalysts.medical.reaction import _rth_bounds
    ts = pd.Timestamp(stamp)
    if ts is pd.NaT or ts.time() >= _rth_bounds()[1]:
        raise ValueError(f"cannot date a bar stamped {stamp!r}")
    return ts.date()


# One rule per source. A source with no rule is an error, not a guess.
#   stored               price_cache bars: 00:00 (snapshot), 02:00 / 04:00 / 05:00 UTC (per-symbol fetch), and
#                        yfinance's ET midnight -> the date as written (same rule as prices._day_index)
#   massive_symbol_day   per-symbol day aggregates, `t` in ms: 02:00 UTC since 2026-12-07, 04:00 / 05:00 before
#                        -> the UTC date
#   massive_grouped_day  grouped daily, `t` in ms at the 16:00 ET close -> the UTC date (20:00 / 21:00 UTC, same
#                        day). prices.grouped_daily never reads `t`: it files the bars under the day it asked for.
TRADE_DATE_RULES: dict = {
    "stored": _wall_date,
    "massive_symbol_day": _utc_date,
    "massive_grouped_day": _utc_date,
}


def trade_date(stamp, source: str) -> date:
    """The exchange trade date of one daily bar, by its source's own rule. PURE. Raises on an unknown source or an
    unreadable stamp."""
    return TRADE_DATE_RULES[source](stamp)


def _known_session(d: Optional[date]) -> bool:
    """`d` is a market day in a year the holiday table covers. A year it does not cover is unknown, never open."""
    from catalysts.medical.reaction import is_market_day
    from sepa.short_term.bars import calendar_years
    return d is not None and d.year in calendar_years() and is_market_day(d)


def session_close(d: date) -> datetime:
    """The session's regular close in ET: 16:00, or 13:00 on a half day."""
    from catalysts.medical.reaction import ET, rth_close_time
    return datetime.combine(d, rth_close_time(d), tzinfo=ET)


def _clock(now) -> datetime:
    from catalysts.medical.reaction import as_et
    out = as_et(datetime.now(timezone.utc) if now is None else now)
    if out is None:
        raise ValueError(f"unreadable clock: {now!r}")
    return out


def last_closed_session(now=None) -> Optional[date]:
    """The latest session whose close has passed. None when the calendar does not cover it."""
    from catalysts.medical.reaction import is_market_day, prev_market_day
    n = _clock(now)
    d = n.date()
    if not (is_market_day(d) and n >= session_close(d)):
        d = prev_market_day(d)
    return d if _known_session(d) else None


def window_sessions(session: date) -> Optional[list]:
    """The FT_WINDOW_BARS exchange sessions after `session`. None when the calendar does not cover them all."""
    from catalysts.medical.reaction import add_market_days
    out = [add_market_days(session, i) for i in range(1, FT_WINDOW_BARS + 1)]
    return out if all(_known_session(d) for d in out) else None


def _iso_date(v) -> Optional[date]:
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        return None


# ── Pure grading (unit-tested) ───────────────────────────────────────────────
def _usable(c) -> bool:
    """A finite price above zero."""
    try:
        return c is not None and math.isfinite(float(c)) and float(c) > 0
    except (TypeError, ValueError, OverflowError):
        return False


def session_closes(df, *, now=None, written_at=None, source: str = "stored") -> tuple:
    """({trade date: close}, None) for the FINISHED bars of a daily frame, or ({}, reason). PURE.

    A bar counts as finished when its session closed by `now` and, when the caller knows when the bars were written
    (`written_at`, epoch seconds), by then too: a bar saved at 14:00 is not the day's bar. Two bars on one date, dates
    out of order, a stamp with no readable date, or a close that is not a number refuse the whole frame. So does a
    `written_at` that is not a time after 0: `prices` writes `cached_at` 0 to force a refetch, which is not a date."""
    if df is None or len(df) == 0:
        return {}, "no_frame"
    try:
        days = [trade_date(t, source) for t in df.index]
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return {}, "unreadable_dates"
    if len(set(days)) != len(days):
        return {}, "duplicate_dates"
    if days != sorted(days):
        return {}, "unsorted_dates"
    try:
        closes = df["close"].to_numpy(dtype=float)
    except (KeyError, TypeError, ValueError, OverflowError):
        return {}, "unreadable_closes"
    cut = _clock(now)
    if written_at is not None:
        if not _usable(written_at):
            return {}, "unreadable_written_at"
        try:
            cut = min(cut, _clock(float(written_at)))
        except (OverflowError, ValueError, OSError):            # a number no calendar can hold
            return {}, "unreadable_written_at"
    return {d: float(c) for d, c in zip(days, closes)
            if d < cut.date() or (d == cut.date() and session_close(d) <= cut)}, None


def grade_closes(closes: dict, session: date, level: Optional[float], *, now=None) -> dict:
    """Grade one breakout from `session_closes`. PURE. See `grade_breakout`."""
    if not _known_session(session):
        return {"status": STALE, "reason": "not_a_session"}
    window = window_sessions(session)
    if window is None:
        return {"status": STALE, "reason": "calendar_not_covered"}
    n = _clock(now)
    finished = [d for d in [session] + window if session_close(d) <= n]
    missing = [d.isoformat() for d in finished if not _usable(closes.get(d))]
    if missing:
        return {"status": STALE, "reason": "missing_bars", "missing": missing}
    if len(finished) < 1 + FT_WINDOW_BARS:
        return {"status": PENDING, "reason": "window_not_finished", "window_ends": window[-1].isoformat()}
    day_close, last = closes[session], closes[window[-1]]
    out = {"status": GRADED, "fwd_pct": round((last / day_close - 1) * 100, 2)}
    lvl = None
    try:
        lvl = float(level) if level else None
    except (TypeError, ValueError):
        lvl = None
    if lvl and lvl > 0 and any(closes[d] < lvl for d in window):
        out["outcome"] = "failed"
    elif last > day_close:
        out["outcome"] = "followed_through"
    else:
        out["outcome"] = "stalled"
    return out


def grade_breakout(df, breakout_date: str, level: Optional[float], *, now=None,
                   written_at=None, source: str = "stored") -> dict:
    """Grade one breakout vs the daily closes of the next FT_WINDOW_BARS exchange sessions. PURE.

    {"status": "graded", "outcome": failed|followed_through|stalled, "fwd_pct"}
    {"status": "pending", "reason"}   the window is not over at `now`
    {"status": "stale", "reason"}     a finished session has no usable bar, or the date / frame cannot be read

    The breakout day's own candle must be there. No other bar ever stands in for a missing one."""
    d = _iso_date(breakout_date)
    if d is None:
        return {"status": STALE, "reason": "not_a_session"}
    closes, why = session_closes(df, now=now, written_at=written_at, source=source)
    if why:
        return {"status": STALE, "reason": why}
    return grade_closes(closes, d, level, now=now)


def exposure_read(today: int, avg10: float, failure_rate: Optional[float],
                  graded_n: int) -> dict:
    """Counts + failure rate → the book's exposure posture. Pure.

    THE READ NEVER GATES AN ENTRY (TLSW p.165) — it answers "how aggressive
    should sizing be", i.e. the pilot-buys → pyramid ladder (TLSW p.307;
    TTLAC §5 p.91-92) and the hostile-tape warning (TLSW p.303).
    """
    if failure_rate is not None and graded_n >= 5 and failure_rate >= FAILURE_RATE_HOSTILE:
        return {"state": "HOSTILE", "icon": "🔴",
                "label": "Breakouts are failing",
                "guidance": ("Most recent breakouts are failing — the p.303 tell of a "
                             "hostile tape. Defense: pilot size only, honor every stop; "
                             "'if you get stopped out repeatedly, you may be too early' "
                             "(TLSW p.165).")}
    expanding = avg10 > 0 and today >= avg10 * EXPANDING_MIN_RATIO
    healthy_ft = failure_rate is not None and graded_n >= 5 and failure_rate <= FAILURE_RATE_HEALTHY
    if expanding and (failure_rate is None or failure_rate < FAILURE_RATE_HOSTILE):
        return {"state": "EXPANDING", "icon": "🟢",
                "label": "Leader list is expanding",
                "guidance": ("'Multiple waves of stocks emerging into new high ground' "
                             "(TLSW p.164) — a sign of strength (TTLAC §7). Step exposure "
                             "up AS YOUR TRADES WORK: pilot buys first, pyramid on wins "
                             "(TLSW p.307; TTLAC §5). Still take entries stock-by-stock at "
                             "their pivots — never wait on the market (TLSW p.165).")}
    if healthy_ft:
        return {"state": "HEALTHY", "icon": "🟢",
                "label": "Breakouts are holding",
                "guidance": ("Follow-through is healthy — 'rarely does a correct pivot "
                             "fail in a healthy market' (TTLAC §6 p.117). Normal "
                             "exposure ladder applies (TLSW p.307).")}
    return {"state": "MIXED", "icon": "🟡",
            "label": "Mixed tape",
            "guidance": ("No expansion signal and follow-through is unproven — stay on "
                         "the pilot-buy rung until a few trades work (TLSW p.307). A "
                         "lone leader breaking out alone is still valid and 'normal' "
                         "(TTLAC §7 p.124) — this read sizes positions, it never skips "
                         "a proper pivot.")}


# ── Which session a flag belongs to ──────────────────────────────────────────
def flag_session(generated_at) -> tuple:
    """(session, closed) of the bar a scan's breakout flag was read from; (None, False) when it cannot be dated. PURE.

    `closed` = that session was over when the scan was stamped. Before the open, at the weekend and on a holiday the
    newest bar is the session before. From the open on it is that day's own unfinished bar. The scan row does not say
    which bar it read, so this is the newest it can have been; `build_rollups` then checks the close."""
    from catalysts.medical.reaction import _rth_bounds, as_et, is_market_day, prev_market_day
    try:
        at = None if isinstance(generated_at, bool) else as_et(generated_at or None)
    except (OverflowError, ValueError, OSError):        # infinity, or a number no calendar can hold
        at = None
    if at is None:
        return None, False
    d = at.date()
    if not (is_market_day(d) and at.time() >= _rth_bounds()[0]):
        d = prev_market_day(d)
    if not _known_session(d):
        return None, False
    return d, session_close(d) <= at


def _same_close(stored: float, scanned) -> bool:
    """The scan row keeps its close at 2 decimals; the stored close must round to the same number."""
    try:
        return round(float(stored), 2) == round(float(scanned), 2)
    except (TypeError, ValueError):
        return False


def build_rollups(flags: Iterable[dict], runs: Iterable, frame_of: Callable, *, days: int, now=None) -> dict:
    """{"docs": [one per covered session], "missing_sessions", "undated_flags", "not_read", "refuted"}. PURE apart
    from `frame_of`.

    flags     {symbol, generated_at, last_close, level} — every stored days_since_breakout == 0 row
    runs      generated_at of every scan whose rows are stored
    frame_of  symbol -> (daily frame or None, when it was written, True when its refresh just failed)

    An event is one (symbol, session). It needs a scan made after that session closed whose close equals the stored
    closed bar's, and that close must be above the stored close of the bar before it: the scanner's rule is a close
    above the prior 21, so a close at or below the last of them was read against a stale bar. Otherwise it is counted
    apart: `in_session_only` (only unfinished bars showed it) or `unconfirmed` (`close_differs`, `not_new_high`,
    `no_bar`, or `not_read`: nothing is known about that session, because the name's whole frame was absent or refused,
    its close that day or on the bar before is not a price, no bar is stored before it, or its refresh failed and its
    finished bars end before the session; the names are listed per session in "not_read"). "refuted" lists per session
    the names whose own stored closes say no: a different close, or not a new high. A later split re-scales the stored history, so the old scan's close stops matching and the
    flag becomes unconfirmed; no ratio is guessed. The level comes from the LATEST confirming scan, because it read
    the most settled bar and stands on the same split basis as the stored closes it is graded against.

    A session is built only when every scan since its close is still stored (scans are pruned after 45 days), so a
    half-pruned session never overwrites its finished count."""
    from catalysts.medical.reaction import next_market_day
    n = _clock(now)
    stamps = sorted(r for r in runs if flag_session(r)[0] is not None)
    last = last_closed_session(n)
    if not stamps or last is None:
        return {"docs": [], "missing_sessions": [], "undated_flags": 0, "not_read": {}, "refuted": {}}
    covered = {d for d, closed in map(flag_session, stamps) if closed}
    d = flag_session(stamps[0])[0]
    sessions = []
    while d <= last:
        if session_close(d) >= _clock(stamps[0]):
            sessions.append(d)
        d = next_market_day(d)
    sessions = sessions[-days:]
    wanted = set(sessions)

    undated = 0
    groups: dict = {}                       # (session, symbol) -> closed-bar flags; empty = in-session only
    for f in flags:
        ses, closed = flag_session(f.get("generated_at"))
        if ses is None:
            undated += 1
        elif ses in wanted:
            got = groups.setdefault((ses, f["symbol"]), [])
            if closed:
                got.append(f)

    memo: dict = {}

    def _closes(sym) -> tuple:
        if sym not in memo:
            df, written_at, refresh_failed = frame_of(sym)
            memo[sym] = session_closes(df, now=n, written_at=written_at) + (refresh_failed,)
        return memo[sym]

    docs = {ses: {"date_et": ses.isoformat(), "shape": SHAPE, "n_breakouts": 0, "symbols": [],
                  "graded": {"followed_through": 0, "failed": 0, "stalled": 0}, "graded_symbols": [],
                  "pending": 0, "stale": 0, "in_session_only": 0,
                  "unconfirmed": {"close_differs": 0, "not_new_high": 0, "no_bar": 0, "not_read": 0}}
            for ses in sessions if ses in covered}
    not_read: dict = {}
    refuted: dict = {}
    for (ses, sym), seen in sorted(groups.items()):
        doc = docs.get(ses)
        if doc is None:
            continue
        if not seen:
            doc["in_session_only"] += 1
            continue
        closes, why, refresh_failed = _closes(sym)
        ok = [f for f in seen if _same_close(closes.get(ses), f.get("last_close"))]
        before = closes.get(max((d for d in closes if d < ses), default=None))
        if why or (refresh_failed and max(closes, default=date.min) < ses):
            say = "not_read"
        elif ses not in closes:
            say = "no_bar"
        elif not _usable(closes[ses]):
            say = "not_read"
        elif not ok:
            say = "close_differs"
        elif not _usable(before):
            say = "not_read"
        else:
            say = None if closes[ses] > before else "not_new_high"
        if say:
            doc["unconfirmed"][say] += 1
            if say == "not_read":
                not_read.setdefault(doc["date_et"], []).append(sym)
            elif say == "not_new_high" or (say == "close_differs" and any(_usable(f.get("last_close")) for f in seen)):
                refuted.setdefault(doc["date_et"], []).append(sym)
            continue
        doc["n_breakouts"] += 1
        doc["symbols"].append(sym)
        g = grade_closes(closes, ses, max(ok, key=lambda f: f["generated_at"]).get("level"), now=n)
        if g["status"] == GRADED:
            doc["graded"][g["outcome"]] += 1
            doc["graded_symbols"].append(sym)
        else:
            doc[g["status"]] += 1
    for doc in docs.values():
        total = sum(doc["graded"].values())
        doc["failure_rate"] = round(doc["graded"]["failed"] / total, 3) if total else None
        doc["ft_rate"] = round(doc["graded"]["followed_through"] / total, 3) if total else None
    return {"docs": [docs[s] for s in sorted(docs)],
            "missing_sessions": [s.isoformat() for s in sessions if s not in covered],
            "undated_flags": undated, "not_read": not_read, "refuted": refuted}


# ── Data assembly ────────────────────────────────────────────────────────────
def _read_flags(db) -> tuple:
    """(flags, run stamps) for `build_rollups`. Reads only.

    `history.write_scan` stores the run before its rows and swallows a failed row insert; its pruning drops the rows
    before the run. So a run with no stored row is not a scan that found nothing: its stamp is left out."""
    flags = [{"symbol": r.get("symbol"), "generated_at": r.get("generated_at"), "last_close": r.get("last_close"),
              "level": (r.get("volume") or {}).get("recent_high")}
             for r in db.candidate_snapshots.find(
                 {"volume.days_since_breakout": 0},
                 {"symbol": 1, "generated_at": 1, "last_close": 1, "volume.recent_high": 1})]
    with_rows = set(db.candidate_snapshots.distinct("generated_at"))
    runs = [r.get("generated_at") for r in db.scan_runs.find({}, {"generated_at": 1})
            if r.get("generated_at") in with_rows]
    return flags, runs


def _stored_frame(sym: str) -> tuple:
    """(daily frame, epoch it was written, refresh failed) — `load_prices` first, as before, so an expired name is
    refreshed. When that raises the stored frame is still read: its bars and its written time stand on their own.

    "Refresh failed" is only what `load_prices` RAISES. A feed error it swallows comes back as None, the same as a name
    that no longer trades, and is not told apart here."""
    from sepa import prices
    failed = False
    try:
        prices.load_prices(sym)
    except Exception as exc:                                    # noqa: BLE001
        failed = True
        log.warning("breadth: refresh failed for %s: %s", sym, type(exc).__name__)
    try:
        meta = prices.cached_frame_meta(sym)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("breadth: no frame for %s: %s", sym, type(exc).__name__)
        meta = None
    return (meta["frame"], meta["cached_at"], failed) if meta else (None, None, failed)


def _lost(old: dict, new: dict, refuted: Iterable[str]) -> list:
    """Names the stored row counted or graded and the new one does not, unless their own stored closes say so. PURE."""
    gone = set(old.get("symbols") or []) - set(new["symbols"])
    ungraded = set(old.get("graded_symbols") or []) - set(new["graded_symbols"])
    return sorted((gone | ungraded) - set(refuted))


def rebuild(days: int = 60, now=None) -> dict:
    """Recompute + persist the session rollups (idempotent; cron nightly).

    Grades every event whose window has finished; rollups keep absorbing late
    grades on re-runs (same never-prune convention as the pattern ledger). Docs
    counted by scan date under weekend or holiday dates are not touched.

    A row already stored in this SHAPE is replaced only when the new one loses none of its names and none of its
    grades (`_lost`). A name may leave when its own stored closes say so, as after a split. Any other loss is a fault:
    an unread frame, a missing bar, a close that is not a price, scan rows that are gone. Those sessions are listed in
    `kept_sessions`, and the next rebuild tries them again."""
    db = _db()
    if db is None:
        return {"ok": False, "reason": "no mongo"}
    try:
        flags, runs = _read_flags(db)
        stored = {r.get("_id"): r for r in db.breakout_breadth.find({}, {"shape": 1, "symbols": 1, "graded_symbols": 1})
                  if r.get("shape") == SHAPE}
    except Exception as exc:
        log.warning("breadth: stored read failed: %s", exc)
        return {"ok": False, "reason": "stored read failed"}
    built = build_rollups(flags, runs, _stored_frame, days=days, now=now)
    n_days = n_graded = 0
    kept = {}
    for doc in built["docs"]:
        day = doc["date_et"]
        lost = _lost(stored[day], doc, built["refuted"].get(day, ())) if day in stored else []
        if lost:
            kept[day] = lost
            continue
        doc["updated_at"] = int(time.time())
        n_graded += sum(doc["graded"].values())
        try:
            db.breakout_breadth.update_one({"_id": doc["date_et"]}, {"$set": doc}, upsert=True)
            n_days += 1
        except Exception as exc:
            log.warning("breadth upsert failed %s: %s", doc["date_et"], exc)
    log.info("breakout_breadth: %d sessions rolled up, %d breakouts graded, no closed scan for %s, %d undated flags",
             n_days, n_graded, built["missing_sessions"] or "none", built["undated_flags"])
    if built["not_read"] or kept:
        log.warning("breakout_breadth: prices not read %s; stored rows kept, these names would be lost: %s",
                    built["not_read"] or "none", kept or "none")
    return {"ok": True, "days": n_days, "graded": n_graded,
            "missing_sessions": built["missing_sessions"], "undated_flags": built["undated_flags"],
            "not_read": built["not_read"], "kept_sessions": list(kept)}


def _coverage(rows: list, now=None) -> dict:
    """Which session the count is for, and every closed session since the first row that has none. PURE.

    `partial` = the newest session is the right one, but some of its flagged names had no readable price."""
    from catalysts.medical.reaction import next_market_day
    session = rows[-1]["date_et"]
    expected = last_closed_session(now)
    if expected is None:
        return {"state": "unknown", "session": session, "expected_session": None, "missing_sessions": [],
                "words": f"Count is for the {session} session. The market calendar does not cover today."}
    have = {r["date_et"] for r in rows}
    missing = []
    d = _iso_date(rows[0]["date_et"])
    while d <= expected:
        if d.isoformat() not in have:
            missing.append(d.isoformat())
        d = next_market_day(d)
    exp = expected.isoformat()
    words = f"Count is for the {session} session."
    if session != exp:
        words += f" Not up to date: {exp} has closed and has no count yet."
    unread = rows[-1]["unconfirmed"].get("not_read", 0)
    if unread:
        words += f" Prices could not be read for {unread} flagged name{'s' if unread > 1 else ''}, so it can be low."
    state = "stale" if session != exp else "partial" if unread else "current"
    return {"state": state, "session": session, "expected_session": exp,
            "missing_sessions": missing, "words": words}


def summary(days: int = SERIES_DAYS_DEFAULT, now=None) -> dict:
    """The strip payload: series + the latest session's count + the exposure read."""
    db = _db()
    docs = []
    if db is not None:
        try:
            docs = list(db.breakout_breadth.find({}))
        except Exception as exc:
            log.warning("breadth read failed: %s", exc)
            docs = []
    return summarize(docs, days=days, now=now)


def summarize(docs: Iterable[dict], *, days: int = SERIES_DAYS_DEFAULT, now=None) -> dict:
    """`summary` over the stored rollup docs. PURE. Only docs of this SHAPE on a real session are read; the rest were
    counted by scan date and are never mixed in."""
    docs = list(docs)
    good = [r for r in docs if r.get("shape") == SHAPE and _known_session(_iso_date(r.get("date_et")))]
    ignored = len(docs) - len(good)
    rows = sorted(good, key=lambda r: r["date_et"])[-days:]
    if not rows:
        reason = "no rollups yet — run rebuild (cron 17:12 ET)"
        if ignored:
            reason += f"; {ignored} old rows counted by scan date are not used"
        return {"ok": False, "reason": reason, "ignored_old_rows": ignored}

    today = rows[-1]
    prior = rows[:-1][-10:]
    avg10 = (sum(r["n_breakouts"] for r in prior) / len(prior)) if prior else 0.0
    # Recent follow-through: pool the graded outcomes of the last 10 GRADED days
    graded_days = [r for r in rows if sum((r.get("graded") or {}).values()) > 0][-10:]
    ft = sum((r["graded"]).get("followed_through", 0) for r in graded_days)
    fl = sum((r["graded"]).get("failed", 0) for r in graded_days)
    st = sum((r["graded"]).get("stalled", 0) for r in graded_days)
    graded_n = ft + fl + st
    failure_rate = round(fl / graded_n, 3) if graded_n else None

    read = exposure_read(today["n_breakouts"], avg10, failure_rate, graded_n)
    return {
        "ok": True,
        "today": {"date_et": today["date_et"], "n_breakouts": today["n_breakouts"]},
        "coverage": _coverage(rows, now),
        "avg10": round(avg10, 1),
        "recent_graded": {"n": graded_n, "followed_through": ft, "failed": fl,
                          "stalled": st, "failure_rate": failure_rate,
                          "window_bars": FT_WINDOW_BARS},
        # Over every session in `series`. None of these is in a grade or a rate.
        "not_graded": {"pending": sum(r["pending"] for r in rows),
                       "stale": sum(r["stale"] for r in rows),
                       "unconfirmed": sum(sum(r["unconfirmed"].values()) for r in rows),
                       "in_session_only": sum(r["in_session_only"] for r in rows)},
        "ignored_old_rows": ignored,
        "read": read,
        "series": [{"date_et": r["date_et"], "n": r["n_breakouts"],
                    "failure_rate": r.get("failure_rate")} for r in rows],
        "volume_note": VOLUME_NOTE,
        "boundary": ("Exposure guidance only — never an entry gate. Entries stay "
                     "stock-by-stock at their pivots (TLSW p.165; TTLAC §7 p.131). "
                     "Not consumed by the scanner, auto-entry, or the Market Gauge "
                     "score."),
    }


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    r = rebuild()
    log.info("BREAKOUT-BREADTH: %s", r)
    sys.exit(0 if r.get("ok") else 1)
