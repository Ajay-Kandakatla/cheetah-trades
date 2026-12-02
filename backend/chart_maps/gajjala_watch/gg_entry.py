"""🎯 GG's own entry on every 👀 Watch card — lines + one served word (2026-12-02, spec ggentry rev 2 §3.1–§3.4).

Ajay 2026-12-02 ~11:50 ET, verbatim (a 👀 Watch card for STEM): "Like stem for example looks really good  to enter but
pull back is what GG rules say.. Show me GG based entry atleast / So I stay away".

Pure: turns each Watch name's STORED 🚩 read (`gajjala_reads`, the 🚩 pass's own doc) into
  (a) chart lines — GG's stored trigger and stop, taken from `tab._tile_lines` (price float + broker-grid text
      unchanged; only the label and the tone are replaced) — appended by the payload to every frame that has bars, and
  (b) one row block `gg_entry` — the face word, the fold rows and the note.

The face word LEADS with the 🚩 card's own state pill (`tab.state_label`, or the row's served tags label when it
describes the same state — the D10 ring answer), so a read whose rule failed says so before any number. A line looks
like an entry (`gg_enter`, "GG entry") only when `tab.is_entry_plan` holds on a fresh read with the price not under
the stored stop; every other trigger is a level (`gg_level`, "GG trigger").

Reads: ONE projected `_id $in` find on the reads collection through this module's own `_store()` = `store.default()`
(never the tags module's store function — a second caller of it doubles four pinned find counts). Never a bar fetch,
never a detector run, never a provider. Every `chart_maps.*` import is LAZY (the tags.py pattern).

No threshold: the distance from his trigger is printed as a number (GG E1: "No hard rule"). Display only — no alert,
order, gate or sort reads any of this. UNMEASURED.
"""
from __future__ import annotations

import importlib
import logging
from datetime import timedelta
from typing import Optional

log = logging.getLogger("chart_maps.gajjala_watch.gg_entry")

ON = True                         # kill switch — False → payload serves the board exactly as before
ROW_KEY = "gg_entry"              # the row key (ABSENT when there is no block)
LINE_SRC = "gg"                   # every line this module serves carries src == "gg" (a later source adds its own)
TONE_ENTRY = "gg_enter"           # == a frontend CmLineTone member — dashed green: the trigger IS the entry
TONE_LEVEL = "gg_level"           # == a frontend CmLineTone member — dashed grey: a level to watch, not an entry
TONE_STOP = "stop"                # the existing tone — red, dashed by PatternChart.lineDash
MAX_PAIRS = 2                     # MINE — HIS CALL #1: at most this many trigger/stop pairs per card
SKIP_STATES = ("stopped",)        # HIS CALL #9; with tab.TILE_STATES this leaves aplus / triggered / forming / partial
PULLBACK_SETUPS = ("kiss_fly",)   # GG's pull-back setup (the ask) — a test pins membership in GC.SETUPS
OWN_STATES = ("read_only", "under_stop", "entry", "broke")      # + the read's own state (aplus / triggered / partial / forming)
TONES = ("entry", "warn", "plain", "stale")
READ_FIELDS = {"symbol": 1, "at": 1, "setups": 1}   # the tags find's own shape + the pass stamp; never the tile
SEP = " · "                       # the engine's own separator (tab.state_label / plan_text join on it)
ROW_KEYS = ("state", "tone", "side", "text", "title", "rows", "note", "as_of", "stale",
            "last", "last_text", "pct_text", "items")

# The only place a word is typed. No digit in any value; none states the body-close rule; the state words are
# tab.state_label's, never here.
WORDS = {
    "noun_trigger":  "GG's trigger",
    "noun_entry":    "GG's entry",                                 # only for an entry look
    "noun_pullback": "GG's pull-back entry",                       # only for a pull-back entry look
    "now_over":       "now {last}, {pct} over {noun} {trigger}",   # pct signed
    "now_under":      "now {last}, {pct} under {noun} {trigger}",  # pct unsigned
    "now_at":         "now {last}, at {noun} {trigger}",
    "now_under_stop": "now {last} · under GG's stop {stop}",
    "wait":           "wait for his pull back",                    # HIS CALL #2
    "pullback_ref":   "his pull-back entry {glyph} {trigger}",
    "stale":          "GG's last read {as_of} · {plan}",           # plan = tab.plan_text(read)
    "stale_noclock":  "GG's last read · {plan}",
    "label_entry":    "{glyph} GG entry {px}",                     # HIS CALL #4
    "label_pullback": "{glyph} GG pull-back {px}",
    "label_trigger":  "{glyph} GG trigger {px}",
    "label_stop":     "{glyph} stop {px}",
    "row":            "{label} — {state} · {plan}",                # state = the pill body (state_words)
    "row_capped":     "{label} — {state} · {plan} · not on the chart",
    "as_of":          "🚩 read as of {as_of} ET",
    "stale_lead":     "⚠️ ",
    "note_head":  ("GG's own trigger and stop from the 🚩 board's stored read — the same numbers as its 🚩 card, "
                   "re-read every {mins}. A green line (“GG entry”, “GG pull-back”): the trigger is the entry by "
                   "the 🚩 card's own rule (A+, or forming and ready, with a stop under it), on a fresh read with "
                   "the price not under that stop. A grey “GG trigger” line: a level to watch, not an entry."),
    "note_chase": "How far past a trigger is too far — GG: {quote}",
    "note_tail":  "Display only — no alert, order or sort reads it.",
}


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _store():
    """The 🚩 store handle = store.default() DIRECTLY (tests replace THIS function)."""
    from chart_maps.gajjala import store as ST
    return ST.default()


def _num(x) -> Optional[float]:
    """The ledger's finite-number guard (a bool is None) AND > 0; else None."""
    from chart_maps.gajjala import ledger as LG
    v = LG._num(x)
    return v if v is not None and v > 0 else None


def glyph(setup: str) -> str:
    """The GC.SUBS emoji of the setup ("" when unknown)."""
    from chart_maps.gajjala import constants as GC
    return next((e for k, e, _ in GC.SUBS if k == setup), "")


def seated(doc) -> Optional[str]:
    """🎾 (sections.RS_SETUP) when carded, else the first carded setup; None when nothing is carded."""
    from chart_maps.gajjala_watch import sections as SN
    from chart_maps.gajjala_watch import tags as TG
    carded = TG.carded_setups(doc)
    if not carded:
        return None
    return SN.RS_SETUP if SN.RS_SETUP in carded else carded[0]


def eligible(read) -> bool:
    return (isinstance(read, dict) and read.get("state") not in SKIP_STATES
            and _num(read.get("trigger")) is not None)


def picks(doc) -> list:
    """[(setup, read)] of every eligible carded setup: the seated one, then the live others (D.LIVE_STATES) in
    GC.SETUPS order, then the rest in GC.SETUPS order."""
    from chart_maps.gajjala.detectors import LIVE_STATES
    from chart_maps.gajjala_watch import tags as TG
    carded = TG.carded_setups(doc)
    if not carded:
        return []
    setups = doc["setups"]
    keep = [s for s in carded if eligible(setups.get(s))]
    first = seated(doc)
    head = [s for s in keep if s == first]
    live = [s for s in keep if s != first and setups[s].get("state") in LIVE_STATES]
    rest = [s for s in keep if s != first and s not in live]
    return [(s, setups[s]) for s in head + live + rest]


def distance(last, trigger) -> Optional[float]:
    """The distance formula of record (alerts.chase_text): (last / trigger - 1) * 100; None unless both are numbers > 0."""
    lv, tv = _num(last), _num(trigger)
    if lv is None or tv is None:
        return None
    return (lv / tv - 1) * 100


def fresh(doc, now, in_window: bool) -> bool:
    """Outside the pass window every stored read is the last one (True). In the window: the doc's pass stamp `at`
    within C.RUNNERS_STALE_SEC of now (runners.today_of's own rule); a missing / unreadable stamp → False."""
    if not in_window:
        return True
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import runners as RN
    at = RN._utc(doc.get("at")) if isinstance(doc, dict) else None
    if at is None:
        return False
    return not at < RN._now_utc(now) - timedelta(seconds=C.RUNNERS_STALE_SEC)


def under_stop(read: dict, last) -> bool:
    """STRICT — detectors.stopped_after's own compare ("traded under the stop")."""
    s, lv = _num((read or {}).get("stop")), _num(last)
    return s is not None and lv is not None and lv < s


def entry_look(read: dict, last, is_fresh: bool, tile_stale: bool = False) -> bool:
    """GT.is_entry_plan on a fresh read, with a live tile (its last close is not stale) not under the stored stop —
    a stale tile's face is `read_only` (§3.3 row 2), so its line never looks like an entry either (refix 2026-12-02)."""
    from chart_maps.gajjala import tab as GT
    return bool(is_fresh) and not tile_stale and GT.is_entry_plan(read) and not under_stop(read, last)


def is_pullback(setup: str, read: dict, entry: bool) -> bool:
    from chart_maps.gajjala import entry_zone as EZ
    return bool(entry) and setup in PULLBACK_SETUPS and (read or {}).get("state") in EZ.PRE_BREAK_STATES


def state_words(read: dict, tag=None) -> str:
    """The 🚩 pill of this read minus the trailing SEP + UNMEASURED: the served tags label when it describes the same
    state (it carries the D10 ring answer), else tab.state_label(read)."""
    from chart_maps.gajjala import tab as GT
    lab = None
    if (isinstance(tag, dict) and tag.get("state") == read.get("state")
            and isinstance(tag.get("state_label"), str) and tag["state_label"]):
        lab = tag["state_label"]
    if lab is None:
        lab = GT.state_label(read)
    tail = SEP + GT.UNMEASURED
    return lab[:-len(tail)] if lab.endswith(tail) else lab


def split_words(body: str) -> tuple:
    """(head, detail) — the text before the FIRST SEP and the rest ("" when none)."""
    head, _, detail = body.partition(SEP)
    return head, detail


def lines_of(setup: str, read: dict, *, entry: bool, pullback: bool, ctx: bool) -> list:
    """The read's GT._tile_lines with GG-named labels and the GG tones; a line only for a stored number > 0."""
    from chart_maps.gajjala import tab as GT
    g = glyph(setup)
    out = []
    for ln in GT._tile_lines(read):
        if ln.get("tone") == "stop":
            if _num(read.get("stop")) is None:
                continue
            kind, tone, label = "stop", TONE_STOP, WORDS["label_stop"]
        else:
            if _num(read.get("trigger")) is None:
                continue
            kind = "trigger"
            tone = TONE_ENTRY if entry else TONE_LEVEL
            label = (WORDS["label_pullback"] if pullback else WORDS["label_entry"] if entry
                     else WORDS["label_trigger"])
        d = {"price": ln["price"], "label": label.format(glyph=g, px=ln["text"]).lstrip(), "tone": tone,
             "text": ln["text"], "src": LINE_SRC, "setup": setup, "kind": kind}
        if ctx:
            d["ctx"] = True
        out.append(d)
    return out


def rules_line(stamped: bool) -> str:
    """The fold note — built, never retyped."""
    from chart_maps.gajjala import break_rule as BR
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import tab as GT
    parts = [WORDS["note_head"].format(mins=GT._mins(GT._cad()))]
    if stamped:
        parts.append(BR.rules_line())
    parts.append(WORDS["note_chase"].format(quote=GC.MY_A5_TEXT.split("GG: ", 1)[1]))
    parts.append(WORDS["note_tail"])
    parts.append(GT.UNMEASURED)
    return " ".join(parts)


def _tag_items(tags) -> dict:
    items = tags.get("setups") if isinstance(tags, dict) else None
    out: dict = {}
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and isinstance(it.get("setup"), str) and it["setup"] not in out:
            out[it["setup"]] = it
    return out


def _as_of(read: dict, doc: dict) -> Optional[str]:
    from chart_maps.gajjala import alerts as AL
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala_watch import runners as RN
    t = AL.bar_close_et(read.get("as_of_bar_t"))
    if t is not None:
        return t.strftime("%H:%M")
    at = RN._utc(doc.get("at"))
    return at.astimezone(GT.ET).strftime("%H:%M") if at is not None else None


def _line_text(lines: list, kind: str) -> Optional[str]:
    return next((ln["text"] for ln in lines if ln.get("kind") == kind), None)


# ── the block ─────────────────────────────────────────────────────────────────────────────────────────────────────
def block(doc, tile, *, now, in_window: bool, tile_stale: bool = False, tags=None) -> Optional[dict]:
    """The row block of one Watch name (with `lines` for the payload); None when there is nothing to show. No session
    rule (the wire owns it). Never mutates doc / tile / tags."""
    if not isinstance(doc, dict) or not isinstance(tile, dict):
        return None
    pk = picks(doc)
    if not pk:
        return None
    from chart_maps.gajjala import break_rule as BR
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala_watch import constants as C
    # The levels module by its constant, through sys.modules — the payload's / loop's own pattern. A plain
    # `from … import levels` picked the REAL module or a sys.modules stub depending on what was imported first; this
    # way the choice is deterministic: a test that stubs C.LEVELS_MODULE without `_last_close` gets NO block for any
    # name (the section fails soft, ONE warning) in every run order — a golden must use the real levels module.
    LV = importlib.import_module(C.LEVELS_MODULE)

    by_tag = _tag_items(tags)
    last = _num(LV._last_close(tile))
    is_fresh = fresh(doc, now, in_window)

    items, lines, rows, drawn_lines = [], [], [], []
    for i, (setup, read) in enumerate(pk):
        drawn = i < MAX_PAIRS
        entry = entry_look(read, last, is_fresh, tile_stale)
        pullback = is_pullback(setup, read, entry)
        words = state_words(read, by_tag.get(setup))
        plan = GT.plan_text(read)
        own = lines_of(setup, read, entry=entry, pullback=pullback, ctx=i > 0)
        if drawn:
            lines.extend(own)
        drawn_lines.append(own if drawn else [])
        trig, stop = _num(read.get("trigger")), _num(read.get("stop"))
        label = GT._setup_label(setup)
        items.append({"setup": setup, "label": label, "glyph": glyph(setup), "state": read.get("state"),
                      "state_text": words, "broke": read.get("broke") is True, "entry": entry,
                      "pullback": pullback, "drawn": drawn, "trigger": trig,
                      "trigger_text": _line_text(own, "trigger") or GT._px(trig),
                      "stop": stop, "stop_text": GT._px(stop) if stop is not None else None, "plan": plan})
        rows.append(WORDS["row" if drawn else "row_capped"].format(label=label, state=words, plan=plan))

    setup, read = pk[0]
    first = items[0]
    g = first["glyph"]
    T, S = first["trigger_text"], first["stop_text"]
    H, D = split_words(first["state_text"])
    tail_d = (SEP + D) if D else ""
    plan = first["plan"]
    as_of = _as_of(read, doc)
    d = distance(last, first["trigger"])
    side = pct_text = None
    if not is_fresh:
        state, tone = "read_only", "stale"
        text = (WORDS["stale_lead"] + g + " "
                + (WORDS["stale"].format(as_of=as_of, plan=plan) if as_of else WORDS["stale_noclock"].format(plan=plan)))
    elif last is None or d is None or tile_stale:
        state, tone = "read_only", "plain"
        text = f"{g} {H}" + SEP + plan + tail_d
    else:
        r = round(d, 1)
        side = "over" if r > 0 else "under" if r < 0 else "at"
        L = GT._px(last)
        if under_stop(read, last):
            state, tone = "under_stop", "warn"
            text = f"{g} " + WORDS["now_under_stop"].format(last=L, stop=S) + SEP + H + tail_d
        else:
            noun = WORDS["noun_pullback" if first["pullback"] else "noun_entry" if first["entry"] else "noun_trigger"]
            if side == "over":
                pct_text = GT._pct(d)
                now_w = WORDS["now_over"].format(last=L, pct=pct_text, noun=noun, trigger=T)
            elif side == "under":
                pct_text = GT._pct(abs(d), signed=False)
                now_w = WORDS["now_under"].format(last=L, pct=pct_text, noun=noun, trigger=T)
            else:
                now_w = WORDS["now_at"].format(last=L, noun=noun, trigger=T)
            text = f"{g} {H}" + SEP + now_w + tail_d
            if first["entry"]:
                state, tone = "entry", "entry"
            elif read.get("state") == "partial" and read.get("broke") is True:
                state, tone = "broke", ("warn" if side == "over" else "plain")
                if side == "over":
                    ref = next((it for it in items[1:] if it["drawn"] and it["pullback"]), None)
                    text += SEP + (WORDS["pullback_ref"].format(glyph=ref["glyph"], trigger=ref["trigger_text"])
                                   if ref else WORDS["wait"])
            else:
                state, tone = read.get("state"), "plain"
                if read.get("state") == "forming" and side == "over" and BR.stamped(read):
                    text += SEP + BR.word("hint_no_break")

    stamped = any(BR.stamped(r) for (_, r), it in zip(pk, items) if it["drawn"])
    if as_of:
        rows.append(WORDS["as_of"].format(as_of=as_of))
    return {"state": state, "tone": tone, "side": side, "text": text, "title": text, "rows": rows,
            "note": rules_line(stamped), "as_of": as_of, "stale": not is_fresh,
            "last": last, "last_text": GT._px(last) if last is not None else None, "pct_text": pct_text,
            "items": items, "lines": lines}


def blocks(names, tiles: dict, siso: str, now, in_window: bool, stale_syms=frozenset(), tags_by=None, *,
           st=None) -> dict:
    """STRICT core: {SYM: block} — ONE projected find; RAISES on a read fault. One name's fault drops that name only
    (ONE warning for the whole call)."""
    if not names:
        return {}
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala_watch import tags as TG
    docs = TG._find_reads(st if st is not None else _store(), [ST.key(siso, s) for s in names], fields=READ_FIELDS)
    tiles = tiles if isinstance(tiles, dict) else {}
    tags_by = tags_by if isinstance(tags_by, dict) else {}
    stale_syms = stale_syms or frozenset()
    out: dict = {}
    fault = None
    for s in names:
        try:
            tg = tags_by.get(s)
            blk = block(docs.get(str(s).upper()), tiles.get(s), now=now, in_window=bool(in_window),
                        tile_stale=s in stale_syms, tags=tg if isinstance(tg, dict) else None)
        except Exception as exc:                                        # noqa: BLE001
            fault = fault or exc
            continue
        if blk is not None:
            out[s] = blk
    if fault is not None:
        log.warning("gajjala_watch: GG entry unavailable: %s", type(fault).__name__)
    return out


def section(names, tiles: dict, siso: str, now, in_window, stale_syms=frozenset(), tags_by=None) -> dict:
    """Fail-soft `blocks`: any fault → {} + ONE log line (the board still answers)."""
    try:
        return blocks(names, tiles, siso, now, bool(in_window), stale_syms, tags_by)
    except Exception as exc:                                            # noqa: BLE001
        log.warning("gajjala_watch: GG entry unavailable: %s", type(exc).__name__)
        return {}
