"""🅰️ Past A+ — an off-strip GG5 sub of the ONE board engine (tab.build): every name with a 🚩 A+ alert in the 📅
runners window, ordered by the previous session's activity (2026-12-13, SPEC ptag rev 2 §3.1, WP be-page).

Ajay 2026-12-13, verbatim: "Can you add an A+ page in Gajjalas like SI.. Also can you check if our P tag has any good
results? Add P tag to SI and Past A+ too.. Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was
on our list for quite sometime I entered and exited that trade butit made good money at the end" · asked which list,
"Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..".

Members = every name with an A+ ring (live + shadow, both seat pages) inside runseat.keep_window(session)
(WC.RUNNERS_KEEP_SESSIONS) — runseat.aplus_rings, the ONE ring reader. The % from trigger = the stored win30 ledger note
(runtrack._notes). Order = the name's stored GG5 read of runners.runner_day(now)[0] (the ONE "day before" engine):
relative volume high → low, then the regular-session gain; no read that day → last, newest A+ first. Cards for names
with a chart on the board session, cut at GC.TILE_LIMIT_MAX here; every other name is a row of ONE list (never dropped).

🅿️ (premarket vs float) is OWNER ONLY and read AFTER the order and the split are final, through the injectable seam
`ptags=` / `_ptags_default` (the frozen §3.0 shape). It never orders, never filters, never gates. Display only: no push,
no gate, no lane, no order. Mongo reads only — nothing is fetched. UNMEASURED. Not advice.

2026-12-14 (SPEC rev 2 §3.3, WP be-page) — other A+ systems on the same page, through a SECOND injectable seam `others=` /
`_others_default` (chart_maps.aplus_sources, lazily). This file never names one: every tag, name and word of another
system comes from the source read the seam answers, normalised by aplus_sources.shape. The 🚩 part is built FIRST by the
code above, untouched; `_with_others` then plans every other piece without touching it (F2 — ONE fence; F3 — the last
resort) and applies the plan with plain assignments. A name held only by another system sits in that system's OWN list
after every 🚩 name, ordered by the SAME order_key; a card by the SAME card() on the seats the 🚩 cards left. Every tile
and row carries src_text / src_title. No system registered (the seam answers []) → the block is main's, the same object.
Display only: no alert, push, gate, lane, order or Watch seat reads any of it.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime
from typing import Callable, Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import gg_like_track as GLT
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import runners as RN
from chart_maps.gajjala_watch import runseat as RS
from chart_maps.gajjala_watch import runtrack as RT

log = logging.getLogger("chart_maps.gajjala.past_aplus")

SUB = GC.PAST_APLUS_SUB
STATE = "past_aplus"
DASH = "—"
WHYS = ("no_chart", "over_limit", "card_fault")
SPLIT_WHY = "split"

BLOCK_KEYS = ("title", "window_text", "day_text", "counts_text", "order_note", "rule_label", "rule_text", "shown_text",
              "notes_fault_text", "ptag_note", "empty_text", "quiet_summary", "quiet_open", "quiet",
              "n", "n_cards", "n_over", "day", "window_from", "window_to")
QUIET_KEYS = ("symbol", "href", "text", "ptag_text", "why")          # why ∈ WHYS

# ── words (all MINE — HIS CALL 12; every number formatted from the named constant, never typed) ─────────────────────
TITLE = "🅰️ Past A+ · {n} {names} · last {keep} sessions"               # keep = WC.RUNNERS_KEEP_SESSIONS; names = names_word(n)
WINDOW_TEXT = "A+ alerts {frm} – {to}"                                   # RS._dayword of the window's first / last day
DAY_TEXT = "Activity read: {day}"                                        # RS._dayword(previous_day)
COUNTS_TEXT = "{cards} with a chart this session · {quiet} in the list under the cards"
ORDER_NOTE = ("Most active on {day} first — relative volume, then the day's gain. A name with no read that day goes "
              "last, newest A+ first. 🚫 names last.")
RULE_LABEL = "ⓘ how this page is read"
RULE_TEXT = ("Every name with a 🚩 A+ alert in the last {keep} market sessions (the 📅 runners window) — winners and "
             "non-winners alike. 🎯 % = the high after the alert against its trigger, the Track record's own number; "
             "+{ap}% or more is a winner. Activity = the name's stored 5-minute read of {day}: relative volume (the 💋 "
             "sort's Rel volume), then the regular-session gain. A list only: no alert, no gate, no lane, no order. "
             "UNMEASURED.")                                                # ap = WC.RUNNERS_SEAT_APLUS_PCT — no 🅿️ word (every viewer)
STATE_MEASURED = "{chip} · {date}"                 # chip = WC.RUNNERS_SEAT_CHIP_APLUS.format(pct=RN.pct_show(run_pct, 0) or "—")
STATE_UNMEASURED = "🎯 A+ · {date} · not measured yet"
STATE_SPLIT = "🎯 A+ · {date} · not measured (split)"                    # note why == "split"
STATE_MORE = " · {n} A+"                           # appended when the name rang more than once in the window
RING_TEXT = ("{setup} rang {ring_date} {ring_at} ET at {trigger}: high {high} at {at} ET on {date} = {pct} above the "
             "trigger ({frm}–{to} ET)")           # the Watch title's own first sentence; RS._px, RN.pct_show, RS._dayword
RING_UNMEASURED = "{setup} rang {ring_date} {ring_at} ET at {trigger} — not measured yet"
RING_LABEL = "🎯 A+"
ACT_LABEL = "activity {day}"
ACT_TEXT = "{rvol} · {gain} on the day"            # rvol = drop10_tab.rvol_text(rv); gain = GT._pct(gain); a missing half is dropped
ACT_RVOL_ONLY = "{rvol}"
ACT_GAIN_ONLY = "{gain} on the day"
ACT_NONE = "no read on {day}"
PTAG_KEY = "ptag"
PTAG_LABEL = "🅿️ premarket vs float"                                     # [C1]
PT_RING_ON = "A+ day {date}: 🅿️ {text}"                                  # text = page_history's own words for that session
PT_RING_NONE = "A+ day {date}: no 🅿️"                                    # that session is on file; this name printed none
PT_RING_UNFILED = "A+ day {date}: 🅿️ not on file"                        # that session is not on file
PT_JOIN = " · "
PTAG_FAULT_TEXT = "🅿️ could not be read this time — the names, dates and order are right."
QUIET_SUMMARY = "{k} more past A+ {names} — no chart this session"     # names = names_word(k) — "1 more past A+ name"
QUIET_SUMMARY_ONLY = "{k} past A+ {names} — no chart this session"       # [C5] no card at all: no "more"
QUIET_SUMMARY_OVER = "{k} more past A+ {names} — {a} with no chart this session, {b} past the first {lim} cards"   # [C7]
QUIET_TEXT = "{state} · {act}"                      # the name's own pill words + its activity words
QUIET_TEXT_OVER = "{state} · {act} · past the first {lim} cards"        # [C7] lim = GC.TILE_LIMIT_MAX
SHOWN_TEXT = "Showing the first {lim} of {n} cards — the other {b} are in the list under the cards."
EMPTY_TEXT = "No 🚩 A+ alert in the last {keep} sessions."
NO_CARDS_TEXT = "{n} past A+ {names} — none has a chart this session yet. The list is open below."   # [C5]
FAULT_TEXT = "🅰️ The past A+ list could not be read this time — the next re-read tries again."
NOTES_FAULT_TEXT = "The 🎯 % from A+ could not be read this time — the names, dates and order are right."

# ── other A+ systems on this page (2026-12-14, SPEC §3.3) — this file never names one: {tag} / {name} / its words come
# from the source read the seam answers (chart_maps.aplus_sources, lazily). Served ONLY when a system is registered. ──
SRC_GG, SRC_GG_TAG, SRC_GG_NAME = "gg", "🚩", "Gajjala"
SRC_BLOCK_KEYS = ("others", "src_counts_text", "src_note", "n_gg")
SRC_QUIET_KEYS = ("section", "src_text", "src_title", "other_text")
SRC_TILE_KEYS = ("src_text", "src_title")
SRC_PA_KEYS = ("sources", "others")                                       # the two keys added to a tile's past_aplus
OTHER_KEYS = ("key", "tag", "name", "state", "n", "n_only", "n_both", "n_cards", "n_rows", "n_over", "summary", "open",
              "fault_text", "empty_text", "partial_text")
OTHERS_DOWN_TEXT = "Another system's A+ list could not be read this time — the 🚩 names, dates and order are right."
OTHERS_DOWN = {"key": "other", "tag": "", "name": "another system", "state": "fault", "fault_text": OTHERS_DOWN_TEXT,
               "empty_text": "", "tag_title": "", "rule_text": "", "best_span": "", "names": {}, "dropped": 0}
SRC_JOIN = " "                                                            # "🚩 X" — 🚩 first, then registry order
SRC_TITLE_PART = "{tag} {name} A+ · {date}"                               # newest ring's day; + STATE_MORE when > 1
SRC_TITLE_JOIN = " · "
TITLE_SRC = "🅰️ Past A+ · {n} {names} · {parts} · last {keep} sessions"
SRC_PART = "{tag} {n} {name}"
SRC_PART_FAULT = "{tag} {name} not read"                                  # .strip() — OTHERS_DOWN has no tag
SRC_BOTH = "{n} in both"
SRC_NOTE_GG = "🚩 = a Gajjala A+ alert."
SRC_NOTE_BOTH = "Both tags = the name had both in these sessions; it is counted once."
RULE_SRC_LEAD = "Two systems' A+ on one page — {systems}. "
RULE_SRC_SYSTEMS_JOIN = " and "
ORDER_SRC_TAIL = (" {tag} {name} names with no 🚩 A+ come after every 🚩 name, in their own list: most active on {day} "
                  "first where Gajjala's 5-minute read exists; with no read, newest A+ day first, then A–Z.")
COUNTS_TEXT_SRC = "{cards} with a chart this session · {quiet} in the lists under the cards"
SHOWN_TEXT_SRC = "Showing the first {lim} of {n} cards — the other {b} are in the lists under the cards."
GG_FOLD_TAG = "🚩 "
OTHER_MORE = "more "
OTHER_SUMMARY = "{tag} {k} {more}{name} A+ {names} — no chart this session"
OTHER_SUMMARY_OVER = "{tag} {k} {more}{name} A+ {names} — {a} with no chart this session, {b} past the first {lim} cards"
OTHER_STATE = "{tag} A+ · {date} · {result}"                              # result = the system's own served word
OTHER_BEST = " · best high {pct}"                                         # sessions unknown or 0
OTHER_BEST_IN = " · best high {pct} in {k} {sessions}"                    # k = the ring's sessions ≥ 1
OTHER_STATE_PLAIN = "{tag} A+"                                            # the per-name fallback
OTHER_RING_LABEL = "{tag} A+"
OTHER_RING_TEXT = "{setup} · {ring_date}: {rang} · trigger {trigger} · {detail}"   # an empty piece is skipped:
OTHER_RING_DAY = "{ring_date}: {rang}"                                    # … composed from these parts
OTHER_RING_TRIGGER = "trigger {trigger}"
OTHER_RING_SEP = " · "
OTHER_RING_BEST_HEAD = " · best high {pct} above the trigger"         # pct = RN.pct_show(best_pct)
OTHER_RING_BEST_K = " in {k} {sessions}"                                  # dropped when sessions is unknown or 0
OTHER_RING_SPAN = " ({span})"                                             # span = the system's best_span; dropped when ""
OTHER_RING_BEST = OTHER_RING_BEST_HEAD + OTHER_RING_BEST_K + OTHER_RING_SPAN
OTHER_QUIET_TEXT = "{state}"                                              # the pill only
OTHER_QUIET_ACT = " · {act}"                                              # ONLY when the name has a read that day
OTHER_QUIET_OVER = " · past the first {lim} cards"
OTHER_PARTIAL = "{k} {tag} {name} A+ {rows} could not be read and {are} not listed."


# ── small helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


def names_word(k) -> str:
    """"name" for exactly one, "names" otherwise — the count words never read "1 … names"."""
    return "name" if k == 1 else "names"


def _nan(x) -> bool:
    return isinstance(x, float) and not math.isfinite(x)


def _s(x) -> Optional[str]:
    return x if isinstance(x, str) and x.strip() else None


def _d(x) -> Optional[date]:
    return RS._as_date(x) if isinstance(x, (str, date)) else None


def _day(x) -> str:
    d = _d(x)
    return RS._dayword(d) if d is not None else DASH


def _px(x) -> str:
    return RS._px(x) if _fin(x) is not None else DASH


def _setup_word(setup) -> str:
    from chart_maps.gajjala import tab as GT
    meta = GT.SUB_META.get(setup) if isinstance(setup, str) else None
    if meta:
        return "%s %s" % meta
    return setup if isinstance(setup, str) and setup else DASH


# ── the reads ───────────────────────────────────────────────────────────────────────────────────────────────────
def window(session) -> list:
    """runseat.keep_window(session) — WC.RUNNERS_KEEP_SESSIONS market sessions, today included, oldest first."""
    return RS.keep_window(session)


def previous_day(now) -> date:
    """runners.runner_day(now)[0] — the ONE "day before" engine (in the pass window: the market day before today;
    otherwise the last completed session)."""
    return RN.runner_day(now)[0]


def _ring_sort(r: dict) -> tuple:
    return (str(r.get("date") or ""), str(r.get("at_et") or ""), str(r.get("id") or ""))


def members(win, *, stores=None) -> dict:
    """{SYM: [ring…] newest first} — runseat.aplus_rings over `win` (kind aplus, lines live / shadow, both seat pages).
    RAISES on a ledger read fault (the tab's fence serves FAULT_TEXT)."""
    rings = RS.aplus_rings(list(win), stores=stores if stores is not None else RT._default_stores())
    out: dict = {}
    for r in rings:
        sym = str((r or {}).get("symbol") or "").upper()
        if sym:
            out.setdefault(sym, []).append(r)
    return {s: sorted(v, key=_ring_sort, reverse=True) for s, v in out.items()}


def notes(win, stores) -> Optional[dict]:
    """runtrack._notes over `win` — {ledger id: {"gg_like", "win30"}}; None = a read fault (never raises)."""
    try:
        return RT._notes(list(win), stores if stores is not None else RT._default_stores())
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala past aplus: notes read failed: %s", type(exc).__name__)
        return None


def ring_read(ring: dict, note) -> dict:
    """One ring + its stored win30 note, finite-guarded. `measured` only when the note says measured AND its run_pct
    is finite (a NaN anywhere → not measured). `passed` = gg_like_track.win30_of — its own stale rule."""
    w = note if isinstance(note, dict) else None
    nan_any = bool(w) and any(_nan(w.get(k)) for k in ("run_pct", "high_px", "trigger"))
    measured = bool(w) and w.get("measured") is True and _fin(w.get("run_pct")) is not None and not nan_any
    try:
        passed = GLT.win30_of({"win30": w}) if w is not None else None
    except Exception:                                               # noqa: BLE001
        passed = None
    if passed is not None and not measured:
        passed = None
    return {"id": ring.get("id"), "date": _s(ring.get("date")), "at_et": _s(ring.get("at_et")),
            "setup": _s(ring.get("setup")), "trigger": _fin(ring.get("trigger")),
            "play_day": _s(ring.get("play_day")), "measured": measured,
            "run_pct": _fin(w.get("run_pct")) if measured else None, "passed": passed,
            "why": _s(w.get("why")) if w else None,
            "high_px": _fin(w.get("high_px")) if measured else None,
            "high_et": _s(w.get("high_et")) if measured else None,
            "from_et": _s(w.get("from_et")) if measured else None,
            "to_et": _s(w.get("to_et")) if measured else None}


def activity(st, day, names) -> dict:
    """ONE projected find of the GG5 reads of `day` → {SYM: {"rv", "rvol", "gain"}}. `rvol` = ctx.rvol.rvol when finite
    and > 0, else None; `gain` = ctx.reg_gain_pct when finite. A name with no doc that day is NOT a key. No handle →
    LookupError (the tab's fence)."""
    c = st.coll(ST.READS) if st is not None else None
    if c is None:
        raise LookupError("no reads handle")
    names = [str(s).upper() for s in names or [] if s]
    if not names:
        return {}
    iso = day.isoformat() if isinstance(day, (date, datetime)) else str(day)
    out: dict = {}
    for d in c.find({"date": iso, "symbol": {"$in": names}}, {"symbol": 1, "ctx.rvol": 1, "ctx.reg_gain_pct": 1}):
        if not isinstance(d, dict) or not d.get("symbol"):
            continue
        ctx = d.get("ctx") if isinstance(d.get("ctx"), dict) else {}
        rv = ctx.get("rvol") if isinstance(ctx.get("rvol"), dict) else None
        r = _fin((rv or {}).get("rvol"))
        out[str(d["symbol"]).upper()] = {"rv": rv, "rvol": r if r is not None and r > 0 else None,
                                         "gain": _fin(ctx.get("reg_gain_pct"))}
    return out


# ── the order (never sees a 🅿️ value) ───────────────────────────────────────────────────────────────────────────
def order_key(row: dict) -> tuple:
    """Ascending: a previous-day read with a known RVOL first (RVOL ↓, then gain ↓, no gain after a gain), then a read
    with no RVOL (gain ↓), then no read that day (newest A+ first); ties A–Z."""
    sym = str(row.get("symbol") or "")
    act = row.get("act")
    if isinstance(act, dict):
        rvol, gain = act.get("rvol"), act.get("gain")
        if rvol is not None:
            return (0, -rvol, 0 if gain is not None else 1, -(gain or 0.0), sym)
        return (1, 0.0, 0 if gain is not None else 1, -(gain or 0.0), sym)
    newest = _d((row.get("rings") or row.get("orings") or [{}])[0].get("date"))
    return (2, -(newest.toordinal() if newest else 0), 0, 0.0, sym)


# ── the words of one name ───────────────────────────────────────────────────────────────────────────────────────
def state_label(row: dict) -> str:
    """The card pill: the NEWEST ring of the name (+ " · N A+" when it rang more than once). No 🅿️ word. A name held
    only by another A+ system (no 🚩 ring) → that system's own pill (`other_state`)."""
    if not row.get("rings") and row.get("orings"):
        return other_state(row["osrc"], row["orings"])
    rings = row.get("rings") or []
    r = rings[0] if rings else {}
    dw = _day(r.get("date"))
    if r.get("measured"):
        chip = WC.RUNNERS_SEAT_CHIP_APLUS.format(pct=RN.pct_show(r.get("run_pct"), 0) or DASH)
        s = STATE_MEASURED.format(chip=chip, date=dw)
    elif r.get("why") == SPLIT_WHY:
        s = STATE_SPLIT.format(date=dw)
    else:
        s = STATE_UNMEASURED.format(date=dw)
    return s + (STATE_MORE.format(n=len(rings)) if len(rings) > 1 else "")


def ring_text(r: dict) -> str:
    kw = dict(setup=_setup_word(r.get("setup")), ring_date=_day(r.get("date")), ring_at=r.get("at_et") or DASH,
              trigger=_px(r.get("trigger")))
    if not r.get("measured"):
        return RING_UNMEASURED.format(**kw)
    return RING_TEXT.format(**kw, high=_px(r.get("high_px")), at=r.get("high_et") or DASH,
                            date=_day(r.get("play_day") or r.get("date")),
                            pct=RN.pct_show(r.get("run_pct")) or DASH, frm=r.get("from_et") or DASH,
                            to=r.get("to_et") or DASH)


def act_text(row: dict, day) -> str:
    from chart_maps import drop10_tab as DT10
    from chart_maps.gajjala import tab as GT
    act = row.get("act")
    if not isinstance(act, dict):
        return ACT_NONE.format(day=_day(day))
    rv_doc = act.get("rv") if isinstance(act.get("rv"), dict) else {}
    sp = rv_doc.get("session_pct")
    sp_bad = sp is not None and _fin(sp) is None                     # a stored NaN / inf / non-number → no RVOL words
    rv = DT10.rvol_text(rv_doc) if act.get("rvol") is not None and not sp_bad else None
    g = GT._pct(act.get("gain")) if act.get("gain") is not None else None
    if rv and g:
        return ACT_TEXT.format(rvol=rv, gain=g)
    if rv:
        return ACT_RVOL_ONLY.format(rvol=rv)
    if g:
        return ACT_GAIN_ONLY.format(gain=g)
    return DASH


def _criteria(row: dict, day) -> list:
    if not row.get("rings") and row.get("orings"):
        rows = [other_ring_row(row["osrc"], r, i) for i, r in enumerate(row["orings"], start=1)]
    else:
        rows = [{"key": "aplus_%d" % i, "label": RING_LABEL, "value": ring_text(r), "need": "", "ok": True}
                for i, r in enumerate(row.get("rings") or [], start=1)]
    rows.append({"key": "activity", "label": ACT_LABEL.format(day=_day(day)), "value": act_text(row, day),
                 "need": "", "ok": None})
    return rows


def card(read_doc: dict, row: dict, *, tf: str, scan_row: dict, sess: dict, halt_doc, listed_info, pass_at, v,
         day=None) -> dict:
    """One house card (the high_si.card recipe without the SI rows). No buy marker, no ENTRY line, no plan. A read doc
    with no stored tile → a bar-less card (the caller lists it "no_chart"); a malformed tile RAISES (the caller's
    per-name fence → "card_fault")."""
    from chart_maps.gajjala import tab as GT
    vv = V.of(v)
    tile = read_doc.get("tile")
    if tile is not None and not isinstance(tile, dict):
        raise ValueError("malformed stored tile")
    for f in vv.tfs:
        b = (tile or {}).get("bars%s" % V.frame_minutes(f, vv))
        if b is not None and not isinstance(b, list):
            raise ValueError("malformed stored tile")
    fr = GT._tile_frame(read_doc, tf, vv)
    if not fr["bars"]:
        for f in vv.tfs:
            alt = GT._tile_frame(read_doc, f, vv)
            if alt["bars"]:
                fr = alt
                break
    sym = str(row.get("symbol") or "").upper()
    scan_row = scan_row or {}
    stats = [s for s in ({"k": "Change", "v": GT._pct(scan_row.get("change_pct"))},
                         {"k": "Volume", "v": GT._compact(scan_row.get("volume"))}) if s["v"]]
    chips = GT._chips(read_doc, SUB, {}, scan_row, sess or {}, halt_doc, None, pass_at=pass_at)
    act = row.get("act") if isinstance(row.get("act"), dict) else {}
    d = _d(day)
    g = {"setup": SUB, "state": STATE, "state_label": state_label(row), "criteria": _criteria(row, day),
         "missed": [], "unjudged": [], "plan_text": None, "chips": chips, "listed": GT._listed_block(listed_info),
         "past_aplus": {"rings": [{k: v_ for k, v_ in r.items() if k != "id"} for r in row.get("rings") or []],
                        "n_rings": len(row.get("rings") or []), "day": d.isoformat() if d else None,
                        "rvol": act.get("rvol"), "gain_pct": act.get("gain")}}
    vol_avg = fr.get("vol_avg") if isinstance(fr.get("vol_avg"), dict) else None
    out = {"symbol": sym, "name": read_doc.get("name"), "href": GT.chart_href(sym, fr["tf"], vv), "tf": fr["tf"],
           "bars": fr["bars"], "vol_avg": vol_avg, "bands": [], "lines": [], "markers": [], "stats": stats,
           "why": "", "badges": [], "curves": fr["curves"], "ema_blink": GT.ema_blink_of(fr), "gajjala": g}
    ax = GT.card_axis(fr, vv, sym=sym)
    if ax is not None:
        out["axis"] = ax
    return out


# ── 🅿️ (owner only, after the order) ────────────────────────────────────────────────────────────────────────────
def ptag_words(rings, hist) -> Optional[str]:
    """The name's ONE 🅿️ sentence from a page_history body (state "ok"): one part per DISTINCT ring date, newest first
    (printed / filed with no print / not on file), then the served summary. Every figure is a served word of
    page_history — none of its own. Nothing to say → None."""
    if not isinstance(hist, dict) or not rings:
        return None
    by = hist.get("by") if isinstance(hist.get("by"), dict) else {}
    sym = str((rings[0] or {}).get("symbol") or "").upper()
    row = by.get(sym) if isinstance(by.get(sym), dict) else {}
    days = row.get("days") if isinstance(row.get("days"), dict) else {}
    on_file = {x for x in (hist.get("on_file") if isinstance(hist.get("on_file"), list) else []) if isinstance(x, str)}
    parts, seen = [], set()
    for r in rings:
        iso = _s((r or {}).get("date"))
        if iso is None or iso in seen:
            continue
        seen.add(iso)
        dw = _day(iso)
        if iso in days:
            txt = _s(days.get(iso))
            if txt is not None:
                parts.append(PT_RING_ON.format(date=dw, text=txt))
        elif iso in on_file:
            parts.append(PT_RING_NONE.format(date=dw))
        else:
            parts.append(PT_RING_UNFILED.format(date=dw))
    summ = _s(row.get("summary"))
    if summ is not None:
        parts.append(summ)
    return PT_JOIN.join(parts) if parts else None


def _ptags_default(session, names) -> dict:
    """The ONE 🅿️ reader of this page — lazy, so nothing is imported at module load."""
    from chart_maps.gg_tags import serve as TG
    return TG.page_history(session, names)


def _count(row: dict) -> dict:
    c = row.get("count")
    return {"count": c if isinstance(c, int) and not isinstance(c, bool) else None,
            "count_text": _s(row.get("count_text"))}


def _apply_ptags(h, tiles: list, quiet: list, rows_by: dict) -> Optional[str]:
    """Lays the 🅿️ words of a page_history body on the final tiles and list rows; returns the block's ptag_note."""
    if not isinstance(h, dict):
        return PTAG_FAULT_TEXT
    state = h.get("state")
    if state == "off":
        return None
    if state != "ok":
        return _s(h.get("note")) or PTAG_FAULT_TEXT
    by = h.get("by") if isinstance(h.get("by"), dict) else {}
    for t in tiles:
        sym = t.get("symbol")
        rings = rows_by.get(sym, {}).get("_raw") or []
        g = t["gajjala"]
        words = ptag_words(rings, h)
        if words:
            g["criteria"].append({"key": PTAG_KEY, "label": PTAG_LABEL, "value": words, "need": "", "ok": None})
        g["past_aplus"]["ptag"] = _count(by.get(sym) if isinstance(by.get(sym), dict) else {})
    for q in quiet:
        q["ptag_text"] = ptag_words(rows_by.get(q["symbol"], {}).get("_raw") or [], h)
    return _s(h.get("note"))


def _note_of(nt: dict, ring: dict):
    n = nt.get(ring.get("id")) if isinstance(ring, dict) else None
    return n.get("win30") if isinstance(n, dict) else None


# ── the block ───────────────────────────────────────────────────────────────────────────────────────────────────
def block(st, *, session, now, is_today, in_window, tf, reads_by, scan_row: Callable, sess, halts_by, listed,
          pass_at, v, owner=False, stores=None, ptags: Optional[Callable] = None,
          others: Optional[Callable] = None) -> dict:
    """The 🅰️ sub's served block (+ `_tiles`, popped by tab.build; len(_tiles) <= GC.TILE_LIMIT_MAX). RAISES on the
    ring read or the activity read (the tab's fence → FAULT_TEXT). 🅿️ only when `owner is True`, after the order and
    the split are final; anyone else: the seam is never called. Other A+ systems (`others=` / `_others_default`) are
    read only after the 🚩 block is final (`_with_others`) and never raise out of it."""
    from chart_maps.gajjala import tab as GT
    win = window(session)
    day = previous_day(now)
    sts = stores if stores is not None else RT._default_stores()
    by = members(win, stores=sts)
    nt = notes(win, sts)
    notes_fault = nt is None
    nt = nt or {}
    acts = activity(st, day, sorted(by))
    rows = []
    for sym, raw in by.items():
        rr = [ring_read(r, _note_of(nt, r)) for r in raw]
        rows.append({"symbol": sym, "rings": rr, "_raw": raw, "act": acts.get(sym)})
    rows.sort(key=order_key)
    lim = GC.TILE_LIMIT_MAX
    reads_by = reads_by or {}
    tiles, quiet, n_over = [], [], 0
    for row in rows:
        sym = row["symbol"]
        doc = reads_by.get(sym)
        why = WHYS[0]
        t = None
        if isinstance(doc, dict):
            try:
                t = card(doc, row, tf=tf, scan_row=scan_row(sym) if callable(scan_row) else {}, sess=sess,
                         halt_doc=(halts_by or {}).get(sym), listed_info=(listed or {}).get(sym), pass_at=pass_at,
                         v=v, day=day)
            except Exception as exc:                                # noqa: BLE001 — one name never takes the page down
                log.warning("gajjala past aplus: card %s failed: %s", sym, type(exc).__name__)
                t, why = None, WHYS[2]
        if t is not None and t["bars"]:
            if len(tiles) < lim:
                tiles.append(t)
                continue
            why = WHYS[1]
            n_over += 1
        st_words, a_words = state_label(row), act_text(row, day)
        text = (QUIET_TEXT_OVER.format(state=st_words, act=a_words, lim=lim) if why == WHYS[1]
                else QUIET_TEXT.format(state=st_words, act=a_words))
        quiet.append({"symbol": sym, "href": GT.chart_href(sym, tf, v), "text": text, "ptag_text": None, "why": why})
    ptag_note = None
    if owner is True:                                               # 🅿️ — the tags' own owner rule; after the split
        rows_by = {r["symbol"]: r for r in rows}
        try:
            h = (ptags or _ptags_default)(session, [r["symbol"] for r in rows])
        except Exception as exc:                                    # noqa: BLE001
            log.warning("gajjala past aplus: 🅿️ read failed: %s", type(exc).__name__)
            h = None
            ptag_note = PTAG_FAULT_TEXT
        else:
            try:
                ptag_note = _apply_ptags(h, tiles, quiet, rows_by)
            except Exception as exc:                                # noqa: BLE001 — the words fail, the page stands
                log.warning("gajjala past aplus: 🅿️ words failed: %s", type(exc).__name__)
                for t in tiles:
                    g = t["gajjala"]
                    g["criteria"] = [c for c in g["criteria"] if c.get("key") != PTAG_KEY]
                    g["past_aplus"].pop("ptag", None)
                for q in quiet:
                    q["ptag_text"] = None
                ptag_note = PTAG_FAULT_TEXT
    n, n_cards = len(rows), len(tiles)
    keep = WC.RUNNERS_KEEP_SESSIONS
    dw = _day(day)
    if n == 0:
        empty = EMPTY_TEXT.format(keep=keep)
    elif n_cards == 0:
        empty = NO_CARDS_TEXT.format(n=n, names=names_word(n))
    else:
        empty = None
    if not quiet:
        qsum = None
    elif n_cards == 0:
        qsum = QUIET_SUMMARY_ONLY.format(k=len(quiet), names=names_word(len(quiet)))
    elif n_over > 0:
        qsum = QUIET_SUMMARY_OVER.format(k=len(quiet), names=names_word(len(quiet)), a=len(quiet) - n_over,
                                         b=n_over, lim=lim)
    else:
        qsum = QUIET_SUMMARY.format(k=len(quiet), names=names_word(len(quiet)))
    out = {"title": TITLE.format(n=n, names=names_word(n), keep=keep),
           "window_text": WINDOW_TEXT.format(frm=_day(win[0]), to=_day(win[-1])) if win else None,
           "day_text": DAY_TEXT.format(day=dw), "counts_text": COUNTS_TEXT.format(cards=n_cards, quiet=len(quiet)),
           "order_note": ORDER_NOTE.format(day=dw), "rule_label": RULE_LABEL,
           "rule_text": RULE_TEXT.format(keep=keep, ap=WC.RUNNERS_SEAT_APLUS_PCT, day=dw),
           "shown_text": SHOWN_TEXT.format(lim=lim, n=n_cards + n_over, b=n_over) if n_over > 0 else None,
           "notes_fault_text": NOTES_FAULT_TEXT if notes_fault else None, "ptag_note": ptag_note,
           "empty_text": empty, "quiet_summary": qsum, "quiet_open": n_cards == 0 and bool(quiet), "quiet": quiet,
           "n": n, "n_cards": n_cards, "n_over": n_over, "day": day.isoformat() if isinstance(day, date) else None,
           "window_from": win[0].isoformat() if win else None, "window_to": win[-1].isoformat() if win else None,
           "_tiles": tiles}
    ctx = {"st": st, "win": win, "day": day, "by": by, "rows": rows, "tiles": tiles, "quiet": quiet, "n_over": n_over,
           "lim": lim, "tf": tf, "reads_by": reads_by, "scan_row": scan_row, "sess": sess, "halts_by": halts_by,
           "listed": listed, "pass_at": pass_at, "v": v}
    return _with_others(out, ctx, others)


# ── other A+ systems (2026-12-14, SPEC §3.3 B-E) — F1 the seam → F2 the plan (ONE fence) → F3 the last resort ─────────
SRC_STATE_OK = "ok"
SRC_SYSTEM = "{tag} {name}"


def sessions_word(k) -> str:
    """"session" for exactly one, "sessions" otherwise."""
    return "session" if k == 1 else "sessions"


def _k_ok(k) -> bool:
    return isinstance(k, int) and not isinstance(k, bool) and k >= 1


def others_down_entry() -> dict:
    """The OTHER_KEYS entry of OTHERS_DOWN — constants only (F3)."""
    return {"key": OTHERS_DOWN["key"], "tag": OTHERS_DOWN["tag"], "name": OTHERS_DOWN["name"],
            "state": OTHERS_DOWN["state"], "n": 0, "n_only": 0, "n_both": 0, "n_cards": 0, "n_rows": 0, "n_over": 0,
            "summary": None, "open": False, "fault_text": OTHERS_DOWN_TEXT, "empty_text": None, "partial_text": None}


def _others_default(win) -> list:
    """The ONE reader of other A+ systems — lazy, so nothing is imported at module load."""
    from chart_maps import aplus_sources as AS
    return AS.read(win)


def other_reads(win, others=None) -> list:
    """F1 — the seam. [] = no other system registered (nothing past the seam is imported). A raise, a non-list, an
    unimportable normaliser or nothing shapeable → [OTHERS_DOWN]. Every entry goes through aplus_sources.shape — the
    page never trusts the seam. A key equal to the 🚩 section's, or seen before, is left out."""
    try:
        got = (others if others is not None else _others_default)(win)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala past aplus: other systems read failed: %s", type(exc).__name__)
        return [OTHERS_DOWN]
    if isinstance(got, list) and not got:
        return []
    if not isinstance(got, list):
        log.warning("gajjala past aplus: other systems answered %s", type(got).__name__)
        return [OTHERS_DOWN]
    try:
        from chart_maps import aplus_sources as AS
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala past aplus: other systems normaliser unreadable: %s", type(exc).__name__)
        return [OTHERS_DOWN]
    out, seen = [], {SRC_GG}
    for e in got:
        s = AS.shape(e)
        if s is None or s["key"] in seen:
            continue
        seen.add(s["key"])
        out.append(s)
    return out or [OTHERS_DOWN]


def other_only(by, srcs) -> dict:
    """{SYM: [(src, rings)…]} — the names of `srcs` NOT in `by` (no 🚩 ring), registry order."""
    out: dict = {}
    for s in srcs:
        for sym, rings in s["names"].items():
            if sym not in by and rings:
                out.setdefault(sym, []).append((s, rings))
    return out


def other_state(src, rings) -> str:
    """The pill of another system's rings (newest first): its own result first, then the best high with the sessions
    held, + " · N A+" when it rang more than once. Never the 🚩 chip words."""
    r = rings[0]
    s = OTHER_STATE.format(tag=src["tag"], date=_day(r.get("date")), result=r.get("result") or DASH)
    pct = RN.pct_show(r.get("best_pct"), 0) if _fin(r.get("best_pct")) is not None else None
    if pct:
        k = r.get("sessions")
        s += OTHER_BEST_IN.format(pct=pct, k=k, sessions=sessions_word(k)) if _k_ok(k) else OTHER_BEST.format(pct=pct)
    return s + (STATE_MORE.format(n=len(rings)) if len(rings) > 1 else "")


def other_ring_text(src, ring) -> str:
    """One other ring's criteria words (OTHER_RING_TEXT, an empty piece skipped) + the best high when it is a number."""
    trig = _fin(ring.get("trigger"))
    rang = ring.get("rang_text") or ""
    dw = _day(ring.get("date"))
    parts = (ring.get("setup_label") or "", OTHER_RING_DAY.format(ring_date=dw, rang=rang) if rang else dw,
             OTHER_RING_TRIGGER.format(trigger=_px(trig)) if trig is not None else "", ring.get("detail") or "")
    s = OTHER_RING_SEP.join(p for p in parts if p)
    pct = RN.pct_show(ring.get("best_pct")) if _fin(ring.get("best_pct")) is not None else None
    if pct:
        k = ring.get("sessions")
        s += OTHER_RING_BEST_HEAD.format(pct=pct)
        if _k_ok(k):
            s += OTHER_RING_BEST_K.format(k=k, sessions=sessions_word(k))
        span = src.get("best_span") or ""
        if span:
            s += OTHER_RING_SPAN.format(span=span)
    return s


def other_ring_row(src, ring, i) -> dict:
    return {"key": "%s_aplus_%d" % (src["key"], i), "label": OTHER_RING_LABEL.format(tag=src["tag"]),
            "value": other_ring_text(src, ring), "need": "", "ok": None}


def _title_part(tag, name, rings) -> str:
    r = rings[0] if rings and isinstance(rings[0], dict) else {}
    return SRC_TITLE_PART.format(tag=tag, name=name, date=_day(r.get("date"))) + (
        STATE_MORE.format(n=len(rings)) if len(rings) > 1 else "")


def _src_words(gg_rings, held) -> tuple:
    """(src_text, src_title) — 🚩 first when the name has a 🚩 ring, then each other system in registry order."""
    tags, titles = [], []
    if gg_rings:
        tags.append(SRC_GG_TAG)
        titles.append(_title_part(SRC_GG_TAG, SRC_GG_NAME, gg_rings))
    for s, rings in held:
        tags.append(s["tag"])
        titles.append(_title_part(s["tag"], s["name"], rings))
    return SRC_JOIN.join(tags), SRC_TITLE_JOIN.join(titles)


def _others_of(held) -> dict:
    return {s["key"]: {"rings": [{k: v_ for k, v_ in r.items() if k != "id"} for r in rings], "n_rings": len(rings)}
            for s, rings in held}


def _plan_others(out, ctx, srcs) -> dict:
    """PURE — reads `out` / `ctx`, mutates neither. Every piece of every other system, planned after the 🚩 part is
    final: other-only rows (their OWN section after every 🚩 name, by the SAME order_key, cards by the SAME card() on the
    seats the 🚩 cards left), both-name additions (each other criteria row in its own try, never inside card()), the
    source words of every tile and row, the per-section counts and the block words."""
    from chart_maps.gajjala import tab as GT
    by, day, lim, tf, v = ctx["by"], ctx["day"], ctx["lim"], ctx["tf"], ctx["v"]
    tiles, quiet = ctx["tiles"], ctx["quiet"]
    reads_by = ctx["reads_by"] or {}
    scan_row = ctx["scan_row"]
    ok = [s for s in srcs if s["state"] == SRC_STATE_OK]
    extra = other_only(by, ok) if ok else {}
    both = {}
    for sym in by:
        held = [(s, s["names"][sym]) for s in ok if s["names"].get(sym)]
        if held:
            both[sym] = held
    acts_o = activity(ctx["st"], day, sorted(extra)) if extra else {}
    orows = [{"symbol": sym, "rings": [], "_raw": [], "act": acts_o.get(sym), "orings": held[0][1],
              "osrc": held[0][0], "section": held[0][0]["key"]} for sym, held in extra.items()]
    orows.sort(key=order_key)

    # ── other-only names: their own sections, registry order ──
    seats = lim - len(tiles)
    new_tiles, new_quiet = [], []
    sec = {s["key"]: {"n_cards": 0, "n_rows": 0, "n_over": 0} for s in srcs}
    for s in ok:
        for row in (r for r in orows if r["section"] == s["key"]):
            sym = row["symbol"]
            held = extra[sym]
            src_text, src_title = _src_words([], held)
            doc = reads_by.get(sym)
            why = WHYS[0]
            t = None
            if isinstance(doc, dict):
                try:
                    t = card(doc, row, tf=tf, scan_row=scan_row(sym) if callable(scan_row) else {}, sess=ctx["sess"],
                             halt_doc=(ctx["halts_by"] or {}).get(sym), listed_info=(ctx["listed"] or {}).get(sym),
                             pass_at=ctx["pass_at"], v=v, day=day)
                except Exception as exc:                            # noqa: BLE001 — one name never takes the page down
                    log.warning("gajjala past aplus: other card %s failed: %s", sym, type(exc).__name__)
                    t, why = None, WHYS[2]
            if t is not None and t["bars"]:
                if len(new_tiles) < seats:
                    t["src_text"], t["src_title"] = src_text, src_title          # a NEW tile — not part of `out`
                    t["gajjala"]["past_aplus"]["sources"] = [x["key"] for x, _r in held]
                    t["gajjala"]["past_aplus"]["others"] = _others_of(held)
                    new_tiles.append(t)
                    sec[s["key"]]["n_cards"] += 1
                    continue
                why = WHYS[1]
                sec[s["key"]]["n_over"] += 1
            try:
                text = OTHER_QUIET_TEXT.format(state=state_label(row))
                if isinstance(row.get("act"), dict):
                    text += OTHER_QUIET_ACT.format(act=act_text(row, day))
                if why == WHYS[1]:
                    text += OTHER_QUIET_OVER.format(lim=lim)
            except Exception as exc:                                # noqa: BLE001 — listed, never dropped
                log.warning("gajjala past aplus: other words %s failed: %s", sym, type(exc).__name__)
                text = OTHER_STATE_PLAIN.format(tag=s["tag"])
            new_quiet.append({"symbol": sym, "href": GT.chart_href(sym, tf, v), "text": text, "ptag_text": None,
                              "why": why, "section": s["key"], "src_text": src_text, "src_title": src_title,
                              "other_text": None})
            sec[s["key"]]["n_rows"] += 1

    # ── the 🚩 tiles and rows: additions only ──
    tile_plan = []
    for t in tiles:
        sym = t.get("symbol")
        held = both.get(sym, [])
        st_text, st_title = _src_words(by.get(sym) or [], held)
        add = []
        for s, rings in held:
            for i, r in enumerate(rings, start=1):
                try:
                    add.append(other_ring_row(s, r, i))
                except Exception as exc:                            # noqa: BLE001 — that one row is left out
                    log.warning("gajjala past aplus: other ring row %s failed: %s", sym, type(exc).__name__)
        tile_plan.append({"src_text": st_text, "src_title": st_title, "criteria": add,
                          "sources": [SRC_GG] + [s["key"] for s, _r in held], "others": _others_of(held)})
    quiet_plan = []
    for q in quiet:
        sym = q.get("symbol")
        held = both.get(sym, [])
        st_text, st_title = _src_words(by.get(sym) or [], held)
        other_text = None
        if held:
            try:
                other_text = SRC_TITLE_JOIN.join(other_state(s, r) for s, r in held)
            except Exception as exc:                                # noqa: BLE001
                log.warning("gajjala past aplus: other pill %s failed: %s", sym, type(exc).__name__)
                other_text = None
        quiet_plan.append({"section": SRC_GG, "src_text": st_text, "src_title": st_title, "other_text": other_text})

    # ── counts, per section [C3] ──
    n_gg = len(by)
    page_cards = len(tiles) + len(new_tiles)
    page_rows = len(quiet) + len(new_quiet)
    page_over = ctx["n_over"] + sum(c["n_over"] for c in sec.values())
    n_page = n_gg + len(extra)
    entries, opened = [], False
    for s in srcs:
        c = sec[s["key"]]
        k = c["n_rows"]
        is_ok = s["state"] == SRC_STATE_OK
        more = OTHER_MORE if c["n_cards"] else ""
        if not k:
            summary = None
        elif c["n_over"]:
            summary = OTHER_SUMMARY_OVER.format(tag=s["tag"], k=k, more=more, name=s["name"], names=names_word(k),
                                                a=k - c["n_over"], b=c["n_over"], lim=lim)
        else:
            summary = OTHER_SUMMARY.format(tag=s["tag"], k=k, more=more, name=s["name"], names=names_word(k))
        is_open = False
        if k and not opened:
            opened = True
            is_open = page_cards == 0 and not quiet
        d = s.get("dropped") if isinstance(s.get("dropped"), int) else 0
        entries.append({"key": s["key"], "tag": s["tag"], "name": s["name"], "state": s["state"],
                        "n": len(s["names"]), "n_only": c["n_cards"] + k,
                        "n_both": sum(1 for x in s["names"] if x in by), "n_cards": c["n_cards"], "n_rows": k,
                        "n_over": c["n_over"], "summary": summary, "open": is_open,
                        "fault_text": (s["fault_text"] or OTHERS_DOWN_TEXT) if not is_ok else None,
                        "empty_text": (s["empty_text"] or None) if is_ok and not s["names"] else None,
                        "partial_text": OTHER_PARTIAL.format(k=d, tag=s["tag"], name=s["name"],
                                                             rows="row" if d == 1 else "rows",
                                                             are="is" if d == 1 else "are")
                        if is_ok and d > 0 else None})

    # ── the block words ──
    keep = WC.RUNNERS_KEEP_SESSIONS
    dw = _day(day)
    parts = [SRC_PART.format(tag=SRC_GG_TAG, n=n_gg, name=SRC_GG_NAME)]
    for s in srcs:
        parts.append((SRC_PART.format(tag=s["tag"], n=len(s["names"]), name=s["name"])
                      if s["state"] == SRC_STATE_OK else SRC_PART_FAULT.format(tag=s["tag"], name=s["name"])).strip())
    counts = parts + ([SRC_BOTH.format(n=len(both))] if ok else [])
    tails = "".join(ORDER_SRC_TAIL.format(tag=s["tag"], name=s["name"], day=dw) for s in ok)
    systems = RULE_SRC_SYSTEMS_JOIN.join(
        [SRC_SYSTEM.format(tag=SRC_GG_TAG, name=SRC_GG_NAME)]
        + [SRC_SYSTEM.format(tag=s["tag"], name=s["name"]).strip() for s in srcs])
    rule = RULE_SRC_LEAD.format(systems=systems) + (out.get("rule_text") or "")
    for s in ok:
        rule += (" " + s["rule_text"] if s["rule_text"] else "") + ORDER_SRC_TAIL.format(tag=s["tag"], name=s["name"],
                                                                                          day=dw)
    if ok:
        rule += " " + SRC_NOTE_BOTH
    note = [SRC_NOTE_GG] + [s["tag_title"] for s in ok if s["tag_title"]] + ([SRC_NOTE_BOTH] if ok else [])
    if n_page == 0:
        empty = EMPTY_TEXT.format(keep=keep) + "".join(
            " " + w for w in ((e["fault_text"] or e["empty_text"]) for e in entries) if w)
    elif page_cards == 0:
        empty = NO_CARDS_TEXT.format(n=n_page, names=names_word(n_page))
    else:
        empty = None
    qs = out.get("quiet_summary")
    blockw = {"title": TITLE_SRC.format(n=n_page, names=names_word(n_page), parts=SRC_TITLE_JOIN.join(parts),
                                        keep=keep),
              "counts_text": COUNTS_TEXT_SRC.format(cards=page_cards, quiet=page_rows),
              "order_note": (out.get("order_note") or "") + tails, "rule_text": rule,
              "shown_text": SHOWN_TEXT_SRC.format(lim=lim, n=page_cards + page_over, b=page_over)
              if page_over > 0 else None,
              "empty_text": empty, "quiet_summary": GG_FOLD_TAG + qs if qs else None,
              "n": n_page, "n_cards": page_cards, "n_over": page_over, "n_gg": n_gg, "others": entries,
              "src_counts_text": SRC_TITLE_JOIN.join(counts), "src_note": " ".join(note)}
    return {"tiles": tile_plan, "quiet": quiet_plan, "new_tiles": new_tiles, "new_quiet": new_quiet, "block": blockw}


def _apply_others(out, plan) -> dict:
    """Assignments only — nothing is formatted here."""
    tiles, quiet = out["_tiles"], out["quiet"]
    for t, p in zip(tiles, plan["tiles"]):
        for k in SRC_TILE_KEYS:
            t[k] = p[k]
        g = t["gajjala"]
        g["criteria"] = g["criteria"] + p["criteria"]
        g["past_aplus"][SRC_PA_KEYS[0]] = p["sources"]
        g["past_aplus"][SRC_PA_KEYS[1]] = p["others"]
    for q, p in zip(quiet, plan["quiet"]):
        for k in SRC_QUIET_KEYS:
            q[k] = p[k]
    out["_tiles"] = tiles + plan["new_tiles"]
    out["quiet"] = quiet + plan["new_quiet"]
    out.update(plan["block"])
    return out


def _with_others(out, ctx, others) -> dict:
    """F1 the seam ([] → `out`, the same object) → F2 ONE fence around the plan (a raise → the plan of OTHERS_DOWN:
    zero other rows, the 🚩 chips only) → F3 (that raises too → `out` + the OTHERS_DOWN entry, constants only)."""
    srcs = other_reads(ctx["win"], others)
    if not srcs:
        return out
    try:
        plan = _plan_others(out, ctx, srcs)
    except Exception as exc:                                        # noqa: BLE001 — F2
        log.warning("gajjala past aplus: other systems plan failed: %s", type(exc).__name__)
        try:
            plan = _plan_others(out, ctx, [OTHERS_DOWN])
        except Exception as exc2:                                   # noqa: BLE001 — F3
            log.warning("gajjala past aplus: other systems fallback failed: %s", type(exc2).__name__)
            return dict(out, others=[others_down_entry()])
    return _apply_others(out, plan)


__all__ = ["SUB", "STATE", "WHYS", "BLOCK_KEYS", "QUIET_KEYS", "TITLE", "WINDOW_TEXT", "DAY_TEXT", "COUNTS_TEXT",
           "ORDER_NOTE", "RULE_LABEL", "RULE_TEXT", "STATE_MEASURED", "STATE_UNMEASURED", "STATE_SPLIT", "STATE_MORE",
           "RING_TEXT", "RING_UNMEASURED", "ACT_LABEL", "ACT_TEXT", "ACT_NONE", "PTAG_KEY", "PTAG_LABEL",
           "PT_RING_ON", "PT_RING_NONE", "PT_RING_UNFILED", "PTAG_FAULT_TEXT", "QUIET_SUMMARY", "QUIET_SUMMARY_ONLY",
           "QUIET_SUMMARY_OVER", "QUIET_TEXT", "QUIET_TEXT_OVER", "SHOWN_TEXT", "EMPTY_TEXT", "NO_CARDS_TEXT",
           "FAULT_TEXT", "NOTES_FAULT_TEXT", "window", "previous_day", "members", "notes", "ring_read", "activity",
           "order_key", "names_word", "state_label", "ring_text", "act_text", "card", "ptag_words", "block",
           "SRC_GG", "SRC_BLOCK_KEYS", "SRC_QUIET_KEYS", "SRC_TILE_KEYS", "OTHER_KEYS", "OTHERS_DOWN",
           "OTHERS_DOWN_TEXT", "sessions_word", "other_reads", "other_only", "other_state", "other_ring_text"]
