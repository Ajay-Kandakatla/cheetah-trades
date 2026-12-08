"""📖 Order book (Level 2) — the core: book engine, words, payloads, the fake feed (spec 3.2-3.4, 3.9, 3.10).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"

🔴 OUTSIDE Gajjala's playbook — he reads volume bars, not the book. Ajay chose it anyway.
DISPLAY ONLY: no alert, no gate, no push, no sort reads anything from this module.
UNMEASURED: no study says the book predicts price; nothing here claims it does.
READ-ONLY: this code reads market depth and nothing else. It never sends an order of any kind
(`CLIENT_SENDS_ORDERS` states that fact; the source guards are what keep it true).

What lives here (stdlib only, Python 3.9):

- `Book`: the book rebuilt from IBKR's raw depth operations, on either row reading — `shift` (IB's own
  words: an insert pushes the rows below it down) or `overwrite` (the reading of the client library's own
  dict book). The service runs one as the main book and the other as a shadow, and scores both once a
  second; nobody knows yet which one the live feed follows.
- the per-second numbers (`aggregate`), the heat columns, the downsampler of the history answer.
- `classify_ib_error`: IBKR message code / text -> a state and an action, table-driven and pure.
- every sentence the panel shows about the FEED (the FE types only its own chrome).
- the payload builders: book, status, history, service-down.
- 📖 Book lean (2026-12-08): the best bid / best ask sizes place a size-weighted fair price inside the spread, once a
  second, served as a 60-slot strip on his book only. 🔴 OUTSIDE Gajjala, DISPLAY ONLY, UNMEASURED, nothing stored.
- `DepthProvider` / `DepthSink`, the `fake` provider (deterministic synthetic book + a replay-from-file
  mode), and `make_provider`. The `ibkr` provider lives in the sibling module and is imported lazily, only
  inside `make_provider`'s ibkr branch: importing this module never loads it.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import random
import re
import zlib
import zoneinfo
from array import array
from collections import OrderedDict
from datetime import datetime
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------------------------------------------
# Constants (spec 3.2 — exact names and values)
# ---------------------------------------------------------------------------------------------------------------

PROVIDER_ENV = "DEPTH_PROVIDER"
PROVIDER_FAKE, PROVIDER_IBKR = "fake", "ibkr"
PROVIDERS = (PROVIDER_FAKE, PROVIDER_IBKR)
PROVIDER_DEFAULT = PROVIDER_FAKE

MAX_SYMBOLS_ENV, MAX_SYMBOLS_DEFAULT, MAX_SYMBOLS_HARD = "DEPTH_MAX_SYMBOLS", 3, 60      # IB docs: depth requests min 3, max 60; 309
NUM_ROWS_ENV, NUM_ROWS_DEFAULT, NUM_ROWS_BOUNDS = "DEPTH_NUM_ROWS", 20, (1, 100)         # house bound, not IB's
ROWS_HARD_MAX = 400                                                                      # rows / highest position per side inside apply(): a memory bound only

ROW_RULE_ENV = "DEPTH_ROW_RULE"                                                          # C5
ROW_RULE_SHIFT, ROW_RULE_OVERWRITE = "shift", "overwrite"                                # IB's words / the library's reading
ROW_RULES = (ROW_RULE_SHIFT, ROW_RULE_OVERWRITE)
ROW_RULE_DEFAULT = ROW_RULE_SHIFT

SIDE_ASK, SIDE_BID = 0, 1                                                                # IB: side 0 = ask, 1 = bid
OP_INSERT, OP_UPDATE, OP_DELETE = 0, 1, 2                                                # IB: operation 0 / 1 / 2
IB_RESET_CODE = 317                                                                      # C2: the provider owns it

AGG_LEVELS = 10            # price levels per side in the totals / imbalance
LARGEST_N = 3              # largest resting levels served per side
HEAT_STEP_S = 1            # one column a second
HISTORY_MAX_S = 23_400     # columns kept per symbol (6.5 h)
HISTORY_MAX_COLS = 1_500   # columns in one history answer
FIRST_BOOK_WAIT_S = 5.0    # empty this long after a no-permission message -> no_subscription
LAG_WINDOW_S = 60          # C9c: ticks the served worst loop lag looks back over

STREAM_MIN_INTERVAL_S = 0.25    # ~4 Hz, his number
STREAM_DOWN_INTERVAL_S = 1.0
STREAM_PING_S = 15.0            # C3: a NAMED heartbeat event this often when no book frame went out
STREAM_HB_EVENT = "hb"          # C3
MAX_STREAMS = 6
REV_DOWN = "down"               # C1: the rev of the api-built service-down payload

SERVICE_PORT = 8010
SERVICE_URL_ENV, SERVICE_URL_DEFAULT = "DEPTH_SERVICE_URL", "http://depth:8010"
SERVICE_TIMEOUT_S = 1.5

IB_HOST_ENV, IB_HOST_DEFAULT = "DEPTH_IB_HOST", "host.docker.internal"
IB_PORT_ENV, IB_PORT_LIVE, IB_PORT_PAPER = "DEPTH_IB_PORT", 4001, 4002
IB_CLIENT_ID_ENV, IB_CLIENT_ID_DEFAULT = "DEPTH_IB_CLIENT_ID", 71
IB_CONNECT_TIMEOUT_S = 10.0
IB_MAX_REQ_PER_S = 5
RECONNECT_BACKOFF_S = (1.0, 2.0, 5.0, 10.0, 30.0, 60.0)     # last value repeats; also the task-restart backoff
RECONNECT_STABLE_S = 60.0                                   # up this long -> backoff index back to 0
RESYNC_MIN_S = 30.0                                         # at most one automatic re-subscribe per symbol per this (316, 1101, 1102 only)

CLIENT_SENDS_ORDERS = False                                 # C8: a fact about OUR code; the source guards are what make it true


def _core_rev() -> str:
    """C9d: 8 hex chars, zlib.crc32 of THIS file's own bytes; "unknown" when the file cannot be read."""
    try:
        with open(__file__, "rb") as fh:
            return "%08x" % (zlib.crc32(fh.read()) & 0xFFFFFFFF)
    except Exception:
        return "unknown"


CORE_REV = _core_rev()                                      # C9d

FAKE_SEED = 20261129
FAKE_TICK_S = 0.1
FAKE_BASE_PRICE = 100.0
FAKE_VENUES = ("NSDQ",)                                     # C7: ONE venue. A made-up label; the real codes are whatever IBKR sends
FAKE_REPLAY_ENV = "DEPTH_FAKE_REPLAY_FILE"

SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
ET = zoneinfo.ZoneInfo("America/New_York")
JSON_HEADERS = {"Cache-Control": "no-store, private"}       # licensing: never cached by any hop

# The shape of the synthetic feed only (how busy the demo book looks). Not a level, not a gate, read by nothing else.
_FAKE_SIZE_LOTS = (1, 30)          # resting size = lots x 100 shares
_FAKE_BIG_LOTS = (50, 200)         # the occasional large resting order
_FAKE_BIG_P = 0.02                 # chance a large order appears on a step (when none is resting)
_FAKE_BIG_TTL = (20, 80)           # steps it rests before it is pulled
_FAKE_BIG_ROWS = 5                 # it appears within this many rows of the touch
_FAKE_UPDATES = (1, 3)             # in-place size updates per step
_FAKE_SHIFT_P = 0.05               # chance of a one-tick mid shift on a step

# ---------------------------------------------------------------------------------------------------------------
# States and words (spec 3.2, 3.10)
# ---------------------------------------------------------------------------------------------------------------

STATE_OK = "ok"
STATE_WAITING = "waiting"
STATE_CONNECTING = "connecting"
STATE_NOT_CONNECTED = "not_connected"
STATE_UPSTREAM_DOWN = "upstream_down"
STATE_NO_SUBSCRIPTION = "no_subscription"
STATE_IB_LIMIT = "ib_limit"
STATE_UNKNOWN_SYMBOL = "unknown_symbol"
STATE_HALTED = "halted"
STATE_PACING = "pacing"
STATE_CLIENT_ID = "client_id"
STATE_COMPETING = "competing"
STATE_EVICTED = "evicted"
STATE_NOT_SUBSCRIBED = "not_subscribed"
STATE_SERVICE_DOWN = "service_down"
STATE_ERROR = "error"

STATES = (
    STATE_OK, STATE_WAITING, STATE_CONNECTING, STATE_NOT_CONNECTED, STATE_UPSTREAM_DOWN, STATE_NO_SUBSCRIPTION,
    STATE_IB_LIMIT, STATE_UNKNOWN_SYMBOL, STATE_HALTED, STATE_PACING, STATE_CLIENT_ID, STATE_COMPETING,
    STATE_EVICTED, STATE_NOT_SUBSCRIBED, STATE_SERVICE_DOWN, STATE_ERROR,
)


def limit_words(n: int) -> str:
    """His sentence for n = 3: 'depth limit reached (3 symbols) — oldest dropped'."""
    return f"depth limit reached ({n} symbols) — oldest dropped"


FAKE_BANNER = "FAKE FEED"
HONESTY = (
    "resting orders on lit venues only — about half of US volume trades off-exchange; orders can be pulled "
    "(spoofing); UNMEASURED — no study says the book predicts price"
)
COVERAGE = (
    "only the venues named at the top of this panel are in this book — the ones your IBKR depth packages cover; "
    "other exchanges' books are not shown"
)
PULLED_NOTE = "left the book = cancelled OR traded — the feed does not say which"
SANITY_NOTE = "rows arrived out of price order — this ladder may be wrong"
GATEWAY_READ_ONLY = "not verifiable from here — tick Read-Only API in IB Gateway"
CORE_MISMATCH = "the api and the depth service run different builds of depth.py — deploy api and depth together"
TASK_DEAD = "the depth feed task stopped — restart the depth service"
PROVIDER_PROBLEM = "unknown DEPTH_PROVIDER '{value}' — using the fake feed"
ROW_RULE_PROBLEM = "unknown DEPTH_ROW_RULE '{value}' — using shift"

WORDS: Dict[str, str] = {
    STATE_WAITING: "subscribed — waiting for the first book update",
    STATE_CONNECTING: "connecting to IB Gateway…",
    STATE_NOT_CONNECTED: "not connected — IB Gateway not running",
    STATE_UPSTREAM_DOWN: "IB Gateway is running but has lost its link to IBKR",
    STATE_NO_SUBSCRIPTION: "no depth subscription on the IBKR account",
    STATE_IB_LIMIT: "IBKR refused — its own depth limit is reached",
    STATE_UNKNOWN_SYMBOL: "IBKR does not know this symbol",
    STATE_HALTED: "IBKR halted this book — re-subscribing",
    STATE_PACING: "IBKR pacing limit — slowing down",
    STATE_CLIENT_ID: "IB Gateway refused — the client id is already in use",
    STATE_COMPETING: "IBKR paused market data — another login is using this username",
    STATE_EVICTED: limit_words(MAX_SYMBOLS_DEFAULT),
    STATE_NOT_SUBSCRIBED: "not subscribed",
    STATE_SERVICE_DOWN: "depth service not running",
    STATE_ERROR: "IBKR error",
}


def state_words(state: str, max_symbols: int = MAX_SYMBOLS_DEFAULT) -> Optional[str]:
    """The served sentence for a state: None for ok; the limit sentence on an evicted name; never blank otherwise."""
    if state == STATE_OK:
        return None
    if state == STATE_EVICTED:
        return limit_words(max_symbols)
    return WORDS.get(state) or WORDS[STATE_ERROR]


# ---------------------------------------------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------------------------------------------


class DepthOp(NamedTuple):
    position: int
    operation: int
    side: int
    price: float
    size: float
    mm: str


class Row(NamedTuple):
    price: float
    size: float
    mm: str


def _is_int(x: object) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _finite(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class Book:
    """One symbol's book, rebuilt from the raw operations on one row reading (spec 3.2).

    `shift` (IB's words): a side is a list; insert pushes the rows below down, delete pulls them up.
    `overwrite` (the library's reading): a side is a dict keyed by position; insert and update both replace.
    `trim()` is NEVER called from `apply()`: the manager calls it once a second (C5).
    """

    def __init__(self, symbol: str, num_rows: int = NUM_ROWS_DEFAULT, rule: str = ROW_RULE_DEFAULT) -> None:
        if rule not in ROW_RULES:
            raise ValueError(f"unknown row rule {rule!r}")
        num_rows = int(num_rows)
        if num_rows < 1:
            raise ValueError("num_rows must be >= 1")
        self.symbol = symbol
        self.num_rows = num_rows
        self.rule = rule
        self.seq = 0
        self.as_of: Optional[float] = None
        self.anomalies = 0
        self.max_rows = 0
        self.overflow = 0
        self._sides: Dict[int, Any] = {}
        self._clear()

    # -- storage -------------------------------------------------------------------------------------------
    def _clear(self) -> None:
        if self.rule == ROW_RULE_SHIFT:
            self._sides = {SIDE_ASK: [], SIDE_BID: []}
        else:
            self._sides = {SIDE_ASK: {}, SIDE_BID: {}}

    def _rows(self, side: int) -> List[Row]:
        s = self._sides[side]
        if self.rule == ROW_RULE_SHIFT:
            return list(s)
        return [s[k] for k in sorted(s)]

    @property
    def bids(self) -> List[Row]:
        return self._rows(SIDE_BID)

    @property
    def asks(self) -> List[Row]:
        return self._rows(SIDE_ASK)

    # -- operations ----------------------------------------------------------------------------------------
    def _reject(self) -> bool:
        self.anomalies += 1
        return False

    def apply(self, op: DepthOp, now: float) -> bool:
        try:
            position, operation, side, price, size, mm = op
        except (TypeError, ValueError):
            return self._reject()
        if not _is_int(side) or side not in (SIDE_ASK, SIDE_BID):
            return self._reject()
        if not _is_int(operation) or operation not in (OP_INSERT, OP_UPDATE, OP_DELETE):
            return self._reject()
        if not _is_int(position) or position < 0 or position > ROWS_HARD_MAX:
            return self._reject()
        if operation != OP_DELETE:
            if not _finite(price) or price <= 0:
                return self._reject()
            if not _finite(size) or size < 0:
                return self._reject()
        row = Row(float(price), float(size), mm if isinstance(mm, str) else "") if operation != OP_DELETE else None
        rows = self._sides[side]
        if self.rule == ROW_RULE_SHIFT:
            if operation == OP_INSERT:
                if position <= len(rows):
                    rows.insert(position, row)
                else:
                    rows.append(row)
                    self.anomalies += 1
            elif operation == OP_UPDATE:
                if position < len(rows):
                    rows[position] = row
                elif position == len(rows):
                    rows.append(row)
                else:
                    rows.append(row)
                    self.anomalies += 1
            else:
                if position < len(rows):
                    rows.pop(position)
                else:
                    return self._reject()
            if len(rows) > ROWS_HARD_MAX:
                del rows[ROWS_HARD_MAX:]
        else:
            if operation == OP_DELETE:
                if position in rows:
                    rows.pop(position)
                else:
                    return self._reject()
            else:
                rows[position] = row
        self.seq += 1
        self.as_of = now
        self.max_rows = max(self.max_rows, len(rows))
        return True

    def reset(self, now: float) -> None:
        self._clear()
        self.seq += 1
        self.as_of = now

    def trim(self) -> int:
        """Cut every row at position >= num_rows, both sides. Called once a second by the manager, never by apply()."""
        cut = 0
        for side in (SIDE_ASK, SIDE_BID):
            rows = self._sides[side]
            if self.rule == ROW_RULE_SHIFT:
                if len(rows) > self.num_rows:
                    cut += len(rows) - self.num_rows
                    del rows[self.num_rows:]
            else:
                drop = [k for k in rows if k >= self.num_rows]
                for k in drop:
                    del rows[k]
                cut += len(drop)
        if cut > 0:
            self.overflow += cut
            self.seq += 1
        return cut

    # -- views ---------------------------------------------------------------------------------------------
    def levels(self, side: int) -> List[dict]:
        sizes: Dict[float, float] = {}
        venues: Dict[float, Dict[str, float]] = {}
        for r in self._rows(side):
            if r.size <= 0:
                continue
            p = round(r.price, 6)
            sizes[p] = sizes.get(p, 0.0) + r.size
            v = venues.setdefault(p, {})
            if r.mm:
                v[r.mm] = v.get(r.mm, 0.0) + r.size
        prices = sorted(sizes, reverse=(side == SIDE_BID))
        out: List[dict] = []
        cum = 0.0
        for p in prices:
            cum += sizes[p]
            vs = sorted(venues[p].items(), key=lambda kv: (-kv[1], kv[0]))
            out.append({"price": p, "size": sizes[p], "cum": cum, "venues": [{"mm": m, "size": s} for m, s in vs]})
        return out

    def venues(self) -> List[str]:
        seen = set()
        for side in (SIDE_ASK, SIDE_BID):
            for r in self._rows(side):
                if r.size > 0 and r.mm:
                    seen.add(r.mm)
        return sorted(seen)

    def sane(self) -> bool:
        for side in (SIDE_BID, SIDE_ASK):
            prev: Optional[float] = None
            for r in self._rows(side):
                if r.size <= 0:
                    continue
                if prev is not None:
                    if side == SIDE_BID and r.price > prev:
                        return False
                    if side == SIDE_ASK and r.price < prev:
                        return False
                prev = r.price
        return True


# ---------------------------------------------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------------------------------------------


def norm_symbol(raw: object) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = raw.strip().upper()
    return s if SYMBOL_RE.fullmatch(s) else None


def env_provider(environ=os.environ) -> Tuple[str, Optional[str]]:
    raw = environ.get(PROVIDER_ENV)
    if raw is None or not str(raw).strip():
        return PROVIDER_DEFAULT, None
    v = str(raw).strip().lower()
    if v in PROVIDERS:
        return v, None
    return PROVIDER_FAKE, PROVIDER_PROBLEM.format(value=raw)


def env_row_rule(environ=os.environ) -> Tuple[str, Optional[str]]:
    raw = environ.get(ROW_RULE_ENV)
    if raw is None or not str(raw).strip():
        return ROW_RULE_DEFAULT, None
    v = str(raw).strip().lower()
    if v in ROW_RULES:
        return v, None
    return ROW_RULE_SHIFT, ROW_RULE_PROBLEM.format(value=raw)


def env_int(name: str, default: int, lo: int, hi: int, environ=os.environ) -> int:
    raw = environ.get(name)
    try:
        v = int(str(raw).strip())
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def clean(o):
    """NaN / +-Inf -> None, recursive over dict / list / tuple (a tuple comes back as a list)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def dumps(o) -> str:
    return json.dumps(clean(o), separators=(",", ":"), allow_nan=False)


def et_stamp(epoch: Optional[float]) -> Optional[str]:
    if not _finite(epoch):
        return None
    return datetime.fromtimestamp(float(epoch), ET).strftime("%H:%M:%S") + " ET"


# ---------------------------------------------------------------------------------------------------------------
# Per-second numbers (spec 3.2 aggregate)
# ---------------------------------------------------------------------------------------------------------------


def _largest(levels: List[dict], n: int) -> List[dict]:
    ranked = sorted(enumerate(levels), key=lambda iv: (-iv[1]["size"], iv[0]))      # ties: nearer the touch first
    return [{"price": lv["price"], "size": lv["size"]} for _, lv in ranked[:n]]


def _changes(now: List[dict], before: List[dict], bid: bool) -> Tuple[float, float]:
    """Added / pulled inside the price window BOTH snapshots show (a level that only scrolled out adds nothing)."""
    if not now or not before:
        return 0.0, 0.0
    a = {lv["price"]: lv["size"] for lv in now}
    b = {lv["price"]: lv["size"] for lv in before}
    if bid:
        floor = max(min(a), min(b))
        prices = [p for p in set(a) | set(b) if p >= floor]
    else:
        ceiling = min(max(a), max(b))
        prices = [p for p in set(a) | set(b) if p <= ceiling]
    added = pulled = 0.0
    for p in prices:
        d = a.get(p, 0.0) - b.get(p, 0.0)
        if d > 0:
            added += d
        elif d < 0:
            pulled -= d
    return added, pulled


def aggregate(bids: List[dict], asks: List[dict], prev_bids: Optional[List[dict]], prev_asks: Optional[List[dict]],
              *, levels: int = AGG_LEVELS, largest_n: int = LARGEST_N) -> dict:
    bid_total = float(sum(lv["size"] for lv in bids[:levels]))
    ask_total = float(sum(lv["size"] for lv in asks[:levels]))
    den = bid_total + ask_total
    imb = round(100.0 * (bid_total - ask_total) / den, 1) if den > 0 else None
    if prev_bids is None or prev_asks is None:
        added_bid = pulled_bid = added_ask = pulled_ask = None
    else:
        added_bid, pulled_bid = _changes(bids, prev_bids, True)
        added_ask, pulled_ask = _changes(asks, prev_asks, False)
    return {
        "levels": levels,
        "bid_total": bid_total,
        "ask_total": ask_total,
        "imbalance_pct": imb,
        "largest_bid": _largest(bids, largest_n),
        "largest_ask": _largest(asks, largest_n),
        "added_bid": added_bid,
        "pulled_bid": pulled_bid,
        "added_ask": added_ask,
        "pulled_ask": pulled_ask,
        "note": PULLED_NOTE,
    }


# ---------------------------------------------------------------------------------------------------------------
# Heat columns (spec 3.2)
# ---------------------------------------------------------------------------------------------------------------


class HeatCol(NamedTuple):
    t: int
    bp: array
    bs: array
    ap: array
    as_: array
    seq: int


def heat_column(t: int, bids: List[dict], asks: List[dict], seq: int, prev: Optional[HeatCol]) -> HeatCol:
    """Prices ascending on both sides. Same seq as the previous column -> the SAME arrays are reused."""
    if prev is not None and prev.seq == seq:
        return HeatCol(int(t), prev.bp, prev.bs, prev.ap, prev.as_, seq)
    rb = list(reversed(bids))                          # bids arrive best (highest) first
    return HeatCol(
        int(t),
        array("d", [lv["price"] for lv in rb]),
        array("d", [lv["size"] for lv in rb]),
        array("d", [lv["price"] for lv in asks]),
        array("d", [lv["size"] for lv in asks]),
        seq,
    )


def col_wire(col: HeatCol, dt: int = HEAT_STEP_S) -> dict:
    return {"t": col.t, "dt": dt, "bp": list(col.bp), "bs": list(col.bs), "ap": list(col.ap), "as": list(col.as_)}


def downsample(cols: Sequence[HeatCol], step_s: int) -> List[dict]:
    """Bucket = t // step_s (one epoch grid for every answer); a price's value = the MEAN over the columns in the
    bucket, a column without that price counting 0; t = bucket start, dt = step_s."""
    step = max(1, int(step_s))
    buckets: "OrderedDict[int, list]" = OrderedDict()
    for c in cols:
        k = int(c.t) // step
        acc = buckets.get(k)
        if acc is None:
            acc = [0, {}, {}]
            buckets[k] = acc
        acc[0] += 1
        for p, s in zip(c.bp, c.bs):
            acc[1][p] = acc[1].get(p, 0.0) + s
        for p, s in zip(c.ap, c.as_):
            acc[2][p] = acc[2].get(p, 0.0) + s
    out: List[dict] = []
    for k in sorted(buckets):
        n, b, a = buckets[k]
        bp = sorted(b)
        ap = sorted(a)
        out.append({"t": k * step, "dt": step, "bp": bp, "bs": [b[p] / n for p in bp],
                    "ap": ap, "as": [a[p] / n for p in ap]})
    return out


def pick_step(span_s: int, asked: Optional[int], max_cols: int = HISTORY_MAX_COLS) -> int:
    """The smallest integer >= (asked or 1) with ceil(span_s / step) <= max_cols."""
    try:
        start = int(asked) if asked else 1
    except (TypeError, ValueError):
        start = 1
    start = max(1, start)
    span = max(0, int(math.ceil(span_s))) if _finite(span_s) else 0
    cols = max(1, int(max_cols))
    need = -(-span // cols) if span > 0 else 1
    return max(start, need)


# ---------------------------------------------------------------------------------------------------------------
# 📖 Book lean (spec booklean 3.1-3.2, 2026-12-08) — 🔴 OUTSIDE Gajjala, DISPLAY ONLY, UNMEASURED, nothing stored
# ---------------------------------------------------------------------------------------------------------------

BOOK_LEAN_STRIP_S = 60            # his card: "the last 60 one-second bars". A display length; nothing else reads it
BOOK_LEAN_DP = 4                  # served lean; rounded AFTER the side is decided
BOOK_LEAN_MICRO_DP = 6            # like `mid`
BOOK_LEAN_BUY, BOOK_LEAN_SELL, BOOK_LEAN_EVEN = "buy", "sell", "even"
BOOK_LEAN_SIDES = (BOOK_LEAN_BUY, BOOK_LEAN_SELL, BOOK_LEAN_EVEN)
BOOK_LEAN_WHY_CROSSED, BOOK_LEAN_WHY_LOCKED = "crossed", "locked"
BOOK_LEAN_WHY_ONE_SIDE, BOOK_LEAN_WHY_NO_SIZE, BOOK_LEAN_WHY_GAP = "one_side", "no_size", "gap"
BOOK_LEAN_WHYS = (BOOK_LEAN_WHY_CROSSED, BOOK_LEAN_WHY_LOCKED, BOOK_LEAN_WHY_ONE_SIDE, BOOK_LEAN_WHY_NO_SIZE,
                  BOOK_LEAN_WHY_GAP)
BOOK_LEAN_READ_KEYS = ("bid", "ask", "bid_size", "ask_size", "micro", "lean", "side", "why")
BOOK_LEAN_NOW_KEYS = ("t", "as_of_et") + BOOK_LEAN_READ_KEYS + ("pct", "text", "detail", "title")
BOOK_LEAN_KEYS = ("label", "tag", "step_s", "span_s", "now", "lean", "mark", "whys", "what", "honesty")

BOOK_LEAN_LABEL = "Book lean"
BOOK_LEAN_TAG = "UNMEASURED"
BOOK_LEAN_TEXT_BUY = "🟢 buyers lean"
BOOK_LEAN_TEXT_SELL = "🔴 sellers lean"
BOOK_LEAN_TEXT_EVEN = "⚪ even"
BOOK_LEAN_TEXT_BLANK = "⚪ no reading"
BOOK_LEAN_DETAIL = "best bid {bid_size} vs best ask {ask_size} only"
BOOK_LEAN_TITLE = "{text} · {detail} · fair price {micro}, {pct}% of the way from the bid to the ask · {as_of}"
BOOK_LEAN_TITLE_BLANK = "{text} · {detail} · {as_of}"
BOOK_LEAN_WHY_WORDS: Dict[str, str] = {
    BOOK_LEAN_WHY_CROSSED: "bid is above ask (crossed book)",
    BOOK_LEAN_WHY_LOCKED: "bid equals ask (locked book)",
    BOOK_LEAN_WHY_ONE_SIDE: "no bid or no ask showing",
    BOOK_LEAN_WHY_NO_SIZE: "no size on the best bid or ask",
    BOOK_LEAN_WHY_GAP: "nothing sampled this second",
}
BOOK_LEAN_WHAT = (
    "Book lean: once a second, the shares on the best bid and the best ask place a size-weighted fair price inside the "
    "spread. More on the bid puts it nearer the ask (🟢 buyers); more on the ask, nearer the bid (🔴 sellers); equal sizes "
    "sit at the mid (grey tick). Each bar is the quote standing at that second, so a still book repeats its bar. Best "
    f"prices only: it can point the other way from the Imbalance % above ({AGG_LEVELS} price levels a side), and one small "
    "order can flip it. Shaded slot = no reading (a side was empty, or bid and ask touched or crossed); empty slot = "
    "nothing sampled."
)
BOOK_LEAN_HONESTY = (
    "Book lean reads the best bid and best ask sizes only; resting size can be pulled, and the venues in this book are "
    "a slice of the market. Published studies of this kind of imbalance used large liquid stocks — none we have read "
    "covers thin small-cap books, and nothing here is measured on your names. UNMEASURED. Not advice."
)

_BOOK_LEAN_TEXTS = {BOOK_LEAN_BUY: BOOK_LEAN_TEXT_BUY, BOOK_LEAN_SELL: BOOK_LEAN_TEXT_SELL,
                    BOOK_LEAN_EVEN: BOOK_LEAN_TEXT_EVEN}


class BookLeanCell(NamedTuple):
    t: int
    bid: Optional[float]
    ask: Optional[float]
    bid_size: Optional[float]
    ask_size: Optional[float]
    micro: Optional[float]
    lean: Optional[float]
    side: Optional[str]
    why: Optional[str]


def _book_lean_blank(why: str) -> dict:
    out: Dict[str, Any] = {k: None for k in BOOK_LEAN_READ_KEYS}
    out["why"] = why
    return out


def _book_lean_num(x: object) -> Optional[float]:
    """float(x) when x is a finite number, else None; an int too large for a float (10**400) reads as junk."""
    try:
        return float(x) if _finite(x) else None
    except OverflowError:
        return None


def _book_lean_best(levels: object) -> Tuple[Optional[float], Optional[float], bool]:
    """(price, size, price_ok) of the best level; never raises on junk."""
    if not isinstance(levels, (list, tuple)) or not levels or not isinstance(levels[0], dict):
        return None, None, False
    price, size = _book_lean_num(levels[0].get("price")), _book_lean_num(levels[0].get("size"))
    if price is None or price <= 0:
        return None, None, False
    return price, size, True


def book_lean(bids: List[dict], asks: List[dict]) -> dict:
    """The eight BOOK_LEAN_READ_KEYS from the best bid and best ask (input = `Book.levels`, best first).

    Rules in order: a side missing -> one_side; a best size missing / not above 0 -> no_size; ask below bid ->
    crossed; ask equal to bid -> locked; else the size-weighted fair price (not finite -> no_size, like a sum of
    sizes that is not finite). A blank reading carries None in the
    seven other keys. The side is decided on the two sizes before any rounding; no cut-off beyond the sign.
    """
    bid, bid_size, bid_ok = _book_lean_best(bids)
    ask, ask_size, ask_ok = _book_lean_best(asks)
    if not bid_ok or not ask_ok:
        return _book_lean_blank(BOOK_LEAN_WHY_ONE_SIDE)
    if bid_size is None or ask_size is None or bid_size <= 0 or ask_size <= 0:
        return _book_lean_blank(BOOK_LEAN_WHY_NO_SIZE)
    total = bid_size + ask_size
    if not math.isfinite(total):
        return _book_lean_blank(BOOK_LEAN_WHY_NO_SIZE)
    if ask < bid:
        return _book_lean_blank(BOOK_LEAN_WHY_CROSSED)
    if ask == bid:
        return _book_lean_blank(BOOK_LEAN_WHY_LOCKED)
    if bid_size > ask_size:
        side = BOOK_LEAN_BUY
    elif bid_size < ask_size:
        side = BOOK_LEAN_SELL
    else:
        side = BOOK_LEAN_EVEN
    lean = bid_size / total
    micro = (bid * ask_size + ask * bid_size) / total
    if not math.isfinite(micro):
        return _book_lean_blank(BOOK_LEAN_WHY_NO_SIZE)
    return {"bid": bid, "ask": ask, "bid_size": bid_size, "ask_size": ask_size,
            "micro": round(micro, BOOK_LEAN_MICRO_DP), "lean": round(lean, BOOK_LEAN_DP), "side": side, "why": None}


def book_lean_cell(t: int, bids: List[dict], asks: List[dict]) -> BookLeanCell:
    """One second's reading of the standing book; a still second repeats the reading before it."""
    return BookLeanCell(int(t), **book_lean(bids, asks))


def _book_lean_size(x: float) -> str:
    """A whole number prints as 37,974; anything else with two places (the side is never decided on this)."""
    v = float(x)
    return f"{int(v):,}" if v.is_integer() else f"{v:,.2f}"


def _book_lean_get(reading: object, key: str) -> object:
    if isinstance(reading, dict):
        return reading.get(key)
    return getattr(reading, key, None)


def book_lean_words(reading: dict, as_of: Optional[str]) -> dict:
    """{"pct", "text", "detail", "title"} for one reading (a dict or a BookLeanCell); junk reads as a blank."""
    side = _book_lean_get(reading, "side")
    nums = [_book_lean_get(reading, k) for k in ("bid_size", "ask_size", "micro", "lean")]
    tail = "" if as_of is None else str(as_of)
    nums = [_book_lean_num(n) for n in nums]
    if side in _BOOK_LEAN_TEXTS and all(n is not None for n in nums):
        bid_size, ask_size, micro, lean = nums
        text = _BOOK_LEAN_TEXTS[side]
        detail = BOOK_LEAN_DETAIL.format(bid_size=_book_lean_size(bid_size), ask_size=_book_lean_size(ask_size))
        pct = int(round(100 * float(lean)))
        tmpl = BOOK_LEAN_TITLE if as_of is not None else BOOK_LEAN_TITLE.replace(" · {as_of}", "")
        title = tmpl.format(text=text, detail=detail, micro=f"{float(micro):.4f}", pct=pct, as_of=tail)
        return {"pct": pct, "text": text, "detail": detail, "title": title}
    why = _book_lean_get(reading, "why")
    detail = BOOK_LEAN_WHY_WORDS.get(why if isinstance(why, str) else BOOK_LEAN_WHY_GAP,
                                     BOOK_LEAN_WHY_WORDS[BOOK_LEAN_WHY_GAP])
    tmpl = BOOK_LEAN_TITLE_BLANK if as_of is not None else BOOK_LEAN_TITLE_BLANK.replace(" · {as_of}", "")
    title = tmpl.format(text=BOOK_LEAN_TEXT_BLANK, detail=detail, as_of=tail)
    return {"pct": None, "text": BOOK_LEAN_TEXT_BLANK, "detail": detail, "title": title}


def book_lean_payload(cells: Sequence[BookLeanCell], now: float) -> dict:
    """The served strip: always BOOK_LEAN_KEYS, always BOOK_LEAN_STRIP_S slots, oldest -> newest.

    The end second is the newest cell's second when it is at most HEAT_STEP_S behind the clock (the tick for the
    current second may not have run yet), else the clock's second (a late or dead ticker shows as gap slots, never
    as current). A cell outside the window (older, or ahead of the clock) is never served. `now` is the end slot.
    """
    t_now = int(now)
    end = t_now
    if cells:
        last = cells[-1].t
        if 0 <= t_now - last <= HEAT_STEP_S:
            end = last
    start = end - BOOK_LEAN_STRIP_S + 1
    by_t: Dict[int, BookLeanCell] = {}
    for c in cells:
        if start <= c.t <= end:
            by_t[c.t] = c
    lean: List[Optional[float]] = []
    mark: List[str] = []
    for t in range(start, end + 1):
        c = by_t.get(t)
        if c is None:
            lean.append(None)
            mark.append(BOOK_LEAN_WHY_GAP)
        elif c.side is not None:
            lean.append(c.lean)
            mark.append(c.side)
        else:
            lean.append(None)
            mark.append(c.why if c.why is not None else BOOK_LEAN_WHY_GAP)
    cur = by_t.get(end)
    reading = {k: getattr(cur, k) for k in BOOK_LEAN_READ_KEYS} if cur is not None \
        else _book_lean_blank(BOOK_LEAN_WHY_GAP)
    as_of = et_stamp(end)
    now_slot: Dict[str, Any] = {"t": end, "as_of_et": as_of}
    now_slot.update(reading)
    now_slot.update(book_lean_words(reading, as_of))
    return {
        "label": BOOK_LEAN_LABEL,
        "tag": BOOK_LEAN_TAG,
        "step_s": HEAT_STEP_S,
        "span_s": BOOK_LEAN_STRIP_S,
        "now": now_slot,
        "lean": lean,
        "mark": mark,
        "whys": dict(BOOK_LEAN_WHY_WORDS),
        "what": BOOK_LEAN_WHAT,
        "honesty": BOOK_LEAN_HONESTY,
    }


# ---------------------------------------------------------------------------------------------------------------
# IBKR messages -> state and action (spec 3.4)
# ---------------------------------------------------------------------------------------------------------------

ACT_NONE = "none"
ACT_IGNORE = "ignore"
ACT_NOTE = "note"
ACT_RESUB_SYMBOL = "resubscribe_symbol"
ACT_RESUB_ALL = "resubscribe_all"
ACT_DROP_SYMBOL = "drop_symbol"
ACTIONS = (ACT_NONE, ACT_IGNORE, ACT_NOTE, ACT_RESUB_SYMBOL, ACT_RESUB_ALL, ACT_DROP_SYMBOL)
SCOPE_SYMBOL, SCOPE_CONN = "symbol", "conn"


class IbVerdict(NamedTuple):
    state: Optional[str]      # a STATE_* to set, or None = leave the state alone
    action: str
    scope: str


_CODE_TABLE: Dict[int, IbVerdict] = {}


def _rows(codes: Sequence[int], verdict: IbVerdict) -> None:
    for c in codes:
        _CODE_TABLE[c] = verdict


_rows((100,), IbVerdict(STATE_PACING, ACT_NONE, SCOPE_CONN))
_rows((200,), IbVerdict(STATE_UNKNOWN_SYMBOL, ACT_DROP_SYMBOL, SCOPE_SYMBOL))
_rows((309,), IbVerdict(STATE_IB_LIMIT, ACT_DROP_SYMBOL, SCOPE_SYMBOL))
_rows((316,), IbVerdict(STATE_HALTED, ACT_RESUB_SYMBOL, SCOPE_SYMBOL))
_rows((IB_RESET_CODE,), IbVerdict(None, ACT_NONE, SCOPE_SYMBOL))          # C2: words only; the provider resets via on_reset
_rows((326,), IbVerdict(STATE_CLIENT_ID, ACT_NONE, SCOPE_CONN))
_rows((354, 10090, 10186), IbVerdict(STATE_NO_SUBSCRIPTION, ACT_NONE, SCOPE_SYMBOL))
_rows((10197,), IbVerdict(STATE_COMPETING, ACT_NONE, SCOPE_CONN))
_rows((502, 504, 1300), IbVerdict(STATE_NOT_CONNECTED, ACT_NONE, SCOPE_CONN))
_rows((1100, 2110), IbVerdict(STATE_UPSTREAM_DOWN, ACT_NONE, SCOPE_CONN))
_rows((1101, 1102), IbVerdict(None, ACT_RESUB_ALL, SCOPE_CONN))
_rows((2103, 2104, 2105, 2106, 2108, 2158), IbVerdict(None, ACT_IGNORE, SCOPE_CONN))

NOT_SUBSCRIBED_TEXT = "not subscribed"                                                     # C6: tested FIRST
NOTE_TEXTS = ("market data permissions", "additional subscription", "not supported for this combination")   # C6


def classify_ib_error(code: int, text: str, *, has_symbol: bool = True) -> IbVerdict:
    """Spec 3.4, table-driven and pure. `has_symbol` (default True) picks the scope of the two rows whose scope is
    "symbol if a symbol came with it, else conn" (the note class and anything else)."""
    try:
        c = int(code)
    except (TypeError, ValueError):
        c = -1
    hit = _CODE_TABLE.get(c)
    if hit is not None:
        return hit
    low = (text if isinstance(text, str) else "").lower()
    if NOT_SUBSCRIBED_TEXT in low:
        return IbVerdict(STATE_NO_SUBSCRIPTION, ACT_NONE, SCOPE_SYMBOL)
    scope = SCOPE_SYMBOL if has_symbol else SCOPE_CONN
    if any(p in low for p in NOTE_TEXTS):
        return IbVerdict(None, ACT_NOTE, scope)
    return IbVerdict(STATE_ERROR, ACT_NONE, scope)


# ---------------------------------------------------------------------------------------------------------------
# Payloads (spec 3.9, keys in this order)
# ---------------------------------------------------------------------------------------------------------------


def book_payload(symbol: str, *, state: str, provider: Optional[str], fake: bool, rev: str, book: Optional[Book] = None,
                 num_rows: int = NUM_ROWS_DEFAULT, agg: Optional[dict] = None, lean: Optional[dict] = None,
                 col_seq: int = 0,
                 venues_note: Optional[str] = None, sanity_note: Optional[str] = None, ib_text: Optional[str] = None,
                 text: Optional[str] = None, max_symbols: int = MAX_SYMBOLS_DEFAULT) -> dict:
    """Never a stale book that looks live: levels, agg, book_lean and venues_seen are served ONLY while state == ok."""
    live = state == STATE_OK and book is not None
    bids = book.levels(SIDE_BID) if live else []
    asks = book.levels(SIDE_ASK) if live else []
    best_bid = bids[0]["price"] if bids else None
    best_ask = asks[0]["price"] if asks else None
    mid = spread = spread_pct = crossed = None
    if best_bid is not None and best_ask is not None:
        mid = round((best_bid + best_ask) / 2.0, 6)
        spread = round(best_ask - best_bid, 6)
        spread_pct = round(100.0 * spread / mid, 3) if mid > 0 else None
        crossed = spread <= 0
    as_of = book.as_of if book is not None else None
    return {
        "symbol": symbol,
        "state": state,
        "text": text if text is not None else state_words(state, max_symbols),
        "provider": provider,
        "fake": bool(fake),
        "banner": FAKE_BANNER if fake else None,
        "rev": rev,
        "seq": book.seq if book is not None else 0,
        "as_of_et": et_stamp(as_of) if live else None,
        "stale_as_of_et": None if live else et_stamp(as_of),
        "num_rows": num_rows,
        "bids": bids,
        "asks": asks,
        "best_bid": best_bid,
        "best_ask": best_ask,
        "mid": mid,
        "spread": spread,
        "spread_pct": spread_pct,
        "crossed": crossed,
        "agg": agg if live else None,
        "book_lean": lean if live else None,
        "col_seq": col_seq,
        "venues_seen": book.venues() if live else [],
        "venues_note": venues_note,
        "sanity_note": sanity_note,
        "ib_text": ib_text,
        "honesty": HONESTY,
        "coverage": COVERAGE,
    }


def status_payload(*, provider: str, fake: bool, conn: str, state: str, max_symbols: int, num_rows: int, row_rule: str,
                   symbols: List[dict], evicted: List[str], sanity: dict, tasks: dict, load: dict, info: dict,
                   problem: Optional[str], uptime_s: float, text: Optional[str] = None) -> dict:
    """C8: `client_sends_orders` (a fact about our code) and `gateway_read_only` (a sentence: the Gateway's tick
    cannot be seen from here). There is no boolean claiming the Gateway is read-only."""
    san = {"row_rule": row_rule}
    san.update({k: v for k, v in (sanity or {}).items() if k != "row_rule"})
    return {
        "provider": provider,
        "fake": bool(fake),
        "banner": FAKE_BANNER if fake else None,
        "conn": conn,
        "state": state,
        "text": text if text is not None else state_words(state, max_symbols),
        "client_sends_orders": CLIENT_SENDS_ORDERS,
        "gateway_read_only": GATEWAY_READ_ONLY,
        "max_symbols": max_symbols,
        "num_rows": num_rows,
        "row_rule": row_rule,
        "symbols": list(symbols),
        "evicted": list(evicted),
        "sanity": san,
        "tasks": dict(tasks or {}),
        "load": dict(load or {}),
        "core_rev": CORE_REV,
        "info": dict(info or {}),
        "problem": problem,
        "honesty": HONESTY,
        "uptime_s": uptime_s,
    }


def history_payload(symbol: str, *, state: str, fake: bool, step_s: int, cols: List[dict], col_seq: int,
                    max_symbols: int = MAX_SYMBOLS_DEFAULT) -> dict:
    """`from` / `to` = the first / last served bucket start (None when there are no columns)."""
    return {
        "symbol": symbol,
        "state": state,
        "text": state_words(state, max_symbols),
        "banner": FAKE_BANNER if fake else None,
        "step_s": step_s,
        "from": cols[0]["t"] if cols else None,
        "to": cols[-1]["t"] if cols else None,
        "col_seq": col_seq,
        "cols": list(cols),
    }


def service_down_payload(symbol: Optional[str]) -> dict:
    """What the api serves when the service cannot be reached: the Book key set, rev = REV_DOWN (C1)."""
    return book_payload(symbol, state=STATE_SERVICE_DOWN, provider=None, fake=False, rev=REV_DOWN)


def with_core_check(status: dict, mine: str = CORE_REV) -> dict:
    """C9d, api side: adds api_core_rev and core_match right after core_rev; on a mismatch (or a service too old
    to send core_rev) CORE_MISMATCH is appended to `problem`, never replacing what was there."""
    if not isinstance(status, dict):
        return status
    theirs = status.get("core_rev")
    match = isinstance(theirs, str) and theirs == mine
    out: Dict[str, Any] = {}
    for k, v in status.items():
        out[k] = v
        if k == "core_rev":
            out["api_core_rev"] = mine
            out["core_match"] = match
    if "core_rev" not in status:
        out["api_core_rev"] = mine
        out["core_match"] = match
    if not match:
        prev = out.get("problem")
        out["problem"] = f"{prev}; {CORE_MISMATCH}" if isinstance(prev, str) and prev else CORE_MISMATCH
    return out


# ---------------------------------------------------------------------------------------------------------------
# Provider interface (spec 3.2)
# ---------------------------------------------------------------------------------------------------------------


class DepthSink:
    """Implemented by the service's manager. Callbacks are plain functions: they never await."""

    def on_ops(self, symbol: str, ops: Sequence[DepthOp]) -> None:
        pass

    def on_reset(self, symbol: str) -> None:
        """THE book-reset signal (IBKR 317 through the provider, a replay `reset` line). on_error(317) alone resets nothing (C2)."""

    def on_error(self, symbol: Optional[str], code: int, text: str) -> None:
        pass

    def on_conn(self, up: bool, code: Optional[int] = None, text: str = "") -> None:
        pass


class DepthProvider:
    name: str = ""
    fake: bool = False

    async def run(self, sink: DepthSink) -> None:
        raise NotImplementedError

    async def stop(self) -> None:
        raise NotImplementedError

    async def subscribe(self, symbol: str, num_rows: int, ref_price: Optional[float] = None) -> None:
        raise NotImplementedError

    async def unsubscribe(self, symbol: str) -> None:
        raise NotImplementedError

    def info(self) -> dict:
        return {}


# ---------------------------------------------------------------------------------------------------------------
# The fake provider (spec 3.3)
# ---------------------------------------------------------------------------------------------------------------


class _FakeSym:
    """One symbol of the synthetic feed. Rows are [price index, size, mm], position order (best first)."""

    def __init__(self, symbol: str, seed: int, num_rows: int, ref_price: Optional[float], venues: Sequence[str]) -> None:
        self.rng = random.Random(zlib.crc32(symbol.encode()) ^ seed)          # never hash(): salted per process
        mid = float(ref_price) if _finite(ref_price) and ref_price > 0 else FAKE_BASE_PRICE
        self.tick = 0.01 if mid >= 1.0 else 0.0001
        self.dec = 2 if mid >= 1.0 else 4
        self.num_rows = num_rows
        self.venues = tuple(venues)
        self.big: Optional[Tuple[int, int, int]] = None      # (side, price index, steps left)
        c = int(round(mid / self.tick))
        self.bids: List[list] = [[c - i, self.size(), self.venue()] for i in range(num_rows) if c - i >= 1]
        self.asks: List[list] = [[c + 1 + i, self.size(), self.venue()] for i in range(num_rows)]
        self.pending: Optional[List[DepthOp]] = (
            [self.op(i, OP_INSERT, SIDE_ASK, r) for i, r in enumerate(self.asks)]
            + [self.op(i, OP_INSERT, SIDE_BID, r) for i, r in enumerate(self.bids)]
        )

    def size(self) -> float:
        return float(self.rng.randint(*_FAKE_SIZE_LOTS) * 100)

    def venue(self) -> str:
        if len(self.venues) == 1:
            return self.venues[0]
        return self.venues[self.rng.randrange(len(self.venues))]

    def price(self, idx: int) -> float:
        return round(idx * self.tick, self.dec)

    def op(self, pos: int, operation: int, side: int, row: list, size: Optional[float] = None) -> DepthOp:
        return DepthOp(pos, operation, side, self.price(row[0]), row[1] if size is None else size, row[2])

    def side(self, side: int) -> List[list]:
        return self.asks if side == SIDE_ASK else self.bids

    # one step -> a small batch, each op applied to this model the way IB's words describe it
    def step(self) -> List[DepthOp]:
        if self.pending is not None:
            out, self.pending = self.pending, None
            return out
        rng = self.rng
        ops: List[DepthOp] = []
        if self.big is not None:
            side, idx, left = self.big
            left -= 1
            if left <= 0:
                rows = self.side(side)
                for pos, r in enumerate(rows):
                    if r[0] == idx:
                        r[1] = self.size()
                        ops.append(self.op(pos, OP_UPDATE, side, r))
                        break
                self.big = None
            else:
                self.big = (side, idx, left)
        elif rng.random() < _FAKE_BIG_P:
            side = rng.randrange(2)
            rows = self.side(side)
            if rows:
                pos = rng.randrange(min(_FAKE_BIG_ROWS, len(rows)))
                rows[pos][1] = float(rng.randint(*_FAKE_BIG_LOTS) * 100)
                ops.append(self.op(pos, OP_UPDATE, side, rows[pos]))
                self.big = (side, rows[pos][0], rng.randint(*_FAKE_BIG_TTL))
        for _ in range(rng.randint(*_FAKE_UPDATES)):
            side = rng.randrange(2)
            rows = self.side(side)
            if not rows:
                continue
            pos = rng.randrange(len(rows))
            new = self.size()
            if self.big is not None and self.big[0] == side and self.big[1] == rows[pos][0]:
                continue
            rows[pos][1] = new
            ops.append(self.op(pos, OP_UPDATE, side, rows[pos]))
        if rng.random() < _FAKE_SHIFT_P:
            if rng.randrange(2) == 0:
                ops.extend(self._shift_up())
            else:
                ops.extend(self._shift_down())
        return ops

    def _shift_up(self) -> List[DepthOp]:
        """Mid one tick up: the ask side first (delete the touch, add a row at the end), then a new best bid
        inserted at 0 and the last bid row deleted — never crossed after any single op."""
        if not self.bids or not self.asks:
            return []
        ops: List[DepthOp] = []
        end_idx = self.asks[-1][0] + 1
        gone = self.asks.pop(0)
        ops.append(self.op(0, OP_DELETE, SIDE_ASK, gone, 0.0))
        row = [end_idx, self.size(), self.venue()]
        self.asks.append(row)
        ops.append(self.op(len(self.asks) - 1, OP_INSERT, SIDE_ASK, row))
        row = [self.bids[0][0] + 1, self.size(), self.venue()]
        self.bids.insert(0, row)
        ops.append(self.op(0, OP_INSERT, SIDE_BID, row))
        if len(self.bids) > self.num_rows:
            gone = self.bids.pop()
            ops.append(self.op(len(self.bids), OP_DELETE, SIDE_BID, gone, 0.0))
        return ops

    def _shift_down(self) -> List[DepthOp]:
        if not self.bids or not self.asks or self.bids[0][0] <= 2:
            return []
        ops: List[DepthOp] = []
        end_idx = self.bids[-1][0] - 1
        gone = self.bids.pop(0)
        ops.append(self.op(0, OP_DELETE, SIDE_BID, gone, 0.0))
        if end_idx >= 1:
            row = [end_idx, self.size(), self.venue()]
            self.bids.append(row)
            ops.append(self.op(len(self.bids) - 1, OP_INSERT, SIDE_BID, row))
        row = [self.asks[0][0] - 1, self.size(), self.venue()]
        self.asks.insert(0, row)
        ops.append(self.op(0, OP_INSERT, SIDE_ASK, row))
        if len(self.asks) > self.num_rows:
            gone = self.asks.pop()
            ops.append(self.op(len(self.asks), OP_DELETE, SIDE_ASK, gone, 0.0))
        return ops


def _refuse_constant(c: str):
    raise ValueError(c)


def _parse_replay_line(s: str) -> Optional[tuple]:
    """One JSONL line -> (dt, kind, sym, data) or None when malformed."""
    try:
        obj = json.loads(s, parse_constant=_refuse_constant)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    dt = obj.get("dt", 0)
    if not _finite(dt) or dt < 0:
        return None
    dt = float(dt)
    if "op" in obj:
        sym = norm_symbol(obj.get("sym"))
        op = obj.get("op")
        if sym is None or not isinstance(op, list) or len(op) != 6:
            return None
        pos, operation, side, price, size, mm = op
        if not (_is_int(pos) and _is_int(operation) and _is_int(side)):
            return None
        if not (_finite(price) and _finite(size) and isinstance(mm, str)):
            return None
        return (dt, "op", sym, DepthOp(pos, operation, side, float(price), float(size), mm))
    if "reset" in obj:
        sym = norm_symbol(obj.get("sym"))
        if sym is None or obj.get("reset") is not True:
            return None
        return (dt, "reset", sym, None)
    if "err" in obj:
        raw_sym = obj.get("sym")
        sym = None if raw_sym is None else norm_symbol(raw_sym)
        if raw_sym is not None and sym is None:
            return None
        err = obj.get("err")
        if not isinstance(err, list) or len(err) != 2 or not _is_int(err[0]) or not isinstance(err[1], str):
            return None
        return (dt, "err", sym, (err[0], err[1]))
    if "conn" in obj:
        v = obj.get("conn")
        if v not in ("up", "down"):
            return None
        return (dt, "conn", None, v == "up")
    if obj.get("end") is True:
        return (dt, "end", None, None)                 # a timeline marker: only moves the clock (sets the loop length)
    return None


class FakeDepthProvider(DepthProvider):
    """The deterministic fake feed (synthetic, or a replay of a JSONL file). Always labelled FAKE FEED.

    Tests never call run(): they `bind(sink)` and call step() / replay_until() directly, so no test sleeps.
    run(sink) binds the sink itself.
    """

    name = PROVIDER_FAKE
    fake = True

    def __init__(self, *, seed: int = FAKE_SEED, replay_file: Optional[str] = None, tick_s: float = FAKE_TICK_S,
                 sleep=asyncio.sleep, replay_speed: float = 1.0, replay_loop: bool = True,
                 venues: Sequence[str] = FAKE_VENUES) -> None:
        self._seed = int(seed)
        self._tick_s = float(tick_s)
        self._sleep = sleep
        self._speed = float(replay_speed)
        self._loop = bool(replay_loop)
        self._venues = tuple(v for v in venues if isinstance(v, str) and v) or FAKE_VENUES
        self._sink: Optional[DepthSink] = None
        self._stopping = False
        self._syms: "OrderedDict[str, Any]" = OrderedDict()
        self._step_errors = 0
        self._replay_file = replay_file or None
        self._events: List[tuple] = []
        self._cum: List[float] = []
        self._period = 0.0
        self._next = 0
        self._base = 0.0
        self._loops = 0
        self._bad = 0
        self._skipped = 0
        self._replay_error: Optional[str] = None
        if self._replay_file:
            self._load(self._replay_file)

    # -- replay file -----------------------------------------------------------------------------------------
    def _load(self, path: str) -> None:
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        except Exception as exc:  # noqa: BLE001 — an unreadable file is served as words in info(), never a crash
            self._replay_error = type(exc).__name__
            return
        t = 0.0
        for line in lines:
            s = line.strip()
            if not s:
                continue
            ev = _parse_replay_line(s)
            if ev is None:
                self._bad += 1
                continue
            t += ev[0]
            self._events.append(ev)
            self._cum.append(t)
        self._period = t

    @property
    def replay_mode(self) -> bool:
        return self._replay_file is not None

    # -- interface -------------------------------------------------------------------------------------------
    def bind(self, sink: DepthSink) -> None:
        """Attach the sink without starting the loop (tests, and run() itself)."""
        self._sink = sink

    async def run(self, sink: DepthSink) -> None:
        self._sink = sink
        self._stopping = False
        try:
            sink.on_conn(True)
        except Exception:  # noqa: BLE001
            self._step_errors += 1
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while not self._stopping:
            try:
                if self.replay_mode:
                    self.replay_until((loop.time() - t0) * self._speed)
                else:
                    self.step()
            except Exception:  # noqa: BLE001 — C9b: a bad step never ends the loop
                self._step_errors += 1
            try:
                await self._sleep(self._tick_s)
            except Exception:  # noqa: BLE001
                self._step_errors += 1

    async def stop(self) -> None:
        self._stopping = True

    async def subscribe(self, symbol: str, num_rows: int, ref_price: Optional[float] = None) -> None:
        lo, hi = NUM_ROWS_BOUNDS
        try:
            n = max(lo, min(hi, int(num_rows)))
        except (TypeError, ValueError):
            n = NUM_ROWS_DEFAULT
        if self.replay_mode:
            self._syms[symbol] = n
            return
        st = _FakeSym(symbol, self._seed, n, ref_price, self._venues)
        self._syms[symbol] = st
        sink = self._sink
        if sink is None:
            return                         # no sink yet: the opening book waits for the first step()
        ops = st.step()                    # spec 3.3: on subscribe it emits the opening book
        try:
            if ops:
                sink.on_ops(symbol, ops)
        except Exception:  # noqa: BLE001 — a sink fault is counted, never raised into subscribe
            self._step_errors += 1

    async def unsubscribe(self, symbol: str) -> None:
        self._syms.pop(symbol, None)

    def info(self) -> dict:
        out: Dict[str, Any] = {
            "mode": "replay" if self.replay_mode else "synthetic",
            "seed": self._seed,
            "venues": list(self._venues),
            "symbols": list(self._syms),
            "step_errors": self._step_errors,
        }
        if self.replay_mode:
            out.update({
                "replay_file": os.path.basename(self._replay_file or ""),
                "replay_events": len(self._events),
                "replay_bad_lines": self._bad,
                "replay_skipped": self._skipped,
                "replay_loops": self._loops,
                "replay_error": self._replay_error,
            })
        return out

    # -- driving -----------------------------------------------------------------------------------------------
    def step(self) -> None:
        """ONE deterministic tick for every subscribed symbol -> one sink.on_ops batch per symbol.
        subscribe() delivers the opening book when a sink is bound; otherwise the first step after it does."""
        sink = self._sink
        if sink is None or self.replay_mode:
            return
        for sym, st in list(self._syms.items()):
            ops = st.step()
            if ops:
                sink.on_ops(sym, ops)

    def replay_until(self, t: float) -> None:
        """Replay mode: deliver every event with cumulative dt <= t. Consecutive op lines of one symbol with
        dt == 0 arrive as ONE on_ops batch (one packet)."""
        sink = self._sink
        if sink is None or not self._events:
            return
        buf_sym: Optional[str] = None
        buf: List[DepthOp] = []

        def flush() -> None:
            nonlocal buf_sym, buf
            if buf_sym is not None and buf:
                sink.on_ops(buf_sym, buf)
            buf_sym, buf = None, []

        while True:
            if self._next >= len(self._events):
                if self._loop and self._period > 0:
                    self._base += self._period
                    self._next = 0
                    self._loops += 1
                else:
                    break
            at = self._base + self._cum[self._next]
            if at > t + 1e-9:
                break
            dt, kind, sym, data = self._events[self._next]
            self._next += 1
            if kind == "end":
                continue
            if kind == "conn":
                flush()
                sink.on_conn(bool(data))
                continue
            if sym is not None and sym not in self._syms:
                self._skipped += 1
                continue
            if kind == "op":
                if buf_sym == sym and dt == 0:
                    buf.append(data)
                else:
                    flush()
                    buf_sym, buf = sym, [data]
                continue
            flush()
            if kind == "reset":
                sink.on_reset(sym)
            elif kind == "err":
                sink.on_error(sym, data[0], data[1])
        flush()


# ---------------------------------------------------------------------------------------------------------------
# The factory
# ---------------------------------------------------------------------------------------------------------------


def make_provider(environ=os.environ) -> DepthProvider:
    provider, _problem = env_provider(environ)
    if provider == PROVIDER_IBKR:
        from .depth_ibkr import IbkrDepthProvider          # lazy: importing this module never loads the ibkr one

        return IbkrDepthProvider(
            host=(environ.get(IB_HOST_ENV) or IB_HOST_DEFAULT).strip() or IB_HOST_DEFAULT,
            port=env_int(IB_PORT_ENV, IB_PORT_LIVE, 1, 65535, environ),
            client_id=env_int(IB_CLIENT_ID_ENV, IB_CLIENT_ID_DEFAULT, 0, 2_147_483_647, environ),
        )
    return FakeDepthProvider(replay_file=environ.get(FAKE_REPLAY_ENV) or None)
