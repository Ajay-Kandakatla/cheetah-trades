"""🩳 Short interest on the 🪫 Oversold tab — one cell per listed row and one "Oversold + SI at or above the cut" view.

Ajay 2026-12-09: "Now sort by most over sold with high short interest." · asked "want this on the 🪫 Oversold tab, as an
SI column plus an 'oversold + high SI' sort?" — "yes".

PURE apart from the ONE reader: `chart_maps.gajjala.high_si.si_blocks` (the house chunked `short_interest.read.si_map`
loop — one `$in` find per chunk, never a fetch, never a write). The cell is the house 🩳 block's own chip text and
hover, VERBATIM; this module only classifies the block (state, % of FLOAT against the cut, the float flags) and adds a
note when the chip does not already name a non-clean state. The view keeps the names tagged oversold whose % of float
is at or above `short_interest.client.SI_HIGH_PCT` — read ONCE per build in `attach`, stored, and printed from the
store. It compares served numbers and divides nothing.

A failed read is never "no record": zero blocks back for a non-empty ask is unread, and a chunk that comes back empty
is proved with a canary re-ask (a name this build already read) before it may count as "no record".

Display only — nothing here gates, pushes, sizes or enters a lane. Outside Gajjala's playbook. UNMEASURED.
"""
import logging
import math
import numbers
from typing import Optional

from short_interest import client as SIC
from short_interest import read as SR

log = logging.getLogger("chart_maps.oversold_si")

VIEW_KEY = "oversold_high_si"
COL_LABEL = "Short interest"                      # the 📋 All strategies head label
ROW_OK = "ok"                                     # == oversold_tab.STATES[0] (pinned by a test; no import)
STATES = ("ok", "stale", "no_float", "no_pct")    # a name with nothing on file has si = None
BUCKETS = ("kept", "under", "not_oversold", "no_record", "stale", "no_float", "no_pct")
ROW_KEYS = ("state", "pct", "headline_basis", "high", "unconfirmed", "contested", "checked", "mark", "tier",
            "float_check", "settlement_date", "chip", "note", "title")
MARK_FLOAT = "⚠"                             # ⚠ — served; the FE types no glyph
WORD_STALE = "stale"                              # read.chip_text's own word
WORD_NO_FLOAT = "no usable float"                 # read.TIER_NO_FLOAT_TEXT's own phrase
WORD_NO_PCT = "no % on file"
WORD_NO_CONFIRM = "float check not possible"      # float_check is neither confirmed nor unconfirmed
WORD_NOT_CHECKED = "share count not checked"      # the block has no `basis` (read.py BASIS_KEYS note)
DOC_PATH = "docs/chart_maps/short_interest_2026_10_03.md"
SEP = " · "

# (bucket, count-line word) for the "left out" tail after "under", in print order
_LEFT_OUT = (("not_oversold", "not tagged oversold"), ("no_record", "no record"), ("stale", WORD_STALE),
             ("no_float", WORD_NO_FLOAT), ("no_pct", WORD_NO_PCT))

RESEARCH_LINE = ("Published studies find heavily shorted stocks do a little worse on average across many names — an "
                 "effect that shrank after it was published — and say nothing about what one stock will do "
                 f"({DOC_PATH}). On this app's universe it is UNMEASURED.")
FLOAT_LINE = ("A % of float is only as good as the float on file. Kept and marked {mark}: a float the house check "
              "could not confirm, and a float a second dated source disagrees with. “{nc}” on a kept row: the house "
              "share-count check (newer share counts, splits, dilution filings) has not run for that name — this tab "
              "reads what is on file and never starts that check.")
DISPLAY_LINE = ("\U0001F534 Outside Gajjala's playbook — it has no RSI rule and no short-interest rule. Display only — "
                "this view gates nothing, pushes nothing, sizes nothing and enters no lane. An oversold RSI paired "
                "with high short interest was never measured here. Not advice.")


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _fin(x) -> Optional[float]:
    """A finite float, else None. bool is not a number here."""
    if x is None or isinstance(x, bool) or not isinstance(x, numbers.Real):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _s(x) -> Optional[str]:
    return x if isinstance(x, str) else None


def cut() -> float:
    """THE cut — `SIC.SI_HIGH_PCT` read at CALL time. Called ONCE per build, in `attach`."""
    return float(SIC.SI_HIGH_PCT)


def view_label(cut_pct) -> str:
    return f"{SR.GLYPH} Oversold + SI ≥ {cut_pct:g}% float"


def fault_text(label) -> str:
    return (f"{SR.GLYPH} No short-interest record came back for any listed name on this build — read as a failed "
            f"read, not as “no record”: the column is blank and the “{label}” view is off.")


# ---------------------------------------------------------------------------
# the ONE classifier
# ---------------------------------------------------------------------------
def cell(blk, cut_pct) -> Optional[dict]:
    """The served cell for one house block, or None (a blank cell — never a 0). PURE."""
    if not isinstance(blk, dict) or blk.get("status") not in ("ok", "stale"):
        return None
    chip = blk.get("chip")
    if not isinstance(chip, str) or not chip:
        return None
    hb = blk.get("headline_basis")
    pf = _fin(blk.get("pct_of_float"))
    if blk.get("status") == "stale" or blk.get("stale") is True:
        state = "stale"
    elif hb == "float" and pf is not None:
        state = "ok"
    elif hb == "shares_out":
        state = "no_float"
    else:
        state = "no_pct"
    pct = pf if state == "ok" else None
    high = pct is not None and pct >= cut_pct
    fc = blk.get("float_check")
    unconfirmed = bool(high and fc != SR.FLOAT_CONFIRMED)
    contested = bool(high and SR.SCK.flagged(blk))
    checked = isinstance(blk.get("basis"), dict)
    need = []
    if state == "stale":
        need.append(WORD_STALE)
    elif state == "no_float":
        need.append(WORD_NO_FLOAT)
    elif state == "no_pct":
        need.append(WORD_NO_PCT)
    if high:
        if fc == SR.FLOAT_UNCONFIRMED:
            need.append(SR.FLOAT_UNCONFIRMED_WORD)
        elif fc != SR.FLOAT_CONFIRMED:
            need.append(WORD_NO_CONFIRM)
        if contested:
            need.append(SR.SCK.SHORT_SOURCES)
        if not checked:
            need.append(WORD_NOT_CHECKED)
    missing = [w for w in need if w not in chip]
    return {"state": state, "pct": pct, "headline_basis": _s(hb), "high": high, "unconfirmed": unconfirmed,
            "contested": contested, "checked": checked, "mark": MARK_FLOAT if (unconfirmed or contested) else None,
            "tier": _s(blk.get("tier")), "float_check": _s(fc), "settlement_date": _s(blk.get("settlement_date")),
            "chip": chip, "note": SEP.join(missing) if missing else None, "title": _s(blk.get("title"))}


def oversold(row) -> bool:
    """The row gate: bars read AND a tag. A pinned row with no tag, or one whose bars were not read, is not."""
    return isinstance(row, dict) and row.get("state") == ROW_OK and bool(row.get("tags"))


def bucket(row) -> str:
    """One of BUCKETS, first match wins. PURE."""
    if not oversold(row):
        return "not_oversold"
    si = row.get("si")
    if not isinstance(si, dict):
        return "no_record"
    st = si.get("state")
    if st in ("stale", "no_float", "no_pct"):
        return st
    if st == "ok":
        return "kept" if si.get("high") is True else "under"
    return "no_record"


def order_key(row) -> tuple:
    """RSI-14 ascending, a tie to the higher short %, then A→Z; no RSI-14 last. His lists are NOT lifted."""
    rsi = _fin(row.get("rsi14"))
    pct = _fin((row.get("si") or {}).get("pct")) or 0.0
    return (rsi is None, rsi if rsi is not None else 0.0, -pct, str(row.get("symbol") or ""))


# ---------------------------------------------------------------------------
# the read (the ONE reader; a failed read is None, never "no record")
# ---------------------------------------------------------------------------
def _default_reader(syms, today):
    from chart_maps.gajjala import high_si
    return high_si.si_blocks(syms, today=today)


def _ask(rd, syms, today) -> Optional[dict]:
    try:
        got = rd(syms, today)
    except Exception as exc:                                    # noqa: BLE001 — a raise is an unread read
        log.warning("oversold si: read failed: %s", type(exc).__name__)
        return None
    return got if isinstance(got, dict) else None


def read(symbols, *, today, reader=None) -> Optional[dict]:
    """{SYM: block} for the asked names that have a block, or None when the read is not PROVED. Never raises.
    A healthy read costs exactly one reader call; an empty chunk is re-asked beside a canary."""
    syms: list = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in syms:
            syms.append(s)
    if not syms:
        return {}
    rd = reader or _default_reader
    got = _ask(rd, syms, today)
    if got is None:
        return None
    out = {s: got[s] for s in syms if isinstance(got.get(s), dict)}
    if not out:
        return None
    canary = next(s for s in syms if s in out)
    step = int(SR.MAP_MAX_SYMBOLS)
    sub_n = max(step - 1, 1)
    for i in range(0, len(syms), step):
        win = syms[i:i + step]
        if any(s in out for s in win):
            continue
        for j in range(0, len(win), sub_n):
            sub = win[j:j + sub_n]
            again = _ask(rd, [canary] + sub, today)
            if again is None or not isinstance(again.get(canary), dict):
                return None
            out.update({s: again[s] for s in sub if isinstance(again.get(s), dict)})
    return out


# ---------------------------------------------------------------------------
# attach (once per build) and the per-view block
# ---------------------------------------------------------------------------
def attach(rows: list, blocks: Optional[dict], *, today) -> dict:
    """Set `row["si"]` on every listed row (never reorders, never drops) and return the build's si_meta. The cut is
    read HERE, once, and stored. si_meta holds a frozenset: it lives on the entry only, never in a payload."""
    c = cut()
    meta = {"state": "unread", "today": today.isoformat(), "cut_pct": c, "hits": frozenset(), "dues": {}}
    rows = rows if isinstance(rows, list) else []
    if not isinstance(blocks, dict):
        for r in rows:
            r["si"] = None
        return meta
    hits = set()
    dues: dict = {}
    for r in rows:
        key = str(r.get("symbol")).upper()
        blk = blocks.get(key)
        if key in blocks:
            hits.add(key)
        try:
            r["si"] = cell(blk, c)
        except Exception as exc:                                # noqa: BLE001 — one bad block never costs the build
            log.warning("oversold si: cell %s failed: %s", key, type(exc).__name__)
            r["si"] = None
        if isinstance(blk, dict) and isinstance(blk.get("settlement_date"), str):
            dues.setdefault(blk["settlement_date"], {"next": _s(blk.get("next_settlement_date")),
                                                     "due": _s(blk.get("next_due_on")),
                                                     "stale_reason": _s(blk.get("stale_reason"))})
    if rows and not hits:
        for r in rows:
            r["si"] = None
        return meta
    meta.update({"state": "ready", "hits": frozenset(hits), "dues": dues})
    return meta


def unread(meta) -> bool:
    """True only for a dict whose state is "unread" (an entry with no si_meta is not "unread")."""
    return isinstance(meta, dict) and meta.get("state") == "unread"


def _count_line(cn: dict, cut_pct: float, dates: list) -> str:
    out = f"{cn['kept']:,} of {cn['listed']:,} listed names at or above {cut_pct:g}% of float short"
    if cn["kept_unconfirmed"]:
        out += f"{SEP}{MARK_FLOAT} {cn['kept_unconfirmed']:,} float unconfirmed"
    if cn["kept_contested"]:
        out += f"{SEP}{MARK_FLOAT} {cn['kept_contested']:,} float sources disagree"
    if cn["kept_unchecked"]:
        out += f"{SEP}{cn['kept_unchecked']:,} {WORD_NOT_CHECKED}"
    out += f"{SEP}left out: {cn['under']:,} under {cut_pct:g}%"
    for k, word in _LEFT_OUT:
        if cn[k]:
            out += f"{SEP}{cn[k]:,} {word}"
    if dates:
        out += f"{SEP}FINRA settlement {', '.join(dates)}"
    return out


def view_block(rows: list, meta: Optional[dict]) -> dict:
    """The served `si_view` — every count, date and word from THIS view's rows and the build's frozen cut. PURE."""
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    c = _fin(meta.get("cut_pct")) if isinstance(meta, dict) else None
    if c is None:
        c = cut()
    label = view_label(c)
    hits = meta.get("hits") if isinstance(meta, dict) else None
    hits = hits if isinstance(hits, (set, frozenset)) else frozenset()
    ready = (isinstance(meta, dict) and meta.get("state") == "ready"
             and (not rows or any(str(r.get("symbol")).upper() in hits for r in rows)))
    counts = {"listed": len(rows), "kept": 0, "kept_unconfirmed": 0, "kept_contested": 0, "kept_unchecked": 0,
              **{b: 0 for b in BUCKETS if b != "kept"}}
    out = {"key": VIEW_KEY, "label": label, "column": COL_LABEL, "state": "ready" if ready else "unread",
           "cut_pct": c, "order": [], "counts": counts, "settlements": [], "next_settlement_date": None,
           "next_due_on": None, "past_due": False, "due_line": "", "count_line": "",
           "fault": None if ready else fault_text(label)}
    if not ready:
        return out
    kept = []
    for r in rows:
        b = bucket(r)
        counts[b] += 1
        if b == "kept":
            kept.append(r)
            si = r["si"]
            counts["kept_unconfirmed"] += int(si.get("unconfirmed") is True)
            counts["kept_contested"] += int(si.get("contested") is True)
            counts["kept_unchecked"] += int(si.get("checked") is not True)
    kept.sort(key=order_key)
    settlements = sorted({r["si"]["settlement_date"] for r in rows
                          if isinstance(r.get("si"), dict) and isinstance(r["si"].get("settlement_date"), str)})
    due = {}
    if settlements:
        d = (meta.get("dues") or {}).get(settlements[-1])
        due = d if isinstance(d, dict) else {}
    nxt, due_on, reason = _s(due.get("next")), _s(due.get("due")), _s(due.get("stale_reason"))
    today = _s(meta.get("today"))
    past_due = bool(today and due_on and today > due_on)
    if past_due:
        due_line = f" STALE — {reason}." if reason else ""
    elif nxt and due_on:
        due_line = f" The next settlement ({nxt}) is due in this app by {due_on}."
    else:
        due_line = ""
    out.update({"order": [str(r.get("symbol")) for r in kept], "settlements": settlements,
                "next_settlement_date": nxt, "next_due_on": due_on, "past_due": past_due, "due_line": due_line,
                "count_line": _count_line(counts, c, settlements)})
    return out


def fold_lines(view: dict, *, rsi_period: int) -> list:
    """The five 🩳 fold sentences (ready) or [] (unread). PURE."""
    if not isinstance(view, dict) or view.get("state") != "ready":
        return []
    c = view["cut_pct"]
    label = view["label"]
    dates = ", ".join(view.get("settlements") or [])
    when = f" ({dates})" if dates else ""
    high = SR.TIER_WORDS[SR.TIER_HIGH]
    source = (f"{SR.GLYPH} Short interest is FINRA's count of open short positions at its latest published "
              f"settlement{when}; FINRA publishes it {SR.FINRA_PUBLICATION_BDAYS} business days after that date, so "
              "the number is always days to weeks old. A count on that date, not a forecast."
              + (view.get("due_line") or ""))
    view_line = (f"“{label}” keeps the names tagged oversold on this tab whose short interest is at or above "
                 f"{c:g}% of the float — the app's high-short-interest line (SI_HIGH_PCT; a market convention, not "
                 f"from any book, not one of Gajjala's rules). The {SR.GLYPH} chip's own word {high} starts at a "
                 f"lower line, so a row can read {high} and not be in this view. Order: lowest RSI-{rsi_period} "
                 "first, a tie goes to the higher short %. Left out and counted: a listed name that is not tagged "
                 "oversold, no record, a stale read, no usable float (none on file, refused or suspect — the chip "
                 "then shows % of shares outstanding, which this view does not compare) and no % on file.")
    return [source, RESEARCH_LINE, view_line, FLOAT_LINE.format(mark=MARK_FLOAT, nc=WORD_NOT_CHECKED), DISPLAY_LINE]
