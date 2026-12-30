"""🥇 Luk undercut / reclaim — the served payload of GET /chart-maps/undercut (2026-12-30, spec luk-undercut §3.4, W3).

Stored docs in, words out. At most three reads of one collection; it never writes, never fetches, computes no level and
judges no stage. The runner lives in the cron container, so "the collection is empty" is a normal answer here ("not read
yet"), and a store that cannot be read is `unavailable`, never "nothing happened".

WHAT IS COUNTED. Names the last run still read FOR THAT LIST: a name whose bars were read only as a Golden Cross name is not
on the Luk list, whatever its older rows say. A row of a name that run did not read sits under "last known" with the time of
its last read, whatever its stage, and is in no count. VWAP rows are their own part. Counts are names, not rows.

A chain whose name got a split in this session is no longer continued (`undercut_run`): its row keeps its stored numbers
and says "price scale changed: not continued" in place of the invalidation words. Stored docs are never changed.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

from chart_maps import ema_reads as ER
from chart_maps.gajjala import constants as GC

from . import constants as LC

log = logging.getLogger("chart_maps.luk.undercut_view")

TITLE_OFF = "Undercut · reclaim"
TITLE = "Undercut · reclaim · observation, unmeasured"
OFF = {"state": "off", "title": TITLE_OFF}
FAULT_TEXT = "The stored reads could not be opened."
SPANS = tuple(ER.EMA_READ_SPANS)
LUK, GOLDEN = "luk_pass", "golden_cross"

GROUPS = (("confirm_5m", "Reclaimed · first 5-min close after it was above", "plain"),
          ("reclaim_1m", "Reclaimed on a 1-min close · first 5-min close not in yet", "plain"),
          ("unconfirmed_5m", "Reclaimed · first 5-min close after it was back at or under", "plain"),
          ("breach", "Undercut · no 1-min close back above in the bars read", "warn"),
          ("invalidated", "Reclaimed, then traded that low of day again", "plain"))
FURTHEST = ("invalidated", "confirm_5m", "unconfirmed_5m", "reclaim_1m", "breach")
STEP_LABEL = {"breach": "undercut", "reclaim_1m": "1-min close back above", "confirm_5m": "first 5-min close above",
              "unconfirmed_5m": "first 5-min close back at or under", "invalidated": "low traded again"}
LAST_KNOWN = "Not read any more · last known"
VWAP_LABEL = "VWAP from 9:30 · nearly every stock does this"
KIND_LABEL = {**{f"ema{n}": f"Daily {n} EMA" for n in SPANS}, "vwap": "VWAP from 9:30", "pdl": "Prior-day low",
              "orl": "Opening-range low"}
WHY_TEXT = {"ema_unknown": "saved daily bars missing, old or not proven closed",
            "split_today": "a split takes effect this session", "no_daily_facts": "Luk's daily facts not ready",
            "no_first_candle": "no first 1-minute candle", "no_vwap": "no VWAP from 9:30"}
COHORT_LABEL = {LUK: "Luk pass list", GOLDEN: "Golden Cross board · research"}
COHORT_BARE = {LUK: "The names the Luk pass reads.", GOLDEN: "The Golden Cross board."}
COHORT_TAIL = {LUK: "Not the full Hot Sectors / high-beta list.",
               GOLDEN: "Research only: no watch list, cap or Luk rule changes."}
GOLDEN_PROBLEM = "the Golden Cross board could not be read; tried again next pass"
SCALE_CHANGED = "price scale changed: not continued"
SIDE_WORD = {ER.ABOVE: "above", ER.BELOW: "under", ER.AT: "at"}
NOT_YET, NO_READ = "Not read yet: the 5-minute reader has not run since this was switched on.", "No read yet this session."
BEFORE_OPEN = "Starts with the 9:30 candles."
NOTHING, NOTHING_THAT_DAY = "No undercut recorded yet today.", "No undercut recorded that session."


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _md(d) -> str:
    return str(d or "")[5:10]


def _price(x) -> str:
    from chart_maps.gajjala.ledger import _px
    return f"${_px(x)}"


def _pct(close, level) -> Optional[float]:
    return round((close / level - 1.0) * 100.0, 2) if close is not None and level else None


def _lag(sec, after: str) -> Optional[str]:
    if sec is None:
        return None
    m = (int(sec) + 30) // 60
    if m <= 0:
        return f"seen under 1 min after the {after}"
    return f"seen {m} min after the {after}" if m < 120 else f"seen {m // 60} h {m % 60:02d} min after the {after}"


def _names(rows) -> int:
    return len({r["symbol"] for r in rows})


def _spans(join: str) -> str:
    head = [str(n) for n in SPANS]
    return ", ".join(head[:-1]) + f" {join} {head[-1]}"


def _context(ev: dict) -> list:
    c = ev.get("context") or {}
    slopes = c.get("slopes") or {}
    known = {n: w for n in SPANS if (w := (slopes.get(str(n)) or {}).get("word")) not in (None, ER.UNKNOWN)}
    if known:
        text = " · ".join(f"{n}{' EMA' if i == 0 else ''} {known.get(n, 'not known')}" for i, n in enumerate(SPANS))
        out = [f"{text} ({c.get('slopes_lookback')} sessions to {_md(c.get('slopes_as_of'))})"]
    else:
        out = ["EMA slopes not known"]
    sec = c.get("sector") or {}
    heat = sec.get("heat")
    if heat:
        tone = {"hot": "hot", "cold": "cold"}.get(heat.get("tone"), "flat")
        out.append(f"{heat.get('group')}: {tone} sector, {heat.get('window')} ({_md(heat.get('as_of'))})")
    else:
        name = sec.get("industry") or sec.get("name")
        out.append(f"{name}: sector heat not known" if name else "sector not on file")
    q = c.get("qqq")
    if q:
        side = SIDE_WORD.get(q.get("side"))
        out.append(f"QQQ {q.get('bar_t')}: 5-min close {side} its VWAP" if q.get("state") == "ok" and side
                   else "QQQ read unavailable")
    return out


def _level_note(ev: dict, today: bool) -> str:
    fixed = "fixed today" if today else "fixed that day"
    if ev["kind"] == "vwap":
        return f"VWAP at {ev['level_as_of'][11:]}, moves every minute"
    if ev["kind"] == "orl":
        return f"low of the 9:30 candle, {fixed}"
    return f"{'low' if ev['kind'] == 'pdl' else 'close'} of {_md(ev['level_as_of'])}, {fixed}"


def _inval(ev: dict) -> str:
    if ev["stage"] == "breach":
        return "no invalidation level defined: not reclaimed yet"
    if ev.get("inval_level") is None:
        return "invalidation level not known"
    if ev["stage"] == "invalidated":
        return f"traded {_price(ev['inval_level'])} again at {ev['bar_t'][11:]} · low of day at the reclaim"
    return f"invalidation level {_price(ev['inval_level'])} · low of day at the reclaim"


def fold() -> list:
    """What this is, from the constants in force."""
    cad, candle = GC.PASS_CADENCE_SEC // 60, LC.LUK_ORH_CANDLE_MIN
    limits = (("LUK_UNDERCUT_MIN_DEPTH_PCT", "minimum depth"), ("LUK_UNDERCUT_MAX_BARS", "time limit"),
              ("LUK_UNDERCUT_REARM", "re-arm"))
    free = ", ".join(f"no {w}" for n, w in limits if getattr(LC, n) is None)
    notset = ", ".join(w for n, w in limits if getattr(LC, n) is not None)
    line = ((free[:1].upper() + free[1:] + ": ") if free else "") + "one of each per level per day."
    if notset:
        line += f" Set but not built, so nothing is recorded: {notset}."
    own_bars = ("Golden Cross names the Luk pass did not load are read intraday from their own 1-minute bars."
                if LC.LUK_UNDERCUT_GOLDEN_BARS_ON else
                "Golden Cross names are read intraday only when the Luk pass already loaded their bars.")
    golden = [f"{own_bars} All of them get the daily read: a new close under the {_spans('or')} EMA, seen before the next open."]
    return [
        "An observation, not a signal. It orders nothing, rings nothing and changes no A+. UNMEASURED: nobody has tested "
        "whether a reclaim pays.",
        "Undercut: a finished 1-minute candle closes under the level after the one before closed at or above it. Regular "
        "hours only.",
        "Reclaim: a later finished 1-minute candle closes back above. Then the first 5-minute candle to finish after it is "
        "read once. Neither says where the price is now.",
        line,
        f"Levels: daily {_spans('and')} EMA of the last finished session, VWAP from 9:30, the prior-day low, the low of the "
        f"first {candle}-minute candle. Each is its own row. Daily support is not built.",
        f"Bars are read every {cad} minutes, so a row is usually a few minutes behind its candle. Each row says how far. A "
        "row says found late when an earlier read should have had it.",
        "Counts are names the last read still had. A name can be in two groups with two levels. A name that left the list "
        "is not read, so its later moves are unknown: it sits under last known.",
        "VWAP sits apart: nearly every stock closes under it at some point in a day.",
        *(golden if GOLDEN in _keys() else [])]


# ── rows and parts ─────────────────────────────────────────────────────────────────────────────────────────────
def _cohorts_of(evs: list) -> list:
    held = {k for e in evs for k in e.get("cohorts") or []}
    return [k for k in _keys() if k in held]


def _row(chain: dict, *, on_list: set, last_read: dict, split_names: set, today: bool) -> dict:
    """One (symbol, kind) from its stored stages."""
    from .undercut import STAGES
    from .undercut_run import SCALED_KINDS
    ev = next(chain[s] for s in FURTHEST if s in chain)
    sym, kind = ev["symbol"], ev["kind"]
    steps = sorted(chain.values(), key=lambda e: (e["bar_t"], STAGES.index(e["stage"])))
    on = sym in on_list
    seen = last_read.get(sym)
    return {"id": f"{ev['date']}|{sym}|{kind}", "symbol": sym, "cohorts": _cohorts_of(list(chain.values())), "kind": kind,
            "kind_label": KIND_LABEL[kind], "stage": ev["stage"], "level": ev["level"], "level_text": _price(ev["level"]),
            "level_note": _level_note(ev, today), "close": ev["bar_close"], "close_text": _price(ev["bar_close"]),
            "vs_level_pct": _pct(ev["bar_close"], ev["level"]),
            "steps": [{"stage": e["stage"], "label": STEP_LABEL[e["stage"]], "bar_et": e["bar_t"][11:],
                       "frame": e["bar_frame"], "lag_text": _lag(e.get("lag_sec"), "bar"), "late": e.get("late")}
                      for e in steps],
            "inval_text": SCALE_CHANGED if sym in split_names and kind in SCALED_KINDS else _inval(ev),
            "context": _context(ev), "on_list": on,
            "last_read_text": None if on or not seen else f"last read {seen} ET", "_t": ev["bar_t"]}


def _ordered(rows: list) -> list:
    from .undercut import KINDS
    rows = sorted(rows, key=lambda r: (r["symbol"], KINDS.index(r["kind"])))
    return sorted(rows, key=lambda r: r["_t"], reverse=True)    # stable: newest bar, then symbol, then level


def _block(rows: list, cap: Optional[int]) -> dict:
    shown = rows if cap is None else rows[:cap]
    return {"names_n": _names(rows), "rows_n": len(rows), "rows": [{k: v for k, v in r.items() if k != "_t"} for r in shown],
            "more_n": len(rows) - len(shown)}


def _part(rows: list, cap: Optional[int]) -> dict:
    rows = _ordered(rows)
    on = [r for r in rows if r["on_list"]]
    return {"groups": [{"stage": s, "label": label, "tone": tone, **_block([r for r in on if r["stage"] == s], cap)}
                       for s, label, tone in GROUPS],
            "last_known": {"label": LAST_KNOWN, **_block([r for r in rows if not r["on_list"]], cap)}}


def _vwap_part(rows: list, cap: Optional[int]) -> dict:
    return {"label": VWAP_LABEL, "names_n": _names([r for r in rows if r["on_list"]]), **_part(rows, cap)}


# ── blocks ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _kinds(rows: list, counts: Optional[dict]) -> list:
    out = []
    for key, label in KIND_LABEL.items():
        c = (counts or {}).get(key)
        why = (c or {}).get("unavailable") or {}
        out.append({"key": key, "label": label, "names_n": _names([r for r in rows if r["on_list"] and r["kind"] == key]),
                    "read_n": c["read_n"] if c else None, "unavailable_n": sum(why.values()) if c else None,
                    "unavailable_text": _unread(why), "under_since_open_n": c["under_since_open_n"] if c else None})
    return out


def _unread(why: dict) -> Optional[str]:
    return " · ".join(f"{n} not read: {WHY_TEXT.get(w, 'reason not known')}" for w, n in why.items() if n) or None


def _cohort(key: str, run_row: Optional[dict], members: Optional[dict]) -> dict:
    out = {"key": key, "label": COHORT_LABEL[key], "n": None, "text": f"{COHORT_BARE[key]} {COHORT_TAIL[key]}",
           "problem_text": None}
    if key == LUK:
        if run_row:
            out["n"] = run_row["n"]
            out["text"] = f"{out['n']} names: the ones the Luk pass read this time. {COHORT_TAIL[key]}"
        return out
    # how much of the universe the board's build could judge: a short or partial build must be visible
    out.update({k: (members or {}).get(k) for k in ("scanned_n", "stale_n", "no_bars_n")})
    if members:
        out["n"] = len(members["members"])
        floor = members.get("floor_usd")
        text = (f"{out['n']} names from the Golden Cross board, closes through {_md(members['as_of'])}"
                + (f", ${floor / 1e6:g}M+ a day" if floor else "") + ".")
        if members.get("stale_n"):
            text += f" {members['stale_n']:,} of {members['scanned_n']:,} not judged: old saved bars."
        out["text"] = f"{text} {COHORT_TAIL[key]}"
    if run_row and run_row.get("state") == "error":
        out["problem_text"] = GOLDEN_PROBLEM
    return out


def _daily_row(ev: dict) -> dict:
    n = ev["kind"][3:]
    return {"id": f"{ev['date']}|{ev['symbol']}|{ev['kind']}", "symbol": ev["symbol"], "cohorts": _cohorts_of([ev]),
            "kind": ev["kind"], "kind_label": KIND_LABEL[ev["kind"]], "stage": ev["stage"],
            "text": f"daily close under the {n} EMA on {_md(ev['date'])}", "level_text": _price(ev["level"]),
            "close_text": _price(ev["bar_close"]), "vs_level_pct": _pct(ev["bar_close"], ev["level"]),
            "lag_text": _lag(ev.get("lag_sec"), "close"), "late": ev.get("late"), "context": _context(ev)}


def _daily(evs: list, run_row: Optional[dict], prev_iso: str) -> Optional[dict]:
    if not run_row and not evs:
        return None
    rows = [_daily_row(e) for e in sorted(evs, key=lambda e: (e["symbol"], list(KIND_LABEL).index(e["kind"])))]
    return {"as_of": prev_iso, "label": f"Closed under a daily EMA on {_md(prev_iso)} · new that day",
            "read_n": (run_row or {}).get("daily_read_n"), "unavailable_text": _unread((run_row or {}).get("daily_unavailable") or {}),
            "names_n": _names(rows), "rows_n": len(rows), "rows": rows}


def _members(doc: Optional[dict], run: Optional[dict], run_row: Optional[dict], prev_iso: str) -> Optional[dict]:
    if not doc:
        return None
    read = set((run_row or {}).get("names_read") or [])
    started = bool(run and run.get("bars_through"))
    sides = (run_row or {}).get("sides") or {}
    rows = []
    for m in doc["members"]:
        sym = m["symbol"]
        if sym in read:
            state, text = "read", "read intraday"
        elif started:
            state, text = "no_bars", "not monitored intraday: no bars loaded for this name"
        else:
            state, text = "not_started", "starts with the 9:30 candles"
        s = sides.get(sym)
        rows.append({"symbol": sym, "cross_date": m["cross_date"], "cross_text": f"crossed {_md(m['cross_date'])}",
                     "intraday": state, "intraday_text": text,
                     "sides_text": f"{_md(prev_iso)} close: " + (" · ".join(
                         f"{SIDE_WORD[s[str(n)]]} {n}" if s.get(str(n)) in SIDE_WORD else f"{n} not known" for n in SPANS)
                         if s else "not read")})
    n_read = sum(r["intraday"] == "read" for r in rows)
    return {"n": len(rows), "read_n": n_read, "text": f"{n_read} of {len(rows)} read intraday", "rows": rows}


def _summary(run: dict, rows: list, on_luk: set, daily: list, members: Optional[dict], prev_iso: str) -> str:
    luk = [r for r in rows if r["symbol"] in on_luk and LUK in r["cohorts"]]
    by = {s: _names([r for r in luk if r["stage"] == s and r["kind"] != "vwap"]) for s in FURTHEST}
    text = (f"Luk list at {run['at_et']}, names: {by['confirm_5m']} first 5-min close above · {by['reclaim_1m']} reclaimed on "
            f"1-min · {by['breach']} no reclaim")
    text += f" · {by['unconfirmed_5m']} slipped back" if by["unconfirmed_5m"] else ""
    text += f" · {by['invalidated']} low traded again" if by["invalidated"] else ""
    text += f" · VWAP apart: {_names([r for r in luk if r['kind'] == 'vwap'])}"
    if GOLDEN not in _keys():
        return text
    read = f"{members['read_n']} of {members['n']} read intraday" if members else "board not read"
    return f"{text} | Golden Cross: {read} · {_names(daily)} new daily closes under an EMA on {_md(prev_iso)}"


def _run(status: Optional[dict], session: date, now) -> Optional[dict]:
    from . import tab as LT
    from chart_maps.gajjala import tab as GT
    if not status or status.get("date") != session.isoformat():
        return None
    at = GT._hhmm(GT._at_utc(status))
    through = (status.get("bars_through") or "")[11:] or None
    failed = status.get("state") == "error"
    stale = LT.pass_stale(status, None, now)
    if stale:
        text = f"stale: last read {at} ET"
    elif failed:
        text = f"last tried {at} ET"
    else:
        text = f"read {at} ET" + (f" · bars through {through}" if through else "")
    return {"at_et": at, "bars_through_et": through, "stale": stale, "text": text,
            "problem_text": f"the last read failed ({status.get('error')})" if failed else None}


# ── the payload ────────────────────────────────────────────────────────────────────────────────────────────────
def _payload(cohort: str, kind: str, cap: Optional[int], now, *, status=None, members_doc=None, evs=(),
             fault: Optional[str] = None) -> dict:
    from catalysts.medical.reaction import prev_market_day
    from .undercut import DAILY_STAGE, STAGES
    from .tab import session_for
    session, today, in_window = session_for(now)
    iso, prev_iso = session.isoformat(), prev_market_day(session).isoformat()
    run = _run(status, session, now)
    ran = status if run else {}
    by_cohort = ran.get("cohorts") or {}
    on = {k: set(c.get("names_read") or []) for k, c in by_cohort.items()}
    chains: dict = {}
    for e in evs:
        if e["date"] == iso and e["stage"] in STAGES:
            chains.setdefault((e["symbol"], e["kind"]), {})[e["stage"]] = e
    rows = [_row(c, on_list=on.get(cohort) or set(), last_read=ran.get("last_read") or {}, split_names=set(ran.get("split_names") or []),
                 today=today) for c in chains.values()]
    daily = [e for e in evs if e["date"] == prev_iso and e["stage"] == DAILY_STAGE]
    mine = [r for r in rows if cohort in r["cohorts"]]
    vwap = [r for r in mine if r["kind"] == "vwap"]
    if kind == "vwap":
        main, apart = _vwap_part(vwap, cap), None
    elif kind:
        main, apart = _part([r for r in mine if r["kind"] == kind], cap), None
    else:
        main, apart = _part([r for r in mine if r["kind"] != "vwap"], cap), _vwap_part(vwap, cap)
    golden_row = by_cohort.get(GOLDEN)
    members = _members(members_doc, status if run else None, golden_row, prev_iso)
    failed = bool(run and run["problem_text"])
    empty = None
    if not mine and not fault and not failed:
        empty = (NOT_YET if not status else NO_READ if not run else BEFORE_OPEN if not run["bars_through_et"]
                 else NOTHING if today else NOTHING_THAT_DAY)
    return {"state": "unavailable" if fault else "ok", "title": TITLE, "session": iso,
            "session_label": "today" if today else f"last session, {_md(iso)}", "run": run,
            "summary_text": _summary(run, rows, on.get(LUK) or set(), daily, members, prev_iso) if run and not failed else None,
            "cohort": cohort, "cohorts": [_cohort(k, by_cohort.get(k), members_doc) for k in _keys()],
            "kind": kind, "kinds": _kinds(mine, (by_cohort.get(cohort) or {}).get("kinds")), "main": main, "vwap": apart,
            "daily": _daily([e for e in daily if GOLDEN in e["cohorts"]], golden_row, prev_iso) if cohort == GOLDEN else None,
            "members": members if cohort == GOLDEN else None, "empty_text": empty, "fold": fold(),
            "refresh_sec": LC.LUK_NEXT_READ_SEC if in_window else None, "fault_text": fault}


def _keys() -> tuple:
    """The lists this page can name, in the constant's order."""
    return tuple(k for k in LC.LUK_UNDERCUT_COHORTS if k in COHORT_LABEL) or (LUK, GOLDEN)


def _asked(cohort, kind) -> tuple:
    names = _keys()
    return (cohort if cohort in names else names[0]), (kind if kind in KIND_LABEL else "")


def unavailable(text: str, *, cohort: str = "", kind: str = "", now: Optional[datetime] = None) -> dict:
    """The full payload with nothing in it and the fault said out loud."""
    return _payload(*_asked(cohort, kind), None, now, fault=text)


def build(cohort: str = "", kind: str = "", full: bool = False, *, now: Optional[datetime] = None, coll=None) -> dict:
    """The served payload. Switch off → the off body, before the store is even imported."""
    if not LC.LUK_UNDERCUT_ON:
        return dict(OFF)
    from catalysts.medical.reaction import prev_market_day
    from . import undercut_store as US
    from .tab import session_for
    now = now or datetime.now(ER.ET)
    cohort, kind = _asked(cohort, kind)
    try:
        c = coll if coll is not None else US.handle()
        if c is None:
            raise RuntimeError("no store")
        session = session_for(now)[0]
        status, members = US.read_status(c), US.read_members(c, session.isoformat())
        evs = US.events(c, session, prev_market_day(session))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk undercut: stored reads failed: %s", type(exc).__name__)
        return unavailable(FAULT_TEXT, cohort=cohort, kind=kind, now=now)
    return _payload(cohort, kind, None if full else LC.LUK_UNDERCUT_ROWS_SHOWN, now, status=status, members_doc=members,
                    evs=evs)


__all__ = ["OFF", "FAULT_TEXT", "SCALE_CHANGED", "fold", "build", "unavailable"]
