"""🔔 The setup watch — the Luk tab's draft list (spec §3.8, 2026-12-30). Reads only: the recorded events, the run doc and
the latest engine reads of the same names. No write, no price lookup.

ONE ROW PER NAME AND SETUP, at its furthest state on file. A stored number carries the time it was read (`then`); when the
latest read differs, both are served (`now`). A row counts as current when its engine read is as new as the last run or
newer: anything else sits in "No longer forming" with the engine's own reason, and the summary counts current rows only.

A recorder that never ran (the pass's process not rebuilt) is said in words, never shown as an empty board; a store that
could not be opened is `unavailable`, never "nothing recorded".
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from statistics import median
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from chart_maps.luk import store as LST
from chart_maps.luk import tab as TB

from . import classify as CL
from . import compose as CO
from . import constants as WC
from . import sources as SRC
from . import store as SWS

log = logging.getLogger("chart_maps.setup_watch.view")

TITLE = "Luk alerts (draft)"
FAULT_TEXT = "The stored alerts could not be opened."
MODE_TEXT = {"shadow": "Recorded only. Nothing is sent to your phone.",
             "notify": "Only a confirmed opening range A+ can ring your phone. Everything else is recorded only."}
EMPTY_NOT_BUILT = "No record yet: the 5-minute pass is not running this version. It needs its own rebuild."
EMPTY_BEFORE = "Starts with today's first pass."
EMPTY_NONE = "Nothing recorded yet today."
NOTHING_STANDING = "nothing standing right now"
GROUPS = (("aplus", "Confirmed A+ · the engine's own call", "aplus", False),       # key, label, tone, closed
          ("forming", "Opening range forming · not A+", "potential", False),
          ("potential", "Other setups forming · not A+", "potential", False),
          ("earlier", "Broke before we saw it", "muted", True),
          ("ended", "No longer forming", "muted", True),
          ("new", "New on a list since 9:30", "muted", False))
FURTHEST = {CL.CONFIRMED: 4, CL.EARLIER: 3, CL.EXPIRED: 2, CL.ARMED: 2, CL.FORMING: 1, CL.BUILDING: 1}
STATE_LABEL = {CL.CONFIRMED: "A+", CL.EARLIER: "broke earlier", CL.EXPIRED: "window over", CL.FORMING: "forming",
               CL.BUILDING: "building", CL.ARMED: "armed", CL.NEW: "new"}
LIST_LABELS = {**{f"luk_{k}": f"Luk · {CO.LUK_LIST_LABELS[k]}" for k in ("premarket", "leader", "potent")},
               "luk_board": "Luk · Board", "gajjala": "Gajjala"}
TIMING_TEXT = {"late": "late", "unverified": "price not confirmed"}
NO_CHANNEL_TEXT = "Draft only: no phone channel for this type"
FIRST_15_TEXT = f"inside Gajjala's first {GC.NO_TRADE_AFTER_OPEN_MIN} minutes"
WHY_TEXT = {"mode_shadow": "recording only", "config": "a setting is not valid",
            "state_not_chosen": "this type is not chosen for sending", "no_channel": "no phone channel for this type",
            "gajjala_own_route": "Gajjala's own alerts cover it", "reread_only": "seen on a board re-read, not a ring read",
            "daily_not_judged": "no daily bars yet", "limit_not_chosen": "no age limit chosen", "late": "seen too late",
            "unverified": "the last trade did not confirm it", "outside_rth": "outside regular hours",
            "closed_day": "market closed", "older_route_live": "the older Luk alert is on",
            "gajjala_first_15": FIRST_15_TEXT, "cooldown": "this name already rang today",
            "replayed_clock": "a replayed pass", "pass_over_budget": "the pass ran too long"}
PUSH_TEXT = {"pushed": "Sent", "claimed": "Send started, no answer recorded", "no_target": "Not sent: no device asks for it",
             "failed": "Send failed"}


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def off_payload() -> dict:
    return {"state": "off", "title": TITLE}


def _payload(session, is_today: bool, **over) -> dict:
    limit = CL._limit()
    out = {"state": "ok", "title": TITLE, "mode": WC.mode(), "mode_text": MODE_TEXT.get(WC.mode()),
           "limit_text": "Age limit for a send: " + ("not chosen" if limit is None else f"{limit:g} s"),
           "session": None if session is None else session.isoformat(),
           "session_label": None if session is None else ("today" if is_today else f"{session:%a} {session.day} {session:%b}"),
           "run": None, "summary_text": None, "latency_text": None, "not_aplus_text": None, "groups": [],
           "pre_new_n": None, "pre_new_text": None, "unscreened_n": None, "unscreened_text": None, "empty_text": None,
           "fold": fold(), "refresh_sec": WC.REFRESH_SEC, "fault_text": None}
    out.update(over)
    return out


def unavailable(now=None) -> dict:
    """The body of a store that could not be opened: the same keys, no group."""
    try:
        session, is_today, _w = TB.session_for(now)
    except Exception:                                           # noqa: BLE001
        session, is_today = None, False
    return _payload(session, is_today, state="unavailable", fault_text=FAULT_TEXT)


# ── the fold, built from the constants ───────────────────────────────────────────────────────────────────────────
def fold() -> list:
    a, b, s = WC.LATENCY["1m"], WC.LATENCY["5m"], WC.STUDY
    pct = f"{s['mean_pct']:.2f}%".replace("-", "−")
    first15 = GC.NO_TRADE_AFTER_OPEN_MIN
    daily = "daily bars on file, " if WC.REQUIRE_DAILY else ""
    hold = ", and a name on both boards is held in those minutes" if WC.HOLD_GAJJALA_FIRST_15 else ""
    gg_join = "nothing here is ever sent for Gajjala"
    return [
        "A record of what the engines already decided. It changes no A+, no stop and no order.",
        f"Opening range: the high of the first {LC.LUK_ORH_CANDLE_MIN:g}-minute candle. 1-minute candles count until "
        f"{DT._open_plus(LC.LUK_ORH_SWITCH_MIN):%H:%M}, 5-minute candles until "
        f"{DT._open_plus(LC.LUK_TRIGGER_WINDOW_END_MIN):%H:%M}.",
        "Forming: not broken yet. Confirmed A+: the engine's own call on that pass. Broke before we saw it: the name "
        "joined late, or a read was missed. Names often join because they have already run, so this group is hindsight.",
        "One row per name and setup. Its numbers are from the time shown; when the latest read differs, both are shown.",
        f"Candles are read every {GC.PASS_CADENCE_SEC // 60} minutes. From {WC.LATENCY['from']} to {WC.LATENCY['to']} a "
        f"1-minute break was seen {a[0]} s after its candle (median of {a[1]}), a 5-minute break {b[0]} s ({b[1]}).",
        f"A send needs all of: notify mode, an age limit, {daily}a last trade after the candle, still above the trigger "
        f"and within {LC.LUK_NO_CHASE_PCT:g}% of the low of day.",
        "New names: what is on a list at the first read, or after a restart or a gap, is the starting list. Luk names "
        "count only once they are screened on daily bars.",
        f"Gajjala: no potential is recorded in the first {first15} minutes, " + (f"{gg_join}{hold}." if hold
                                                                                else f"and {gg_join}."),
        f"Tested over {s['sessions']} sessions ({s['from']} to {s['to']}), {s['n']} breaks: {pct} a trade on average, no "
        "edge shown."]


# ── the latest engine read of a row ──────────────────────────────────────────────────────────────────────────────
def _is_current(at, last_at) -> bool:
    """An engine read made at or after the last run's read of that feed (a newer pass, or his own 🔄 scan, counts). A
    clock that is missing on either side is not current."""
    return CL.utc(at) is not None and CL.utc(last_at) is not None and not CL.newer(last_at, at)


def _latest_luk(doc, setup: str, last_at) -> dict:
    """{current, at, state, read, plan, over} of the name's stored Luk read. `over` = the engine still says forming
    (or broke after the window) with his window ended, judged on that read's own clock."""
    if not isinstance(doc, dict):
        return {"current": False, "at": None}
    r = (doc.get("setups") or {}).get(setup) if isinstance(doc.get("setups"), dict) else None
    r = r if isinstance(r, dict) else {}
    at, state = doc.get("updated_at"), r.get("state")
    over = setup == WC.ORH_SETUP and (
        (state == "forming" and (CL.utc(at) is None or CL.window_over(doc.get("as_of_bar_t5"), at)))
        or (state == "listed" and r.get("listed_why") == DT.window_why()))
    return {"current": _is_current(at, last_at), "at": at, "state": state, "kind": None, "over": over,
            "listed_why": r.get("listed_why"), "reason": r.get("reason"),
            "plan": {k: r.get(k) for k in ("trigger", "stop", "risk_pct", "r_usd")}}


def _latest_gg(pot, last_at) -> dict:
    last = pot.get("last") if isinstance(pot, dict) and isinstance(pot.get("last"), dict) else None
    if last is None:
        return {"current": False, "at": None}
    return {"current": _is_current(last.get("at"), last_at), "at": last.get("at"), "state": last.get("state"),
            "kind": last.get("kind"), "over": False, "listed_why": None, "reason": last.get("reason"),
            "plan": CL.plan_from(last.get("trigger"), last.get("stop"))}


def _numbers(at_et, plan: dict) -> dict:
    trig = CO.GA._px(plan.get("trigger")) if CL.num(plan.get("trigger")) is not None else None
    return {"at_et": at_et, "trigger": trig, "stop": CO.stop_words(plan.get("stop"), plan.get("risk_pct")),
            "r": CO.r_words(plan.get("r_usd"))}


def _standing(ev: dict, cur: dict) -> bool:
    """The latest read still says what a waiting row says."""
    if not cur.get("current") or ev["state"] not in (CL.FORMING, CL.BUILDING, CL.ARMED):
        return False
    if ev["board"] == "gajjala":
        return cur.get("kind") in GC.POTENTIAL_KINDS
    return cur.get("state") == "forming" and not cur.get("over")


def _group_of(ev: dict, cur: dict) -> str:
    if ev["state"] == CL.CONFIRMED:
        return "aplus"
    if ev["state"] == CL.EARLIER:
        return "earlier"
    if _standing(ev, cur):
        return "forming" if ev["family"] == CL.ORH else "potential"
    return "ended"


def _not_read(ev: dict, cur: dict) -> str:
    return f"not read since {CL.hhmm(cur.get('at')) or CO.clock(ev.get('pass_at')) or '—'}"


def _moved_on(ev: dict, cur: dict) -> str:
    """What the latest read says instead (spec §3.8 `end_text`, first match)."""
    state = cur.get("state")
    if not cur.get("current"):
        return _not_read(ev, cur)
    if ev["board"] == "gajjala":
        return PT.state_word(state, cur.get("kind"))
    if ev["state"] == CL.EXPIRED or cur.get("over"):
        return f"his first {LC.LUK_TRIGGER_WINDOW_END_MIN:g} minutes ended without a break"
    if state == "listed":
        return f"broke, not A+: {cur.get('listed_why')}"
    if state in ("aplus", "triggered"):
        return "the engine now calls it A+: see its card"
    if state == "stopped":
        return "broke as A+, then traded its stop"
    return f"no longer set up: {cur.get('reason') or 'no reason given'}"


def _now_text(ev: dict, cur: dict, group: str) -> Optional[str]:
    if not cur.get("current"):
        return _not_read(ev, cur)
    if group == "forming" or (group == "potential" and ev["board"] == "luk"):
        words = "still forming"
    elif group == "potential":
        words = PT.state_word(cur.get("state"), cur.get("kind"))
    elif cur.get("state") in ("aplus", "triggered"):
        words = "broke, above its stop"
    elif cur.get("state") == "stopped":
        words = "traded its stop"
    else:
        words = _moved_on(ev, cur)
    return f"{CL.hhmm(cur['at'])}: {words}"


# ── one row ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _labels(lists) -> list:
    return [LIST_LABELS[k] for k in LIST_LABELS if k in (lists or {})]


def _quote_text(ev: dict) -> Optional[str]:
    q = ev.get("quote")
    if not isinstance(q, dict):
        return None
    head, st = CO.last_trade(q), q.get("state")
    if head is None:
        return "no last trade in the snapshot"
    near = f"within {LC.LUK_NO_CHASE_PCT:g}% of the low of day"
    if st == "confirmed" and ev["state"] in CL.TERMINAL:
        words = f"above the trigger, {near}"
    elif st == "confirmed":
        words = "at the trigger" if CL._D(q["px"]) == CL._D(ev["trigger"]) else "still under the trigger"
    else:
        words = {"past_no_chase": f"more than {LC.LUK_NO_CHASE_PCT:g}% above the low of day",
                 "not_above_trigger": "not above the trigger", "already_through": "already above the trigger",
                 "older_than_bar": "older than the candle"}.get(st)
    return f"{head}: {words}" if words else head


def _send_text(ev: dict) -> str:
    push, why = ev.get("push"), ev.get("why_not") or []
    if isinstance(push, dict):
        if push.get("state") == "held":
            return f"Not sent: {push.get('reason') or 'held'}"
        return PUSH_TEXT.get(push.get("state"), PUSH_TEXT["claimed"])
    if ev["family"] == CL.POT and ev["board"] == "gajjala":
        own = ev.get("own_route") or {}
        how = f"rang {own['at_et']}" if own.get("push_state") and own.get("at_et") else (
            f"held: {own['held']}" if own.get("held") else None)
        return "Gajjala's own alerts cover this one" + (f" ({how})" if how else "")
    if ev["state"] == CL.EARLIER:
        return "Not sent: broke before we saw it"
    if "no_channel" in why:
        return NO_CHANNEL_TEXT + (f" · {FIRST_15_TEXT}" if "gajjala_first_15" in why else "")
    return "Not sent: " + (" · ".join(WHY_TEXT[c] for c in why if c in WHY_TEXT) or "no reason recorded")


def _row(ev: dict, cur: Optional[dict], group: str) -> dict:
    """The served row. `cur` None = the latest read could not be opened: its words are null, the stored ones served."""
    member = ev["family"] == CL.MEM
    draft = ev.get("draft") or {}
    seen_s, bar = CO.clock(ev.get("seen_at"), "%H:%M:%S"), CO.bar_hhmm(ev.get("bar_t"))
    label = STATE_LABEL.get(ev["state"], ev["state"])
    out = {"id": f"{ev['date']}|{ev['symbol']}|{ev['setup']}", "symbol": ev["symbol"],
           "setup_label": None if member else " ".join(b for b in CO.meta(ev["board"], ev["setup"]) if b),
           "state": ev["state"], "state_label": label, "lists": _labels(ev.get("lists")),
           "then": None, "now": None, "now_text": None, "end_text": None, "time_text": None, "age_text": None,
           "timing": ev.get("timing"), "timing_text": TIMING_TEXT.get(ev.get("timing")), "quote_text": None,
           "met": list(ev.get("met") or []), "missing": list(ev.get("missing") or []),
           "source_text": " · ".join(v for v in (ev.get("sources") or {}).values() if v), "send_text": _send_text(ev),
           "draft": {"title": draft.get("title"), "body": draft.get("body")}}
    if member:
        out["time_text"] = f"first seen {CO.clock(ev.get('seen_at'))}"
        return out
    if group == "ended" and ev["state"] != CL.EXPIRED:
        out["state_label"] = f"was {label}"
    out["then"] = _numbers(CO.clock(ev.get("pass_at")), ev)
    first = (ev.get("own_route") or {}).get("first_seen_et")
    out["time_text"] = " · ".join(b for b in (f"{bar} candle" if bar else None, f"seen {seen_s}" if seen_s else None,
                                              f"Gajjala first saw it {first}" if first else None) if b)
    age = CO.age_words(ev.get("lag_sec"))
    out["age_text"] = f"{age} after the candle" if age else None
    out["quote_text"] = _quote_text(ev)
    if cur is None:
        return out
    if cur.get("current") and CL.num(cur["plan"].get("trigger")) is not None:
        latest = _numbers(CL.hhmm(cur["at"]), cur["plan"])
        if any(latest[k] != out["then"][k] for k in ("trigger", "stop", "r")):
            out["now"] = latest
    if group == "ended":
        out["end_text"] = _moved_on(ev, cur)
    else:
        out["now_text"] = _now_text(ev, cur, group)
    return out


# ── the texts ────────────────────────────────────────────────────────────────────────────────────────────────────
def _run_block(run: dict, now) -> dict:
    at = CL.utc(run.get("at"))
    through = run.get("bars_through_et")
    said = [str(p) for p in run.get("problems") or []]
    if run.get("mode") != WC.mode():
        said.insert(0, f"the pass ran in {run.get('mode')} mode, this page is set to {WC.mode()}")
    return {"at_et": CL.hhmm(at), "bars_through_et": through,
            "stale": bool(TB.pass_stale({"date": run.get("date"), "at": run.get("at")}, None, now)),
            "text": f"read {CL.hhmm(at)} ET" + (f" · bars through {through}" if through else ""),
            "problem_text": " · ".join(said) or None}


def _latency_text(docs: list, is_today: bool) -> str:
    def part(frame: str, words: str) -> str:
        lags = [CL.num(d.get("lag_sec")) for d in docs if d.get("state") == CL.CONFIRMED and d.get("frame") == frame]
        lags = [v for v in lags if v is not None]
        return f"{words} " + (f"{CO.age_words(median(lags))} ({len(lags)})" if lags else "none yet")
    return f"{'Today' if is_today else 'That day'}, A+ candle to seen: {part('1m', '1-minute')} · {part('5m', '5-minute')}"


def _not_aplus_text(run: Optional[dict]) -> Optional[str]:
    n = ((run or {}).get("counts") or {}).get("not_aplus") or {}
    chase, wide = int(n.get("chase") or 0), int(n.get("stop_too_wide") or 0)
    if not chase + wide:
        return None
    bits = [f"{chase} past the {LC.LUK_NO_CHASE_PCT:g}% no-chase rule" if chase else None,
            f"{wide} stop too wide" if wide else None]
    return _n(chase + wide, "more broke but is not A+", "more broke but are not A+") + ": " + ", ".join(b for b in bits if b)


def _summary(rows: list, new_n) -> str:
    """Current rows that still hold, then the new names. Zero parts are left out."""
    up = sum(1 for g, _e, cur in rows if g == "aplus" and cur and cur.get("current")
             and cur.get("state") in ("aplus", "triggered"))
    forming, other = (sum(1 for g, _e, _c in rows if g == k) for k in ("forming", "potential"))
    bits = [_n(up, "A+ above its stop", "A+ above their stop") if up else None,
            _n(forming, "opening range forming", "opening ranges forming") if forming else None,
            _n(other, "other setup forming", "other setups forming") if other else None,
            _n(new_n, "new name since 9:30", "new names since 9:30") if new_n else None]
    return " · ".join(b for b in bits if b) or NOTHING_STANDING


# ── the build ────────────────────────────────────────────────────────────────────────────────────────────────────
def _furthest(docs: list) -> list:
    """One event per (name, setup): the furthest state on file; a tie → the later one."""
    best: dict = {}
    for d in docs:
        k = (d.get("symbol"), d.get("setup"), d.get("board"))
        rank = (FURTHEST.get(d.get("state"), 0), str(d.get("seen_at") or ""))
        if k not in best or rank > best[k][0]:
            best[k] = (rank, d)
    return [d for _r, d in best.values()]


def _latest_reads(evs: list, feeds: dict, session, st, gg) -> dict:
    """{event _id: its latest engine read | None when that store could not be read}. Each board on its own."""
    out: dict = {}
    luk = [e for e in evs if e["board"] == "luk"]
    pots = [e for e in evs if e["board"] == "gajjala"]
    if luk:
        try:
            docs = SRC.luk_latest(st if st is not None else LST.default(), session, sorted({e["symbol"] for e in luk}))
            last = (feeds.get("luk_setups") or {}).get("last_at")
            out.update({e["_id"]: None if docs is None else _latest_luk(docs.get(e["symbol"]), e["setup"], last)
                        for e in luk})
        except Exception as exc:                                # noqa: BLE001
            log.warning("setup watch view: latest Luk reads failed: %s", type(exc).__name__)
    if pots:
        try:
            docs = (gg if gg is not None else GS.default()).potentials(session)
            last = (feeds.get("gg_potentials") or {}).get("last_at")
            by = {(d.get("symbol"), d.get("setup")): d for d in docs or [] if isinstance(d, dict)}
            out.update({e["_id"]: None if docs is None else _latest_gg(by.get((e["symbol"], e["setup"])), last)
                        for e in pots})
        except Exception as exc:                                # noqa: BLE001
            log.warning("setup watch view: latest Gajjala reads failed: %s", type(exc).__name__)
    return out


def _count(c, iso: str, phase: str) -> Optional[int]:
    try:
        return SWS.count(c, iso, CL.MEM, phase)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch view: count failed: %s", type(exc).__name__)
        return None


def _newest(docs: list) -> list:
    out = sorted(docs, key=lambda d: (str(d.get("symbol") or ""), str(d.get("setup") or "")))
    out.sort(key=lambda d: str(d.get("seen_at") or ""), reverse=True)
    return out


def _empty_text(run, any_rows: bool, session, st) -> Optional[str]:
    if any_rows:
        return None
    if run is not None:
        return EMPTY_NONE
    try:
        latest = (st if st is not None else LST.default()).latest_cron_pass()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch view: pass read failed: %s", type(exc).__name__)
        latest = None
    ran = isinstance(latest, dict) and latest.get("date") == session.isoformat()
    return EMPTY_NOT_BUILT if ran else EMPTY_BEFORE


def build(now=None, *, full: bool = False, coll=None, st=None, gg=None) -> dict:
    """The route's body. Mode off → the two-key off body before any store is asked. `full` = every row."""
    if WC.mode() == "off":
        return off_payload()
    now = now if isinstance(now, datetime) else datetime.now(timezone.utc)
    session, is_today, _in_window = TB.session_for(now)
    iso = session.isoformat()
    c = coll if coll is not None else SWS.handle()
    if c is None:
        return unavailable(now)
    limit = None if full else int(WC.ROWS_SHOWN)
    try:
        ok, run = SWS.read_run(c, iso)
        if not ok:
            return unavailable(now)
        docs = SWS.setups(c, iso)
        members = SWS.members(c, iso, limit=limit)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("setup watch view: events read failed: %s", type(exc).__name__)
        return unavailable(now)
    run = run if isinstance(run, dict) else None
    feeds = (run or {}).get("feeds") or {}
    evs = _furthest([d for d in docs if isinstance(d, dict)])
    latest = _latest_reads(evs, feeds, session, st, gg)
    rows = [(_group_of(e, latest.get(e["_id"]) or {}), e, latest.get(e["_id"])) for e in evs]
    new_n, pre_n = _count(c, iso, "rth"), _count(c, iso, "pre")
    unscreened = (feeds.get("luk_list") or {}).get("unscreened")
    un_n = len(unscreened) if isinstance(unscreened, list) else 0
    groups = []
    for key, label, tone, closed in GROUPS:
        if key == "new":
            shown, n = [_row(e, None, key) for e in members], len(members) if new_n is None else new_n
        else:
            mine = _newest([e for g, e, _c in rows if g == key])
            n, shown = len(mine), [_row(e, latest.get(e["_id"]), key) for e in (mine if limit is None else mine[:limit])]
        groups.append({"key": key, "label": label, "tone": tone, "closed": closed, "n": n,
                       "more_n": max(0, n - len(shown)), "rows": shown})
    any_rows = bool(evs or members or pre_n)
    return _payload(session, is_today, run=_run_block(run, now) if run else None,
                    summary_text=_summary(rows, groups[-1]["n"]) if any_rows else None,
                    latency_text=_latency_text(docs, is_today) if run or any_rows else None,
                    not_aplus_text=_not_aplus_text(run), groups=groups, pre_new_n=pre_n,
                    pre_new_text=(f"{_n(pre_n, 'name', 'names')} joined before 9:30, not listed here" if pre_n else None),
                    unscreened_n=un_n,
                    unscreened_text=(f"{_n(un_n, 'more name', 'more names')} passed through Luk's list with no daily bars "
                                     "yet: not screened, not listed" if un_n else None),
                    empty_text=_empty_text(run, any_rows, session, st))
