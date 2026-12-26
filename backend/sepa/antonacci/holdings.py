"""Antonacci tab: what a fund really holds, from its issuer's own dated list (2026-12-26). EVIDENCE ONLY.

Why (relayed for Ajay, 2026-12-26): "verify actual issuer-dated holdings ... not broad industry labels or guessed
membership ... record source/as-of/publication date and actual ticker membership/weight, and return unknown if
incomplete".

No fetch, no write, no clock. It reads `<dir>/<FUND>.json`, one record a fund, where `<dir>` is the env var `ENV`. Nothing
sets it, so every answer is `unknown`. The files never go in this repo (it is public): a folder inside a git tree or
inside this backend is refused. Nothing here changes `industry_map.json` or who is eligible.

ONE RECORD (`validate`): fund, issuer, source_url (https, on that issuer's own host, and for this fund: `_link_problem`),
source_kind, as_of (the day the holdings are for), published_at (when the issuer put it out; null = it does not say),
read_at (when we read it), stated_count and stated_weight_total (the issuer's own words, null = not given), rows [ticker,
name, weight in percent] and hashes. The three dates are three facts: none stands in for another. A ticker is the issuer's
own spelling, or null. A malformed record is refused whole.

DAYS. The issuers are American, so every day here is a New York day: a moment counts as its New York day (`_ny_day`), and
published_at given as a bare day is that New York day. A list published after it was read is refused: two moments are
compared as moments, a bare day only by the day (the same day is fine: the hour is not known).

COMPLETE is worked out here, never read from the file: as many rows as the issuer says it holds, a weight at or above zero
on every row, no ticker twice. The sum of the weights is served, never judged: no tolerance is set.

`member(fund, ticker, at)`
  member      the exact ticker is in a complete record, with its weight
  not_member  only from a complete record in which no line could be the same stock under another spelling
  unknown     all else. In a partial record a listed ticker is still unknown, with the words "listed (partial record)"
A list published on a later day than `at` is unknown too: nobody could have read it then. A null published_at stays null and
is not guessed. read_at is NOT held against `at`: `at` is a session date, and a list is normally read after it.
`verified` is the only thing a card may read. It needs `member`, a kept issuer FILE (a page read through a summarising
fetch is weaker), and an age inside `MAX_AGE_DAYS`. That limit is Ajay's to set. It is None, so nothing is verified.
"""
from __future__ import annotations

import math
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple, Union
from urllib.parse import unquote, urlsplit

from sepa import split_market_read as MR                 # its strict JSON loader, date readers and content hash
from sepa.split_coverage import ET

ENV = "FUND_HOLDINGS_DIR"                                # the folder of the records; default unset
SCHEMA = "fund_holdings/1"
MAX_AGE_DAYS: Optional[int] = None                       # HIS CALL: how old a list may be. None = nothing is verified

ISSUER_HOSTS: Dict[str, Tuple[str, ...]] = {
    "State Street": ("www.ssga.com",),
    "iShares": ("www.ishares.com",),
    "Global X": ("www.globalxetfs.com", "assets.globalxetfs.com"),
    "Pacer": ("www.paceretfs.com",),
    "First Trust": ("www.ftportfolios.com",),
}
ISSUER_OF: Dict[str, str] = {
    "XBI": "State Street", "XSD": "State Street", "XPH": "State Street", "RWR": "State Street",
    "IYZ": "iShares", "REZ": "iShares", "MLPX": "Global X", "BUG": "Global X", "INDS": "Pacer", "CIBR": "First Trust",
}
TICKER_IN_LINK = ("State Street", "First Trust", "Global X")        # issuers whose links carry the fund's own ticker
KIND_FILE, KIND_PAGE = "issuer_file", "page_read"
KINDS = (KIND_FILE, KIND_PAGE)

MEMBER, NOT_MEMBER, UNKNOWN = "member", "not_member", "unknown"
NOT_VERIFIED_TEXT = "fund holdings not verified"
LISTED_PARTIAL = "listed (partial record)"

R_NO_DIR, R_IN_REPO, R_NO_FILE = "no_folder_set", "folder_in_repo", "no_file"
R_MALFORMED, R_WRONG_FUND, R_FUND, R_ASK = "malformed", "wrong_fund", "fund_not_known", "bad_question"
R_PARTIAL, R_LATER, R_STALE, R_SPELLING, R_NO_TICKER = "partial", "later_than_asked", "stale", "spelling", "no_ticker"
R_NOT_OUT = "published_later_than_asked"
TEXT = {
    R_NO_DIR: "no issuer list on hand", R_IN_REPO: "the list folder is inside the repo: not read",
    R_NO_FILE: "no issuer list on hand", R_MALFORMED: "the list on hand is not usable",
    R_WRONG_FUND: "the list on hand is another fund's", R_FUND: "no issuer known for this fund",
    R_ASK: "ticker or day not usable", R_PARTIAL: "the list on hand is not complete",
    R_LATER: "the list on hand is from a later day", R_STALE: "the list on hand is too old",
    R_NOT_OUT: "the list on hand was not published yet on that day",
    R_SPELLING: "a line is close to this ticker but spelled another way: not matched",
    R_NO_TICKER: "a line has no ticker: it could be this stock",
}

_KEYS = {"schema", "fund", "issuer", "source_url", "source_kind", "as_of", "published_at", "read_at", "stated_count",
         "stated_weight_total", "rows", "source_sha256", "content_sha256"}
_ROW_KEYS = {"ticker", "name", "weight"}
_SHA = re.compile(r"[0-9a-f]{64}")
_FUND = re.compile(r"[A-Z]{1,6}")


class Refused(ValueError):
    """The record is not usable. `problems` lists every reason found."""

    def __init__(self, problems: List[str]):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems[:20]))


class Record(NamedTuple):
    fund: str
    issuer: str
    source_url: str
    source_kind: str
    as_of: date
    published_at: Optional[str]
    read_at: str
    stated_count: Optional[int]
    stated_weight_total: Optional[float]
    rows: Tuple[Tuple[Optional[str], str, Optional[float]], ...]          # (ticker, name, weight %)
    complete: bool
    incomplete_why: Tuple[str, ...]
    weight_sum: Optional[float]                                           # reported, never judged
    no_ticker_n: int
    sha: str


class NotUsable(NamedTuple):
    reason: str
    problems: Tuple[str, ...] = ()


class Answer(NamedTuple):
    state: str                                # member | not_member | unknown
    fund: str
    ticker: str
    reason: Optional[str] = None
    text: str = ""
    listed: Optional[bool] = None             # the exact ticker is a line of the record (None = no usable record)
    weight: Optional[float] = None
    as_of: Optional[str] = None
    age_days: Optional[int] = None            # days from as_of to the day asked: served, judged only by MAX_AGE_DAYS
    published_at: Optional[str] = None
    read_at: Optional[str] = None
    source_url: Optional[str] = None
    source_kind: Optional[str] = None
    complete: bool = False
    verified: bool = False                    # the only field a card may read


# ── the record ───────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x: Any) -> bool:
    """A finite JSON number; never a bool, never a string."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except OverflowError:
        return False


def _on_issuer_host(url: Any, issuer: Any) -> bool:
    if not isinstance(url, str) or not isinstance(issuer, str):
        return False
    try:
        u = urlsplit(url)
        return u.scheme == "https" and u.netloc in ISSUER_HOSTS.get(issuer, ())      # netloc: no user, no port
    except ValueError:
        return False


def _link_problem(url: str, fund: str) -> Optional[str]:
    """Why this link is not this fund's, or None. One issuer runs many funds, so the host alone does not say which. An
    iShares or Pacer link need not carry a ticker: there only another fund of ours by name is caught."""
    u = urlsplit(url)
    asked = _parts(unquote(f"{u.path} {u.query}").upper())                 # a #fragment never reaches the issuer
    other = sorted((set(asked) | set(_parts(unquote(u.fragment).upper()))) & (set(ISSUER_OF) - {fund}))
    if other:
        return f"source_url names another fund: {', '.join(other)}"
    named = asked if ISSUER_OF[fund] == "First Trust" else _parts(unquote(u.path).upper())   # only it asks with ?Ticker=
    if ISSUER_OF[fund] in TICKER_IN_LINK and fund not in named:
        return f"source_url does not name {fund}"
    return None


def _ny_day(x: Any) -> Optional[date]:
    """The New York day of a moment, or a bare day as it is given. None for anything else."""
    m = MR._moment(x)
    try:
        return m.astimezone(ET).date() if m is not None else MR._iso_day(x)
    except OverflowError:                                              # a moment at the very edge of the calendar
        return None


def _published_after_read(pub: Any, read_at: Any) -> bool:
    """Both are readable. Two moments are compared as moments; a bare published day by New York days."""
    p, r = MR._moment(pub), MR._moment(read_at)
    return p > r if p is not None else _ny_day(pub) > _ny_day(read_at)


def _row_problem(r: Any) -> Optional[str]:
    if not isinstance(r, Mapping) or set(r) != _ROW_KEYS:
        return "not {ticker, name, weight}"
    t = r["ticker"]
    if t is not None and (not isinstance(t, str) or t != t.strip().upper() or not re.search(r"[A-Z0-9]", t)):
        return "ticker is not a plain upper-case word or null"
    if not isinstance(r["name"], str) or not (r["name"].strip() or t):
        return "no name and no ticker"
    if r["weight"] is not None and not _num(r["weight"]):
        return "weight is not a finite number or null"
    return None


def validate(doc: Any) -> Record:
    """The checked record, or `Refused` with every problem. Completeness is derived, and an incomplete record is valid."""
    if not isinstance(doc, Mapping) or set(doc) != _KEYS:
        raise Refused([f"the record must hold exactly {sorted(_KEYS)}"])
    bad: List[str] = []
    fund, issuer = doc["fund"], doc["issuer"]
    if doc["schema"] != SCHEMA:
        bad.append("schema")
    if not isinstance(fund, str) or fund not in ISSUER_OF:
        bad.append("fund is not one we have an issuer for")
    elif issuer != ISSUER_OF[fund]:
        bad.append(f"issuer is not {ISSUER_OF[fund]}")
    if not _on_issuer_host(doc["source_url"], issuer):
        bad.append("source_url is not https on the issuer's own host")
    elif isinstance(fund, str) and fund in ISSUER_OF:
        why = _link_problem(doc["source_url"], fund)
        if why:
            bad.append(why)
    if doc["source_kind"] not in KINDS:
        bad.append("source_kind")
    src = doc["source_sha256"]
    if src is not None and not (isinstance(src, str) and _SHA.fullmatch(src)):
        bad.append("source_sha256")
    if doc["source_kind"] == KIND_FILE and src is None:
        bad.append("an issuer file needs source_sha256")
    as_of = MR._iso_day(doc["as_of"])
    read_day = None if MR._moment(doc["read_at"]) is None else _ny_day(doc["read_at"])
    pub = doc["published_at"]
    pub_day = None if pub is None else _ny_day(pub)
    if as_of is None:
        bad.append("as_of is not a day")
    if read_day is None:
        bad.append("read_at is not a moment with a zone")
    if pub is not None and pub_day is None:
        bad.append("published_at is not a day, a moment or null")
    if as_of and pub_day and pub_day < as_of:
        bad.append("published before its own as_of day")
    if as_of and read_day and read_day < as_of:
        bad.append("read before its own as_of day")
    if pub_day and read_day and _published_after_read(pub, doc["read_at"]):
        bad.append("published after it was read")
    count, total = doc["stated_count"], doc["stated_weight_total"]
    if count is not None and not (MR._is_int(count) and count > 0):
        bad.append("stated_count")
    if total is not None and not _num(total):
        bad.append("stated_weight_total")
    rows = doc["rows"]
    if not isinstance(rows, list) or not rows:
        bad.append("no rows")
        rows = []
    for i, r in enumerate(rows):
        why = _row_problem(r)
        if why:
            bad.append(f"row {i}: {why}")
    if bad:
        raise Refused(bad)
    if doc["content_sha256"] != MR.content_sha(doc):
        raise Refused(["content_sha256 does not match"])

    weights = [r["weight"] for r in rows]
    try:
        weight_sum = None if any(w is None for w in weights) else round(math.fsum(weights), 4)
    except OverflowError:
        raise Refused(["the weights do not add up to a finite number"]) from None

    why_not: List[str] = []
    if count is None:
        why_not.append("the issuer's number of holdings is not given")
    elif count != len(rows):
        why_not.append(f"{len(rows)} of {count} holdings")
    if any(w is None for w in weights):
        why_not.append("a weight is missing")
    if any(w is not None and w < 0 for w in weights):
        why_not.append("a weight is below zero")
    tickers = [r["ticker"] for r in rows if r["ticker"] is not None]
    if len(set(tickers)) != len(tickers):
        why_not.append("a ticker is listed twice")
    return Record(fund=fund, issuer=issuer, source_url=doc["source_url"], source_kind=doc["source_kind"], as_of=as_of,
                  published_at=pub, read_at=doc["read_at"], stated_count=count, stated_weight_total=total,
                  rows=tuple((r["ticker"], r["name"], r["weight"]) for r in rows), complete=not why_not,
                  incomplete_why=tuple(why_not), weight_sum=weight_sum,
                  no_ticker_n=len(rows) - len(tickers), sha=doc["content_sha256"])


# ── the file ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _in_repo(folder: Path) -> bool:
    here, d = Path(__file__).resolve().parents[2], folder.resolve()
    return d == here or here in d.parents or any((p / ".git").exists() for p in (d, *d.parents))


def load(fund: str, directory: Optional[str] = None) -> Union[Record, NotUsable]:
    """The record of one fund, or why there is none. Never raises. `directory` None = the env var."""
    folder = directory if directory is not None else os.environ.get(ENV)
    if not folder:
        return NotUsable(R_NO_DIR)
    if not isinstance(fund, str) or not _FUND.fullmatch(fund) or fund not in ISSUER_OF:
        return NotUsable(R_FUND)
    try:
        if _in_repo(Path(folder)):
            return NotUsable(R_IN_REPO)
        path = Path(folder) / f"{fund}.json"
        if not path.is_file():
            return NotUsable(R_NO_FILE)
        rec = validate(MR._loads(path.read_bytes()))
    except Refused as exc:
        return NotUsable(R_MALFORMED, tuple(exc.problems))
    except (OSError, ValueError, TypeError, RecursionError, OverflowError) as exc:
        return NotUsable(R_MALFORMED, (type(exc).__name__,))
    return rec if rec.fund == fund else NotUsable(R_WRONG_FUND, (rec.fund,))


# ── the answer ───────────────────────────────────────────────────────────────────────────────────────────────────
def _parts(ticker: str) -> List[str]:
    return [x for x in re.split(r"[^A-Z0-9]+", ticker) if x]


def _maybe_same(line: str, asked: str) -> bool:
    """Another spelling that could be the same stock or another of its lines (BRK/B or BRKB for BRK.B, "AAA US" for AAA).
    Never a match: it only stops a "not held" answer."""
    a, b = _parts(line), _parts(asked)
    return "".join(a) == "".join(b) or a[0] == b[0]


def answer(record: Union[Record, NotUsable, None], fund: str, ticker: str, at: Any) -> Answer:
    """`member` for one record already read. Pure."""
    f, t = str(fund or "").strip().upper(), str(ticker or "").strip().upper()

    def unknown(reason: str, **kw) -> Answer:
        return Answer(UNKNOWN, f, t, reason=reason, **{"text": TEXT[reason], **kw})

    if not _parts(t) or not isinstance(at, date) or isinstance(at, datetime):
        return unknown(R_ASK)
    if not isinstance(record, Record):
        return unknown(record.reason if isinstance(record, NotUsable) else R_NO_FILE)
    if record.fund != f:
        return unknown(R_WRONG_FUND)
    age = (at - record.as_of).days
    hit = [r for r in record.rows if r[0] == t]
    facts = dict(listed=bool(hit), weight=hit[0][2] if len(hit) == 1 else None, as_of=record.as_of.isoformat(),
                 age_days=age, published_at=record.published_at, read_at=record.read_at, source_url=record.source_url,
                 source_kind=record.source_kind, complete=record.complete)
    if age < 0:
        return unknown(R_LATER, **{**facts, "listed": None, "weight": None})
    if record.published_at is not None and _ny_day(record.published_at) > at:
        return unknown(R_NOT_OUT, **{**facts, "listed": None, "weight": None})
    if MAX_AGE_DAYS is not None and age > MAX_AGE_DAYS:
        return unknown(R_STALE, **facts)
    if not record.complete:
        return unknown(R_PARTIAL, **facts, **({"text": LISTED_PARTIAL} if hit else {}))
    if hit:
        return Answer(MEMBER, f, t, text=f"held by {f}: {hit[0][2]:g}% on {facts['as_of']}", **facts,
                      verified=record.source_kind == KIND_FILE and MAX_AGE_DAYS is not None)
    if any(r[0] is not None and _maybe_same(r[0], t) for r in record.rows):
        return unknown(R_SPELLING, **facts)
    if record.no_ticker_n:
        return unknown(R_NO_TICKER, **facts)
    return Answer(NOT_MEMBER, f, t, text=f"not held by {f} on {facts['as_of']}", **facts)


def card_words(a: Any) -> Tuple[bool, str]:
    """(may a card count it, the words for the opened row). Only a `verified` MEMBER counts; anything else does not."""
    if not isinstance(a, Answer):
        return False, NOT_VERIFIED_TEXT
    if a.verified is True and a.state == MEMBER:
        return True, a.text
    why = "" if a.state != MEMBER else ("; read from a page, not a file" if a.source_kind != KIND_FILE
                                        else "; no age limit is set")
    return False, f"{NOT_VERIFIED_TEXT}: {a.text}{why}" if a.text else NOT_VERIFIED_TEXT


def reader(directory: Optional[str] = None) -> Callable[[str, str, Any], Answer]:
    """`member` that reads each fund's file once, for one build."""
    kept: Dict[str, Union[Record, NotUsable]] = {}

    def member_of(fund: str, ticker: str, at: Any) -> Answer:
        f = str(fund or "").strip().upper()
        if f not in kept:
            kept[f] = load(f, directory)
        return answer(kept[f], f, ticker, at)
    return member_of


def member(fund: str, ticker: str, at: Any, *, directory: Optional[str] = None) -> Answer:
    """Is `ticker` held by `fund` in the issuer's list, asked for the day `at`? See the module text."""
    return reader(directory)(fund, ticker, at)


__all__ = ["ENV", "SCHEMA", "MAX_AGE_DAYS", "ISSUER_HOSTS", "ISSUER_OF", "KIND_FILE", "KIND_PAGE", "MEMBER", "NOT_MEMBER",
           "UNKNOWN", "NOT_VERIFIED_TEXT", "LISTED_PARTIAL", "Refused", "Record", "NotUsable", "Answer", "validate",
           "load", "answer", "card_words", "reader", "member"]
