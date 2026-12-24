"""📐 SEPA Short Term — the deal record and the price-pinned tripwire (spec sepa_short_term v2.1 §2.2, F1, WP-4).

Research only. A reviewed file in the repo (`deals_reviewed.json`, next to this module): no database, no network, no
write. `status(sym, at)` answers what the file said AT THAT MOMENT — a filing counts only from its SEC acceptance time,
so an as-of read can never see a deal that was not public yet (no look-ahead).

STATUSES (spec §2.2)
  confirmed_cash            pending fixed-cash deal, terms read from a dated filing → never Ready or Buy-ready;
                            hidden by default (F1); shown: Watch, "cash deal pending".
  contested_or_above_terms  pending, but a rival offer is on file or the last price is above the terms → its OWN count,
                            "cash deal pending, trading above terms". Never called "pinned".
  suspect                   a deal form on file, terms not read → shown in Watch, "cash deal not confirmed".
  stock / mixed / acquirer  a note only.
  terminated                eligible again from that filing; the deal-gap day may not supply a power-play run.
  not_checked               not in the file (or not public yet at `at`). Allowed unless the tripwire fires.

THE TRIPWIRE (spec §2.2, C2) — for a name that is `not_checked`. Either one → Watch, "looks price-pinned, deal not
checked". A flat range is a hint, not proof: it misses SGRY, and a jump under 5 sessions old is not covered.
  (a) the last 15 sessions' high-low range is under 2%;
  (b) the range SINCE THE SESSION AFTER the largest one-day jump of the last 71 sessions is under 2%, from 5 sessions on.
  Range = highest high ÷ lowest low − 1, in %. "Jump" = the largest close-over-prior-close rise (the probe that produced
  the spec's numbers: BRZE 1.1%, BMBL 1.2% ten sessions after the news). Every number is `rules.param("SST-F1", …)`,
  UNMEASURED.
"""
from __future__ import annotations

import copy
import json
import math
import threading
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

from sepa.short_term import rules as R

ET = ZoneInfo("America/New_York")
DEALS_PATH = Path(__file__).resolve().parent / "deals_reviewed.json"
SCHEMA = "sst-deals-1"

CONFIRMED_CASH = "confirmed_cash"
CONTESTED = "contested_or_above_terms"
SUSPECT = "suspect"
STOCK = "stock"
MIXED = "mixed"
ACQUIRER = "acquirer"
TERMINATED = "terminated"
NOT_CHECKED = "not_checked"
STATUSES = (CONFIRMED_CASH, CONTESTED, SUSPECT, STOCK, MIXED, ACQUIRER, TERMINATED, NOT_CHECKED)
FILE_STATUSES = (CONFIRMED_CASH, CONTESTED, SUSPECT, STOCK, MIXED, ACQUIRER, TERMINATED)
NOTE_ONLY = (STOCK, MIXED, ACQUIRER)
BLOCKING = (CONFIRMED_CASH, CONTESTED, SUSPECT)          # never Ready or Buy-ready

ROW_TEXT = {
    CONFIRMED_CASH: "cash deal pending",
    CONTESTED: "cash deal pending, trading above terms",
    SUSPECT: "cash deal not confirmed",
    NOT_CHECKED: "deal not checked",
}
TRIPWIRE_TEXT = "looks price-pinned, deal not checked"
# The chip on the STRICT 8/8 cards (spec §3): a warning only, joined in the browser. The scan is never changed.
CHIP_TEXT = {
    CONFIRMED_CASH: "⚠ Pending cash deal",
    CONTESTED: "⚠ Pending cash deal, trading above terms",
    SUSPECT: "Deal form on file, terms not confirmed",
}
BASIS_FILE = "reviewed file"
BASIS_ABOVE_TERMS = "last price above the cash terms"


# ── the file ───────────────────────────────────────────────────────────────────────────────────────────────────
_lock = threading.Lock()
_cache: Dict[str, object] = {"key": None, "value": None}


def _validate(doc: dict) -> dict:
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise ValueError(f"deals file: schema must be {SCHEMA!r}")
    recs = doc.get("records")
    if not isinstance(recs, list):
        raise ValueError("deals file: records must be a list")
    seen = set()
    for r in recs:
        sym = str(r.get("symbol") or "").strip().upper()
        if not sym or sym in seen:
            raise ValueError(f"deals file: empty or duplicate symbol {sym!r}")
        seen.add(sym)
        if r.get("status") not in FILE_STATUSES:
            raise ValueError(f"deals file: {sym} has unknown status {r.get('status')!r}")
        if not (r.get("first_public_at") or r.get("known_from")):
            raise ValueError(f"deals file: {sym} needs first_public_at or known_from (no look-ahead)")
        for h in r.get("status_history") or []:
            if h.get("status") not in FILE_STATUSES or not h.get("at"):
                raise ValueError(f"deals file: {sym} has a bad status_history entry")
    return doc


def load(path: Optional[Path] = None) -> dict:
    """The reviewed file, validated, cached by (path, mtime, size). A deep copy: changing it changes nothing here."""
    p = Path(path) if path is not None else DEALS_PATH
    st = p.stat()
    key = (str(p), st.st_mtime_ns, st.st_size)
    with _lock:
        if _cache["key"] == key:
            return copy.deepcopy(_cache["value"])
    doc = _validate(json.loads(p.read_text()))
    with _lock:
        _cache["key"], _cache["value"] = key, doc
    return copy.deepcopy(doc)


def _records(doc: dict) -> Dict[str, dict]:
    return {str(r["symbol"]).strip().upper(): r for r in doc.get("records") or []}


# ── time ───────────────────────────────────────────────────────────────────────────────────────────────────────
def as_moment(at) -> datetime:
    """An aware UTC moment. None → now. A `date` → 23:59:59 ET of that day: a list built after that close may count a
    filing accepted that evening (it is public before the next open); one accepted the next day never counts. A naive
    datetime is read as UTC. A number is epoch seconds."""
    if at is None:
        return datetime.now(timezone.utc)
    if isinstance(at, datetime):
        return at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
    if isinstance(at, date):
        return datetime.combine(at, dtime(23, 59, 59), tzinfo=ET).astimezone(timezone.utc)
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return datetime.fromtimestamp(float(at), tz=timezone.utc)
    return as_moment(_parse(str(at)))


def _parse(s: str) -> datetime:
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def _when(s) -> Optional[datetime]:
    if not s:
        return None
    try:
        return _parse(str(s))
    except ValueError:
        return None


def known_from(rec: dict) -> Optional[datetime]:
    """The first moment the record may count: its SEC acceptance time, else the day it was reviewed."""
    return _when(rec.get("first_public_at")) or _when(rec.get("known_from"))


def gap_day(rec: dict) -> Optional[date]:
    """The session the deal news reached the tape: the acceptance day in ET, rolled to the next weekday when accepted
    after 16:00 ET or on a weekend. Holidays are not rolled here (the detector reads it against its own bars)."""
    t = known_from(rec)
    if t is None:
        return None
    et = t.astimezone(ET)
    d = et.date()
    if et.timetz().replace(tzinfo=None) >= dtime(16, 0):
        d = date.fromordinal(d.toordinal() + 1)
    while d.weekday() >= 5:
        d = date.fromordinal(d.toordinal() + 1)
    return d


def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ── the answer ─────────────────────────────────────────────────────────────────────────────────────────────────
def _cut(rec: dict, at: datetime) -> dict:
    """The record as it stood at `at`: history, terms and evidence accepted later are dropped."""
    r = copy.deepcopy(rec)
    r["status_history"] = [h for h in rec.get("status_history") or [] if _when(h.get("at")) and _when(h["at"]) <= at]
    r["terms_history"] = [t for t in rec.get("terms_history") or [] if _when(t.get("at")) and _when(t["at"]) <= at]
    r["evidence"] = [e for e in rec.get("evidence") or []
                     if not e.get("accepted_at") or (_when(e["accepted_at"]) and _when(e["accepted_at"]) <= at)]
    return r


def status(sym: str, at=None, *, last: Optional[float] = None, doc: Optional[dict] = None) -> dict:
    """{status, basis, record, evidence, cash_per_share, last, last_vs_terms_pct, known_from, gap_day, row_text, chip}.

    `at` = the moment the answer is for (None = now). A record not yet public at `at` → `not_checked`, exactly as if
    it were absent. `last` = the last closed price; a confirmed cash deal with `last` above its terms reads
    `contested_or_above_terms`."""
    sym = str(sym or "").strip().upper()
    t = as_moment(at)
    d = doc if doc is not None else load()
    rec = _records(d).get(sym)
    lst = _f(last)
    out = {"symbol": sym, "status": NOT_CHECKED, "basis": None, "record": None, "evidence": [],
           "cash_per_share": None, "last": lst, "last_vs_terms_pct": None, "known_from": None, "gap_day": None,
           "row_text": ROW_TEXT[NOT_CHECKED], "chip": None, "reviewed_at": d.get("reviewed_at")}
    kf = known_from(rec) if rec else None
    if rec is None or kf is None or kf > t:
        return out
    r = _cut(rec, t)
    hist = sorted(r["status_history"], key=lambda h: _when(h["at"]))
    st = hist[-1]["status"] if hist else rec["status"]
    terms = sorted(r["terms_history"], key=lambda x: _when(x["at"]))
    cash = _f(terms[-1].get("cash_per_share")) if terms else None
    basis = BASIS_FILE
    if st == CONFIRMED_CASH and cash is not None and lst is not None and lst > cash:
        st, basis = CONTESTED, BASIS_ABOVE_TERMS
    out.update(status=st, basis=basis, record=r, evidence=r["evidence"], cash_per_share=cash,
               known_from=kf.isoformat().replace("+00:00", "Z"),
               gap_day=(gap_day(rec).isoformat() if st == TERMINATED and gap_day(rec) else None),
               row_text=ROW_TEXT.get(st), chip=CHIP_TEXT.get(st))
    if cash and lst is not None:
        out["last_vs_terms_pct"] = (lst - cash) / cash * 100
    return out


def public(at=None, *, last_by_symbol: Optional[Dict[str, float]] = None, doc: Optional[dict] = None) -> dict:
    """The deals endpoint body: every record as it stood at `at`, with terms and the last price against them, and the
    strict-card chip. Records not yet public at `at` are left out."""
    d = doc if doc is not None else load()
    lb = {str(k).upper(): v for k, v in (last_by_symbol or {}).items()}
    rows = []
    for sym in sorted(_records(d)):
        s = status(sym, at, last=lb.get(sym), doc=d)
        if s["status"] == NOT_CHECKED:
            continue
        rec = s["record"] or {}
        rows.append({"symbol": sym, "status": s["status"], "basis": s["basis"], "chip": s["chip"],
                     "row_text": s["row_text"], "cash_per_share": s["cash_per_share"], "last": s["last"],
                     "last_vs_terms_pct": s["last_vs_terms_pct"], "acquirer": rec.get("acquirer"),
                     "agreement_date": rec.get("agreement_date"), "first_public_at": rec.get("first_public_at"),
                     "known_from": s["known_from"], "terms_history": rec.get("terms_history") or [],
                     "evidence": s["evidence"], "note": rec.get("note")})
    return {"schema": d.get("schema"), "reviewed_at": d.get("reviewed_at"), "reviewed_by": d.get("reviewed_by"),
            "at": as_moment(at).isoformat().replace("+00:00", "Z"), "rule": R.ref("SST-F1"),
            "deals": rows, "counts": {st: sum(1 for x in rows if x["status"] == st) for st in FILE_STATUSES}}


# ── the tripwire ───────────────────────────────────────────────────────────────────────────────────────────────
def _range_pct(highs: List[float], lows: List[float]) -> Optional[float]:
    hs = [h for h in highs if h is not None]
    ls = [x for x in lows if x is not None and x > 0]
    if not hs or not ls:
        return None
    return (max(hs) / min(ls) - 1) * 100


def tripwire(frame) -> dict:
    """{fired, a: {range_pct, sessions}, b: {range_pct, jump_day, jump_pct, sessions_since}, reason}.

    `frame` = CLOSED daily bars only (a `bars.closed(...)["closed"]` frame; an as-of cut makes it as-of). Too few bars
    for a leg → that leg is None (unknown), never a hit."""
    p = lambda name: R.param("SST-F1", name)                                # noqa: E731
    out = {"fired": False, "a": None, "b": None, "reason": None, "rule": R.ref("SST-F1")}
    if frame is None or len(frame) == 0:
        return out
    h = [_f(x) for x in frame["high"].tolist()]
    lo = [_f(x) for x in frame["low"].tolist()]
    c = [_f(x) for x in frame["close"].tolist()]
    days = [ts.date() if hasattr(ts, "date") else ts for ts in frame.index]
    n = len(c)
    na = int(p("tripwire_a_sessions"))
    if n >= na:
        rg = _range_pct(h[-na:], lo[-na:])
        out["a"] = {"range_pct": rg, "sessions": na}
        if rg is not None and rg < p("tripwire_a_range_max_pct"):
            out["fired"], out["reason"] = True, "a"
    nb = int(p("tripwire_b_lookback_sessions"))
    cand = [i for i in range(max(1, n - nb), n) if c[i] is not None and c[i - 1] not in (None, 0)]
    if cand:
        g = max(cand, key=lambda i: c[i] / c[i - 1])
        k = n - 1 - g
        rg = _range_pct(h[g + 1:], lo[g + 1:]) if k >= int(p("tripwire_b_min_sessions")) else None
        out["b"] = {"range_pct": rg, "jump_day": days[g].isoformat() if hasattr(days[g], "isoformat") else str(days[g]),
                    "jump_pct": (c[g] / c[g - 1] - 1) * 100, "sessions_since": k}
        if rg is not None and rg < p("tripwire_b_range_max_pct"):
            out["fired"] = True
            out["reason"] = "a+b" if out["reason"] == "a" else "b"
    return out


__all__ = ["status", "public", "load", "tripwire", "as_moment", "known_from", "gap_day", "STATUSES", "FILE_STATUSES",
           "BLOCKING", "NOTE_ONLY", "CONFIRMED_CASH", "CONTESTED", "SUSPECT", "TERMINATED", "NOT_CHECKED", "ROW_TEXT",
           "TRIPWIRE_TEXT", "CHIP_TEXT", "DEALS_PATH"]
