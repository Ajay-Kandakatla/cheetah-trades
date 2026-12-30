"""🔔 The setup watch — the exact message each event would carry (spec §3.5, 2026-12-30). PURE: an event in, words out.

Only a confirmed opening-range A+ carries the engine's own title, tag, link and kind (`chart_maps.luk.alerts.compose`,
imported). Every other state says "not A+" or that it is an observation, has no kind, and never uses the A+ glyphs.
The age is always printed in time units, the last trade always with its own clock; a missing part is dropped.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import potential as PT
from chart_maps.luk import alerts as AL
from chart_maps.luk import constants as LC

from . import classify as CL
from . import constants as WC

TAIL = "an observation, not an entry"
HALF_ADR = "half-ADR cap not judged"
LUK_LIST_LABELS = {k: label for k, _e, label in LC.SUBS}
_TEN_MIN, _MIN, _HOUR = 600, 60, 3600                 # units of the age words, not rules


def age_words(sec) -> str:
    """"81 s" under ten minutes, "13 min" under two hours, else "2 h 05 min"; unreadable or negative → ""."""
    v = CL.num(sec)
    if v is None or v < 0:
        return ""
    if v < _TEN_MIN:
        return f"{v:.0f} s"
    m = int(v // _MIN)
    return f"{m} min" if v < 2 * _HOUR else f"{m // 60} h {m % 60:02d} min"


def stop_words(stop, risk_pct) -> Optional[str]:
    """"40.60 (−1.5%)"; None without a stop."""
    if CL.num(stop) is None:
        return None
    risk = CL.num(risk_pct)
    return GA._px(stop) + (f" (−{risk:.1f}%)" if risk is not None else "")


def r_words(r_usd) -> Optional[str]:
    r = CL.num(r_usd)
    return None if r is None else f"${r:.2f}"


def clock(iso, fmt: str = "%H:%M") -> Optional[str]:
    """The ET clock of a stored ISO stamp."""
    try:
        return datetime.fromisoformat(iso).astimezone(CL.ET).strftime(fmt)
    except (TypeError, ValueError):
        return None


def bar_hhmm(bar_t) -> Optional[str]:
    b = GA.bar_close_et(bar_t)
    return None if b is None else b.strftime("%H:%M")


def last_trade(quote) -> Optional[str]:
    """"last trade 41.36 at 09:36:08" — never a price without its time."""
    q = quote if isinstance(quote, dict) else {}
    at = clock(q.get("at"), "%H:%M:%S")
    return None if CL.num(q.get("px")) is None or at is None else f"last trade {GA._px(q['px'])} at {at}"


def meta(board: str, setup: str) -> tuple:
    """(emoji, label) of a setup from its own board's table."""
    return (GA.SETUP_META if board == "gajjala" else AL.SETUP_META).get(setup, ("", str(setup)))


def _join(*bits) -> str:
    return " · ".join(b for b in bits if b)


def _pre(word: str, value) -> Optional[str]:
    return f"{word} {value}" if value else None


def _seen(ev: dict, tail: str) -> Optional[str]:
    age = age_words(ev.get("lag_sec"))
    return f"seen {age} after the {tail}" if age else None


def _missing(ev: dict) -> Optional[str]:
    return _pre("still missing:", "; ".join(ev.get("missing") or []))


def _candle(ev: dict) -> Optional[str]:
    hm = bar_hhmm(ev.get("bar_t"))
    return ", ".join(b for b in (f"{hm} candle" if hm else None, _seen(ev, "close")) if b) or None


def _new_title(ev: dict) -> str:
    tags = ev.get("lists") or {}
    names = [LUK_LIST_LABELS[k] for k in ("premarket", "leader", "potent") if f"luk_{k}" in tags]
    on = {"luk": "Luk's list" + (f" ({', '.join(names)})" if names else ""), "gajjala": "Gajjala's list"}
    return f"{ev['symbol']} · new on " + " and ".join(on[b] for b in ev.get("new_on") or [])


def _confirmed(ev: dict) -> dict:
    read = {"setup": ev["setup"], "frame": ev.get("frame"), "entry_bar_t": ev.get("bar_t"),
            "trigger": ev.get("trigger"), "stop": ev.get("stop"), "risk_pct": ev.get("risk_pct"),
            "r_usd": ev.get("r_usd")}
    out = AL.compose(read, ev["symbol"])
    frame_text = AL.FRAME_TEXT.get(ev.get("frame"), ev.get("frame"))
    out["body"] = _join(f"broke {GA._px(ev.get('trigger'))} on the {frame_text} closing "
                        f"{bar_hhmm(ev.get('bar_t')) or '—'} ET",
                        _pre("stop", stop_words(ev.get("stop"), ev.get("risk_pct"))), _pre("R", r_words(ev.get("r_usd"))),
                        _seen(ev, "close"), last_trade(ev.get("quote")),
                        CL.DAILY_MISSING if ev.get("daily_judged") is False else None,
                        HALF_ADR if ev.get("adr_pct") is None else None, GA.UNMEASURED_TAIL)
    return out


def compose(ev: dict) -> dict:
    """{title, body, tag, url, kind, ticker, items} of one event. `kind` is None for every state without a channel."""
    sym, setup, state, family = ev["symbol"], ev["setup"], ev["state"], ev["family"]
    key = f"{family}:{state}"
    if key == WC.CONFIRMED:
        return _confirmed(ev)
    stop, r = stop_words(ev.get("stop"), ev.get("risk_pct")), _pre("R", r_words(ev.get("r_usd")))
    trig = GA._px(ev["trigger"]) if CL.num(ev.get("trigger")) is not None else None
    if family == CL.MEM:
        title = _new_title(ev)
        body = _join(_pre("first seen", clock(ev.get("seen_at"))),
                     "screened on daily bars" if "luk" in (ev.get("new_on") or []) else None, TAIL)
    elif family == CL.ORH and state == CL.FORMING:
        title = f"👀 {sym} · {meta('luk', setup)[1]} forming, not A+"
        body = _join(_pre("not broken yet: opening range high", trig), _pre("stop would be", stop), r, _missing(ev),
                     _candle(ev), last_trade(ev.get("quote")), TAIL)
    elif state == CL.EARLIER:
        title = _pre(f"{sym} · broke the opening range earlier,", bar_hhmm(ev.get("bar_t"))) or (
            f"{sym} · broke the opening range earlier")
        first = _pre("first seen", clock(ev.get("seen_at")))
        age = age_words(ev.get("lag_sec"))
        body = _join(_pre("broke", trig), _pre("stop", stop), r,
                     f"{first}, {age} after the candle" if first and age else first, TAIL)
    elif state == CL.EXPIRED:
        title = f"{sym} · opening range window over"
        body = _join(f"never took out {trig} inside his first {LC.LUK_TRIGGER_WINDOW_END_MIN:g} minutes" if trig else None,
                     TAIL)
    else:
        emoji, label = meta(ev.get("board"), setup)
        title = f"👀 {sym} · {emoji} {label} {state}, not A+"
        body = _join(_pre("trigger", trig), _pre("stop", stop), _missing(ev), _candle(ev),
                     last_trade(ev.get("quote")), TAIL)
    if family == CL.MEM:
        url = f"/chart-maps?tab={ev['board']}&focus={sym}"
    elif ev.get("board") == "gajjala":
        url = PT.deep_link(sym, setup)
    else:
        url = f"/chart-maps?tab={LC.LUK_TAB}&sub={setup}&focus={sym}"
    return {"title": title, "body": body, "tag": f"setup-watch-{family.lower()}-{setup}-{sym}", "url": url,
            "kind": WC.CHANNELS.get(key), "ticker": sym, "items": [{"symbol": sym, "text": title}]}


__all__ = ["TAIL", "HALF_ADR", "LUK_LIST_LABELS", "age_words", "stop_words", "r_words", "clock", "bar_hhmm",
           "last_trade", "meta", "compose"]
