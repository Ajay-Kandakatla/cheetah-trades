"""Common Watch: Luk, long and short, his intraday entries (contract 3.2, spec 1.13, 2026-12-26). Reads what his pass
stored, writes nothing, sends nothing.

Ajay via Dot, 2026-12-26: "Never promote prior-session triggered/stopped cards ... into confirmed A+", and 12-25: "categorize
Luk intraday separately from explicitly documented overnight/swing plans". So the row is his entry, for today, inside his
own window; it leaves the open list at the regular close, which ends the watch and is no exit of his. The overnight plan
is one line of words. His A+ alerts are in shadow, so the label says so, and a short is a list row only.

The day's collection holds every name of the day, most of them older than the last pass, so the first test is always who
wrote the read and when. Never called here: `luk.tab.build` (it walks the track record), any push, claim or lease."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Optional

from catalysts.medical import reaction as RX
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as LDT
from chart_maps.luk import store as LS
from chart_maps.luk import tab as LT
from chart_maps.luk.variant import LUK
from common_watch import constants as CC
from common_watch import exits as X
from common_watch import schema as SC
from sepa import daily_range as DR
from sepa import deal_status as DS

from . import _day as D

SOURCE = CC.LUK
DOC_KEYS = ("on_demand", "refresh_only", "as_of_bar_t1", "as_of_bar_t5")
READ_KEYS = ("state", "frame", "trigger", "stop", "risk_pct", "entry_bar_t", "criteria", "reason", "listed_why", "lod",
             "as_of_bar_t")
PER_NAME_ERRORS = ("read:", "short:")        # one name failed; the others were read
SETUPS = {D.LONG: LC.SETUPS, D.SHORT: LC.LUK_SHORT_SETUPS}
APLUS_LABEL = "A+ (shadow)"
SHORT_LABEL = "observed: short broke down, list only"
UNKNOWN_LABEL = "observed: broke out, not confirmed"
DEAL_TEXT, DEAL_NEED = "Needs a deal check", "deal check"
KIND = "luk_tile"


def default_readers() -> SimpleNamespace:
    return SimpleNamespace(store=LS.default, deals=D.load_deals, minutes=EO.read_minutes, ranges=DR.blocks)


# ── the reads ──────────────────────────────────────────────────────────────────────────────────────────────────────
def stamp(now, rd=None) -> tuple:
    rd = rd or default_readers()
    return (LT.session_for(now)[0].isoformat(),) + D.pass_stamps(rd.store())


def _name(doc: dict, side: str) -> Optional[dict]:
    n = D.trim(doc, DOC_KEYS, READ_KEYS)
    return n and {**n, "side": side, "setups": {k: r for k, r in n["setups"].items() if k in SETUPS[side]}}


def _short_docs(st, iso: str) -> list:
    """Not `short_reads()`: the store turns a read fault into [] there."""
    try:
        return [d for d in D.handle(st.short_reads_coll()).find({"date": iso}) if isinstance(d, dict)]
    except SC.SourceUnreadable:
        raise
    except Exception as exc:                                        # noqa: BLE001
        raise SC.SourceUnreadable(type(exc).__name__) from exc


def read(now, rd=None) -> dict:
    rd = rd or default_readers()
    st, iso = rd.store(), LT.session_for(now)[0].isoformat()
    latest, cron = D.passes(st)
    names = [n for n in ([_name(d, D.LONG) for d in D.read_docs(st, iso)]
                         + [_name(d, D.SHORT) for d in _short_docs(st, iso)]) if n and n["setups"]]
    return {"session": iso, "latest": latest, "cron": cron, "names": names, "deals": rd.deals()}


# ── the clock ──────────────────────────────────────────────────────────────────────────────────────────────────────
def ends_at(session: date) -> datetime:
    """His day ends at the regular close: 16:00, 13:00 on a half day."""
    return datetime.combine(session, RX.rth_close_time(session), tzinfo=GT.ET)


def session_live(now, iso: str) -> bool:
    session, is_today, in_window = LT.session_for(now)
    return bool(is_today and in_window and session.isoformat() == iso and GT._et(now) < ends_at(session))


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _words(side: str, setup: str) -> str:
    return (LC.LUK_SHORT_LABELS if side == D.SHORT else LT.SUB_META)[setup][1]


def _unjudged(x: dict) -> bool:
    """A check his detector passes with a part of it not judged: it says so only in the value's words."""
    return LDT.ADR_UNKNOWN_WHY in str(x.get("value") or "")


def _judged_only(r: dict) -> tuple:
    """(the read with every unjudged check at no verdict, the reasons). His own rule and state are not changed."""
    crits = [x for x in r.get("criteria") or [] if isinstance(x, dict)]
    if not any(_unjudged(x) for x in crits):
        return r, []
    return {**r, "criteria": [{**x, "ok": None} if _unjudged(x) else x for x in crits]}, [LDT.ADR_UNKNOWN_WHY]


def _refused(c: dict, n: dict, r: dict) -> Optional[str]:
    """None when the stored A+ may be called that NOW, else why not."""
    clock = c["pass"]["clock"]
    if c["pass"]["kind"] != "live":
        return c["pass"]["text"]
    age = D.read_age(n, clock)
    if age != D.NEW_READ:
        return D.UNFINISHED_TEXT if age == D.OPEN_READ else "the last pass did not re-read it"
    if n["on_demand"] or not D.by_cron(n, clock):
        return "read by a scan started by hand, not by the five-minute pass"
    if n["refresh_only"]:
        return "re-read for the board only, its entry was not judged"
    if any(str(e).split(":", 1)[1:] == [n["symbol"]] for e in (c["pass"]["cron"].get("errors") or [])):
        return "the last pass could not read it"
    bar = GA.bar_close_et(r.get("entry_bar_t"))
    if bar is None or bar.date() != c["session"]:
        return "its entry bar is not from this session"
    if not GA.pushable(r, {"1m": n["as_of_bar_t1"], "5m": n["as_of_bar_t5"]}, now=c["now"], variant=LUK):
        return f"broke {D.hhmm(r['entry_bar_t'])} ET, the entry window has passed"
    return None


def _state(c: dict, n: dict, setup: str, r: dict, unknown: list) -> Optional[dict]:
    side, st = n["side"], LT.served_state(r, c["session"])
    watch = LT.watch_of({"symbol": n["symbol"]}, setup, r, c["ctx"], exited=False)
    stale = {"state": "missed", "state_label": D.MISSED_LABEL, "fold": "stale"}
    if st == "stopped":
        return {"state": "invalidated", "state_label": D.STOPPED_LABEL, "fold": "failed",
                "why_not": [f"stop traded after the {D.hhmm(r.get('entry_bar_t'))} bar"]}
    if st == "listed":
        why = [r["listed_why"]] if r.get("listed_why") else []
        if LT._listed_kind(r.get("listed_why")) == "chase":
            return {"state": "missed", "state_label": D.MISSED_LABEL, "fold": "extended", "why_not": why}
        return {"state": "invalidated", "state_label": "a rule failed", "fold": "failed", "why_not": why}
    if st == "triggered":
        return {**stale, "state_label": "triggered earlier",
                "why_not": [watch["history_text"] or f"broke on the {D.hhmm(r.get('entry_bar_t'))} bar"]}
    if st not in ("aplus", "forming"):
        return None
    if watch["ended"] is not False or watch["history_only"] is not False:
        return {**stale, "why_not": [watch["ended_text"] or watch["history_text"] or "his window could not be read"]}
    if not D.plan_ok(side, r.get("trigger"), r.get("stop")):
        return {"state": "invalidated", "state_label": D.FAILED_LABEL, "fold": "failed", "why_not": [D.NO_PLAN_TEXT]}
    if st == "aplus":
        no = _refused(c, n, r)
        if no == D.UNFINISHED_TEXT:
            return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "forming", "why_not": [no]}
        if no is not None:
            return {**stale, "why_not": [no]}
        until = D.iso_et(GA.bar_close_et(r["entry_bar_t"]) + timedelta(seconds=GA.max_entry_age_sec(LUK)))
        if side == D.SHORT:
            return {"state": "observed", "state_label": SHORT_LABEL, "fresh_until": until,
                    "why_not": ["no chase limit of his on file for a short"]}
        if unknown:                                                  # D3: anything unknown is never confirmed
            return {"state": "observed", "state_label": UNKNOWN_LABEL, "fresh_until": until, "why_not": list(unknown)}
        return {"state": "confirmed", "state_label": APLUS_LABEL, "fresh_until": until}
    ps = c["pass"]
    if ps["kind"] != "live" or D.read_age(n, ps["clock"]) == D.OLD_READ:
        return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "stale", "why_not": [D.STALE_READ_TEXT]}
    until = ps["clock"]["c_at"] + timedelta(seconds=GV.stale_after_sec(LUK))
    word = "under" if side == D.SHORT else "over"
    need = f"a {GV.frame_minutes(r.get('frame') or LUK.primary, LUK)}-min bar {word} {GT._px(r['trigger'])}"
    return {"state": "armed", "state_label": D.ARMED_LABEL, "fresh_until": D.iso_et(until), "missing": [need],
            "why_not": ["not triggered yet"]}


def _zone(side: str, r: dict) -> Optional[dict]:
    """His own chase line, long only: a short has none on file."""
    lod, trig = GT._f(r.get("lod")), GT._f(r.get("trigger"))
    if side == D.SHORT or lod is None or lod <= 0 or trig is None:
        return None
    hi = float(LG._D(lod) * (1 + LG._D(LC.LUK_NO_CHASE_PCT) / 100))
    return {"lo": trig, "hi": hi, "rule": f"trigger to {LC.LUK_NO_CHASE_PCT:g}% over the low of day"} if hi > trig else None


def _deal(sym: str, c: dict, kw: dict) -> dict:
    """His plan is held overnight, so the swing rule stays: a dated review, or no top slot (spec 1.11)."""
    check = DS.for_pivot(DS.deal_status(sym, c["now"], doc=c["deals"]), c["session"]) if c["deals"] else None
    if check is None:
        kw = {**kw, "unknown": kw["unknown"] + [D.DEALS_UNREAD_TEXT]}
    kw = D.to_deal_fold({**kw, "deal": D.deal_of(check)})
    if kw["fold"] is None and kw["deal"]["status"] != DS.CLEAR_REVIEWED:
        kw = {**kw, "why_not": kw["why_not"] + [DEAL_TEXT], "missing": kw["missing"] + [DEAL_NEED]}
    return kw


def _row(c: dict, n: dict, setup: str, r: dict) -> Optional[dict]:
    from chart_maps.luk import charts as LCH
    r, unknown = _judged_only(r)
    got = _state(c, n, setup, r, unknown)
    if got is None:
        return None
    sym, side = n["symbol"], n["side"]
    kw = _deal(sym, c, {"fold": None, "why_not": [], "unknown": unknown, "missing": [], "fresh_until": None, **got})
    lv, tf = D.levels(r), LCH.default_tf(setup)
    return SC.row(
        setup_key=D.key_of(c["iso"], sym, SOURCE, side, setup), strategy=SOURCE, side=side, setup=setup,
        setup_words=_words(side, setup), symbol=sym, playbook=CC.PLAYBOOK[SOURCE], hold="overnight_documented",
        native_state=r["state"], zone=_zone(side, r), **lv, **D.evidence(r), plan_note=X.LUK_PLAN_NOTE,
        exit_text=X.luk(side, GT._px(lv["stop"]) if lv["stop"] is not None else None),
        as_of=D.bar_iso(r.get("as_of_bar_t") or n["as_of_bar_t5"]),
        chart=SC.chart(KIND, D.chart_url(SOURCE, sym, setup), tf, LCH.option_label(tf)), **kw)


# ── the block ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _ordered(names: list):
    """(name, setup, read) in his tab's own order, the long side first inside one state."""
    def key(x):
        k = LT._order_key({"state": x[2].get("state"), "entry_bar_t": x[2].get("entry_bar_t"), "symbol": x[0]["symbol"]})
        return k[:1] + (x[0]["side"] == D.SHORT,) + k[1:]
    return sorted(((n, s, r) for n in names for s, r in n["setups"].items()), key=key)


def _history(raw: dict) -> list:
    close, rows = ends_at(date.fromisoformat(raw["session"])), []
    for n, setup, r in _ordered(raw["names"]):
        st = r["state"]
        if st == "stopped":
            words = D.STOPPED_LABEL
        elif st in LT.TRADE_STATES:
            words = D.ENDED_LEFT_TEXT
        elif st == "listed":
            words = "listed, session ended" + (f": {r['listed_why']}" if r.get("listed_why") else "")
        elif st == "forming":
            words = D.never_triggered_text(n, close)
        else:
            continue
        rows.append(D.history_row(n, r, n["side"], _words(n["side"], setup), words))
    return rows


def _coverage(raw: dict) -> dict:
    p = D.this_pass(raw)
    if p is None or not isinstance(p.get("n_read"), int):
        return {"n": None, "of": None, "text": f"{len(raw['names'])} names on file, no pass on file today"}
    n, sl = p["n_read"], p.get("shortlist") if isinstance(p.get("shortlist"), dict) else {}
    parts = [sl.get("n"), sl.get("capped_n")]
    if not all(isinstance(x, int) for x in parts):
        return {"n": n, "of": None, "text": f"{n:,} names read by the {D.hhmm(p['at'])} pass"}
    return {"n": n, "of": sum(parts),
            "text": f"{n:,} of {sum(parts):,} shortlisted names read by the {D.hhmm(p['at'])} pass"}


def _ctx(raw: dict, now) -> dict:
    session = date.fromisoformat(raw["session"])
    return {"now": now, "session": session, "iso": raw["session"], "deals": raw["deals"],
            "ctx": {"trades": {}, "now": now, "session": session, "is_today": True},
            "pass": D.pass_state(raw, now, session=session, open_et=LC.LUK_PASS_OPEN_ET, v=LUK,
                                 minor=lambda e: e.startswith(PER_NAME_ERRORS))}


def judge(raw: dict, now) -> dict:
    notes = [X.luk_overnight(D.LONG), X.luk_overnight(D.SHORT)]
    if not session_live(now, raw["session"]):
        out = D.over(raw, _history(raw), notes=notes)
        return out if out["status"] == "no_data" else {**out, "coverage": _coverage(raw)}
    c = _ctx(raw, now)
    rows = [x for x in (_row(c, *item) for item in _ordered(raw["names"])) if x]
    return D.in_session(raw, c["pass"], _coverage(raw), rows, notes=notes)


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _tile(doc: dict, side: str, setup: str, row: Optional[dict], latest_at, ctx: dict) -> dict:
    """His tab's own tile. Unless the page calls the row confirmed, the A+ word is on nothing: not the state, not the mark."""
    r = dict(doc["setups"][setup])
    ok = row is not None and row["state"] == "confirmed"
    if r.get("state") == "aplus" and not ok:
        r["state"] = LT.TRADE_STATES[1]
    doc = {**doc, "setups": {**doc["setups"], setup: r}}
    if side == D.SHORT:
        from chart_maps.luk import short_cards as SCD
        t = SCD.tile_of(doc, setup, caps={}, latest_at=latest_at, ctx=ctx)
        if row is None or row["state"] != "observed":
            t["lines"] = SCD.lines({**r, "state": "listed"})         # a level, never the entry wording
    else:
        t = LT.tile_of(doc, setup, caps={}, latest_at=latest_at, ctx=ctx)
    if not ok:
        t["markers"] = [{**m, "label": "entry"} if m.get("label") == "A+" else m for m in t["markers"]]
        t["state_label"] = row["state_label"] if row else \
            D.STOPPED_LABEL if r.get("state") == "stopped" else "session ended"
        t["not_rung_text"] = None
    return t


def _add_emas(t: dict, rd) -> None:
    """2026-12-28, a drawing only: the 5-min 50 EMA beside his 9 and 21, on `ema_overlay` of this built tile. A reader
    object with no `minutes` = no overlay and no read."""
    from chart_maps.luk import card_frames as LCF
    EO.attach_minutes([(t, LUK.primary)], prior_sessions=LC.LUK_HOURLY_SESSIONS, reader=getattr(rd, "minutes", None),
                      labels=LCF.ema_labels(LUK.primary))


def chart(symbol, setup, now, rd=None) -> dict:
    """Contract 2.3: the stored face of the card. Its other frames come from his tab's own frames route."""
    from chart_maps.luk import charts as LCH
    side = D.SHORT if setup in LC.LUK_SHORT_SETUPS else D.LONG
    base = {"state": "error", "source": SOURCE, "symbol": symbol, "setup": setup, "kind": KIND, "frame": None,
            "frame_label": None, "as_of": None, "reason": None, "payload": None}
    sym = GS.broker_symbol(symbol)
    if sym is None:
        return {**base, "state": "bad_symbol", "reason": "Not a ticker"}
    base["symbol"] = sym
    if setup not in SETUPS[side]:
        return {**base, "state": "empty", "reason": "unknown setup"}
    tf = LCH.default_tf(setup)
    base.update(frame=tf, frame_label=LCH.option_label(tf))
    rd = rd or default_readers()
    try:
        st, (session, is_today, _w) = rd.store(), LT.session_for(now)
        iso = session.isoformat()
        coll = st.short_reads_coll() if side == D.SHORT else st.coll(GS.READS)
        doc = D._find_one(coll, {"_id": GS.key(iso, sym)})
        n = _name(doc, side) if doc else None
        if n is None or setup not in n["setups"]:
            return {**base, "state": "empty", "reason": f"nothing stored for {sym} this session"}
        latest, cron = D.passes(st)
        raw = {"session": iso, "latest": latest, "cron": cron, "names": [n], "deals": rd.deals()}
        row = _row(_ctx(raw, now), n, setup, n["setups"][setup]) if session_live(now, iso) else None
        t = _tile(doc, side, setup, row, (latest or {}).get("at"),
                  {"trades": {}, "now": now, "session": session, "is_today": is_today})
        if not t["bars"]:
            return {**base, "state": "empty", "reason": f"no bars stored for {sym}"}
        _add_emas(t, rd)
        if getattr(rd, "ranges", None):                             # ATR9 / ADR9; a reader without it = no read, no key
            DR.attach_payload(t, now, blocks_fn=rd.ranges)
        return {**base, "state": "ok", "as_of": D.iso_et(n["updated_at"]), "payload": t}
    except Exception as exc:                                        # noqa: BLE001 - words on this card only
        return D.error_chart(base, exc)
