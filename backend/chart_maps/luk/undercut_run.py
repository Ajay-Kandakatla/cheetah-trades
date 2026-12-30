"""🥇 Luk undercut / reclaim — the runner (2026-12-30, spec luk-undercut §3.3 / §3.5, W3).

Ajay via Dot, 2026-12-30: "add undercut and reclaim alerts on the persistent Luk strong-stock watchlist … Reuse existing
engine/cohort and event path … Keep A+ criteria unchanged, no forced trades, no extra data feed."

`after_pass` runs in the cron child AFTER a good Luk pass is recorded and its lease released, on the frames that pass
already loaded. It cannot change the pass: it never sees the pass's summary or store, and it never raises. One run:
  the switch → the limits nobody built → the handle → the last status and the stored events → the Golden Cross members
  doc (only with that list in LC.LUK_UNDERCUT_COHORTS, which ships without it) → the daily EMA reads and the splits on
  file (stored data) → `undercut.read_symbol` per name with bars, `undercut.daily_under` per Golden Cross name, each in
  its own try → context, only for names with something new → insert-once events → one status doc.
Switch off → {"state": "off"}: nothing imported from the store, read, asked or written. No bar or quote request, unless
LC.LUK_UNDERCUT_GOLDEN_BARS_ON is True. The QQQ line is one GET to our own API.

TWO CLOCKS. `now` = the pass clock: it decided which bars were closed, and it decides `late`. `write_clock` is read right
before each insert: `seen_at` and `lag_sec` come from it.

`late` = an earlier read should have had it: the bar had closed and settled by the previous run of this session, or this
pass read it more than one cadence plus the settle time after it closed. Null on the daily stage.

NO HISTORY ROWS (2026-12-30, readiness note B2). The first pass that has a name's bars, before the open included, is that
name's first read (`first_read` in the status doc). A chain that had finished before it is not recorded, not now and not by
a later run: `finished_before`. A chain still open at the first read is recorded with the stages it already has. The status
doc says how many chains were left out (`before_first_read_n`).

SPLITS. A split that takes effect in this session makes every level carried over from a finished day unusable
(`undercut.WHY` split_today). When the split only becomes known after a chain was stored, that chain gets no further stage
(`split_names` in the status doc; the page says so); its stored rows stay as they are. Each event keeps `split_checked`:
False = the list of splits could not be read when it was written. A split once known stays known for the session.

Observation only: it orders nothing, tells nobody, and no A+ rule reads it. UNMEASURED.
"""
from __future__ import annotations

import logging
import os
import time as _time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps import ema_reads as ER
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS

from . import constants as LC
from . import detectors as DT
from . import undercut as U
from . import undercut_cohorts as UC
from . import undercut_store as US

log = logging.getLogger("chart_maps.luk.undercut_run")

ET = ZoneInfo("America/New_York")
LIMITS = ("LUK_UNDERCUT_TOLERANCE_PCT", "LUK_UNDERCUT_MIN_DEPTH_PCT", "LUK_UNDERCUT_MAX_BARS", "LUK_UNDERCUT_REARM",
          "LUK_UNDERCUT_COOLDOWN_SEC")
KNOWN = (UC.LUK_PASS, UC.GOLDEN)
SCALED_KINDS = U.EMA_KINDS + (U.PDL,)                           # levels carried over from a finished day
QQQ_PATH = "/market/index-intraday"
QQQ_LATE = "not read at that time"
NO_STORE = "no store"
STORED_UNREAD = "the stored events could not be read"


def unbuilt() -> list:
    """The limits that are set although no such rule exists. A set constant is never silently ignored."""
    return [n for n in LIMITS if getattr(LC, n) is not None]


def _problem() -> Optional[str]:
    names = unbuilt()
    if names:
        return "; ".join(f"{n} is set, but no such rule is built" for n in names)
    unknown = [k for k in LC.LUK_UNDERCUT_COHORTS if k not in KNOWN]
    return f"unknown cohort: {unknown[0]!r}" if unknown else None


# ── clocks ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _bar_close(bar_t: str) -> datetime:
    return datetime.strptime(bar_t, "%Y-%m-%d %H:%M").replace(tzinfo=ET).astimezone(timezone.utc)


def is_late(bar_close: datetime, pass_at: datetime, prev_at: Optional[datetime]) -> bool:
    """`prev_at` = the previous run of the SAME session, None when there was none. Aware datetimes."""
    settle = timedelta(seconds=GC.BAR_SETTLE_SEC)
    if prev_at is not None and bar_close + settle <= prev_at:
        return True
    return pass_at - bar_close > timedelta(seconds=GC.PASS_CADENCE_SEC) + settle


def finished_before(events: list, close_at: datetime, first_at: datetime) -> bool:
    """Had this chain finished before its name's first read? `events` = every stage of one (name, level) with nothing on
    file. A chain ends with its 5-minute verdict, else with the session's close. "Before" is `is_late` against the first read:
    a verdict that read is on time for belongs to it."""
    end = next((_bar_close(ev["bar_t"]) for ev in events if ev["stage"] in (U.CONFIRM, U.UNCONFIRMED)), close_at)
    return is_late(end, first_at, None)


# ── context, each source soft ──────────────────────────────────────────────────────────────────────────────────
def _no_qqq(why: str) -> dict:
    return {"state": "unavailable", "bar_t": None, "close": None, "vwap": None, "side": None, "why": why}


def qqq_read(session_iso: str, *, get: Optional[Callable] = None) -> dict:
    """The last completed QQQ 5-minute close against its 09:30 VWAP, off our own API's memory (the page header's numbers
    and its cent rule). Anything but a good answer for this session is "unavailable" with its reason."""
    from supply_demand.index_ema import _cents
    base = os.getenv("INTERNAL_API_BASE", "http://api:8000")
    try:
        if get is None:
            import requests
            get = requests.get
        r = get(f"{base}{QQQ_PATH}", headers={"X-User-Email": "cron@internal"}, timeout=LC.LUK_UNDERCUT_QQQ_TIMEOUT_SEC)
        if r.status_code != 200:
            return _no_qqq(f"HTTP {r.status_code}")
        data = r.json() or {}
        if ((data.get("session") or {}).get("date")) != session_iso:
            return _no_qqq("another session")
        m5 = ((data.get("rows") or {}).get("QQQ") or {}).get("m5") or {}
        if not m5.get("ok"):
            return _no_qqq(str(m5.get("reason") or "no 5-minute bar"))
        close, vwap = _cents((m5.get("closes") or [None])[-1]), _cents(m5.get("vwap"))
        if close is None or vwap is None:
            return _no_qqq("no close or no VWAP in it")
        bar_t = datetime.fromtimestamp(m5["bar_ms"] / 1000, tz=ET).strftime("%H:%M")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: QQQ not read: %s", type(exc).__name__)
        return _no_qqq(type(exc).__name__)
    return {"state": "ok", "bar_t": bar_t, "close": close, "vwap": vwap,
            "side": ER.ABOVE if close > vwap else (ER.BELOW if close < vwap else ER.AT), "why": None}


def _rotation() -> Optional[dict]:
    from sepa import context_refresh as CX
    return (CX.load_doc(CX.ROTATION_ID) or {}).get("payload")


def sectors(symbols, *, companies_fn: Optional[Callable] = None, rotation_fn: Optional[Callable] = None) -> dict:
    """{SYM: {"name", "industry", "heat"}} off the company cache and the saved rotation doc: no fetch. Unknown = None."""
    from rotation import heat as RH
    names = list(symbols)
    try:
        if companies_fn is None:
            from companies.store import get_many_cached as companies_fn
        comp = companies_fn(names) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: company labels not read: %s", type(exc).__name__)
        comp = {}
    try:
        index = RH.build_index((rotation_fn or _rotation)())
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: sector heat not read: %s", type(exc).__name__)
        index = {}
    out = {}
    for sym in names:
        c = comp.get(sym) or {}
        sector, industry = c.get("sector") or None, c.get("industry") or None
        h = RH.read(sym, index, sector=sector, industry=industry) if (sector or industry) else None
        out[sym] = {"name": sector, "industry": industry,
                    "heat": h and {"tone": h["tone"], "grain": h["grain"], "group": h["group"],
                                   "rel_pct": h[RH.HEAT_KEY], "window": h["heat_window"],
                                   "as_of": str(h["as_of"])[:10] if h["as_of"] else None}}
    return out


def _slopes(read) -> dict:
    """The daily read's slope words, as of the session it was made for."""
    ok = bool(read) and read.get("state") == "ok"
    rows = {r["span"]: r for r in read["emas"]} if ok else {}
    return {"slopes": {str(n): {"word": (rows.get(n) or {}).get("slope") or ER.UNKNOWN,
                                "chg_pct": (rows.get(n) or {}).get("chg_pct")} for n in ER.EMA_READ_SPANS},
            "slopes_as_of": str(read["as_of"])[:10] if ok else None, "slopes_lookback": ER.EMA_READ_LOOKBACK}


# ── the stored reads ───────────────────────────────────────────────────────────────────────────────────────────
def _daily_reads(names: list, day, reads_fn: Callable, errors: list) -> dict:
    """{SYM: the daily EMA read as of the session BEFORE `day`}. `now` is always `day` 09:30: after the close the same
    call would answer with `day`'s own close. A chunk that fails is unknown for its names."""
    from daytrading.data import ET_RTH_OPEN
    at = datetime.combine(day, ET_RTH_OPEN, tzinfo=ET)
    out: dict = {}
    for i in range(0, len(names), ER.EMA_READS_MAX_SYMBOLS):
        try:
            got = reads_fn(names[i:i + ER.EMA_READS_MAX_SYMBOLS], now=at) or {}
            out.update({s: (r or {}).get(ER.DAILY) for s, r in (got.get("reads") or {}).items()})
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: daily EMA reads failed: %s", type(exc).__name__)
            errors.append("ema_reads")
    return out


def stored_splits(names: list) -> dict:
    """{SYM: rows} from the stored split list (`si_share_basis.splits.rows`): one find, no fetch, no write. The same answer
    as the short-term build's `load_splits`, read through the shared store handle because no live module may import that
    package. A name with no rows is an absent key. Raises when the store cannot be read (= not checked)."""
    from short_interest.share_basis import SB_COLL
    syms = sorted({str(s or "").strip().upper() for s in names or [] if s})
    if not syms:
        return {}
    c = GS._coll(SB_COLL)
    if c is None:
        raise RuntimeError(NO_STORE)
    out = {}
    for d in c.find({"_id": {"$in": syms}}, {"_id": 1, "splits.rows": 1}):
        sp = d.get("splits") if isinstance(d.get("splits"), dict) else {}
        rows = [dict(r) for r in sp.get("rows") or [] if isinstance(r, dict)]
        if rows:
            out[str(d.get("_id") or "").upper()] = rows
    return out


def _splits_today(names: list, iso: str, splits_fn: Optional[Callable]) -> tuple:
    """(names with a split that takes effect in this session, was the list read)."""
    try:
        got = (splits_fn or stored_splits)(names)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: splits not read: %s", type(exc).__name__)
        got = None
    if got is None:
        return set(), False
    return {s for s, rows in got.items()
            if any(str((r or {}).get("execution_date") or "")[:10] == iso for r in rows or [])}, True


def _golden(c, session, iso: str, now: datetime, *, members_fn: Callable, dry: bool, errors: list) -> tuple:
    """(members doc | None, error | None). A failed build keeps the session's older doc and is tried again next run."""
    doc = US.read_members(c, iso)
    if not UC.needs_build(doc, now):
        return doc, None
    try:
        new = members_fn(session)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: Golden Cross board not built: %s", type(exc).__name__)
        return doc, type(exc).__name__
    if not dry and not US.write_members(c, new):
        errors.append("members_write")
    return new, None


def _last_rth(F, close_et) -> Optional[str]:
    """The close stamp of the name's newest closed regular-session minute, None before the first one."""
    fr = DT._frame(F, DT.ONE)
    return max((fr.t[i] for i in DT._today_rth(fr) if DT._tod(fr.t[i]) <= close_et), default=None)


def _kind_counts(names: list, results: dict) -> dict:
    out = {k: {"read_n": 0, "unavailable": {}, "under_since_open_n": 0} for k in U.KINDS}
    for sym in names:
        for kind, r in results[sym]["kinds"].items():
            if r["read"]:
                out[kind]["read_n"] += 1
            else:
                out[kind]["unavailable"][r["why"]] = out[kind]["unavailable"].get(r["why"], 0) + 1
            out[kind]["under_since_open_n"] += int(r["under_since_open"])
    return out


# ── the status doc ─────────────────────────────────────────────────────────────────────────────────────────────
def _status(iso: str, now: datetime, prev: Optional[dict], **over) -> dict:
    keep = prev or {}
    return {"_id": US.STATUS_ID, "rec": "status", "schema": 1, "date": iso, "at": now, "written_at": None,
            "state": "ok", "error": None, "bars_through": None, "split_checked": None,
            "split_names": list(keep.get("split_names") or []), "cohorts": {},
            "last_read": dict(keep.get("last_read") or {}), "first_read": dict(keep.get("first_read") or {}),
            "before_first_read_n": 0, "extra_bars": None,
            "new": {s: 0 for s in U.STAGES + (U.DAILY_STAGE,)}, "write_failed_n": 0, "read_errors": [], "wall_ms": 0,
            **over}


def after_pass(now, session, *, frames, facts, asked_n, load_day, budget_left, dry: bool = False, coll=None,
               write_clock: Optional[Callable] = None, reads_fn: Optional[Callable] = None,
               splits_fn: Optional[Callable] = None, members_fn: Optional[Callable] = None,
               qqq_fn: Optional[Callable] = None, sectors_fn: Optional[Callable] = None) -> dict:
    """One run after one Luk pass. -> the status doc it wrote; a dry run writes nothing and adds `would_write`; {"state":
    "off"} with the switch off. Never raises: a fault is a status with `state` "error"."""
    if not LC.LUK_UNDERCUT_ON:
        return {"state": "off"}
    t0 = _time.monotonic()
    clock = write_clock or (lambda: datetime.now(timezone.utc))
    now = GS._utc(now)
    iso = GS._iso(session)[:10]
    c, prev = None, None
    problem = _problem()
    try:
        c = coll if coll is not None else US.handle()
        if c is None:
            return _status(iso, now, None, state="error", error=problem or NO_STORE)
        last = US.read_status(c)
        prev = last if (last or {}).get("date") == iso else None
        if problem:
            raise _Refused(problem)
        out = _read(c, now, session, iso, prev, frames=frames or {}, facts=facts or {}, asked_n=asked_n, load_day=load_day,
                    budget_left=budget_left, dry=dry, clock=clock, reads_fn=reads_fn or ER.reads_for, splits_fn=splits_fn,
                    members_fn=members_fn or UC.golden_members, qqq_fn=qqq_fn or qqq_read, sectors_fn=sectors_fn or sectors)
    except Exception as exc:                                    # noqa: BLE001
        why = str(exc) if isinstance(exc, _Refused) else type(exc).__name__
        log.warning("luk undercut: run failed: %s", why)
        out = _status(iso, now, prev, state="error", error=why)
    out["wall_ms"] = int((_time.monotonic() - t0) * 1000)
    if not dry and c is not None:
        try:
            out["written_at"] = GS._utc(clock())
            US.write_status(c, out)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: status not written: %s", type(exc).__name__)
    return out


class _Refused(Exception):
    """A run that must not record anything, with the words for the status doc."""


def _read(c, now, session, iso, prev, *, frames, facts, asked_n, load_day, budget_left, dry, clock, reads_fn, splits_fn,
          members_fn, qqq_fn, sectors_fn) -> dict:
    from catalysts.medical.reaction import prev_market_day, rth_close_time
    d1 = prev_market_day(session)
    d2 = prev_market_day(d1)
    iso1, iso2 = d1.isoformat(), d2.isoformat()
    close0, close1 = rth_close_time(session), rth_close_time(d1)
    if not dry:
        US.ensure_index(c)
    on_file, on_file_d1 = US.stored(c, iso), US.stored(c, iso1)
    if on_file is None or on_file_d1 is None:
        raise _Refused(STORED_UNREAD)
    errors: list = []

    # who: the pass's OWN frames make a Luk name; frames loaded below for Golden Cross names never do
    frames = {s: F for s, F in frames.items() if F is not None}
    by_key: dict = {}
    members, members_error = None, None
    for key in LC.LUK_UNDERCUT_COHORTS:
        if key == UC.GOLDEN:
            members, members_error = _golden(c, session, iso, now, members_fn=members_fn, dry=dry, errors=errors)
        by_key[key] = UC.cohort(key, frames=frames, members=members)
    tags = UC.tags(by_key)
    golden = by_key.get(UC.GOLDEN) or []
    extra, extra_stats = {}, None
    try:
        extra, extra_stats = UC.extra_frames([s for s in golden if s not in frames], session, now, load_day=load_day,
                                             budget_sec=budget_left)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: Golden Cross bars not loaded: %s", type(exc).__name__)
        errors.append("golden_bars")
    have = {s: F for s, F in {**extra, **frames}.items() if s in tags}

    # the regular session has started once one name has a closed regular minute
    through = None
    for sym, F in have.items():
        try:
            through = max(filter(None, (through, _last_rth(F, close0))), default=None)
        except Exception as exc:                                # noqa: BLE001 - its own read below names it
            log.debug("luk undercut: last minute of %s not read: %s", sym, type(exc).__name__)

    intraday = list(have) if through else []
    reads1 = _daily_reads(list(dict.fromkeys(intraday + golden)), session, reads_fn, errors)
    reads2 = _daily_reads(golden, d1, reads_fn, errors)
    split_now, split_checked = _splits_today(sorted(set(tags) | set(on_file)), iso, splits_fn)
    split_names = sorted(split_now | set((prev or {}).get("split_names") or []))

    new: list = []                                              # (SYM, day, partial event)
    results: dict = {}
    first_read = {s: GS._utc(t) for s, t in ((prev or {}).get("first_read") or {}).items()}
    if not through:
        first_read = {**{s: now for s in have}, **first_read}
    close_at, before_n = datetime.combine(session, close0, tzinfo=ET), 0
    for sym in intraday:
        split = sym in split_names
        chain = {k: v for k, v in (on_file.get(sym) or {}).items() if not (split and k in SCALED_KINDS)}
        try:
            results[sym] = U.read_symbol(have[sym], facts.get(sym), reads1.get(sym), iso, iso1, close0, split_today=split,
                                         stored=chain)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: %s not read: %s", sym, type(exc).__name__)
            errors.append(f"read:{sym}")
            continue
        first_at, chains = first_read.setdefault(sym, now), {}
        for ev in results[sym]["events"]:
            chains.setdefault(ev["kind"], []).append(ev)
        for kind, evs in chains.items():
            if not (on_file.get(sym) or {}).get(kind) and finished_before(evs, close_at, first_at):
                before_n += 1
            else:
                new += [(sym, iso, ev) for ev in evs]
    sides, daily_unread, daily_n = {}, {}, 0
    for sym in golden:
        try:
            got = U.daily_under(reads1.get(sym), reads2.get(sym), iso1, iso2, close1)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: %s daily read failed: %s", sym, type(exc).__name__)
            errors.append(f"daily:{sym}")
            continue
        if got["sides"]:
            sides[sym] = got["sides"]
        if got["why"]:
            daily_unread[got["why"]] = daily_unread.get(got["why"], 0) + 1
        else:
            daily_n += 1
        old = on_file_d1.get(sym) or {}
        new += [(sym, iso1, ev) for ev in got["events"] if not (old.get(ev["kind"]) or {}).get(U.DAILY_STAGE)]

    out = _status(iso, now, prev, bars_through=through, split_checked=split_checked, split_names=split_names,
                  first_read=first_read, before_first_read_n=before_n, extra_bars=extra_stats, read_errors=errors)
    docs = _docs(new, now, GS._utc(prev["at"]) if prev else None, tags=tags, reads=reads1, split_checked=split_checked,
                 iso=iso, qqq_fn=qqq_fn, sectors_fn=sectors_fn, errors=errors)
    if dry:
        out["would_write"] = [d["_id"] for d in docs]
    for doc in () if dry else docs:
        seen = GS._utc(clock())
        doc.update(seen_at=seen.astimezone(ET).isoformat(timespec="seconds"),
                   lag_sec=int((seen - _bar_close(doc["bar_t"])).total_seconds()), at=seen)
        got = US.claim(c, doc["_id"], doc)
        if got is None:
            out["write_failed_n"] += 1                          # not on file: the next run finds it again
        else:
            out["new"][doc["stage"]] += int(got)

    hhmm = now.astimezone(ET).strftime("%H:%M")
    out["last_read"].update({s: hhmm for s in results})
    for key, names in by_key.items():
        read = [s for s in names if s in results]
        row = {"state": "ok", "error": None, "n": len(names), "names_read": read,
               "kinds": _kind_counts(read, results) if through else {}}
        if key == UC.LUK_PASS:
            row["asked_n"] = asked_n
        else:
            row.update(state="error" if members_error else "ok", error=members_error, n=len(names) if members else None,
                       daily_read_n=daily_n, daily_unavailable=daily_unread, sides=sides)
        out["cohorts"][key] = row
    return out


def _docs(new: list, now: datetime, prev_at: Optional[datetime], *, tags: dict, reads: dict, split_checked: bool, iso: str,
          qqq_fn: Callable, sectors_fn: Callable, errors: list) -> list:
    """The event docs, all but the write clock's three keys. Context is asked for only when there is something new, and QQQ
    only for a bar this run read on time: an older bar would get a QQQ line of another moment."""
    if not new:
        return []
    late = [None if ev["stage"] == U.DAILY_STAGE else is_late(_bar_close(ev["bar_t"]), now, prev_at) for _s, _d, ev in new]
    try:
        about = sectors_fn(sorted({s for s, _d, _ev in new})) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: sectors failed: %s", type(exc).__name__)
        errors.append("sectors")
        about = {}
    qqq = None
    if False in late:
        try:
            qqq = qqq_fn(iso)
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk undercut: QQQ failed: %s", type(exc).__name__)
            errors.append("qqq")
            qqq = _no_qqq(type(exc).__name__)
    pass_at = now.astimezone(ET).isoformat(timespec="seconds")
    out = []
    for (sym, day, ev), is_l in zip(new, late):
        context = {**_slopes(reads.get(sym)), "sector": about.get(sym) or {"name": None, "industry": None, "heat": None},
                   "qqq": None if is_l is None else (_no_qqq(QQQ_LATE) if is_l else qqq)}
        out.append({"_id": U.event_id(day, sym, ev["kind"], ev["stage"]), "rec": US.EVENT, "schema": 1, "date": day,
                    "symbol": sym, "cohorts": tags[sym], **ev, "split_checked": split_checked, "pass_at": pass_at,
                    "seen_at": None, "lag_sec": None, "late": is_l, "context": context})
    return out


__all__ = ["unbuilt", "is_late", "finished_before", "qqq_read", "sectors", "after_pass"]
