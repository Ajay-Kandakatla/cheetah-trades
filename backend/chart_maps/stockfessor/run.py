"""🎓 Stock Fessor — the 5-minute day-2 pass (SPEC stockfessor rev 5 §3.1 / §3.4 `run.py` / §3.5 ring, WP-3 sf-pass,
2026-12-13). SHADOW ONLY: nothing here rings a phone, imports a push module, trades, or reads a GG cohort doc.

Its OWN crontab line (HIS install, Q12 default) — `python -m market_hours.gate chart_maps.stockfessor.run --cron` — so a
GG pause never stops 🎓. No gajjala/run.py hook. Template: chart_maps/gg_tags/runner.py, minus the GG lease and GG reads.

One pass:
  0. rules.enabled() False → "off"; outside in_window → "closed"; session = tab.session_for(now) = day 2;
     day1 = KL.prev_market_day(session).
  1. lease: store.lease(db).claim_lease(now, ST.LEASE_ON_DEMAND) — held → "busy", NOTHING written.
  2. the list: Deps.list_for(day1) → (False, None) list_fault · (True, None) / not complete → no_list — ONE pass doc,
     no day doc, no fetch.
  3. per runner, list order: no stored facts this session → setup.holds_bar(row); not held → a `not_held` day doc (no
     fetch); held → facts.splits_since (fault → split_unchecked, retried; split → final `split`) → facts.facts_for (why →
     that quiet reason; "no_daily" retried). Stored ONCE: run, facts, holds, qualifies = held, no split, a Day1.
  3b. his float filter (Ajay 2026-12-14: "Yes make it hard filter please"; his S3 [3:40] "float under 20 million") —
     BEFORE any minute read, EVERY pass: ONE Deps.float_for read (stored reads only) for every qualifying name the
     filter holds no figure for. A Yahoo FLOAT figure at or over SFR.SF_FLOAT_MAX → qualifies False, why `float_over`
     (final for the session: no minute read, no trigger, no ring). A figure under the cap (float, or shares out — the
     float is never above it) keeps the card and is not asked again. UNKNOWN (nothing on file, a suspect or expired
     figure, shares out at or over the cap) keeps the card and is asked again next pass. A read FAULT (the batch, or one
     name) disqualifies nobody: `float:{Type}` / `float:{SYM}:{Type}` in faults, float_state "fault", asked again.
  4. qualifying, not final → cut at SFR.SF_MAX_NAMES (the rest `over_limit`) → ONE minute load each → GB.build_frames
     (5m) → setup.read → triggered with an entry → ledger.walks on the SAME minute list; ONE SPY read per pass (zero when
     no name loads) — display only.
  5. the day doc: read, walks, spx, tile; the FIRST triggered with an entry → store.ring_once (the SHADOW ring, never
     sent).
  6. 🏁 catch-up: the last SFR.SF_GRADE_LOOKBACK_SESSIONS sessions' triggered rows with a non-final walk → the completed
     day's minute list → ledger.walks again.
Every non-dry pass that holds the lease writes exactly ONE pass doc (PASS_KEYS) in a `finally`, faults listed.
`--dry-run`: no lease, no write of any kind; with no stored list the list is built in memory (Deps.build_list(day1,
dry=True, fetch_types=GG's STORED type map, read-only)); minute reads go through the read-only loaders
(dt_data._mongo_get_day / _fetch_massive_minute — nothing cached).
Exception text and URLs are never logged — type names only.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import math
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps import drop10_tab
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.stockfessor import facts as SFF
from chart_maps.stockfessor import ledger as SFL
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup
from chart_maps.stockfessor import store
from daytrading import data as dt_data
from sepa import prices
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.stockfessor.run")
ET = ZoneInfo("America/New_York")

RETRY_WHY = ("split_unchecked",)                  # facts read again next pass (§3.4: a split fault; + a "no_daily" day 1)
FLOAT_OVER_WHY = "float_over"            # Ajay 2026-12-14: "Yes make it hard filter please" — a float FIGURE at or over SFR.SF_FLOAT_MAX (his S3 [3:40] "float under 20 million"); FINAL for the session
FLOAT_STATES = ("ok", "fault")           # the day doc's `float_state` — APPEND only. ok: the filter's read answered for this name (a figure, or unknown). fault: the read raised — asked again next pass
FLOAT_OK, FLOAT_FAULT = FLOAT_STATES
QUIET_OF_DAY1_WHY = {"no_daily": "no_facts", "as_of": "no_facts", "bars_disagree": "bars_disagree"}


# ── dependencies (real by default; tests and --dry-run swap them) ─────────────────────────────────────────────────────
def _list_for(day1):
    from chart_maps.stockfessor import nightly
    return nightly.list_for(day1)


def _build_list(day1, dry=True, **kw):
    """nightly.build's DOC (its {state, doc, fetches} wrapper unwrapped) — None when the build made no doc."""
    from chart_maps.stockfessor import nightly
    got = nightly.build(day1, dry=dry, **kw)
    return got.get("doc") if isinstance(got, dict) else None


def _gg_stored_types():
    """GG's STORED instrument-type map, read-only, in fetch_type_map's shape (types, complete, calls=0) — the dry
    build's types (§3.4); never a fetch, never a write."""
    doc = ST.default().types_map() or {}
    types = {p[0]: p[1] for p in doc.get("pairs") or [] if isinstance(p, (list, tuple)) and len(p) == 2}
    return types, bool(doc.get("complete")) and bool(types), 0


def _dry_minutes(sym, day, include_premarket=True, **_kw):
    """Read-only twin of data.load_intraday: a completed day from the 1-minute cache (`_mongo_get_day`), else ONE
    `_fetch_massive_minute` — nothing is ever cached. Same session filter."""
    df = None
    if day < datetime.now(ET).date():
        df = dt_data._mongo_get_day(sym, day)
    if df is None or getattr(df, "empty", True):
        df = dt_data._fetch_massive_minute(sym, day, day)
    if df is None or getattr(df, "empty", True):
        return None
    return dt_data._filter_sessions(df, include_premarket, False)


@dataclass
class Deps:
    clock: Callable = time.monotonic
    list_for: Callable = _list_for                         # (day1) → (ok, doc | None) — nightly.list_for
    build_list: Callable = _build_list                     # (day1, dry=True, fetch_types=…) → doc — nightly.build (dry only)
    types: Callable = _gg_stored_types                     # () → (types, complete, calls) — dry build only
    split_fetch: Callable = drop10_tab.fetch_splits_strict  # (sym, since_iso) → [split] — RAISES on a fault
    daily: Callable = prices.closed_daily_frame            # (sym, now=, period=, use_cache=) → DataFrame | None
    minutes: Callable = dt_data.load_intraday              # (sym, day, include_premarket=) → DataFrame | None
    float_for: Callable = SFF.float_for                    # (names, session, now) → {SYM: {"shares", "src"} | None}; RAISES on a fault — the float filter's input


def _dry_deps() -> Deps:
    return Deps(minutes=_dry_minutes)


def _observe_deps() -> Deps:
    """The --cron pass's deps (observation lane, 2026-12-24). `dt_data.load_intraday` stores completed days in the
    SHARED 1-minute cache during the 🏁 catch-up; the observation lane writes only its own four collections
    (stockfessor_runners / _days / _pass / _state), so its minute reads go through the read-only `_dry_minutes`."""
    return Deps(minutes=_dry_minutes)


def _real_db():
    from portfolio.store import _get_db
    return _get_db()


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _utc(now) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)


def _iso(d) -> str:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else str(d)[:10]


def _r(v, n=3) -> float:
    v = float(v or 0.0)
    return round(v, n) if math.isfinite(v) else 0.0


def _t(s: str) -> dtime:
    return dtime.fromisoformat(s)


def _is_market_day(d: date) -> bool:
    from catalysts.medical.reaction import is_market_day
    return bool(is_market_day(d))


def in_window(now) -> bool:
    """A market day (catalysts.medical.reaction.is_market_day) and SFR.SF_PASS_OPEN_ET ≤ ET clock ≤
    SFR.SF_PASS_CLOSE_ET."""
    et = _utc(now).astimezone(ET)
    if not _is_market_day(et.date()):
        return False
    return _t(SFR.SF_PASS_OPEN_ET) <= et.time().replace(microsecond=0) <= _t(SFR.SF_PASS_CLOSE_ET)


def _record_from() -> Optional[str]:
    """SFR.SF_RECORD_FROM as an ISO date, or None while it is not a date (no 🏁 session is graded before it)."""
    try:
        return date.fromisoformat(str(SFR.SF_RECORD_FROM)[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def _day1_of(facts: dict):
    """setup.Day1 back from the stored facts (its own fields only), or None."""
    if not isinstance(facts, dict):
        return None
    try:
        names = [f.name for f in dataclasses.fields(setup.Day1)]
        if not all(n in facts for n in names):
            return None
        return setup.Day1(**{n: facts[n] for n in names})
    except Exception:                                           # noqa: BLE001
        return None


def _jsonable(v):
    """Datetimes / dates / tuples / Fractions → plain BSON-friendly values (a stored doc never holds a dataclass)."""
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, datetime):
        return _utc(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (str, int, bool)) or v is None:
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    try:
        return float(v)
    except (TypeError, ValueError):
        return str(v)


def _walks_final(doc: dict) -> bool:
    w = doc.get("walks")
    if not isinstance(w, dict) or not w:
        return True
    return all(isinstance(x, dict) and x.get("final") for x in w.values())


def _entry(rd) -> tuple:
    rd = rd if isinstance(rd, dict) else {}
    px, t = rd.get("entry_px"), rd.get("entry_t")
    return (px, t) if px is not None and t is not None else (None, None)


def _done(doc: dict) -> bool:
    """No minute read needed: a final read with every walk final, or a triggered read with an entry and final walks."""
    rd = doc.get("read") if isinstance(doc.get("read"), dict) else None
    if rd is None:
        return False
    stt = rd.get("state")
    if stt in setup.FINAL:
        return _walks_final(doc)
    if stt == "triggered" and _entry(rd)[0] is not None:
        return _walks_final(doc) and bool(doc.get("walks"))
    return False


def _aware_at(t) -> Optional[datetime]:
    if isinstance(t, datetime):
        return _utc(t)
    if isinstance(t, str):
        try:
            return _utc(datetime.fromisoformat(t))
        except ValueError:
            return None
    return None


def _cut_bars(bars1: list, now: datetime) -> list:
    """Only minutes that have CLOSED by `now` (start + 1 min ≤ now) — a dry --now replay never sees the future."""
    return [b for b in bars1 if _utc(b[0]) + timedelta(minutes=1) <= now]


def _spx_block(spx: Optional[dict], ref: Optional[datetime]) -> Optional[dict]:
    """{"prev_close", "px", "t", "pct"} — SPY's last regular-hours minute close at/before `ref`. Display only."""
    if not isinstance(spx, dict):
        return None
    prev = spx.get("prev_close")
    bars = [b for b in spx.get("bars1") or [] if ref is None or _utc(b[0]) <= ref]
    if not bars or not prev:
        return {"prev_close": prev, "px": None, "t": None, "pct": None}
    last = bars[-1]
    return {"prev_close": prev, "px": last[4], "t": _utc(last[0]), "pct": (last[4] / prev - 1.0) * 100.0}


def _blank_day(siso: str, day1: date, row: dict, now: datetime) -> dict:
    sym = str(row.get("symbol") or "").upper()
    return {"_id": store.day_id(siso, sym), "session": siso, "symbol": sym, "day1": _iso(day1), "run": _jsonable(row),
            "facts": None, "holds": None, "qualifies": False, "float": None, "float_state": None, "split": None, "why": None, "read": None,
            "walks": None, "spx": None, "tile": None, "updated_at": now, "v": SFR.SF_VERSION}


# ── the pass ─────────────────────────────────────────────────────────────────────────────────────────────────────
def run_pass(now, *, db, deps: Deps, dry: bool = False, symbols: Optional[list] = None) -> dict:
    """One pass (module docstring 0–6). Returns the pass doc (PASS_KEYS) on a claimed / dry run, else
    {"state": off | closed | busy | no_db}."""
    return _run(now, db=db, deps=deps, dry=dry, symbols=symbols)


def _run(now, *, db, deps: Deps, dry: bool = False, symbols: Optional[list] = None,
         sink: Optional[list] = None) -> dict:
    """run_pass + `sink` (dry CLI only): the read day docs appended for the printout."""
    deps = deps or Deps()
    if not SFR.enabled():
        return {"state": "off"}
    now = _utc(now).astimezone(timezone.utc)
    if not in_window(now):
        return {"state": "closed"}
    session, _is_today, _ = GT.session_for(now)
    if db is None:
        db = _real_db()
    if db is None:
        return {"state": "no_db"}
    t0 = deps.clock()
    if dry:
        out = _new_pass(now, session)
        try:
            _claimed(db, now, session, deps, symbols, t0, out, dry=True, sink=sink)
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append(f"pass:{type(exc).__name__}")
            log.warning("stockfessor: dry pass raised %s", type(exc).__name__)
        out["wall_s"] = _r(deps.clock() - t0)
        return out
    lease = store.lease(db)
    claim = lease.claim_lease(now, ST.LEASE_ON_DEMAND)
    if not claim:
        log.info("stockfessor: lease %s — busy", getattr(claim, "why", "held"))
        return {"state": "busy"}
    out = _new_pass(now, session)
    try:
        _claimed(db, now, session, deps, symbols, t0, out, dry=False)
    except Exception as exc:                                    # noqa: BLE001
        out["faults"].append(f"pass:{type(exc).__name__}")
        log.warning("stockfessor: pass raised %s", type(exc).__name__)
    finally:
        out["wall_s"] = _r(deps.clock() - t0)
        try:
            store.write_pass(db, out)
        except Exception as exc:                                # noqa: BLE001
            log.warning("stockfessor: pass doc write failed: %s", type(exc).__name__)
        lease.release_lease(now + timedelta(seconds=max(0.0, deps.clock() - t0)), claim.token)
    return out


def _new_pass(now: datetime, session: date) -> dict:
    siso = _iso(session)
    return {"_id": f"{siso}|{now.astimezone(ET).strftime('%H:%M:%S')}", "at": now, "session": siso,
            "day1": _iso(KL.prev_market_day(session)), "state": PASS_OK, "n_runners": 0, "n_held": 0, "names": 0,
            "over_limit": 0, "facts": {"new": 0, "daily": 0, "split": 0, "float": 0, "float_over": 0, "float_unknown": 0},
            "bars": {"loaded": 0, "no_bars": 0, "failed": 0},
            "states": {}, "graded": 0, "faults": [], "wall_s": 0.0}


PASS_OK, PASS_NO_LIST, PASS_LIST_FAULT, PASS_BUDGET_CUT = store.PASS_STATES[:4]


def _the_list(day1: date, deps: Deps, dry: bool) -> tuple:
    """(state, rows). list fault → (list_fault, []); none / incomplete → (no_list, []); a dry pass with no usable
    stored list builds it in memory through Deps.build_list(day1, dry=True, fetch_types=Deps.types)."""
    try:
        ok, doc = deps.list_for(day1)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: runner list read failed: %s", type(exc).__name__)
        ok, doc = False, None
    if not ok:
        return PASS_LIST_FAULT, []
    usable = isinstance(doc, dict) and doc.get("complete") is True and isinstance(doc.get("rows"), list)
    if not usable and dry:
        try:
            doc = deps.build_list(day1, dry=True, fetch_types=deps.types)
        except Exception as exc:                                # noqa: BLE001
            log.warning("stockfessor: dry list build failed: %s", type(exc).__name__)
            doc = None
        usable = isinstance(doc, dict) and doc.get("complete") is True and isinstance(doc.get("rows"), list)
    if not usable:
        return PASS_NO_LIST, []
    return PASS_OK, [r for r in doc["rows"] if isinstance(r, dict) and isinstance(r.get("symbol"), str)]


def _claimed(db, now, session, deps: Deps, symbols, t0, out: dict, *, dry: bool, sink: Optional[list] = None) -> None:
    siso = _iso(session)
    day1 = KL.prev_market_day(session)
    if not dry:
        store.ensure_indexes(db)
    state, rows = _the_list(day1, deps, dry)
    out["state"] = state
    if state != PASS_OK:
        return
    if symbols:
        want = {str(s).strip().upper() for s in symbols if str(s).strip()}
        rows = [r for r in rows if r["symbol"].upper() in want]
    out["n_runners"] = len(rows)
    existing = store.days_for(session, [r["symbol"] for r in rows], db=db)
    if existing is None:
        out["faults"].append("days_read")
        return
    docs = {str(d.get("symbol") or "").upper(): d for d in existing}
    write = (lambda d: None) if dry else (lambda d: store.write_day(db, d))

    # 3. facts — once per (session, SYM)
    for row in rows:
        sym = row["symbol"].upper()
        doc = docs.get(sym)
        if not _needs_facts(doc):
            continue
        try:
            doc = _facts_step(sym, row, doc, siso, session, day1, now, deps, out)
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append(f"facts:{sym}:{type(exc).__name__}")
            log.warning("stockfessor: facts %s failed: %s", sym, type(exc).__name__)
            continue
        docs[sym] = doc
    # 3b. his float filter — ONE read for every qualifying name the filter holds no figure for, list order
    need = list(dict.fromkeys(r["symbol"].upper() for r in rows if _needs_float(docs.get(r["symbol"].upper()))))
    if need:
        _float_step(need, docs, session, now, deps, out)
        if sink is not None:
            sink.extend(docs[s] for s in need if docs[s].get("why") == FLOAT_OVER_WHY)
    for row in rows:
        sym = row["symbol"].upper()
        d = docs.get(sym)
        if isinstance(d, dict) and (d.get("holds") or {}).get(SFR.SF_HOLD_RULE):
            out["n_held"] += 1
        if isinstance(d, dict) and d.get("_dirty"):
            d.pop("_dirty", None)
            _write_soft(write, d, out)

    # 4. minute reads — qualifying, not done, list order, cut at SF_MAX_NAMES
    todo = [r["symbol"].upper() for r in rows
            if isinstance(docs.get(r["symbol"].upper()), dict) and docs[r["symbol"].upper()].get("qualifies") is True
            and not _done(docs[r["symbol"].upper()])]
    load, cut = todo[:int(SFR.SF_MAX_NAMES)], todo[int(SFR.SF_MAX_NAMES):]
    out["over_limit"] = len(cut)
    for sym in cut:
        d = docs[sym]
        if d.get("why") != "over_limit":
            d.update({"why": "over_limit", "updated_at": now})
            _write_soft(write, d, out)
    spx = None
    if load:
        spx = SFF.spx_for(session, now, minutes=deps.minutes, daily=deps.daily)
    for sym in load:
        if deps.clock() - t0 > SFR.SF_PASS_BUDGET_SEC:
            out["state"] = PASS_BUDGET_CUT
            break
        d = docs[sym]
        try:
            _read_step(db, sym, d, session, now, deps, spx, out, write, dry)
            if sink is not None:
                sink.append(d)
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append(f"card:{sym}:{type(exc).__name__}")
            log.warning("stockfessor: card %s failed: %s", sym, type(exc).__name__)
            d.update({"why": "card_fault", "updated_at": now})
            _write_soft(write, d, out)
    out["names"] = len(load)

    # 6. 🏁 grade catch-up
    if out["state"] == PASS_OK:
        try:
            _catch_up(db, session, now, deps, out, write, t0)
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append(f"grade:{type(exc).__name__}")
            log.warning("stockfessor: grade catch-up failed: %s", type(exc).__name__)


def _needs_facts(doc) -> bool:
    """No stored facts this session, or a retried why (a split fault, or a day-1 daily read that answered nothing)."""
    if not isinstance(doc, dict) or not isinstance(doc.get("holds"), dict):
        return True
    if doc.get("why") in RETRY_WHY:
        return True
    f = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
    return doc.get("why") == QUIET_OF_DAY1_WHY[setup.DAY1_WHY[0]] and f.get("why") == setup.DAY1_WHY[0]


def _figure(x) -> Optional[float]:
    """A share count the filter can read: an int / float (never a bool), finite and > 0 → float(x); else None.
    No comparison here — it cannot raise. The ONE screen is setup._float_figure (step R, 2026-12-14)."""
    return setup._float_figure(x)


def _float_ok(shares) -> Optional[bool]:
    """True under SFR.SF_FLOAT_MAX · False at or over · None when _figure(shares) is None. THE comparison is
    setup.float_ok (the screen + the one line; setup.checks' Float row calls the same function) — never retyped."""
    return setup.float_ok(shares)


def _needs_float(doc) -> bool:
    """A qualifying doc the filter holds no figure for: a dict, qualifies is True, and NOT (float_state == FLOAT_OK and
    _figure(doc.get("float")) is not None). So: new this pass · a fault last pass · an unknown reading (asked again
    every pass — stored reads only, ONE batch) [C4] · a doc stored before the filter. Never calls the comparison."""
    if not isinstance(doc, dict) or doc.get("qualifies") is not True:
        return False
    return not (doc.get("float_state") == FLOAT_OK and _figure(doc.get("float")) is not None)


def _float_fault(names, docs, now, out, exc, *, sym=None) -> None:
    """A fault is not a reading: out["faults"] gains f"float:{Type}" (the batch) or f"float:{SYM}:{Type}" (one name) —
    each string at most once a pass; ONE log.warning with the TYPE NAME only; each name whose float_state is not already
    FLOAT_FAULT gets {"float_state": FLOAT_FAULT, "updated_at": now, "_dirty": True}. float / qualifies / why untouched."""
    kind = type(exc).__name__
    tag = f"float:{sym}:{kind}" if sym else f"float:{kind}"
    if tag not in out["faults"]:
        out["faults"].append(tag)
    if sym:
        log.warning("stockfessor: float read %s failed: %s", sym, kind)
    else:
        log.warning("stockfessor: float read failed: %s", kind)
    for s in names:
        d = docs.get(s)
        if isinstance(d, dict) and d.get("float_state") != FLOAT_FAULT:
            d.update({"float_state": FLOAT_FAULT, "updated_at": now, "_dirty": True})


def _float_step(need: list, docs: dict, session, now, deps: Deps, out: dict) -> None:
    """Step 3b (module docstring): ONE deps.float_for read of `need`, then each name decided in its OWN try [C7].
    Only a FLOAT-source figure can read "at or over" [C3]; an ANSWERED reading always replaces the stored float, by
    None too [C6]; a doc is written only when something changed — an unknown name is asked every pass [C4]."""
    out["facts"]["float"] += len(need)
    try:
        fl = deps.float_for(list(need), session, now)
        if not isinstance(fl, dict):
            raise TypeError("float answer is not a dict")
    except Exception as exc:                                    # noqa: BLE001
        _float_fault(need, docs, now, out, exc)
        return
    for sym in need:
        d = docs[sym]
        try:
            got = fl.get(sym)
            if got is None:
                shares, src = None, None
            elif isinstance(got, dict):
                shares, src = got.get("shares"), got.get("src")
            else:
                raise TypeError("float reading is not a dict")
            ok = _float_ok(shares)
            if ok is False and src != SFF.FLOAT_SRC:
                ok = None                                       # shares outstanding at or over the cap proves nothing
            new = shares if ok is not None else None
            if d.get("float") != new or d.get("float_state") != FLOAT_OK or ok is False:
                d.update({"float": new, "float_state": FLOAT_OK, "updated_at": now, "_dirty": True})
            if ok is None:
                out["facts"]["float_unknown"] += 1
            elif ok is False:
                d.update({"why": FLOAT_OVER_WHY, "qualifies": False})
                out["facts"]["float_over"] += 1
        except Exception as exc:                                # noqa: BLE001
            _float_fault([sym], docs, now, out, exc, sym=sym)


def _write_soft(write, d: dict, out: dict) -> None:
    try:
        write(d)
    except Exception as exc:                                    # noqa: BLE001
        out["faults"].append(f"write:{d.get('symbol')}:{type(exc).__name__}")
        log.warning("stockfessor: day doc write failed: %s", type(exc).__name__)


def _facts_step(sym, row, doc, siso, session, day1, now, deps: Deps, out: dict) -> dict:
    """§3.4 step 1 for one runner. Returns the day doc (marked `_dirty`, written by the caller)."""
    d = doc if isinstance(doc, dict) else _blank_day(siso, day1, row, now)
    d.update({"run": _jsonable(row), "updated_at": now, "_dirty": True})
    holds = setup.holds_bar(row)
    d["holds"] = {k: bool(v) for k, v in holds.items()}
    out["facts"]["new"] += 1
    if not holds.get(SFR.SF_HOLD_RULE):
        d.update({"why": "not_held", "qualifies": False})
        return d
    out["facts"]["split"] += 1
    sp = SFF.splits_since(sym, day1, session, fetch=deps.split_fetch)
    d["split"] = sp
    if sp is None:
        d.update({"why": "split_unchecked", "qualifies": False})
        return d
    if sp.get("split"):
        d.update({"why": "split", "qualifies": False})
        return d
    out["facts"]["daily"] += 1
    d1, why = SFF.facts_for(sym, session, now, row, daily=deps.daily)
    if d1 is None:
        d.update({"why": QUIET_OF_DAY1_WHY.get(why, "no_facts"), "facts": {"why": why}, "qualifies": False})
        return d
    d.update({"why": None, "facts": _jsonable(dataclasses.asdict(d1)), "qualifies": True})
    return d


def _read_step(db, sym, d: dict, session, now, deps: Deps, spx, out: dict, write, dry: bool) -> bool:
    """§3.4 steps 3 + 5 for one qualifying name. True when this call rang the shadow ring."""
    d1 = _day1_of(d.get("facts"))
    if d1 is None:
        d.update({"why": "no_facts", "qualifies": False, "updated_at": now})
        _write_soft(write, d, out)
        return False
    raw = deps.minutes(sym, session, include_premarket=True)
    frames = GB.build_frames(sym, session, now, None, raw, rules=((SFR.SF_FRAME, GB.RULE_OF[SFR.SF_FRAME]),)) \
        if raw is not None and len(raw) else None
    if frames is None:
        out["bars"]["no_bars"] += 1
        if d.get("read") is None:
            d.update({"why": "no_bars", "updated_at": now})
            _write_soft(write, d, out)
        return False
    out["bars"]["loaded"] += 1
    bars1 = _cut_bars(LG.bars_from_frame(raw), now)
    rd = setup.read(d1, frames.frame(SFR.SF_FRAME), bars1)
    stt = rd.get("state")
    out["states"][stt] = out["states"].get(stt, 0) + 1
    px, et_ = _entry(rd)
    walks = None
    if stt == "triggered" and px is not None:
        walks = SFL.walks(px, _aware_at(et_) or et_, bars1, session)
    d.update({"why": None, "read": _jsonable(rd), "walks": _jsonable(walks) if walks is not None else None,
              "spx": _jsonable(_spx_block(spx, _aware_at(et_) if px is not None else now)),
              "tile": _jsonable(GB.tile_payload(frames, SFR.SF_FRAME)), "updated_at": now})
    _write_soft(write, d, out)
    if stt == "triggered" and px is not None and not dry and not d.get("ring"):
        at = _aware_at(et_)
        ring = {"key": f"SHADOW:SF:{_iso(session)}|{sym}|day2", "at_utc": now,
                "reclaim_t": _jsonable(rd.get("reclaim_t")), "entry_t": _jsonable(et_), "entry_px": px,
                "level": rd.get("level"), "gain_pct": rd.get("gain_pct"), "hold_rule": SFR.SF_HOLD_RULE,
                "late_seen": bool(at is not None and (now - at).total_seconds() > SFR.SF_PASS_CADENCE_SEC)}
        try:
            if store.ring_once(db, session, sym, ring):
                d["ring"] = ring
                log.info("stockfessor: SHADOW ring %s (not sent)", sym)
                return True
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append(f"ring:{sym}:{type(exc).__name__}")
    return False


def _catch_up(db, session, now, deps: Deps, out: dict, write, t0) -> None:
    """§3.4 step 6: the last SF_GRADE_LOOKBACK_SESSIONS closed sessions (≥ SF_RECORD_FROM) — triggered rows with an entry
    and a non-final walk → that completed day's minute list → ledger.walks again."""
    rf = _record_from()
    if rf is None:
        return
    isos, d = [], session
    for _ in range(int(SFR.SF_GRADE_LOOKBACK_SESSIONS)):
        d = KL.prev_market_day(d)
        if _iso(d) >= rf:
            isos.append(_iso(d))
    if not isos:
        return
    docs = store.days_in(isos, db=db)
    if docs is None:
        out["faults"].append("grade_read")
        return
    for doc in docs:
        rd = doc.get("read") if isinstance(doc.get("read"), dict) else {}
        px, et_ = _entry(rd)
        if rd.get("state") != "triggered" or px is None or _walks_final(doc) and doc.get("walks"):
            continue
        if deps.clock() - t0 > SFR.SF_PASS_BUDGET_SEC:
            out["state"] = PASS_BUDGET_CUT
            return
        sday = date.fromisoformat(str(doc.get("session"))[:10])
        sym = str(doc.get("symbol") or "").upper()
        raw = deps.minutes(sym, sday, include_premarket=True)
        bars1 = LG.bars_from_frame(raw)
        if not bars1:
            continue
        walks = SFL.walks(px, _aware_at(et_) or et_, bars1, sday)
        doc.update({"walks": _jsonable(walks), "updated_at": now})
        _write_soft(write, {k: v for k, v in doc.items() if k in store.DAY_KEYS}, out)
        out["graded"] += 1


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _parse_now(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    d = datetime.fromisoformat(s)
    return d.replace(tzinfo=ET) if d.tzinfo is None else d


def main(argv=None) -> int:
    """--cron (the crontab line) | --dry-run [--now ISO] [--symbols A,B] [--json]. --now / --symbols without --dry-run
    refuse (2). Switch off → 0, nothing read."""
    ap = argparse.ArgumentParser(prog="chart_maps.stockfessor.run")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--cron", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now")
    ap.add_argument("--symbols")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 2)
    if (a.now or a.symbols) and not a.dry_run:
        print("--now / --symbols are dry-run only", file=sys.stderr)
        return 2
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not SFR.enabled():
        log.info("stockfessor: switched off")
        return 0
    try:
        if a.cron:
            res = run_pass(datetime.now(timezone.utc), db=None, deps=_observe_deps())
            log.info("stockfessor pass: %s", res.get("state"))
            return 0
        now = _parse_now(a.now) or datetime.now(timezone.utc)
        syms = [s.strip() for s in (a.symbols or "").split(",") if s.strip()] or None
        sink: list = []
        res = _run(now, db=None, deps=_dry_deps(), dry=True, symbols=syms, sink=sink)
        if a.json:
            print(json.dumps(res, default=str, sort_keys=True))
        else:
            ff = res.get("facts") or {}
            print(f"{res.get('state')} · day 1 {res.get('day1')} · runners {res.get('n_runners')} · held "
                  f"{res.get('n_held')} · read {res.get('names')} · states {res.get('states')} · wall {res.get('wall_s')} s"
                  f" · float asked {ff.get('float')} · over {ff.get('float_over')} · unknown {ff.get('float_unknown')}")
        for d in sink:
            if d.get("why") == FLOAT_OVER_WHY:
                print(f"  {d.get('symbol')}: quiet {FLOAT_OVER_WHY} · float {d.get('float')}")
                continue
            rd = d.get("read") or {}
            print(f"  {d.get('symbol')}: {rd.get('state')} · reclaim {rd.get('reclaim_t')} · in {rd.get('entry_px')} "
                  f"at {rd.get('entry_t')} · gain {rd.get('gain_pct')}")
        return 0
    except Exception as exc:                                    # noqa: BLE001
        log.warning("stockfessor: pass failed: %s", type(exc).__name__)
        return 1


if __name__ == "__main__":                                      # pragma: no cover
    sys.exit(main())
