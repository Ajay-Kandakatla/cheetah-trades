#!/usr/bin/env python3
"""Load run for the api loop isolation fix (spec api-isolation WP-C / §5, 2026-12-29). Synthetic data only.

What it answers: with the same requests, the same synthetic prints and the same fake providers, how long does the api's
event loop stand still, and how many 5-minute bar-close hooks and prints are lost, before and after the fix?

  drive   on the Mac, standard library only: one `docker run --network none` per cell, shuffled, one at a time
  cell    inside that container: one arm x load x scan body x print rate; writes /out/<cell id>.json
  table   on the Mac: prints the evidence tables from those files; a cell that never ran prints NOT RUN, never 0

Arms   before = an untouched export of 51c9ca54 · switch = the branch, API_SCAN_OFFLOAD unset · after = the branch,
       API_SCAN_OFFLOAD=thread. The three arms run THIS file and the same fakes.
Real   main.app (lifespan off), the three routes, live_feed.massive_ws_consumer, QuoteCache, live_hub.run and its bar
       clock, the scan code. The print server and the http clients are separate processes.
Faked  every Mongo client, every provider call, the broker's order functions, the hub's clock (a fixed trading day), and
       the hub's three consumers on_bar_close / on_print / on_new_aplus. All of them COUNT.
Never  a provider key, a real Mongo, an address outside loopback, a port this run did not open, or a real order.

What it cannot show: real Mongo and provider times, the open's true print rate, other blocking routes, host sleep.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import importlib
import importlib.util
import json
import math
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from functools import wraps
from types import SimpleNamespace
from typing import Callable, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SELF = os.path.abspath(__file__)

# ── the plan (spec §5) ──────────────────────────────────────────────────────────────────────────────────────────────
IMAGE = "cheetah-api:latest"
CONTAINER = "api-iso-load"
ARMS = ("before", "switch", "after")
ARM_DIR = {"before": "before", "switch": "after", "after": "after"}      # switch and after are the same code
LOADS = ("none", "cron", "mixed")
BODIES = ("real", "sleep", "cpu", "mongo")
RATE = 250                                    # prints/s measured 2026-12-29
RATES = (RATE, 3 * RATE, 2831)                # 1x, 3x, and the highest rate the spec's prototype ran
STUB_SEC = {"sleep": 38.3, "cpu": 16.1, "mongo": 16.1}    # longest R1+R2 freeze; longest R1 alone (both measured)
BURSTS = (5.0, 35.0)                          # the crons fire here, seconds into the window
POLL_AFTER_SEC = 2.0                          # one plain poll of each board, this long after its cron
CLICK_AFTER_SEC = 1.0                         # MINE: the Scan buttons and sort clicks of `mixed`, after the crons
BOUNDARY_SEC = 10                             # a bar boundary every 10 s instead of 300; the lateness limit is unchanged
SECS = 60.0
DRAIN_MAX_SEC = 240.0                         # MINE: how long past `secs` a cell waits for its last answer
CELL_MAX_SEC = SECS + DRAIN_MAX_SEC + 300.0   # MINE: `drive` gives a container up after this
CRON_LIMIT_SEC = {"R1": 120.0, "R2": 90.0}    # = curl -m in crontab:125,126,150 and :104-108 (a test reads the file)
ORDER_FUNCS = ("submit_bracket", "submit_stop", "replace_order", "cancel_order", "close_position",
               "submit_option_order", "submit_option_spread")
BROKER_MODS = ("trading.broker_alpaca", "trading.broker_sim")
BASE_SHA = "51c9ca54"

# ── the synthetic world (sizes from the live board: 11 and 7 snapshot chunks of 250) ────────────────────────────────
N_SYMBOLS = 2600
N_MEMBERS = 1700
N_BARS = 502
N_TRACKED = 60
BATCH_BYTES = 16 * 1024 * 1024                # one Mongo cursor batch
WIRE_SEC = 0.05                               # MINE: network wait per 16 MB batch, lock released
SNAP_CHUNK_SEC = 1.0 / 11                     # MINE: an 11-chunk snapshot waits 1 s, as in the prototype
CLOCK_START = datetime(2026, 12, 29, 13, 0, 3, tzinfo=ET)                 # a trading day, regular hours
LAST_BAR = datetime(2026, 12, 28)
SNAP_CHUNK = 250


def cell_id(arm: str, load: str, body: str, rate: int, run: int) -> str:
    return f"{arm}.{load}.{body}.{rate}.r{run}"


def plan_core() -> list:
    """The 45 cells of plan `core`, in a fixed order; `drive` shuffles them."""
    out = [(a, ld, "real", RATE, r) for ld in LOADS for a in ARMS for r in (1, 2, 3)]
    out += [(a, "mixed", "real", rt, r) for rt in RATES[1:] for a in ("before", "after") for r in (1, 2, 3)]
    out += [(a, "cron", b, RATE, 1) for b in ("sleep", "cpu", "mongo") for a in ("before", "after")]
    return out


def requests_for(load: str, secs: float, bursts=BURSTS) -> list:
    """What the clients send: [{at, route, kind, path, limit, gzip}]. The urls are the crontab's and the pages' own."""
    if load == "none":
        return []
    r1, r2, r3 = "/supply-demand/hot-pullback", "/supply-demand/premarket-entry", "/rotation/hottest"
    page = DRAIN_MAX_SEC
    out = []
    for t in bursts:
        if t >= secs:
            continue
        out.append(dict(at=t, route="R1", kind="cron", path=r1 + "?universe=full&force=true&record=true",
                        limit=CRON_LIMIT_SEC["R1"], gzip=False))
        out.append(dict(at=t, route="R2", kind="cron", limit=CRON_LIMIT_SEC["R2"], gzip=False,
                        path=r2 + "?pass=session&universe=full&force=true&record=true"))
        out += [dict(at=t + POLL_AFTER_SEC, route=n, kind="poll", path=p, limit=page, gzip=True)
                for n, p in (("R1", r1), ("R2", r2))]
        if load == "mixed":
            out += [dict(at=t + CLICK_AFTER_SEC, route="R1", kind="scan", path=r1 + "?force=true", limit=page,
                         gzip=True) for _ in range(3)]
            out += [dict(at=t + CLICK_AFTER_SEC, route="R3", kind="sort", path=f"{r3}?sort={s}&dir=desc", limit=page,
                         gzip=True) for s in ("rel_5d", "rel_1d", "rel_21d", "sales_yoy", "net_margin")]
    return sorted(out, key=lambda r: r["at"])


BODY_REQUESTS = (                             # asked one by one with every clock frozen: their bytes must match across arms
    ("R1 forced", "/supply-demand/hot-pullback?universe=full&force=true&record=true"),
    ("R1 poll", "/supply-demand/hot-pullback?universe=full"),
    ("R2 session", "/supply-demand/premarket-entry?pass=session&universe=full&force=true&record=true"),
    ("R2 premarket", "/supply-demand/premarket-entry?pass=premarket&universe=full&force=true"),
    ("R2 unknown pass", "/supply-demand/premarket-entry?pass=nope"),
    ("R3 default", "/rotation/hottest"),
    ("R3 two keys", "/rotation/hottest?sort=net_margin&dir=asc&then_by=rel_5d:desc"),
)


# ── counting, pure ──────────────────────────────────────────────────────────────────────────────────────────────────
def fill_stall(drift_ms: float, step_ms: float) -> list:
    """A sleep that woke `drift_ms` late hid every tick that should have run meanwhile: count each of them."""
    out = [drift_ms]
    d = drift_ms - step_ms
    while d > 0:
        out.append(d)
        d -= step_ms
    return out


def quad(vals: list, pctl: Callable) -> Optional[dict]:
    """{n, p50, p95, p99, max}, or None when nothing was measured (never 0)."""
    if not vals:
        return None
    v = sorted(vals)
    return dict(n=len(v), max=round(v[-1], 2), **{f"p{q}": round(pctl(v, q), 2) for q in (50, 95, 99)})


def id_counts(first: int, last: int, seen: list) -> dict:
    """Prints `first`..`last` were due in the window. `seen` = every id that was handled, repeats included."""
    c = Counter(i for i in seen if first <= i <= last)
    sent = max(0, last - first + 1)
    return {"sent": sent, "handled": len(c), "missing": sent - len(c), "duplicated": sum(c.values()) - len(c)}


class HookBook:
    """Bar-close hooks: what the hub's own clock says was due against what `on_bar_close` really received.

    A hook is filed under the newest boundary at or before the hub time it carries. The hub hands a boundary at most
    BAR_CLOCK_LATE_MAX_SEC late, so with boundaries further apart than that the filing is exact."""

    def __init__(self, cadence: int, offset: float):
        self.cadence, self.offset = int(cadence), float(offset)
        self.calls: list = []                                  # (boundary, seconds late)

    def _secs(self, t: datetime) -> float:
        return (t - t.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds()

    def on_bar_close(self, now_et: datetime) -> None:
        s = self._secs(now_et)
        b = int((s - self.offset) // self.cadence) * self.cadence + self.offset
        self.calls.append((b, s - b))

    def counts(self, start: datetime, end: datetime) -> dict:
        a, z = self._secs(start), self._secs(end)
        k = int((a - self.offset) // self.cadence) + 1
        due = []
        while k * self.cadence + self.offset <= z:
            due.append(k * self.cadence + self.offset)
            k += 1
        got = Counter(b for b, _ in list(self.calls) if b in set(due))
        late = [x for b, x in list(self.calls) if b in got]
        return {"expected": len(due), "handed": len(got), "missing": len(due) - len(got),
                "duplicated": sum(got.values()) - len(got), "late_max_s": round(max(late), 2) if late else None}


class OrderGuard:
    """Wraps every public function of both broker modules. An order function is counted and REFUSED: the real one never
    runs. Any other is counted by (function, calling module) and passed through."""

    def __init__(self):
        self.orders: list = []
        self.paths: Counter = Counter()
        self._undo: list = []

    def install(self, modules) -> "OrderGuard":
        for mod in modules:
            short = mod.__name__.rsplit(".", 1)[-1]
            for name, fn in list(vars(mod).items()):
                if name.startswith("_") or not callable(fn) or isinstance(fn, type) \
                        or getattr(fn, "__module__", None) != mod.__name__:
                    continue
                setattr(mod, name, self._wrap(short, name, fn))
                self._undo.append((mod, name, fn))
        return self

    def _wrap(self, short: str, name: str, fn: Callable) -> Callable:
        @wraps(fn)
        def seen(*a, **k):
            caller = sys._getframe(1).f_globals.get("__name__", "?")
            self.paths[(f"{short}.{name}", caller)] += 1
            if name in ORDER_FUNCS:
                self.orders.append(f"{short}.{name} from {caller}")
                raise RuntimeError(f"api_isolation_load: {short}.{name} is refused in a load run")
            return fn(*a, **k)
        return seen

    def reset(self) -> None:
        self.orders.clear()
        self.paths.clear()

    def uninstall(self) -> None:
        for mod, name, fn in reversed(self._undo):
            setattr(mod, name, fn)
        self._undo.clear()


class Runs:
    """How often each scan really ran, how long it took, and how many ran at once."""

    def __init__(self):
        self._lock = threading.Lock()
        self.live = 0
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.done, self.peak = [], self.live

    def wrap(self, name: str, pick: Callable) -> Callable:
        """`pick()` returns the function to run now, so a stub can replace the real scan after the warm-up."""
        def scan(*a, **k):
            with self._lock:
                self.live += 1
                self.peak = max(self.peak, self.live)
            t = time.perf_counter()
            try:
                return pick()(*a, **k)
            finally:
                with self._lock:
                    self.live -= 1
                    self.done.append((name, time.perf_counter() - t))
        return scan


# ── the wall around the run ─────────────────────────────────────────────────────────────────────────────────────────
class NetGuard:
    """Python sockets may reach loopback ports this run opened, nothing else. The container also has no network."""

    def __init__(self):
        self.ports: set = set()
        self.blocked: Counter = Counter()

    def install(self) -> "NetGuard":
        import socket
        real_connect, real_ex, real_gai = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

        def ok(addr) -> bool:
            return isinstance(addr, tuple) and str(addr[0]) in ("127.0.0.1", "::1") and addr[1] in self.ports

        def connect(sock, addr):
            if ok(addr):
                return real_connect(sock, addr)
            self.blocked[str(addr[0] if isinstance(addr, tuple) else addr)] += 1
            raise OSError("api_isolation_load: outside address blocked")

        def connect_ex(sock, addr):
            if ok(addr):
                return real_ex(sock, addr)
            self.blocked[str(addr[0] if isinstance(addr, tuple) else addr)] += 1
            return 111

        def getaddrinfo(host, *a, **k):
            if host in (None, "", "127.0.0.1", "::1", "localhost"):
                return real_gai(host, *a, **k)
            self.blocked[str(host)] += 1
            raise socket.gaierror("api_isolation_load: outside name blocked")

        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo
        return self


def clean_env(env, arm: str) -> None:
    """No real credential, no real database, no second broker, the arm's own switch."""
    for k in list(env):
        if re.search(r"KEY|SECRET|TOKEN|PASSWORD|MONGO|ALPACA|TWILIO|VAPID", k.upper()):
            del env[k]
    env.update(MASSIVE_API_KEY_STOCKS="synthetic", MONGO_URL="mongodb://127.0.0.1:1", MONGO_DB="api_isolation_load",
               TRADING_BROKER="sim", FINNHUB_POLLER_ENABLED="false")
    for k in ("API_SCAN_OFFLOAD", "OBS_LOOP_METRICS", "MASSIVE_WS_ENABLED", "CHEETAH_ENV", "CHEETAH_IGNORE_HOLIDAY",
              "SEPA_UNIVERSE", "SEPA_UNIVERSE_FILE", "SEPA_UNIVERSE_MODE"):
        env.pop(k, None)
    if arm == "after":
        env["API_SCAN_OFFLOAD"] = "thread"


def has_route_out() -> Optional[str]:
    """Why this is not a `--network none` container, or None."""
    try:
        with open("/proc/net/route") as f:
            rows = [ln for ln in f.read().splitlines()[1:] if ln.strip()]
    except OSError:
        return "not a Linux container (no /proc/net/route)"
    return f"{len(rows)} network route(s) out" if rows else None


# ── the fake Mongo: reads come back as real BSON, decoded in 16 MB batches like the real driver ─────────────────────
def match(doc: dict, q: Optional[dict]) -> bool:
    for k, want in (q or {}).items():
        if k in ("$and", "$or"):
            if not (all if k == "$and" else any)(match(doc, x) for x in want):
                return False
            continue
        have = doc
        for part in k.split("."):
            have = have.get(part) if isinstance(have, dict) else None
        if not isinstance(want, dict) or not any(str(o).startswith("$") for o in want):
            if have != want:
                return False
            continue
        for op, x in want.items():
            try:
                good = {"$in": lambda: have in x, "$nin": lambda: have not in x, "$ne": lambda: have != x,
                        "$exists": lambda: (have is not None) == bool(x), "$gte": lambda: have >= x,
                        "$gt": lambda: have > x, "$lte": lambda: have <= x, "$lt": lambda: have < x}[op]()
            except (KeyError, TypeError):
                return False
            if not good:
                return False
    return True


class Cursor:
    def __init__(self, it):
        self._it = it

    def __iter__(self):
        return self._it

    def __next__(self):
        return next(self._it)

    def _same(self, *a, **k):
        return self

    batch_size = hint = max_time_ms = close = _same

    def limit(self, n):
        rows, it = [], self._it
        while n and len(rows) < n:
            try:
                rows.append(next(it))
            except StopIteration:
                break
        return Cursor(iter(rows)) if n else self

    def sort(self, key, direction=1):
        keys = [(key, direction)] if isinstance(key, str) else list(key)
        rows = list(self._it)
        for k, d in reversed(keys):
            rows.sort(key=lambda r: (r.get(k) is not None, str(r.get(k))), reverse=d < 0)
        return Cursor(iter(rows))


class FakeColl:
    def __init__(self, db, name: str):
        self.database, self.name = db, name
        self.key, self.raw, self.at = "_id", [], {}

    def load(self, key: str, docs) -> None:
        import bson
        self.key = key
        for d in docs:
            self.at.setdefault(d.get(key), []).append(len(self.raw))
            self.raw.append(bson.encode(d))

    def _picks(self, q) -> list:
        w = (q or {}).get(self.key)
        if isinstance(w, str):
            return self.at.get(w, [])
        if isinstance(w, dict) and isinstance(w.get("$in"), (list, tuple, set)):
            return sorted(i for s in set(w["$in"]) for i in self.at.get(s, []))
        return list(range(len(self.raw)))

    def _rows(self, q):
        import bson
        size, part = 0, []

        def decode():
            time.sleep(WIRE_SEC * size / BATCH_BYTES)                      # the wire: the Python lock is free
            return bson.decode_all(b"".join(part))                        # one cursor batch: C code, the lock is held
        for i in self._picks(q):
            part.append(self.raw[i])
            size += len(self.raw[i])
            if size >= BATCH_BYTES:
                yield from (d for d in decode() if match(d, q))
                size, part = 0, []
        if part:
            yield from (d for d in decode() if match(d, q))

    def find(self, q=None, *a, **k):
        self.database.reads[self.name] += 1
        return Cursor(self._rows(q))

    def find_one(self, q=None, *a, sort=None, **k):
        q = q if isinstance(q, dict) or q is None else {"_id": q}
        cur = self.find(q)
        return next(iter(cur.sort(sort) if sort else cur), None)

    def distinct(self, field, q=None):
        return sorted({d.get(field) for d in self.find(q) if d.get(field) is not None}, key=str)

    def count_documents(self, q=None, **k):
        return sum(1 for _ in self.find(q))

    def estimated_document_count(self, **k):
        return len(self.raw)

    def aggregate(self, *a, **k):
        self.database.reads[self.name] += 1
        return Cursor(iter(()))

    def _write(self, *a, **k):
        self.database.writes[self.name] += 1
        return SimpleNamespace(matched_count=1, modified_count=1, deleted_count=0, upserted_id=None, inserted_id=1,
                               inserted_ids=[], upserted_count=0, acknowledged=True)

    insert_one = insert_many = update_one = update_many = replace_one = delete_one = delete_many = bulk_write = _write

    def find_one_and_update(self, *a, **k):
        self._write()

    def create_index(self, *a, **k):
        return "ok"

    create_indexes = drop_index = create_index

    def index_information(self):
        return {}

    def with_options(self, *a, **k):
        return self


class FakeDB:
    def __init__(self, name: str = "db"):
        self.name = name
        self.colls: dict = {}
        self.reads: Counter = Counter()
        self.writes: Counter = Counter()

    def __getitem__(self, name: str) -> FakeColl:
        if name not in self.colls:
            self.colls[name] = FakeColl(self, name)
        return self.colls[name]

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return self[name]

    get_collection = __getitem__

    def command(self, *a, **k):
        return {"ok": 1}

    def list_collection_names(self, *a, **k):
        return sorted(self.colls)


def fake_client(db: FakeDB) -> type:
    """A stand-in for pymongo.MongoClient: every client and every database name is the one fake database."""
    class FakeClient:
        def __init__(self, *a, **k):
            self.admin = db

        def __getitem__(self, name):
            return db

        def __getattr__(self, name):
            if name.startswith("_"):
                raise AttributeError(name)
            return db

        def get_database(self, *a, **k):
            return db

        def close(self):
            return None
    return FakeClient


# ── synthetic market data ───────────────────────────────────────────────────────────────────────────────────────────
TEMPLATES = 8


def sym(i: int) -> str:
    return "S%04d" % i


def bar_template(k: int) -> list:
    """N_BARS closed daily bars ending LAST_BAR. Template 0 is one real hot-pullback row; the rest are random walks."""
    rnd = random.Random(k + 1)
    days, d = [], LAST_BAR
    while len(days) < N_BARS:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    days.reverse()
    out, px = [], 10.0 + 5 * k
    for i, day in enumerate(days):
        if k == 0:
            px = 10.0 + 10.0 * i / N_BARS
            o, h, lo, c = px, px * 1.01, px * 0.99, px
            if i == N_BARS - 1:
                o, h, lo, c = 17.0, 17.0, 15.0, 16.8
        else:
            o = px
            px = max(3.0, px * (1.0 + rnd.uniform(-0.02, 0.0202)))
            c = px
            h, lo = max(o, c) * (1 + rnd.random() * 0.01), min(o, c) * (1 - rnd.random() * 0.01)
        out.append({"date": day, "open": o, "high": h, "low": lo, "close": c, "volume": 1e6 * (1 + rnd.random())})
    return out


class World:
    """Every canned input, built once per process from fixed seeds."""

    def __init__(self, n: int, members: int):
        self.n, self.members = n, min(members, n)
        self.active = n                                        # how many names the universe has right now
        self.bars = [bar_template(k) for k in range(TEMPLATES)]
        self.db = FakeDB()
        self.calls, self.chunks = 0, 0
        self.escaped: Counter = Counter()

    def last(self, i: int) -> dict:
        return self.bars[0 if i == 0 else 1 + i % (TEMPLATES - 1)][-1]

    def index(self, s: str) -> Optional[int]:
        m = re.match(r"^S(\d{4})$", s or "")
        return int(m.group(1)) if m else None

    def fill(self, names: SimpleNamespace, day: str) -> None:
        now, start = time.time(), CLOCK_START.timestamp()      # the price cache is judged by the real clock
        rng = range(self.n)
        self.db["price_cache"].load("symbol", (
            {"_id": sym(i), "symbol": sym(i), "cached_at": now,
             "bars": self.bars[0 if i == 0 else 1 + i % (TEMPLATES - 1)]} for i in rng))
        band_day = LAST_BAR.date().isoformat()
        self.db[names.zones].load("symbol", ({
            "_id": f"{sym(i)}:{band_day}", "symbol": sym(i), "date": band_day,
            "bands": [{"kind": "demand", "lo": 14.5, "hi": 15.5, "touches": 4, "strength": 90.0}] if i == 0 else [
                {"kind": "demand", "lo": self.last(i)["close"] * 0.97, "hi": self.last(i)["close"], "touches": 3,
                 "strength": 60.0},
                {"kind": "supply", "lo": self.last(i)["close"] * 1.1, "hi": self.last(i)["close"] * 1.15, "touches": 3,
                 "strength": 50.0}]} for i in rng))
        self.db[names.context].load("_id", [{"_id": names.rotation, "built_at": start, "built_at_iso": day,
                                             "payload": self.rotation(names.members_key, day)}])
        self.db["sepa_research_cache"].load("symbol", ({
            "_id": sym(i), "symbol": sym(i), "cached_at": start, "fundamentals": {
                "_source": "massive", "sales": {"growth_yoy_pct": float(i % 90) - 20, "tier": "steady",
                                                "prior_yoy_pct": 5.0, "accelerating": bool(i % 2)},
                "q_eps_growth_pct": float(i % 70) - 10, "y_eps_growth_pct": 12.0,
                "earnings_quality": {"score": i % 100, "tier": "ok", "code_33": False,
                                     "components": {"npm_latest_pct": float(i % 40) - 5, "npm_expanding": True},
                                     "red_flags": {"inventory_vs_sales": False}},
                "rev_q_series": [1e8 + i] * 8, "eps_q_series": [0.5] * 8, "ni_q_series": [1e7] * 8,
            }} for i in range(self.members)))
        self.db["earnings_calendar"].load("_id", ({"_id": sym(i), "next_date": "2027-02-%02d" % (1 + i % 28),
                                                   "when": "amc"} for i in range(self.members)))
        # the hub's own reads: five live A+ names and five waiting lane rows, all on the print stream
        self.db[names.alerts].load("_id", ({"_id": f"{names.claim}:{day}|T{i:02d}|flag", "symbol": f"T{i:02d}",
                                            "trigger": 10.0, "stop": 9.5, "setup": "flag", "state": "pushed",
                                            "claimed_at": day} for i in range(5)))
        self.db[names.lane].load("_id", ({"_id": f"{day}|T{i:02d}", "date": day, "symbol": f"T{i:02d}", "trigger": 10.0,
                                          "stop": 9.5, "state": "waiting", "updated_at": day, "setup": "flag"}
                                         for i in range(5, 10)))
        self.db["trading_config"].load("_id", [{"_id": "config", "armed": False, "auto_entry": False}])

    def rotation(self, members_key: str, day: str) -> dict:
        rnd = random.Random(7)
        legs = lambda: {k: round(rnd.uniform(-8, 8), 2) for k in ("ret_1d", "ret_5d", "ret_21d", "ret_63d")}   # noqa: E731
        by, sec, ind = {}, {}, {}
        for i in range(self.members):
            s, g = "Sector %02d" % (i % 11), "Industry %03d" % (i % 143)
            by[sym(i)] = {"sector": s, "industry": g, "name": "Synthetic %d" % i, "last_close": self.last(i)["close"],
                          **legs()}
            sec.setdefault(s, []).append(sym(i))
            ind.setdefault(g, []).append(sym(i))
        rel = lambda: {k: round(rnd.uniform(-3, 3), 2) for k in ("rel_1d", "rel_5d", "rel_21d")}               # noqa: E731
        med = lambda g: {k: {"symbols": v, "median_21d": 0.5} for k, v in g.items()}                           # noqa: E731
        return {"as_of": day, "benchmark": "RSP",
                "sectors": [{"group": g, "n": 40, "dropped": 0, "pct_positive_1d": 50.0, **rel()} for g in sec],
                "industries": [{"group": g, "n": len(v), "pct_positive_1d": 50.0, **rel()} for g, v in ind.items()],
                "themes": [], "sampled": {g: {"of": len(v), "used": 40} for g, v in sec.items()},
                members_key: {"by_symbol": by, "groups": {"sector": med(sec), "industry": med(ind), "cohort": {},
                                                          "theme": {}},
                              "benchmark": {"symbol": "RSP", "ret_1d": 0.2, "ret_5d": 0.5, "ret_21d": 1.0}}}

    def demand_rows(self, limit: int) -> list:
        """What the api already holds in memory for the Back in Demand board; premarket-entry reads it."""
        out = []
        for i in range(1, min(self.n, limit + 1)):
            c = self.last(i)["close"]
            out.append({"symbol": sym(i), "name": "Synthetic %d" % i, "is_reentry": True, "last_price": c,
                        "last_close": c, "entry_zone": {"lo": c * 0.97, "hi": c, "touches": 3},
                        "supply_zones": [{"lo": c * 1.1, "hi": c * 1.15}],
                        "plan": {"entry_ref": c, "stop": c * 0.95, "target": c * 1.1, "rr": 2.0},
                        "breakeven_win_pct": 33.0, "liquidity": {"tier": "deep", "avg_dollar_vol": 5e8},
                        "bars_since_above": 4, "fell_from_pct": 12.0,
                        "verdict": {"state": "watch", "entry_read": "back inside the band"}})
        return out

    def bulk_snapshot(self, syms) -> dict:
        """The fake provider: one count per call and per 250-name chunk, a wait, then rows dated the last closed bar."""
        syms = [str(s).upper() for s in syms or []]
        chunks = math.ceil(len(syms) / SNAP_CHUNK)
        self.calls += 1
        self.chunks += chunks
        time.sleep(SNAP_CHUNK_SEC * chunks)
        out = {}
        for s in syms:
            i = self.index(s)
            b = self.last(i) if i is not None and i < self.n else {"open": 100.0, "high": 101.0, "low": 99.0,
                                                                   "close": 100.0, "volume": 1e6}
            prev = b["close"] / (1.0 + ((i or 0) % 9 - 4) / 100.0)
            out[s] = {**{k: b[k] for k in ("open", "high", "low", "close", "volume")}, "vwap": b["close"],
                      "date": LAST_BAR.date().isoformat(), "change_pct": round((b["close"] / prev - 1) * 100, 2),
                      "last_trade_price": b["close"], "last_trade_ts_ms": None, "prev_day_close": prev}
        return out

    def refuse(self, name: str) -> Callable:
        """Any other way to a provider: counted, answered with nothing."""
        def f(*a, **k):
            self.escaped[name] += 1
            return None
        return f


def stub_scan(body: str, secs: float) -> Callable:
    """A stand-in for the hot-pullback scan. `sleep` waits with the Python lock free; `cpu` burns `secs` of processor
    time in Python; `mongo` spends the same processor time decoding 16 MB batches, which hold the lock in one piece."""
    if body == "mongo":
        import bson
        doc = bson.encode({"symbol": "X", "bars": bar_template(1)})
        batch = doc * max(1, BATCH_BYTES // len(doc))

    def scan(universe_key="full", limit=60, *a, **k):
        if body == "sleep":
            time.sleep(secs)
        else:
            end, x = time.thread_time() + secs, 0
            while time.thread_time() < end:
                if body == "mongo":
                    bson.decode_all(batch)
                else:
                    for i in range(2000):
                        x += i * i % 7
        day = LAST_BAR.date().isoformat()
        return {"warming": False, "universe": universe_key, "as_of": day, "scanned": 1, "n": 1, "near_miss": [],
                "rows": [{"symbol": "S0000", "date": day, "live": False, "close": 16.8}]}
    return scan


# ── the print server (its own process) ──────────────────────────────────────────────────────────────────────────────
def server_main(rate: int, symbols: list) -> None:
    """Speaks the feed's protocol on a loopback port. Print k is due k / rate seconds after the first subscribe and is
    stamped with that time, so a print that waited anywhere shows it. Its id travels in the size field. Prints due while
    nobody is connected are gone, as at the real provider."""
    import websockets
    st = SimpleNamespace(w0=None, next=1, conns=0, open=0, last=None)

    async def handler(ws):
        await ws.recv()
        await ws.send(json.dumps([{"ev": "status", "status": "auth_success", "message": "authenticated"}]))
        await ws.recv()
        if st.w0 is None:
            st.w0 = time.time()
        else:
            st.next = max(st.next, int((time.time() - st.w0) * rate) + 1)
        st.conns += 1
        st.open += 1

        async def control():
            async for _ in ws:
                pass
        rd = asyncio.ensure_future(control())
        try:
            while st.last is None or st.next <= st.last:
                due = int((time.time() - st.w0) * rate)
                due = due if st.last is None else min(due, st.last)
                while st.next <= due:
                    i = st.next
                    st.next += 1
                    await ws.send(json.dumps([{"ev": "T", "sym": symbols[i % len(symbols)], "p": 10.0, "s": i, "c": [],
                                               "t": (st.w0 + i / rate) * 1000.0}]))
                await asyncio.sleep(0.002)
            await asyncio.sleep(3600)                                      # stay up: the last frames are still queued
        except websockets.ConnectionClosed:
            pass
        finally:
            st.open -= 1
            rd.cancel()

    async def main():
        loop = asyncio.get_running_loop()
        async with websockets.serve(handler, "127.0.0.1", 0, ping_interval=None) as srv:
            print(json.dumps({"port": list(srv.sockets)[0].getsockname()[1]}), flush=True)
            await loop.run_in_executor(None, sys.stdin.readline)           # "stop", or the parent is gone
            st.last = int((time.time() - st.w0) * rate) if st.w0 else 0
            end = time.time() + 60
            while st.next <= st.last and st.open and time.time() < end:
                await asyncio.sleep(0.02)
            print(json.dumps({"w0": st.w0, "last": st.last, "connections": st.conns}), flush=True)
            await loop.run_in_executor(None, sys.stdin.readline)           # until everything arrived
        os._exit(0)
    asyncio.run(main())


# ── the http clients (their own process) ────────────────────────────────────────────────────────────────────────────
async def _get(port: int, path: str, headers: dict, limit: float) -> tuple:
    async def go():
        r, w = await asyncio.open_connection("127.0.0.1", port)
        try:
            head = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
            w.write(f"GET {path} HTTP/1.1\r\nHost: api\r\nConnection: close\r\n{head}\r\n".encode())
            await w.drain()
            return await r.read()
        finally:
            w.close()
    try:
        raw = await asyncio.wait_for(go(), limit)
    except asyncio.TimeoutError:
        return 0, "", b""                                                  # curl's "HTTP 000"
    except OSError:
        return -1, "", b""
    head, _, body = raw.partition(b"\r\n\r\n")
    m = re.match(rb"HTTP/1\.\d (\d{3})", head)
    ctype = re.search(rb"(?im)^content-type: ([^\r]*)", head)
    return int(m.group(1)) if m else -1, ctype.group(1).decode() if ctype else "", body


async def client_run(plan: dict) -> dict:
    """Fires every request at its own due time, whatever the api is doing, and times it from that due time. `/health` is
    asked every `probe_every` seconds until the last scheduled answer is in."""
    port, t0, who = plan["port"], plan["t0"], {"X-User-Email": "load@synthetic.invalid"}

    async def one(at, path, limit, headers):
        await asyncio.sleep(max(0.0, t0 + at - time.time()))
        status, ctype, body = await _get(port, path, headers, limit)
        return {"status": status, "s": time.time() - (t0 + at), "type": ctype, "bytes": len(body),
                "sha": hashlib.sha256(body).hexdigest()}

    async def job(r):
        h = dict(who, **({"Accept-Encoding": "gzip"} if r.get("gzip") else {}))
        return {**{k: r.get(k) for k in ("route", "kind", "name")}, **await one(r["at"], r["path"], r["limit"], h)}

    if plan.get("one_by_one"):
        rows = []
        for r in plan["requests"]:
            t0 = time.time()
            rows.append(await job(dict(r, at=0.0)))
        return {"rows": rows, "health": [], "t1": time.time()}

    tasks = [asyncio.ensure_future(job(r)) for r in plan["requests"]]
    probes, k = [], 0
    while plan.get("probe_every") and (time.time() < t0 + plan["secs"] or not all(t.done() for t in tasks)):
        at = k * plan["probe_every"]
        k += 1
        probes.append(asyncio.ensure_future(one(at, "/health", DRAIN_MAX_SEC, {})))
        await asyncio.sleep(max(0.0, t0 + k * plan["probe_every"] - time.time()))
    rows = list(await asyncio.gather(*tasks))
    t1 = time.time()
    return {"rows": rows, "health": [[p["s"], p["status"]] for p in await asyncio.gather(*probes)], "t1": t1}


def client_main() -> None:
    print(json.dumps(asyncio.run(client_run(json.loads(sys.stdin.read())))), flush=True)


# ── one cell ────────────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class Cfg:
    """The defaults are the spec's. The unit test shrinks them; the `cell` command cannot."""
    arm: str
    load: str = "cron"
    body: str = "real"
    rate: int = RATE
    run: int = 1
    secs: float = SECS
    app: str = "main"                          # "mini" = the two routers without main.py (host tests, Python 3.9)
    n: int = N_SYMBOLS
    members: int = N_MEMBERS
    body_n: int = 300                          # universe of the frozen-clock byte check
    bursts: tuple = BURSTS
    stub_sec: Optional[float] = None
    cadence: int = BOUNDARY_SEC
    poll: Optional[float] = None               # None = live_hub.HUB_POLL_SEC as shipped
    warm_sec: float = 5.0                      # MINE
    probe_every: float = 0.1                   # MINE: ten /health a second


class HarnessClock:
    """A fixed trading day that runs at real speed until `freeze()`."""

    def __init__(self):
        self.m0 = time.monotonic()
        self.frozen = False

    def now(self, tz=None) -> datetime:
        t = CLOCK_START if self.frozen else CLOCK_START + timedelta(seconds=time.monotonic() - self.m0)
        return t.astimezone(tz) if tz is not None else t

    def dt_class(self) -> type:
        clock = self

        class ClockDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock.now(tz)
        return ClockDatetime

    def time_module(self) -> SimpleNamespace:
        ns = SimpleNamespace(**{k: getattr(time, k) for k in dir(time) if not k.startswith("_")})
        ns.time = lambda: self.now().timestamp()
        return ns


def mini_app():
    """The three routes, `/health` and gzip, without main.py. For tests on a Python that cannot import main.py."""
    from fastapi import FastAPI
    from fastapi.middleware.gzip import GZipMiddleware
    from rotation.api import router as rr
    from supply_demand.api import router as sr
    app = FastAPI()
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.include_router(sr)
    app.include_router(rr)

    class Cache:
        def __init__(self):
            self._data = {}

        async def update(self, symbol, payload):
            self._data[symbol] = payload
            return payload
    cache = Cache()

    @app.get("/health")
    async def health():
        return {"status": "ok", "cached_symbols": list(cache._data)}
    return SimpleNamespace(app=app, cache=cache, tracked_symbols=set(), _ws_subscribe_queue=asyncio.Queue(),
                           _ws_q_subscribe_queue=asyncio.Queue())


def fingerprint(root: str) -> str:
    """Which build and which harness made a result: `table` warns when one arm mixes two."""
    h = hashlib.sha256()
    for rel in ("main.py", "live_feed.py", "live_hub.py", "api_offload.py", "observability/loop_metrics.py",
                "supply_demand/api.py", "rotation/api.py"):
        p = os.path.join(root, rel)
        h.update(rel.encode())
        if os.path.exists(p):
            with open(p, "rb") as f:
                h.update(f.read())
    with open(SELF, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:12]


def _vm_mb(field: str) -> Optional[float]:
    try:
        with open("/proc/self/status") as f:
            m = re.search(rf"^{field}:\s+(\d+) kB", f.read(), re.M)
        return round(int(m.group(1)) / 1024.0, 1) if m else None
    except OSError:
        return None


def peak_mb(reset: bool = False) -> Optional[float]:
    if reset:
        try:
            with open("/proc/self/clear_refs", "w") as f:
                f.write("5")                                                # the kernel's peak counter starts again
        except OSError:
            pass
        return None
    v = _vm_mb("VmHWM")
    if v is None:
        import resource
        v = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1048576.0 if sys.platform == "darwin" else 1024.0), 1)
    return v


async def _until(cond: Callable, limit: float, step: float = 0.02) -> bool:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if cond():
            return True
        await asyncio.sleep(step)
    return bool(cond())


def _lanes_sum(status: Optional[dict]) -> dict:
    out: Counter = Counter()
    for ln in ((status or {}).get("lanes") or {}).values():
        for k in ("done", "failed", "shared", "timeouts", "refused", "given_up"):
            out[k] += int(ln.get(k) or 0)
    return dict(out)


def _child(args: list, **kw) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, SELF] + args, **kw)


async def _clients(plan: dict) -> dict:
    """Run the client process to its end without blocking this loop."""
    with tempfile.TemporaryFile() as out:
        p = _child(["_client"], stdin=subprocess.PIPE, stdout=out)
        p.stdin.write(json.dumps(plan).encode())
        p.stdin.close()
        try:
            while p.poll() is None:
                await asyncio.sleep(0.02)
        finally:
            if p.poll() is None:
                p.kill()
        if p.returncode:
            raise RuntimeError(f"client process ended with {p.returncode}")
        out.seek(0)
        return json.loads(out.read())


async def _cell(cfg: Cfg) -> dict:
    net = NetGuard().install()
    world = World(cfg.n, cfg.members)
    import pymongo
    pymongo.MongoClient = fake_client(world.db)                              # before any backend import

    broker_mods = [importlib.import_module(m) for m in BROKER_MODS]
    guard = OrderGuard().install(broker_mods)
    from trading import broker
    guard.install([broker])

    api = importlib.import_module("main") if cfg.app == "main" else mini_app()
    offload = importlib.import_module("api_offload") if cfg.arm != "before" else None

    import live_feed
    import live_hub
    from chart_maps import board as board_mod
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    from market_hours import gate
    from rotation import api as RA
    from rotation import hottest as H
    from rotation import tracker as T
    from sepa import context_refresh as MC
    from sepa import prices, research, universe
    from supply_demand import bounce_room, demand_reentry, hot_pullback as HP, premarket_entry as PE, zone_store as ZS
    from trading import gajjala_entry as GE
    from trading import gajjala_stream

    # providers
    prices.bulk_snapshot = world.bulk_snapshot
    for name in ("_fetch", "_fetch_massive", "_fetch_yfinance", "_http"):
        setattr(prices, name, world.refuse(f"prices.{name}"))
    universe.load_universe = lambda *a, **k: [sym(i) for i in range(world.active)]
    world.fill(SimpleNamespace(zones=ZS.COLL, context=MC.COLL, rotation=MC.ROTATION_ID, members_key=T.MEMBERS_KEY,
                               alerts=ST.ALERTS, claim=V.GG5.claim_prefix, lane=GE.LANE_COLL),
               CLOCK_START.date().isoformat())

    # clocks: one trading day for the hub, the scans and the calendar. The hub's limits are NOT touched.
    clock = HarnessClock()
    GC.PASS_CADENCE_SEC = cfg.cadence
    if cfg.poll is not None:
        live_hub.HUB_POLL_SEC = cfg.poll
    live_hub._now_et = clock.now
    HP.datetime = H.datetime = clock.dt_class()
    PE._now_et = gate._now_et = bounce_room._now_et = clock.now
    RA.time = H.time = research.time = clock.time_module()

    # the hub's three consumers
    hooks = HookBook(cfg.cadence, live_hub.BAR_CLOSE_OFFSET_SEC)
    hub_ids: list = []
    gajjala_stream.on_bar_close = hooks.on_bar_close
    gajjala_stream.on_print = lambda pr, *a: hub_ids.append(pr.get("s"))
    gajjala_stream.on_new_aplus = lambda *a: None

    # the scans, counted; the stub goes in after the warm-up
    runs = Runs()
    impl = {"R1": HP.scan, "R2": PE.scan, "R3": H.build_live}
    real = dict(impl)
    HP.scan = runs.wrap("R1", lambda: impl["R1"])
    PE.scan = runs.wrap("R2", lambda: impl["R2"])
    H.build_live = runs.wrap("R3", lambda: impl["R3"])
    demand_reentry._cache[demand_reentry._universe_key("full")] = {"ts": time.time() + 86400.0, "data": {
        "rows": world.demand_rows(board_mod.LIMIT_MAX), "deep_rows": [], "warming": False, "universe_key": "full",
        "universe_label": "synthetic", "scanned": cfg.n, "as_of": CLOCK_START.isoformat()}}

    # prints: every tracked symbol goes to the quote cache, ten of them also to the hub
    seen: list = []
    lag: list = []
    last_lag = [0.0]
    put = api.cache.update

    async def update(symbol, payload):
        out = await put(symbol, payload)
        if payload.get("source") == "massive_ws" and payload.get("trade_ts"):
            last_lag[0] = time.time() * 1000.0 - payload["trade_ts"]
            seen.append(payload.get("volume"))
            lag.append(last_lag[0])
        return out
    api.cache.update = update
    symbols = [f"T{i:02d}" for i in range(N_TRACKED)]
    api.tracked_symbols.update(symbols)

    ticks: list = []
    threads = [0]

    async def ticker(step=0.01):
        k = 0
        while True:
            t = time.monotonic()
            await asyncio.sleep(step)
            ticks.extend(fill_stall(max(0.0, (time.monotonic() - t - step) * 1000.0), step * 1000.0))
            k += 1
            if k % 25 == 0:
                threads[0] = max(threads[0], threading.active_count())

    import uvicorn
    http = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=0, lifespan="off", log_level="warning",
                                         access_log=False))
    tasks = [asyncio.ensure_future(http.serve())]
    prints = _child(["_server", "--rate", str(cfg.rate), "--symbols", ",".join(symbols)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        ws_port = json.loads(await asyncio.to_thread(prints.stdout.readline))["port"]
        if not await _until(lambda: http.started, 30):
            raise RuntimeError("uvicorn did not start")
        port = http.servers[0].sockets[0].getsockname()[1]
        net.ports.update((ws_port, port))
        live_feed.MASSIVE_WS_URL = f"ws://127.0.0.1:{ws_port}"
        live_feed.set_views(api.tracked_symbols, live_hub.watched, api._ws_subscribe_queue)
        tasks.append(asyncio.ensure_future(live_feed.massive_ws_consumer(
            api.cache, api.tracked_symbols, api._ws_subscribe_queue, api._ws_q_subscribe_queue)))
        tasks.append(asyncio.ensure_future(live_hub.run()))
        if hasattr(api.cache, "persist_drain"):
            tasks.append(asyncio.ensure_future(api.cache.persist_drain()))
        metrics = "absent"
        if importlib.util.find_spec("observability.loop_metrics") is not None:
            LM = importlib.import_module("observability.loop_metrics")
            tasks.append(asyncio.ensure_future(LM.run()))
            metrics = "on" if LM.on() else "off"
        tasks.append(asyncio.ensure_future(ticker()))

        # warm-up: one plain look at each board, with the real scans, so imports and caches are not in the numbers
        page = [r for r in requests_for("mixed", 1e9, (0.0,)) if r["kind"] in ("poll", "sort")][:3]
        warm = await _clients({"port": port, "t0": time.time(), "one_by_one": True, "requests": page})
        if any(r["status"] != 200 for r in warm["rows"]):
            raise RuntimeError(f"warm-up failed: {warm['rows']}")
        if cfg.body != "real":
            impl["R1"] = stub_scan(cfg.body, STUB_SEC[cfg.body] if cfg.stub_sec is None else cfg.stub_sec)
        await asyncio.sleep(cfg.warm_sec)

        def settled() -> bool:
            return bool(live_feed.feed_state.get("authed") and live_hub._view.get("next_fire") is not None
                        and hub_ids and runs.live == 0 and last_lag[0] < 200.0)
        ready = await _until(settled, 120.0)                                 # a reconnect alone waits 30 s
        if not ready:
            raise RuntimeError("the feed, the hub or the backlog never settled in the warm-up")
        for mod in (HP, PE):                                                 # a cron always finds a stale board
            with mod._LOCK:
                for v in mod._CACHE.values():
                    v["ts"] = time.time() - 600.0

        # the window
        t0 = time.time() + 1.0
        going = asyncio.ensure_future(_clients({
            "port": port, "t0": t0, "secs": cfg.secs, "probe_every": cfg.probe_every,
            "requests": requests_for(cfg.load, cfg.secs, cfg.bursts)}))
        await asyncio.sleep(max(0.0, t0 - time.time()))
        ticks.clear()
        runs.reset()
        guard.reset()
        world.calls = world.chunks = 0
        world.db.reads.clear()
        world.db.writes.clear()
        threads[0] = threading.active_count()
        peak_mb(reset=True)
        reconnects0, cpu0, clock0 = live_feed.feed_state["reconnects"], time.process_time(), clock.now()
        lanes0 = _lanes_sum(offload.status() if offload else None)
        got = await going
        cpu, clock1, t1 = time.process_time() - cpu0, clock.now(), got["t1"]
        loop_ms = list(ticks)

        # let what is still under way finish, then count
        await _until(lambda: runs.live == 0, DRAIN_MAX_SEC)
        hub_grace = live_hub.BAR_CLOCK_LATE_MAX_SEC + 2 * live_hub.HUB_POLL_SEC
        await _until(lambda: (live_hub._view.get("next_fire") or clock1) > clock1, hub_grace)
        done = live_hub.submit(lambda: None)
        await _until(lambda: done is None or done.done(), 10.0)
        hook = hooks.counts(clock0, clock1)
        prints.stdin.write(b"stop\n")
        prints.stdin.flush()
        sent = json.loads(await asyncio.to_thread(prints.stdout.readline))
        await _until(lambda: bool(seen) and seen[-1] >= sent["last"], 30.0)
        first, last = math.ceil((t0 - sent["w0"]) * cfg.rate), int((t1 - sent["w0"]) * cfg.rate)
        in_window = [ms for i, ms in zip(seen, lag) if first <= i <= last]
        hub_syms = {f"T{i:02d}" for i in range(10)}
        hub_due = {i for i in range(first, last + 1) if symbols[i % len(symbols)] in hub_syms}
        hub_got = Counter(i for i in hub_ids if i in hub_due)
        lanes1 = _lanes_sum(offload.status() if offload else None)
        by_scan = {n: [s for m, s in runs.done if m == n] for n in ("R1", "R2", "R3")}
        window = max(t1 - t0, 1e-9)
        pctl = live_feed._pctl
        answers = {}
        for r in ("R1", "R2", "R3"):
            rows = [x for x in got["rows"] if x["route"] == r]
            if rows:
                ok = [x["s"] for x in rows if x["status"] == 200]
                answers[r] = {"n": len(rows), "median_s": round(statistics.median(ok), 3) if ok else None,
                              "max_s": round(max(x["s"] for x in rows), 3),
                              "status": dict(Counter(str(x["status"]) for x in rows))}
        out = {
            "id": cell_id(cfg.arm, cfg.load, cfg.body, cfg.rate, cfg.run), **asdict(cfg),
            "python": sys.version.split()[0], "loop": type(asyncio.get_running_loop()).__module__,
            "build": fingerprint(os.getcwd()), "metrics": metrics,
            "offload": offload.mode() if offload else None, "window_s": round(window, 2),
            "loop_ms": quad(loop_ms, pctl), "print_ms": quad(in_window, pctl),
            "health_ms": quad([s * 1000.0 for s, code in got["health"] if code == 200], pctl),
            "health_failed": sum(1 for _, code in got["health"] if code != 200),
            "answers": answers,
            "scan_s": {n: round(statistics.median(v), 3) for n, v in by_scan.items() if v},
            "scans": {**{n: len(v) for n, v in by_scan.items()}, "total": len(runs.done), "at_once": runs.peak,
                      "per_min": round(60.0 * len(runs.done) / window, 2)},
            "cpu_s": round(cpu, 2), "peak_mb": peak_mb(), "threads": threads[0],
            "provider": {"calls": world.calls, "chunks": world.chunks},
            "lanes": {k: lanes1.get(k, 0) - lanes0.get(k, 0) for k in lanes1},
            "records": {k: world.db.writes[k] for k in (HP.RUNS_COLL, "premarket_entry_runs")},
            "hooks": hook, "prints": id_counts(first, last, seen),
            "hub_prints": {"sent": len(hub_due), "handled": len(hub_got), "missing": len(hub_due) - len(hub_got),
                           "duplicated": sum(hub_got.values()) - len(hub_got)},
            "reconnects": live_feed.feed_state["reconnects"] - reconnects0, "connections": sent["connections"],
            "orders": list(guard.orders), "broker_paths": sorted([f, c, n] for (f, c), n in guard.paths.items()),
            "late_max_s": live_hub.BAR_CLOCK_LATE_MAX_SEC,
        }

        # the same bytes? every clock stands still, the caches start empty, the scans are the real ones
        impl.update(real)
        clock.frozen = True
        world.active = min(cfg.body_n, cfg.n)
        for mod in (HP, PE):
            with mod._LOCK:
                mod._CACHE.clear()
        RA._members_cache.clear()
        RA._cache.clear()                                                    # the demand board fills it on its way
        same = await _clients({"port": port, "t0": time.time(), "one_by_one": True, "requests": [
            dict(name=n, path=p, limit=DRAIN_MAX_SEC) for n, p in BODY_REQUESTS]})
        out["bodies"] = {r["name"]: [r["status"], r["type"], r["bytes"], r["sha"]] for r in same["rows"]}
        out["orders"] += [o for o in guard.orders if o not in out["orders"]]
        out["blocked"], out["provider_other"] = dict(net.blocked), dict(world.escaped)
        return out
    finally:
        http.should_exit = True
        for t in tasks[1:]:
            t.cancel()
        prints.kill()
        prints.wait()
        await asyncio.wait(tasks, timeout=1)


def run_cell(cfg: Cfg) -> dict:
    """One cell in THIS process. It replaces module functions and never puts them back: give it a process of its own."""
    clean_env(os.environ, cfg.arm)
    sys.path.insert(0, os.getcwd())
    has_offload = importlib.util.find_spec("api_offload") is not None
    if has_offload == (cfg.arm == "before"):
        raise SystemExit(f"arm {cfg.arm}: api_offload.py is {'present' if has_offload else 'missing'}: wrong build")
    try:
        import uvloop
        asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())             # what `uvicorn[standard]` picks live
    except ImportError:
        pass
    return asyncio.run(_cell(cfg))


# ── drive: the Mac side ─────────────────────────────────────────────────────────────────────────────────────────────
def docker_args(work: str, cell: tuple, secs: float) -> list:
    arm, load, body, rate, run = cell
    go = (f"python /h/load.py cell --arm {arm} --load {load} --body {body} --rate {rate} --run {run} --secs {secs:g}")
    return ["docker", "run", "--rm", "--name", CONTAINER, "--network", "none", "--cpus", "4", "--memory", "3g",
            "-e", "HOME=/tmp/h",
            "-v", f"{work}/{ARM_DIR[arm]}/backend:/arm:ro", "-v", f"{work}/load.py:/h/load.py:ro",
            "-v", f"{work}/out:/out", IMAGE, "sh", "-c",
            f"mkdir -p /tmp/h /w && cp -a /app/. /w/ && cp -a /arm/. /w/ && cd /w && {go}"]


def holidays(work: str) -> set:
    """The house calendar, read from the untouched arm. Unreadable = no holidays known = every weekday is a trading day."""
    try:
        p = os.path.join(work, "before", "backend", "market_hours", "reminder.py")
        spec = importlib.util.spec_from_file_location("_load_reminder", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return set(mod.ALL_HOLIDAYS)
    except Exception:                                          # noqa: BLE001 - fail closed
        return set()


def in_market_hours(t: datetime, closed_days: set) -> bool:
    t = t.astimezone(ET)
    return (t.weekday() < 5 and t.strftime("%Y-%m-%d") not in closed_days
            and (9, 30) <= (t.hour, t.minute) < (16, 0))


def container_running() -> bool:
    """True when our container exists, and also when docker cannot say."""
    p = subprocess.run(["docker", "ps", "-aq", "--filter", f"name=^/?{CONTAINER}$"], capture_output=True, text=True)
    return p.returncode != 0 or bool(p.stdout.strip())


def refusal(work: str, now: datetime, busy: Callable[[], bool] = container_running) -> Optional[str]:
    """Why no container may start now, or None."""
    for d in sorted(set(ARM_DIR.values())):
        if not os.path.isfile(os.path.join(work, d, "backend", "main.py")):
            return f"{work}/{d}/backend/main.py is missing: export the arm first"
    if not os.path.isfile(os.path.join(work, "load.py")):
        return f"{work}/load.py is missing: copy this script there first"
    days = holidays(work)
    if in_market_hours(now, days):
        return "it is 09:30-16:00 ET on a trading day"
    if in_market_hours(now + timedelta(seconds=CELL_MAX_SEC), days):
        return "a cell started now could run into the 09:30 ET open"
    if busy():
        return f"a container named {CONTAINER} exists already, or docker does not answer"
    return None


def drive(work: str, plan: str, secs: float, seed: int, only: Optional[list] = None, dry: bool = False,
          now: Callable[[], datetime] = lambda: datetime.now(ET), run=subprocess.run,
          busy: Callable[[], bool] = container_running) -> int:
    work = os.path.abspath(work)
    cells = {"core": plan_core}[plan]()
    random.Random(seed).shuffle(cells)
    if only:
        unknown = sorted(set(only) - {cell_id(*c) for c in cells})
        if unknown:
            print(f"unknown cell(s): {', '.join(unknown)}")
            return 2
        cells = [c for c in cells if cell_id(*c) in only]
    if dry:
        for c in cells:
            print(cell_id(*c), " ".join(docker_args(work, c, secs)[:-1]), repr(docker_args(work, c, secs)[-1]))
        return 0
    why = refusal(work, now(), busy)
    if why:
        print(f"refused: {why}")
        return 2
    os.makedirs(os.path.join(work, "out"), exist_ok=True)
    with open(os.path.join(work, "drive.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("refused: another drive is running in this folder")
            return 2
        failed = 0
        for k, c in enumerate(cells, 1):
            cid = cell_id(*c)
            path = os.path.join(work, "out", cid + ".json")
            if os.path.exists(path):
                print(f"[{k}/{len(cells)}] {cid} already there, skipped", flush=True)
                continue
            why = refusal(work, now(), busy)
            if why:
                print(f"stopped before {cid}: {why}")
                return 2
            t = time.time()
            with open(os.path.join(work, "out", cid + ".log"), "wb") as out:
                try:
                    code = run(docker_args(work, c, secs), stdout=out, stderr=subprocess.STDOUT,
                               timeout=CELL_MAX_SEC).returncode
                except subprocess.TimeoutExpired:
                    run(["docker", "rm", "-f", CONTAINER], stdout=out, stderr=subprocess.STDOUT)
                    code = "timeout"
            good = code == 0 and os.path.exists(path)
            failed += not good
            print(f"[{k}/{len(cells)}] {cid} {'ok' if good else f'FAILED ({code}), see out/{cid}.log'} "
                  f"{time.time() - t:.0f} s", flush=True)
    return 1 if failed else 0


# ── table ───────────────────────────────────────────────────────────────────────────────────────────────────────────
NOT_RUN = "NOT RUN"


def _dig(r: dict, path: str):
    for p in path.split("."):
        r = r.get(p) if isinstance(r, dict) else None
    return r


def spread(rows: list, path: str) -> str:
    """median [lowest-highest] of one number over the runs; `n/a` when the runs did not measure it."""
    v = [x for x in (_dig(r, path) for r in rows) if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if not v:
        return "n/a"
    f = lambda x: f"{x:,.0f}" if abs(x) >= 100 or float(x).is_integer() else f"{x:.2f}"      # noqa: E731
    return f(statistics.median(v)) if len(v) == 1 else f"{f(statistics.median(v))} [{f(min(v))}-{f(max(v))}]"


def _q(key: str) -> list:
    return [f"{key}.{p}" for p in ("p50", "p95", "p99", "max")]


TABLE_ROWS = (
    ("Loop lag ms p50 / p95 / p99 / max", _q("loop_ms")),
    ("Print lag ms p50 / p95 / p99 / max", _q("print_ms")),
    ("`/health` latency ms p50 / p95 / p99 / max", _q("health_ms")),
    ("R1 / R2 / R3 answer time, median s", [f"answers.{r}.median_s" for r in ("R1", "R2", "R3")]),
    ("Answers that were not 200, R1 / R2 / R3", ["bad.R1", "bad.R2", "bad.R3"]),
    ("Scan seconds, median R1 / R2 / R3 · scans a minute", ["scan_s.R1", "scan_s.R2", "scan_s.R3", "scans.per_min"]),
    ("CPU s · peak memory MB · threads", ["cpu_s", "peak_mb", "threads"]),
    ("Provider-fake calls (250-name chunks) · scans run · shared", ["provider.chunks", "scans.total", "lanes.shared"]),
    ("Records stored, hot-pullback / premarket", ["records.hot_pullback_runs", "records.premarket_entry_runs"]),
    ("Bar hooks expected / handed / missing / duplicated",
     [f"hooks.{k}" for k in ("expected", "handed", "missing", "duplicated")]),
    ("Prints sent / handled / missing / duplicated",
     [f"prints.{k}" for k in ("sent", "handled", "missing", "duplicated")]),
    ("Socket reconnects", ["reconnects"]),
    ("Order calls · broker functions called", ["n_orders", "n_paths"]),
    ("Window s", ["window_s"]),
)


def enrich(r: dict) -> dict:
    ans = r.get("answers") or {}
    bad = {k: a["n"] - a["status"].get("200", 0) for k, a in ans.items()}
    return {**r, "bad": bad, "n_orders": len(r["orders"]), "n_paths": len({p[0] for p in r["broker_paths"]})}


def load_results(out_dir: str) -> dict:
    """{cell id: result}. An unreadable file counts as not run."""
    out = {}
    for f in sorted(os.listdir(out_dir)) if os.path.isdir(out_dir) else []:
        if f.endswith(".json"):
            try:
                with open(os.path.join(out_dir, f)) as fh:
                    r = json.load(fh)
                out[r["id"]] = enrich(r)
            except (ValueError, KeyError, TypeError, OSError):
                print(f"unreadable result: {f}")
    return out


def group_table(res: dict, load: str, body: str, rate: int, arms: tuple, runs: tuple) -> str:
    names = {"before": f"before {BASE_SHA}", "switch": "switch (off)", "after": "after (`thread`)"}
    lines = [f"### {load} · {body} scan · {rate} prints/s", "",
             "| | " + " | ".join(names[a] for a in arms) + " |", "|---|" + "---|" * len(arms)]
    got = {a: [res[c] for c in (cell_id(a, load, body, rate, r) for r in runs) if c in res] for a in arms}
    for title, paths in TABLE_ROWS:
        cols = []
        for a in arms:
            rows = got[a]
            if not rows:
                cols.append(NOT_RUN)
                continue
            cols.append(" / ".join(spread(rows, p) for p in paths)
                        + (f" ({len(rows)} of {len(runs)} runs)" if len(rows) < len(runs) else ""))
        lines.append(f"| {title} | " + " | ".join(cols) + " |")
    return "\n".join(lines)


def differing_bodies(res: dict, pairs: list) -> list:
    """["cell: route, route"] for each pair whose frozen-clock answers are not the same bytes, status and type."""
    out = []
    for a, b in pairs:
        x, y = res[a]["bodies"], res[b]["bodies"]
        diff = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
        if diff or not x:
            out.append(f"{a}: {', '.join(diff) or 'no bodies'}")
    return out


def verdict(res: dict, cells: list) -> list:
    """[(check, PASS | FAIL | NOT RUN, detail)] for the `after` arm. A check passes only when every planned cell ran."""
    after = [c for c in cells if c[0] == "after"]
    have = [cell_id(*c) for c in after if cell_id(*c) in res]
    pairs = [(cell_id(*c), cell_id("before", *c[1:])) for c in after]
    both = [(a, b) for a, b in pairs if a in res and b in res]
    whole, whole2 = len(have) == len(after), len(both) == len(pairs)
    out = []

    def add(name, bad, seen, complete, extra=""):
        state = "FAIL" if bad else ("PASS" if seen and complete else NOT_RUN)
        note = f"{len(bad)} cell(s): {'; '.join(bad[:4])}" if bad else f"{seen} of {len(after)} cells{extra}"
        out.append((name, state, note))

    def cell_check(name, wrong):
        add(name, [f"{c} {w}" for c in have for w in [wrong(res[c])] if w], len(have), whole)

    def hook(r):
        h = r["hooks"]
        return "" if h["expected"] > 0 and h["expected"] == h["handed"] and not h["missing"] and not h["duplicated"] \
            else f"expected {h['expected']} handed {h['handed']} duplicated {h['duplicated']}"

    def prn(r):
        p, h = r["prints"], r["hub_prints"]
        n = [p["missing"], p["duplicated"], h["missing"], h["duplicated"], r["reconnects"]]
        return "" if p["sent"] > 0 and not any(n) else \
            f"sent {p['sent']} missing {n[0]} duplicated {n[1]} hub missing {n[2]} hub duplicated {n[3]} reconnects {n[4]}"
    loaded = [c for c in have if res[c]["load"] != "none"]
    add("Answers under load: every one is 200",
        [f"{c} " + (", ".join(f"{k} {n} of {res[c]['answers'][k]['n']} not 200" for k, n in sorted(res[c]["bad"].items())
                              if n) or "no answers")
         for c in loaded if not res[c]["bad"] or any(res[c]["bad"].values())], len(loaded), whole, " (the rest: no load)")
    kept = [(a, b, k, n) for a, b in both for k, n in (res[b].get("records") or {}).items() if n]
    add("Records: stored wherever `before` stores them",
        [f"{a} {k} 0 v {n}" for a, _, k, n in kept if not (res[a].get("records") or {}).get(k)],
        len({a for a, *_ in kept}), whole2, " (the rest: `before` stores none)")
    cell_check("Bar hooks: expected = handed, 0 missing, 0 duplicated", hook)
    cell_check("Prints: 0 missing, 0 duplicated, 0 reconnects", prn)
    add("Bodies byte-identical to `before`", differing_bodies(res, both), len(both), whole2)
    add("Provider-fake calls and scans <= `before`, same run",
        [f"{a} chunks {res[a]['provider']['chunks']} v {res[b]['provider']['chunks']}, scans "
         f"{res[a]['scans']['total']} v {res[b]['scans']['total']}" for a, b in both
         if res[a]["provider"]["chunks"] > res[b]["provider"]["chunks"]
         or res[a]["provider"]["calls"] > res[b]["provider"]["calls"]
         or res[a]["scans"]["total"] > res[b]["scans"]["total"]], len(both), whole2)
    cell_check("Order calls: 0", lambda r: "; ".join(sorted(set(r["orders"]))))
    new = []
    for a, b in both:
        extra = {(f, c) for f, c, _ in res[a]["broker_paths"]} - {(f, c) for f, c, _ in res[b]["broker_paths"]}
        if extra:
            new.append(f"{a}: " + ", ".join(f"{f} from {c}" for f, c in sorted(extra)))
    add("Broker paths: none that `before` does not have", new, len(both), whole2)
    worst = max((res[c]["loop_ms"]["max"] for c in have if res[c]["loop_ms"]), default=None)
    cell_check("Longest loop stall < BAR_CLOCK_LATE_MAX_SEC",
               lambda r: "" if r["loop_ms"] and r["loop_ms"]["max"] < r["late_max_s"] * 1000.0
               else f"{(r['loop_ms'] or {}).get('max')} ms")
    if worst is not None:
        out[-1] = (*out[-1][:2], f"{out[-1][2]}; longest {worst:,.0f} ms")
    return out


def control(res: dict, cells: list) -> str:
    """`before` has to lose hooks under `cron`, or this harness does not show the problem."""
    ids = [cell_id(*c) for c in cells if c[0] == "before" and c[1] == "cron" and c[2] == "real"]
    have = [c for c in ids if c in res]
    if len(have) < len(ids):
        return f"Control: {NOT_RUN} ({len(have)} of {len(ids)} `before` cron cells). Do not read the verdict yet."
    if all(res[c]["hooks"]["missing"] > 0 for c in have):
        return "Control: `before` loses bar hooks in every cron cell, so the harness reproduces the problem."
    return "Control: FAIL. `before` did not lose hooks in every cron cell: this run proves nothing."


def switch_line(res: dict, cells: list) -> str:
    """The branch with the switch off has to look like `before`: same bytes, and the same lost hooks under `cron`."""
    pairs = [(cell_id(*c), cell_id("before", *c[1:])) for c in cells if c[0] == "switch"]
    both = [(a, b) for a, b in pairs if a in res and b in res]
    if len(both) < len(pairs):
        return f"Switch off: {NOT_RUN} ({len(both)} of {len(pairs)} cell pairs)."
    bad = differing_bodies(res, both)
    bad += [f"{a}: hooks missing {res[a]['hooks']['missing']} v {res[b]['hooks']['missing']}" for a, b in both
            if ".cron." in a and (res[a]["hooks"]["missing"] > 0) != (res[b]["hooks"]["missing"] > 0)]
    return "Switch off: behaves like `before`." if not bad else f"Switch off: FAIL. {'; '.join(bad[:4])}"


def render(res: dict) -> str:
    cells = plan_core()
    groups: dict = {}
    for a, ld, b, rt, r in cells:
        g = groups.setdefault((ld, b, rt), ([], []))
        for lst, x in zip(g, (a, r)):
            if x not in lst:
                lst.append(x)
    first = [("cron", "real", RATE), ("mixed", "real", RATE)]
    parts = [group_table(res, *k, tuple(groups[k][0]), tuple(groups[k][1]))
             for k in first + [k for k in groups if k not in first]]
    parts.append("\n".join(["### Pass or fail, `after`", "", "| | | |", "|---|---|---|"]
                           + [f"| {n} | **{s}** | {d} |" for n, s, d in verdict(res, cells)]))
    parts += [control(res, cells), switch_line(res, cells)]
    for a in ARMS:
        builds = {r["build"] for r in res.values() if r["arm"] == a}
        if len(builds) > 1:
            parts.append(f"WARNING: arm {a} mixes {len(builds)} builds. Delete out/{a}.* and run it again.")
    parts.append(f"{sum(1 for c in cells if cell_id(*c) in res)} of {len(cells)} cells ran.")
    return "\n\n".join(parts)


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("drive")
    d.add_argument("--work", required=True)
    d.add_argument("--plan", choices=("core",), default="core")
    d.add_argument("--secs", type=float, default=SECS)
    d.add_argument("--seed", type=int, default=1)
    d.add_argument("--only", help="comma-separated cell ids")
    d.add_argument("--dry-run", action="store_true", help="print the commands, start nothing")
    c = sub.add_parser("cell")
    c.add_argument("--arm", choices=ARMS, required=True)
    c.add_argument("--load", choices=LOADS, required=True)
    c.add_argument("--body", choices=BODIES, required=True)
    c.add_argument("--rate", type=int, required=True)
    c.add_argument("--run", type=int, required=True)
    c.add_argument("--secs", type=float, default=SECS)
    t = sub.add_parser("table")
    t.add_argument("--work", required=True)
    s = sub.add_parser("_server")
    s.add_argument("--rate", type=int, required=True)
    s.add_argument("--symbols", required=True)
    sub.add_parser("_client")
    a = ap.parse_args(argv)
    if a.cmd == "_server":
        server_main(a.rate, a.symbols.split(","))
    elif a.cmd == "_client":
        client_main()
    elif a.cmd == "drive":
        return drive(a.work, a.plan, a.secs, a.seed, a.only.split(",") if a.only else None, a.dry_run)
    elif a.cmd == "table":
        print(render(load_results(os.path.join(a.work, "out"))))
    else:
        why = has_route_out()
        if why:
            print(f"refused: {why}. A cell runs only in a `--network none` container.")
            return 2
        r = run_cell(Cfg(arm=a.arm, load=a.load, body=a.body, rate=a.rate, run=a.run, secs=a.secs))
        tmp = f"/out/{r['id']}.json.tmp"
        with open(tmp, "w") as f:
            json.dump(r, f)
        os.replace(tmp, f"/out/{r['id']}.json")
        print(json.dumps(r))
        sys.stdout.flush()
        os._exit(0)                                                         # daemon threads must not hold the container
    return 0


if __name__ == "__main__":
    sys.exit(main())
