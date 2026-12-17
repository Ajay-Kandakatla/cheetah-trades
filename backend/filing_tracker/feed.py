"""📑 Filings tab — the StockTwits @FilingTracker reader (spec `filings` rev 2 §3.2, WP-A).

Ajay 2026-12-16 20:15 ET: "Can you please track all the filings by this channels notification ... add them to a new
tab and track their progress from today in that tab". This module READS the channel and STORES each post; the price
side is `filing_tracker.progress`, the table is `filing_tracker.board`.

- The ONE path to StockTwits is `stocktwits_client.fetch_user_stream` (the default getter). Inside a pytest run with
  no getter handed in, nothing goes out.
- Nothing posted before `FT_FLOOR_EPOCH` (2026-12-16 04:00 ET) is ever stored — "track ... from today".
- Grammar: the planner's measured `parse_check.py` (49 of 49 posts of 12-16 read). A body the grammar cannot read in
  full is kind `other` with its body kept — never a half-filled filing row.
- Symbols are stored in the house dash spelling of TODAY's symbol (`sepa.symbols.for_yahoo(resolve(...))`).
- Watermark + holes: `_walk` has no start cursor and returns ok on a short walk, so the table in `refresh` is what
  keeps "every post" true AND the StockTwits budget bounded. A hole that cannot be filled is recorded in `gaps[]`
  and printed by the tab, never hidden.

Writes ONLY `filing_tracker_posts` and `filing_tracker_state`.
"""
from __future__ import annotations

import html
import logging
import math
import os
import re
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

from sepa.symbols import for_yahoo, resolve
from stocktwits_client import SENTENCE_UNREACHABLE, parse_created_at

log = logging.getLogger("filing_tracker.feed")

# ───────────────────────────────────────────── constants
FT_HANDLE = "FilingTracker"
FT_USER_ID = 9086066
FT_FLOOR_EPOCH = 1797411600          # 2026-12-16 04:00 ET = 09:00 UTC; nothing older is ever stored
FT_FLOOR_DAY = "2026-12-16"
POSTS_COLL = "filing_tracker_posts"
STATE_COLL = "filing_tracker_state"
STATE_ID = "feed"
KINDS = ("insider_buy", "cluster_buy", "insider_sell", "other")

# MINE, transport (none is a trading threshold). Values = short_interest/borrow.py BR_REFRESH_MIN, BR_ERROR_RETRY_MIN,
# BR_KICK_MIN_SEC, BR_STALE_MIN, BR_RETRY_AFTER_SEC, BR_ERROR_STRIKES; a TEST pins the equality (runtime never imports
# borrow).
FT_REFRESH_MIN = 15
FT_ERROR_RETRY_MIN = 5
FT_KICK_MIN_SEC = 60
FT_STALE_MIN = 60
FT_RETRY_AFTER_SEC = 20
FT_GAP_STRIKES = 2
FT_MAX_PAGES = 25                    # runaway guard for a catch-up walk (12-16 needed 2) — HIS CALL #6

ROW_FIELDS = ("msg_id", "posted_at", "posted_epoch", "posted_et", "day_et", "kind", "cluster", "symbol", "symbols",
              "who", "insiders_n", "insiders_noun", "forms_n", "filed_text", "shares", "value_usd", "insider_price",
              "link", "st_price", "st_prices", "body", "parse")

STATE_KEYS = ("status", "reason", "reason_code", "last_try_at", "last_ok_at", "watermark_epoch", "watermark_id",
              "strikes", "gap", "gaps", "new", "seen", "skipped", "pages")

ET_ZONE = "America/New_York"

# ───────────────────────────────────────────── grammar (planner's parse_check.py, verbatim)
SINGLE_RE = re.compile(
    r"^\$(?P<sym>[A-Z][A-Z.\-]{0,5})\s+(?P<who>.+?)\s+(?P<verb>purchased|sold)\s+(?P<shares>\d[\d,]*(?:\.\d+)?[KMB]?)\s+shares?\s+for\s+"
    r"\$(?P<value>\d[\d,]*(?:\.\d+)?[KMB]?)\s+at\s+\$(?P<price>\d[\d,]*(?:\.\d+)?)\s*:")
CLUSTER_RE = re.compile(
    r"^\$(?P<sym>[A-Z][A-Z.\-]{0,5})\s+cluster\s+(?P<side>buy|sell):\s+(?P<n>\d+)\s+(?P<noun>[A-Za-z]+)(?:\s+\((?P<roles>[^)]*)\))?\s+"
    r"(?P<verb>purchased|sold)\s+(?P<shares>\d[\d,]*(?:\.\d+)?[KMB]?)\s+shares?\s+for\s+\$(?P<value>\d[\d,]*(?:\.\d+)?[KMB]?)\s+"
    r"at\s+an\s+average\s+of\s+\$(?P<price>\d[\d,]*(?:\.\d+)?)\s+across\s+(?P<forms>\d+)\s+Form\s+4s?\s+filed\s+(?P<filed>[^:]+?)\s*:")
CASHTAG_RE = re.compile(r"\$([A-Z][A-Z.\-]{0,5})\b")
SYMBOL_SHAPE_RE = re.compile(r"[A-Z][A-Z.\-]{0,5}")   # the cashtag class above, whole-tag (fullmatch) — canon's gate
MULT = {"": 1.0, "K": 1e3, "M": 1e6, "B": 1e9}
_URL_RE = re.compile(r"https?://\S+")


def amount(s) -> Optional[float]:
    """"4,261" / "14.7K" / "1M" / "1.02M" / "$86M" -> a number; anything else None."""
    if not isinstance(s, str):
        return None
    s = s.strip().lstrip("$").replace(",", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMB]?)", s)
    return None if not m else round(float(m.group(1)) * MULT[m.group(2)], 4)


def clean(s) -> str:
    """`html.unescape` + whitespace collapse — BEFORE any match."""
    return " ".join(html.unescape(s if isinstance(s, str) else "").split())


def link_of(msg) -> Optional[str]:
    """First `links[].url`, then body URL, that is https with a hostname and no `@` in the netloc; else None."""
    if not isinstance(msg, dict):
        return None
    cands = [l.get("url") for l in (msg.get("links") or []) if isinstance(l, dict)]
    body = msg.get("body")
    cands += _URL_RE.findall(html.unescape(body if isinstance(body, str) else ""))
    for u in cands:
        if not isinstance(u, str):
            continue
        try:
            p = urlsplit(u)
            host = p.hostname
        except Exception:                                      # noqa: BLE001
            continue
        if p.scheme == "https" and host and "@" not in p.netloc:
            return u
    return None


def canon(sym) -> Optional[str]:
    """The house spelling of today's symbol: `for_yahoo(resolve(tag))` (BRK.B -> BRK-B, SATS -> ECHO); None if empty
    or if the tag is not wholly the cashtag shape (`SYMBOL_SHAPE_RE`: "A/B", "BTC 1", "TOOLONGX" -> None) — such a tag
    would make every later minute fetch fail."""
    if not isinstance(sym, str):
        return None
    s = sym.strip().upper().lstrip("$").rstrip(".-")
    if not s or not SYMBOL_SHAPE_RE.fullmatch(s):
        return None
    out = for_yahoo(resolve(s))
    return out or None


# ───────────────────────────────────────────── time helpers
def _et_zone():
    from zoneinfo import ZoneInfo
    return ZoneInfo(ET_ZONE)


def _utc(now) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _iso(dt: datetime) -> str:
    return _utc(dt).isoformat()


def _parse_iso(iso) -> Optional[datetime]:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except Exception:                                          # noqa: BLE001
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _et_text(epoch, fmt: str = "%Y-%m-%d %H:%M") -> Optional[str]:
    try:
        return datetime.fromtimestamp(float(epoch), timezone.utc).astimezone(_et_zone()).strftime(fmt)
    except Exception:                                          # noqa: BLE001
        return None


def _iso_et_text(iso, fmt: str = "%Y-%m-%d %H:%M") -> Optional[str]:
    t = _parse_iso(iso)
    return None if t is None else t.astimezone(_et_zone()).strftime(fmt)


def _age_sec(iso, now: datetime) -> Optional[float]:
    t = _parse_iso(iso)
    return None if t is None else (_utc(now) - t).total_seconds()


def _num(x) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    x = float(x)
    return x if math.isfinite(x) else None


# ───────────────────────────────────────────── one post
def _price(x) -> Optional[float]:
    """A StockTwits `prices[].price` ("16.30") as a finite float > 0, else None. Never raises."""
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(str(x).strip())
    except Exception:                                          # noqa: BLE001
        return None
    return v if math.isfinite(v) and v > 0 else None


def _symbols(text: str, msg: dict) -> list:
    tags = list(CASHTAG_RE.findall(text))
    tags += [s.get("symbol") for s in (msg.get("symbols") or []) if isinstance(s, dict)]
    out: list = []
    for t in tags:
        c = canon(t)
        if c and c not in out:
            out.append(c)
    return out


def _st_prices(msg: dict) -> dict:
    out: dict = {}
    for p in msg.get("prices") or []:
        if not isinstance(p, dict):
            continue
        sym, px = canon(p.get("symbol")), _price(p.get("price"))
        if sym and px is not None and sym not in out:
            out[sym] = px
    return out


def _filing(text: str) -> Optional[dict]:
    """The filing fields of a body the grammar reads IN FULL, else None (kind `other`)."""
    c = CLUSTER_RE.match(text)
    s = None if c else SINGLE_RE.match(text)
    g = c or s
    if g is None:
        return None
    if c:
        if c["side"] == "buy" and c["verb"] == "purchased":
            kind = "cluster_buy"
        elif c["side"] == "sell" and c["verb"] == "sold":
            kind = "insider_sell"
        else:
            return None                                        # side and verb disagree
    else:
        kind = "insider_buy" if s["verb"] == "purchased" else "insider_sell"
    shares, value, price = amount(g["shares"]), amount(g["value"]), amount(g["price"])
    if shares is None or value is None or price is None:
        return None
    sym = canon(g["sym"])
    if sym is None:
        return None
    out = {"kind": kind, "cluster": bool(c), "symbol": sym, "shares": shares, "value_usd": value,
           "insider_price": price, "parse": "cluster" if c else "single",
           "who": None, "insiders_n": None, "insiders_noun": None, "forms_n": None, "filed_text": None}
    if c:
        out.update(who=clean(c["roles"]) or None if c["roles"] else None, insiders_n=int(c["n"]),
                   insiders_noun=c["noun"], forms_n=int(c["forms"]), filed_text=clean(c["filed"]) or None)
    else:
        out["who"] = clean(s["who"]) or None
    return out


def _author_ok(msg: dict) -> bool:
    u = msg.get("user")
    if not isinstance(u, dict):
        return False
    name = u.get("username")
    if not isinstance(name, str) or name.strip().lower() != FT_HANDLE.lower():
        return False
    uid = u.get("id")
    return uid is None or uid == FT_USER_ID


def parse_post(msg) -> Optional[dict]:
    """One @FilingTracker message -> a row with exactly `ROW_FIELDS`, or None (not a dict, no int id, another
    author, unreadable `created_at`, or posted before the floor)."""
    if not isinstance(msg, dict):
        return None
    mid = msg.get("id")
    if isinstance(mid, bool) or not isinstance(mid, int):
        return None
    if not _author_ok(msg):
        return None
    epoch = parse_created_at(msg.get("created_at")) if isinstance(msg.get("created_at"), str) else None
    if epoch is None or epoch < FT_FLOOR_EPOCH:
        return None
    text = clean(msg.get("body"))
    symbols = _symbols(text, msg)
    st_prices = _st_prices(msg)
    f = _filing(text)
    if f is None:
        f = {"kind": "other", "cluster": False, "symbol": symbols[0] if len(symbols) == 1 else None,
             "shares": None, "value_usd": None, "insider_price": None, "parse": "none", "who": None,
             "insiders_n": None, "insiders_noun": None, "forms_n": None, "filed_text": None}
    if f["symbol"] and f["symbol"] not in symbols:
        symbols.insert(0, f["symbol"])
    at = datetime.fromtimestamp(epoch, timezone.utc)
    et = at.astimezone(_et_zone())
    row = {"msg_id": mid, "posted_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "posted_epoch": float(epoch),
           "posted_et": et.strftime("%Y-%m-%d %H:%M:%S"), "day_et": et.strftime("%Y-%m-%d"),
           "symbols": symbols, "link": link_of(msg), "st_prices": st_prices,
           "st_price": st_prices.get(f["symbol"]) if f["symbol"] else None, "body": text, **f}
    return {k: row.get(k) for k in ROW_FIELDS}


# ───────────────────────────────────────────── storage
def _db():
    try:
        from pymongo import MongoClient
        c = MongoClient(os.environ.get("MONGO_URL", "mongodb://mongo:27017"), serverSelectionTimeoutMS=2000)
        return c.get_database(os.environ.get("MONGO_DB", "cheetah"))
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: no mongo: %s", type(exc).__name__)
        return None


def store(rows, coll, *, now=None) -> dict:
    """Upsert each row by its message id: `$set` ROW_FIELDS only, `$setOnInsert` `first_seen`. A write that raises
    is the caller's to count (refresh wraps every message in its own try)."""
    out = {"new": 0, "seen": 0}
    at = _iso(_utc(now))
    for r in rows or []:
        res = coll.update_one({"_id": r["msg_id"]},
                              {"$set": {k: r.get(k) for k in ROW_FIELDS},
                               "$setOnInsert": {"first_seen": at}}, upsert=True)
        if getattr(res, "upserted_id", None) is not None:
            out["new"] += 1
        else:
            out["seen"] += 1
    return out


def _state_doc(db) -> dict:
    """The state doc, {} when there is none. RAISES when the read fails — `_refresh` must not take a failed read for
    a first run."""
    return dict(db[STATE_COLL].find_one({"_id": STATE_ID}) or {})


def read_state(db=None) -> dict:
    db = db if db is not None else _db()
    if db is None:
        return {}
    try:
        return _state_doc(db)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: state read failed: %s", type(exc).__name__)
        return {}


def _write_state(db, doc: dict) -> None:
    try:
        db[STATE_COLL].replace_one({"_id": STATE_ID}, {"_id": STATE_ID, **{k: doc.get(k) for k in STATE_KEYS}},
                                   upsert=True)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: state write failed: %s", type(exc).__name__)


def is_due(state, now=None) -> bool:
    """No state -> True; a try under `FT_KICK_MIN_SEC` ago -> False; then `FT_REFRESH_MIN` after an ok read,
    `FT_ERROR_RETRY_MIN` after a failed one."""
    if not state:
        return True
    age = _age_sec(state.get("last_try_at"), _utc(now))
    if age is None:
        return True
    if age < FT_KICK_MIN_SEC:
        return False
    wait_min = FT_ERROR_RETRY_MIN if state.get("status") == "failed" else FT_REFRESH_MIN
    return age >= wait_min * 60


def _under_test(seam) -> bool:
    """The `share_basis._under_test` shape: nothing injected inside a pytest run -> no outside call."""
    return seam is None and bool(os.environ.get("PYTEST_CURRENT_TEST"))


def refresh(now=None, *, getter: Optional[Callable[..., dict]] = None, db=None) -> dict:
    """ONE walk of the @FilingTracker stream down to the watermark, store every post, write the verdict. Never
    raises. The watermark / hole table is spec §3.2 [C6]."""
    try:
        return _refresh(now, getter=getter, db=db)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: refresh failed: %s", type(exc).__name__)
        return {"status": "failed", "reason": SENTENCE_UNREACHABLE, "reason_code": "unreachable"}


def _refresh(now, *, getter, db) -> dict:
    if _under_test(getter):
        return {"status": "failed", "reason": "no getter under test"}
    now = _utc(now)
    at = _iso(now)
    db = db if db is not None else _db()
    if db is None:
        return {"status": "failed", "reason": "no database"}
    try:
        prev = _state_doc(db)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: state read failed: %s", type(exc).__name__)
        return {"status": "failed", "reason": "state read failed"}       # no walk, no state write
    if getter is None:
        from stocktwits_client import fetch_user_stream
        getter = fetch_user_stream
    state: dict[str, Any] = {k: prev.get(k) for k in STATE_KEYS}
    state["gaps"] = list(prev.get("gaps") or [])
    state["strikes"] = int(prev.get("strikes") or 0)
    wm_epoch, wm_id = _num(prev.get("watermark_epoch")), prev.get("watermark_id")
    stop = wm_epoch or float(FT_FLOOR_EPOCH)

    try:
        res = getter(FT_HANDLE, max_pages=FT_MAX_PAGES, stop_before_epoch=stop)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: getter raised: %s", type(exc).__name__)
        res = {"ok": False, "reason": SENTENCE_UNREACHABLE, "reason_code": "unreachable", "messages": [], "pages": 0}
    res = res if isinstance(res, dict) else {}
    state["last_try_at"] = at
    if not res.get("ok"):
        state.update(status="failed", reason=res.get("reason") or SENTENCE_UNREACHABLE,
                     reason_code=res.get("reason_code") or "unreachable")
        _write_state(db, state)
        return {**state, "dropped": 0}

    msgs = [m for m in (res.get("messages") or [])]
    pages = int(res.get("pages") or 0)
    coll = db[POSTS_COLL]
    new = seen = skipped = dropped = 0
    timed: list = []                                           # (epoch, id) of messages with a numeric _epoch
    for m in msgs:
        try:
            ep = _num(m.get("_epoch")) if isinstance(m, dict) else None
            if ep is None:
                skipped += 1
                continue
            timed.append((ep, m.get("id")))
            row = parse_post(m)
            if row is None:
                dropped += 1
                continue
            n = store([row], coll, now=now)
            new += n["new"]
            seen += n["seen"]
        except Exception as exc:                               # noqa: BLE001
            skipped += 1
            log.warning("filing_tracker.feed: message skipped: %s", type(exc).__name__)

    state.update(status="ok", reason=None, reason_code="ok", last_ok_at=at, new=new, seen=seen,
                 skipped=skipped, pages=pages)
    if timed:
        reached = any(ep < stop or (wm_id is not None and mid == wm_id) for ep, mid in timed)
        newest = max(timed, key=lambda t: (t[0], t[1] if isinstance(t[1], int) else -1))
        oldest_epoch = min(ep for ep, _ in timed)

        def _move() -> None:
            if wm_epoch is None or newest[0] >= wm_epoch:
                state["watermark_epoch"], state["watermark_id"] = newest[0], newest[1]

        def _hole(why: str) -> None:
            state["gaps"].append({"newer_epoch": oldest_epoch, "older_epoch": stop, "at": at, "why": why})

        if reached:
            _move()
            state.update(strikes=0, gap=None)
        elif pages >= FT_MAX_PAGES:
            _move()
            _hole("cap")
            state.update(strikes=0, gap=None)
        elif state["strikes"] + 1 < FT_GAP_STRIKES:
            state["strikes"] += 1
            state["gap"] = {"newer_epoch": oldest_epoch, "older_epoch": stop, "at": at}
        else:
            _move()
            _hole("short")
            state.update(strikes=0, gap=None)
    _write_state(db, state)
    return {**state, "dropped": dropped}


# ───────────────────────────────────────────── reads for the board / progress pass
def stored_rows(db=None, *, first_day=None, last_day=None, after_epoch=None) -> list:
    """Stored posts, newest first (`posted_epoch` desc, `_id` desc). `first_day` / `last_day` are inclusive bounds on
    `day_et`; `after_epoch` is an exclusive `posted_epoch >` bound. [] on any failure."""
    db = db if db is not None else _db()
    if db is None:
        return []
    q: dict = {}
    day: dict = {}
    if first_day:
        day["$gte"] = str(first_day)
    if last_day:
        day["$lte"] = str(last_day)
    if day:
        q["day_et"] = day
    if after_epoch is not None:
        q["posted_epoch"] = {"$gt": float(after_epoch)}
    try:
        return list(db[POSTS_COLL].find(q).sort([("posted_epoch", -1), ("_id", -1)]))
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: read failed: %s", type(exc).__name__)
        return []


def count_before(day, db=None) -> int:
    """Posts with `day_et < day`; 0 on any failure."""
    db = db if db is not None else _db()
    if db is None:
        return 0
    try:
        return int(db[POSTS_COLL].count_documents({"day_et": {"$lt": str(day)}}))
    except Exception as exc:                                   # noqa: BLE001
        log.warning("filing_tracker.feed: count failed: %s", type(exc).__name__)
        return 0


# ───────────────────────────────────────────── the served poll line
def _gap_texts(state: dict, since_epoch) -> list:
    def keep(g) -> bool:
        if not isinstance(g, dict):
            return False
        if since_epoch is None:
            return True
        ne = _num(g.get("newer_epoch"))
        return ne is not None and ne >= float(since_epoch)

    out = []
    for g in state.get("gaps") or []:
        if keep(g):
            out.append(f"Posts between {_et_text(g.get('older_epoch'))} ET and {_et_text(g.get('newer_epoch'))} ET "
                       "were not fetched — the list has a hole there.")
    g = state.get("gap")
    if keep(g):
        out.append(f"Posts between {_et_text(g.get('older_epoch'))} ET and {_et_text(g.get('newer_epoch'))} ET "
                   "are not fetched yet — the next read tries again.")
    return out


def poll_block(state, now=None, *, refreshing: bool = False, since_epoch=None) -> dict:
    """The poll line the tab prints verbatim (spec §3.2 table) [C13]."""
    state = state or {}
    now = _utc(now)
    last_ok = state.get("last_ok_at")
    last_ok_text = _iso_et_text(last_ok)
    failed = state.get("status") == "failed"
    reason = state.get("reason") if failed else None
    reason_code = state.get("reason_code") if failed else None
    if failed:
        sentence = (reason or SENTENCE_UNREACHABLE).rstrip(".")
        status, stale = "failed", True
        if last_ok_text:
            text = (f"STALE — {sentence}. Last good read {last_ok_text} ET. "
                    "The rows below are the stored ones.")
        else:
            text = f"{sentence}. Nothing read yet."
    elif not last_ok_text:
        status, stale, text = "pending", False, "No read yet — reading StockTwits now."
    else:
        age = _age_sec(last_ok, now)
        if age is not None and age <= FT_STALE_MIN * 60:
            status, stale = "ok", False
            text = f"Read from StockTwits @{FT_HANDLE} · last read {_iso_et_text(last_ok, '%H:%M')} ET"
        elif refreshing:
            status, stale, text = "reading", False, f"Last read {last_ok_text} ET — reading again now."
        else:
            status, stale, text = "stale", True, f"STALE — last read {last_ok_text} ET."
    return {"status": status, "stale": stale, "refreshing": bool(refreshing), "reason": reason,
            "reason_code": reason_code, "last_ok_at": last_ok,
            "last_ok_text": f"{last_ok_text} ET" if last_ok_text else None,
            "gap_texts": _gap_texts(state, since_epoch), "refresh_sec": FT_REFRESH_MIN * 60,
            "retry_after_sec": FT_RETRY_AFTER_SEC if refreshing else None, "text": text}
