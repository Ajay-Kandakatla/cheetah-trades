"""🥇 Luk · ⤵️ Undercut subtab — the served payload of GET /chart-maps/sector-undercuts (2026-12-30, spec undercut-tab
§3.5, §3.6, U2).

READ-ONLY over data already stored. Provider requests: 0. Rows written: 0. No schedule. Two parts, both in memory only:
  the daily list      built once a session by one short child process (`sector_undercuts_build`): "warming" meanwhile, and
                      the older list stays on screen with its own date
  today's stored reads  at most three finds, in this order: Luk's A+, Luk's own reads, and (LC.LUK_UNDERCUT_ON) the 1-minute
                      reader's rows. Never one find per name

A DATABASE FAULT NEVER HOLDS A VIEWER BACK (the pattern of the relative-volume reads). The finds run on one worker thread, never
under a lock. The viewer who started them waits no longer than the house's Mongo selection timeout; nobody else waits. A
failed or overdue read is remembered for GCT.FAIL_RETRY_SEC, the finds after it are skipped, and the last good reads are
served with their time. The Luk tab's own GET never comes here.

WORDS. CONFIRMED is Luk's stored pullback A+ on its own dated line; the level facts beside it are the daily list's own, or
"none". A price is a regular-session bar of today with its time, else the close with its date. What is not known is null
with its reason, never 0. Unmeasured: nobody has tested whether a reclaim pays.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
from datetime import date, datetime
from datetime import time as dtime
from typing import Optional

from catalysts.medical.reaction import is_market_day, next_market_day, prev_market_day, rth_close_time
from chart_maps import ema_reads as ER
from chart_maps import golden_cross_tab as GCT
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala.ledger import _D
from daytrading.data import ET_RTH_OPEN
from mcp_rs import db as MDB

from . import constants as LC
from . import sector_undercuts as SU

log = logging.getLogger("chart_maps.luk.sector_undercuts_view")

ET = ER.ET
OFF = {"state": "off", "title": "Undercut by sector"}
TITLES = {"long": "Undercut · observation, unmeasured", "lagging": "Lagging sectors · research, not the long list · unmeasured"}
SUBS = {"long": "undercut", "lagging": "undercut_lagging"}
TIER_WORD = {SU.LEAD: "Leading", SU.MEDIOCRE: "Mediocre", SU.LAG: "Lagging"}
TONE_WORD = {"hot": "hot", "cold": "cold", "neutral": "flat"}
ETF_WORD = {SU.LEAD: "above", SU.MEDIOCRE: "between", SU.LAG: "under"}
KIND_LABEL = {**{f"ema{n}": f"Daily {n} EMA" for n in ER.EMA_READ_SPANS}, SU.WEMA: f"Weekly {LC.LUK_WEEKLY_EMA} EMA",
              SU.PWL: "Prior-week low", SU.PDL: "Prior-day low"}
WARMING_TEXT = "Reading the saved closes, about half a minute."
FAULT_TEXT = "The saved bars could not be read."
CHILD_TEXT = "The list could not be built. It is tried again in a few minutes."
STOPPED_TEXT = "stopped out, by Luk's own read"
UNKNOWN_TEXT = "whether it was stopped is not known"
BACK_TEXT = f"already under before the last {SU.EVENT_SESSIONS} sessions"
RESEARCH_TITLE = "Separate research, not a stop and not an average"
FIVE = "Luk's 5-minute close"
KEYS = ("state", "title", "scope", "as_of", "head_text", "left_out", "gate_note", "tier_note", "outside", "market_text",
        "today_text", "sort_text", "sectors", "counts", "groups", "focus", "coverage_text", "stale_text", "fold", "refresh_sec",
        "fault_text")
READ_WAIT_SEC = MDB.CLIENT_KWARGS["serverSelectionTimeoutMS"] / 1000       # imported: the house's short Mongo timeout
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MODULE = "chart_maps.luk.sector_undercuts_build"


def _scope(scope) -> str:
    return scope if scope in SUBS else "long"


def sessions_of(now: datetime) -> tuple:
    """(session, as_of): the session the levels are for (it rolls at 20:00 ET) and the last completed one before it."""
    session = GCT.session_for(now)
    return session, prev_market_day(session)


# ── the child and its memory ───────────────────────────────────────────────────────────────────────────────────
class _Failed(Exception):
    """The child gave no list. Its text is ours, never the child's own output."""


class _Job:
    def __init__(self, started: float, key=None):
        self.started, self.key, self.done = started, key, threading.Event()


_LOCK = threading.Lock()                                        # bookkeeping only: never held during a read
_ENTRIES: dict = {}                                             # scope -> {"entry", "at"}
_BAD: dict = {}                                                 # scope -> (time, as_of, reason) of the last failed build
_CHILD: dict = {"job": None}                                    # ONE child at a time, whatever the scope


def _build(scope: str, as_of: date, runner) -> dict:
    argv = [sys.executable, "-m", _MODULE, "--scope", scope, "--as-of", as_of.isoformat()]
    try:
        got = (runner or subprocess.run)(argv, cwd=_BACKEND_DIR, capture_output=True, text=True,
                                         timeout=LC.LUK_PASS_BUDGET_SEC)
        if got.returncode != 0:
            raise _Failed(CHILD_TEXT)
        entry = json.loads(got.stdout.strip().splitlines()[-1])
        if isinstance(entry, dict) and entry.get("error"):
            raise _Failed(str(entry["error"]))
        if entry["scope"] != scope or entry["as_of"] != as_of.isoformat() or not entry["rows"]:
            raise _Failed(CHILD_TEXT)
        return entry
    except _Failed:
        raise
    except Exception as exc:                                    # noqa: BLE001
        log.warning("sector undercuts %s: the child gave no list: %s", scope, type(exc).__name__)
        raise _Failed(CHILD_TEXT) from None


def _work(job: _Job, scope: str, as_of: date, runner) -> None:
    entry, reason = None, None
    try:
        entry = _build(scope, as_of, runner)
    except _Failed as exc:
        reason = str(exc)
    finally:
        with _LOCK:
            if entry is not None:
                _ENTRIES[scope] = {"entry": entry, "at": job.started}
                _BAD.pop(scope, None)
            else:
                _BAD[scope] = (job.started, as_of.isoformat(), reason or CHILD_TEXT)
            if _CHILD["job"] is job:
                _CHILD["job"] = None
        job.done.set()


def _incomplete(entry: dict, now: datetime) -> bool:
    """The entry was built before one of its inputs was in: worth one more read once it is old enough."""
    today = now.astimezone(ET).date()
    return ((entry.get("rotation") or {}).get("as_of") != entry["as_of"] or not (entry.get("qqq") or {}).get("ok")
            or any(s.get("etf") and s.get("etf_tier") is None for s in entry.get("sectors") or [])
            or (is_market_day(today) and str(entry.get("bands_day") or "") < today.isoformat()))


def cached_or_start(scope: str, now: datetime, *, runner=None) -> dict:
    """{"state": "ready" | "warming" | "error", "entry", "reason"}. Never waits: the list in memory, else one child is
    started. While a newer list is being read, or failed, the older one is served (`reason` says which)."""
    as_of, ts = sessions_of(now)[1], now.timestamp()
    with _LOCK:
        held = _ENTRIES.get(scope)
        entry = held["entry"] if held else None
        if held and entry["as_of"] == as_of.isoformat() and not (
                ts - held["at"] >= GCT.MEMO_TTL_SEC and _incomplete(entry, now)):
            return {"state": "ready", "entry": entry, "reason": None}
        bad = _BAD.get(scope)
        if bad and bad[1] == as_of.isoformat() and ts - bad[0] < GCT.FAIL_RETRY_SEC:
            return {"state": "ready" if entry else "error", "entry": entry, "reason": bad[2]}
        if _CHILD["job"] is None:
            job = _CHILD["job"] = _Job(ts)
            threading.Thread(target=_work, args=(job, scope, as_of, runner), name="luk-sector-undercuts", daemon=True).start()
    return {"state": "ready" if entry else "warming", "entry": entry, "reason": None}


# ── today's stored reads ───────────────────────────────────────────────────────────────────────────────────────
_STORED: dict = {"memo": None, "job": None, "bad": None}        # memo {"key","at","values","read_at"}; bad (time, key, part)
OVERDUE = "overdue"
READ_FIELDS = {"_id": 0, "symbol": 1, "date": 1, "setups.pullback_reversal.state": 1, "setups.pullback_reversal.stop": 1,
               "setups.pullback_reversal.stop_src": 1, "facts.ema9": 1}


def _read_aplus(session: date, as_of: date) -> list:
    from . import ledger as LL
    from . import store as LS
    return LL.rows_for([as_of, session], LS.default())


def _bars_kept(session: date) -> int:
    """How many of the newest stored 5-minute bars hold the last one of the regular session: the pass goes on after the
    close, for hours on a half day."""
    from chart_maps.gajjala import variant as V
    from .variant import LUK
    end, close = dtime.fromisoformat(LC.LUK_PASS_CLOSE_ET), rth_close_time(session)
    after = (end.hour - close.hour) * 60 + end.minute - close.minute
    return max(0, after) // V.frame_minutes("5m", LUK) + 1


def _read_luk(session: date, as_of: date) -> list:
    from chart_maps.gajjala import store as GS
    from . import store as LS
    fields = {**READ_FIELDS, "tile.bars5": {"$slice": -_bars_kept(session)}}
    return list(LS.default().coll(GS.READS).find({"date": {"$in": [as_of.isoformat(), session.isoformat()]}}, fields))


def _read_minute(session: date, as_of: date) -> list:
    from . import undercut_store as US
    return US.events(US.handle(), session, as_of)


READERS = (("aplus", _read_aplus), ("reads", _read_luk), ("events", _read_minute))


def _parts() -> list:
    return [n for n, _fn in READERS if n != "events" or LC.LUK_UNDERCUT_ON]


def _read_all(job: _Job, session: date, as_of: date, now: datetime, readers: dict) -> None:
    values, at, bad = {}, {}, None
    for part in _parts():
        try:
            values[part], at[part] = list(readers[part](session, as_of)), now
        except Exception as exc:                                # noqa: BLE001
            log.warning("sector undercuts: %s not read: %s", part, type(exc).__name__)
            bad = part
            break                                               # the finds after a failed one are skipped
    with _LOCK:
        if _STORED["job"] is job:
            memo = _STORED["memo"] if (_STORED["memo"] or {}).get("key") == job.key else None
            _STORED["memo"] = {"key": job.key, "at": job.started if bad is None else (memo or {}).get("at"),
                               "values": {**((memo or {}).get("values") or {}), **values},
                               "read_at": {**((memo or {}).get("read_at") or {}), **at}}
            _STORED["bad"] = None if bad is None else (job.started, job.key, bad)
            _STORED["job"] = None
    job.done.set()


def _served(key: tuple) -> dict:
    """Under the lock: the last good reads of these two sessions, each with its own time; None = not read."""
    memo = _STORED["memo"] if (_STORED["memo"] or {}).get("key") == key else None
    bad = _STORED["bad"] if (_STORED["bad"] or (0, None))[1] == key else None
    values = (memo or {}).get("values") or {}
    return {"aplus": values.get("aplus"), "reads": values.get("reads"), "events": values.get("events"),
            "read_at": dict((memo or {}).get("read_at") or {}), "fault": bad[2] if bad else None}


def stored_reads(session: date, as_of: date, now: datetime, *, readers: Optional[dict] = None) -> dict:
    """{"aplus", "reads", "events", "read_at", "fault"}: at most three finds, held for GC.PASS_CADENCE_SEC."""
    key, ts = (session.isoformat(), as_of.isoformat(), bool(LC.LUK_UNDERCUT_ON)), now.timestamp()
    with _LOCK:
        memo, bad, job = _STORED["memo"], _STORED["bad"], _STORED["job"]
        if memo and memo["key"] == key and memo["at"] is not None and ts - memo["at"] < GC.PASS_CADENCE_SEC:
            return _served(key)
        if bad and bad[1] == key and ts - bad[0] < GCT.FAIL_RETRY_SEC:
            return _served(key)
        if job is not None and ts - job.started < GCT.FAIL_RETRY_SEC:
            return _served(key)
        job = _STORED["job"] = _Job(ts, key)                    # an overdue one is superseded: it can store nothing
    threading.Thread(target=_read_all, args=(job, session, as_of, now, {**dict(READERS), **(readers or {})}),
                     name="luk-sector-undercuts-reads", daemon=True).start()
    on_time = job.done.wait(READ_WAIT_SEC)
    with _LOCK:
        if not on_time and _STORED["job"] is job:
            _STORED["bad"] = (ts, key, OVERDUE)
            log.warning("sector undercuts: the stored reads are overdue")
        return _served(key)


def index_now() -> Optional[dict]:
    """QQQ's 5-minute bar and VWAP out of the API's own memory: no store, no request. The book belongs to the event loop, so
    the route calls this there, before it goes to a thread."""
    from supply_demand import index_intraday
    return index_intraday.read()


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _md(d) -> str:
    return str(d or "")[5:10]


def _price(x) -> str:
    from chart_maps.gajjala.ledger import _px
    return f"${_px(x)}"


def _signed(x: float, plus: bool = True) -> str:
    v = round(x, 1) or 0.0                                      # never "−0.0"
    return f"{'−' if v < 0 else '+' if plus else ''}{abs(v):.1f}"


def _names(n: int) -> str:
    return f"{n:,} {'name' if n == 1 else 'names'}"


def _and(words) -> str:
    words = list(words)
    return words[0] if len(words) < 2 else ", ".join(words[:-1]) + " and " + words[-1]


def _dist(close, level, adr, day) -> str:
    """Where the last close stands against the level it was judged on. The side is read from the two printed decimals, never
    from the rounded number, so the words cannot say the other side of the state."""
    a, b, pct = _D(close), _D(level), abs(close / level - 1.0) * 100.0
    if a == b:
        text = "exactly at it"
    else:
        size = f"{pct:.1f}"
        text = f"{'less than 0.1' if size == '0.0' else size}% {'over' if a > b else 'under'} it"     # 0.1 = the printed step
    ranges = f"{pct / adr:.1f}" if adr else None
    tail = "daily ranges not known" if ranges is None else f"{ranges} daily ranges" if ranges != "0.0" else None
    return f"{_md(day)} close {text}" + (f" · {tail}" if tail else "")


def _known(kind: str, day) -> Optional[str]:
    if not day:
        return None
    return f"from the week ended {_md(day)}" if kind in (SU.WEMA, SU.PWL) else f"from the {_md(day)} close"


def _slopes(read) -> str:
    unit = ER.UNIT[(read or {}).get("basis") or ER.DAILY]
    if not read or read.get("state") != "ok":
        return f"not known: {(read or {}).get('reason') or 'not read'}"
    if not read.get("order"):
        return f"not known: {max(ER.EMA_READ_SPANS)} completed {unit} needed"
    return read["order"]["text"] + " · " + ", ".join(
        f"{r['span']} {r['slope'] if r['slope'] != ER.UNKNOWN else 'not known'}" for r in read["emas"])


def _spread(read) -> Optional[str]:
    c = (read or {}).get("compression")
    if not c:
        return None
    if c.get("back_pct") is None:
        return f"{c['pct']:.1f}%"
    word = "unchanged" if c["vs_back"] == ER.SAME else c["vs_back"]
    return f"{c['pct']:.1f}%, {word} from {c['back_pct']:.1f}%"


def _heat(h) -> str:
    return f"{h['group']}: {TONE_WORD.get(h['tone'], 'not known')}, {h['window']}" if h else "sector heat not known"


# ── today's stored rows, by name ───────────────────────────────────────────────────────────────────────────────
def _aplus_by_name(stored: dict, reads: dict, days: tuple) -> dict:
    """{SYM: [A+ of the two sessions]}, each with what Luk's own read of that session says about it."""
    from .detectors import SRC_LOD
    out: dict = {}
    for r in stored.get("aplus") or []:
        if r["date"] not in days:
            continue
        doc = reads.get((r["symbol"], r["date"])) or {}
        own = ((doc.get("setups") or {}).get(SU.SETUP) or {}) if r["setup"] == SU.SETUP else {}
        same = own.get("stop") is not None and own["stop"] == r["stop"]          # the source is that of THIS stop
        out.setdefault(r["symbol"], []).append(
            {"setup": r["setup"], "session": r["date"], "at": r["at_et"], "price": r["price_at_alert"], "trigger": r["trigger"],
             "stop": r["stop"], "low_of_day": same and own.get("stop_src") == SRC_LOD, "ema9": (doc.get("facts") or {}).get("ema9"),
             "state": own.get("state")})
    return out


def _last_today(doc, session: date) -> Optional[dict]:
    """Luk's stored 5-minute close: the newest regular-session bar of `session` (bars are stamped by their END). A later
    after-hours bar does not hide it, and is never used."""
    for bar in reversed(((doc or {}).get("tile") or {}).get("bars5") or []):
        stamp, price = str(bar.get("t") or ""), bar.get("c")
        if stamp[:10] != session.isoformat() or not ET_RTH_OPEN < dtime.fromisoformat(stamp[11:16]) <= rth_close_time(session):
            continue
        if isinstance(price, (int, float)) and price > 0:
            return {"price": float(price), "session": session.isoformat(), "at": stamp[11:16]}
        return None
    return None


def _age_sec(last: dict, session: date, now: datetime) -> float:
    return (now - datetime.combine(session, dtime.fromisoformat(last["at"]), tzinfo=ET)).total_seconds()


def _aplus_line(a: dict) -> dict:
    at = f"{_md(a['session'])} {a['at']} ET" if a["at"] else _md(a["session"])
    price, trigger, stop = (_price(a[k]) if a[k] is not None else None for k in ("price", "trigger", "stop"))
    ema = _price(a["ema9"]) if a["ema9"] is not None else None
    name = f"the daily {LC.LUK_PULLBACK_DAILY_EMA} EMA"
    if ema is None:
        judged = f"{name} it was judged on is not known"
    else:
        judged = f"judged on {name} ({ema})" + {True: ": price was still under it", False: ": price was not under it"}.get(a["under9"], "")
    outcome = STOPPED_TEXT if a["stopped"] else UNKNOWN_TEXT if a["unknown"] else None
    text = f"{at} at {price or 'a price not known'} · trigger {trigger or 'not known'}, stop {stop or 'not known'} · {judged}"
    return {"session": a["session"], "at_text": at, "price_text": price, "trigger_text": trigger,
            "stop_text": stop and stop + (", low of day" if a.get("low_of_day") else ""), "ema9_text": ema, "under9": a["under9"],
            "outcome_text": outcome, "text": text + (f" · {outcome}" if outcome else "")}


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────
def _minute_words(m: dict, steps: list) -> dict:
    """The words of a row that a 1-minute stage of today heads (the parent's reader)."""
    from . import undercut_view as UV

    def at(stage):
        t = next((e["bar_t"] for e in steps if e["kind"] == m["kind"] and e["stage"] == stage), None)
        return f"{_md(t)} {t[11:16]} ET, on a 1-minute close" if t else None

    failed = SU.STAGE_STATE[m["stage"]] == SU.FAILED
    return {"undercut_text": at("breach"),
            "reclaim_text": at("reclaim_1m"),
            "fail_text": f"{_md(m['bar_t'])} {m['bar_t'][11:16]} ET: {UV.STEP_LABEL[m['stage']]}" if failed else None}


def _moved(ev: dict) -> bool:
    """The undercut's own level is not the one the last session was judged on, as printed (or that one is not known)."""
    return ev["judged"] is None or _price(ev["level"]) != _price(ev["judged"])


def _other(kind: str, ev: dict) -> str:
    head = (KIND_LABEL[kind] + ("" if ev["judged"] is None else f" {_price(ev['judged'])}")
            + (f" (undercut at {_price(ev['level'])})" if _moved(ev) else "") + ": ")
    if ev["state"] == SU.FAILED:
        return head + f"failed {_md(ev['failed_day'])}"
    if ev["state"] == SU.FORMING:
        return head + f"closed back above {_md(ev['reclaim_day'])}"
    return head + (f"back at or under {_md(ev['again_day'])}" if ev["again_day"] else
                   f"undercut {_md(ev['undercut_day'])}, not back above")


def _why(r: dict, m: dict, scope: str) -> str:
    ev, source = m["event"], m["source"]
    if m["state"] == SU.CONFIRMED:
        what = f"Luk A+ {_md(m['session'])}"
    elif m["state"] == SU.FAILED:
        what = f"failed {_md(m['session'])}"
    elif m["state"] == SU.FORMING:
        what = f"back above {_md(m['session'])}"
    elif m["state"] == SU.APPROACHING:
        what = f"approaching the {KIND_LABEL[m['kind']][:1].lower()}{KIND_LABEL[m['kind']][1:]}"
    else:
        what = f"{'back under' if source == 'daily' and ev['again_day'] else 'undercut'} {_md(m['session'])}"
    if source == "minute":
        what += " on 1-minute closes"
    slow = r["rs"][-1]
    gap = (f"{slow['n']}-session return over QQQ not known" if slow["vs_qqq"] is None else
           f"{_signed(slow['vs_qqq'])} pts {'to' if round(slow['vs_qqq'], 1) < 0 else 'over'} QQQ in {slow['n']} sessions")
    own = TIER_WORD.get(r["own_tier"], "not known")
    return f"{TIER_WORD[r['tier']]} sector · own tier {own} · {what} · {gap}"


# ── the Mediocre check, in words ───────────────────────────────────────────────────────────────────────────────
def _stack() -> str:
    return " > ".join(str(n) for n in ER.EMA_READ_SPANS)


def _pts(v: float) -> str:
    size = f"{abs(v):.1f}"
    return f"{'less than 0.1' if size == '0.0' else size} pts"


def _gate_part(part: tuple) -> str:
    """One part that failed, or that is not known."""
    key, n, value, ok = part
    slow = max(ER.EMA_READ_SPANS)
    who = {"vs_qqq": ("QQQ", "QQQ"), "vs_sector": ("its sector", "its sector's median")}.get(key)
    if ok is None:
        return (f"return over {who[0]} not known" if who else
                {"lead": "own tier not known", "slope50": f"{slow} EMA slope not known"}.get(key, "EMA order or slopes not known"))
    if who:
        return (f"level with {who[1]}" if value == 0 else f"{_pts(value)} behind {who[0]}") + f" in {n} sessions"
    return {"lead": f"own tier {TIER_WORD.get(value)}", "slope50": f"{slow} EMA {value}"}.get(key, f"EMAs not {_stack()} with all rising")


def _gate(gate: Optional[dict]) -> Optional[dict]:
    if gate is None:
        return None
    if gate["pass"]:
        return {"pass": True, "text": "passes the Mediocre check"}
    said = " · ".join(dict.fromkeys(_gate_part(p) for p in gate["parts"] if p[3] is gate["pass"]))
    return {"pass": gate["pass"], "text": ("Mediocre check not known: " if gate["pass"] is None else "does not pass: ") + said}


def _gate_rule() -> Optional[str]:
    """The rule in force, from the constant. None = no check is on."""
    from rotation import tracker as RT
    chosen = SU.MED_GATES[LC.LUK_SECTOR_UC_MED_GATE]
    if chosen is None:
        return None
    at, how = chosen
    spans = [(RT.WINDOW_FAST, LC.LUK_SECTOR_UC_MID_LEG, RT.WINDOW_SHORT)[i] for i in at]
    lo, hi = LC.LUK_TIER_EMAS
    ahead = (f"its {spans[0]}-session return is" if len(spans) == 1 else
             f"each of its {_and(str(n) for n in spans)}-session returns is") + " ahead of QQQ's and of its sector's median"
    return ahead + " and " + {"lead": f"it closed above its own {lo} and {hi} EMA", "slope50": f"its {max(ER.EMA_READ_SPANS)} EMA is rising",
                              "stack": f"its EMAs are {_stack()} with all rising"}[how]


def _gate_note(counts: dict, kept: int, stored: dict) -> str:
    """`kept` = the names that do not pass and are not held back by this check. No A+ read = nobody is spared for one, said."""
    rule = _gate_rule()
    if rule is None:
        return ("Mediocre sectors: every name is listed, after the Leading ones. No strength check is on. Each row shows its "
                "numbers.")
    ok, held, unknown = (counts[k] for k in ("med_pass", "med_held", "med_unknown"))
    also = f" Not held back although not passing: {kept:,} (a Luk A+, or the name asked for)." if kept else ""
    if stored.get("aplus") is None:
        also += (f" Luk A+ {'could not be read' if stored.get('fault') else 'not read yet'}, so a name that has one is "
                 "held back too if it does not pass.")
    return (f"Mediocre sectors: a stock is shown first when {rule}. {ok:,} of {ok + held + unknown + kept:,} listed pass, {unknown:,} not "
            f"known (shown), {held:,} do not pass and are behind the button.{also} This filter is unmeasured.")


# ── one row, whole ─────────────────────────────────────────────────────────────────────────────────────────────
def _row(r: dict, m: dict, entry: dict, session: date, last: Optional[dict], now: datetime) -> dict:
    from supply_demand import alert_gates as AG
    as_of, daily, ev, adr = entry["as_of"], r["daily"], m["event"], r["adr20"]
    d, w = r["reads"][ER.DAILY], r["reads"][ER.WEEKLY]
    word = "today" if session == now.astimezone(ET).date() else _md(session.isoformat())
    price = last["price"] if last else r["close"]
    row = {"symbol": r["symbol"], "sector": r["sector"], "sector_tier_text": TIER_WORD[r["tier"]],
           "industry_text": _heat(r.get("industry")), "own_tier_text": TIER_WORD.get(r["own_tier"]),
           "why_text": _why(r, m, entry["scope"]), "aplus": [_aplus_line(a) for a in m["aplus"]], "level": None,
           "level_why": m["level_why"], "undercut_text": None, "reclaim_text": None, "fail_text": None}

    def level(kind, value, known):
        return {"kind": kind, "label": KIND_LABEL[kind], "text": _price(value), "known_text": known,
                "dist_text": _dist(r["close"], value, adr, as_of)}

    minute = m["minute"]
    if minute:
        row["level"] = level(minute["kind"], minute["level"], _known(minute["kind"], minute.get("level_as_of")))
        row.update(_minute_words(minute, m["steps"]))
    elif ev:
        if ev["judged"] is None:
            row["level"] = {**level(m["kind"], ev["level"], _known(m["kind"], ev.get("known_day"))),
                            "dist_text": f"its level for the {_md(as_of)} session is not known"}
        else:
            row["level"] = level(m["kind"], ev["judged"], _known(m["kind"], ev["judged_known"]))
        row["undercut_text"] = (f"{_md(ev['undercut_day'])}, low {_price(ev['low'])}"
                                + (f" under {_price(ev['level'])}" if _moved(ev) else ""))
        if ev["reclaim_day"]:
            back = "same day" if ev["reclaim_day"] == ev["undercut_day"] else _md(ev["reclaim_day"])
            row["reclaim_text"] = (f"{back}, then back at or under it on {_md(ev['again_day'])}"
                                   if ev["state"] == SU.UNDERCUT else f"{back}, closed {_price(ev['reclaim_close'])}")
    elif m["kind"]:
        near = daily["near"][0]
        row["level"] = level(near["kind"], near["level"], _known(near["kind"], near.get("known_day")))

    daily_failed = ev is not None and ev["state"] == SU.FAILED
    if minute:
        pass
    elif daily_failed:
        row["fail_text"] = f"{_md(ev['failed_day'])}: the low was traded again"
    elif m["fail_today"]:
        row["fail_text"] = f"{word}, by {FIVE} {last['at']} ET: {_price(price)}, at or under the undercut low"
    elif m["source"] == SU.STOPPED:
        row["fail_text"] = f"Luk A+ {_md(m['session'])} was {STOPPED_TEXT}"

    note = None
    if m["under_level"]:                                        # today's price is compared with the level for today
        today = _price(m["level_now"])
        other = minute is not None and minute["kind"] != m["kind"]            # the cell shows the 1-minute level: name the daily one
        same = not other and row["level"] is not None and row["level"]["text"] == today
        note = ("under " + (f"{KIND_LABEL[m['kind']]} " if other else "") + ("this level" if same else f"{today}, its level for {word},")
                + f" at {last['at']}")
    age = _age_sec(last, session, now) if last else 0
    row["today_steps"] = _steps(m["steps"])
    row["last"] = {"text": _price(price), "at_text": f"{last['at']} ET, {FIVE}" if last else f"{_md(as_of)} close",
                   "age_text": f"{int(age // 60)} min old" if age > GC.STALE_AFTER_SEC else None,
                   "note": note, "live": False}
    row["rs"] = [{"n": x["n"], **{k: None if x[k] is None else round(x[k], 1) or 0.0 for k in ("vs_qqq", "vs_sector")}}
                 for x in r["rs"]]
    row.update(daily_text=_slopes(d), weekly_text=_slopes(w), spread_text=_spread(d), trend=SU.trend(d, w),
               rvol_text=None if r["rvol"] is None else f"{r['rvol']:.1f}× on {_md(as_of)}")

    room = AG.room_read(price, r["bands"], r["close"] if last else r["prev_close"]) if r["bands"] is not None else None
    of = f", bands of {_md(entry['bands_day'])}"
    if r["bands"] is None:
        row["room"] = {"text": None, "why": "no stored bands for this name" if entry["bands_day"] else
                       "the stored bands could not be read, or none are stored"}
    elif room is None:
        row["room"] = {"text": "clear above" + of, "why": None}
    elif room["state"] == "IN_BAND":
        row["room"] = {"text": f"in a band to {_price(room['target'])}{of}", "why": None}
    else:
        row["room"] = {"text": f"{_signed(room['room_pct_raw'])}% to {_price(room['target'])}{of}", "why": None}

    low, traded = (ev["low"] if ev else None), None
    if minute:
        low = minute.get("inval_level")
        traded = word if minute["stage"] == "invalidated" else None
        row["inval_text"] = ("no invalidation level: not back above on a 1-minute close yet" if low is None else
                             f"invalidation level {_price(low)} " + (f"was traded {traded}" if traded else "· low of day at the reclaim"))
    elif ev:
        traded = f"on {_md(ev['failed_day'])}" if daily_failed else (
            None if not m["fail_today"] else word if word == "today" else f"on {word}")
        row["inval_text"] = f"invalidation level {_price(low)} " + (f"was traded {traded}" if traded else "· the undercut low")
    elif m["state"] == SU.APPROACHING:
        row["inval_text"] = "no invalidation level: not undercut yet"
    else:
        row["inval_text"] = "no invalidation level: no undercut low. Luk's own stop is in the A+ line"
    risk = None if traded else SU.risk(price, low, adr)
    row["risk_text"] = risk and f"{risk['risk_pct']:.1f}% away" + (f" · {risk['wide_text']}" if risk["wide_text"] else "")
    ratio = room["room_pct_raw"] / risk["risk_pct"] if risk and room and room["state"] == "ROOM" and room["room_pct_raw"] > 0 else None
    row["rr_text"] = None if ratio is None else f"room ÷ risk {ratio:.1f}"
    run = (r["close"] / ev["low"] - 1.0) * 100.0 if ev and not minute and ev.get("low_as_of") else 0.0
    row["chase_text"] = (f"closed {run:.1f}% above that day's low: past his {LC.LUK_NO_CHASE_PCT:g}% line"
                         if run > LC.LUK_NO_CHASE_PCT else None)

    events = daily["events"]
    more = [k for k in SU.KINDS if (events.get(k) or {}).get("state") in (SU.FAILED, SU.FORMING, SU.UNDERCUT)
            and (minute or k != m["kind"])]
    row["others"] = [_other(k, events[k]) for k in more]
    if not ev:
        row["others"] += [f"{KIND_LABEL[x['kind']]} {_price(x['level'])}: approaching, {_dist(r['close'], x['level'], adr, as_of)}"
                          for x in daily["near"] if minute or x["kind"] != m["kind"]]
    if r["next"].get(SU.PDL) is not None:
        row["others"].append(f"Next session's prior-day low {_price(r['next'][SU.PDL])}")
    row["chips"] = list(m["chips"])
    row["failed_before_text"] = (f"an earlier reclaim failed {_md(ev['failed_before'])}" if ev and ev["failed_before"] else None)
    row["research"] = None
    if m["state"] == SU.FAILED:
        block = next((b for b in r["obs"] if b["hi"] < price), None)
        row["research"] = {"title": RESEARCH_TITLE,
                           "ob_text": block and f"Order block {_price(block['lo'])} to {_price(block['hi'])} from "
                                                f"{_md(block['day'])}, not traded through since",
                           "why": None if block else "no order block still intact under the price"}
    return row


def _steps(stages) -> list:
    if not stages:
        return []
    from . import undercut_view as UV
    return [f"{UV.KIND_LABEL[e['kind']]}: {UV.STEP_LABEL[e['stage']]} {e['bar_t'][11:16]} ET" for e in stages
            if e.get("stage") in UV.STEP_LABEL and e.get("kind") in UV.KIND_LABEL]


# ── the blocks around the rows ─────────────────────────────────────────────────────────────────────────────────
def _tier_rank(t) -> int:
    order = (SU.LEAD, SU.MEDIOCRE, SU.LAG)
    return order.index(t) if t in order else len(order)


def _sort_key(r: dict, m: dict) -> tuple:
    head = (_tier_rank(r["tier"]), _tier_rank(r["own_tier"]))
    if m["state"] == SU.APPROACHING:
        far = r["daily"]["near"][0]["dist_pct"]
        return head + ((0, far / r["adr20"]) if r["adr20"] else (1, far), r["symbol"])
    slow = r["rs"][-1]["vs_qqq"]
    return head + ((-date.fromisoformat(m["session"]).toordinal(),), slow is None, -(slow or 0.0), r["symbol"])


def _group_of(m: dict, as_of: str) -> str:
    if m["state"] == SU.FORMING and m["source"] == "daily" and m["session"] != as_of:
        return "forming_earlier"
    return m["state"]


def _groups(as_of: str, minute: bool) -> tuple:
    today = f"Closed back above on {_md(as_of)}" + (", or on a 1-minute close since" if minute else "")
    return (("confirmed", SU.CONFIRMED, "Luk A+ recorded. It does not mean the level was reclaimed.", True),
            ("forming", SU.FORMING, f"{today} · reclaim forming, no Luk A+", True),
            ("forming_earlier", SU.FORMING, f"Closed back above earlier in the last {SU.EVENT_SESSIONS} sessions, not traded "
                                            "back to the low", False),
            ("undercut", SU.UNDERCUT, "Undercut · early watch, not back above", True),
            ("approaching", SU.APPROACHING, "Approaching · pulling back toward a level", False),
            ("failed", SU.FAILED, "Failed · the low was traded again", False),
            ("stale", SU.STALE, "Not read or out of date", False))


def _since(entry: dict) -> str:
    start = entry["rotation"].get("start")
    return f" since {_md(start)}" if start else ""


def _differs(s: dict) -> Optional[bool]:
    """The stored tier is not the one the 5-session rank would give. None = that rank is not known for every sector."""
    from rotation import tracker as RT
    now = (s.get("by_rank") or {}).get(str(RT.WINDOW_FAST))
    return None if now is None or s["tier"] is None else now != s["tier"]


def _tier_words(s: dict, entry: dict) -> dict:
    """The stored tier in the source's own numbers beside the tier each window's rank would give. A label: it re-tiers nothing."""
    from rotation import tracker as RT
    fast, mid, slow = RT.WINDOW_FAST, LC.LUK_SECTOR_UC_MID_LEG, RT.WINDOW_SHORT
    since, against, by = _since(entry), entry["rotation"].get("benchmark"), s.get("by_rank") or {}
    place, rel, used = s.get("rank_since"), s.get("rel_since"), s.get("used")
    bits = [f"{place} of {s['of']}{since}" if place else f"place{since} not known",
            "return not known" if rel is None else
            f"{_signed(rel)} pts" + (f" {'to' if round(rel, 1) < 0 else 'over'} {against}" if against else ", benchmark not known"),
            f"{used} of {_names(s['names_n'])}" if used else "names used not known"]
    word = {n: TIER_WORD.get(by.get(str(n)), "not known") for n in (fast, mid, slow)}
    differs, rank = _differs(s), f"{s.get(f'rank_{fast}')} of {s['of']}"
    return {"source_text": "Hot Sectors: " + ", ".join(bits),
            "rank_tier_text": f"by rank: {fast}d {word[fast]} · {mid}d {word[mid]} (ETF) · {slow}d {word[slow]}", "differs": differs,
            "differs_text": f"tier and current rank disagree: {TIER_WORD[s['tier']]}{since}, {rank} over {fast} sessions" if differs else None,
            "differs_rank_text": f"{fast}d rank {rank}" if differs else None}


def _tier_note(entry: dict) -> Optional[str]:
    """Over ALL stored sectors, Lagging ones included, in the stored order."""
    from rotation import tracker as RT
    fast, sectors = RT.WINDOW_FAST, entry["sectors"]
    said = [(s, _differs(s)) for s in sectors]
    if all(d is None for _s, d in said):
        return f"{fast}-session ranks not known, so the tiers cannot be compared."
    off_ = [s for s, d in said if d]
    if not off_:
        return None
    return (f"Tier and current rank disagree in {len(off_)} of {len(sectors)} sectors. Stored tier{_since(entry)}, then {fast}-session rank: "
            + " · ".join(f"{s['name']} {TIER_WORD[s['tier']]}, {s[f'rank_{fast}']}" for s in off_)
            + ". The list follows the stored tier. Neither is measured.")


def _sector_rows(entry: dict, listed: dict, held: dict) -> list:
    from .sector_undercuts_build import SCOPES
    from rotation import tracker as RT
    lo, hi = LC.LUK_TIER_EMAS
    out = []
    for s in entry["sectors"]:
        if s["tier"] not in SCOPES[entry["scope"]]:
            continue
        rank = {k: s.get(k) if s.get(k) is not None else "not known" for k in ("rank_5", "rank_10", "rank_21")}
        etf = (f"ETF {ETF_WORD[s['etf_tier']]} its {lo} and {hi} EMA" if s.get("etf_tier") else "ETF not read")
        w = s.get("weekly") or {}
        fast = (w.get("emas") or [{}])[0]
        out.append({"name": s["name"], "etf": s["etf"], "tier": s["tier"], "tier_text": TIER_WORD[s["tier"]],
                    "context_text": f"{RT.WINDOW_FAST}-day heat {TONE_WORD.get(s.get('heat'), 'not known')} · {etf}",
                    "rank_text": f"{RT.WINDOW_FAST}d {rank['rank_5']} · {LC.LUK_SECTOR_UC_MID_LEG}d {rank['rank_10']} (ETF) · "
                                 f"{RT.WINDOW_SHORT}d {rank['rank_21']} of {s['of']}",
                    "weekly_text": f"weekly {w['order']['text']}, {fast['span']} {fast['slope']}" if w.get("order") else
                                   "weekly not known", "names_n": s["names_n"], "listed_n": listed.get(s["name"], 0),
                    "held_n": held.get(s["name"], 0), **_tier_words(s, entry)})
    return out


def _left_out(entry: dict, counts: dict) -> dict:
    lag = sorted((s for s in entry["sectors"] if s["tier"] == SU.LAG and s["names_n"]), key=lambda s: (-s["names_n"], s["name"]))
    unknown = entry["counts"].get("tier_unknown") or 0
    bits = [(counts["quiet"], "quiet"), (counts["back_long"], f"back above, {BACK_TEXT}"),
            (counts["no_sector"], "with no sector on file"), (unknown, "with a sector tier not known")]
    other = " · ".join(f"{n:,} {text}" for n, text in bits if n)
    here = entry["scope"] == "long"
    return {"label": "Not in this list",
            "lagging": [{"name": s["name"], "n": s["names_n"], "text": f"{s['name']} · {_names(s['names_n'])}"} for s in lag]
            if here else [], "link_text": "Lagging: research view" if here else "Leading and Mediocre list",
            "link_sub": SUBS["lagging" if here else "long"], "other_text": f"Not listed: {other}" if other else None}


def _quiet_why(sym: str, quiet: dict) -> str:
    return (f"back above a level it was {BACK_TEXT}" if quiet[sym] == SU.BACK_LONG else
            f"no undercut in the last {SU.EVENT_SESSIONS} sessions and not nearing a level")


def _elsewhere(sym: str, entry: dict, stale: set) -> str:
    if sym in stale:
        return "its saved bars are not read or out of date"
    if sym not in entry["elsewhere"]:
        return "not a Hot Sectors member"
    sector, tier = entry["elsewhere"][sym]
    if not sector:
        return "no sector on file"
    return f"{sector} is {TIER_WORD[tier]}" if tier else "sector tier not known"


def _outside(aplus: dict, entry: dict, listed: set, stale: set, quiet) -> list:
    """Every pullback A+ of the two sessions whose name has no row here, newest first, each with its own true reason."""
    def why(sym, a) -> str:
        if sym not in quiet:
            return _elsewhere(sym, entry, stale)
        return UNKNOWN_TEXT if a["state"] is None else _quiet_why(sym, quiet)
    rows = [(a["session"], a["at"] or "", sym, a) for sym, items in aplus.items() if sym not in listed
            for a in items if a["setup"] == SU.SETUP]
    rows.sort(key=lambda x: x[2])
    rows.sort(key=lambda x: x[:2], reverse=True)
    return [{"symbol": sym, "text": f"Luk A+ {_md(day)}{' ' + at + ' ET' if at else ''} · {why(sym, a)}"
             + (f" · {STOPPED_TEXT}" if a["state"] == SU.STOPPED else "")} for day, at, sym, a in rows]


def _market(entry: dict, session: date, qqq) -> str:
    q, day = entry["qqq"], _md(entry["as_of"])
    slow = max(ER.EMA_READ_SPANS)
    if q["ok"]:
        side = {ER.ABOVE: "above", ER.BELOW: "under", ER.AT: "at"}.get(q["side"].get(str(slow)))
        text = f"QQQ {day}: " + (f"{side} its {slow} EMA, {q['order']}" if side else "EMAs not known")
    else:
        text = f"QQQ {day}: not read"
    m5 = (((qqq or {}).get("rows") or {}).get("QQQ") or {}).get("m5") or {}
    if not m5.get("ok") or ((qqq.get("session") or {}).get("date")) != session.isoformat() or not m5.get("closes") \
            or m5.get("vwap") is None or not m5.get("bar_ms"):
        return text + " · no 5-minute read for this session"
    close, vwap = m5["closes"][-1], m5["vwap"]
    at = datetime.fromtimestamp(m5["bar_ms"] / 1000, ET).strftime("%H:%M")
    return f"{text} · 5-minute close {'above' if close > vwap else 'under' if close < vwap else 'at'} its VWAP at {at}"


def _today(stored: dict) -> str:
    fault, at = stored.get("fault"), stored.get("read_at") or {}
    hm = {k: v.astimezone(ET).strftime("%H:%M") for k, v in at.items()}
    order = [n for n, _fn in READERS]
    late = {n for n in order if fault and (fault == OVERDUE or order.index(n) >= order.index(fault))}

    def part(key: str, label: str) -> str:
        if stored.get(key) is not None:
            return f"{label} read {hm[key]} ET" + (" (the newest read failed)" if key in late else "")
        return f"{label} " + ("not read yet" if not fault else "could not be read" if fault in (key, OVERDUE) else "not read")

    if not fault and stored.get("aplus") is not None and stored.get("reads") is not None and hm["aplus"] == hm["reads"]:
        out = [f"Luk A+ and Luk's 5-minute closes read {hm['aplus']} ET"]
    else:
        out = [part("aplus", "Luk A+"), part("reads", "Luk's 5-minute closes")]
    minute = "1-minute undercut read"
    if not LC.LUK_UNDERCUT_ON:
        out.append(f"{minute}: not computed yet (reader off)")
    elif stored.get("events") == []:
        out.append(f"{minute}: not computed yet")
    else:
        out.append(part("events", "1-minute undercuts"))
    return " · ".join(out)


def _stale_text(entry: dict, expected: date, reason) -> Optional[str]:
    as_of, out = entry["as_of"], []
    if as_of != expected.isoformat():
        out.append(f"This list is of the {_md(as_of)} close. The one of {_md(expected.isoformat())} "
                   + ("could not be built and is tried again." if reason else "is being read."))
    if not entry["qqq"]["ok"]:
        why = str(entry["qqq"]["reason"] or "")
        out.append(f"Saved closes for {_md(as_of)} not in yet." if why.startswith(ER.STALE) or why == ER.NOT_CLOSED
                   else "QQQ could not be read, so no return is compared with it.")
    if entry["rotation"]["as_of"] != as_of:
        out.append(f"Hot Sectors members and tiers are from its {_md(entry['rotation']['as_of']) or 'undated'} scan.")
    if not entry["counts"].get("splits_read", True):
        out.append("The split list could not be read.")
    return " ".join(out) or None


def fold(entry: dict) -> list:
    """What this is, from the constants in force."""
    from .sector_undercuts_build import SCOPES
    from rotation import tracker as RT
    lo, hi = LC.LUK_TIER_EMAS
    start, sampled = (entry["rotation"].get(k) for k in ("start", "sampled"))
    n, cut = SU.EVENT_SESSIONS, entry["rotation"].get("cut")
    ends = f"first {cut[0]} and last {cut[1]}" if cut else "first and last few"
    check = []
    if SU.MEDIOCRE in SCOPES[entry["scope"]]:
        rule = _gate_rule()
        check = ["No strength check is on for the names of a Mediocre sector." if rule is None else
                 f"The Mediocre check: a stock of a Mediocre sector is shown first when {rule}. A view filter, unmeasured. The others are "
                 "one tap away, and one that cannot be read stays shown. Names of a Leading sector get no check. It touches no A+: a "
                 "name with a Luk A+ is not held back by this check."]
    return [
        "An observation, not a signal. UNMEASURED: nobody has tested whether a reclaim pays.",
        "Undercut: a session traded under the level after the close before it was at or above. Reclaim forming: a later or the "
        "same session's close back above it. A close back at or under the level returns it to undercut. Failed: the undercut low "
        "was traded again. Approaching: above the level and nearer to it than "
        f"{n} sessions ago.",
        f"Confirmed: only Luk's own stored pullback A+. That needs a low at or under the daily {LC.LUK_PULLBACK_DAILY_EMA} EMA and a "
        "break of the bar before; it does not need price back above a level. So the A+ has its own line, and the level facts "
        "beside it are separate.",
        f"Levels are fixed before each session: the daily {_and(str(x) for x in ER.EMA_READ_SPANS)} EMA of the close before, the "
        f"weekly {LC.LUK_WEEKLY_EMA} EMA and the low of the last complete week. An unfinished day or week never moves one. After a "
        "week with a missing session the two weekly levels are not known.",
        f"Undercuts of the last {n} sessions count. No minimum depth, tolerance or time limit is applied.",
        "Leading and Lagging are the first and last three sectors on Hot Sectors, by return against "
        f"{RT.BENCHMARK}{' since ' + str(start) if start else ''}. Mediocre is our word for the rest.",
        "How the tier is made: the median return of the names Hot Sectors used in a sector"
        + (f", at most {sampled} of them, evenly spaced" if sampled else "")
        + f", minus {RT.BENCHMARK}'s. The {ends} of that order are its two lists. The count of names used stands beside each sector.",
        f"How the by-rank word is made: the same {ends}, put on the rank of another window. {RT.WINDOW_FAST} and {RT.WINDOW_SHORT} sessions "
        f"rank the same medians; {LC.LUK_SECTOR_UC_MID_LEG} ranks the sector ETF's own return. A window that misses a sector ranks none. The "
        f"{RT.WINDOW_FAST}-session one is compared with the stored tier; it moves no name.",
        *check,
        f"A stock's own tier is its close against its own {lo} and {hi} EMA. Its return is compared with QQQ and with the median of "
        "every name read in its sector. The sector ranks come from Hot Sectors"
        + (f", whose medians use up to {sampled} sampled names." if sampled else "."),
        f"Luk's: the pullback A+, the weekly {LC.LUK_WEEKLY_EMA}, the {LC.LUK_NO_CHASE_PCT:g}% line and the two stop caps. Ajay's: leaving "
        "Lagging sectors out. Ours: the five-level list, the states and their order.",
        "Prices are stored ones with their time, not live. VWAP here starts at 9:30; Luk anchors his to a past bar.",
    ]


# ── the payload ────────────────────────────────────────────────────────────────────────────────────────────────
def _blank(state: str, scope: str, now: Optional[datetime]) -> dict:
    out = dict.fromkeys(KEYS)
    out.update(state=state, title=TITLES[scope], scope=scope, as_of=sessions_of(now or datetime.now(ET))[1].isoformat(),
               outside=[], sectors=[], groups=[], fold=[])
    return out


def off() -> dict:
    return dict(OFF)


def unavailable(text: str, scope: str = "long", *, now: Optional[datetime] = None) -> dict:
    """The full set of keys with nothing in it and the fault said out loud. The page asks again once a failed read may be
    tried again."""
    return {**_blank("unavailable", _scope(scope), now), "fault_text": text, "refresh_sec": GCT.FAIL_RETRY_SEC}


def _focus_text(sym: str, entry: dict, quiet: dict, stale: set) -> str:
    if sym in quiet:
        return f"{sym}: {_quiet_why(sym, quiet)}, so it is not listed"
    return f"{sym}: {_elsewhere(sym, entry, stale)}, so it is not in this list"


def build_payload(scope="long", full=False, focus="", *, now: Optional[datetime] = None, entry=None, stored=None, qqq=None) -> dict:
    """The served payload. Switch off → the off body, before anything is read."""
    if not LC.LUK_SECTOR_UC_ON:
        return off()
    now, scope, reason = now or datetime.now(ET), _scope(scope), None
    expected = sessions_of(now)[1]
    if entry is None:
        got = cached_or_start(scope, now)
        entry, reason = got["entry"], got["reason"]
        if got["state"] == "error":
            return unavailable(reason, scope, now=now)
        if entry is None:
            return {**_blank("warming", scope, now), "head_text": WARMING_TEXT, "refresh_sec": LC.LUK_NEXT_READ_SEC}
    if stored is None:
        stored = stored_reads(*sessions_of(now), now)

    as_of = entry["as_of"]
    session = next_market_day(date.fromisoformat(as_of))        # of THIS list: an older one is never read against today
    days = (as_of, session.isoformat())
    reads = {(d["symbol"], d["date"]): d for d in stored.get("reads") or []}
    aplus = _aplus_by_name(stored, reads, days)
    stages: dict = {}
    for e in stored.get("events") or []:
        if e["date"] == days[1] and e["stage"] in SU.STAGE_STATE:
            stages.setdefault(e["symbol"], []).append(e)

    want = (ER._syms([focus]) or [""])[0]
    placed: dict = {}
    held, held_by = {}, {}                                      # the Mediocre names that do not pass: in the payload, out of the first view
    med = {"med_pass": 0, "med_held": 0, "med_unknown": 0}
    kept = 0
    quiet, listed_by, stale = {}, {}, {r["symbol"] for r in entry["rows"] if "stale" in r}
    for r in entry["rows"]:
        sym = r["symbol"]
        if sym in stale:
            placed.setdefault("stale", []).append((((_tier_rank(r["tier"]), sym),), {
                "symbol": sym, "sector": r["sector"], "reason_text": r["stale"]}))
        else:
            doc = reads.get((sym, days[1]))
            last = _last_today(doc, session)
            fresh = last is not None and _age_sec(last, session, min(now, datetime.combine(
                session, rth_close_time(session), tzinfo=ET))) <= GC.STALE_AFTER_SEC
            m = SU.merge_today({**r["daily"], "next": r["next"]}, aplus=aplus.get(sym) or (), last=last,
                               luk_state=(((doc or {}).get("setups") or {}).get(SU.SETUP) or {}).get("state"),
                               stages=stages.get(sym), on_list=fresh)
            if m["state"] in (SU.QUIET, SU.BACK_LONG):
                quiet[sym] = m["state"]
                continue
            row, gate = _row(r, m, entry, session, last, now), SU.med_gate(r)
            row["gate"] = _gate(gate)
            failed = gate is not None and gate["pass"] is False
            hold = failed and not aplus.get(sym) and sym != want  # any Luk A+, and the name asked for, are not held back
            if hold:
                held_by[r["sector"]] = held_by.get(r["sector"], 0) + 1
            if gate is not None and (hold or not failed):
                med["med_held" if hold else "med_pass" if gate["pass"] else "med_unknown"] += 1
            kept += failed and not hold
            (held if hold else placed).setdefault(_group_of(m, as_of), []).append((_sort_key(r, m), row))
        listed_by[r["sector"]] = listed_by.get(r["sector"], 0) + 1

    groups, found = [], False
    for key, state, label, is_open in _groups(as_of, bool(LC.LUK_UNDERCUT_ON)):
        rows = [row for _k, row in sorted(placed.get(key) or [], key=lambda x: x[0])]
        here = [row for row in rows if row["symbol"] == want]
        rows = here + [row for row in rows if row["symbol"] != want]
        shown = rows if full else rows[:LC.LUK_UNDERCUT_ROWS_SHOWN]
        if any(row.get("aplus") for row in rows):               # a stopped one, or one whose outcome is not known
            label = label.replace("no Luk A+", "no live Luk A+ known")
        found = found or bool(here)
        behind = [row for _k, row in sorted(held.get(key) or [], key=lambda x: x[0])]
        served = behind if full else behind[:LC.LUK_UNDERCUT_ROWS_SHOWN]
        groups.append({"key": key, "state": state, "label": label, "n": len(rows), "open": is_open or bool(here),
                       "more_n": len(rows) - len(shown), "rows": shown, "held_n": len(behind),
                       "held_more_n": len(behind) - len(served), "held_rows": served})

    total = entry["counts"]["names"]
    counts = {"names": total, "listed": sum(g["n"] + g["held_n"] for g in groups), "quiet": sum(s == SU.QUIET for s in quiet.values()),
              "back_long": sum(s == SU.BACK_LONG for s in quiet.values()), "no_sector": entry["counts"]["no_sector"],
              **med}
    from . import tab as LT
    from .sector_undercuts_build import SCOPES
    from rotation import tracker as RT
    tiers = _and(TIER_WORD[t] for t in SCOPES[scope])
    built = str(entry["rotation"].get("built_at") or "")
    with_bands = sum(1 for r in entry["rows"] if r.get("bands") is not None)
    listed = {row["symbol"] for g in groups if g["key"] != "stale" for part in (placed, held) for _k, row in part.get(g["key"]) or []}
    older = as_of != expected.isoformat()
    again = GCT.FAIL_RETRY_SEC if reason else LC.LUK_NEXT_READ_SEC if older else None
    out = _blank("ok", scope, now)
    out.update(
        as_of=as_of, head_text=f"Closes through {_md(as_of)} · {tiers} sectors · {_names(total)}",
        left_out=_left_out(entry, counts),
        gate_note=_gate_note(counts, kept, stored) if SU.MEDIOCRE in SCOPES[scope] else None, tier_note=_tier_note(entry),
        outside=_outside(aplus, entry, listed, stale, quiet), market_text=_market(entry, session, qqq), today_text=_today(stored),
        sort_text=("Leading sectors first, then the stock's own tier" if len(SCOPES[scope]) > 1 else "The stock's own tier first")
                  + f", then newest, then {RT.WINDOW_SHORT}-session return over QQQ.",
        sectors=_sector_rows(entry, listed_by, held_by), counts=counts, groups=groups,
        focus=None if not want else {"symbol": want, "text": None if found else _focus_text(want, entry, quiet, stale)},
        coverage_text=f"{total - len(stale):,} of {_names(total)} read to {_md(as_of)} · room bands for {with_bands:,} of {total:,}"
                      + (f" · members from the {built[5:10]} {built[11:16]} scan" if built else " · scan time not known"),
        stale_text=_stale_text(entry, expected, reason), fold=fold(entry),
        refresh_sec=again or (GC.PASS_CADENCE_SEC if LT.session_for(now)[2] else None))
    return out


__all__ = ["build_payload", "cached_or_start", "stored_reads", "index_now", "off", "unavailable", "fold", "sessions_of"]
