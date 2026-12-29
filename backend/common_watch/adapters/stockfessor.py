"""Common Watch: Stock Fessor, the second-day list (contract 3.3, 2026-12-26). Reads the day docs, writes nothing.

Ajay via Dot, 2026-12-26: "Current Stock Fessor MCP store no_data ... Do not count no_data as no signal." So an empty store
says which empty it is: the lists have never run, or today's pass did not. It never says there is no setup, because nobody
looked. His entries are modeled and his stop is a rule %, not a level on the chart, so no row here is ever confirmed and
the source never holds a top slot."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta
from types import SimpleNamespace
from typing import Optional

from chart_maps import ema_overlay as EO
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from chart_maps.stockfessor import board as SBD
from chart_maps.stockfessor import rules as SR
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import store as SS
from chart_maps.stockfessor import words as SW
from common_watch import constants as CC
from common_watch import exits as X
from common_watch import schema as SC
from sepa import deal_status as DS

from . import _day as D

SOURCE = CC.STOCKFESSOR
SETUP, SETUP_WORDS = "day2_reclaim", "Day 2 reclaim"
STOP_WORD = "stop (rule %, not structural)"
OFF_TEXT = "not running: switched off on the server"
NEVER_TEXT = "No data: its lists have never run"
EMPTY_COVER = {"n": 0, "of": None, "text": "0 day lists, 0 passes on file"}
TRIGGERED_LABEL = "triggered (modeled)"
UNREAD_WHYS = ("split_unchecked", "no_facts", "bars_disagree", "no_bars", "over_limit", "card_fault")   # nobody judged it
DOC_KEYS = ("symbol", "session", "day1", "run", "facts", "qualifies", "float", "float_state", "why", "read", "walks",
            "updated_at")
KIND = "daily"


def default_readers() -> SimpleNamespace:
    def ever() -> bool:
        db = SS._db(None)
        return any(D._find_one(db[c] if db is not None else None, {}, {"_id": 1}) for c in (SS.COLL_DAYS, SS.COLL_PASS))
    return SimpleNamespace(enabled=SR.enabled, days=SS.days_for, last=SS.last_pass, ever=ever, deals=D.load_deals)


# ── the reads ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _pass(rd, session: date) -> Optional[dict]:
    ok, p = rd.last(session)
    if not ok:
        raise SC.SourceUnreadable("the pass doc could not be read")
    return p and {k: p.get(k) for k in ("state", "n_runners", "n_held")} | {"at": GT._at_utc(p)}


def stamp(now, rd=None) -> tuple:
    rd = rd or default_readers()
    session = GT.session_for(now)[0]
    if not rd.enabled():
        return (session.isoformat(), False, None)
    return (session.isoformat(), True, str((_pass(rd, session) or {}).get("at")))


def read(now, rd=None) -> dict:
    rd = rd or default_readers()
    session = GT.session_for(now)[0]
    raw = {"session": session.isoformat(), "enabled": bool(rd.enabled()), "pass": None, "days": [], "ever": None,
           "deals": None}
    if not raw["enabled"]:
        return raw
    raw["pass"] = _pass(rd, session)
    days = rd.days(session.isoformat())
    if days is None:
        raise SC.SourceUnreadable("the day docs could not be read")
    raw["days"] = [{k: d.get(k) for k in DOC_KEYS} for d in days if isinstance(d, dict)]
    raw["ever"] = True if raw["pass"] or raw["days"] else bool(rd.ever())
    raw["deals"] = rd.deals()
    return raw


# ── the clock ──────────────────────────────────────────────────────────────────────────────────────────────────────
def ends_at(session: date) -> datetime:
    return datetime.combine(session, dtime.fromisoformat(SR.SF_WINDOW_TO_ET), tzinfo=GT.ET)


def session_live(now, iso: str) -> bool:
    session, is_today, _in_window = GT.session_for(now)
    return bool(is_today and session.isoformat() == iso and GT._et(now) < ends_at(session))


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _stop(rd: dict) -> Optional[float]:
    """SF_STOP_PCT under the modeled fill; no fill, no stop."""
    px = GT._f(rd.get("entry_px"))
    return None if px is None else float(LG._D(px) * (1 - LG._D(SR.SF_STOP_PCT) / 100))


def _walk_end(doc: dict) -> Optional[str]:
    """How the modeled trade ended, from the stored walk; None while it is open."""
    tail = SW._walk_tail(doc)
    return None if not tail else "stopped (modeled)" if tail == SW.TRIGGERED_STOPPED else "modeled trade ended"


def _state(doc: dict, fresh: bool, until: Optional[str]) -> dict:
    rd = doc.get("read") if isinstance(doc.get("read"), dict) else {}
    st, quiet = rd.get("state"), SBD.quiet_why(doc)
    if quiet is not None:
        words = SW.quiet_words(quiet, doc)
        if quiet in UNREAD_WHYS:
            return {"state": "watching", "state_label": "not read", "fold": "stale", "why_not": [words], "unknown": [words]}
        return {"state": "invalidated", "state_label": "a rule failed", "fold": "failed", "why_not": [words]}
    words = [SW.state_label(doc)]
    if st == SU.TRIGGERED and rd.get("entry_t"):
        end = _walk_end(doc)
        if end is None:
            return {"state": "observed", "state_label": TRIGGERED_LABEL, "why_not": words}
        gone = ("invalidated", "failed") if end.startswith("stopped") else ("missed", "stale")
        return {"state": gone[0], "state_label": end, "fold": gone[1], "why_not": words}
    if st == SU.LATE:
        return {"state": "missed", "state_label": D.MISSED_LABEL, "fold": "stale", "why_not": words}
    if st in SU.FINAL:
        return {"state": "invalidated", "state_label": "a rule failed", "fold": "failed", "why_not": words}
    if not fresh:
        return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "stale", "why_not": [D.STALE_READ_TEXT]}
    if st == SU.PUSH_FAILED:
        return {"state": "armed", "state_label": D.ARMED_LABEL, "fresh_until": until, "why_not": words,
                "missing": [f"a {SR.SF_FRAME_MIN}-min close over {GT._px(rd.get('level'))}"]}
    return {"state": "watching", "state_label": D.WATCHING_LABEL, "fold": "forming", "why_not": words}


def _row(raw: dict, doc: dict, now, fresh: bool, until: Optional[str]) -> dict:
    rd = doc.get("read") if isinstance(doc.get("read"), dict) else {}
    sym = SBD._sym(doc)
    check = DS.deal_status(sym, now, doc=raw["deals"]) if raw["deals"] else None
    kw = {"fold": None, "why_not": [], "unknown": [], "fresh_until": None, **_state(doc, fresh, until)}
    kw = D.to_deal_fold({**kw, "deal": D.deal_of(check)})
    stop = _stop(rd)
    return SC.row(
        setup_key=D.key_of(raw["session"], sym, SOURCE, D.LONG, SETUP), strategy=SOURCE, side=D.LONG, setup=SETUP,
        setup_words=SETUP_WORDS, symbol=sym, playbook=CC.PLAYBOOK[SOURCE], hold="same_day", native_state=rd.get("state"),
        trigger=GT._f(rd.get("level")), trigger_word="reclaim over", stop=stop, stop_word=STOP_WORD,
        risk_pct=SR.SF_STOP_PCT if stop is not None else None, as_of=D.iso_et(GT._stamp_utc(doc.get("updated_at"))),
        exit_text=X.stockfessor(GT._px(stop) if stop is not None else None),
        chart=SC.chart(KIND, D.chart_url(SOURCE, sym, SETUP), SR.SF_FRAME, _frame_label()), **kw)


def _frame_label() -> str:
    return f"{SR.SF_FRAME_MIN}-min"


def _history(raw: dict) -> list:
    rows = []
    for doc in _ordered(raw):
        rd = doc.get("read") if isinstance(doc.get("read"), dict) else {}
        if SBD.quiet_why(doc) is not None:
            continue                                                 # never a card on his own board either
        if rd.get("state") == SU.TRIGGERED and rd.get("entry_t"):
            words = _walk_end(doc) or f"{TRIGGERED_LABEL}, session ended"
        elif rd.get("state") in SU.FINAL:
            words = SW.state_label(doc)
        else:
            words = "session ended, no modeled entry on file"
        rows.append({"symbol": SBD._sym(doc), "side": D.LONG, "setup_words": SETUP_WORDS, "state_label": words,
                     "trigger": GT._f(rd.get("level")), "stop": _stop(rd), "at": rd.get("entry_t")})
    return rows


# ── the block ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _ordered(raw: dict) -> list:
    return sorted((d for d in raw["days"] if SBD._sym(d)), key=SBD.order_key)


def _no_data(text: str, cover: dict) -> dict:
    return SC.judged(status="no_data", status_text=text, coverage=cover)


def judge(raw: dict, now) -> dict:
    if not raw["enabled"]:
        return SC.judged(status="not_running", status_text=OFF_TEXT, coverage={"n": None, "of": None, "text": "nothing read"})
    iso, p, days = raw["session"], raw["pass"], raw["days"]
    day = date.fromisoformat(iso).strftime("%m-%d")
    if not raw["ever"]:
        return _no_data(NEVER_TEXT, dict(EMPTY_COVER))
    if p is None:
        ran = "has not run yet" if session_live(now, iso) else "did not run"
        return _no_data(f"No data for {day}: its pass {ran}", {"n": len(days), "of": None,
                                                                     "text": f"{len(days)} names on file, no pass on file"})
    if p["state"] == "no_list":
        return _no_data(f"No data for {day}: its runner list was not built", {"n": 0, "of": None, "text": "no runner list"})
    runners = p["n_runners"] if isinstance(p["n_runners"], int) else None
    if p["state"] == "list_fault" or (not days and runners != 0):
        raise SC.SourceUnreadable("its runner list could not be read")   # the pass counted names this read cannot see
    head = {"trade_date": iso, "read_at": D.iso_et(p["at"]),
            "coverage": {"n": len(days), "of": runners,
                         "text": f"{len(days)} runners read by the {D.hhmm(p['at'])} pass"},
            "empty_text": f"No runner on its list for {day}." if not days else None}
    if not session_live(now, iso):
        rows = _history(raw)
        return SC.judged(status="last_session", status_text=f"last session: {D.day_text(iso)}",
                         history={"trade_date": iso, "rows": rows, "total": len(rows)} if rows else None, **head)
    age = timedelta(seconds=GV.stale_after_sec(GV.GG5))              # the same five-minute cadence as his pass
    fresh = p["at"] is not None and GT._et(now) - GT._et(p["at"]) <= age
    until = D.iso_et(p["at"] + age) if p["at"] is not None else None
    rows = [_row(raw, d, now, fresh, until) for d in _ordered(raw)]
    text = f"live: pass {D.hhmm(p['at'])} ET" if fresh else f"stale: the last pass was {D.hhmm(p['at'])} ET"
    return SC.judged(status="live" if fresh else "stale", status_text=text, session_live=True, rows=rows, **head)


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────
def chart(symbol, setup, now, rd=None) -> dict:
    """Contract 2.3: his own board's tile, plus the 50 EMA of the same bars on `ema_overlay` (2026-12-28, a drawing only)."""
    base = {"state": "error", "source": SOURCE, "symbol": symbol, "setup": setup, "kind": KIND, "frame": SR.SF_FRAME,
            "frame_label": _frame_label(), "as_of": None, "reason": None, "payload": None}
    sym = GS.broker_symbol(symbol)
    if sym is None:
        return {**base, "state": "bad_symbol", "reason": "Not a ticker"}
    base["symbol"] = sym
    rd = rd or default_readers()
    try:
        docs = rd.days(GT.session_for(now)[0].isoformat())
        if docs is None:
            raise SC.SourceUnreadable("the day docs could not be read")
        doc = next((d for d in docs if isinstance(d, dict) and SBD._sym(d) == sym), None)
        t = SBD.card(doc, v=GV.GG5) if doc is not None else None
        if not t or not t["bars"]:
            return {**base, "state": "empty", "reason": f"nothing stored for {sym} this session"}
        EO.attach_minutes([(t, SR.SF_FRAME)], prior_sessions=EO.SF_PRIOR_SESSIONS, reader=None)
        return {**base, "state": "ok", "as_of": D.iso_et(GT._stamp_utc(doc.get("updated_at"))), "payload": t}
    except Exception as exc:                                        # noqa: BLE001 - words on this card only
        return D.error_chart(base, exc)
