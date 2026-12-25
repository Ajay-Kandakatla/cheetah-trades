"""One market-wide splits read, kept as ONE validated file (2026-12-25). Reader, validator, loader.

THE RULE. Only this file proves that a day was read for splits (`sepa.split_coverage`). It exists only when every check
below passed; one bad row, page or date refuses the whole read. A stored per-name or per-day split record carries no
reader version, so it proves nothing, whoever wrote it.

THREE STEPS, each usable alone
  read_raw        asks for the pages and writes every body to `<dir>/raw/` BEFORE anything is judged. Bounded in code:
                  the approved range, one page size, at most `MAX_REQUESTS` requests, no retry, no redirect, once per
                  parent folder (the `MARKER` beside `<dir>` is written before the first request). A next link gives its
                  cursor and nothing else: every request goes to the one address `URL`.
  build_from_raw  judges the raw files alone, no request. A refused read can be judged again offline.
  load            judges the finished file again, all of it, and returns a `MarketRead`: evidence, or a named reason.
                  Never raises.

NOTHING LIVE SETS `ENV`: unset = no evidence = blocked. The key never reaches a file, a text or an exception.
Nothing here adjusts a price or knows a trading name.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple
from urllib.parse import quote, quote_plus, unquote

from short_interest import ssr_corp as CORP

ENV = "SPLIT_MARKET_READ"                 # the path of the finished file; default unset
SCHEMA = "split_market_read/1"
READER = "sepa.split_market_read"
READER_VERSION = 2                        # raise it when the reader or a check changes: older files stop being proof
URL = CORP.BASE_URL + CORP.SPLITS_PATH    # the one address ever asked
STATUS_OK = "OK"                          # the only status a served page may carry

APPROVED_GTE = date(2025, 12, 16)         # the one read Ajay approved (2026-12-25)
APPROVED_LTE = date(2026, 12, 24)
PAGE_LIMIT = CORP.CA_PAGE_LIMIT           # 1,000 rows a page
MAX_REQUESTS = CORP.CA_MAX_PAGES          # 5 requests in all

ARTIFACT = "split_market_read.json"
RAW = "raw"
READ_LOG = "read.json"
MARKER = "split_market_read.asked"

NOT_ON_FILE = "market_not_read"
REFUSED = "market_refused"

_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_SHA = re.compile(r"[0-9a-f]{64}")
_VALUE = re.compile(r"(?:[A-Za-z0-9._~+/=:@,-]|%[0-9A-Fa-f]{2})+")          # one value of a link, as it is spelled there
_TICKER = re.compile(r"[A-Za-z0-9]+(?:[./-][A-Za-z0-9]+)*")
_LOG_KEYS = {"schema", "reader", "reader_version", "query", "started_at", "finished_at", "requests", "stopped"}
_DOC_KEYS = {"schema", "reader", "reader_version", "query", "started_at", "finished_at", "pages", "rows", "n_rows",
             "complete", "content_sha256"}
_PAGE_KEYS = {"n", "status", "rows", "request_id", "sha256", "had_next"}


class Refused(Exception):
    """The read or the file is not accepted. `problems` lists every reason found."""

    def __init__(self, problems):
        self.problems: List[str] = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems[:20]) + (f"; and {len(self.problems) - 20} more"
                                                          if len(self.problems) > 20 else ""))


class MarketRead(NamedTuple):
    """The evidence of one file. `ok` False = it proves nothing, `reason` / `text` say why."""
    ok: bool
    reason: Optional[str] = None
    text: Optional[str] = None
    gte: Optional[date] = None
    through: Optional[date] = None        # the last day it proves
    sha: Optional[str] = None
    rows: Mapping[str, Tuple[Tuple[date, float, float], ...]] = {}       # by the shared canon spelling
    conflicts: Mapping[str, Tuple[date, ...]] = {}                       # days one name has two ratios

    def key(self) -> list:
        """What a memo key must hold: it moves with any change of the file or of why it is refused."""
        return [self.ok, self.reason, self.text, str(self.gte), str(self.through), self.sha]


NONE_ON_FILE = MarketRead(False, NOT_ON_FILE, "no market-wide splits read is on file")


# ── small checks ──────────────────────────────────────────────────────────────────────────────────────────────────
def _iso_day(x) -> Optional[date]:
    if not isinstance(x, str) or not _ISO.fullmatch(x):
        return None
    try:
        return date.fromisoformat(x)
    except ValueError:
        return None


def _moment(x) -> Optional[datetime]:
    if not isinstance(x, str):
        return None
    try:
        t = datetime.fromisoformat(x)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _positive(x) -> bool:
    """A JSON number, finite and above zero. A string is never a number here, a bool neither."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        v = float(x)
    except OverflowError:
        return False
    return math.isfinite(v) and v > 0


def _is_int(x, n: Optional[int] = None) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and (n is None or x == n)


def dump(doc) -> bytes:
    """The ONE spelling of a stored document, so one changed byte is a different file."""
    return (json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def content_sha(doc: Mapping[str, Any]) -> str:
    return hashlib.sha256(dump({k: v for k, v in doc.items() if k != "content_sha256"})).hexdigest()


def _loads(data):
    """JSON in which no object gives a name twice (the plain parser silently keeps the last one). Raises ValueError."""
    def once(pairs):
        out = dict(pairs)
        if len(out) != len(pairs):
            raise ValueError("a name is given twice")
        return out
    return json.loads(data, object_pairs_hook=once)


def make_query(gte, lte) -> dict:
    """The one question asked, without the key. Refuses any day outside the approved range."""
    a, b = _iso_day(gte), _iso_day(lte)
    if a is None or b is None or a > b:
        raise Refused("the range is not two dates in order")
    if a < APPROVED_GTE or b > APPROVED_LTE:
        raise Refused(f"the range {gte} .. {lte} is wider than the approved {APPROVED_GTE} .. {APPROVED_LTE}")
    return {"path": CORP.SPLITS_PATH, "execution_date.gte": gte, "execution_date.lte": lte,
            "order": "asc", "sort": "execution_date", "limit": PAGE_LIMIT}


def _query_of(doc: Mapping[str, Any]) -> dict:
    """The stored question, which must be exactly one this reader can ask."""
    q = doc.get("query")
    if not isinstance(q, dict):
        raise Refused("the query is missing")
    if dump(q) != dump(make_query(q.get("execution_date.gte"), q.get("execution_date.lte"))):
        raise Refused("the query is not the one this reader asks")
    return q


def _head_problems(doc: Mapping[str, Any]) -> List[str]:
    out = []
    if doc.get("schema") != SCHEMA:
        out.append("unknown schema")
    if doc.get("reader") != READER or not _is_int(doc.get("reader_version"), READER_VERSION):
        out.append("written by an unknown reader or another version of it")
    a, b = _moment(doc.get("started_at")), _moment(doc.get("finished_at"))
    if a is None or b is None or a > b:
        out.append("the read does not say when it started and finished")
    return out


def row_problems(rows: List[tuple], query: Mapping[str, Any]) -> List[str]:
    """Every reason the rows cannot be trusted. `rows` = [(where, ticker, day, from, to)] in the order served."""
    lo, hi = query["execution_date.gte"], query["execution_date.lte"]
    out: List[str] = []
    seen: Dict[tuple, str] = {}
    last = None
    for where, ticker, day, fr, to in rows:
        bad = []
        if not isinstance(ticker, str) or not ticker.strip():
            bad.append("no ticker")
        elif not _TICKER.fullmatch(ticker):
            bad.append("a ticker that is not one")
        if _iso_day(day) is None:
            bad.append("no real date")
        elif not lo <= day <= hi:
            bad.append("date outside the range")
        else:
            if last is not None and day < last:
                bad.append("date out of order")
            last = day
        if not _positive(fr) or not _positive(to):
            bad.append("no usable ratio")
        if not bad:
            k = (ticker, day, float(fr), float(to))
            if k in seen:
                bad.append(f"the same row as {seen[k]}")
            seen.setdefault(k, where)
        if bad:
            out.append(f"{where}: {', '.join(bad)}")
    if not rows:
        out.append("no split at all in the whole range")
    return out


# ── the raw files → the document ──────────────────────────────────────────────────────────────────────────────────
def _next(body: Mapping[str, Any], n: int) -> Optional[str]:
    """The cursor page `n` gives for the next one, spelled as served; None on the last page (no next_url, or null).
    Raises on any link that is not `URL` with exactly one `cursor` (and at most one `apiKey`, which is dropped)."""
    nxt = body.get("next_url")
    if nxt is None:
        return None
    if not isinstance(nxt, str) or not nxt.startswith(URL + "?"):
        raise Refused(f"page {n}: a next_url that is not the address this reader asks")
    parts = [p.partition("=") for p in nxt[len(URL) + 1:].split("&")]
    if sorted(k for k, _, _ in parts) not in (["cursor"], ["apiKey", "cursor"]) \
            or not all(_VALUE.fullmatch(v) for _, _, v in parts):
        raise Refused(f"page {n}: a next_url that is not exactly one cursor")
    cursor = next(v for k, _, v in parts if k == "cursor")
    if not all("!" <= c <= "~" for c in unquote(cursor)):
        raise Refused(f"page {n}: a next_url whose cursor hides a character")
    return cursor


def _page_url(cursor: Optional[str]) -> str:
    """The address of a page: ours, built here, never the served string. None = the first page."""
    return URL if cursor is None else f"{URL}?cursor={cursor}"


def _read_json(path: Path):
    try:
        return _loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        raise Refused(f"{path.name} is missing or cannot be read") from None


def _raw_page(raw: Path, n: int) -> Tuple[dict, dict]:
    """(meta, body) of one saved page, its hash checked."""
    meta = _read_json(raw / f"page_{n}.meta.json")
    try:
        data = (raw / f"page_{n}.json").read_bytes()
    except OSError:
        raise Refused(f"page {n}: the body is missing") from None
    if not isinstance(meta, dict) or not _is_int(meta.get("n"), n):
        raise Refused(f"page {n}: the note beside it is not its own")
    if meta.get("sha256") != hashlib.sha256(data).hexdigest():
        raise Refused(f"page {n}: the body is not the one that was saved")
    if not _is_int(meta.get("status"), 200):
        raise Refused(f"page {n}: HTTP {meta.get('status')}")
    try:
        body = _loads(data)
    except (ValueError, RecursionError):
        raise Refused(f"page {n}: not JSON, or a name in it is given twice") from None
    rows = body.get("results") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise Refused(f"page {n}: no list of rows")
    if body.get("status") != STATUS_OK:
        raise Refused(f"page {n}: not marked {STATUS_OK}")
    for k, v in body.items():
        if k.lower() in ("error", "errors", "message", "messages"):
            raise Refused(f"page {n}: it carries an error or a message")
        if k.lower().endswith("count") and not _is_int(v, len(rows)):
            raise Refused(f"page {n}: the count it gives is not its number of rows")
    return meta, body


def build_from_raw(folder) -> dict:
    """The finished document from `<folder>/raw/` alone. No request. Raises `Refused` with every bad row listed."""
    raw = Path(folder) / RAW
    log = _read_json(raw / READ_LOG)
    if not isinstance(log, dict) or set(log) != _LOG_KEYS:
        raise Refused("the read's own log is not whole")
    problems = _head_problems(log)
    if log["stopped"] is not None:
        problems.append(f"the read stopped: {log['stopped']}")
    count = log["requests"]
    if not _is_int(count) or not 1 <= count <= MAX_REQUESTS:
        problems.append("the number of requests is not possible")
    if problems:
        raise Refused(problems)
    query = _query_of(log)
    if {p.name for p in raw.glob("page_*")} != {f"page_{n}{x}" for n in range(1, count + 1)
                                                for x in (".json", ".meta.json")}:
        raise Refused("the saved pages are not the pages the log counts")
    pages, rows, cursor, asked = [], [], None, set()
    for n in range(1, count + 1):
        meta, body = _raw_page(raw, n)
        if n > 1 and cursor is None:
            raise Refused(f"page {n}: the page before it was the last one")
        if meta.get("url") != _page_url(cursor):
            raise Refused(f"page {n}: not the page the one before it points to")
        if n > 1 and unquote(cursor) in asked:
            raise Refused(f"page {n}: a repeated cursor")
        if n > 1:
            asked.add(unquote(cursor))
        cursor = _next(body, n)
        rid = body.get("request_id")
        pages.append({"n": n, "status": 200, "rows": len(body["results"]), "sha256": meta["sha256"],
                      "request_id": rid if isinstance(rid, str) else None, "had_next": cursor is not None})
        rows.extend((f"page {n} row {i}", r.get("ticker"), r.get("execution_date"), r.get("split_from"),
                     r.get("split_to")) for i, r in enumerate(body["results"], 1))
    if cursor is not None:
        raise Refused("not complete: the last page read still points to another page")
    problems = row_problems(rows, query)
    if problems:
        raise Refused(problems)
    doc = {"schema": SCHEMA, "reader": READER, "reader_version": READER_VERSION, "query": query,
           "started_at": log["started_at"], "finished_at": log["finished_at"], "pages": pages,
           "rows": [list(r[1:]) for r in rows], "n_rows": len(rows), "complete": True}
    doc["content_sha256"] = content_sha(doc)
    check(doc)
    return doc


def check(doc) -> None:
    """Every rule a finished document must hold. Raises `Refused`."""
    if not isinstance(doc, dict) or set(doc) != _DOC_KEYS:
        raise Refused("not a finished market read")
    problems = _head_problems(doc)
    if doc["complete"] is not True:
        problems.append("not marked complete")
    if problems:
        raise Refused(problems)
    query = _query_of(doc)
    pages, rows = doc["pages"], doc["rows"]
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_REQUESTS:
        raise Refused("the number of pages is not possible")
    for i, p in enumerate(pages, 1):
        if not isinstance(p, dict) or set(p) != _PAGE_KEYS or not _is_int(p["n"], i) or not _is_int(p["status"], 200) \
                or not _is_int(p["rows"]) or p["rows"] < 0 or not isinstance(p["sha256"], str) \
                or not _SHA.fullmatch(p["sha256"]) or not (p["request_id"] is None or isinstance(p["request_id"], str)):
            raise Refused(f"page {i} is not a good page")
        if p["had_next"] is not (i < len(pages)):
            raise Refused(f"page {i}: the pages do not run from the first to the last")
    if not isinstance(rows, list) or not all(isinstance(r, list) and len(r) == 4 for r in rows):
        raise Refused("the rows cannot be read")
    if not _is_int(doc["n_rows"], len(rows)) or sum(p["rows"] for p in pages) != len(rows):
        raise Refused("the row counts do not agree")
    problems = row_problems([(f"row {i}",) + tuple(r) for i, r in enumerate(rows, 1)], query)
    if problems:
        raise Refused(problems)
    if doc["content_sha256"] != content_sha(doc):
        raise Refused("the content is not the one that was hashed")


# ── files ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _write_new(path: Path, data: bytes) -> None:
    """Write a file that must not exist yet, on disk before this returns."""
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def write_artifact(folder, doc: Mapping[str, Any]) -> Path:
    """Put the checked document in place in one move. Refuses to replace one that is there."""
    check(doc)
    path = Path(folder) / ARTIFACT
    if path.exists():
        raise Refused("a finished file is already there: use a new folder")
    tmp = path.with_name(f".{ARTIFACT}.{os.getpid()}.tmp")
    try:
        _write_new(tmp, dump(doc))
        os.replace(str(tmp), str(path))
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def validate(folder) -> Tuple[dict, str]:
    """(document, "written" | "same"): judge the raw files and put the file in place, or compare it with the one there."""
    doc = build_from_raw(folder)
    path = Path(folder) / ARTIFACT
    if path.exists():
        if path.read_bytes() != dump(doc):
            raise Refused("the finished file is not what its raw pages give")
        return doc, "same"
    write_artifact(folder, doc)
    return doc, "written"


# ── the one read ──────────────────────────────────────────────────────────────────────────────────────────────────
def _keyless(data: bytes, key: str) -> Tuple[bytes, bool]:
    """(the body without any key, was it changed). A next_url with one plain apiKey is stored without it and otherwise as
    served; any other link that carries a key is stored as REDACTED, so it can never read as a good one."""
    out = data
    try:
        body = _loads(data)
        nxt = body.get("next_url") if isinstance(body, dict) else None
        if isinstance(nxt, str) and "apikey=" in nxt.lower():
            head, _, query = nxt.partition("?")
            parts = query.split("&")
            keys = [p for p in parts if p.startswith("apiKey=")]
            link = head + "?" + "&".join(p for p in parts if p not in keys)
            if len(keys) != 1 or not _VALUE.fullmatch(keys[0][len("apiKey="):]) or "apikey=" in link.lower():
                link = "REDACTED"
            out = json.dumps(dict(body, next_url=link)).encode("utf-8")
    except (ValueError, RecursionError):                       # refused later whatever it holds: only the key matters here
        out = re.sub(rb"(?i)apikey(=[^&\"\\\s]*)?", b"REDACTED", data)
    for k in {key, quote(key, safe=""), quote_plus(key), json.dumps(key)[1:-1]}:
        out = out.replace(k.encode("utf-8"), b"REDACTED")
    return out, out != data


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _session():
    """A plain session: no retry."""
    import requests
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(max_retries=0))
    return s


def read_raw(folder, gte: str, lte: str, *, approved: bool, key: str, http=None,
             now: Callable[[], str] = _utc) -> dict:
    """Ask for the pages and save each one before it is judged. Returns the log. At most `MAX_REQUESTS` requests, never
    one asked twice. Raises `Refused` before the first request when anything is not in order; a read that fails later
    is logged as stopped (and `build_from_raw` refuses it)."""
    query = make_query(gte, lte)
    if approved is not True:
        raise Refused("not approved: nothing was asked")
    if not isinstance(key, str) or not key.strip():
        raise Refused("no key: nothing was asked")
    folder = Path(folder).resolve()
    if os.path.ismount(folder):                                # the note beside it would not be kept with it
        raise Refused("the folder is a mount itself: use a new folder inside it")
    if any((p / ".git").exists() for p in (folder,) + tuple(folder.parents)):
        raise Refused("the folder is inside a repository: use a research folder outside it")
    if folder.exists() and any(folder.iterdir()):
        raise Refused("the folder is not empty: use a new one")
    raw = folder / RAW
    raw.mkdir(parents=True, exist_ok=True)
    log = {"schema": SCHEMA, "reader": READER, "reader_version": READER_VERSION, "query": query, "started_at": now(),
           "finished_at": None, "requests": 0, "stopped": None}
    try:
        _write_new(folder.parent / MARKER, dump({"started_at": log["started_at"], "query": query,
                                                 "folder": folder.name}))
    except FileExistsError:
        raise Refused(f"already asked once: {MARKER} is beside this folder") from None
    get = (http if http is not None else _session()).get
    url, asked = _page_url(None), set()
    params = {k: v for k, v in query.items() if k != "path"}
    while True:
        n = log["requests"] = log["requests"] + 1
        failed = None
        try:
            r = get(url, params=dict(params, apiKey=key), timeout=CORP.CA_HTTP_TIMEOUT_SEC, allow_redirects=False)
            status, data = r.status_code, r.content
        except Exception as exc:                               # noqa: BLE001  (its text may hold the key)
            failed = type(exc).__name__
        if failed is not None:
            log["stopped"] = f"page {n}: {failed}"
            break
        body, changed = _keyless(data, key)
        _write_new(raw / f"page_{n}.json", body)
        _write_new(raw / f"page_{n}.meta.json",
                   dump({"n": n, "status": status, "url": url, "sha256": hashlib.sha256(body).hexdigest(),
                         "key_removed": changed, "saved_at": now()}))
        try:
            _, page = _raw_page(raw, n)
            cursor = _next(page, n)
        except Refused as exc:
            log["stopped"] = str(exc)
            break
        if cursor is None:
            break
        if unquote(cursor) in asked:
            log["stopped"] = f"page {n}: a repeated cursor"
            break
        if n >= MAX_REQUESTS:
            log["stopped"] = f"page {n}: more pages than the cap of {MAX_REQUESTS} requests"
            break
        asked.add(unquote(cursor))
        url, params = _page_url(cursor), {}
    log["finished_at"] = now()
    _write_new(raw / READ_LOG, dump(log))
    return log


# ── the loader ────────────────────────────────────────────────────────────────────────────────────────────────────
def evidence(doc: Mapping[str, Any]) -> MarketRead:
    """The `MarketRead` of a document `check` accepted. The last day counts only when the read finished after its open."""
    from sepa import split_coverage as SC
    end = SC._moment(doc["finished_at"])
    gte, lte = (_iso_day(doc["query"][f"execution_date.{k}"]) for k in ("gte", "lte"))
    through = min(lte, end.date() if SC._after_open(end) else end.date() - timedelta(days=1))
    if through < gte:
        raise Refused("read before the first day it asks about")
    by: Dict[str, List[Tuple[date, float, float]]] = {}
    for ticker, day, fr, to in doc["rows"]:
        by.setdefault(SC.canon(ticker.replace("/", ".")), []).append((_iso_day(day), float(fr), float(to)))
    clash = {}
    for s, rows in by.items():
        days = {d for i, (d, fr, to) in enumerate(rows) for e, a, b in rows[:i]
                if d == e and not math.isclose(fr / to, a / b, rel_tol=1e-9)}
        if days:
            clash[s] = tuple(sorted(days))
    return MarketRead(True, None, None, gte, through, doc["content_sha256"], {s: tuple(r) for s, r in by.items()},
                      clash)


def load(path) -> MarketRead:
    """The evidence of the file at `path`, everything judged again. Never raises: no file or a bad one = a reason."""
    if not path:
        return NONE_ON_FILE
    try:
        data = Path(path).read_bytes()
        doc = json.loads(data)
        check(doc)
        if dump(doc) != data:
            raise Refused("the file is not spelled as it was written")
        return evidence(doc)
    except Refused as exc:
        why = str(exc)
    except Exception as exc:                                   # noqa: BLE001  (a bad file is a reason, never a pass)
        why = f"the file cannot be read ({type(exc).__name__})"
    return MarketRead(False, REFUSED, f"the market-wide splits read was refused: {why}")


def on_file() -> MarketRead:
    """`load` of the path in `ENV`, read now."""
    return load(os.environ.get(ENV))


__all__ = ["ENV", "SCHEMA", "READER", "READER_VERSION", "URL", "APPROVED_GTE", "APPROVED_LTE", "PAGE_LIMIT", "MAX_REQUESTS",
           "ARTIFACT", "MARKER", "RAW", "READ_LOG", "NOT_ON_FILE", "REFUSED", "NONE_ON_FILE", "Refused", "MarketRead",
           "make_query", "read_raw", "build_from_raw", "validate", "write_artifact", "check", "dump", "content_sha",
           "evidence", "load", "on_file"]
