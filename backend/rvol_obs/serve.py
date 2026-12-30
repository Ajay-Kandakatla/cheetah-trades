"""attach(board, payload): the `rvol` block beside the rows of 🇯🇵 BNF, 🪫 Oversold and 🚀 Explosive Growth (2026-12-30).

The block is a function of the payload about to be served: its symbols, its sections, its as-of. Rows are never changed,
re-ordered or dropped; every listed name gets a read, readable or not; no name that is not in this payload is named.
Never raises: a fault is an error block beside an intact table.

BNF and Oversold are keyed on their own build stamp, so the read lives exactly as long as the table it describes. The
growth board is built once a week, so its read is taken again after the boards' own cache hour.

A DATABASE FAULT NEVER HOLDS A BOARD BACK. The finds run on a worker thread, never under a lock: the viewer who started
them waits no longer than the house's own Mongo selection timeout, every other viewer does not wait at all and gets the
board without the block (or the reads already held for this very table). A failed or overdue read is remembered per board
for FAL.FAIL_RETRY_SEC: no new finds until then.

SAVE TIMES ARE READ BEFORE THE BARS. When a save lands in between, the older time is used: a bar can then only look less
finished than it is, never more. When no save time can be read, every row says so and nothing is kept.

Display only. The observation log (rvol_obs.log) is imported only when constants.MODE says "shadow"; it ships "off".
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime, timedelta
from typing import Optional

from chart_maps import bnf_dip_tab as BT
from chart_maps import earnings as E
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from mcp_rs import bars_ro as BR
from mcp_rs import db as MDB
from rvol_obs import constants as C
from rvol_obs import engine as EN
from rvol_obs import read as RR
from rvol_obs import sources as SRC
from supply_demand.timeframes import HALF_DAYS

log = logging.getLogger("rvol_obs.serve")

KEY = "rvol"
ALL = "all"                                   # the one section of a board without sections
ERROR_TEXT = "Relative volume could not be read."
OFF = {"mode": "off", "state": "off", "items": []}
NO_CONTEXT_LABEL = "context unavailable"

FAIL_RETRY_SEC = FAL.FAIL_RETRY_SEC           # imported — retry cadence, not a rule
READ_WAIT_SEC = MDB.CLIENT_KWARGS["serverSelectionTimeoutMS"] / 1000       # imported — the house's short Mongo timeout

_memo: dict = {}                              # board -> {"key", "ts", "reads": {SYM: (read, unrounded)}, "fresh"}
_jobs: dict = {}                              # board -> the _Job in flight
_failed: dict = {}                            # board -> time of the last failed or overdue read
_locks = {b: threading.Lock() for b in C.BOARDS}               # bookkeeping only: never held during a find


class _Job:
    """One read of the names a table still needs."""

    def __init__(self, key: tuple, now: float):
        self.key, self.started, self.done = key, now, threading.Event()
        self.unkept = None                    # reads that may be served once but not held (no save time was readable)


class _Unavailable(Exception):
    """A read failed or is overdue."""


# ---------------------------------------------------------------------------
# what the payload says
# ---------------------------------------------------------------------------
def _norm(sym) -> str:
    return str(sym or "").strip().upper()


def _plan(board: str, payload, now: Optional[datetime]) -> Optional[dict]:
    """{"cut", "as_of", "rows": [(symbol as served, section)], "key", "ttl"} — None when there is nothing to read yet."""
    if not isinstance(payload, dict) or KEY in payload:
        return None
    rows = payload.get("rows")
    if board == "growth":
        if not isinstance(rows, list) or not rows:
            return None
        cut = OT.session_for(now or datetime.now(BR.ET))
        as_of, ttl = BT.session_days(cut - timedelta(days=1), 1)[0], FAL.MEMO_TTL_SEC
    else:
        if payload.get("status") != "ready":
            return None
        cut, as_of, ttl = date.fromisoformat(payload["session"]), date.fromisoformat(payload["expected_as_of"]), None
    listed, seen = [], set()
    for r in rows or []:
        sym = r.get("symbol") if isinstance(r, dict) else None
        if _norm(sym) and sym not in seen:
            seen.add(sym)
            listed.append((sym, str(r.get("section")) if board == "bnf_dip" else ALL))
    return {"cut": cut, "as_of": as_of, "rows": listed, "key": (cut.isoformat(), payload.get("built_at")), "ttl": ttl}


# ---------------------------------------------------------------------------
# the reads
# ---------------------------------------------------------------------------
def _read(board: str, syms: list, *, cut: date, as_of: date) -> tuple:
    """({SYM: (served read, unrounded value)}, {SYM: (stored frame, save time)}, may it be kept)."""
    t0 = time.time()
    need = EN.vol_n()
    half = frozenset(HALF_DAYS)
    epochs = SRC.written(syms)                                  # before the bars: see the module docstring
    frames = SRC.frames(board, syms)
    if not frames:
        raise RuntimeError(f"no stored bars for any of {len(syms)} names")
    floats = SRC.floats(syms)
    newest = BT.session_days(as_of, need + len(half))[::-1]     # enough to skip every half day the app knows
    counts = SRC.minute_days(syms, EN.full_days(newest, half, need)[0])
    days = RR.prior_days(as_of)
    reads, fresh = {}, {}
    for s in syms:
        df, epoch = frames.get(s), epochs.get(s)
        r = RR.read_frame(df, written_epoch=epoch, cut=cut, as_of=as_of, days=days, half_days=half,
                          float_rec=floats.get(s))
        reads[s] = (RR.finish(r, None if counts is None else int(counts.get(s) or 0), need), r["_raw"])
        if df is not None:
            fresh[s] = (df, epoch)
    log.info("rvol_obs %s: %d reads in %.2f s", board, len(reads), time.time() - t0)
    return reads, fresh, bool(epochs)


def _held(board: str, plan: dict, want: list, *, stale_ok: bool = False) -> Optional[dict]:
    """Under the board's lock: the reads held for THIS table, or None unless they cover every listed name."""
    m = _memo.get(board)
    if m is None or m["key"] != plan["key"] or any(s not in m["reads"] for s in want):
        return None
    if not stale_ok and _expired(m, plan):
        return None
    return {s: m["reads"][s] for s in want}


def _expired(m: dict, plan: dict) -> bool:
    return plan["ttl"] is not None and time.time() - m["ts"] >= plan["ttl"]


def _work(board: str, job: _Job, plan: dict, syms: list) -> None:
    """The worker. It stores only while its job is still the board's current one; a late answer is kept, and ends the
    pause its lateness caused."""
    try:
        got, fresh, keep = _read(board, syms, cut=plan["cut"], as_of=plan["as_of"])
        with _locks[board]:
            if _jobs.get(board) is job:
                if keep:
                    m = _memo.get(board)
                    same = m is not None and m["key"] == plan["key"] and not _expired(m, plan)
                    log_on = C.mode() == "shadow"               # the frames are held only for the observation log
                    _memo[board] = {"key": plan["key"], "ts": m["ts"] if same else time.time(),
                                    "reads": {**(m["reads"] if same else {}), **got},
                                    "fresh": {**(m["fresh"] if same else {}), **fresh} if log_on else {}}
                    _failed.pop(board, None)
                else:
                    job.unkept = got
                    _failed[board] = time.time()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs %s: the read failed: %s", board, type(exc).__name__)
        with _locks[board]:
            if _jobs.get(board) is job:
                _failed[board] = time.time()
    finally:
        with _locks[board]:
            if _jobs.get(board) is job:
                _jobs.pop(board, None)
        job.done.set()


def _take_fresh(board: str) -> dict:
    """Under the lock: the frames read since the last viewer, handed over once."""
    m = _memo.get(board)
    if m is None:
        return {}
    fresh, m["fresh"] = m["fresh"], {}
    return fresh


def _reads_for(board: str, plan: dict) -> Optional[tuple]:
    """({SYM: (read, unrounded)}, fresh), or None = another viewer's read is under way: serve the board without the
    block. Raises _Unavailable after a failed or overdue read. Only the names the memo does not hold are read."""
    want = list(dict.fromkeys(_norm(s) for s, _ in plan["rows"]))
    if not want:
        return {}, {}
    with _locks[board]:
        got = _held(board, plan, want)
        if got is not None:
            return got, _take_fresh(board)
        now = time.time()
        old = _held(board, plan, want, stale_ok=True)           # the last good reads of this very table
        if board in _failed and now - _failed[board] < FAIL_RETRY_SEC:
            if old is None:
                raise _Unavailable("a read failed a moment ago")
            return old, {}
        job = _jobs.get(board)
        if job is not None and now - job.started < FAIL_RETRY_SEC:
            return None if old is None else (old, {})
        m = _memo.get(board)
        usable = m is not None and m["key"] == plan["key"] and not _expired(m, plan)
        syms = [s for s in want if not usable or s not in m["reads"]]
        job = _jobs[board] = _Job(plan["key"], now)             # an overdue one is superseded: it can store nothing
    threading.Thread(target=_work, args=(board, job, plan, syms), name=f"rvol-obs-{board}", daemon=True).start()
    on_time = job.done.wait(READ_WAIT_SEC)
    with _locks[board]:
        got = _held(board, plan, want)
        if got is not None:
            return got, _take_fresh(board)
        if not on_time and _jobs.get(board) is job:
            _failed[board] = time.time()
            log.warning("rvol_obs %s: the read is overdue", board)
        if old is not None:
            return old, {}
        if job.unkept is not None and all(s in job.unkept for s in want):
            return job.unkept, {}
    raise _Unavailable("the read failed or is overdue")


# ---------------------------------------------------------------------------
# words and counts
# ---------------------------------------------------------------------------
def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def _reason_count_words(day: str) -> dict:
    return {"short": f"with under {EN.need_bars()} bars",
            "undated": "whose price history is waiting for a refetch",
            "stale_bars": f"whose last stored bar is not {day}",
            "partial_bar": "whose last bar was saved before the close",
            "scale_jump": f"with a one-session close move of {FAL.GLITCH_RATIO:g}× or more",
            "no_volume": f"with no volume on the {day} bar",
            "bad_average": f"with a volume missing in the {EN.vol_n()} sessions before it"}


def _counts(reads: dict) -> dict:
    ok = [r for r in reads.values() if r["state"] == EN.OK]
    reasons: dict = {}
    for r in reads.values():
        if r["state"] != EN.OK:
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    return {"listed": len(reads), "read": len(ok), "unavailable": len(reads) - len(ok),
            "settled": sum(r["settled"] for r in ok), "prior_unavailable": sum(r["prior_reason"] is not None for r in ok),
            "above": sum(r["above"] is True for r in ok), "crossed": sum(r["crossed"] is True for r in ok),
            "half_day_prior": sum(r["half_day"]["prior"] for r in ok),
            "by_reason": {k: reasons[k] for k in EN.REASONS if k in reasons}}


def _crossed(rows: list, reads: dict, raws: dict) -> list:
    by: dict = {}
    for sym, section in rows:
        if reads[sym]["crossed"] is True:
            by.setdefault(section, {}).setdefault(reads[sym]["context"], []).append(sym)
    out = []
    for section, groups in by.items():                          # sections in the table's own order
        out.append({"section": section, "groups": [
            {"context": c, "label": _group_label(c), "symbols": sorted(groups[c], key=lambda s: (-raws[s], s))}
            for c in C.CONTEXTS + (None,) if c in groups]})
    return out


def _group_label(context: Optional[str]) -> str:
    if context is None:
        return NO_CONTEXT_LABEL
    text = RR.CONTEXT_TEXT[context]
    for head in ("volume on an ", "volume on a "):
        if text.startswith(head):
            return text[len(head):]
    return text


def _intraday(reads: dict) -> dict:
    need, listed = EN.vol_n(), len(reads)
    known = [r["minute_days"] for r in reads.values() if r["minute_days"] is not None]
    full = sum(n >= need for n in known)
    tail = (f"{full} of {listed} {_plural(listed, 'name', 'names')} {_plural(full, 'has', 'have')} all {need} sessions "
            "stored." if known or not listed else "How many of them are stored could not be read.")
    return {"state": EN.UNAVAILABLE, "need": need, "full": full, "counted": len(known),
            "text": (f"Intraday relative volume: unavailable — it needs {need} stored sessions of minute bars and live "
                     f"minute bars, and these names have no live minute bars here. {tail}")}


def _lines(counts: dict, window_half: int, day: str) -> list:
    n, mult = EN.vol_n(), RR.mult_text()
    cut = f"{(1 - E.MIN_CLOSE_LOC) * 100:g}%"
    out = [(f"Relative volume = a completed session's volume ÷ the average of the {n} sessions before it, the same "
            "formula as “Vol ×” on the BNF tab. A daily bar saved before the close is not read here."),
           (f"“Crossed {mult}” = the session before was under {mult} and this one is at or over it. {mult} is the BNF "
            "tab's own volume line, a Cheetah default."),
           (f"Near the high = the close in the top {cut} of the day's range; near the low = the bottom {cut}; mixed = in "
            "between, or an unchanged close. Up or down is against the prior close. Reversal or selling context means "
            "these bar facts only; it does not say who traded."),
           (f"Same-time base = how many of the last {n} full sessions have stored minute bars for the name. The "
            "same-time comparison needs all of them, plus live minute bars.")]
    if counts["unavailable"]:
        words = _reason_count_words(day)
        out.append(f"{counts['unavailable']} of the {counts['listed']} {_plural(counts['listed'], 'name', 'names')} "
                   "could not be read: "
                   + "; ".join(f"{v} {words[k]}" for k, v in counts["by_reason"].items()) + ".")
    if window_half:
        out.append(f"The average includes {window_half} half {_plural(window_half, 'day', 'days')}, as on the BNF tab.")
    level = C.ACCEL_DELTA_MIN
    out.append("Acceleration: off. No level is set." if level is None else
               f"Acceleration: on. Marked when relative volume is up by {level:g} or more from the session before.")
    out.append("Observation log: off." if C.mode() == "off" else
               "Observation log: on. It records a crossing only when someone opens one of these boards, and only from "
               "final volume. A day with no visit leaves no record.")
    out.append("Display only. Unmeasured: no test here shows that a volume cross pays. No push, no order.")
    return out


def _events(board: str, **ctx) -> dict:
    """The one hook to the observation log. "off" never imports it."""
    if C.mode() != "shadow":
        return dict(OFF, items=[])
    try:
        from rvol_obs import log as LG
        return LG.run(board, **ctx)                 # as_of, rows=[(symbol, section)], reads, fresh; {} on a memo hit
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs %s: the observation log failed: %s", board, type(exc).__name__)
        return {"mode": "shadow", "state": "unreadable", "items": []}


def _block(board: str, plan: dict, got: dict, fresh: dict) -> dict:
    rows, as_of = plan["rows"], plan["as_of"].isoformat()
    reads = {s: got[_norm(s)][0] for s, _ in rows}
    raws = {s: got[_norm(s)][1] for s, _ in rows}
    days = RR.prior_days(plan["as_of"])
    prior, day = days[-1].isoformat(), RR.md(as_of)
    counts = _counts(reads)
    crossed = _crossed(rows, reads, raws)
    on_line = [s for sec in crossed for g in sec["groups"] for s in g["symbols"]]
    not_final = any(not reads[s]["settled"] for s in on_line)
    loose = counts["read"] - counts["settled"]
    half = frozenset(HALF_DAYS)
    return {
        "status": "ready", "v": C.VERSION, "board": board, "as_of": as_of, "prior_as_of": prior, "vol_n": EN.vol_n(),
        "threshold": EN.spike_mult(),
        "columns": {"rvol": f"Rel. volume {RR.md(prior)} → {day}", "turnover": f"$ traded {day}",
                    "context": "Volume context", "base": "Same-time base"},
        "counts": counts,
        "crossed_text": (f"Crossed {RR.mult_text()} on the {day} close" + (", not final" if not_final else "")
                         if on_line else None),
        "settle_text": (f"{day} volume is not final for {loose} of the {counts['read']} "
                        f"{_plural(counts['read'], 'name', 'names')} read. It is corrected at the next day's price "
                        "update." if loose else None),
        "crossed": crossed,
        "acceleration": {"state": "off" if C.ACCEL_DELTA_MIN is None else "on", "threshold": C.ACCEL_DELTA_MIN},
        "intraday": _intraday(reads),
        "events": _events(board, as_of=plan["as_of"], rows=rows, reads=reads, fresh=fresh),
        "lines": _lines(counts, sum(d.isoformat() in half for d in days), day),
        "reads": reads,
    }


def attach(board: str, payload: dict, *, now: Optional[datetime] = None) -> dict:
    """{**payload, "rvol": block}; the SAME object back while the board is not ready or another viewer's
    read is under way. Never raises, never mutates."""
    try:
        if board not in C.BOARDS:
            raise ValueError("unknown board")
        plan = _plan(board, payload, now)
        if plan is None:
            return payload
        ready = _reads_for(board, plan)
        if ready is None:
            return payload
        block = _block(board, plan, *ready)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs %s: %s", board, type(exc).__name__)
        block = {"status": "error", "v": C.VERSION, "board": board, "text": ERROR_TEXT}
    return {**payload, KEY: block}


def chart_reads(symbols, *, now: Optional[datetime] = None) -> dict:
    """The reads of the names on ONE stored daily chart answer (⤢ opened from an alert, 2026-12-30): the growth board's
    cut, as-of and engine, taken now and kept nowhere. {"status": "ready", "v", "as_of", "reads": {SYM: read}} or
    {"status": "error", "v", "text"}. Never raises; no memo, no thread, no observation log, no write."""
    try:
        plan = _plan("growth", {"rows": [{"symbol": _norm(s)} for s in symbols]}, now)
        if plan is None:
            raise ValueError("no names")
        reads, _, _ = _read("growth", [s for s, _ in plan["rows"]], cut=plan["cut"], as_of=plan["as_of"])
        return {"status": "ready", "v": C.VERSION, "as_of": plan["as_of"].isoformat(),
                "reads": {s: r for s, (r, _) in reads.items()}}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rvol_obs chart: %s", type(exc).__name__)
        return {"status": "error", "v": C.VERSION, "text": ERROR_TEXT}
