"""🎓 Stock Fessor — the served block of the `stockfessor` GG5 sub (SPEC stockfessor rev 5 §3.1, §3.6, WP-5 sf-served,
2026-12-13). SHADOW ONLY — nothing here rings a phone, gates, seats or orders anything outside its own page.

Ajay 2026-12-13: "call it stock fessor". His setup (SF T [0:30] "ran big on day one … held at least a a half of his
candle" · SF T [2:15] "the break of yesterday's high" · SF T [5:45] "Don't buy the first push") is READ by the 5-minute pass
(run.py → setup.read) and stored per (session, SYM) day doc; this module only SERVES those docs. Mongo reads only, through
INJECTED readers (`days=` / `last=` default lazily to store.days_for / store.last_pass) — nothing is fetched.

Cards = the runners of the previous session's nightly list that held ½ under SFR.SF_HOLD_RULE (HIS 2026-12-13 Q2), no
split, the daily frame agreeing with the nightly bar, a float not at or over his cap — the pass's float filter, 2026-12-14
(`qualifies`). Everything else is ONE quiet list under the cards —
never dropped. Order (−run_pct, SYM) — the 📅 strip's key; tab.broker_bottom runs after it at the build branch. Cards cut
at GC.TILE_LIMIT_MAX. Card lines TRIGGER + STOP only [D10]. The 🏁 = counts only, never a % or a win count [C9].
UNMEASURED. Not advice.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.stockfessor import ledger as SL
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import words as W

log = logging.getLogger("chart_maps.stockfessor.board")

ET = ZoneInfo("America/New_York")

BLOCK_KEYS = ("title", "day_text", "counts_text", "honesty_text", "rule_label", "rule_text", "sources_text", "empty_text",
              "fault_text", "quiet_summary", "quiet", "track", "n", "n_held", "n_cards", "day1", "session", "read_state",
              "unread_text", "off_text", "no_list_text")                  # rev 5: + no_list_text
READ_STATES = ("ok", "unread", "fault", "off", "no_list")                 # APPEND only [D5, rev 5]
QUIET_KEYS = ("symbol", "href", "text", "why")
QUIET_WHYS = ("not_held", "split", "split_unchecked", "no_facts", "bars_disagree", "no_bars", "over_limit", "card_fault",
              "float_over")              # APPEND only — read by position; [8] = the pass's float filter verdict (Ajay 2026-12-14)
FLOAT_READ = "ok"                       # the day doc's float_state when the filter's read answered — == run.FLOAT_OK (this file may not import run; pinned equal by the integration test)
TRACK_KEYS = ("head_text", "summary_text", "rows", "empty_text", "span_text", "rule_text")
TRACK_ROW_KEYS = ("date", "symbol", "in_text", "out_text", "result_text", "metric_text", "seen_text")   # no % [C9]

STATE = "stockfessor"                     # the card's gajjala.state (spec §3.6)
DASH = W._DASH

# ── words (MINE — the board's frame words; every state / quiet / read-state / fold sentence is words.py's) ──────────
TITLE = "🎓 Day 2 · {k} of {n} {day} runners held ½"                       # day = day 1's weekday
DAY_TEXT = "Day 1 {day1} · day 2 {session}"
COUNTS_TEXT = "{cards} {cards_word} · {quiet} in the list under the cards"
QUIET_SUMMARY = "{k} more {names} — not a card"
QUIET_SUMMARY_ONLY = "{k} {names} — none is a card"
QUIET_TEXT = "{word} · {run}"
QUIET_TEXT_HELD = "{word} · {run} · {held}"
RULE_LABEL = "ⓘ his setup"
# criteria labels (spec §3.6, typed once)
C_RUN, C_HELD, C_LEVEL, C_ROUND, C_PUSH = "Day 1", "Held ½", "Yesterday's high", "Round", "First push"
C_ENTRY, C_EXIT, C_METRIC = "Reclaim", "His exit", "+{up}% before −{dn}%"
C_FLOAT, C_CAP, C_PRICE, C_SPX, C_WINDOW = "Float", "Up at entry", "Price", "S&P", "His window"
V_RUN = "{day} +{run}% (regular hours)"
V_HELD = "close {c} · ½ open→high {d} · ½ low→high {a} · ½ high {b}"
V_LEVEL_W52 = " · 52-wk high (regular hours)"
V_LEVEL_NO_W52 = " · no 52-wk read"
V_ROUND = "${r} · +{d}% above"
V_PUSH_FAILED = "over {p} {t} · to {hi} · failed {ft}"
V_PUSH_GOING = "over {p} {t} · still going"
V_PUSH_NOT_YET = "not over {p} yet"
V_PUSH_NEVER = "never over {p} by {to}"
V_ENTRY = "{t} · in {px} · +{g}% on the day"
V_ENTRY_WAIT = "{t} · entry at the next minute"
V_EXIT_WORDS = "⅔ into the spike · out by {to}"
V_LEG = "{why} {px} {t}"
V_METRIC_YES, V_METRIC_NO, V_METRIC_OPEN = "yes {t}", "no {t}", "open"
V_METRIC_FLAT = "neither by the close"   # MINE 2026-12-14 — ledger "flat": session over, neither mark hit
V_FLOAT = "{f} · his under {cap} (S3) · filter"
V_FLOAT_UNKNOWN = "float unknown — his under {cap} not checked"
V_CAP = "+{g}% · his {s3}% (S3) · {s8}% unless hot (S8) · {t}% (this video) · skip over {skip}"
V_PRICE = "${p} · his ${lo}–${hi} (S11)"
V_SPX = "SPY {x}% · he sits out under −{dn}% (S8)"
V_WINDOW = "{his_from}–{to} (S10) · {frm}–{to} here"
LINE_TRIGGER = "TRIGGER {tx}"
LINE_TRIGGER_W52 = " · 52-wk (regular hours)"
LINE_STOP = "STOP {tx}"
# 🏁 (counts only — no %, no "before", no "hit" [C9])
TRACK_HEAD = "🏁 {n} triggered · {s} stopped · {o} still open"
TRACK_SUMMARY = "Shadow — counts only, never a win count."
TRACK_RULE = "graded by {rule}"
TRACK_RULE_WORDS = {"s3_partials": "his S3 partials · the rest out by {to}",
                    "video_out_by": "this video's exit · all out by {to}"}
TRACK_EMPTY = "No 🎓 reclaim in the last {k} sessions."
TRACK_SPAN = "last {k} sessions"
TR_IN = "in {px} {t}"
TR_RESULT_STOP, TR_RESULT_SOLD, TR_RESULT_CLOSE, TR_RESULT_OPEN = "stopped", "sold by {to}", "out at the close", "still open"
TR_METRIC_YES, TR_METRIC_NO, TR_METRIC_OPEN = "yes {t}", "no {t}", "open"
TR_SEEN = "rang {t} · not sent"


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        v = float(x)
    except OverflowError:   # an int past float range (10**400) — not a figure; never raises
        return None
    return v if math.isfinite(v) else None


def _d(x) -> dict:
    return x if isinstance(x, dict) else {}


def _px(x) -> str:
    return W._px(x)                                                 # the house price formatter, through words (one per concept)


def _pct(x) -> str:
    return W._num(x)


def _hhmm(t) -> Optional[str]:
    """ET "HH:MM" of a bucket label or an ISO instant (words' formatter), or a stored datetime (Mongo answers naive
    UTC); None when it cannot be read."""
    if isinstance(t, datetime):
        t = (t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)).isoformat()
    h = W._hhmm(t)
    return None if h == W._DASH else h


def _day(d) -> str:
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return DASH
    return d.strftime("%a") if isinstance(d, date) else DASH


def _iso(d) -> Optional[str]:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else None


def _sym(doc: dict) -> str:
    s = doc.get("symbol") if isinstance(doc, dict) else None
    return s.strip().upper() if isinstance(s, str) and s.strip() else ""


def _names(k) -> str:
    return "name" if k == 1 else "names"


def _run_pct(doc: dict) -> float:
    v = _fin(_d(doc.get("run")).get("run_pct"))
    return v if v is not None else float("-inf")


def order_key(doc: dict) -> tuple:
    """(−run_pct, SYM) — the 📅 strip's key; a doc with no run last."""
    return (-_run_pct(doc), _sym(doc))


def _holds(doc: dict) -> Optional[dict]:
    """Every hold reading of the doc's nightly bar (setup.holds_bar) — None when the bar cannot be read."""
    run = _d(doc.get("run"))
    if not all(_fin(run.get(k)) is not None for k in ("o", "h", "l", "c")):
        return None
    try:
        return SU.holds_bar(run)
    except Exception:                                               # noqa: BLE001
        return None


def held(doc: dict) -> Optional[bool]:
    """Held ½ under SFR.SF_HOLD_RULE (read at call time) — None when the bar cannot be read."""
    h = _holds(doc)
    return None if h is None else bool(h.get(SFR.SF_HOLD_RULE))


def held_text(doc: dict) -> str:
    """Every reading printed — the rule moves `ok`, never the numbers."""
    run = _d(doc.get("run"))
    try:
        o, h, l = (float(run[k]) for k in ("o", "h", "l"))
        half = {r: SU.half_px(o, h, l, r) for r in SFR.SF_HOLD_RULES}
    except Exception:                                               # noqa: BLE001
        half = {}
    return V_HELD.format(c=_px(run.get("c")), d=_px(half.get("open_high")), a=_px(half.get("mid_range")),
                         b=_px(half.get("half_high")))


def run_text(doc: dict) -> str:
    run = _d(doc.get("run"))
    return V_RUN.format(day=_day(doc.get("day1")), run=_pct(run.get("run_pct")))


def quiet_why(doc: dict) -> Optional[str]:
    """The quiet reason of a doc, or None when it is a card candidate. Not held under the rule first; then the pass's own
    reason; a doc that does not qualify (or whose bar cannot be read) → "no_facts"."""
    h = held(doc)
    if h is False:
        return QUIET_WHYS[0]
    why = doc.get("why")
    if why in QUIET_WHYS and why != QUIET_WHYS[0]:
        return why
    if h is None or doc.get("qualifies") is not True:
        return QUIET_WHYS[3]
    return None


def _walk(doc: dict, rule: Optional[str] = None) -> dict:
    return _d(_d(doc.get("walks")).get(rule or SFR.SF_EXIT_RULE))


# ── the card ───────────────────────────────────────────────────────────────────────────────────────────────────
def _frame(tile) -> dict:
    """The stored tile (GB.tile_payload's {bars, curves, vol_avg} of SFR.SF_FRAME) as the house frame dict. A malformed
    tile RAISES (the caller's per-name fence → "card_fault")."""
    if tile is None:
        return {"tf": SFR.SF_FRAME, "bars": [], "curves": [], "vol_avg": None}
    if not isinstance(tile, dict):
        raise ValueError("malformed stored tile")
    bars, curves = tile.get("bars"), tile.get("curves")
    if bars is not None and not isinstance(bars, list):
        raise ValueError("malformed stored tile")
    if curves is not None and not isinstance(curves, list):
        raise ValueError("malformed stored tile")
    vol = tile.get("vol_avg")
    return {"tf": SFR.SF_FRAME, "bars": list(bars or []), "curves": list(curves or []),
            "vol_avg": vol if isinstance(vol, dict) else None}


def lines(doc: dict) -> list:
    """TRIGGER {L} (+ the 52-wk words when the level stacks on it) and, after a fill, STOP {stop_px}. Nothing else is a
    line — SKIP and the round number are criteria rows [D10]."""
    rd = _d(doc.get("read"))
    out = []
    lv = _fin(rd.get("level"))
    if lv is not None:
        tx = _px(lv)
        out.append({"price": lv, "label": LINE_TRIGGER.format(tx=tx) + (LINE_TRIGGER_W52 if rd.get("w52") is True else ""),
                    "tone": "buy", "text": tx})
    stop = _fin(_walk(doc).get("stop_px"))
    if _fin(rd.get("entry_px")) is not None and stop is not None:
        tx = _px(stop)
        out.append({"price": stop, "label": LINE_STOP.format(tx=tx), "tone": "stop", "text": tx})
    return out


def _legs_text(w: dict) -> str:
    legs = [x for x in (w.get("legs") or []) if isinstance(x, dict)] if isinstance(w.get("legs"), list) else []
    return " · ".join(V_LEG.format(why=x.get("why") or DASH, px=_px(x.get("px")), t=_hhmm(x.get("t")) or DASH)
                      for x in legs)


def _push_value(rd: dict, p) -> str:
    to = SFR.SF_WINDOW_TO_ET
    pt, ft = _hhmm(rd.get("push_t")), _hhmm(rd.get("fail_t"))
    if pt and ft:
        return V_PUSH_FAILED.format(p=_px(p), t=pt, hi=_px(rd.get("push_high")), ft=ft)
    if pt:
        return V_PUSH_GOING.format(p=_px(p), t=pt)
    if rd.get("state") == "no_push":
        return V_PUSH_NEVER.format(p=_px(p), to=to)
    return V_PUSH_NOT_YET.format(p=_px(p))


def _spx_pct(doc: dict) -> Optional[float]:
    """SPY's % vs its prior close at the entry minute — the pass's stored display block (run._spx_block). Display only."""
    return _fin(_d(doc.get("spx")).get("pct"))


def _day1(doc: dict):
    """setup.Day1 from the stored facts (asdict of the pass's Day1); None when they cannot be read."""
    f = _d(doc.get("facts"))
    try:
        return SU.Day1(**{k: f.get(k) for k in SU.Day1.__dataclass_fields__})
    except Exception:                                               # noqa: BLE001
        return None


def criteria(doc: dict) -> list:
    """The card's ⓘ rows {key, label, value, need, ok}. Display only — no row ever changes the state."""
    rd = _d(doc.get("read"))
    run = _d(doc.get("run"))
    facts = _d(doc.get("facts"))
    to = SFR.SF_WINDOW_TO_ET
    rows = [{"key": "run", "label": C_RUN, "value": run_text(doc), "need": "", "ok": None},
            {"key": "held", "label": C_HELD, "value": held_text(doc), "need": "", "ok": held(doc)}]
    lv = _fin(rd.get("level"))
    p = _fin(facts.get("pdh"))
    if p is None:
        p = lv
    w52 = rd.get("w52")
    rows.append({"key": "level", "label": C_LEVEL,
                 "value": _px(p) + (V_LEVEL_W52 if w52 is True else V_LEVEL_NO_W52 if w52 is None else ""),
                 "need": "", "ok": None})
    r = _fin(rd.get("round"))
    if r is not None and p:
        rows.append({"key": "round", "label": C_ROUND, "value": V_ROUND.format(r=_px(r), d=_pct((r / p - 1.0) * 100.0)),
                     "need": "", "ok": None})
    rows.append({"key": "push", "label": C_PUSH, "value": _push_value(rd, p), "need": "", "ok": None})
    rt = _hhmm(rd.get("reclaim_t"))
    if rt:
        e = _fin(rd.get("entry_px"))
        val = (V_ENTRY.format(t=rt, px=_px(e), g=_pct(rd.get("gain_pct"))) if e is not None
               else V_ENTRY_WAIT.format(t=rt))
        rows.append({"key": "entry", "label": C_ENTRY, "value": val, "need": "", "ok": None})
    w = _walk(doc)
    if w:
        legs = _legs_text(w)
        rows.append({"key": "exit", "label": C_EXIT,
                     "value": (legs + " · " if legs else "") + V_EXIT_WORDS.format(to=SFR.SF_REST_EXIT_ET),
                     "need": "", "ok": None})
        rows.append({"key": "metric", "label": C_METRIC.format(up=_pct(SFR.SF_WIN_UP_PCT), dn=_pct(SFR.SF_WIN_DOWN_PCT)),
                     "value": _metric_value(w, V_METRIC_YES, V_METRIC_NO, V_METRIC_OPEN), "need": "", "ok": None})
    rows += _his_other_rows(doc, rd)
    return rows


def _metric_value(w: dict, yes: str, no: str, open_: str) -> str:
    m, t = w.get("metric"), _hhmm(w.get("metric_t")) or DASH
    if m == "win":
        return yes.format(t=t)
    if m == "loss":
        return no.format(t=t)
    if m == "flat":
        return V_METRIC_FLAT
    return open_


def float_read(doc) -> Optional[float]:
    """The figure the FILTER read for this doc: the stored `float` when float_state == FLOAT_READ and it is an int / float
    (never a bool), finite and > 0; else None — not checked (nothing on file, a suspect or expired figure, shares
    outstanding at or over the cap, a read fault, or a doc stored before the filter). Never raises."""
    if not isinstance(doc, dict) or doc.get("float_state") != FLOAT_READ:
        return None
    v = _fin(doc.get("float"))
    return v if v is not None and v > 0 else None


def _his_other_rows(doc: dict, rd: dict) -> list:
    """His other videos — each row's `ok` True / False / None (setup.checks), the source in the value. The Float row
    shows the figure the pass's float filter read (float_read) — the filter itself is the pass's verdict (`why`
    float_over, a quiet row); the other rows never change the state."""
    d = _day1(doc)
    fl = float_read(doc)
    spx = _spx_pct(doc)
    price = _fin(rd.get("entry_px"))
    if price is None:
        price = _fin(_d(doc.get("run")).get("c"))
    ck = {}
    if d is not None:
        try:
            ck = _d(SU.checks(d, rd, float_shares=fl, spx_pct=spx, price=price))
        except Exception:                                           # noqa: BLE001
            ck = {}
    skip = None
    if d is not None:
        try:
            skip = SU.skip_px(d)
        except Exception:                                           # noqa: BLE001
            skip = None
    lo, hi = SFR.SF_PRICE_BAND
    return [
        {"key": "float", "label": C_FLOAT, "need": "", "ok": ck.get("float_ok"),
         "value": (V_FLOAT.format(f=_compact(fl), cap=_compact(SFR.SF_FLOAT_MAX)) if fl is not None
                   else V_FLOAT_UNKNOWN.format(cap=_compact(SFR.SF_FLOAT_MAX)))},
        {"key": "cap", "label": C_CAP, "need": "", "ok": ck.get("cap_t_ok"),
         "value": V_CAP.format(g=_pct(ck.get("up_pct", rd.get("gain_pct"))), s3=_n(SFR.SF_UP_AT_ENTRY_S3_PCT),
                               s8=_n(SFR.SF_UP_AT_ENTRY_S8_PCT), t=_n(SFR.SF_MAX_DAY_GAIN_PCT), skip=_px(skip))},
        {"key": "price", "label": C_PRICE, "need": "", "ok": ck.get("price_ok"),
         "value": V_PRICE.format(p=_px(price), lo=_n(lo), hi=_n(hi))},
        {"key": "spx", "label": C_SPX, "need": "", "ok": ck.get("spx_ok"),
         "value": V_SPX.format(x=_pct(spx), dn=_n(SFR.SF_SPX_DOWN_PCT))},
        {"key": "window", "label": C_WINDOW, "need": "", "ok": None,
         "value": V_WINDOW.format(his_from=SFR.SF_HIS_WINDOW_FROM_ET, frm=_hm(SFR.SF_WINDOW_FROM_ET),
                                  to=SFR.SF_WINDOW_TO_ET)},
    ]


def _n(x) -> str:
    return W._num(x)


def _hm(x) -> str:
    return x.strftime("%H:%M") if hasattr(x, "strftime") else str(x)


def _compact(x) -> str:
    return W._compact(x)                                            # the house share formatter, through words


def card(doc: dict, *, v) -> Optional[dict]:
    """One house tile (the past_aplus.card shape) from a qualifying day doc. No stored tile → a bar-less card (the caller
    lists it "no_bars"); a malformed tile RAISES (the caller's fence → "card_fault"). Not a dict → None."""
    from chart_maps.gajjala import tab as GT
    if not isinstance(doc, dict):
        return None
    sym = _sym(doc)
    fr = _frame(doc.get("tile"))
    rd = _d(doc.get("read"))
    g = {"setup": SFR.SF_SUB, "state": STATE, "state_label": W.state_label(doc), "criteria": criteria(doc),
         "missed": [], "unjudged": [], "plan_text": None, "chips": {}, "listed": None,
         "stockfessor": GT._plain({"read": rd, "walks": _d(doc.get("walks")), "ring": doc.get("ring"),
                                   "facts": _d(doc.get("facts")), "holds": _holds(doc), "run": _d(doc.get("run"))})}
    out = {"symbol": sym, "name": doc.get("name"), "href": GT.chart_href(sym, fr["tf"], v), "tf": fr["tf"],
           "bars": fr["bars"], "vol_avg": fr["vol_avg"], "bands": [], "lines": lines(doc), "markers": [], "stats": [],
           "why": "", "badges": [], "curves": fr["curves"], "ema_blink": GT.ema_blink_of(fr), "gajjala": g}
    ax = GT.card_axis(fr, v, sym=sym)
    if ax is not None:
        out["axis"] = ax
    return out


def with_emas(tiles) -> None:
    """2026-12-28, a drawing only: the 50 EMA of these SERVED cards on `ema_overlay`, beside the stored 9 and 21. One function
    for his tab and his Watch List row. The pass builds the 9 and 21 on today's bars alone (SF_PRIOR_SESSIONS), so his
    stored 21 can prove today's bars and nothing earlier: the 50 starts at today's 50th bar, and no prior session is read."""
    from chart_maps import ema_overlay as EO
    EO.attach_minutes([(t, SFR.SF_FRAME) for t in tiles if isinstance(t, dict)], prior_sessions=EO.SF_PRIOR_SESSIONS,
                      reader=None)


# ── the block ──────────────────────────────────────────────────────────────────────────────────────────────────
def _default_days(session, names=None):
    from chart_maps.stockfessor import store
    return store.days_for(session, names)


def _default_last(session):
    from chart_maps.stockfessor import store
    return store.last_pass(session)


def _rs_words(key: str, day=None) -> str:
    """A read-state sentence of words.READ_STATE_WORDS, its {day} filled."""
    return W.READ_STATE_WORDS[key].format(day=_day(day))


def _base(session: date, day1: date) -> dict:
    out = {k: None for k in BLOCK_KEYS}
    out.update({"honesty_text": W.honesty_text(), "rule_label": RULE_LABEL, "rule_text": W.rule_text(),
                "sources_text": W.sources_text(), "quiet": [], "track": None, "n": 0, "n_held": 0, "n_cards": 0,
                "day1": _iso(day1), "session": _iso(session),
                "day_text": DAY_TEXT.format(day1=_day(day1), session=_day(session)), "_tiles": []})
    return out


def block(st=None, *, session, now, is_today, in_window, tf, v, owner=False, days=None, last=None) -> dict:
    """The 🎓 sub's served block (BLOCK_KEYS + `_tiles`, popped by tab.build; len(_tiles) <= GC.TILE_LIMIT_MAX, ordered
    (−run_pct, SYM)). The read state is named, never guessed [D5]: switched off → `off`; the pass doc unreadable or
    `list_fault` → `fault`; no pass doc → `unread`; `no_list` → `no_list`; the day docs unreadable → `fault`. "No runner"
    ONLY for an ok pass that counted 0 runners. `st`, `now`, `is_today`, `in_window`, `tf`, `owner`: the house signature
    (the cards are always SFR.SF_FRAME; the block is the same for every viewer)."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import tab as GT
    from supply_demand import key_levels as KL
    day1 = KL.prev_market_day(session)
    out = _base(session, day1)
    d1w = _day(day1)
    if not SFR.enabled():
        out.update(read_state="off", off_text=_rs_words("off"))
        return out
    out["track"] = _track_soft(session, days)

    def fault():
        out.update(read_state="fault", fault_text=_rs_words("fault"))
        return out

    try:
        ok, p = (last or _default_last)(session)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor board: pass read failed: %s", type(exc).__name__)
        return fault()
    if not ok:
        return fault()
    if not isinstance(p, dict):
        out.update(read_state="unread", unread_text=_rs_words("unread", session))
        return out
    pstate = p.get("state")
    if pstate == "no_list":
        out.update(read_state="no_list", no_list_text=_rs_words("no_list"))
        return out
    if pstate == "list_fault":
        return fault()
    try:
        docs = (days or _default_days)(session)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor board: day docs read failed: %s", type(exc).__name__)
        docs = None
    if not isinstance(docs, list):
        return fault()
    docs = sorted((x for x in docs if isinstance(x, dict) and _sym(x)), key=order_key)
    if not docs and (_fin(p.get("n_runners")) or 0) > 0:
        return fault()                                              # the pass counted runners the read cannot see
    lim = GC.TILE_LIMIT_MAX
    tiles, quiet, n_held = [], [], 0
    for doc in docs:
        sym, t_cut = _sym(doc), False
        if held(doc) is True:
            n_held += 1
        why = quiet_why(doc)
        if why is None:
            try:
                t = card(doc, v=v)
            except Exception as exc:                                # noqa: BLE001 — one name never takes the page down
                log.warning("stockfessor board: card %s failed: %s", sym, type(exc).__name__)
                t, why = None, QUIET_WHYS[7]
            if t is not None and t["bars"]:
                if len(tiles) < lim:
                    tiles.append(t)
                    continue
                why, t_cut = QUIET_WHYS[6], True
            elif why is None:
                why = QUIET_WHYS[5]
        word = W.quiet_words(why, doc, n=lim if why == QUIET_WHYS[6] and t_cut else None)
        text = (QUIET_TEXT_HELD.format(word=word, run=run_text(doc), held=held_text(doc)) if why == QUIET_WHYS[0]
                else QUIET_TEXT.format(word=word, run=run_text(doc)))
        quiet.append({"symbol": sym, "href": GT.chart_href(sym, SFR.SF_FRAME, v), "text": text, "why": why})
    n, n_cards = len(docs), len(tiles)
    out.update({
        "read_state": "ok", "title": TITLE.format(k=n_held, n=n, day=d1w),
        "counts_text": COUNTS_TEXT.format(cards=n_cards, cards_word="card" if n_cards == 1 else "cards", quiet=len(quiet)),
        "empty_text": _rs_words("empty", day1) if n == 0 else None,
        "quiet_summary": (None if not quiet
                          else QUIET_SUMMARY.format(k=len(quiet), names=_names(len(quiet))) if n_cards
                          else QUIET_SUMMARY_ONLY.format(k=len(quiet), names=_names(len(quiet)))),
        "quiet": quiet, "n": n, "n_held": n_held, "n_cards": n_cards, "_tiles": tiles})
    return out


# ── the 🏁 ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _record_from() -> Optional[date]:
    try:
        return date.fromisoformat(str(SFR.SF_RECORD_FROM)[:10])
    except ValueError:
        return None


def _span(session: date, k: int) -> list:
    from supply_demand import key_levels as KL
    out = [session]
    while len(out) < max(1, int(k)):
        out.append(KL.prev_market_day(out[-1]))
    return out                                                      # newest first


def _track_soft(session, days):
    try:
        return track(session, days=days)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("stockfessor board: 🏁 failed: %s", type(exc).__name__)
        return None


def _track_row(doc: dict, w: dict) -> dict:
    rd = _d(doc.get("read"))
    legs = [x for x in (w.get("legs") or []) if isinstance(x, dict)] if isinstance(w.get("legs"), list) else []
    final = w.get("final") is True
    stopped = final and any(x.get("why") == "stop" for x in legs)
    to = SFR.SF_REST_EXIT_ET
    if not final:
        res = TR_RESULT_OPEN
    elif stopped:
        res = TR_RESULT_STOP
    elif legs and legs[-1].get("why") == "close":
        res = TR_RESULT_CLOSE
    else:
        res = TR_RESULT_SOLD.format(to=to)
    ring = _d(doc.get("ring"))
    rt = _hhmm(ring.get("at_utc"))
    return {"date": doc.get("session"), "symbol": _sym(doc),
            "in_text": TR_IN.format(px=_px(rd.get("entry_px")), t=_hhmm(rd.get("entry_t")) or DASH),
            "out_text": _legs_text(w) or None, "result_text": res,
            "metric_text": _metric_value(w, TR_METRIC_YES, TR_METRIC_NO, TR_METRIC_OPEN),
            "seen_text": TR_SEEN.format(t=rt) if rt else None}


def track(session, *, span_sessions=SFR.SF_TRACK_SPAN_SESSIONS, rule=None, days=None) -> dict:
    """🏁 — every 🎓 reclaim with an entry over the last `span_sessions` market sessions from SFR.SF_RECORD_FROM, graded
    by `rule`'s stored walk (default SFR.SF_EXIT_RULE, read at call time — flipping it moves the counts without a
    re-grade). COUNTS only: triggered · stopped (a FINAL walk with a stop leg) · still open (a walk not final). A
    session's unreadable docs are skipped; a doc the pass's float filter set `float_over` is skipped (2026-12-14). Never a
    % or a win count [C9]."""
    rule = rule or SFR.SF_EXIT_RULE
    frm = _record_from()
    rd_days = days or _default_days
    rows = []
    for s in _span(session, span_sessions):
        if frm is None or s < frm:
            continue
        docs = rd_days(s)
        if not isinstance(docs, list):
            continue
        for doc in sorted((x for x in docs if isinstance(x, dict) and _sym(x)), key=order_key):
            r = _d(doc.get("read"))
            w = _walk(doc, rule)
            if r.get("state") != "triggered" or _fin(r.get("entry_px")) is None or not w:
                continue
            if doc.get("why") == QUIET_WHYS[8]:                     # the pass's float filter verdict — never a 🏁 row
                continue
            rows.append(_track_row(doc, w))
    n = len(rows)
    s_n = sum(1 for r in rows if r["result_text"] == TR_RESULT_STOP)
    o_n = sum(1 for r in rows if r["result_text"] == TR_RESULT_OPEN)
    rw = TRACK_RULE_WORDS.get(rule)
    return {"head_text": TRACK_HEAD.format(n=n, s=s_n, o=o_n), "summary_text": TRACK_SUMMARY, "rows": rows,
            "empty_text": TRACK_EMPTY.format(k=span_sessions) if n == 0 else None,
            "span_text": TRACK_SPAN.format(k=span_sessions),
            "rule_text": TRACK_RULE.format(rule=rw.format(to=SFR.SF_REST_EXIT_ET) if rw else rule)}


__all__ = ["BLOCK_KEYS", "READ_STATES", "QUIET_KEYS", "QUIET_WHYS", "TRACK_KEYS", "TRACK_ROW_KEYS", "STATE", "block",
           "card", "with_emas", "track", "order_key", "held", "quiet_why", "criteria", "lines", "float_read", "FLOAT_READ"]
