"""🔬 Research Watch List: does a pinned name meet the cohort rules today? (build spec 2026-12-28 §3.4). PURE: no store, no clock.

A LABEL, NOTHING MORE. It never filters, orders, archives or moves a pin. No limit is set here: price and ADR are the legs
`analyst_targets.overlap.judge` already judged, the sales mark is `analyst_targets.sales`'s state.

Easy to get wrong, pinned by the tests:
  - Unknown is never a pass. `met` needs all four parts known and passed.
  - A stored "not an ETF" proves nothing alone: `sepa/etf_info.py` writes it for an empty provider answer too. It counts only when
    the stored company record names a sector and the record has a usable day. A stored "ETF" always counts.
  - A pass on a weak revenue base stays a pass (#42's rule) and is said in every state.
  - `overlap.judge` does not know about ETFs (`overlap.build` leaves them out), so `strict_of` does it for one name.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from analyst_targets import overlap as OVERLAP
from analyst_targets import read as R
from analyst_targets import sales as SALES
from sepa import analyst_targets as T

PASS, FAIL, UNKNOWN, MET = OVERLAP.PASS, OVERLAP.FAIL, OVERLAP.UNKNOWN, OVERLAP.MET
ETF, NOT_ETF = "etf", "not_etf"
NOT_JUDGED = "not_judged"
STATES = (MET, UNKNOWN, FAIL)

ETF_WORD = "ETF class"
PARTS = (                                             # (key, label, the word when it fails, the word when it is unknown)
    ("price", "Price", "price", "price"),
    ("adr", "ADR, 20 days", "ADR", "ADR"),
    ("sales", "Bonde sales check", "sales check", "sales check"),
    ("etf", ETF_WORD, "an ETF", ETF_WORD),
)
MET_TEXT, FAIL_TEXT, UNKNOWN_TEXT = "Meets the cohort rules now", "Not qualified now: %s", "Cannot tell now: %s"
WEAK_TEXT = " · weak revenue base"
NOT_JUDGED_TEXT = "Not judged: an ETF"
NO_SCAN_TEXT = "no complete SEPA scan on file"
NO_CLOSE_TEXT = "no stored close"
NO_ETF_RECORD = "no fund record on file"
ETF_UNSURE = "the record does not show what kind of security this is"
ETF_NO_DAY = "the record has no usable day"
RECORD_YEAR_MIN = 2000                                # an earlier stamp is an empty clock, not a day
NOT_ON_FILE = "not on file"


def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def etf_class(record: Any, company: Any, *, today: Optional[date] = None) -> dict:
    """{"state": "etf|not_etf|unknown", "day", "why"}. `record` = the `etf_info_cache` doc, `company` = the `companies` doc.
    `why` is None only when the class is known."""
    r = _dict(record)
    said, day = _dict(r.get("payload")).get("is_etf"), R._et_day(r.get("cached_at"))
    if day is not None and day.year < RECORD_YEAR_MIN:
        day = None
    state, why = UNKNOWN, ETF_UNSURE if r else NO_ETF_RECORD
    if said is True:
        state, why = ETF, None
    elif said is False and T._text(_dict(company).get("sector")):
        state, why = NOT_ETF, None
        if day is None:
            state, why = UNKNOWN, ETF_NO_DAY
        elif today is not None and day > today:
            state, why = UNKNOWN, OVERLAP.STILL_TO_COME % "record"
    return {"state": state, "day": T._iso(day), "why": why}


# ───────────────────────────────────────────── the parts
def _part(key: str, state: str, text: str, as_of: Optional[str], why: Optional[str]) -> dict:
    return {"key": key, "label": next(p[1] for p in PARTS if p[0] == key), "state": state, "text": text, "as_of": as_of, "why": why}


def _leg_part(key: str, entry: dict, scan_day: Optional[str]) -> dict:
    """A leg #42 judged, as it stands. Without a leg, or with a state this module does not know, the part is unknown."""
    legs = _dict(entry.get("overlap")).get("legs")
    leg = next((x for x in legs if x.get("key") == key), None) if isinstance(legs, list) else None
    if leg is None:
        return _part(key, UNKNOWN, NOT_ON_FILE, None, NOT_ON_FILE)
    why = NO_SCAN_TEXT if scan_day is None and leg["why"] == OVERLAP.NOT_IN_SCAN else leg["why"]
    return _part(key, leg["state"] if leg["state"] in (PASS, FAIL) else UNKNOWN, leg["text"], leg["as_of"], why)


def _sales_part(entry: dict, today: Optional[date]) -> dict:
    s = _dict(entry.get("sales"))
    said, day = s.get("state"), T._day(s.get("source_day"))
    text = " · ".join(filter(None, (T._text(s.get("mark")) or UNKNOWN, T._text(_dict(s.get("yoy")).get("text")))))
    state, why = UNKNOWN, T._text(s.get("note")) or T._text(s.get("reason")) or "no sales read on file"
    if day is not None and today is not None and day > today:
        why = OVERLAP.STILL_TO_COME % "sales read"
    elif said == "pass":
        state, why = PASS, SALES.WEAK_BASE_NOTE if s.get("weak_base") is True else None
    elif said == "fail":
        state = FAIL
    return _part("sales", state, text, T._iso(day), why)


def _etf_part(etf: Any) -> dict:
    e = _dict(etf)
    state = {NOT_ETF: PASS, ETF: FAIL}.get(e.get("state"), UNKNOWN)
    text = {PASS: "not an ETF", FAIL: "an ETF", UNKNOWN: "ETF class unknown"}[state]
    return _part("etf", state, "%s, record read %s" % (text, e["day"]) if e.get("day") else text, e.get("day"), e.get("why"))


def _days_text(entry: dict, scan_day: Optional[str]) -> str:
    day = T._text(_dict(entry.get("close")).get("day"))
    return "%s, %s" % ("close of %s" % day if day else NO_CLOSE_TEXT, "scan of %s" % scan_day if scan_day else NO_SCAN_TEXT)


def now_block(entry: dict, etf: dict, scan_day: Optional[str], *, today: Optional[date] = None) -> dict:
    """{"state": "met|unknown|fail", "text", "weak_base", "days_text", "parts"}. `entry` = a finished `tab._entry` carrying the
    `overlap` of `overlap.judge` at its own limits; `etf` = `etf_class(...)`; `scan_day` = the ISO day of the scan, None without
    one. A sales read dated after `today` is unknown."""
    parts = [_leg_part("price", entry, scan_day), _leg_part("adr", entry, scan_day), _sales_part(entry, today), _etf_part(etf)]
    states = {p["key"]: p["state"] for p in parts}
    missed = [word for key, _, word, _ in PARTS if states[key] == FAIL]
    unsure = [word for key, _, _, word in PARTS if states[key] == UNKNOWN]
    if missed:
        state, text = FAIL, FAIL_TEXT % ", ".join(missed)
    elif unsure:
        state, text = UNKNOWN, UNKNOWN_TEXT % ", ".join(unsure)
    else:
        state, text = MET, MET_TEXT
    weak = _dict(entry.get("sales")).get("weak_base") is True if states["sales"] == PASS else None
    return {"state": state, "text": text + (WEAK_TEXT if weak else ""), "weak_base": weak, "days_text": _days_text(entry, scan_day),
            "parts": parts}


# ───────────────────────────────────────────── the stricter filter, for one name
def strict_of(judged: dict, etf: dict) -> tuple:
    """({"group": "met|unknown|fail|not_judged", "text"}, the `overlap` block to serve or None). `judged` = `overlap.judge(...)`; it
    is never changed."""
    if etf["state"] == ETF:
        return {"group": NOT_JUDGED, "text": NOT_JUDGED_TEXT}, None
    if etf["state"] != NOT_ETF and judged["group"] == MET:
        judged = dict(judged, group=UNKNOWN, missing=judged["missing"] + [ETF_WORD])
    return {"group": judged["group"], "text": OVERLAP.lookup_text(judged)}, judged
