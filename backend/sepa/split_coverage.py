"""Split coverage of ONE name over ONE needed interval (Dot R2, 2026-12-25). Pure: no fetch, no database, no write.

THE QUESTION. The judge compares prices from its first judged bar to the last session. Was every execution day in
between read for splits? The status "ok" of a stored read is NOT the answer: a read made on 12-21 says nothing about
12-24, and a read that starts on 12-20 says nothing about last summer. The SI board's own status is a different
question and is not used here beyond "was this read good".

THE NEEDED DAYS are the house calendar's market days after the first judged bar's day, through the last session. (Years
the holiday table does not cover: every weekday, which only asks for more.)

TWO KINDS OF EVIDENCE, each proving days; a day neither proves is not covered
  record   `si_share_basis.splits` {status, since, rows, read_at, error, error_at, strikes}, one ticker, from a date.
           A good one (status "ok") proves [since .. the ET day of read_at]; that last day only when read_at is at or
           after its 09:30 ET open, else the day before. A missing or unreadable since / read_at, any other status, a
           malformed row, or a full page (`page_rows()` rows: it may be cut off) proves nothing. A later failure
           (`error_at`) neither extends the interval nor takes away what the good read proved.
  day doc  `ssr_rule_201` "corp|YYYY-MM-DD" (`short_interest.ssr_corp`): every ticker's splits executed that ONE day.
           It proves the day only when it was written after a full read made at or after that day's open.

NAMES. A name `sepa.symbols.resolve` maps to another ticker is `unmapped`. A renamed ticker's days before the rename
belong to its former ticker (its own ticker may then have been another company's: GOLD was Barrick), so its record
proves nothing before the rename and day docs are matched on the former ticker. A spelling the stores cannot share is
`unmapped`.

ROWS of both sources are merged and de-duplicated on (execution day, from, to): never counted twice, forward and
reverse splits both kept. Two different ratios on one needed day = unknown. NOTHING here adjusts a price.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Tuple
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

COVERED = "covered"
UNKNOWN = "unknown"

NEVER_LOOKED_UP = "never_looked_up"
LOOKUP_FAILED = "lookup_failed"
UNDATED = "undated"
MALFORMED = "malformed"
PAGE_FULL = "page_full"
STARTS_LATE = "starts_late"
NOT_READ_SINCE = "not_read_since"
UNMAPPED = "unmapped"
CONFLICT = "conflict"
REASONS = (NEVER_LOOKED_UP, LOOKUP_FAILED, UNDATED, MALFORMED, PAGE_FULL, STARTS_LATE, NOT_READ_SINCE, UNMAPPED,
           CONFLICT)

RECORD_OK = "ok"                         # the one status `share_basis._splits_sub` writes for a good read
DAY_ID = "corp|"                         # `ssr_corp.refresh_due`'s id: "corp|YYYY-MM-DD"
_CLASS_SHAPE = re.compile(r"[A-Z0-9]+(-[A-Z])?")      # the one spelling `symbols.for_yahoo` / `for_massive` convert


class Evidence(NamedTuple):
    """What the stores hold for one name: its `splits` sub-doc (None = never looked up) and the shared day docs."""
    symbol: str
    record: Optional[Mapping[str, Any]]
    days: Mapping[date, Mapping[str, Optional[tuple]]] = {}


# ── small readers ─────────────────────────────────────────────────────────────────────────────────────────────────
def page_rows() -> int:
    """The split fetcher's own page size (`chart_maps.drop10_tab.SPLITS_PAGE_LIMIT`)."""
    from chart_maps.drop10_tab import SPLITS_PAGE_LIMIT
    return int(SPLITS_PAGE_LIMIT)


def canon(symbol) -> str:
    """The one spelling both stores are matched on (a class share with a dash: BRK.B = BRK-B)."""
    from sepa import symbols
    return symbols.for_yahoo(str(symbol or "").strip().upper())


def spellings(symbol) -> List[str]:
    from sepa import symbols
    s = str(symbol or "").strip().upper()
    return sorted({s, symbols.for_yahoo(s), symbols.for_massive(s)} - {""})


def _day(x) -> Optional[date]:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    if not isinstance(x, str):
        return None
    try:
        return date.fromisoformat(x.strip()[:10])
    except ValueError:
        return None


def _moment(x) -> Optional[datetime]:
    """An instant in ET; None for anything without a zone (a bare date is not a read time)."""
    if isinstance(x, str):
        try:
            x = datetime.fromisoformat(x.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(x, datetime) or x.tzinfo is None:
        return None
    return x.astimezone(ET)


def _after_open(t: datetime) -> bool:
    from daytrading.data import ET_RTH_OPEN
    return t.time() >= ET_RTH_OPEN


def _pos(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _record_rows(rows) -> Optional[List[tuple]]:
    """[(day, from, to)], None when any row cannot be read."""
    if not isinstance(rows, list):
        return None
    out = []
    for r in rows:
        d = _day(r.get("execution_date")) if isinstance(r, Mapping) else None
        fr, to = (_pos(r.get("split_from")), _pos(r.get("split_to"))) if d else (None, None)
        if d is None or fr is None or to is None:
            return None
        out.append((d, fr, to))
    return out


@lru_cache(maxsize=512)
def needed_days(after: date, through: date) -> Tuple[date, ...]:
    """Market days d with after < d <= through."""
    from sepa.short_term import bars as B
    first = after + timedelta(days=1)
    if first > through:
        return ()
    md = B.market_days(first, through)
    if md is None:
        n = (through - first).days + 1
        md = [d for d in (first + timedelta(days=i) for i in range(n)) if d.weekday() < 5]
    return tuple(md)


# ── the day docs ──────────────────────────────────────────────────────────────────────────────────────────────────
def day_reads(docs: Iterable) -> Dict[date, Dict[str, Optional[tuple]]]:
    """{day: {SYM: ((from, to), ...) | None}} for each doc that proves its day. None = that name's row has no usable
    ratio. A doc is dropped (its day unproven for every name) when its date, count, read time or any row's ticker
    cannot be trusted, or it was read before the day's open."""
    out: Dict[date, Dict[str, Optional[tuple]]] = {}
    for doc in docs or ():
        if not isinstance(doc, Mapping):
            continue
        d, rows, read = _day(doc.get("date")), doc.get("splits"), _moment(doc.get("read_at"))
        if d is None or doc.get("_id") != DAY_ID + d.isoformat() or not isinstance(rows, list) or read is None:
            continue
        if doc.get("n_split") != len(rows) or doc.get("after_open") is not True:
            continue
        if read.date() < d or (read.date() == d and not _after_open(read)):
            continue
        got: Dict[str, Optional[tuple]] = {}
        for r in rows:
            if not isinstance(r, (list, tuple)) or len(r) < 3 or not isinstance(r[0], str) or not r[0].strip():
                break
            s, fr, to = canon(r[0]), _pos(r[1]), _pos(r[2])
            if fr is None or to is None or (s in got and got[s] is None):
                got[s] = None
            else:
                got[s] = (got.get(s) or ()) + ((fr, to),)
        else:
            out[d] = got
    return out


# ── the record ────────────────────────────────────────────────────────────────────────────────────────────────────
def _record(sub) -> dict:
    """{lo, hi, rows, reason, text, failed_on}: the days one stored read proves, or why it proves none."""
    out = {"lo": None, "hi": None, "rows": [], "reason": None, "text": None, "failed_on": None}
    if not isinstance(sub, Mapping):
        return dict(out, reason=NEVER_LOOKED_UP, text="splits never looked up for this name")
    err = _moment(sub.get("error_at")) if sub.get("error") else None
    out["failed_on"] = err.date() if err else None
    if sub.get("status") != RECORD_OK:
        return dict(out, reason=LOOKUP_FAILED, text="the splits lookup failed: no good read is on file")
    since, read, rows = _day(sub.get("since")), _moment(sub.get("read_at")), _record_rows(sub.get("rows"))
    if rows is None:
        return dict(out, reason=MALFORMED, text="a split row on file cannot be read")
    out["rows"] = rows
    if since is None or read is None:
        return dict(out, reason=UNDATED, text="the splits read on file does not say which dates it covers")
    n = page_rows()
    if len(rows) >= n:
        return dict(out, reason=PAGE_FULL, text=f"the splits read on file is a full page of {n} rows: it may be cut "
                                                "off")
    return dict(out, lo=since, hi=read.date() if _after_open(read) else read.date() - timedelta(days=1))


def _merge(rows: Iterable[tuple]) -> Tuple[List[tuple], List[date]]:
    """(rows by day with each split once, days holding two different ratios)."""
    by: Dict[date, List[tuple]] = {}
    for d, fr, to in rows:
        if fr == to:
            continue                                            # 1-for-1: no price change
        held = by.setdefault(d, [])
        if not any(math.isclose(fr / to, a / b, rel_tol=1e-9) for a, b in held):
            held.append((fr, to))
    return [(d, fr, to) for d in sorted(by) for fr, to in by[d]], sorted(d for d in by if len(by[d]) > 1)


def _runs(days: Iterable[date], order: Dict[date, int]) -> List[List[str]]:
    """[[first, last], ...] of days that are neighbours in the needed calendar."""
    out: List[List[date]] = []
    for d in days:
        if out and order[d] == order[out[-1][1]] + 1:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [[a.isoformat(), b.isoformat()] for a, b in out]


# ── the answer ────────────────────────────────────────────────────────────────────────────────────────────────────
def cover(ev: Evidence, after: date, through: date) -> dict:
    """{status, reason, text, need, record, intervals, missing, rows}: were the splits of `ev.symbol` read for every
    market day after `after` through `through`? `rows` = the merged split rows (`split_read`'s shape), also when the
    answer is unknown: a split on file still blocks."""
    from sepa import symbols
    sym = str(ev.symbol or "").strip().upper()
    days = needed_days(after, through)
    out: dict = {"status": UNKNOWN, "reason": None, "text": None,
                 "need": {"after": after.isoformat(), "through": through.isoformat(), "days": len(days)},
                 "record": None, "intervals": [], "missing": [], "rows": []}
    now = symbols.resolve(sym)
    if now != sym:
        return dict(out, reason=UNMAPPED, text=f"splits not matched: {sym} now trades as {now}")
    name = canon(sym)
    if not _CLASS_SHAPE.fullmatch(name):
        return dict(out, reason=UNMAPPED, text=f"splits not matched: the stores do not share the spelling {sym}")

    rec = _record(ev.record)
    renamed = _day(symbols.rename_effective(sym))
    former = {canon(s) for s in symbols.former_names(sym)}
    lo, hi = rec["lo"], rec["hi"]
    if renamed is not None:
        rec["rows"] = [r for r in rec["rows"] if r[0] >= renamed]
        lo = max(lo, renamed) if lo is not None else None
    if lo is not None and lo <= hi:
        out["record"] = {"from": lo.isoformat(), "through": hi.isoformat()}

    rows, bad, proven = list(rec["rows"]), [], set()
    for d in days:
        if lo is not None and lo <= d <= hi:
            proven.add(d)
        read = ev.days.get(d)
        if read is None:
            continue
        proven.add(d)
        for s in (former if renamed is not None and d < renamed else {name}):
            got = read.get(s, ())
            if got is None:
                bad.append(d)
            rows.extend((d, fr, to) for fr, to in got or ())
    merged, clash = _merge(rows)
    out["rows"] = [{"execution_date": d.isoformat(), "split_from": fr, "split_to": to} for d, fr, to in merged]
    order = {d: i for i, d in enumerate(days)}
    gone = [d for d in days if d not in proven]
    out["intervals"], out["missing"] = _runs((d for d in days if d in proven), order), _runs(gone, order)

    clash = [d for d in clash if d in order]
    if clash:
        return dict(out, reason=CONFLICT, text=f"two different split ratios on file for {clash[0].isoformat()}")
    if bad:
        return dict(out, reason=MALFORMED, text=f"a split of {bad[0].isoformat()} is on file with no usable ratio")
    if not gone:
        return dict(out, status=COVERED)
    if lo is None:
        return dict(out, reason=rec["reason"], text=rec["text"])
    if renamed is not None and gone[0] < renamed:
        return dict(out, reason=UNMAPPED, text=f"splits not matched before {renamed.isoformat()}: the name then "
                                               f"traded as {', '.join(sorted(former))}")
    if gone[0] < lo:
        return dict(out, reason=STARTS_LATE, text=f"the splits read does not go back far enough: from "
                                                  f"{lo.isoformat()}, needed {gone[0].isoformat()}")
    late = rec["failed_on"]
    return dict(out, reason=NOT_READ_SINCE, text=f"splits not read since {hi.isoformat()}"
                + (f" (a lookup on {late.isoformat()} failed)" if late is not None and late >= hi else ""))


def stamp(records: Iterable[Mapping], day_docs: Iterable[Mapping]) -> tuple:
    """(record count, newest read_at, split-row count, digest): changes with ANY change of the evidence above. The one
    stamp every Dual Momentum v2 and Antonacci memo key carries."""
    recs, read_ats, rows_n = [], [], 0
    for d in records:
        sp = d.get("splits") if isinstance(d.get("splits"), Mapping) else {}
        rows = sp.get("rows")
        rows_n += len(rows) if isinstance(rows, list) else 0
        if sp.get("read_at") is not None:
            read_ats.append(sp["read_at"])
        recs.append([str(d.get("_id") or "").upper(), sp.get("status"), sp.get("since"), rows, sp.get("read_at"),
                     sp.get("error"), sp.get("error_at")])
    days = [[str(d.get("_id") or ""), d.get("date"), d.get("read_at"), d.get("after_open"), d.get("n_split"),
             d.get("splits")] for d in day_docs]
    recs.sort(key=lambda r: r[0])
    days.sort(key=lambda r: r[0])
    newest = max(read_ats, key=lambda v: (type(v).__name__, v)) if read_ats else None
    blob = json.dumps([recs, days], sort_keys=True, default=str).encode("utf-8")
    return len(recs), None if newest is None else repr(newest), rows_n, hashlib.sha1(blob).hexdigest()


__all__ = ["Evidence", "cover", "day_reads", "stamp", "canon", "spellings", "needed_days", "page_rows", "COVERED",
           "UNKNOWN", "REASONS", "NEVER_LOOKED_UP", "LOOKUP_FAILED", "UNDATED", "MALFORMED", "PAGE_FULL",
           "STARTS_LATE", "NOT_READ_SINCE", "UNMAPPED", "CONFLICT", "DAY_ID"]
