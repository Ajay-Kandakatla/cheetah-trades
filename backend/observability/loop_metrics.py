"""Event-loop lag, request latency, print lag, the bar clock and the five stamps (spec api-isolation WP-A, 2026-12-29).

WATCHES ONLY. No Mongo write, no provider call, no push, no thread of its own, no line in live_feed.py / live_hub.py.
Everything is in memory (RING_MIN minutes) and is lost at a restart; only the WARNING of a long stall stays, in the log.

  run()                 one tick every TICK_SEC on the api's loop: how late each sleep woke up, the newest print lags
                        of `live_feed._lag`, and whether `live_hub` handled each 5-minute boundary
  LatencyMiddleware     request in -> `http.response.start`, per route TEMPLATE (never a path, query, symbol or email)
  payload(minutes)      what GET /health/loop serves (owner only, anyone else 404)
  stamps(day)           exchange / receipt / bar close / decision / delivery of the day's pushed A+ (Mongo READ, on demand)

Names read from the live modules (pinned by a test): `live_feed._lag`, `live_feed.feed_state`, `live_hub._view`,
`live_hub.BAR_CLOCK_LATE_MAX_SEC`, `chart_maps.gajjala.constants.PASS_CADENCE_SEC`. They are imported in run(), not at
module load, so this module can never stop main.py from importing.

Off switch: OBS_LOOP_METRICS=off (any word that is not on/1/true/yes). Every tick and note is fenced: FAULTS_MAX faults
in a row in one place turn the whole module off with one log line; a request never fails because of it.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from array import array
from bisect import bisect_left
from collections import deque
from datetime import date, datetime, timedelta
from itertools import islice
from types import SimpleNamespace
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from auth import current_user_email

log = logging.getLogger("observability.loop_metrics")
ET = ZoneInfo("America/New_York")

ENV = "OBS_LOOP_METRICS"                 # on when unset / "" / on / 1 / true / yes; any other value = off
ON_WORDS = ("", "on", "1", "true", "yes")
EDGES_MS = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000)   # MINE
RING_MIN = 1440                          # MINE: 24 h of minutes, in memory
TICK_SEC = 0.25                          # MINE: 1,000 lag samples a tick = 4,000 prints/s before any go unseen
FAULTS_MAX = 3                           # spec 3.1 item 9
UNMATCHED = "unmatched"
HUB_LOGGER = "live_hub"
PUSH_COLL = "push_history"
_U32 = 2 ** 32 - 1

NOTES = (
    "A percentile is the upper edge of its bucket, so it can read higher than the max. Times are ms, stall_s is seconds.",
    "Requests that wait in the kernel while the loop is frozen are not seen here; nor is a request that raised before answering.",
    "lower_bound: some prints were never seen after a freeze and are entered at the oldest kept lag, so read those "
    "numbers as 'at least'.",
)


def on() -> bool:
    return (os.getenv(ENV) or "").strip().lower() in ON_WORDS


# ── fixed-bucket histogram ──────────────────────────────────────────────────────────────────────────────────────
class Hist:
    """Fixed counts, O(1) add. Bucket i holds values <= EDGES_MS[i]; the last bucket holds everything above."""
    __slots__ = ("counts", "n", "max")

    def __init__(self):
        self.counts = array("I", bytes(4 * (len(EDGES_MS) + 1)))
        self.n = 0
        self.max = None

    def add(self, ms, n: int = 1) -> None:
        self.counts[bisect_left(EDGES_MS, ms)] += n
        self.n += n
        if self.max is None or ms > self.max:
            self.max = ms

    def pct(self, q) -> Optional[float]:
        """q in 0..100 -> the upper edge of the bucket that holds it (above the last edge: the max); None when empty."""
        if not self.n:
            return None
        need, seen = max(1, math.ceil(self.n * q / 100.0)), 0
        for i, c in enumerate(self.counts):
            seen += c
            if seen >= need:
                return float(EDGES_MS[i]) if i < len(EDGES_MS) else round(float(self.max), 1)
        return round(float(self.max), 1)

    def merge(self, other: "Hist") -> None:
        for i, c in enumerate(other.counts):
            self.counts[i] += c
        self.n += other.n
        if other.max is not None and (self.max is None or other.max > self.max):
            self.max = other.max

    def view(self) -> dict:
        return {"n": self.n, "p50": self.pct(50), "p95": self.pct(95), "p99": self.pct(99),
                "max": None if self.max is None else round(float(self.max), 1)}


# ── one minute ──────────────────────────────────────────────────────────────────────────────────────────────────
class _Minute:
    __slots__ = ("t", "loop", "stall_s", "over", "host_sleep_s", "prints", "unseen", "bars", "routes", "packed")

    def __init__(self, t: int):
        self.t = t
        self.loop, self.stall_s, self.over, self.host_sleep_s = Hist(), 0.0, 0, 0.0
        self.prints, self.unseen = Hist(), 0
        self.bars: list = []                    # (boundary "YYYY-MM-DD HH:MM:SS" ET, outcome, seconds late | None)
        self.routes: Optional[dict] = {}        # label -> Hist while the minute is open
        self.packed: Optional[array] = None     # the same, packed, once it is closed (keeps 24 h under 10 MB)


class _State:
    def __init__(self):
        self.off = False
        self.faults: dict = {}
        self.since: Optional[float] = None
        self.wall = time.time
        self.ring: deque = deque(maxlen=RING_MIN)
        self.paths: list = []                   # route id -> template
        self.path_id: dict = {}
        self.names = None                       # the live modules, set by run()
        self.trades: Optional[int] = None
        self.next_fire = None
        self.skips: dict = {}                   # "HH:MM:SS" -> seconds late, from the hub's own log line


_S = _State()


def reset() -> None:
    """Tests only."""
    global _S
    _S = _State()


def _pack(rec: _Minute) -> None:
    """Per route: id, max in 0.1 ms, number of used buckets, then (bucket, count) pairs."""
    out = array("I")
    for label, h in rec.routes.items():
        rid = _S.path_id.get(label)
        if rid is None:
            rid = _S.path_id[label] = len(_S.paths)
            _S.paths.append(label)
        used = [(i, c) for i, c in enumerate(h.counts) if c]
        out.extend((rid, min(_U32, max(0, int(round(h.max * 10)))), len(used)))
        for pair in used:
            out.extend(pair)
    rec.packed = out                            # before `routes` goes: a reader on another thread sees one or the other
    rec.routes = None


def _routes_of(rec: _Minute):
    routes = rec.routes
    if routes is not None:
        yield from dict(routes).items()
        return
    a, i = rec.packed, 0
    while i < len(a):
        h = Hist()
        h.max = a[i + 1] / 10.0
        for j in range(i + 3, i + 3 + 2 * a[i + 2], 2):
            h.counts[a[j]] = a[j + 1]
            h.n += a[j + 1]
        yield _S.paths[a[i]], h
        i += 3 + 2 * a[i + 2]


def _minute(wall: float) -> _Minute:
    t = int(wall // 60) * 60
    cur = _S.ring[-1] if _S.ring else None
    if cur is None or cur.t != t:
        if cur is not None and cur.routes is not None:
            _pack(cur)
        cur = _Minute(t)
        _S.ring.append(cur)
    return cur


# ── the fence ───────────────────────────────────────────────────────────────────────────────────────────────────
def _fault(where: str, exc: BaseException) -> None:
    n = _S.faults[where] = _S.faults.get(where, 0) + 1
    if n >= FAULTS_MAX and not _S.off:
        _S.off = True
        log.warning("loop metrics off: %d faults in a row in %s (%s)", n, where, type(exc).__name__)


def _fenced(where: str, fn, *args) -> None:
    if _S.off:
        return
    try:
        fn(*args)
        _S.faults[where] = 0
    except Exception as exc:                                    # noqa: BLE001 — a metric never breaks the api
        _fault(where, exc)


# ── the tick ────────────────────────────────────────────────────────────────────────────────────────────────────
def _lanes():
    """`api_offload.status()` as plain JSON, or None (module missing, or anything wrong with it)."""
    try:
        import api_offload

        def plain(o):
            if isinstance(o, Hist):
                return o.view()
            raise TypeError(type(o).__name__)
        return json.loads(json.dumps(api_offload.status(), default=plain))
    except Exception:                                           # noqa: BLE001
        return None


def _running_lanes() -> str:
    st = _lanes()
    if not isinstance(st, dict):
        return "unknown"
    lanes = st["lanes"] if isinstance(st.get("lanes"), dict) else st
    busy = {k: v["running"] for k, v in lanes.items() if isinstance(v, dict) and v.get("running")}
    return json.dumps(busy) if busy else "none"


def _note_loop(rec: _Minute, drift: float, host: float, period: float) -> None:
    """A stall of L is L, L - tick, L - 2 ticks ...: every tick that should have run counts, not one sample a stall."""
    drift = max(0.0, drift)
    for k in range(max(1, math.ceil(round(drift / period, 6)))):
        rec.loop.add((drift - k * period) * 1000.0)
    if drift >= period:                                         # at least one whole tick was missed
        rec.stall_s += drift
    if host >= period:                                          # the machine slept: wall moved, monotonic did not
        rec.host_sleep_s += host
    if drift > _S.names.hub.BAR_CLOCK_LATE_MAX_SEC:
        rec.over += 1
        log.warning("event loop stalled %.1f s (limit %g s); lanes running: %s", drift,
                    _S.names.hub.BAR_CLOCK_LATE_MAX_SEC, _running_lanes())


def _note_prints(rec: _Minute) -> None:
    feed = _S.names.feed
    trades, prev = int(feed.feed_state["trades"]), _S.trades
    _S.trades = trades
    if prev is None or trades <= prev:                          # first look, nothing new, or a counter that fell
        return
    new, lag = trades - prev, feed._lag
    kept = list(islice(reversed(lag), min(new, len(lag))))      # newest first
    for ms in kept:
        rec.prints.add(ms)
    # Only a FULL ring can have dropped one. The dropped came first and waited longest: count them at the oldest kept.
    unseen = new - len(kept) if kept and len(lag) == lag.maxlen else 0
    if unseen:
        rec.prints.add(kept[-1], unseen)
        rec.unseen += unseen


def _note_bar_clock(rec: _Minute) -> None:
    """`next_fire` moved = the hub handled the boundary it held: handed, or skipped when its own log line said so.
    More than one step = the boundaries between were lost with no line at all. Idle (None) = expect nothing."""
    nf, prev = _S.names.hub._view.get("next_fire"), _S.next_fire
    _S.next_fire = nf
    if nf is None or prev is None or nf <= prev:
        if nf != prev:
            _S.skips.clear()
        return
    fmt = "%Y-%m-%d %H:%M:%S"
    late = _S.skips.pop(prev.strftime("%H:%M:%S"), None)
    _S.skips.clear()
    if late is not None:
        rec.bars.append((prev.strftime(fmt), "skipped", round(float(late), 1)))
    elif logging.getLogger(HUB_LOGGER).isEnabledFor(logging.INFO):
        rec.bars.append((prev.strftime(fmt), "handed", None))
    else:                                                       # the skip line cannot reach us: never claim "handed"
        rec.bars.append((prev.strftime(fmt), "unknown", None))
    b = prev + timedelta(seconds=_S.names.cadence)
    while b < nf:
        rec.bars.append((b.strftime(fmt), "jumped", None))
        b += timedelta(seconds=_S.names.cadence)


def _tick(drift: float, host: float, wall: float, period: float) -> None:
    rec = _minute(wall)
    _note_loop(rec, drift, host, period)
    _note_prints(rec)
    _note_bar_clock(rec)


class _SkipHandler(logging.Handler):
    """Reads the hub's "bar clock skipped" line by its args: (boundary "HH:MM:SS", seconds late)."""

    def emit(self, record) -> None:
        _fenced("hub log", self._read, record.args)

    @staticmethod
    def _read(args) -> None:
        if isinstance(args, tuple) and len(args) == 2 and isinstance(args[0], str) and isinstance(args[1], float):
            try:
                datetime.strptime(args[0], "%H:%M:%S")
            except ValueError:
                return
            _S.skips[args[0]] = args[1]


def _load_names() -> None:
    import live_feed
    import live_hub
    from chart_maps.gajjala import constants as GC
    _S.names = SimpleNamespace(feed=live_feed, hub=live_hub, cadence=int(GC.PASS_CADENCE_SEC))


async def run(*, sleep=asyncio.sleep, mono=time.monotonic, wall=time.time, period: float = TICK_SEC) -> None:
    """The watcher (one task in the api lifespan). Returns at once when the module is off."""
    if not on() or _S.off:
        return
    try:
        _load_names()
    except Exception as exc:                                    # noqa: BLE001
        _S.off = True
        log.warning("loop metrics off: the live modules did not import (%s)", type(exc).__name__)
        return
    _S.wall = wall
    _S.since = _S.since or wall()
    handler = _SkipHandler(level=logging.INFO)
    logging.getLogger(HUB_LOGGER).addHandler(handler)
    try:
        while not _S.off:
            m0, w0 = mono(), wall()
            await sleep(period)
            m, w = mono() - m0, wall()
            _fenced("tick", _tick, m - period, (w - w0) - m, w, period)
    finally:
        logging.getLogger(HUB_LOGGER).removeHandler(handler)


# ── requests ────────────────────────────────────────────────────────────────────────────────────────────────────
def _note_request(scope, t0: float) -> None:
    ms = (time.monotonic() - t0) * 1000.0
    label = getattr(scope.get("route"), "path", None) or UNMATCHED
    routes = _minute(_S.wall()).routes
    h = routes.get(label)
    if h is None:
        h = routes[label] = Hist()
    h.add(ms)


class LatencyMiddleware:
    """Plain ASGI: every message and every exception passes through untouched (SSE included)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or _S.off:
            await self.app(scope, receive, send)
            return
        t0, started = time.monotonic(), False

        async def timed_send(message):
            nonlocal started
            if not started and message["type"] == "http.response.start":
                started = True
                _fenced("request", _note_request, scope, t0)
            await send(message)

        await self.app(scope, receive, timed_send)


# ── what the route serves ───────────────────────────────────────────────────────────────────────────────────────
def _iso_et(ts) -> Optional[str]:
    return None if ts is None else datetime.fromtimestamp(ts, tz=ET).isoformat(timespec="seconds")


def _loop_view(h: Hist, over: int, stall_s: float, host_s: float) -> dict:
    return {**h.view(), "stalls_over_limit": over, "stall_s": round(stall_s, 1), "host_sleep_s": round(host_s, 1)}


def _prints_view(h: Hist, unseen: int) -> dict:
    return {**h.view(), "unseen": unseen, "lower_bound": unseen > 0}


def _bars_view(bars: list) -> dict:
    return {k: sum(1 for b in bars if b[1] == k) for k in ("handed", "skipped", "jumped")}


def payload(minutes=60) -> dict:
    minutes = max(1, min(RING_MIN, int(minutes)))
    first = int(_S.wall() // 60) * 60 - (minutes - 1) * 60
    recs = [r for r in list(_S.ring) if r.t >= first]
    loop, prints, routes, bars, rows = Hist(), Hist(), {}, [], []
    for r in recs:
        loop.merge(r.loop)
        prints.merge(r.prints)
        mine = list(r.bars)
        bars += mine
        for label, h in _routes_of(r):
            routes.setdefault(label, Hist()).merge(h)
        rows.append({"t": _iso_et(r.t), "loop": _loop_view(r.loop, r.over, r.stall_s, r.host_sleep_s),
                     "prints": _prints_view(r.prints, r.unseen), "bar_clock": _bars_view(mine)})
    return {
        "on": on() and not _S.off, "since": _iso_et(_S.since),
        "loop": _loop_view(loop, sum(r.over for r in recs), sum(r.stall_s for r in recs),
                           sum(r.host_sleep_s for r in recs)),
        "prints": _prints_view(prints, sum(r.unseen for r in recs)),
        "bar_clock": {**_bars_view(bars),
                      "last": [{"boundary": b, "outcome": o, "late_s": late} for b, o, late in bars]},
        "routes": [{"path": p, **h.view()} for p, h in sorted(routes.items(), key=lambda kv: (-(kv[1].max or 0), kv[0]))],
        "lanes": _lanes(), "minutes": rows, "notes": list(NOTES),
    }


# ── the five stamps ─────────────────────────────────────────────────────────────────────────────────────────────
def _pushes(day: date) -> Optional[list]:
    """The day's `gajjala_setup` push rows, or None when there is no store. READ ONLY."""
    from chart_maps.gajjala import latency as L
    from chart_maps.gajjala import variant as V
    coll = L._coll(PUSH_COLL)
    if coll is None:
        return None
    start = datetime(day.year, day.month, day.day, tzinfo=ET)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=ET)
    kind = V.GG5.push_kind_setup
    return [r for r in L._find(coll, {"kind": kind, "ts_iso": {"$gte": start, "$lt": end}})
            if r.get("kind") == kind and isinstance(r.get("ts"), (int, float))
            and start.timestamp() <= r["ts"] < end.timestamp()]


def stamps(day=None) -> list:
    """One row per pushed live A+ of `day` (ISO, default today ET). Blocking reads: call it through a thread.
    A stamp that is not on file is null with its reason in `why`; one stamp never stands in for another."""
    from chart_maps.gajjala import latency as L
    d = date.fromisoformat(day) if isinstance(day, str) else (day or L._today_et(None))
    alerts = L.read_alerts([d.isoformat()])
    if not alerts:
        return []
    ids = [a["_id"] for a in alerts]
    lane, stream, pushes = L.read_lane(ids), L.read_stream(ids), _pushes(d)

    def iso(t):
        return None if t is None else t.astimezone(ET).isoformat(timespec="milliseconds")

    out = []
    for a in sorted(alerts, key=lambda r: (str(r.get("claimed_at") or ""), str(r["_id"]))):
        trig, why = (stream.get(a["_id"]) or {}).get("trigger") or {}, {}
        claim = L._utc(a.get("claimed_at"))
        t = {"t_exchange": L._utc(trig.get("print_t")), "t_receipt": L._utc(trig.get("recv_t")),
             "t_bar_close": L.close_of(a.get("entry_bar_t")), "t_decision": claim, "t_delivery": None}
        for k, text in (("t_exchange", "no trigger print with an exchange time on file"),
                        ("t_receipt", "no trigger print on file"),
                        ("t_bar_close", "the alert has no entry bar time"),
                        ("t_decision", "the alert has no claim time")):
            if t[k] is None:
                why[k] = text
        if pushes is None:
            why["t_delivery"] = "push history not readable"
        elif claim is None:
            why["t_delivery"] = "no claim time to match a push to"
        else:                                                   # history stores whole seconds: floor the claim the same way
            hits = [p for p in pushes if str(p.get("ticker") or "").upper() == str(a.get("symbol") or "").upper()
                    and p["ts"] >= int(claim.timestamp())]
            if len(hits) == 1:
                t["t_delivery"] = datetime.fromtimestamp(hits[0]["ts"], tz=ET)
            else:
                why["t_delivery"] = f"{len(hits)} pushes match, exactly 1 needed"
        out.append({"id": a["_id"], "symbol": a.get("symbol"), "setup": a.get("setup"),
                    "lane_state": (lane.get(a["_id"]) or {}).get("state"),
                    **{k: iso(v) for k, v in t.items()}, "why": why or None})
    return out


router = APIRouter(tags=["observability"])


@router.get("/health/loop")
async def health_loop(minutes: int = Query(60, description="how many minutes back, up to 24 h"),
                      want_stamps: bool = Query(False, alias="stamps", description="add today's five stamps"),
                      email: str = Depends(current_user_email)):
    """Loop lag, print lag, the bar clock and request latency of this api process. OWNER ONLY: anyone else gets 404."""
    from auth import is_admin_email                             # lazy: tests monkeypatch auth.is_admin_email
    if not is_admin_email(email if isinstance(email, str) else ""):
        raise HTTPException(status_code=404, detail="Not Found")

    def build():                                                # in a thread: a day of minutes takes a moment to add up
        out = payload(minutes)
        if want_stamps:
            out["stamps"] = stamps()
        return JSONResponse(out)
    return await asyncio.to_thread(build)


def install(app) -> bool:
    """Add the route and the middleware. Off, or any fault: adds nothing it can avoid and returns False; never raises."""
    if not on():
        return False
    try:
        app.include_router(router)
        app.add_middleware(LatencyMiddleware)
        _S.since = _S.since or _S.wall()
        return True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("loop metrics not installed (%s)", type(exc).__name__)
        return False


__all__ = ["ENV", "EDGES_MS", "RING_MIN", "TICK_SEC", "Hist", "LatencyMiddleware", "on", "install", "run", "payload",
           "stamps", "router", "reset"]
