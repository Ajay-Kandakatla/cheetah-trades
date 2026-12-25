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

AS-OF ONLY. A filing accepted after `as_of` is invisible: the record, its status history, its terms (and the terms in
words, which live only in dated `terms_history` entries) and its evidence are cut at `as_of` first. A `date` means
23:59:59 ET of that day (a list built after that close may count a filing accepted that evening; one accepted the next
day never counts). A date-only string 'YYYY-MM-DD' is read exactly like that `date` [2026-12-25: before, it was read as
00:00 UTC, i.e. 19:00 ET of the day BEFORE], both as `as_of` and as a time IN the file (`_when`: a record known from
'2026-12-25' counts from 23:59:59 ET that day); any other `as_of` string must parse as an ISO time, or it is refused
(ValueError). The record's UNDATED free text (its note, and evidence with no acceptance time) counts only from its
review (`text_from`): a past as-of never serves words written later [2026-12-25].

A NO-DEAL REVIEW HAS A DATE [2026-12-25]. `deal_status` says `clear_reviewed` from the review's moment on and carries
`reviewed_on` (its ET day). A setup row may count it only when `reviewed_on` is on or after the day the row's CURRENT
pivot was set (`review_counts(check, pivot_set_on)`, the rule the Antonacci tab already uses for its own checks); a
row with no pivot date cannot be dated against the review, so the review does not count for it. No expiry is invented.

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
import re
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
# A dated no-deal review against a setup row's pivot day [2026-12-25].
REVIEW_TEXT = "no deal found as of {d}"                       # d = the review's ET day, MM-DD (the Antonacci wording)
REVIEW_OLDER_TEXT = "deal not checked: the review of {d} is older than the pivot set on {p}"
REVIEW_NO_PIVOT_TEXT = "deal not checked: the review of {d} cannot be dated against this setup (no pivot date)"
NO_PIVOT_DATE = "no pivot date"
REVIEW_OLDER = "review older than the pivot"
# A record that DOUBLES as a dated status change must carry it in status_history (no look-ahead) [2026-12-25].
NEEDS_DATED_HISTORY = (TERMINATED, COMPLETED)
# A TARGET leaves the pending state only by a dated end above [2026-12-25]. These words name a signed deal for the name
# as the target, whatever `role` says; `suspect` does not (a review may read the form and find no deal).
TARGET_WORDS = (CONFIRMED_CASH, CONTESTED, STOCK, MIXED, TERMINATED, COMPLETED)
NOT_A_TARGET = (NO_DEAL_FOUND, ACQUIRER)                      # refused on a target's status and in its history
_PENDING_OF_TYPE = {"cash": CONFIRMED_CASH, "stock": STOCK, "mixed": MIXED}
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ── time (one clock for every reader) ─────────────────────────────────────────────────────────────────────────────
def _parse(s: str) -> datetime:
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = datetime.fromisoformat(s)
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def as_moment(at) -> datetime:
    """An aware UTC moment. None → now. A `date` → 23:59:59 ET of that day. A date-only string 'YYYY-MM-DD' → the same
    as that `date` (never 00:00 UTC). A naive datetime is read as UTC. A number is epoch seconds. Any other string must
    parse as an ISO time, else ValueError (refused, never guessed)."""
    if at is None:
        return datetime.now(timezone.utc)
    if isinstance(at, datetime):
        return at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
    if isinstance(at, date):
        return datetime.combine(at, dtime(23, 59, 59), tzinfo=ET).astimezone(timezone.utc)
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        return datetime.fromtimestamp(float(at), tz=timezone.utc)
    if isinstance(at, str) and _DATE_ONLY.match(at.strip()):
        return as_moment(date.fromisoformat(at.strip()))
    return as_moment(_parse(str(at)))


def _when(s) -> Optional[datetime]:
    """A record time (first_public_at, known_from, reviewed_at, status / terms history `at`, evidence `accepted_at`)
    as an aware UTC moment, else None. A date-only 'YYYY-MM-DD' is the END of that ET day (23:59:59 ET, `as_moment`)
    [2026-12-25: before, it was read as 00:00 UTC, so a record known from '2026-12-25' counted from 19:00 ET on
    12-24]."""
    if not s:
        return None
    try:
        if isinstance(s, str) and _DATE_ONLY.match(s.strip()):
            return as_moment(date.fromisoformat(s.strip()))
        return _parse(str(s))
    except ValueError:
        return None


def known_from(rec: dict) -> Optional[datetime]:
    """The first moment the record may count: its SEC acceptance time, else the day it was reviewed."""
    return _when(rec.get("first_public_at")) or _when(rec.get("known_from"))


# The record's undated free text: written at its review, so never served before it [2026-12-25].
REVIEW_TEXT_KEYS = ("note", "caveats", "method", "checked_through", "reviewed_at", "reviewed_by")
EVIDENCE_REVIEW_KEYS = ("read",)          # on a DATED filing: who opened it, and when (the review day)


def text_from(rec: dict) -> Optional[datetime]:
    """The first moment the record's UNDATED free text may be served: its `note` (and caveats, method, reviewer) and
    every evidence entry with no `accepted_at` (its `proves` words). That text was written at the review, and may name
    later events (SGRY's "27.75 on 2026-12-24", BRZE's "definitive proxy filed 2026-11-30"), so it counts from the
    review only: `known_from` for a record with no SEC acceptance time (the record IS the review), else the record's
    `reviewed_at` (a date-only day = 23:59:59 ET). None = never served."""
    if not _when(rec.get("first_public_at")):
        return _when(rec.get("known_from"))
    return _when(rec.get("reviewed_at"))


def _iso_utc(t: Optional[datetime]) -> Optional[str]:
    return None if t is None else t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _iso_et(t: Optional[datetime]) -> Optional[str]:
    return None if t is None else t.astimezone(ET).isoformat()


# ── the file ──────────────────────────────────────────────────────────────────────────────────────────────────────
_lock = threading.Lock()
_cache: Dict[str, object] = {"key": None, "value": None}


def validate(doc: dict) -> dict:
    """Refuses a file a reader could misread: wrong schema, a duplicate symbol, an unknown status, a record with no
    moment to count from (no look-ahead). Since 2026-12-25 also: a terminated or completed record with no dated
    status_history entry carrying that status (else the end of the deal would show before it happened); free-text
    terms on the record itself (`consideration`: undated, it would leak later terms into an earlier as-of; the words
    belong in a dated `terms_history` entry); a terms_history entry with no time; an `open_reads` entry that names no
    symbol or a symbol that also has a record. A target's record (`role` target, or a status word that names a deal for
    it) is refused when its status, its history or its role says no deal or acquirer: only a dated terminated or
    completed entry ends it."""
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
        words = [r["status"], *(h["status"] for h in r.get("status_history") or [])]
        if (r.get("role") == "target" or any(w in TARGET_WORDS for w in words)) and (
                r.get("role") == ACQUIRER or any(w in NOT_A_TARGET for w in words)):
            raise ValueError(f"deals file: {sym} is a deal target; only a dated terminated or completed "
                             f"status_history entry can end that")
        if r.get("status") in NEEDS_DATED_HISTORY and not any(
                h.get("status") == r["status"] and _when(h.get("at")) for h in r.get("status_history") or []):
            raise ValueError(f"deals file: {sym} is {r['status']} with no dated status_history entry for it "
                             f"(no look-ahead)")
        if r.get("consideration") is not None:
            raise ValueError(f"deals file: {sym} carries undated consideration text; put it in a dated terms_history "
                             f"entry (no look-ahead)")
        for t in r.get("terms_history") or []:
            if not _when(t.get("at")):
                raise ValueError(f"deals file: {sym} has a terms_history entry with no time")
    for o in doc.get("open_reads") or []:
        sym = str((o or {}).get("symbol") or "").strip().upper()
        if not sym or sym in seen:
            raise ValueError(f"deals file: open_reads entry {sym!r} is empty or also has a record")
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
    """The record as it stood at `at`: status history, terms and evidence accepted later are dropped. Undated free text
    (the note and the other `REVIEW_TEXT_KEYS`, a dated filing's `read` line, and evidence with no acceptance time)
    counts only from the review, `text_from(rec)`; before it, those fields read None and that evidence is dropped [2026-12-25: before, it stayed
    at every as-of, so a past read showed words about later events]."""
    r = copy.deepcopy(rec)
    tf = text_from(rec)
    shown = tf is not None and tf <= at
    r["status_history"] = [h for h in rec.get("status_history") or [] if _when(h.get("at")) and _when(h["at"]) <= at]
    r["terms_history"] = [t for t in rec.get("terms_history") or [] if _when(t.get("at")) and _when(t["at"]) <= at]
    r["evidence"] = [e for e in rec.get("evidence") or []
                     if (shown if not e.get("accepted_at") else
                         (_when(e["accepted_at"]) is not None and _when(e["accepted_at"]) <= at))]
    if not shown:
        for k in REVIEW_TEXT_KEYS:
            if k in r:
                r[k] = None
        for e in r["evidence"]:
            for k in EVIDENCE_REVIEW_KEYS:
                if k in e:
                    e[k] = None
    return r


def file_status(rec: dict, at: datetime) -> str:
    """The record's own status word at `at`: the latest status-history entry public by then, else its status. The one
    reader of it (`short_term.deals.status` calls it too). A terminated or completed record with no entry public yet
    was still pending then: its type's pending word, `suspect` when the type is not known [2026-12-25: before, the
    end of the deal showed before its day]."""
    hist = sorted((h for h in rec.get("status_history") or [] if _when(h.get("at")) and _when(h["at"]) <= at),
                  key=lambda h: _when(h["at"]))
    if hist:
        return hist[-1]["status"]
    if rec["status"] in NEEDS_DATED_HISTORY:
        return _PENDING_OF_TYPE.get(rec.get("type"), SUSPECT)
    return rec["status"]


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
    """The terms in words, as of the CUT record: the latest dated terms_history entry's own `consideration` text, else
    its cash per share (and `extra`). Nothing undated is read [2026-12-25: a record-level text could carry terms
    agreed later into an earlier as-of; the validator now refuses it]."""
    terms = sorted((t for t in rec.get("terms_history") or [] if _when(t.get("at"))), key=lambda t: _when(t["at"]))
    if not terms:
        return None
    last = terms[-1]
    if last.get("consideration"):
        return str(last["consideration"])
    cash = _num(last.get("cash_per_share"))
    if cash is None:
        return None
    extra = last.get("extra")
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


def _day(x) -> Optional[date]:
    """A calendar day from a date, a datetime (its ET day) or an ISO string ('YYYY-MM-DD' or a time); else None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, datetime):
        return as_moment(x).astimezone(ET).date()
    if isinstance(x, date):
        return x
    s = str(x).strip()
    try:
        return date.fromisoformat(s) if _DATE_ONLY.match(s) else _parse(s).astimezone(ET).date()
    except ValueError:
        return None


def review_counts(check: Optional[dict], pivot_set_on) -> dict:
    """{counts, reviewed_on, pivot_set_on, reason, text} — may a dated no-deal review clear ONE setup row?

    `check` = a `deal_status(...)` answer. Only a no-deal review is dated against the row: it counts when its ET day
    (`reviewed_on`) is on or after `pivot_set_on`, the day the row's current pivot was set. No pivot date, or a review
    older than the pivot → does not count (the row reads not_checked), and `text` names the review day. Any other
    answer (a pending deal, a terminated one, an acquirer note, not_checked) is not a review: counts=None."""
    c = check or {}
    out = {"counts": None, "reviewed_on": None, "pivot_set_on": None, "reason": None, "text": None}
    if c.get("file_status") != NO_DEAL_FOUND or c.get("status") != CLEAR_REVIEWED:
        return out
    rv = _day(c.get("reviewed_on")) or _day(c.get("known_from"))
    pv = _day(pivot_set_on)
    out.update(reviewed_on=rv.isoformat() if rv else None, pivot_set_on=pv.isoformat() if pv else None)
    d = rv.strftime("%m-%d") if rv else "unknown day"
    if rv is None:
        out.update(counts=False, reason="review has no date", text=TEXT[NOT_CHECKED])
    elif pv is None:
        out.update(counts=False, reason=NO_PIVOT_DATE, text=REVIEW_NO_PIVOT_TEXT.format(d=d))
    elif rv < pv:
        out.update(counts=False, reason=REVIEW_OLDER, text=REVIEW_OLDER_TEXT.format(d=d, p=pv.strftime("%m-%d")))
    else:
        out.update(counts=True, text=REVIEW_TEXT.format(d=d))
    return out


def for_pivot(check: dict, pivot_set_on) -> dict:
    """The `deal_status` answer for one setup row: a no-deal review that does not count for this row's pivot day is
    `not_checked` (no kind, no evidence, never ready), carrying `review` = `review_counts(...)` so the row can say
    which review it was. Anything else is returned unchanged (a copy); a counted review keeps its `text` and adds
    `review` (whose `text` is "no deal found as of MM-DD")."""
    out = dict(check or {})
    rc = review_counts(out, pivot_set_on)
    if rc["counts"] is None:
        return out
    out["review"] = rc
    if rc["counts"]:
        return out                                  # the dated words are `review.text`; `text` stays the check's
    out.update(status=NOT_CHECKED, kind=None, evidence=None, text=rc["text"], never_ready=True)
    return out


def deal_status(symbol: str, as_of=None, *, doc: Optional[dict] = None) -> dict:
    """{symbol, as_of, status, kind, file_status, role, acquirer, known_from, reviewed_on, evidence, text,
    never_ready}. `reviewed_on` = the ET day of a no-deal review (None otherwise); the review is not dated against a
    pivot here (no row is known): a setup row does that with `for_pivot`.

    `as_of` = the moment (None = now; a `date` = 23:59:59 ET). A record not public yet at `as_of` reads `not_checked`,
    exactly as if it were absent. `doc` = an injected reviewed file (tests, studies); default the repo file."""
    sym = str(symbol or "").strip().upper()
    t = as_moment(as_of)
    d = doc if doc is not None else load()
    rec = records(d).get(sym)
    out = {"symbol": sym, "as_of": _iso_utc(t), "status": NOT_CHECKED, "kind": None, "file_status": None, "role": None,
           "acquirer": None, "known_from": None, "reviewed_on": None, "evidence": None, "text": TEXT[NOT_CHECKED],
           "never_ready": True, "reviewed_at": d.get("reviewed_at")}
    kf = known_from(rec) if rec else None
    if rec is None or kf is None or kf > t:
        return out
    r = cut(rec, t)
    fs = file_status(r, t)
    st, kind = classify(fs, rec.get("role"), rec.get("type"))
    text = KIND_TEXT[kind] if st == PENDING_TARGET else TEXT[st]
    out.update(status=st, kind=kind, file_status=fs, role=rec.get("role"), acquirer=rec.get("acquirer"),
               known_from=_iso_utc(kf), evidence=_evidence(r), text=text, never_ready=st in NEVER_READY,
               reviewed_on=(kf.astimezone(ET).date().isoformat() if fs == NO_DEAL_FOUND and st == CLEAR_REVIEWED
                            else None))
    return out


__all__ = ["deal_status", "classify", "consideration", "load", "validate", "records", "cut", "file_status",
           "as_moment", "known_from", "text_from", "REVIEW_TEXT_KEYS", "EVIDENCE_REVIEW_KEYS", "review_counts", "for_pivot", "REVIEW_TEXT", "NEEDS_DATED_HISTORY", "TARGET_WORDS", "NOT_A_TARGET", "STATUSES", "FILE_STATUSES", "KINDS", "NEVER_READY", "CLEAR_REVIEWED",
           "PENDING_TARGET", "COMPLETED", "TERMINATED", "NOT_CHECKED", "CONFIRMED_CASH", "CONTESTED", "SUSPECT",
           "STOCK", "MIXED", "ACQUIRER", "NO_DEAL_FOUND", "TEXT", "KIND_TEXT", "DEALS_PATH", "ET"]
