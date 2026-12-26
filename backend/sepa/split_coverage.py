"""Split coverage of ONE name over ONE needed interval (Dot R2, 2026-12-25). Pure: no fetch, no database, no write.

THE QUESTION. The judge compares prices from its first judged bar to the last session. Was every execution day in
between read for splits?

THE NEEDED DAYS are the house calendar's market days after the first judged bar's day, through the last session. (Years
the holiday table does not cover: every weekday, which only asks for more.)

ONE KIND OF PROOF (2026-12-25): a versioned, complete, validated market-wide read (`sepa.split_market_read`). It proves
the days [its first .. its last proven day] for every ticker, and no other day.

NOT PROOF, whoever wrote them: `si_share_basis.splits` (one ticker's stored lookup, status "ok" included) and the
`ssr_rule_201` "corp|YYYY-MM-DD" docs (one day's stored lookup). Neither says which reader wrote it, and the readers that
wrote them could lose a page or a row without saying so. Their readable split rows still count AGAINST a name:
  a split on file     is listed with the market read's rows, so the judge's price check sees it;
  a disagreement      with the market read on a day it proves (another ratio, or a split it does not list) = conflict;
  an unreadable row   on a needed day, or on no readable day = malformed.
Rows are de-duplicated on (execution day, ratio): never counted twice, forward and reverse splits both kept.

NAMES. A name `sepa.symbols.resolve` maps to another ticker is `unmapped`. For a renamed ticker the rows of its former AND
its own ticker count over the whole interval (its own ticker may have been another company's before: GOLD was Barrick,
so this can only block more). `NOT_SPLICED` holds the renames the house knows but keeps out of the rename map: both names
are looked at, under either. A spelling the stores cannot share is `unmapped`. NOTHING here adjusts a price.

EVERY DATE COUNTS. A row, a conflict or an unreadable row dated inside the interval counts on a closed day too.

TWO RATIOS IN THE FILE (2026-12-26, relayed for Ajay: "six conflicting tickers must fail closed"). When the market read
itself gives a name two different ratios for one day, that name is `conflict` whatever interval is asked, before it or
after it too. A stored split the file does not list still counts only inside the interval.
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

from sepa.split_market_read import NONE_ON_FILE, REFUSED, MarketRead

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
OLD_RECORD = "old_record"                # a stored per-name lookup: no proof
OLD_DAY_READS = "old_day_reads"          # stored by-day lookups for every needed day: no proof
REASONS = (NEVER_LOOKED_UP, LOOKUP_FAILED, UNDATED, MALFORMED, PAGE_FULL, STARTS_LATE, NOT_READ_SINCE, UNMAPPED,
           CONFLICT, OLD_RECORD, OLD_DAY_READS, REFUSED)

RECORD_OK = "ok"                         # the one status `share_basis._splits_sub` writes for a good read
DAY_ID = "corp|"                         # `ssr_corp.refresh_due`'s id: "corp|YYYY-MM-DD"
# (old, new) of a rename known but not in `symbols.RENAMES`. Read here only; adding it there (the price splice) is Ajay's
# call. VSCO -> VSXY 2026-06-02, same company (docs/sepa/symbol_fates_audit.md).
NOT_SPLICED = (("VSCO", "VSXY"),)
_CLASS_SHAPE = re.compile(r"[A-Z0-9]+(-[A-Z])?")      # the one spelling `symbols.for_yahoo` / `for_massive` convert


class Evidence(NamedTuple):
    """What is on file for one name: its `splits` sub-doc (None = never looked up), the shared day docs' rows, and the
    market-wide read, the only one of the three that proves a day."""
    symbol: str
    record: Optional[Mapping[str, Any]]
    days: Mapping[date, Mapping[str, Optional[tuple]]] = {}
    market: MarketRead = NONE_ON_FILE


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


def _record_rows(rows) -> Tuple[List[tuple], List[Optional[date]]]:
    """([(day, from, to)] of the rows that can be read, the day of each row that cannot: None = no readable day)."""
    out: List[tuple] = []
    bad: List[Optional[date]] = []
    for r in rows if isinstance(rows, list) else ():
        d = _day(r.get("execution_date")) if isinstance(r, Mapping) else None
        fr, to = (_pos(r.get("split_from")), _pos(r.get("split_to"))) if d else (None, None)
        if fr is None or to is None:
            bad.append(d)
        else:
            out.append((d, fr, to))
    return out, bad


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
    """{day: {SYM: ((from, to), ...) | None}}: the splits each stored day doc lists. None = that name's row has no usable
    ratio. A row with no ticker is left out. NO doc proves its day, so nothing is said here about when it was read."""
    out: Dict[date, Dict[str, Optional[tuple]]] = {}
    for doc in docs or ():
        if not isinstance(doc, Mapping):
            continue
        d, rows = _day(doc.get("date")), doc.get("splits")
        if d is None or doc.get("_id") != DAY_ID + d.isoformat() or not isinstance(rows, list):
            continue
        got: Dict[str, Optional[tuple]] = {}
        for r in rows:
            if not isinstance(r, (list, tuple)) or not r or not isinstance(r[0], str) or not r[0].strip():
                continue
            s, fr, to = canon(r[0]), _pos(r[1]) if len(r) > 1 else None, _pos(r[2]) if len(r) > 2 else None
            if fr is None or to is None or (s in got and got[s] is None):
                got[s] = None
            else:
                got[s] = (got.get(s) or ()) + ((fr, to),)
        out[d] = got
    return out


# ── the record ────────────────────────────────────────────────────────────────────────────────────────────────────
def _record(sub) -> dict:
    """{rows, bad, claims, reason, text}: the rows of one stored lookup, the dates it claims, and why it proves none."""
    out = {"rows": [], "bad": [], "claims": None}
    if not isinstance(sub, Mapping):
        return dict(out, reason=NEVER_LOOKED_UP, text="splits never looked up for this name")
    out["rows"], out["bad"] = _record_rows(sub.get("rows"))
    if sub.get("status") != RECORD_OK:
        return dict(out, reason=LOOKUP_FAILED, text="the splits lookup failed: no good read is on file")
    if out["bad"] or not isinstance(sub.get("rows"), list):
        return dict(out, reason=MALFORMED, text="a split row on file cannot be read")
    since, read = _day(sub.get("since")), _moment(sub.get("read_at"))
    if since is None or read is None:
        return dict(out, reason=UNDATED, text="the splits read on file does not say which dates it covers")
    out["claims"] = {"from": since.isoformat(), "read_on": read.date().isoformat()}
    n = page_rows()
    if len(out["rows"]) >= n:
        return dict(out, reason=PAGE_FULL, text=f"the splits read on file is a full page of {n} rows: it may be cut "
                                                "off")
    return dict(out, reason=OLD_RECORD, text="old split record: its reader is not known to be complete")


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
    """{status, reason, text, need, record, market, intervals, missing, rows}: were the splits of `ev.symbol` read for
    every market day after `after` through `through`? `rows` = the merged split rows (`split_read`'s shape), also when
    the answer is unknown: a split on file still blocks. `record` = what the old record claims, never proof."""
    from sepa import symbols
    sym = str(ev.symbol or "").strip().upper()
    days = needed_days(after, through)
    mkt = ev.market
    out: dict = {"status": UNKNOWN, "reason": None, "text": None,
                 "need": {"after": after.isoformat(), "through": through.isoformat(), "days": len(days)},
                 "record": None, "market": None, "intervals": [], "missing": [], "rows": []}
    now = symbols.resolve(sym)
    if now != sym:
        return dict(out, reason=UNMAPPED, text=f"splits not matched: {sym} now trades as {now}")
    name = canon(sym)
    if not _CLASS_SHAPE.fullmatch(name):
        return dict(out, reason=UNMAPPED, text=f"splits not matched: the stores do not share the spelling {sym}")

    names = sorted({name} | {canon(s) for s in symbols.former_names(sym)}
                   | {s for pair in NOT_SPLICED if name in pair for s in pair})
    order = {d: i for i, d in enumerate(days)}

    def judged(d) -> bool:
        return after < d <= through
    rec = _record(ev.record)
    out["record"] = rec["claims"]
    filed, bad = list(rec["rows"]), [d for d in rec["bad"] if d is None or judged(d)]
    for d in sorted(d for d in ev.days if judged(d)):
        read = ev.days[d] or {}
        for s in names:
            got = read.get(s, ())
            if got is None:
                bad.append(d)
            filed.extend((d, fr, to) for fr, to in got or ())

    listed: List[tuple] = []
    proven, clash = set(), set()
    if mkt.ok:
        out["market"] = {"from": mkt.gte.isoformat(), "through": mkt.through.isoformat(), "sha256": mkt.sha}
        listed = [r for s in names for r in mkt.rows.get(s, ())]
        proven = {d for d in days if mkt.gte <= d <= mkt.through}
        clash = {d for s in names for d in mkt.conflicts.get(s, ())}               # any day: the file contradicts itself
        held = {d for d, fr, to in listed if fr != to}
        clash |= {d for d, fr, to in filed
                  if judged(d) and mkt.gte <= d <= mkt.through and d not in held and fr != to}
    merged, two = _merge(listed + filed)
    clash |= {d for d in two if judged(d)}
    out["rows"] = [{"execution_date": d.isoformat(), "split_from": fr, "split_to": to} for d, fr, to in merged]
    gone = [d for d in days if d not in proven]
    out["intervals"], out["missing"] = _runs((d for d in days if d in proven), order), _runs(gone, order)

    if clash:
        return dict(out, reason=CONFLICT, text=f"the splits on file do not agree for {min(clash).isoformat()}")
    if bad:
        on = min((d for d in bad if d is not None), default=None)
        return dict(out, reason=MALFORMED, text="a split row on file cannot be read" if on is None else
                    f"a split of {on.isoformat()} is on file with no usable ratio")
    if not gone:
        return dict(out, status=COVERED)
    if mkt.ok and gone[0] < mkt.gte:
        return dict(out, reason=STARTS_LATE, text=f"the splits read does not go back far enough: from "
                                                  f"{mkt.gte.isoformat()}, needed {gone[0].isoformat()}")
    if mkt.ok:
        return dict(out, reason=NOT_READ_SINCE, text=f"splits not read since {mkt.through.isoformat()}")
    if mkt.reason == REFUSED:
        return dict(out, reason=REFUSED, text=mkt.text)
    if rec["reason"] == NEVER_LOOKED_UP and all(d in ev.days for d in days):
        return dict(out, reason=OLD_DAY_READS, text="old by-day split reads: their reader is not known to be complete")
    return dict(out, reason=rec["reason"], text=rec["text"])


def stamp(records: Iterable[Mapping], day_docs: Iterable[Mapping], market: MarketRead = NONE_ON_FILE) -> tuple:
    """(record count, newest read_at, split-row count, digest): changes with ANY change of the evidence above, the market
    read's own hash included. The one stamp every Dual Momentum v2 and Antonacci memo key carries."""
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
    blob = json.dumps([recs, days, market.key()], sort_keys=True, default=str).encode("utf-8")
    return len(recs), None if newest is None else repr(newest), rows_n, hashlib.sha1(blob).hexdigest()


__all__ = ["Evidence", "cover", "day_reads", "stamp", "canon", "spellings", "needed_days", "page_rows", "COVERED",
           "UNKNOWN", "REASONS", "NEVER_LOOKED_UP", "LOOKUP_FAILED", "UNDATED", "MALFORMED", "PAGE_FULL",
           "STARTS_LATE", "NOT_READ_SINCE", "UNMAPPED", "CONFLICT", "OLD_RECORD", "OLD_DAY_READS", "REFUSED",
           "DAY_ID"]
