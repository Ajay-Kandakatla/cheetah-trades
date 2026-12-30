"""Common Watch: Gajjala, the five-minute board (contract 3.1, 2026-12-26). Reads what his pass stored, writes nothing.

Ajay via Dot, 2026-12-26: "Never promote prior-session triggered/stopped cards, 9/21 proximity, missing/unknown data ...
into confirmed A+." A row reads A+ only when the source's own word is A+ for TODAY, the five-minute pass that wrote it is
the newest one and is still fresh, its own push gate would still take the bar (`gajjala.alerts.pushable` and
`window_reason`), and the last stored close has not run past the lane's own missed line. One failed test and the row says
which one. Every test runs in `judge`, on the request's clock, so a held read can never keep an entry alive.

Never called here: `gajjala.tab.build` (chips, lease, track record), any upsert, claim or lease."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Optional

from chart_maps import ema_overlay as EO
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from common_watch import constants as CC
from common_watch import exits as X
from common_watch import schema as SC
from sepa import daily_range as DR
from sepa import deal_status as DS

from . import _day as D

SOURCE = CC.GAJJALA
V5 = GV.GG5
DOC_KEYS = ("on_demand", "as_of_bar_t5", "as_of_bar_t15")
READ_KEYS = ("state", "frame", "ready", "broke", "trigger", "stop", "risk_pct", "entry_bar_t", "criteria", "missed",
             "unjudged", "reason", "grade", "variant", "cycles", "base", "meta", "as_of_bar_t", "break_on", "break_close")
MINOR_ERRORS = ("halts",)                    # the halt list was not read: it says nothing about a setup
ARMED, BUILDING = GC.POTENTIAL_KINDS
APLUS_LABEL = "A+"
WINDOW_WORDS = {"suppressed_premarket": "broke before the regular open",
                "suppressed_first15": f"broke in the first {GC.NO_TRADE_AFTER_OPEN_MIN} minutes",
                "suppressed_window": "broke outside the session"}
KIND = "gg_frames"


def default_readers() -> SimpleNamespace:
    def frames(sym, now):
        from chart_maps.gajjala import card_frames as CF
        return CF.build(sym, now, stores=CF._stores(None))           # three stores: this shape never fetches a minute bar
    return SimpleNamespace(store=GS.default, deals=D.load_deals, frames=frames, minutes=EO.read_minutes, ranges=DR.blocks)


# ── the reads ──────────────────────────────────────────────────────────────────────────────────────────────────────
def stamp(now, rd=None) -> tuple:
    rd = rd or default_readers()
    return (GT.session_for(now)[0].isoformat(),) + D.pass_stamps(rd.store())


def _name(doc: dict) -> Optional[dict]:
    n = D.trim(doc, DOC_KEYS, READ_KEYS)
    if n is not None:
        for r in n["setups"].values():
            if r["state"] == "aplus":
                r["last"] = GT._last_close(doc, r.get("frame") or V5.primary, V5)
    return n


def read(now, rd=None) -> dict:
    rd = rd or default_readers()
    st, iso = rd.store(), GT.session_for(now)[0].isoformat()
    latest, cron = D.passes(st)
    names = [n for n in map(_name, D.read_docs(st, iso)) if n]
    return {"session": iso, "latest": latest, "cron": cron, "names": names, "deals": rd.deals()}


# ── the clock ──────────────────────────────────────────────────────────────────────────────────────────────────────
def ends_at(session: date) -> datetime:
    """The end of his day: the extended close, 17:00 on a half day (`gajjala.alerts._closes`)."""
    return datetime.combine(session, GA._closes(session)[1], tzinfo=GT.ET)


def session_live(now, iso: str) -> bool:
    session, is_today, in_window = GT.session_for(now)
    return bool(is_today and in_window and session.isoformat() == iso and GT._et(now) < ends_at(session))


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _refused(c: dict, n: dict, r: dict) -> Optional[tuple]:
    """None when the stored A+ may be called that NOW, else (what kind of refusal, the words)."""
    clock, frame = c["pass"]["clock"], r.get("frame") or V5.primary
    if c["pass"]["kind"] != "live":
        return "stale", c["pass"]["text"]
    if r.get("variant") or r.get("grade"):
        return "failed", "a variant, not the full setup"
    if not D.plan_ok(D.LONG, r.get("trigger"), r.get("stop")):
        return "failed", D.NO_PLAN_TEXT
    age = D.read_age(n, clock)
    if age == D.OPEN_READ:
        return "forming", D.UNFINISHED_TEXT
    if age == D.OLD_READ:
        return "stale", "the last pass did not re-read it"
    if n["on_demand"] or not D.by_cron(n, clock):
        return "stale", "read by a scan started by hand, not by the five-minute pass"
    bar = GA.bar_close_et(r.get("entry_bar_t"))
    if bar is None or bar.date() != c["session"]:
        return "stale", "its entry bar is not from this session"
    why = GA.window_reason(r["entry_bar_t"], c["session"], frame)
    if why is not None:
        return "stale", WINDOW_WORDS.get(why, WINDOW_WORDS["suppressed_window"])
    if not GA.pushable(r, {"5m": n["as_of_bar_t5"], "15m": n["as_of_bar_t15"]}, now=c["now"]):
        return "stale", f"broke {D.hhmm(r['entry_bar_t'])} ET, the entry window has passed"
    past = LG.r_past(r["trigger"], r["stop"], r.get("last"))
    if past is None:
        return "unknown", "last price unknown"
    if past > X.GAJJALA_MISSED_R:
        return "extended", f"last price is past trigger + {X.GAJJALA_MISSED_R:g}R"
    return None


_REFUSED_AS = {"stale": ("missed", D.MISSED_LABEL, "stale"), "extended": ("missed", D.MISSED_LABEL, "extended"),
               "unknown": ("missed", D.MISSED_LABEL, "stale"), "failed": ("invalidated", "a rule failed", "failed"),
               "forming": ("watching", D.WATCHING_LABEL, "forming")}


def _why_failed(r: dict) -> list:
    for head, keys in (("missed", r.get("missed")), ("not judged yet", r.get("unjudged"))):
        if keys:
            return [f"{head}: {GT._criteria_labels(r, keys)}"]
    return [r.get("reason") or "no reason on file"]


def _state(c: dict, n: dict, r: dict) -> Optional[dict]:
    """{state, state_label, fold, why_not, ...} of one stored read on this clock; None = not a row."""
    st, ps = r["state"], c["pass"]
    if st == "aplus":
        no = _refused(c, n, r)
        if no is None:
            until = GA.bar_close_et(r["entry_bar_t"]) + timedelta(seconds=GA.max_entry_age_sec(V5))
            return {"state": "confirmed", "state_label": APLUS_LABEL, "fresh_until": D.iso_et(until)}
        state, label, fold = _REFUSED_AS[no[0]]
        return {"state": state, "state_label": label, "fold": fold, "why_not": [no[1]],
                "unknown": [no[1]] if no[0] == "unknown" else []}
    kind = PT.potential_kind(r)
    if kind is not None:
        if ps["kind"] != "live" or D.read_age(n, ps["clock"]) == D.OLD_READ:
            return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "stale", "why_not": [D.STALE_READ_TEXT]}
        if kind == ARMED and D.plan_ok(D.LONG, r.get("trigger"), r.get("stop")):
            until = ps["clock"]["c_at"] + timedelta(seconds=GV.stale_after_sec(V5))
            px = GT._px(r["trigger"])
            need = f"a {GA.FRAME_MINUTES.get(r.get('frame'), GA.FRAME_MINUTES['5m'])}-min "
            need += f"close over {px}" if BR.stamped(r) else f"bar over {px}"
            return {"state": "armed", "state_label": D.ARMED_LABEL, "fresh_until": D.iso_et(until), "missing": [need],
                    "why_not": ["not triggered yet"]}
        why = D.NO_PLAN_TEXT if kind == ARMED else r.get("reason") or "not long enough yet"
        return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "forming", "why_not": [why]}
    if st == "triggered":
        return {"state": "missed", "state_label": "triggered earlier", "fold": "stale",
                "why_not": [f"broke on the {D.hhmm(r.get('entry_bar_t'))} bar"]}
    if st == "stopped":
        return {"state": "invalidated", "state_label": D.STOPPED_LABEL, "fold": "failed",
                "why_not": [f"stop traded after the {D.hhmm(r.get('entry_bar_t'))} bar"]}
    if st in ("invalid", "partial"):
        return {"state": "invalidated", "state_label": "a rule failed", "fold": "failed", "why_not": _why_failed(r)}
    return None


def _zone(r: dict) -> Optional[dict]:
    plan, one_r = LG.plan_of(r.get("trigger"), r.get("stop"))
    if plan != LG.PLANS[0]:
        return None
    hi = LG._D(r["trigger"]) + LG._D(X.GAJJALA_MISSED_R) * LG._D(one_r)
    return {"lo": GT._f(r["trigger"]), "hi": float(hi), "rule": f"trigger to +{X.GAJJALA_MISSED_R:g}R"}


def _row(c: dict, n: dict, setup: str, r: dict) -> Optional[dict]:
    got = _state(c, n, r)
    if got is None:
        return None
    sym, kw = n["symbol"], {"fold": None, "why_not": [], "unknown": [], "fresh_until": None, **got}
    check = DS.deal_status(sym, c["now"], doc=c["deals"]) if c["deals"] else None
    if check is None:
        kw["unknown"] = kw["unknown"] + [D.DEALS_UNREAD_TEXT]
    kw = D.to_deal_fold({**kw, "deal": D.deal_of(check)})
    lv = D.levels(r)
    return SC.row(
        setup_key=D.key_of(c["iso"], sym, SOURCE, D.LONG, setup), strategy=SOURCE, side=D.LONG, setup=setup,
        setup_words=GT._setup_label(setup), symbol=sym, playbook=CC.PLAYBOOK[SOURCE], hold="same_day",
        native_state=r["state"], zone=_zone(r), **lv, **D.evidence(r),
        exit_text=X.gajjala(setup, GT._px(lv["stop"]) if lv["stop"] is not None else None),
        as_of=D.bar_iso(r.get("as_of_bar_t") or n["as_of_bar_t5"]),
        chart=SC.chart(KIND, D.chart_url(SOURCE, sym, setup), V5.primary, _frame_label()), **kw)


def _frame_label() -> str:
    return f"{GA.FRAME_MINUTES[V5.primary]}-min"


# ── the block ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _ordered(names: list):
    """(name, setup, read) in his tab's own order."""
    every = [(n, k, r) for n in names for k, r in n["setups"].items() if k in GC.SETUPS]
    return sorted(every, key=lambda x: GT.order_key({"symbol": x[0]["symbol"], "gajjala": {
        k: x[2].get(k) for k in ("state", "entry_bar_t", "ready", "trigger", "missed")} | {"setup": x[1]}}))


def _history(raw: dict) -> list:
    close, rows = ends_at(date.fromisoformat(raw["session"])), []
    for n, setup, r in _ordered(raw["names"]):
        if r["state"] == "stopped":
            words = D.STOPPED_LABEL
        elif r["state"] in ("aplus", "triggered"):
            words = D.ENDED_LEFT_TEXT
        elif PT.potential_kind(r) is not None:
            words = D.never_triggered_text(n, close)
        else:
            continue
        rows.append(D.history_row(n, r, D.LONG, GT._setup_label(setup), words))
    return rows


def _coverage(raw: dict) -> dict:
    p = D.this_pass(raw)
    of, n = len(raw["names"]), (p or {}).get("n_read")
    if p is None or not isinstance(n, int):
        return {"n": None, "of": of, "text": f"{of} names on file, no pass on file today"}
    n = min(n, of)
    head = f"{n:,}" if n == of else f"{n:,} of {of:,}"
    return {"n": n, "of": of, "text": f"{head} names read by the {D.hhmm(p['at'])} pass"}


def _ctx(raw: dict, now) -> dict:
    session = date.fromisoformat(raw["session"])
    return {"now": now, "session": session, "iso": raw["session"], "deals": raw["deals"],
            "pass": D.pass_state(raw, now, session=session, open_et=GC.PASS_OPEN_ET, v=V5,
                                 minor=lambda e: e in MINOR_ERRORS)}


def judge(raw: dict, now) -> dict:
    if not session_live(now, raw["session"]):
        rows = _history(raw)
        out = D.over(raw, rows)
        return out if out["status"] == "no_data" else {**out, "coverage": _coverage(raw)}
    c = _ctx(raw, now)
    rows = [x for x in (_row(c, *item) for item in _ordered(raw["names"])) if x]
    return D.in_session(raw, c["pass"], _coverage(raw), rows)


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _state_now(raw: dict, setup: str, now) -> Optional[str]:
    """What the page calls this card now; None with no read of it or no live session."""
    r = raw["names"][0]["setups"].get(setup) if raw["names"] else None
    if r is None or not session_live(now, raw["session"]):
        return None
    row = _row(_ctx(raw, now), raw["names"][0], setup, r)
    return row and row["state"]


def strip(payload: dict, read_: Optional[dict], state: Optional[str], rich: bool = False) -> dict:
    """His own lines only: the two averages, the trigger, the stop and the entry mark. The house's VWAP, zones, levels and
    volume profile come off. A read that is not live prints TRIGGER, never the buy wording, and never the A+ mark.

    `rich` (Ajay 2026-12-29: "Volume profile and 9, 21 and 50 EMA and VWAP please on a 5 min time frame") leaves the house
    parts as they were served. His lines, his mark and their words are the same either way."""
    from chart_maps.gajjala_watch import constants as WC
    r = read_ or {}
    lines = GT._tile_lines(r if state in ("confirmed", "armed") else {**r, "state": "triggered", "ready": False})
    own = r.get("frame") or V5.primary
    mark = [{"date": r["entry_bar_t"], "kind": "buy", "label": APLUS_LABEL if state == "confirmed" else "entry"}] \
        if r.get("entry_bar_t") else []
    frames = []
    for f in payload.get("frames") or []:
        t = f["tile"]
        house = {} if rich else {"curves": [x for x in t.get("curves") or [] if x.get("tone") != WC.VWAP_TONE], "bands": []}
        t = {**t, **house, "lines": lines, "markers": GT._on_bars(mark, t.get("bars") or []) if f["tf"] == own else []}
        frames.append({**f, "tile": t})
    if rich:
        return {**payload, "frames": frames}
    return {**payload, "frames": frames, "levels": None, "vprofile": None}


def _add_emas(payload: dict, rd) -> None:
    """2026-12-28, a drawing only: the 50 EMA beside his 9 and 21 on `ema_overlay` of these copied tiles. A reader object
    with no `minutes` = no overlay and no read. A frame off the 1-minute page's doc is skipped: it holds only the last bars
    of the day."""
    pairs = [(f["tile"], f["tf"]) for f in payload["frames"]
             if (f.get("source") or {}).get("kind") != GV.GG1.key]
    EO.attach_minutes(pairs, prior_sessions=EO.GG_PRIOR_SESSIONS, reader=getattr(rd, "minutes", None))


def chart(symbol, setup, now, rd=None, rich: bool = False) -> dict:
    """Contract 2.3, from stored frames only, `rich` or not."""
    base = {"state": "error", "source": SOURCE, "symbol": symbol, "setup": setup, "kind": KIND, "frame": V5.primary,
            "frame_label": _frame_label(), "as_of": None, "reason": None, "payload": None}
    sym = GS.broker_symbol(symbol)
    if sym is None:
        return {**base, "state": "bad_symbol", "reason": "Not a ticker"}
    rd = rd or default_readers()
    try:
        st, iso = rd.store(), GT.session_for(now)[0].isoformat()
        p = rd.frames(sym, now)
        if p.get("state") != "ok":
            return {**base, "symbol": sym, "reason": p.get("reason")}
        if not any((f.get("tile") or {}).get("bars") for f in p.get("frames") or []):
            return {**base, "state": "empty", "symbol": sym, "reason": p.get("text") or f"no bars stored for {sym}"}
        latest, cron = D.passes(st)
        doc = D._find_one(st.coll(GS.READS), {"_id": GS.key(iso, sym)})
        n = _name(doc) if doc else None
        raw = {"session": iso, "latest": latest, "cron": cron, "names": [n] if n else [], "deals": rd.deals()}
        payload = strip(p, n["setups"].get(setup) if n else None, _state_now(raw, setup, now), rich)
        _add_emas(payload, rd)
        if getattr(rd, "ranges", None):                             # ATR9 / ADR9; a reader without it = no read, no key
            DR.attach_payload(payload, now, blocks_fn=rd.ranges)
        return {**base, "state": "ok", "symbol": sym, "as_of": D.iso_et(n["updated_at"]) if n else None,
                "payload": payload}
    except Exception as exc:                                        # noqa: BLE001 - words on this card only
        return D.error_chart({**base, "symbol": sym}, exc)
