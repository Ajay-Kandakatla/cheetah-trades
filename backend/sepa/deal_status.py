"""Deal status of one symbol AS OF one moment — pure, read-only [his answer 4, 2026-12-24].

His words: "unknown deal status belongs in Needs a Deal Check, never top card" and "Deal filter needs as-of evidence and
pending target classification across SST, DM and Antonacci, independent of price pinning. Skip-the-month is not a fix
for outstanding mergers."

`deal_status(symbol, as_of)` → {status, kind, evidence, ...}

  status   clear_reviewed   a reviewed record that does not make the name a target: a dated "no deal found" check, or
                            the name is the ACQUIRER (a note only)
           pending_target   a signed deal for this name as the target: cash, stock or mixed, or a deal form on file
                            whose terms are not read (`suspect`, kind null). Never Ready or Buy-ready
           completed        the deal closed. Never Ready or Buy-ready
           terminated       the deal ended; the name is eligible again from that filing
           not_checked      nobody reviewed it, or the review was not public yet at `as_of`. It does NOT mean "no deal"
  kind     cash | stock | mixed | None
  evidence {form, accession, accepted_at (ET), accepted_at_utc, url, consideration} of the filing the status rests on,
           read only from filings accepted at or before `as_of`; None when the record has no dated filing

AS-OF ONLY. A filing accepted after `as_of` is invisible: the record, its status history, its terms and its evidence are
cut at `as_of` first. A `date` means 23:59:59 ET of that day (a list built after that close may count a filing accepted
that evening; one accepted the next day never counts).

INDEPENDENT OF PRICE. Nothing here reads a price. The price-pinned tripwire (`sepa.short_term.deals.tripwire`) and the
"trading above terms" read (`deals.status(..., last=)`) stay separate tags.

The source is the one reviewed file, `sepa/short_term/deals_reviewed.json` (read as a file; this module imports nothing
from `sepa.short_term` or the scanner, so the scanner, Dual Momentum and the Antonacci build can call it without loading
SEPA Short Term). `sepa.short_term.deals` imports its file reader and its time rules from here: one reader, one clock.
No database, no network, no write.
"""
from __future__ import annotations

import copy
import json
import math
import threading
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path
from typing import Dict, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
DEALS_PATH = Path(__file__).resolve().parent / "short_term" / "deals_reviewed.json"
SCHEMA = "sst-deals-1"

# ── the reviewed file's own status words ──────────────────────────────────────────────────────────────────────────
CONFIRMED_CASH = "confirmed_cash"
CONTESTED = "contested_or_above_terms"
SUSPECT = "suspect"
STOCK = "stock"
MIXED = "mixed"
ACQUIRER = "acquirer"
TERMINATED = "terminated"
COMPLETED = "completed"
NO_DEAL_FOUND = "no_deal_found"
FILE_STATUSES = (CONFIRMED_CASH, CONTESTED, SUSPECT, STOCK, MIXED, ACQUIRER, TERMINATED, COMPLETED, NO_DEAL_FOUND)

# ── the answer ────────────────────────────────────────────────────────────────────────────────────────────────────
CLEAR_REVIEWED = "clear_reviewed"
PENDING_TARGET = "pending_target"
NOT_CHECKED = "not_checked"
STATUSES = (CLEAR_REVIEWED, PENDING_TARGET, COMPLETED, TERMINATED, NOT_CHECKED)
KINDS = ("cash", "stock", "mixed", None)
NEVER_READY = (PENDING_TARGET, COMPLETED, NOT_CHECKED)       # never Ready or Buy-ready

_STATUS_OF = {CONFIRMED_CASH: PENDING_TARGET, CONTESTED: PENDING_TARGET, SUSPECT: PENDING_TARGET,
              STOCK: PENDING_TARGET, MIXED: PENDING_TARGET, ACQUIRER: CLEAR_REVIEWED, TERMINATED: TERMINATED,
              COMPLETED: COMPLETED, NO_DEAL_FOUND: CLEAR_REVIEWED}
_KIND_OF = {CONFIRMED_CASH: "cash", CONTESTED: "cash", STOCK: "stock", MIXED: "mixed"}

TEXT = {
    CLEAR_REVIEWED: "deal checked: none as target",
    PENDING_TARGET: "deal pending",
    COMPLETED: "deal completed",
    TERMINATED: "deal terminated",
    NOT_CHECKED: "deal not checked",
}
KIND_TEXT = {"cash": "cash deal pending", "stock": "stock deal pending", "mixed": "cash-and-stock deal pending",
             None: "deal form on file, terms not read"}


# ── time (one clock for every reader) ─────────────────────────────────────────────────────────────────────────────
def _parse(s: str) -> datetime:
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def as_moment(at) -> datetime:
    """An aware UTC moment. None → now. A `date` → 23:59:59 ET of that day. A naive datetime is read as UTC. A number is
    epoch seconds."""
    if at is None:
        return datetime.now(timezone.utc)
    if isinstance(at, datetime):
        return at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
    if isinstance(at, date):
        return datetime.combine(at, dtime(23, 59, 59), tzinfo=ET).astimezone(timezone.utc)
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return datetime.fromtimestamp(float(at), tz=timezone.utc)
    return as_moment(_parse(str(at)))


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


def _iso_utc(t: Optional[datetime]) -> Optional[str]:
    return None if t is None else t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _iso_et(t: Optional[datetime]) -> Optional[str]:
    return None if t is None else t.astimezone(ET).isoformat()


# ── the file ──────────────────────────────────────────────────────────────────────────────────────────────────────
_lock = threading.Lock()
_cache: Dict[str, object] = {"key": None, "value": None}


def validate(doc: dict) -> dict:
    """Refuses a file a reader could misread: wrong schema, a duplicate symbol, an unknown status, or a record with no
    moment to count from (no look-ahead)."""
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
    doc = validate(json.loads(p.read_text()))
    with _lock:
        _cache["key"], _cache["value"] = key, doc
    return copy.deepcopy(doc)


def records(doc: dict) -> Dict[str, dict]:
    return {str(r["symbol"]).strip().upper(): r for r in doc.get("records") or []}


def cut(rec: dict, at: datetime) -> dict:
    """The record as it stood at `at`: status history, terms and evidence accepted later are dropped. Evidence with no
    acceptance time stays (it counts with the record, from its own `known_from`)."""
    r = copy.deepcopy(rec)
    r["status_history"] = [h for h in rec.get("status_history") or [] if _when(h.get("at")) and _when(h["at"]) <= at]
    r["terms_history"] = [t for t in rec.get("terms_history") or [] if _when(t.get("at")) and _when(t["at"]) <= at]
    r["evidence"] = [e for e in rec.get("evidence") or []
                     if not e.get("accepted_at") or (_when(e["accepted_at"]) and _when(e["accepted_at"]) <= at)]
    return r


def file_status(rec: dict, at: datetime) -> str:
    """The record's own status word at `at` (the latest status-history entry public by then, else its status)."""
    hist = sorted(rec.get("status_history") or [], key=lambda h: _when(h["at"]))
    return hist[-1]["status"] if hist else rec["status"]


def _num(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ── classification ────────────────────────────────────────────────────────────────────────────────────────────────
def classify(fstatus: Optional[str], role: Optional[str] = None, rtype: Optional[str] = None) -> tuple:
    """(status, kind) for a file status word. None or an unknown word → not_checked. An acquirer is never a target."""
    if fstatus not in FILE_STATUSES:
        return NOT_CHECKED, None
    if role == ACQUIRER or fstatus == ACQUIRER:
        return CLEAR_REVIEWED, None
    st = _STATUS_OF[fstatus]
    kind = _KIND_OF.get(fstatus)
    if kind is None and st in (PENDING_TARGET, COMPLETED, TERMINATED) and rtype in ("cash", "stock", "mixed"):
        kind = rtype
    if fstatus == NO_DEAL_FOUND:
        kind = None
    return st, kind


def consideration(rec: dict) -> Optional[str]:
    """The terms in words, as of the cut record: its own `consideration` text, else the latest cash per share."""
    if rec.get("consideration"):
        return str(rec["consideration"])
    terms = sorted(rec.get("terms_history") or [], key=lambda t: _when(t["at"]))
    cash = _num(terms[-1].get("cash_per_share")) if terms else None
    if cash is None:
        return None
    extra = terms[-1].get("extra")
    return f"${cash:.2f} per share" + (f"; {extra}" if extra else "")


def _evidence(rec: dict) -> Optional[dict]:
    """The filing the status rests on: the latest public status-history entry's accession when it is in the evidence,
    else the earliest dated filing, else the first undated entry (it counts with the record)."""
    ev = rec.get("evidence") or []
    hist = sorted(rec.get("status_history") or [], key=lambda h: _when(h["at"]))
    pick = None
    if hist and hist[-1].get("accession"):
        pick = next((e for e in ev if e.get("accession") == hist[-1]["accession"]), None)
    if pick is None:
        dated = sorted((e for e in ev if _when(e.get("accepted_at"))), key=lambda e: _when(e["accepted_at"]))
        pick = dated[0] if dated else (ev[0] if ev else None)
    if pick is None:
        return None
    t = _when(pick.get("accepted_at"))
    return {"form": pick.get("form"), "accession": pick.get("accession"), "accepted_at": _iso_et(t),
            "accepted_at_utc": _iso_utc(t), "url": pick.get("url"), "consideration": consideration(rec)}


def deal_status(symbol: str, as_of=None, *, doc: Optional[dict] = None) -> dict:
    """{symbol, as_of, status, kind, file_status, role, acquirer, known_from, evidence, text, never_ready}.

    `as_of` = the moment (None = now; a `date` = 23:59:59 ET). A record not public yet at `as_of` reads `not_checked`,
    exactly as if it were absent. `doc` = an injected reviewed file (tests, studies); default the repo file."""
    sym = str(symbol or "").strip().upper()
    t = as_moment(as_of)
    d = doc if doc is not None else load()
    rec = records(d).get(sym)
    out = {"symbol": sym, "as_of": _iso_utc(t), "status": NOT_CHECKED, "kind": None, "file_status": None, "role": None,
           "acquirer": None, "known_from": None, "evidence": None, "text": TEXT[NOT_CHECKED], "never_ready": True,
           "reviewed_at": d.get("reviewed_at")}
    kf = known_from(rec) if rec else None
    if rec is None or kf is None or kf > t:
        return out
    r = cut(rec, t)
    fs = file_status(r, t)
    st, kind = classify(fs, rec.get("role"), rec.get("type"))
    text = KIND_TEXT[kind] if st == PENDING_TARGET else TEXT[st]
    out.update(status=st, kind=kind, file_status=fs, role=rec.get("role"), acquirer=rec.get("acquirer"),
               known_from=_iso_utc(kf), evidence=_evidence(r), text=text, never_ready=st in NEVER_READY)
    return out


__all__ = ["deal_status", "classify", "consideration", "load", "validate", "records", "cut", "file_status",
           "as_moment", "known_from", "STATUSES", "FILE_STATUSES", "KINDS", "NEVER_READY", "CLEAR_REVIEWED",
           "PENDING_TARGET", "COMPLETED", "TERMINATED", "NOT_CHECKED", "CONFIRMED_CASH", "CONTESTED", "SUSPECT",
           "STOCK", "MIXED", "ACQUIRER", "NO_DEAL_FOUND", "TEXT", "KIND_TEXT", "DEALS_PATH", "ET"]
