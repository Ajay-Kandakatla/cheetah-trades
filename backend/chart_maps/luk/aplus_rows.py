"""🥇 Luk's A+ as rows for the 🅰️ Past A+ page — the Luk adapter of the neutral seam `chart_maps.aplus_sources`
(spec lukaplus rev 2 §3.1, work package be-luk, 2026-12-14). Display only.

Ajay 2026-12-14: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor and also
can you pull A+ from Luks also please"
Ajay 2026-12-14: "Add Luks"

WHAT IS READ (Mongo reads only — two finds, no write, no bar or price load):
- the rows: `ledger.rows_for(window, store)` — every shadow / pushed A+ claim of the window, clipped to
  LC.LUK_RECORD_FROM, newest first (the 🏁's own reader; it raises LedgerReadError when luk_alerts cannot be read);
- the grades: `store.ledger_docs(ledger.clip(window))`, joined to each row by `docs[row["id"]]` — the 🏁's own join
  (ledger.grade_step / ledger.card_trades build the same dict, `grades()` here);
- the words: `ledger.state_of` / `ledger.cells` — Luk's own served 🏁 words, never retyped.

"best high" (`best_pct`) is a UNIT CONVERSION of the stored walk, never a re-measure: the walk keeps `best_r` = the
highest high after the fill minute through Luk's exit, in R from the fill, regular session only, over every session
held. So the % against the trigger = ((fill − trigger) + best_r × R) / trigger × 100, with R = trigger − stop (the
row's own `r_usd`). A gap fill above the trigger starts above 0%; a row can show a large best high and still be a loss —
the served pill leads with Luk's own result for that reason.

Never raises: a store fault, a read error or any other exception → a "fault" source read (`names {}`, `fault_text` set),
never an empty "ok". A row whose grade cannot be composed stays listed as "grade not readable". 🥇 stays shadow:
nothing here rings, seats a name on 👀 Watch, gates or trades. Outside Gajjala's playbook. UNMEASURED.
"""
from __future__ import annotations

import logging
from typing import Optional

from . import constants as LC
from . import ledger as LL
from . import store as LS
from . import variant as VL

log = logging.getLogger("chart_maps.luk.aplus_rows")

# ── the frozen contract (§3.0) — typed identically in chart_maps/aplus_sources.py; a joint test pins equality ────────
READ_KEYS = ("key", "tag", "name", "state", "fault_text", "empty_text", "tag_title", "rule_text", "best_span", "names")
STATES = ("ok", "fault")
RING_KEYS = ("id", "date", "at_et", "setup", "setup_label", "trigger", "line", "rang_text", "state", "graded",
             "result", "detail", "best_pct", "best_r", "sessions")

KEY = LC.LUK_TAB                                 # "luk"
TAG = LC.LUK_TAB_LABEL.split(" ", 1)[0]          # the tab label's emoji, never retyped
NAME = "Luk"
# HIS CALL 2026-12-15 — asked "Luk adds 126 names. Should I trim it to only the last few sessions?", Ajay: "yes".
# The 3 is MINE: the last 3 market sessions of the page's window (today included) ≈ the 🚩 count on the page (34 vs 31
# on 12-15). Display only — it trims what the page lists, never what Luk records or grades. Change the number here.
KEEP_SESSIONS = 3
PCT_ROUND = 4                                    # MINE — transport rounding (= the walk's own R rounding, ledger.py r_of)
FILLED = ("stopped", LL.EXITS[1], LL.OPEN)       # ledger.state_of's filled states
UNGRADED = ("pending", "no_time")                # ledger.state_of's not-graded states
KNOWN_STATES = FILLED + UNGRADED + (LL.NO_ENTRY, LL.NO_PLAN, LL.NO_RISK)

# ── words (MINE; built from TAG / NAME and the constants named) ─────────────────────────────────────────────────────
FAULT_TEXT = f"{TAG} {NAME}'s A+ could not be read this time — the 🚩 Gajjala names, dates and order are right."
EMPTY_TEXT = f"No {TAG} {NAME} A+ recorded in these sessions."   # = the neutral seam's frozen words; the trim is in RULE_TEXT
TAG_TITLE_SHADOW = f"{TAG} = a {NAME} A+ — Martin Luk's method, recorded in shadow, never sent to your phone."
TAG_TITLE_LIVE = f"{TAG} = a {NAME} A+ — Martin Luk's method."
BEST_SPAN = "regular session only, from Luk's fill to Luk's exit"
RULE_TEXT = (
    "🥇 rows are Luk's A+ from the last {keep} market sessions only (today included; the 🚩 rows keep the full window), "
    "recorded since {from_} and graded by Luk's own trade math on his 🏁 Track record: the fill, "
    "then the stop or the first daily close below the {ema} EMA. Each row leads with that result in R. \"best high\" = "
    "the highest regular session price after the fill minute and before that exit, over every session held, against the "
    "alert's trigger — converted from the 🏁's own best R, never re-measured. A fill above the trigger starts above 0%, "
    "and a row can show a large best high and still be a loss. It is not Gajjala's 🎯 % (one play day) and Gajjala's "
    "winner bar is not applied to a 🥇 row. Outside Gajjala's playbook. UNMEASURED.")
RESULT_STOPPED = "stopped"
RESULT_CLOSED = "closed"
RESULT_OPEN = "open"
RESULT_NO_ENTRY = "no entry"
RESULT_NO_PLAN = "no plan"
RESULT_NO_TIME = "no alert time"
GRADE_UNREADABLE = "grade not readable"
DETAIL_JOIN = " · "
TRIPWIRE_LOG = "luk aplus_rows: %d rows, %d grades, 0 joined"


# ── the conversion ────────────────────────────────────────────────────────────────────────────────────────────────
def best_pct(trigger, r_usd, fill_px, best_r) -> Optional[float]:
    """The best high against the trigger, in % — ((fill − trigger) + best_r × R) / trigger × 100, from the 🏁's own
    stored numbers. None unless all four are finite numbers (ledger._num: never a bool), trigger > 0 and R > 0."""
    t, r, f, b = LL._num(trigger), LL._num(r_usd), LL._num(fill_px), LL._num(best_r)
    if t is None or r is None or f is None or b is None or t <= 0 or r <= 0:
        return None
    return round(((f - t) + b * r) / t * 100, PCT_ROUND)


# ── Luk's own words ───────────────────────────────────────────────────────────────────────────────────────────────
def _with_r(word: str, r) -> str:
    return f"{word} {LL._r_text(r)}" if LL._num(r) is not None else word


def result_text(c: dict) -> str:
    """The row's result in Luk's words — `c` = ledger.cells(row, doc)."""
    st = c.get("state")
    if st == "stopped":
        return _with_r(RESULT_STOPPED, c.get("r"))
    if st == LL.EXITS[1]:
        return _with_r(RESULT_CLOSED, c.get("r"))
    if st == LL.OPEN:
        return _with_r(RESULT_OPEN, c.get("r_now"))
    if st == LL.NO_ENTRY:
        return RESULT_NO_ENTRY
    if st in (LL.NO_PLAN, LL.NO_RISK):
        return RESULT_NO_PLAN
    if st == "no_time":
        return RESULT_NO_TIME
    if st == "pending":
        return LL.PENDING_TEXT
    return GRADE_UNREADABLE


def detail_text(c: dict) -> str:
    """Filled → the 🏁's fill · exit · flags words (an empty piece skipped); else its fill word."""
    if c.get("state") in FILLED:
        return DETAIL_JOIN.join(x for x in (c.get("fill_text"), c.get("exit_text"), c.get("flags_text")) if x)
    return c.get("fill_text") or ""


def _try(fn, *args, default=None):
    try:
        return fn(*args)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk aplus_rows: %s failed: %s", getattr(fn, "__name__", "call"), type(exc).__name__)
        return default


def ring_of(row: dict, doc: Optional[dict]) -> dict:
    """One 🏁 row + its luk_ledger doc → a ring of exactly RING_KEYS. Never raises: a row whose cells cannot be
    composed is kept as "grade not readable" (graded False, no %)."""
    row = row if isinstance(row, dict) else {}
    state = _try(LL.state_of, row, doc)
    c = _try(LL.cells, row, doc)
    ring = {"id": row.get("id"), "date": row.get("date"), "at_et": row.get("at_et"), "setup": row.get("setup"),
            "setup_label": _try(LL.setup_label, row.get("setup"), default="") or "",
            "trigger": LL._num(row.get("trigger")), "line": row.get("line"),
            "rang_text": "", "state": state if isinstance(state, str) else None, "graded": False,
            "result": GRADE_UNREADABLE, "detail": "", "best_pct": None, "best_r": None, "sessions": None}
    if not isinstance(c, dict):
        log.warning("luk aplus_rows: grade not readable for %s", row.get("id"))
        ring["rang_text"] = _try(LL.rang_text, row, default="") or ""
        return ring
    try:
        st = c.get("state")
        ring.update(state=st, rang_text=c.get("rang_text") or "", result=result_text(c), detail=detail_text(c),
                    best_r=LL._num(c.get("best_r")),
                    sessions=c.get("sessions") if isinstance(c.get("sessions"), int) else None)
        if st not in KNOWN_STATES:
            log.warning("luk aplus_rows: unknown state %r for %s", st, row.get("id"))
            ring.update(result=GRADE_UNREADABLE, best_pct=None)
            return ring
        ring["graded"] = st not in UNGRADED
        if st in FILLED:
            ring["best_pct"] = best_pct(row.get("trigger"), row.get("r_usd"), c.get("fill_px"), c.get("best_r"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk aplus_rows: ring of %s failed: %s", row.get("id"), type(exc).__name__)
        ring.update(graded=False, result=GRADE_UNREADABLE, detail="", best_pct=None)
    return ring


def grades(stored: list) -> dict:
    """{_id: doc} — the 🏁's own join (ledger.grade_step / ledger.card_trades build exactly this dict)."""
    return {d.get("_id"): d for d in stored if isinstance(d, dict) and d.get("_id")}


def tag_title() -> str:
    """The 🥇 tag's hover — by the push mode read at CALL time (luk.variant.push_mode)."""
    return TAG_TITLE_LIVE if VL.push_mode() == "live" else TAG_TITLE_SHADOW


def rule_text() -> str:
    return RULE_TEXT.format(keep=KEEP_SESSIONS, from_=LL.record_from().isoformat(), ema=LL._ema_n())


def _base() -> dict:
    return {"key": KEY, "tag": TAG, "name": NAME, "state": STATES[0], "fault_text": "", "empty_text": EMPTY_TEXT,
            "tag_title": _try(tag_title, default="") or "", "rule_text": _try(rule_text, default="") or "",
            "best_span": BEST_SPAN, "names": {}}


def _fault(out: dict) -> dict:
    return dict(out, state=STATES[1], fault_text=FAULT_TEXT, names={})


def keep_days(win) -> list:
    """The last KEEP_SESSIONS days of the page's window (oldest first, as given); a shorter window is kept whole."""
    days = list(win)
    return days[-KEEP_SESSIONS:] if KEEP_SESSIONS > 0 else []


def read(win, *, store=None) -> dict:
    """The 🥇 source read of the window (exactly READ_KEYS). Never raises; never writes."""
    out = _base()
    try:
        days = keep_days(win)
        st = store if store is not None else LS.default()
        rows = LL.rows_for(days, st)
        stored = st.ledger_docs(LL.clip(days))
        if stored is None:
            log.warning("luk aplus_rows: luk_ledger could not be read")
            return _fault(out)
        docs = grades(stored)
        if rows and docs and not any(r.get("id") in docs for r in rows):
            log.warning(TRIPWIRE_LOG, len(rows), len(docs))
        names: dict = {}
        for row in rows:
            names.setdefault(row["symbol"], []).append(ring_of(row, docs.get(row["id"])))
        out["names"] = names
        return out
    except LL.LedgerReadError:
        log.warning("luk aplus_rows: luk_alerts could not be read")
        return _fault(out)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk aplus_rows: read failed: %s", type(exc).__name__)
        return _fault(out)


__all__ = ["KEEP_SESSIONS", "keep_days", "READ_KEYS", "STATES", "RING_KEYS", "KEY", "TAG", "NAME", "FAULT_TEXT", "EMPTY_TEXT", "BEST_SPAN",
           "RULE_TEXT", "best_pct", "result_text", "detail_text", "ring_of", "grades", "tag_title", "rule_text", "read"]
