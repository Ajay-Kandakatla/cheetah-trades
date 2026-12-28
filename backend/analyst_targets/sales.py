"""🔭 Analyst targets — the "Bonde sales check" and the Sales Confidence column (spec analyst-targets rev 4, §3.10; 2026-12-27).

Ajay 2026-12-27: "for our list please scan ... for ANY FUD BUT MAKE SURE they have bonde sales check mark" and "Add a bonde
score as a column".

Display only: no gate, rank, alert or order reads this.

Nothing is decided here. The mark is the answer of `sepa.buyable_verdict._bonde_pillar`, the function behind the SEPA
Analysis page. The score is this app's 0-100 Sales Confidence (`sepa/sales.py`); he publishes no such score. This module
only says WHICH stored answer is shown, how old it is, and whether it can still count as a pass.

Source order:
  1. the scan row's persisted `buy_verdict.bonde`, copied and never recomputed: it is what the SEPA Analysis page shows;
  2. else the research cache's stored fundamentals, put through the same function;
  3. else no data.
When the two disagree the scan's mark is the one shown and `other` names the second read. When the disagreeing cache read
is NEWER than the scan, the state is `stale`.

Pinned by the tests:
  - Only state `pass` is a pass. Pending, stale and unknown never are, whatever the stored answer said.
  - A score of 0 is a real score; None is "no score".
  - The scan's day, the fundamentals' read day and the quarter's end day are three dates and are served apart. The filing
    date is not on file and is always said to be unknown.

One plain `find` through the handle the caller passes. No index, no write, no provider call, no clock: `now`, `today`, the
handle and the scan row all come in as arguments.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any, Iterable, List, Optional
from zoneinfo import ZoneInfo

from sepa import bonde, bonde_picks, research
from sepa import buyable_verdict as BV
from sepa import qoq as Q

ET = ZoneInfo("America/New_York")

RESEARCH_COLL = "sepa_research_cache"                 # the literal `research._get_cache` opens; pinned by a source test
FIELDS = ("fundamentals.sales", "fundamentals.q_period_series", "fundamentals.q_end_series",
          "fundamentals.rev_q_series", "fundamentals._source")
SALES_STALE_SEC = research.CACHE_TTL_SEC              # HIS CALL (provisional) — §7 #25; the app's own research limit
QUARTER_OLD_DAYS = bonde_picks.SURPRISE_STALE_DAYS    # HIS CALL (provisional) — §7 #26
STATES = (("pass", "Pass"), ("fail", "Fail"), ("pending", "Pending"), ("stale", "Stale"), ("unknown", "Unknown"))
VIEWS = STATES + (("all", "All"),)
DEFAULT_VIEW = "pass"                                 # HIS CALL (provisional) — §7 #24
FILED_TEXT = "filing date unknown"

DAY_SEC = 24 * 3600
SRC_SCAN, SRC_CACHE, SRC_NONE = "scan", "research_cache", "none"
WEAK_BASE_REASONS = (bonde.READ_BASE_TOO_SMALL, bonde.READ_BASE_NON_POSITIVE)
WEAK_BASE_NOTE = "This pass rests on a year-ago quarter with very little or negative revenue."   # §7 #27: it stays a pass
NO_SCORE_REASON = "no readable Sales Confidence score on file"
SCAN_UNREAD = "the latest scan could not be read"

_YOY_WHY = {
    bonde.READ_NO_FIGURE: "no year-over-year figure on file",
    bonde.READ_PAIR_MISMATCH: "the two quarters compared are not a year apart",
    bonde.READ_BASE_NON_POSITIVE: "year-ago revenue was zero or negative",
    bonde.READ_BASE_TOO_SMALL: f"year-ago revenue was under ${bonde.MIN_MATERIAL_BASE_REV:,.0f}",
    bonde.READ_BASE_MISSING: "the year-ago quarter is not on file",
}
_UNKNOWN_REASON = {
    "no_data": "no sales mark in the latest scan and no cached fundamentals read",
    "no_stamp": "the sales read carries no usable date, so its age cannot be checked",
    "period": "the quarters behind this figure could not be confirmed a year apart",
}


# ───────────────────────────────────────────── small helpers
def _num(v: Any):
    """A finite real number exactly as stored (0 included), else None. A bool or a string is not a number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return v if math.isfinite(v) else None
    except OverflowError:
        return None


def _str(v: Any) -> Optional[str]:
    return v if isinstance(v, str) and v.strip() else None


def _et_day(stamp) -> Optional[date]:
    try:
        return datetime.fromtimestamp(stamp, ET).date()
    except (OverflowError, ValueError, OSError):
        return None


def _stamp(v: Any) -> Optional[float]:
    """A usable epoch (seconds): finite, above 0 and a real calendar day. Else None."""
    n = _num(v)
    return n if n is not None and n > 0 and _et_day(n) is not None else None


def _clock(v: Any) -> Optional[float]:
    if isinstance(v, datetime) and v.tzinfo is not None:
        v = v.timestamp()
    return _stamp(v)


def _today(v: Any, now: Optional[float]) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return _et_day(now) if now is not None else None


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _mmdd(iso_day: Optional[str]) -> Optional[str]:
    return date.fromisoformat(iso_day).strftime("%m-%d") if iso_day else None


def _tri(v: Any) -> Optional[bool]:
    return v if v is True or v is False else None


def _word(passed: Optional[bool]) -> str:
    return {True: "pass", False: "fail"}.get(passed, "pending")


# ───────────────────────────────────────────── the read
def read_docs(db, symbols, extra: Iterable[str] = ()) -> dict:
    """{SYM: doc} from the research cache: ONE projected find, docs of ANY age (the block judges the age). `extra` = more
    fields of the same docs for the caller's own use. A fault propagates, so the caller never prints "no data" for a store
    that could not be read."""
    syms = sorted({s.upper() for s in symbols if isinstance(s, str) and s})
    if not syms:
        return {}
    proj = {"symbol": 1, "cached_at": 1}
    proj.update({f: 1 for f in (*FIELDS, *extra)})
    out: dict = {}
    for doc in db[RESEARCH_COLL].find({"symbol": {"$in": syms}}, proj):
        if isinstance(doc, dict) and isinstance(doc.get("symbol"), str):
            out[doc["symbol"]] = doc
    return out


# ───────────────────────────────────────────── the block
def _scan_pillar(scan_row: Any) -> Optional[dict]:
    verdict = scan_row.get(BV.VERDICT_KEY) if isinstance(scan_row, dict) else None
    pillar = verdict.get("bonde") if isinstance(verdict, dict) else None
    return pillar if isinstance(pillar, dict) else None


def _cache_pillar(f: Optional[dict]) -> Optional[dict]:
    """The canonical function on the cached fundamentals; a doc it cannot read is no source at all."""
    if f is None:
        return None
    try:
        pillar = BV._bonde_pillar({"fundamentals": f})
    except Exception:                                  # noqa: BLE001 — a malformed stored doc is never a mark
        return None
    return pillar if isinstance(pillar, dict) else None


def _headline(f: dict) -> dict:
    try:
        return bonde.headline_sales_read(f)
    except Exception:                                  # noqa: BLE001
        return {"pct": None, "comparable": False, "reason": bonde.READ_NO_FIGURE, "period": None, "period_end": None}


def _period_confirmed(f: dict) -> bool:
    """`qoq.period_ok` said True. False AND None (could not be checked) are both "not confirmed"."""
    periods = f.get("q_period_series")
    ends = f.get(Q.END_SERIES_KEY)
    try:
        return Q.period_ok(periods if isinstance(periods, list) else None,
                           ends=ends if isinstance(ends, list) else None) is True
    except Exception:                                  # noqa: BLE001
        return False


def _source_text(source: str, day: Optional[str], in_scan: bool, scan_read: bool) -> str:
    when = _mmdd(day)
    if source == SRC_SCAN:
        return f"SEPA scan of {when or 'an unknown day'}, same mark as its SEPA Analysis page"
    if source == SRC_CACHE:
        tail = ("the latest scan has no sales mark for it" if in_scan else "not in the latest scan" if scan_read
                else SCAN_UNREAD)
        return f"cached fundamentals read {when or 'on an unknown day'}; {tail}"
    return "no sales read on file"


def sales_block(*, scan_row, scan_at, doc, now, today) -> dict:
    """One name's sales check, ready to print. `scan_at`, `doc["cached_at"]` and `now` are epoch seconds (`now` may also be
    an aware datetime); `today` is the ET date. Pure: never raises, mutates nothing."""
    f_cache = doc.get("fundamentals") if isinstance(doc, dict) else None
    f_cache = f_cache if isinstance(f_cache, dict) else None
    scan_p, cache_p = _scan_pillar(scan_row), _cache_pillar(f_cache)
    scan_ts = _stamp(scan_at)
    cache_ts = _stamp(doc.get("cached_at")) if isinstance(doc, dict) else None
    now_ts = _clock(now)
    day_now = _today(today, now_ts)

    # which source wins
    if scan_p is not None:
        source, pillar, stamp = SRC_SCAN, scan_p, scan_ts
        f = scan_row.get("fundamentals")
        f = f if isinstance(f, dict) else {}
    elif cache_p is not None:
        source, pillar, stamp, f = SRC_CACHE, cache_p, cache_ts, f_cache
    else:
        source, pillar, stamp, f = SRC_NONE, {}, None, {}
    source_day = _iso(_et_day(stamp)) if stamp is not None else None

    raw = _tri(pillar.get("passed"))
    score = _num(pillar.get("score"))
    answer = raw if score is not None else None        # the function's own rule: no score is pending, never pass / fail

    # the second read, only when it disagrees
    other, newer = None, False
    if source == SRC_SCAN and cache_p is not None:
        second = _tri(cache_p.get("passed"))
        if second is not raw:
            newer = cache_ts is not None and scan_ts is not None and cache_ts > scan_ts
            other = {"source": SRC_CACHE, "day": _iso(_et_day(cache_ts)) if cache_ts is not None else None,
                     "passed": second}

    read = _headline(f)
    end = Q._iso_day(read.get("period_end"))
    age_days = (day_now - end).days if end is not None and day_now is not None else None

    # the state: first match wins (§3.10)
    if source == SRC_NONE:
        state, why = "unknown", "no_data"
    elif stamp is None or now_ts is None:
        state, why = "unknown", "no_stamp"
    elif now_ts - stamp >= SALES_STALE_SEC:
        state, why = "stale", "source_old"
    elif newer:
        state, why = "stale", "superseded"
    elif answer is None:
        state, why = "pending", "pending"
    elif age_days is not None and age_days > QUARTER_OLD_DAYS:
        state, why = "stale", "quarter_old"
    elif not _period_confirmed(f):
        state, why = "unknown", "period"
    else:
        state, why = ("pass" if answer else "fail"), "ok"

    # a stale read whose quarters are not confirmed shows no figure either: getting older never makes it better known
    unconfirmed = why == "period" or (state == "stale" and not _period_confirmed(f))
    known = state != "unknown" and not unconfirmed
    scan_read = isinstance(scan_row, dict) or scan_ts is not None
    mark = {"pass": "✓ pass", "fail": "✗ fail", "pending": "pending", "unknown": "unknown",
            "stale": {True: "stale, was ✓ pass", False: "stale, was ✗ fail"}.get(answer if known else None, "stale")}[state]
    if why == "no_data" and not scan_read:
        reason = f"{SCAN_UNREAD}, and no cached fundamentals read"
    elif not known:
        reason = _UNKNOWN_REASON["period" if unconfirmed else why]
    elif answer is None and raw is not None:
        reason = NO_SCORE_REASON
    else:
        reason = _str(pillar.get("reason")) or NO_SCORE_REASON

    # the year-over-year figure
    comparable = bool(known and read.get("comparable"))
    if comparable:
        yoy_why = None
        yoy_text = f"{read['pct']:+,.1f}% YoY"
    else:
        yoy_why = _YOY_WHY.get(read.get("reason"), _UNKNOWN_REASON["period"]) if known else reason
        yoy_text = f"no YoY figure: {yoy_why}"
    weak_base = state == "pass" and read.get("reason") in WEAK_BASE_REASONS

    # which day the fundamentals were read: the scan does not store it
    if source == SRC_CACHE:
        read_day = source_day
    elif (source == SRC_SCAN and f_cache is not None and cache_ts is not None and scan_ts is not None
          and 0 <= scan_ts - cache_ts <= SALES_STALE_SEC):
        read_day = _iso(_et_day(cache_ts))
    else:
        read_day = None

    notes: List[str] = []
    if weak_base:
        notes.append(WEAK_BASE_NOTE)
    if why == "source_old":
        notes.append(f"This read is {int((now_ts - stamp) // DAY_SEC)} days old; from {SALES_STALE_SEC // DAY_SEC} days on "
                     f"it counts as stale.")
    if why == "quarter_old":
        notes.append(f"The latest quarter on file ended {age_days} days ago; past {QUARTER_OLD_DAYS} days a newer one is "
                     f"overdue.")
    if other is not None:
        when = _mmdd(other["day"]) or "day unknown"
        kind = "A newer" if newer else "Another"
        tail = "so the scan's mark is out of date" if newer else "the scan's mark is the one shown"
        notes.append(f"{kind} cached fundamentals read ({when}) reads {_word(other['passed'])}; {tail}.")

    accel = _tri(pillar.get("accelerating"))
    consec = _num(pillar.get("consecutive_growth_q"))
    tier = _str(pillar.get("tier"))
    label, end_day = _str(read.get("period")), _iso(end)
    source_text = _source_text(source, source_day, isinstance(scan_row, dict), scan_read)

    parts = [f"Sales Confidence {score}/100" if known and score is not None else "Sales Confidence unknown",
             f"Bonde sales check: {mark}"]
    if not known:
        parts.append(reason)
    else:
        parts.append(yoy_text)
        if tier and tier != "unknown":
            parts.append(f"{tier} tier")
    parts.append(f"quarter ended {end_day}" if end_day else "quarter end not on file")
    parts.append(FILED_TEXT)
    parts.append(source_text)
    if source == SRC_SCAN:
        parts.append(f"fundamentals read {_mmdd(read_day)}" if read_day else "fundamentals read day not on file")

    return {
        "state": state, "why": why,
        "passed": {"pass": True, "fail": False}.get(state),
        "pending": state == "pending",
        "pillar_passed": raw,
        "mark": mark,
        "score": score if known else None,
        "tier": tier if known else None,
        "accelerating": accel if known else None,
        "consecutive_growth_q": consec if known else None,
        "reason": reason,
        "yoy": {"pct": read["pct"] if comparable else None, "comparable": comparable, "why": yoy_why, "text": yoy_text},
        "weak_base": weak_base,
        "quarter": {"label": label, "end_day": end_day, "age_days": age_days, "filed_day": None, "filed_text": FILED_TEXT},
        "source": source, "source_day": source_day, "source_text": source_text, "fundamentals_read_day": read_day,
        "other": other, "note": " ".join(notes) or None,
        "text": " · ".join(parts), "cite": _str(pillar.get("cite")),
    }


# ───────────────────────────────────────────── the filter and its words
def _state(block: Any) -> str:
    """A missing or malformed block is `unknown`, never a pass."""
    s = block.get("state") if isinstance(block, dict) else None
    return s if isinstance(s, str) and s in dict(STATES) else "unknown"


def _tally(blocks: Iterable) -> dict:
    n = {key: 0 for key, _ in STATES}
    for b in blocks:
        n[_state(b)] += 1
    return n


def view_of(param) -> str:
    return param if isinstance(param, str) and param in dict(VIEWS) else DEFAULT_VIEW


def keep(block, view) -> bool:
    return view == "all" or _state(block) == view


def view_counts(no_split_found, unverified) -> list:
    """The payload's `sales_views`: blocks of the names with no split on record, and of the split-unverified ones, apart."""
    a, b = _tally(no_split_found), _tally(unverified)
    a["all"], b["all"] = sum(a.values()), sum(b.values())
    return [{"key": key, "label": label, "count": a[key], "split_unverified": b[key]} for key, label in VIEWS]


def hidden_counts(blocks, view) -> list:
    n = _tally(b for b in blocks if not keep(b, view))
    return [{"key": key, "label": label, "count": n[key]} for key, label in STATES if n[key]]


def line(views, view, scope: str = "") -> str:
    """`scope` = the rating filter's own words when one is on: the counts are taken after it."""
    n = {v["key"]: v["count"] for v in views}
    shown = "all" if view == "all" else f"{view} only"
    where = "Bonde sales check in this band" + (f", {scope} only" if scope else "") + ": "
    return where + " · ".join(f"{n.get(key, 0)} {key}" for key, _ in STATES) + f". Shown: {shown}."


def empty_text(before, hidden, view) -> Optional[str]:
    """Why a section is empty. None when it was empty before the sales filter, or when the filter left a name in it."""
    if not before or sum(h["count"] for h in hidden) < before:
        return None
    names = "1 name" if before == 1 else f"{before} names"
    why = " · ".join(f"{h['count']} {h['key']}" for h in hidden)
    return f"{names} here, none shown by the sales filter ({dict(VIEWS)[view_of(view)]}). Hidden: {why}."


def rule_lines() -> dict:
    """The words for the payload's `lines`, every number taken from the constant that enforces it."""
    floor, mid = f"{BV.SALES_FLOOR_PCT:.0f}%", f"{BV.SALES_PREFERRED_PCT:.0f}%"
    stale_days, base = SALES_STALE_SEC // DAY_SEC, f"${bonde.MIN_MATERIAL_BASE_REV:,.0f}"
    return {
        "rules": [
            f"Bonde sales check: a pass needs the latest quarter's revenue up {floor} or more on a year earlier, and growth that "
            f"is either accelerating or at least {BV.BONDE_MIN_CONSEC_Q} quarters long. The {floor} floor is his (2007); the "
            f"accelerating / quarters-in-a-row part is this app's, and so is the {mid} tier.",
            "The mark is the one the SEPA scan stored, the same as on the SEPA Analysis page. A name without one uses the cached "
            "fundamentals and the same rule.",
            f"Stale, never a pass: a read {stale_days} days old or more, a newer cached read that disagrees with the scan, or a "
            f"latest quarter that ended more than {QUARTER_OLD_DAYS} days ago.",
            "Pending = no sales score yet. Unknown = no data, no date, or quarters that could not be confirmed a year apart. "
            "Neither is a pass.",
            "The sales filter only chooses which rows this list shows. No gate, alert or order reads it.",
        ],
        "data": [
            "Sales Confidence is this app's own 0–100 score, not his. 0 is a real score. It has not been shown to rank returns.",
            f"No YoY figure is printed when year-ago revenue was zero, negative or under {base}. Such a pass keeps its mark, "
            f"with a warning.",
            "The scan day, the day the fundamentals were read and the quarter's end are three different dates.",
            f"Source of the sales check: {BV._bonde_pillar({}).get('cite')}.",
        ],
        "gaps": [
            "The day a quarter was filed is not on file, so it reads \"filing date unknown\".",
            "The scan does not store the day its fundamentals were read; when the cache cannot show it, it reads \"not on file\".",
        ],
    }
