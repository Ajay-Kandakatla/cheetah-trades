"""🔌 Remote MCP — the request guard in front of the SDK app (BUILD SPEC mcp-http 2026-12-24 §2.5–§2.8, §7, WP-1).

Ajay 2026-12-24: "I need our data to be accessed by agents directly through MCP instead of APP whcih is too slow now".

A raw ASGI middleware, pure stdlib, importable in Python 3.9. It imports NOTHING from `mcp_rs` (no tools → db import)
and no starlette / SDK. The verifier is injected and duck-typed: an exception carrying `code: str` and
`http_status: int` becomes that status with `{"error": code}`; any other exception becomes 503 `verify_error`.

Scope types: `lifespan` passes straight through; `websocket` is closed with 1008 (app and verifier never touched);
anything else is dropped. Inside an `http` scope the order is fixed (§7):
  1 path map (`/` → `/mcp`) and 404 · 2 health · (not configured → 503) · 3 pre-auth bucket · 4 auth (own thread pool)
  5 per-principal then global bucket · 6 POST only · 7 Origin · 8 Content-Type · 9 body cap · 10 strict JSON
  11 shape + JSON-RPC method allow-list · 12 tool name + arguments shape · 13 in-flight cap + FIFO queue · 14 replay
  15 audit line.
Steps 7-8 run before the body is read (the CSRF guard: Access converts the browser cookie into the JWT header).

The audit line (§2.7) carries only: a random rid, the principal kind + its 10-hex hash, an allow-listed rpc method,
an allow-listed tool name, the HTTP status, a fixed outcome code, ms and response bytes. Never an email, a JWT, a
header value, the body or argument values, a client ID in clear, the peer IP or an exception message.

Every limit default is MINE (spec §2.6, HIS CALL #7).

The queue (BUILD SPEC mcp-ctx 2026-12-24 §3.2, his follow-up #2): a call over the in-flight cap waits in ONE FIFO
queue (`max_queue` 8, `queue_wait` 20 s, both MINE, code defaults) instead of an instant 503. Only a full queue or an
expired wait is 503 `busy`. While queued the slot is raced against `receive()` (the body is already read, so the next
message is `http.disconnect`): a client that left gives up its place and no build runs. If the slot wins, the still
pending `receive()` is handed to the replay step, so no message is lost. A released slot goes to exactly one waiter.
No asyncio primitive is created in `__init__` (Python 3.9 binds a loop at creation): each waiter's future is created
in the running loop.

2026-12-24 (reliable MCP data, his words "Retain bounded concurrency and instrument queued calls"): the caps are
unchanged. `QueueStats` counts since start — calls queued, the wait of each call served after a wait (p50 / p95 /
max, nearest rank, whole ms), busy refusals by reason (`queue_full`, `wait_expired`), calls that left or were
cancelled while queued. Logged once a minute (`STATS_LOG_SEC`, a daemon thread started on the first request) and
served as `queue` in /healthz. No principal, no config value, no secret in either.
The audit outcome is the REAL one (it was `ok` whenever the app returned): an SDK answer of HTTP >= 400 is
`refused:sdk_http_<status>`, a JSON-RPC `error` body is `refused:sdk_rpc_error`, a tools/call result with
`isError: true` is `tool_error`, an app that sent nothing is `refused:no_response`.

2026-12-29 (Ajay "yes remove it"): the auth mode, ONE env name `MCP_HTTP_AUTH` (`load_auth_mode`). Absent or `access` =
everything above, unchanged. `open` = no login: step 4 names the caller `anon:<ref>` instead of calling the verifier; a
`cf-access-jwt-assertion` header is never looked at; every other step stays. ref = the first 10 hex of
sha256(per-process random salt + client address); the address is `Cf-Connecting-Ip` only when the TCP peer is the
tunnel side (loopback / private / link-local, LOCAL_NETS), else the TCP peer; an IPv6 address counts as its /64 network
(IPV6_BUCKET_PREFIX). The address is hashed at once, never stored, never logged.
Three differences of open mode, because no login stands in front of it: the caller's own bucket is taken BEFORE the
shared ones (`_take_open`: a caller over its own limit costs the others nothing), the whole body must arrive within
BODY_READ_SEC (else 408 `body_timeout`), and an answer given before the body was read closes the connection (an
unfinished request must not keep one of uvicorn's `limit_concurrency` places). Any other value = `invalid`: every path but health answers 503 `bad_auth_mode` (a typo never opens
the service), and the value itself is never echoed.
Open mode serves only the tools of `MCP_HTTP_OPEN_TOOLS` (`load_open_tools`; absent / blank = the caller's default); one
name that is not a known tool → nothing is served, 503 `bad_open_tools`. Access mode never reads that name. Health
carries `auth` (and `error`, the refusal code) only outside access mode, and in open mode `public_host`: `set`,
`not_set` (this machine only) or `invalid` (503 `not_configured`) — the word, never the host itself.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import math
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

log = logging.getLogger("mcp_rs.http_guard")

ALLOWED_METHODS = frozenset({
    "initialize", "server/discover", "ping", "tools/list", "tools/call", "resources/list",
    "resources/templates/list", "prompts/list",
    "notifications/initialized", "notifications/cancelled", "notifications/roots/list_changed",
})
PRINCIPAL_TABLE_MAX = 1024              # spec §2.6 (the auth_trust._WARN_KEYS_MAX memory-bound idea)
PRE_AUTH_RETRY_AFTER = 1                # spec §2.6 — `Retry-After: 1`
BUSY_RETRY_AFTER = 5                    # spec §2.6 — `Retry-After: 5`
VERIFY_THREAD_PREFIX = "mcp-guard-verify"
WEBSOCKET_POLICY_CLOSE = 1008
STATS_LOG_SEC = 60                      # his words "instrument queued calls": the counters, logged once a minute
OUTCOME_PEEK_BYTES = 131072             # MINE — the response bytes kept to read the real outcome (errors are small)
STATS_THREAD_NAME = "mcp-guard-stats"
BUSY_REASONS = ("queue_full", "wait_expired")

_CODE_RE = re.compile(r"[a-z][a-z0-9_]{0,47}")
_REF_RE = re.compile(r"[0-9a-f]{10}")
_PRINCIPAL_KINDS = ("user", "svc")
_REF_HEX = 10                           # = the length _REF_RE asks for (and access_jwt.h10 gives)

# the auth mode (2026-12-29)
AUTH_ENV = "MCP_HTTP_AUTH"
AUTH_ACCESS, AUTH_OPEN, AUTH_INVALID = "access", "open", "invalid"
ANON_KIND = "anon"                      # the one principal kind of open mode; access mode still refuses it
BAD_AUTH_MODE = "bad_auth_mode"
OPEN_TOOLS_ENV = "MCP_HTTP_OPEN_TOOLS"  # open mode only: a comma list of tool names
BAD_OPEN_TOOLS = "bad_open_tools"
HOST_SET, HOST_NOT_SET, HOST_INVALID = "set", "not_set", "invalid"      # health's `public_host`, open mode only
CLIENT_ADDRESS_HEADER = b"cf-connecting-ip"
# The peers whose Cf-Connecting-Ip is believed: loopback, private and link-local ranges by RFC (1122, 1918, 3927, 4193,
# 4291). Written out because `ipaddress.is_private` also holds documentation and benchmark ranges.
LOCAL_NETS = tuple(ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "::1/128", "fc00::/7", "fe80::/10"))
IPV6_BUCKET_PREFIX = 64                 # one ordinary IPv6 network is one caller (RFC 4291 interface id = 64 bits)
BODY_READ_SEC = 5.0                     # MINE, UNMEASURED — open mode only: the whole body must be here by then
_CLOSE = ((b"connection", b"close"),)
_RPC_ID_MAX = 128

# env name → (GuardConfig field, int|float). Names are MINE (the spec says "all env-tunable", names unspecified).
ENV_KEYS = {
    "MCP_HTTP_MAX_BODY": ("max_body", int),
    "MCP_HTTP_PRE_AUTH_CAP": ("pre_auth_cap", int),
    "MCP_HTTP_PRE_AUTH_REFILL": ("pre_auth_refill", float),
    "MCP_HTTP_BUCKET_CAP": ("bucket_cap", int),
    "MCP_HTTP_BUCKET_REFILL": ("bucket_refill", float),
    "MCP_HTTP_GLOBAL_CAP": ("global_cap", int),
    "MCP_HTTP_GLOBAL_REFILL": ("global_refill", float),
    "MCP_HTTP_MAX_INFLIGHT": ("max_inflight", int),
    "MCP_HTTP_VERIFY_WORKERS": ("verify_workers", int),
    # spec mcp-ctx §3.2 — code defaults; docker-compose.yml passes neither (like every name above), so in production
    # these two names do nothing today.
    "MCP_HTTP_MAX_QUEUE": ("max_queue", int),
    "MCP_HTTP_QUEUE_WAIT": ("queue_wait", float),
}


def load_auth_mode(env: Optional[Mapping[str, str]]) -> str:
    """AUTH_ACCESS when the name is absent or `access`, AUTH_OPEN when `open` (case-sensitive, after strip), else
    AUTH_INVALID — an empty string included. The value is never returned, so it cannot reach a log or a reply."""
    env = env or {}
    if AUTH_ENV not in env:
        return AUTH_ACCESS
    raw = env[AUTH_ENV]
    word = raw.strip() if isinstance(raw, str) else None
    return word if word in (AUTH_ACCESS, AUTH_OPEN) else AUTH_INVALID


def load_open_tools(env: Optional[Mapping[str, str]], *, known, default) -> Optional[Tuple[str, ...]]:
    """The tools open mode serves: absent or blank → `default`; else the comma list, each item stripped and matched
    exactly against `known`. One unknown or empty item → None (the caller refuses to serve; the word is never echoed)."""
    raw = (env or {}).get(OPEN_TOOLS_ENV)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        names = tuple(default)
    elif isinstance(raw, str):
        names = tuple(dict.fromkeys(n.strip() for n in raw.split(",")))
    else:
        return None
    return names if names and all(n in known for n in names) else None


def _ip_literal(raw: Any):
    """An IP address object from ONE literal (str or ASCII bytes; an IPv4-mapped IPv6 → its IPv4), else None."""
    try:
        s = raw.decode("ascii") if isinstance(raw, bytes) else raw
        if not isinstance(s, str) or "%" in s:
            return None
        ip = ipaddress.ip_address(s.strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def _bucket_address(ip) -> str:
    """The text that is hashed for one address: IPv4 whole, IPv6 its /64 network."""
    if ip.version == 6:
        return str(ipaddress.ip_network((ip, IPV6_BUCKET_PREFIX), strict=False))
    return str(ip)


def _client_address(scope: Mapping[str, Any], headers: Sequence[Tuple[bytes, bytes]]) -> str:
    """Open mode only; its answer goes straight into the salted hash. `Cf-Connecting-Ip` counts only when the TCP
    peer is in LOCAL_NETS and the header is exactly one valid literal; anything else → the TCP peer. An IPv6 address
    is given as its /64 network (`_bucket_address`)."""
    client = scope.get("client")
    peer = client[0] if isinstance(client, (tuple, list)) and client and isinstance(client[0], str) else ""
    peer_ip = _ip_literal(peer.partition("%")[0])                   # a link-local peer can carry a zone (`%eth0`)
    if peer_ip is not None and any(peer_ip in net for net in LOCAL_NETS):
        vals = _header_values(headers, CLIENT_ADDRESS_HEADER)
        told = _ip_literal(vals[0]) if len(vals) == 1 else None
        if told is not None:
            return _bucket_address(told)
    return _bucket_address(peer_ip) if peer_ip is not None else peer


class _Anon:
    """The open-mode principal: kind `anon` and the salted ref, nothing else."""
    __slots__ = ("kind", "ref")

    def __init__(self, ref: str) -> None:
        self.kind, self.ref = ANON_KIND, ref


def _parse_positive(raw: Any, kind: type) -> Optional[float]:
    """A strictly positive finite number from an env string, or None (→ the default is kept)."""
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    try:
        if kind is int:
            if not re.fullmatch(r"[0-9]{1,9}", s):
                return None
            v: float = int(s)
        else:
            if not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,6})?", s):
                return None
            v = float(s)
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return v


@dataclass(frozen=True)
class GuardConfig:
    tool_names: frozenset
    max_body: int = 65536
    pre_auth_cap: int = 20
    pre_auth_refill: float = 10.0
    bucket_cap: int = 20
    bucket_refill: float = 0.5
    global_cap: int = 60
    global_refill: float = 2.0
    max_inflight: int = 4
    verify_workers: int = 2
    max_queue: int = 8                  # spec mcp-ctx §3.2 (MINE) — 4 + 8 stays under uvicorn limit_concurrency 16
    queue_wait: float = 20.0            # spec mcp-ctx §3.2 (MINE) — seconds a queued call waits for a slot
    mcp_path: str = "/mcp"
    health_path: str = "/healthz"
    allowed_origins: Tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        names = frozenset(self.tool_names)
        if not names or not all(isinstance(n, str) and n for n in names):
            raise ValueError("tool_names must be a non-empty set of str")
        object.__setattr__(self, "tool_names", names)
        origins = tuple(self.allowed_origins)
        if not all(isinstance(o, str) and o for o in origins):
            raise ValueError("allowed_origins must be str")
        object.__setattr__(self, "allowed_origins", origins)
        for name in ("max_body", "pre_auth_cap", "bucket_cap", "global_cap", "max_inflight", "verify_workers",
                     "max_queue"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
                raise ValueError(f"{name} must be a positive int")
        for name in ("pre_auth_refill", "bucket_refill", "global_refill", "queue_wait"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                raise ValueError(f"{name} must be a positive finite number")

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]], *, tool_names, allowed_origins=()) -> "GuardConfig":
        """Defaults, overridden only by a valid strictly positive env value (an invalid one keeps the default)."""
        env = env or {}
        kw = {}
        for key, (attr, kind) in ENV_KEYS.items():
            v = _parse_positive(env.get(key), kind)
            if v is not None:
                kw[attr] = int(v) if kind is int else float(v)
        return cls(tool_names=frozenset(tool_names), allowed_origins=tuple(allowed_origins), **kw)


class _Bucket:
    __slots__ = ("cap", "refill", "tokens", "last")

    def __init__(self, cap: int, refill: float, now: float) -> None:
        self.cap, self.refill, self.tokens, self.last = float(cap), float(refill), float(cap), now

    def take(self, now: float) -> Optional[int]:
        """None when a token was taken; else the whole seconds (≥ 1) until one is available."""
        self.tokens = min(self.cap, self.tokens + max(0.0, now - self.last) * self.refill)
        self.last = max(self.last, now)
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return None
        return max(1, int(math.ceil((1.0 - self.tokens) / self.refill)))


def _nearest_rank(hist: dict, n: int, pct: float) -> Optional[int]:
    """The nearest-rank percentile of a {ms: count} histogram holding n values (None when n == 0)."""
    if n <= 0:
        return None
    rank = max(1, int(math.ceil(pct / 100.0 * n)))
    seen = 0
    for ms in sorted(hist):
        seen += hist[ms]
        if seen >= rank:
            return ms
    return max(hist)


class QueueStats:
    """Counters since start of the in-flight queue (thread-safe). The wait histogram is keyed by whole ms, clamped
    at the queue wait (so it is bounded: at most queue_wait*1000 + 1 keys); `max` is the exact largest wait."""

    def __init__(self, clock, wait_cap_ms: int) -> None:
        self._clock = clock
        self._t0 = clock()
        self._cap = max(0, int(wait_cap_ms))
        self._lock = threading.Lock()
        self.queued_n = 0
        self.served_after_wait_n = 0
        self.left_while_queued_n = 0
        self.cancelled_while_queued_n = 0
        self.busy = {r: 0 for r in BUSY_REASONS}
        self._hist: dict = {}
        self._max: Optional[int] = None

    def queued(self) -> None:
        with self._lock:
            self.queued_n += 1

    def served(self, wait_ms: float) -> None:
        ms = max(0, int(round(wait_ms)))
        with self._lock:
            self.served_after_wait_n += 1
            k = min(ms, self._cap)
            self._hist[k] = self._hist.get(k, 0) + 1
            self._max = ms if self._max is None else max(self._max, ms)

    def refused(self, reason: str) -> None:
        if reason not in self.busy:
            raise ValueError("unknown busy reason")
        with self._lock:
            self.busy[reason] += 1

    def left(self) -> None:
        with self._lock:
            self.left_while_queued_n += 1

    def cancelled(self) -> None:
        with self._lock:
            self.cancelled_while_queued_n += 1

    def snapshot(self) -> dict:
        with self._lock:
            n = self.served_after_wait_n
            return {"since_start_sec": max(0, int(self._clock() - self._t0)), "queued_n": self.queued_n,
                    "served_after_wait_n": n,
                    "wait_ms": {"p50": _nearest_rank(self._hist, n, 50), "p95": _nearest_rank(self._hist, n, 95),
                                "max": self._max},
                    "busy": dict(self.busy), "left_while_queued_n": self.left_while_queued_n,
                    "cancelled_while_queued_n": self.cancelled_while_queued_n}


def _real_outcome(status: int, peek: bytes, truncated: bool, rpc: str) -> str:
    """The audit outcome of an app answer that returned normally (module docstring)."""
    if not status:
        return "refused:no_response"
    if status >= 400:
        return "refused:sdk_http_%d" % status if 400 <= status <= 599 else "refused:sdk_http_other"
    if truncated or not peek:
        return "ok"
    try:
        doc = json.loads(peek.decode("utf-8"))
    except Exception:                                               # noqa: BLE001 — not JSON (e.g. SSE): no read
        return "ok"
    if isinstance(doc, dict):
        if "error" in doc:
            return "refused:sdk_rpc_error"
        res = doc.get("result")
        if rpc == "tools/call" and isinstance(res, dict) and res.get("isError") is True:
            return "tool_error"
    return "ok"


class _Refused(Exception):
    def __init__(self, status: int, code: str, headers: Sequence[Tuple[bytes, bytes]] = (), rpc_code: Optional[int] = None,
                 rpc_id: Any = None) -> None:
        super().__init__(code)
        self.status, self.code, self.headers, self.rpc_code, self.rpc_id = status, code, tuple(headers), rpc_code, rpc_id


class _Disconnected(Exception):
    pass


def _no_dupes(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate key")
    return dict(pairs)


def _refuse_constant(_s):
    raise ValueError("non-finite constant")


def _finite_float(s):
    v = float(s)
    if not math.isfinite(v):
        raise ValueError("non-finite number")
    return v


def strict_json_loads(body: bytes) -> Any:
    """UTF-8 only; refuses a duplicate key at any depth and NaN / Infinity / -Infinity / overflowing floats."""
    text = body.decode("utf-8")
    return json.loads(text, object_pairs_hook=_no_dupes, parse_constant=_refuse_constant, parse_float=_finite_float)


def _header_values(headers: Sequence[Tuple[bytes, bytes]], name: bytes) -> list:
    return [v for k, v in headers if k.lower() == name]


def _safe_rpc_id(msg: dict) -> Any:
    rid = msg.get("id")
    if isinstance(rid, bool):
        return None
    if isinstance(rid, int):
        return rid
    if isinstance(rid, str) and len(rid) <= _RPC_ID_MAX:
        return rid
    return None


class Guard:
    def __init__(self, app, verify: Callable[[Sequence[Tuple[bytes, bytes]]], Any], cfg: GuardConfig, *,
                 configured: bool, certs_state: Callable[[], str] = lambda: "empty", clock=time.monotonic,
                 logger=None, auth: str = AUTH_ACCESS, refusal: Optional[str] = None,
                 host_state: Optional[str] = None) -> None:
        """`auth` = load_auth_mode's word. `refusal` = a code the caller found at start (BAD_OPEN_TOOLS): every path
        but health answers 503 with it. `host_state` = one of the HOST_* words, shown in open mode's health only."""
        if not isinstance(cfg, GuardConfig):
            raise TypeError("cfg must be a GuardConfig")
        self.app = app
        self._verify = verify
        self.cfg = cfg
        self._auth = auth if auth in (AUTH_ACCESS, AUTH_OPEN) else AUTH_INVALID
        self._refusal = BAD_AUTH_MODE if self._auth == AUTH_INVALID else refusal
        self._configured = configured is True and self._refusal is None
        self._host_state = host_state if host_state in (HOST_SET, HOST_NOT_SET, HOST_INVALID) else None
        self._salt = secrets.token_bytes()      # per process, never logged: an anon ref cannot be rebuilt from an address
        self._certs_state = certs_state
        self._clock = clock
        self._log = logger if logger is not None else log
        self._pool = ThreadPoolExecutor(max_workers=cfg.verify_workers, thread_name_prefix=VERIFY_THREAD_PREFIX)
        self._lock = threading.Lock()
        now = clock()
        self._pre_auth = _Bucket(cfg.pre_auth_cap, cfg.pre_auth_refill, now)
        self._global = _Bucket(cfg.global_cap, cfg.global_refill, now)
        self._buckets: "OrderedDict[str, _Bucket]" = OrderedDict()
        self._inflight = 0
        self._waiters: deque = deque()          # FIFO of asyncio futures, each created in the running loop
        self.stats = QueueStats(clock, int(math.ceil(cfg.queue_wait * 1000)))
        self._stats_stop: Any = None              # a threading stop flag, made with the thread (first request)
        self._stats_thread: Optional[threading.Thread] = None
        self._closed = False

    # ------------------------------------------------------------------ helpers
    @property
    def principal_table_size(self) -> int:
        return len(self._buckets)

    @property
    def inflight(self) -> int:
        return self._inflight

    @property
    def queued(self) -> int:
        return sum(1 for w in self._waiters if not w.done())

    def close(self) -> None:
        with self._lock:
            self._closed = True
            stop = self._stats_stop
        if stop is not None:
            stop.set()
        self._pool.shutdown(wait=False)

    def queue_stats(self) -> dict:
        """The counters since start + the in-flight and queued counts now (served in /healthz as `queue`)."""
        snap = self.stats.snapshot()
        with self._lock:
            snap["inflight"] = self._inflight
            snap["queued_now"] = sum(1 for w in self._waiters if not w.done())
        return snap

    def log_queue_stats(self) -> None:
        """ONE line of counters (no principal, no config value)."""
        q = self.queue_stats()
        w = q["wait_ms"]
        try:
            self._log.info("mcp_http_queue since_start_sec=%d queued_n=%d served_after_wait_n=%d wait_ms_p50=%s "
                           "wait_ms_p95=%s wait_ms_max=%s busy_queue_full=%d busy_wait_expired=%d "
                           "left_while_queued_n=%d cancelled_while_queued_n=%d inflight=%d queued_now=%d",
                           q["since_start_sec"], q["queued_n"], q["served_after_wait_n"],
                           "-" if w["p50"] is None else w["p50"], "-" if w["p95"] is None else w["p95"],
                           "-" if w["max"] is None else w["max"], q["busy"]["queue_full"],
                           q["busy"]["wait_expired"], q["left_while_queued_n"], q["cancelled_while_queued_n"],
                           q["inflight"], q["queued_now"])
        except Exception:                                           # noqa: BLE001 — logging never breaks a request
            pass

    def _stats_loop(self, stop) -> None:
        while not stop.wait(STATS_LOG_SEC):
            self.log_queue_stats()

    def _start_stats(self) -> None:
        """The once-a-minute logger, started on the first request (never in `__init__`), once; never after close."""
        if self._stats_thread is not None:
            return
        with self._lock:
            if self._stats_thread is not None or self._closed:
                return
            stop = threading.Event()
            t = threading.Thread(target=self._stats_loop, args=(stop,), name=STATS_THREAD_NAME, daemon=True)
            self._stats_stop, self._stats_thread = stop, t
        t.start()

    def _take_pre_auth(self) -> Optional[int]:
        with self._lock:
            return self._pre_auth.take(self._clock())

    def _bucket_of(self, key: str, now: float) -> _Bucket:
        """The caller's own bucket, made on first sight (the caller holds the lock)."""
        b = self._buckets.get(key)
        if b is None:
            b = _Bucket(self.cfg.bucket_cap, self.cfg.bucket_refill, now)
            self._buckets[key] = b
            while len(self._buckets) > PRINCIPAL_TABLE_MAX:
                self._buckets.popitem(last=False)
        else:
            self._buckets.move_to_end(key)
        return b

    def _take_principal(self, key: str) -> Tuple[Optional[int], Optional[int]]:
        with self._lock:
            now = self._clock()
            wait = self._bucket_of(key, now).take(now)
            if wait is not None:
                return wait, None
            return None, self._global.take(now)

    def _take_open(self, key: str) -> Optional[Tuple[str, int]]:
        """Open mode's steps 3 and 5: the caller's own bucket first, then the shared ones. (refusal code, whole
        seconds) or None. A caller over its own limit takes nothing from a shared bucket."""
        with self._lock:
            now = self._clock()
            wait = self._bucket_of(key, now).take(now)
            if wait is not None:
                return "rate_limited", wait
            if self._pre_auth.take(now) is not None:
                return "pre_auth_rate_limited", PRE_AUTH_RETRY_AFTER
            wait = self._global.take(now)
            return None if wait is None else ("global_rate_limited", wait)

    def _release(self) -> None:
        """Free one in-flight slot: hand it to exactly ONE live waiter (the in-flight count stays), else decrement."""
        with self._lock:
            while self._waiters:
                w = self._waiters.popleft()
                if not w.done():
                    w.set_result(True)
                    return
            self._inflight -= 1

    def _forget(self, fut) -> bool:
        """A waiter gives up its place. True when the slot had ALREADY been handed to it (the caller must release)."""
        with self._lock:
            try:
                self._waiters.remove(fut)
            except ValueError:
                pass
            if fut.done() and not fut.cancelled():
                return True
            fut.cancel()
            return False

    async def _acquire(self, receive) -> Tuple[Optional[str], Any]:
        """Step 13. Returns (None, pending) once a slot is held, where `pending` is None, the still-pending
        `receive()` task, or the message it already returned (all handed to the replay step); else (code, None) with
        code `busy` (queue full / wait expired) or `client_disconnect` (the client left while queued)."""
        cfg = self.cfg
        with self._lock:
            if self._inflight < cfg.max_inflight and not any(not w.done() for w in self._waiters):
                self._inflight += 1
                return None, None
            if sum(1 for w in self._waiters if not w.done()) >= cfg.max_queue:
                full = True
            else:
                full = False
                fut = asyncio.get_running_loop().create_future()
                self._waiters.append(fut)
        if full:
            self.stats.refused("queue_full")
            return "busy", None
        self.stats.queued()
        tq = time.perf_counter()
        recv_task = asyncio.ensure_future(receive())
        pending: Any = recv_task
        try:
            deadline = time.monotonic() + cfg.queue_wait
            watch = {fut, recv_task}
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                done, _ = await asyncio.wait(watch, timeout=left, return_when=asyncio.FIRST_COMPLETED)
                if recv_task in done and recv_task in watch:
                    watch.discard(recv_task)
                    try:
                        msg = recv_task.result()
                    except Exception:                               # noqa: BLE001 — a broken receive = gone
                        msg = {"type": "http.disconnect"}
                    if not isinstance(msg, dict) or msg.get("type") == "http.disconnect":
                        if self._forget(fut):                       # both finished together: disconnect wins
                            self._release()
                        self.stats.left()
                        return "client_disconnect", None
                    pending = msg                                   # not a disconnect: keep it for the replay
                if fut in done:
                    self.stats.served((time.perf_counter() - tq) * 1000.0)
                    return None, pending
            if self._forget(fut):                                   # granted at the deadline: keep the slot
                self.stats.served((time.perf_counter() - tq) * 1000.0)
                return None, pending
            if isinstance(pending, asyncio.Future):
                pending.cancel()
            self.stats.refused("wait_expired")
            return "busy", None
        except asyncio.CancelledError:
            if self._forget(fut):
                self._release()
            if isinstance(pending, asyncio.Future):
                pending.cancel()
            self.stats.cancelled()
            raise

    def _certs(self) -> str:
        try:
            v = self._certs_state()
        except Exception:                                           # noqa: BLE001 — health never fails on it
            return "empty"
        return v if v in ("ok", "empty") else "empty"

    @staticmethod
    async def _respond(send, status: int, payload: dict, extra: Sequence[Tuple[bytes, bytes]] = ()) -> int:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii")),
                   (b"cache-control", b"no-store")]
        headers.extend(extra)
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})
        return len(body)

    def _audit(self, rid: str, principal: str, rpc: str, tool: str, status: int, outcome: str, t0: float,
               nbytes: int, wait_ms: int = 0) -> None:
        ms = int(round((time.perf_counter() - t0) * 1000))
        try:
            self._log.info("mcp_http rid=%s principal=%s rpc=%s tool=%s http=%d outcome=%s ms=%d wait_ms=%d "
                           "resp_bytes=%d", rid, principal, rpc, tool, status, outcome, ms, int(wait_ms), nbytes)
        except Exception:                                           # noqa: BLE001 — logging never breaks a request
            pass

    def _principal_key(self, p: Any) -> Optional[str]:
        kind, ref = getattr(p, "kind", None), getattr(p, "ref", None)
        kinds = (ANON_KIND,) if self._auth == AUTH_OPEN else _PRINCIPAL_KINDS
        if kind not in kinds or not isinstance(ref, str) or not _REF_RE.fullmatch(ref):
            return None
        return f"{kind}:{ref}"

    def _anon_principal(self, scope, headers) -> _Anon:
        """Open mode's step 4: no verifier, no JWT header, only the salted hash of the client address."""
        raw = _client_address(scope, headers).encode("utf-8", "replace")
        return _Anon(hashlib.sha256(self._salt + raw).hexdigest()[:_REF_HEX])

    # ------------------------------------------------------------------ ASGI
    async def __call__(self, scope, receive, send) -> None:
        stype = scope.get("type") if isinstance(scope, dict) else None
        if stype == "lifespan":
            await self.app(scope, receive, send)
            return
        if stype == "websocket":
            await send({"type": "websocket.close", "code": WEBSOCKET_POLICY_CLOSE})
            self._audit(secrets.token_hex(4), "none:-", "-", "-", 0, "refused:websocket", time.perf_counter(), 0)
            return
        if stype != "http":
            return
        await self._http(scope, receive, send)

    async def _http(self, scope, receive, send) -> None:
        self._start_stats()
        t0 = time.perf_counter()
        rid = secrets.token_hex(4)
        st = {"principal": "none:-", "rpc": "-", "tool": "-", "status": 0, "outcome": "ok", "bytes": 0, "wait_ms": 0,
              "peek": [], "peek_cut": False}
        cfg = self.cfg
        open_mode = self._auth == AUTH_OPEN
        body_read = False
        rpc_id: Any = None

        async def refuse(exc: _Refused) -> None:
            if exc.rpc_code is not None:
                payload = {"jsonrpc": "2.0", "id": exc.rpc_id, "error": {"code": exc.rpc_code, "message": exc.code}}
            else:
                payload = {"error": exc.code}
            extra = tuple(exc.headers) + (_CLOSE if open_mode and not body_read else ())
            st["bytes"] = await self._respond(send, exc.status, payload, extra)
            st["status"], st["outcome"] = exc.status, f"refused:{exc.code}"

        try:
            try:
                path = scope.get("path")
                method = scope.get("method")
                headers = list(scope.get("headers") or [])
                # 1 path map and 404
                if path == "/":
                    path = cfg.mcp_path
                if path == cfg.health_path:
                    # 2 health
                    if method != "GET":
                        raise _Refused(405, "method_not_allowed", [(b"allow", b"GET")])
                    payload = {"ok": True, "configured": self._configured, "tools": len(cfg.tool_names),
                               "certs": self._certs(), "queue": self.queue_stats()}
                    if self._auth != AUTH_ACCESS:                   # access mode: byte-identical to before
                        payload["auth"] = self._auth
                        if open_mode and self._host_state is not None:
                            payload["public_host"] = self._host_state
                        if self._refusal is not None:
                            payload.update(tools=0, error=self._refusal)
                    st["bytes"] = await self._respond(send, 200, payload, _CLOSE if open_mode else ())
                    st["status"] = 200
                    return
                if self._refusal is not None:
                    raise _Refused(503, self._refusal)
                if path != cfg.mcp_path:
                    raise _Refused(404, "not_found")
                if not self._configured:
                    raise _Refused(503, "not_configured")
                # 3 pre-auth bucket (the verifier is not called when it trips; open mode takes it in step 5)
                if not open_mode and self._take_pre_auth() is not None:
                    raise _Refused(429, "pre_auth_rate_limited", [(b"retry-after", str(PRE_AUTH_RETRY_AFTER).encode())])
                # 4 auth on the guard's own pool (open mode: no login, the caller is its salted ref)
                loop = asyncio.get_running_loop()
                try:
                    if open_mode:
                        principal = self._anon_principal(scope, headers)
                    else:
                        principal = await loop.run_in_executor(self._pool, self._verify, list(headers))
                except asyncio.CancelledError:
                    raise
                except Exception as e:                              # noqa: BLE001 — duck-typed refusal
                    code, status = getattr(e, "code", None), getattr(e, "http_status", None)
                    if (isinstance(code, str) and _CODE_RE.fullmatch(code) and isinstance(status, int)
                            and not isinstance(status, bool) and 400 <= status <= 599):
                        raise _Refused(status, code)
                    raise _Refused(503, "verify_error")
                key = self._principal_key(principal)
                if key is None:
                    raise _Refused(503, "verify_error")
                st["principal"] = key
                # 5 per-principal bucket, then global (open mode: own bucket, pre-auth, global)
                if open_mode:
                    over = self._take_open(key)
                    if over is not None:
                        raise _Refused(429, over[0], [(b"retry-after", str(over[1]).encode())])
                    p_wait = g_wait = None
                else:
                    p_wait, g_wait = self._take_principal(key)
                if p_wait is not None:
                    raise _Refused(429, "rate_limited", [(b"retry-after", str(p_wait).encode())])
                if g_wait is not None:
                    raise _Refused(429, "global_rate_limited", [(b"retry-after", str(g_wait).encode())])
                # 6 POST only
                if method != "POST":
                    raise _Refused(405, "method_not_allowed", [(b"allow", b"POST")])
                # 7 Origin (absent passes; >1 or not exactly listed → 403) — before the body is read
                origins = _header_values(headers, b"origin")
                if len(origins) > 1:
                    raise _Refused(403, "origin_refused")
                if origins:
                    if origins[0].decode("latin-1") not in cfg.allowed_origins:
                        raise _Refused(403, "origin_refused")
                # 8 Content-Type: exactly one, media type application/json (parameters allowed)
                ctypes = _header_values(headers, b"content-type")
                if len(ctypes) != 1:
                    raise _Refused(415, "unsupported_media_type")
                media = ctypes[0].decode("latin-1").split(";", 1)[0].strip().lower()
                if media != "application/json":
                    raise _Refused(415, "unsupported_media_type")
                # 9 body cap — the declared length first, then a streaming count
                lens = _header_values(headers, b"content-length")
                if len(lens) > 1:
                    raise _Refused(400, "bad_content_length")
                if lens:
                    raw = lens[0].decode("latin-1").strip()
                    if not re.fullmatch(r"[0-9]{1,19}", raw):
                        raise _Refused(400, "bad_content_length")
                    if int(raw) > cfg.max_body:
                        raise _Refused(413, "payload_too_large")
                chunks, total = [], 0
                deadline = loop.time() + BODY_READ_SEC
                while True:
                    if open_mode:
                        try:
                            msg = await asyncio.wait_for(receive(), max(0.0, deadline - loop.time()))
                        except asyncio.TimeoutError:
                            raise _Refused(408, "body_timeout")
                    else:
                        msg = await receive()
                    if msg.get("type") != "http.request":
                        raise _Disconnected()
                    part = msg.get("body") or b""
                    total += len(part)
                    if total > cfg.max_body:
                        raise _Refused(413, "payload_too_large")
                    chunks.append(part)
                    if not msg.get("more_body", False):
                        break
                body = b"".join(chunks)
                body_read = True
                # 10 strict JSON
                try:
                    doc = strict_json_loads(body)
                except Exception:                                   # noqa: BLE001 — any parse failure is -32700
                    raise _Refused(400, "parse_error", rpc_code=-32700)
                # 11 shape and method allow-list
                if not isinstance(doc, dict):
                    raise _Refused(400, "invalid_request", rpc_code=-32600)
                rpc_id = _safe_rpc_id(doc)
                rpc_method = doc.get("method")
                if not isinstance(rpc_method, str):
                    raise _Refused(400, "invalid_request", rpc_code=-32600, rpc_id=rpc_id)
                if rpc_method in ALLOWED_METHODS:
                    st["rpc"] = rpc_method
                else:
                    st["rpc"] = "other"
                params = doc.get("params", None) if "params" in doc else {}
                if not isinstance(params, dict):
                    raise _Refused(400, "invalid_params", rpc_code=-32602, rpc_id=rpc_id)
                if rpc_method not in ALLOWED_METHODS:
                    raise _Refused(400, "method_not_found", rpc_code=-32601, rpc_id=rpc_id)
                # 12 tool name and arguments shape
                if rpc_method == "tools/call":
                    name = params.get("name")
                    if not (isinstance(name, str) and name in cfg.tool_names):
                        raise _Refused(400, "unknown_tool", rpc_code=-32602, rpc_id=rpc_id)
                    st["tool"] = name
                    if "arguments" in params and not isinstance(params["arguments"], dict):
                        raise _Refused(400, "bad_arguments", rpc_code=-32602, rpc_id=rpc_id)
                # 13 in-flight cap, then the FIFO queue (spec mcp-ctx §3.2)
                tq = time.perf_counter()
                code, pending = await self._acquire(receive)
                st["wait_ms"] = int(round((time.perf_counter() - tq) * 1000))
                if code == "client_disconnect":
                    raise _Disconnected()
                if code is not None:
                    raise _Refused(503, "busy", [(b"retry-after", str(BUSY_RETRY_AFTER).encode())])
            except _Refused as exc:
                await refuse(exc)
                return
            except _Disconnected:
                st["outcome"] = "refused:client_disconnect"
                return
            except asyncio.CancelledError:
                st["outcome"] = "refused:cancelled"
                raise
            except Exception:
                st["outcome"] = "refused:internal_error"
                raise
            # 14 replay
            try:
                await self._call_app(scope, path, headers, body, receive, send, st, pending)
                st["outcome"] = _real_outcome(st["status"], b"".join(st["peek"]), st["peek_cut"], st["rpc"])
            except asyncio.CancelledError:
                st["outcome"] = "refused:cancelled"
                raise
            except Exception:
                st["outcome"] = "refused:app_error"
                if not st["status"]:
                    st["status"] = 500
                raise
            finally:
                self._release()
        finally:
            # 15 the audit line
            self._audit(rid, st["principal"], st["rpc"], st["tool"], st["status"], st["outcome"], t0, st["bytes"],
                        st["wait_ms"])

    async def _call_app(self, scope, path: str, headers: list, body: bytes, receive, send, st: dict,
                        pending: Any = None) -> None:
        """`pending` (from the queue) = None, the still-pending `receive()` task, or the message it returned: it is
        the app's SECOND message, so nothing the client sent while queued is lost."""
        new_headers = [(k, v) for k, v in headers if k.lower() not in (b"content-length", b"transfer-encoding")]
        new_headers.append((b"content-length", str(len(body)).encode("ascii")))
        app_scope = dict(scope)
        app_scope["headers"] = new_headers
        if scope.get("path") != path:
            app_scope["path"] = path
            app_scope["raw_path"] = path.encode("ascii")
        replayed = {"done": False, "pending": pending}

        async def replay_receive():
            if not replayed["done"]:
                replayed["done"] = True
                return {"type": "http.request", "body": body, "more_body": False}
            held, replayed["pending"] = replayed["pending"], None
            if isinstance(held, asyncio.Future):
                return await held
            if isinstance(held, dict):
                return held
            return await receive()

        async def counting_send(message):
            t = message.get("type")
            if t == "http.response.start":
                st["status"] = int(message.get("status") or 0)
            elif t == "http.response.body":
                part = message.get("body") or b""
                st["bytes"] += len(part)
                if not st["peek_cut"]:
                    if st["bytes"] <= OUTCOME_PEEK_BYTES:
                        st["peek"].append(bytes(part))
                    else:
                        st["peek"], st["peek_cut"] = [], True
            await send(message)

        try:
            await self.app(app_scope, replay_receive, counting_send)
        finally:
            left = replayed["pending"]
            if isinstance(left, asyncio.Future):                    # the app never asked again: nothing to deliver
                if left.done():
                    if not left.cancelled():
                        left.exception()                            # retrieve it: no "never retrieved" warning
                else:
                    left.cancel()
