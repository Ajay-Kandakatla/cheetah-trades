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
    newest = _d((row.get("rings") or [{}])[0].get("date"))
    return (2, -(newest.toordinal() if newest else 0), 0, 0.0, sym)


# ── the words of one name ───────────────────────────────────────────────────────────────────────────────────────
def state_label(row: dict) -> str:
    """The card pill: the NEWEST ring of the name (+ " · N A+" when it rang more than once). No 🅿️ word."""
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
          pass_at, v, owner=False, stores=None, ptags: Optional[Callable] = None) -> dict:
    """The 🅰️ sub's served block (+ `_tiles`, popped by tab.build; len(_tiles) <= GC.TILE_LIMIT_MAX). RAISES on the
    ring read or the activity read (the tab's fence → FAULT_TEXT). 🅿️ only when `owner is True`, after the order and
    the split are final; anyone else: the seam is never called."""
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
    return out


__all__ = ["SUB", "STATE", "WHYS", "BLOCK_KEYS", "QUIET_KEYS", "TITLE", "WINDOW_TEXT", "DAY_TEXT", "COUNTS_TEXT",
           "ORDER_NOTE", "RULE_LABEL", "RULE_TEXT", "STATE_MEASURED", "STATE_UNMEASURED", "STATE_SPLIT", "STATE_MORE",
           "RING_TEXT", "RING_UNMEASURED", "ACT_LABEL", "ACT_TEXT", "ACT_NONE", "PTAG_KEY", "PTAG_LABEL",
           "PT_RING_ON", "PT_RING_NONE", "PT_RING_UNFILED", "PTAG_FAULT_TEXT", "QUIET_SUMMARY", "QUIET_SUMMARY_ONLY",
           "QUIET_SUMMARY_OVER", "QUIET_TEXT", "QUIET_TEXT_OVER", "SHOWN_TEXT", "EMPTY_TEXT", "NO_CARDS_TEXT",
           "FAULT_TEXT", "NOTES_FAULT_TEXT", "window", "previous_day", "members", "notes", "ring_read", "activity",
           "order_key", "names_word", "state_label", "ring_text", "act_text", "card", "ptag_words", "block"]
