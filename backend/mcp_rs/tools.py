"""🔌 The read-only tools as plain functions (BUILD SPEC mcp 2026-12-24 §4.5; SPEC v2 mcp-ctx 2026-12-24 §2, §3.3,
§3.4). `server.py` only wraps them.

Every tool: validate the arguments (no DB call) → `acc.ping()` (a failure → `unavailable`, nothing is built or read)
→ read / build under ONE threading.Lock with a 25 s wall timeout (→ `fault`, code `timeout`) → the envelope.
One log line per call (§4.7): tool, board, sub, status, code, pass age, ms — never an argument value beyond a validated
board / sub (an unknown sub logs as `unknown`, never the word), never a URL, a db name, an exception message or an env
value.

Ten tools (SPEC v2 §2; the ninth, `get_scan_rules`, spec sepa_short_term v2.1 §7 WP-6, 2026-12-24; the tenth,
`get_quote` → mcp_rs.quote, 2026-12-29): the board tools
`list_setups` / `get_setup` / `source_status`, the rules tool `get_scan_rules` (a module of constants: no store, no
ping, no lock) and six readers
(`list_signal_events` → mcp_rs.events, `get_entry_context` → entry_context, `get_ticker_context` → ticker_context —
its section `short_term` is the SEPA Short Term rows of one name —,
`get_breakout_history` → breakouts, `list_board` → lists), each imported lazily by name and called as
`read(rdb, now, args)` with the validated arguments; a reader's status is overridden with `fault` / `partial` from the
call's ReadLog exactly as `judge` does for the boards.

Paging (SPEC v2 §2.0 rule 7, §2.7): a board's FIRST page builds the whole list once (`limit_max=FULL_LIST_MAX`) into an
in-process snapshot with a random build id; its cursor names (pass_at, build id, offset). A later page reads only the
snapshot — no Mongo; a gone snapshot → `cursor_expired`. Every call without a cursor makes a NEW snapshot, so a
rebuild never reorders the cards under an old cursor [C10]. `get_setup`'s first reply is the card and the tile
WITHOUT its series; the bars / curves / volume average follow page by page from one stored tile snapshot [C11].

There is NO `owner`, `live`, `today` or `variant` argument: any such key is an unknown key → `bad_argument`.
`owner=False` is a literal at both builder call sites; GT gets `live_rows=None, today=None`.

Builders and constants are imported lazily inside the functions (after server.main's install_process_guards). This
module never imports chart_maps.api, main, live_feed, live_hub, a scan / stream route, card frames, entry tape or the
tvc bars. Validation reads the `constants` modules only (no builder).
"""
from __future__ import annotations

import difflib
import importlib
import json
import logging
import math
import re
import threading
import time
from datetime import date, datetime, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from . import db as D
from . import envelope as E
from . import fresh as FR
from . import paging as P

log = logging.getLogger("mcp_rs.tools")
ET = ZoneInfo("America/New_York")

BOARDS = ("gajjala", "luk")
CALL_TIMEOUT_SEC = 25.0                 # spec §4.5 — the wall timeout of one call's read / build
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")   # spec §4.5 (= GC BROKER_SYMBOL_MAX_LEN's ticker shape)
TOOL_ARGS = {"list_setups": ("board", "sub", "limit", "cursor", "side"),
             "get_setup": ("board", "sub", "symbol", "cursor"),
             "source_status": (),
             "list_signal_events": ("since", "strategy", "types", "symbol", "limit", "cursor"),
             "get_entry_context": ("symbol", "strategy", "setup"),
             "get_ticker_context": ("symbol", "section", "cursor"),
             "get_breakout_history": ("symbol", "cursor"),
             "get_quote": ("symbol",),
             "list_board": ("board", "limit", "cursor"),
             "get_scan_rules": ("rule_id",)}
READER_OF = {"list_signal_events": "events", "get_entry_context": "entry_context",
             "get_ticker_context": "ticker_context", "get_breakout_history": "breakouts", "list_board": "lists",
             "get_quote": "quote"}
# The tool contracts' vocabularies (SPEC v2 §2.2–§2.6, §2.7)
EVENT_STRATEGIES = ("all", "gajjala", "luk", "luk_long", "luk_short", "stockfessor")
EVENT_TYPES = ("aplus", "aplus_again", "aplus_not_rung", "potential", "potential_again", "stopped", "exit",
               "setup_invalid", "state_change")
ENTRY_STRATEGIES = ("gajjala", "luk_long", "luk_short", "stockfessor")
TICKER_SECTIONS = ("summary", "daily_bars", "weekly_bars", "short_term")   # short_term: spec sepa_short_term §7 WP-6
TICKER_CURSOR_SECTIONS = ("daily_bars", "weekly_bars")
OPEN_REFUSED_SECTIONS = ("short_term",)    # 2026-12-29: the app's own analysis, refused in the open profile
OPEN_TICKER_SECTIONS = tuple(s for s in TICKER_SECTIONS if s not in OPEN_REFUSED_SECTIONS)
LIST_BOARDS = ("stockfessor", "dual_momentum", "explosive_growth")
SIDES = ("long", "short")
EVENTS_LIMIT = (1, 100, 20)             # SPEC v2 §2.2 — `limit` 1..100, default 20
LIST_LIMIT_DEFAULT = 20                 # SPEC v2 §2.6 — `list_board(board, limit=20, …)`; max = GC.TILE_LIMIT_MAX (MINE)
LUK_TRACK_SUB = "track_record"          # = chart_maps.luk.tab.TRACK_SUB (a test pins equality; the tab is a builder)
FULL_LIST_MAX = 2000                    # MINE (SPEC v2 §2.7, §7 #7) — the full-list ceiling passed as `limit_max`
SNAPSHOT_MAX = 8                        # MINE (SPEC v2 §2.7) — page snapshots kept
SNAPSHOT_TTL_SEC = 900                  # MINE (SPEC v2 §2.7) — a snapshot lives 15 minutes
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SETUP_RE = re.compile(r"^[a-z_]{1,40}$")
_MISSING = object()
_CURSOR_EST = "x" * 220                 # a cursor's length, for sizing a page before its cursor exists

POSSIBLY_FAILED_NOTE = ("possibly failed pass: 0 cards and 0 counts (a Luk pass whose loads all failed reads ok)")
NOT_ON_BOARD_NOTE = "not on this board — says nothing about whether the name was screened"
LIVE_DROPPED_NOTE = "dropped live keys (no live price is served): {keys}"
STRAY_NOTE = ("{n} reader(s) that open their own Mongo client were refused (read-only by construction); what they "
              "feed is missing from this payload")
EGRESS_NOTE = getattr(D, "EGRESS_NOTE", "{n} reader(s) tried to fetch; refused")
NOT_SERVED = "not served by the {board} tile"
COUNTS_NOTE = "Luk counts are int(... or 0) (luk/tab.py counts_block): a 0 may mean unknown"
ENDED_NOTE = "ended cards are not listed; see list_signal_events"
EXPIRED_TEXT = "the board moved on; start again without a cursor"
SNAPSHOT_NOTE = "page of one snapshot built at {at}: the cards do not move under the cursor"
SERIES_NOTE = "the first reply has no bars; follow next_cursor for them"
DUPES_NOTE = "dropped exact duplicates of the series: {keys}"
TOO_LARGE_TEXT = "the reply is over the {cap}-byte cap"
PLAN_NULL_REASON = "the plan is not ok; see its state"

# The slim card (spec §4.5). Gajjala reads the tile's `gajjala` block (gajjala/tab.py setup_tile :1606-1612 `g`) and
# `gajjala.chips.read_at` (tab.py:1112 `_chips`); Luk reads the top-level tile keys (luk/tab.py tile_of :634-660,
# short_cards.py tile_of :212-232). `last_closed_bar` = the last served bar {t, c} (bars are `t/o/h/l/c/v`,
# tests/test_gajjala_tab.py bars(), tests/test_luk_tab.py _bars()) and the tile's `tf`.
SLIM_FIELDS = ("symbol", "setup", "state", "state_label", "trigger", "stop", "side", "entry_bar_t", "read_at_text",
               "read_at_from", "not_reread", "not_reread_text", "last_closed_bar")
_GG_PATHS = {"symbol": ("symbol",), "setup": ("gajjala", "setup"), "state": ("gajjala", "state"),
             "state_label": ("gajjala", "state_label"), "trigger": ("gajjala", "trigger"),
             "stop": ("gajjala", "stop"), "entry_bar_t": ("gajjala", "entry_bar_t"),
             "read_at_text": ("gajjala", "chips", "read_at")}
_LUK_PATHS = {"symbol": ("symbol",), "setup": ("setup",), "state": ("state",), "state_label": ("state_label",),
              "trigger": ("trigger",), "stop": ("stop",), "side": ("side",), "entry_bar_t": ("entry_bar_t",),
              "read_at_text": ("read_at_text",), "not_reread": ("not_reread",),
              "not_reread_text": ("not_reread_text",)}
SERIES_KEYS = ("bars", "curves", "vol_avg")
SERIES_DUPES = {"bars5": "bars", "curves5": "curves", "vol_avg5": "vol_avg"}
TRACK_FIELDS = ("id", "date", "symbol", "setup", "state", "r", "best_r", "sessions", "fill_px", "bucket", "at_et",
                "line", "dup_of")
_STATUS_ORDER = ("fault", "partial", "stale", "empty", "ok")


class Runtime:
    """The process seams: the accessor, the clock (None → the builders' own clock and the server clock), the two
    builders (None → GT.build / LT.build, imported lazily), the readers ({tool: read} — None → mcp_rs.<module>.read),
    the call timeout and the page snapshots. Tests swap it with set_runtime."""

    def __init__(self, acc: Optional[D.Accessor] = None, clock: Optional[Callable] = None,
                 gt_build: Optional[Callable] = None, lt_build: Optional[Callable] = None,
                 timeout: Optional[float] = None, readers: Optional[dict] = None,
                 snapshots: Optional[P.SnapshotStore] = None):
        self.acc = acc
        self.clock = clock
        self.gt_build = gt_build
        self.lt_build = lt_build
        self.readers = dict(readers or {})
        self.timeout = CALL_TIMEOUT_SEC if timeout is None else float(timeout)
        self.snapshots = snapshots if snapshots is not None else P.SnapshotStore(SNAPSHOT_MAX, SNAPSHOT_TTL_SEC)

    def accessor(self) -> D.Accessor:
        if self.acc is None:
            self.acc = D.Accessor()
        return self.acc

    def now(self) -> datetime:
        return self.clock() if self.clock is not None else datetime.now(timezone.utc)

    def builder_now(self) -> Optional[datetime]:
        return self.clock() if self.clock is not None else None


_RT = Runtime()
_LOCK = threading.Lock()


def set_runtime(rt: Runtime) -> Runtime:
    global _RT
    prev, _RT = _RT, rt
    return prev


def runtime() -> Runtime:
    return _RT


# ── the profile (2026-12-29, Ajay "yes remove it"; "I just need the existing stocks info to be exposed via MCP") ───
# Set ONCE at start by `mcp_rs.http.app_from_env` from the auth mode; stdio never sets it. `owner` = every reply as
# before. `open` (HTTP with no login) = stock info only: `get_ticker_context` leaves out the app's own analysis
# (ticker_context.OPEN_DROPPED_BLOCKS, OPEN_FIELDS, OPEN_REFUSED_SECTIONS), `get_breakout_history` its advice sentence
# (breakouts.OPEN_CLIMAX_KEYS). His own data shapes no reply even when
# MCP_HTTP_OPEN_TOOLS names more tools: his broker list moves no card and no focus mark, and `list_signal_events`
# carries no push delivery block.
# One process has ONE profile: `set_profile` refuses a change once a build ran (`_BUILT_UNDER`), so no snapshot, cursor
# or memo (this module's, mcp_rs.lists', a builder's) can hold a reply of another profile.
PROFILE_OWNER = "owner"
PROFILE_OPEN = "open"
OPEN_TOOLS_DEFAULT = ("get_ticker_context", "get_breakout_history", "get_quote")
_PROFILE = PROFILE_OWNER
_BUILT_UNDER: Optional[str] = None
DELIVERY_KEY = "delivery"               # events._event's push delivery block


def set_profile(name: str) -> str:
    """Set the process profile and return the previous one. An unknown name raises (nothing is guessed), and so does a
    change after the first build."""
    global _PROFILE
    if name not in (PROFILE_OWNER, PROFILE_OPEN):
        raise ValueError("unknown profile")
    if _BUILT_UNDER is not None and _BUILT_UNDER != name:
        raise RuntimeError("the profile is set once, before the first call")
    prev, _PROFILE = _PROFILE, name
    return prev


def profile() -> str:
    return _PROFILE


class _NoBrokerStore:
    """A Gajjala store whose 🚫 broker list reads as empty: every other read is the wrapped store's own. The list is
    (seed ∪ added) − removed (gajjala/store.py `broker_flags`), so the empty answer removes the seed too."""

    def __init__(self, store):
        self._wrapped = store

    def __getattr__(self, attr):
        return getattr(self._wrapped, attr)

    @staticmethod
    def _empty_doc() -> dict:
        from chart_maps.gajjala import store as GS
        return {"_id": GS.BROKER_STATE_ID, "added": [], "removed": list(_gc().BROKER_FLAG_SEED)}

    def _find_or_none(self, name, q):
        from chart_maps.gajjala import store as GS
        if name == GS.STATE and (q or {}).get("_id") == GS.BROKER_STATE_ID:
            return [self._empty_doc()]
        return self._wrapped._find_or_none(name, q)

    def get_state(self, sid):
        from chart_maps.gajjala import store as GS
        return self._empty_doc() if sid == GS.BROKER_STATE_ID else self._wrapped.get_state(sid)


def _without_delivery(res):
    """The `list_signal_events` parts without the push delivery block and its null reasons (open profile)."""
    if not isinstance(res, dict):
        return res
    out = dict(res)
    data = out.get("data")
    if isinstance(data, dict) and isinstance(data.get("events"), list):
        out["data"] = dict(data, events=[{k: v for k, v in e.items() if k != DELIVERY_KEY} if isinstance(e, dict)
                                         else e for e in data["events"]])
    if isinstance(out.get("null_reasons"), dict):
        pre = f"events[].{DELIVERY_KEY}"
        out["null_reasons"] = {k: v for k, v in out["null_reasons"].items() if not str(k).startswith(pre)}
    return out


# ── the vocabularies, read at call time from the constants modules (never typed twice) ─────────────────────────────
def _gc():
    from chart_maps.gajjala import constants as GC
    return GC


def _lc():
    from chart_maps.luk import constants as LC
    return LC


def served_subs(board: str) -> tuple:
    """gajjala = GC.SETUPS + GC.POTENTIAL_SUB; luk = LC.SETUPS + LC.LUK_SHORT_SUB + the 🏁 track record (SPEC v2
    §3.3: `luk/track_record` served)."""
    if board == "gajjala":
        GC = _gc()
        return tuple(GC.SETUPS) + (GC.POTENTIAL_SUB,)
    LC = _lc()
    return tuple(LC.SETUPS) + (LC.LUK_SHORT_SUB, LUK_TRACK_SUB)


def real_subs(board: str) -> frozenset:
    """Every sub the board itself answers (C12, derived): gajjala = GC.SUBS keys + the two off-strip keys GT.resolve_sub
    accepts (gajjala/tab.py:1924-1927); luk = LC.SUBS keys (= LT.SUB_KEYS)."""
    if board == "gajjala":
        GC = _gc()
        return frozenset({k for k, _e, _l in GC.SUBS} | {GC.PAST_APLUS_SUB, GC.STOCKFESSOR_SUB})
    return frozenset(k for k, _e, _l in _lc().SUBS)


def default_sub(board: str) -> str:
    return _gc().DEFAULT_SUB if board == "gajjala" else _lc().DEFAULT_SUB


def _sub_labels(board: str) -> tuple:
    return tuple(_gc().SUBS if board == "gajjala" else _lc().SUBS)


def _norm_word(s: str) -> str:
    """Case, spaces, `-`, `_` and emoji ignored (SPEC v2 §3.3): `Bull Flag` and `bull_flag` → `bullflag`."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def resolve_sub_word(board: str, word: str) -> Optional[str]:
    """The board sub a key OR its board label names (normalized), else None."""
    n = _norm_word(word)
    if not n:
        return None
    for k, _e, lab in _sub_labels(board):
        if n == _norm_word(k) or n == _norm_word(lab):
            return k
    for k in real_subs(board):
        if n == _norm_word(k):
            return k
    return None


def did_you_mean(board: str, word: str) -> Optional[str]:
    """The closest served sub (by key or label, normalized), else None. Never the word itself."""
    served = served_subs(board)
    names = {}
    for k, _e, lab in _sub_labels(board):
        if k in served:
            names.setdefault(_norm_word(k), k)
            names.setdefault(_norm_word(lab), k)
    for k in served:
        names.setdefault(_norm_word(k), k)
    hit = difflib.get_close_matches(_norm_word(word), list(names), n=1)
    return names[hit[0]] if hit else None


def _side_of(board: str, sub: str, side: str = "") -> Optional[str]:
    """luk shorts → "short"; the 🏁 track record → its asked side (long default); luk's setups → "long"; gajjala
    serves no side → None."""
    if board != "luk":
        return None
    if sub == LUK_TRACK_SUB:
        return side or "long"
    return "short" if sub == _lc().LUK_SHORT_SUB else "long"


def _strategy_of(board: str, sub: str, side: str = "") -> str:
    if board == "gajjala":
        return "gajjala"
    return "luk_short" if _side_of(board, sub, side) == "short" else "luk_long"


def _cap_of(board: str, sub: str):
    """The board's own shortlist cap by name: luk longs LC.LUK_SHORTLIST_MAX, luk shorts LC.LUK_SHORT_SHORTLIST_MAX;
    gajjala serves none → None."""
    if board != "luk" or sub == LUK_TRACK_SUB:
        return None
    LC = _lc()
    return LC.LUK_SHORT_SHORTLIST_MAX if sub == LC.LUK_SHORT_SUB else LC.LUK_SHORTLIST_MAX


# ── argument checks (no DB call) ──────────────────────────────────────────────────────────────────────────────────
class BadArgument(Exception):
    def __init__(self, code: str, message: str, status: str = "bad_argument", **extra):
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, dict(extra)


def _as_int(v) -> Optional[int]:
    """A whole number: an int (never a bool) or a finite integral float (24.0 → 24); anything else (str "24") → None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return None


UNKNOWN_KEYS_SHOWN = 5                  # MINE — how many unknown argument names a refusal lists


def _check_keys(tool: str, extra: dict) -> None:
    if extra:
        names = sorted(str(k)[:40] for k in extra)
        more = len(names) - UNKNOWN_KEYS_SHOWN
        tail = f" and {more} more" if more > 0 else ""              # never echoed whole: the reply stays under its cap
        raise BadArgument("unknown_key", f"{tool} takes only {', '.join(TOOL_ARGS[tool]) or 'no arguments'}; "
                                         f"unknown: {', '.join(names[:UNKNOWN_KEYS_SHOWN])}{tail}")


def _check_board(board) -> str:
    if board is _MISSING:
        raise BadArgument("missing_argument", "board is required (gajjala or luk)")
    if not isinstance(board, str):
        raise BadArgument("bad_type", f"board must be a string; got {type(board).__name__}")
    if board not in BOARDS:
        raise BadArgument("unknown_board", "board must be one of gajjala, luk")
    return board


def _check_sub(board: str, sub) -> str:
    """"" → the board's default sub; a served key or its board label → that sub; a real but unserved sub →
    `unsupported_sub`; else `unknown_sub` with `allowed` and `did_you_mean` — the word is never echoed (SPEC v2 §3.3)."""
    if sub is _MISSING:
        raise BadArgument("missing_argument", "sub is required (\"\" = the board's default sub)")
    if not isinstance(sub, str):
        raise BadArgument("bad_type", f"sub must be a string; got {type(sub).__name__}")
    s = sub or default_sub(board)
    served = served_subs(board)
    if s not in served and s not in real_subs(board):
        s = resolve_sub_word(board, s) or s
    if s in served:
        return s
    if s in real_subs(board):
        raise BadArgument("unsupported_sub", f"{board} sub {s!r} is a board sub this tool does not serve; use one of "
                                             f"{', '.join(served)}", status="unsupported_sub")
    raise BadArgument("unknown_sub", f"that {board} sub is not one of {', '.join(served)}",
                      allowed=list(served), did_you_mean=did_you_mean(board, sub))      # never echoed


def _check_limit(limit, lo: int = 1, hi: Optional[int] = None, default: Optional[int] = None) -> int:
    GC = _gc()
    hi = int(GC.TILE_LIMIT_MAX) if hi is None else int(hi)
    if limit is _MISSING:
        return int(GC.TILE_LIMIT_DEFAULT) if default is None else int(default)
    n = _as_int(limit)
    if n is None:
        raise BadArgument("bad_type", f"limit must be a whole number; got {type(limit).__name__}")
    if not lo <= n <= hi:
        raise BadArgument("out_of_range", f"limit must be {lo}..{hi}")
    return n


def _check_symbol(symbol, required: bool = True) -> str:
    if symbol is _MISSING or (symbol in (None, "") and not required):
        if required:
            raise BadArgument("missing_argument", "symbol is required")
        return ""
    if not isinstance(symbol, str):
        raise BadArgument("bad_type", f"symbol must be a string; got {type(symbol).__name__}")
    s = symbol.strip().upper()
    if not s and not required:
        return ""
    if not SYMBOL_RE.match(s):
        raise BadArgument("bad_symbol", "symbol must be a ticker: one letter then up to 9 letters, digits, . or -")
    return s


def _check_cursor(cursor) -> str:
    if cursor is _MISSING or cursor is None:
        return ""
    if not isinstance(cursor, str):
        raise BadArgument("bad_type", f"cursor must be a string; got {type(cursor).__name__}")
    if len(cursor) > P.MAX_CURSOR_CHARS:
        raise BadArgument("bad_cursor", P.BAD_CURSOR_TEXT)
    return cursor.strip()


def _check_enum(name: str, value, allowed: tuple, default=_MISSING) -> str:
    if value is _MISSING or value is None:
        if default is _MISSING:
            raise BadArgument("missing_argument", f"{name} is required ({', '.join(allowed)})")
        return default
    if not isinstance(value, str):
        raise BadArgument("bad_type", f"{name} must be a string; got {type(value).__name__}")
    v = value.strip().lower()
    if v == "" and default is not _MISSING:
        return default
    if v not in allowed:
        raise BadArgument(f"unknown_{name}", f"{name} must be one of {', '.join(allowed)}", allowed=list(allowed))
    return v


def _check_side(board: str, sub: str, side) -> str:
    """`side` only for luk/track_record (long default | short); anything else non-empty → bad_argument."""
    if side is _MISSING or side is None or side == "":
        return "long" if (board == "luk" and sub == LUK_TRACK_SUB) else ""
    if not isinstance(side, str):
        raise BadArgument("bad_type", f"side must be a string; got {type(side).__name__}")
    if not (board == "luk" and sub == LUK_TRACK_SUB):
        raise BadArgument("side_not_allowed", "side is only for board luk, sub track_record")
    v = side.strip().lower()
    if v not in SIDES:
        raise BadArgument("unknown_side", "side must be long or short", allowed=list(SIDES))
    return v


def check_since(since, now: datetime) -> str:
    """ISO-8601 with an offset, or YYYY-MM-DD (= 00:00 ET). A time without an offset → `naive_time`; unparseable →
    `bad_time`; in the future → `out_of_range` (SPEC v2 §2.2). Returns the stripped string."""
    if not isinstance(since, str):
        raise BadArgument("bad_type", f"since must be a string; got {type(since).__name__}")
    s = since.strip()
    if not s or len(s) > 40:
        raise BadArgument("bad_time", "since must be ISO-8601 with an offset, or YYYY-MM-DD")
    try:
        if DATE_RE.match(s):
            when = datetime.combine(date.fromisoformat(s), datetime.min.time(), tzinfo=ET)
        else:
            when = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s)
            if when.tzinfo is None:
                raise BadArgument("naive_time", "since has no UTC offset; add one (e.g. -05:00) or use YYYY-MM-DD")
    except ValueError:
        raise BadArgument("bad_time", "since must be ISO-8601 with an offset, or YYYY-MM-DD") from None
    n = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    if when > n:
        raise BadArgument("out_of_range", "since is in the future")
    return s


def _check_types(types) -> str:
    if types is _MISSING or types is None:
        return ""
    if not isinstance(types, str):
        raise BadArgument("bad_type", f"types must be a string; got {type(types).__name__}")
    items = [t.strip().lower() for t in types.split(",") if t.strip()]
    bad = [t for t in items if t not in EVENT_TYPES]
    if bad:
        raise BadArgument("unknown_type", f"types are a comma list of {', '.join(EVENT_TYPES)}",
                          allowed=list(EVENT_TYPES))
    return ",".join(dict.fromkeys(items))


def _check_setup(strategy: str, setup) -> str:
    if setup is _MISSING or setup is None:
        return ""
    if not isinstance(setup, str):
        raise BadArgument("bad_type", f"setup must be a string; got {type(setup).__name__}")
    s = setup.strip().lower()
    if not s:
        return ""
    if strategy == "gajjala":
        allowed = tuple(_gc().SETUPS)
    elif strategy == "luk_long":
        allowed = tuple(_lc().SETUPS)
    elif strategy == "luk_short":
        allowed = tuple(_lc().LUK_SHORT_SETUPS)
    else:
        raise BadArgument("unknown_setup", "Stock Fessor serves one setup; leave setup empty", allowed=[])
    if s not in allowed:
        raise BadArgument("unknown_setup", f"setup must be one of {', '.join(allowed)} (or empty for all)",
                          allowed=list(allowed))
    return s


# ── the build under the lock ──────────────────────────────────────────────────────────────────────────────────────
def _locked(fn: Callable, timeout: float):
    """(value, None) | (None, "timeout"). ONE call at a time: the worker holds the lock until its build ends, even
    past the timeout (a later call then waits on the lock inside its own budget)."""
    global _BUILT_UNDER
    deadline = time.monotonic() + timeout
    if not _LOCK.acquire(timeout=max(0.0, timeout)):
        return None, "timeout"
    _BUILT_UNDER = _PROFILE                                         # from here on set_profile refuses a change
    box: dict = {}

    def work():
        try:
            box["v"] = fn()
        except BaseException as exc:                                # noqa: BLE001 — fn softens its own; belt only
            box["e"] = type(exc).__name__
        finally:
            _LOCK.release()

    th = threading.Thread(target=work, name="mcp_rs-build", daemon=True)
    th.start()
    th.join(max(0.0, deadline - time.monotonic()))
    if th.is_alive():
        return None, "timeout"
    if "e" in box:
        return None, "internal_error"
    return box.get("v"), None


def _build(rt: Runtime, board: str, sub: str, limit: int, focus: str = "", side: str = "",
           limit_max: Optional[int] = None, want_pass: bool = False) -> dict:
    """One build over the read-only stores with a fresh ReadLog bound (C10) → {payload, log, raised, pass_doc}.
    `limit_max` / `side` reach the builder only when given (None / "" → the call is today's, byte-identical);
    `want_pass` also reads the store's latest pass doc (the coverage source)."""
    acc = rt.accessor()
    rlog = D.ReadLog()
    rdb = acc.read_db()
    rdb.bind(rlog)
    payload, raised, pass_doc = None, None, None
    pin: Optional[dict] = None
    try:
        if board == "gajjala":
            store = D.read_store_gg(rdb, rlog)
            if _PROFILE == PROFILE_OPEN:
                store = _NoBrokerStore(store)
            build = rt.gt_build
            own = build is None
            if build is None:
                from chart_maps.gajjala import tab as GT
                build = GT.build
            kw = dict(focus=focus, limit=limit, now=rt.builder_now(), store=store, owner=False, live_rows=None,
                      today=None)
        else:
            store = D.read_store_luk(rdb, rlog)
            build = rt.lt_build
            own = build is None
            if build is None:
                from chart_maps.luk import tab as LT
                build = LT.build
            kw = dict(focus=focus, limit=limit, now=rt.builder_now(), store=store, gg5_store=None, owner=False)
            if side:
                kw["side"] = side
        if limit_max is not None:
            kw["limit_max"] = limit_max
        if want_pass and own:                                       # the board's own pass inputs (re-asked per page)
            pin = {}
            kw["pass_inputs"] = pin
        payload = build(sub, **kw)
        if want_pass:
            try:
                pass_doc = store.latest_pass()
            except Exception:                                       # noqa: BLE001 — recorded by ReadColl as a fault
                pass_doc = None
    except Exception as exc:                                        # noqa: BLE001
        raised = type(exc).__name__
    finally:
        rdb.unbind()
    return {"payload": payload, "log": rlog, "raised": raised, "pass_doc": pass_doc,
            "pass_inputs": pin if pin else None}


# ── reading the served payload (copied as served, never computed) ─────────────────────────────────────────────────
def _path(d, keys):
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return False, None
        cur = cur[k]
    return True, cur


def slim_card(board: str, tile: dict, null_reasons: dict) -> dict:
    paths = _GG_PATHS if board == "gajjala" else _LUK_PATHS
    card = {}
    for f in SLIM_FIELDS:
        if f == "last_closed_bar":
            continue
        p = paths.get(f)
        found, val = _path(tile, p) if p else (False, None)
        if not found:
            null_reasons.setdefault(f, NOT_SERVED.format(board=board))
        card[f] = val if found else None
    bars = tile.get("bars") if isinstance(tile.get("bars"), list) else tile.get("bars5")
    last = bars[-1] if isinstance(bars, list) and bars and isinstance(bars[-1], dict) else None
    if last is None:
        null_reasons.setdefault("last_closed_bar", "the tile serves no bars")
        card["last_closed_bar"] = None
    else:
        card["last_closed_bar"] = {"t": last.get("t"), "c": last.get("c"), "frame": tile.get("tf")}
    return card


def _parse_at(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v)
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return None


def freshness_of(payload: dict, now: datetime, null_reasons: dict) -> dict:
    """From the payload's `pass` / `scan` / `session` blocks (gajjala/tab.py _pass_block :476-511, scan_block
    :617-670; luk/tab.py pass_block :334-364, scan_block :375+). `window_open` = the served scan state is not
    "closed" (both scan_blocks: `if not in_window: state = "closed"`). `pass_age_sec` is the ONE value computed here."""
    p = payload.get("pass") if isinstance(payload.get("pass"), dict) else {}
    sc = payload.get("scan") if isinstance(payload.get("scan"), dict) else None
    bt = p.get("bars_through_et") if "bars_through_et" in p else (sc or {}).get("bars_through_et")
    at = _parse_at(p.get("at"))
    age = round((now - at).total_seconds(), 1) if at is not None else None
    if at is None:
        null_reasons.setdefault("freshness.pass_age_sec", "no pass on file for the board's session")
    if sc is None:
        null_reasons.setdefault("freshness.window_open", "the board served no scan line")
    return {"pass_at": p.get("at"), "stale": p.get("stale"), "stale_after_sec": p.get("stale_after_sec"),
            "bars_through_et": bt, "window_open": (sc.get("state") != "closed") if sc is not None else None,
            "scan_state": (sc or {}).get("state"), "warming": p.get("warming"), "session": payload.get("session"),
            "pass_age_sec": age, "computed_by": {"pass_age_sec": "mcp"}}


def _all_zero(counts) -> bool:
    if not isinstance(counts, dict) or not counts:
        return True
    return all((not isinstance(v, (int, float)) or isinstance(v, bool) or v == 0) for v in counts.values())


def judge(board: str, sub: str, built: dict, n_cards: int) -> tuple:
    """(status, error, notes) — write_refused > raised / luk fault / sub_mismatch > partial > stale > empty > ok."""
    rlog: D.ReadLog = built["log"]
    payload = built.get("payload")
    notes: list = []
    if rlog.refused:
        return "fault", E.err("write_refused", json.dumps([{"coll": r["coll"], "op": r["op"]} for r in rlog.refused])), notes
    if built.get("raised"):
        return "fault", E.err("builder_error", f"the board build raised {built['raised']}"), notes
    if not isinstance(payload, dict):
        return "fault", E.err("builder_error", "the board build returned no payload"), notes
    if board == "luk" and payload.get("fault") is True:
        return "fault", E.err("board_fault", "the Luk board answered its fault payload"), notes
    if payload.get("sub") != sub:
        return "fault", E.err("sub_mismatch", f"asked {sub!r}, the board served {str(payload.get('sub'))[:40]!r}"), notes
    if rlog.faults:
        return "partial", E.err("read_faults", json.dumps(rlog.faults)), notes
    if (payload.get("pass") or {}).get("stale") is True:
        return "stale", None, notes
    if n_cards == 0:
        if board == "luk" and _all_zero(payload.get("counts")):
            notes.append(POSSIBLY_FAILED_NOTE)
        return "empty", None, notes
    return "ok", None, notes


def _extra_notes(built: dict, dropped: set) -> list:
    out = []
    if dropped:
        out.append(LIVE_DROPPED_NOTE.format(keys=", ".join(sorted(dropped))))
    lg = built.get("log")
    n = len(lg.stray) if lg is not None else 0
    if n:
        out.append(STRAY_NOTE.format(n=n))
    n_e = len(getattr(lg, "egress", None) or []) if lg is not None else 0
    if n_e:
        out.append(EGRESS_NOTE.format(n=n_e))
    return out


def _log_call(tool: str, board, sub, status: str, code, age, t0: float) -> None:
    b = board if board in BOARDS else "-"
    if b != "-" and isinstance(sub, str) and sub in real_subs(b) | set(served_subs(b)):
        s = sub
    elif b != "-" and isinstance(sub, str) and sub:
        s = "unknown"                                               # SPEC v2 §3.3 — never the word
    else:
        s = "-"
    log.info("mcp_rs tool=%s board=%s sub=%s status=%s code=%s pass_age_s=%s ms=%d", tool, b, s, status,
             code or "-", "-" if age is None else age, int((time.monotonic() - t0) * 1000))


def _finish(tool: str, env: dict, board, sub, t0: float) -> dict:
    if _PROFILE == PROFILE_OPEN and tool in OPEN_TOOLS_DEFAULT:     # the stock-info tools: no board limits there
        env["limits"] = list(E.LIMITS_OPEN)
    age = (env.get("freshness") or {}).get("pass_age_sec") if isinstance(env.get("freshness"), dict) else None
    _log_call(tool, board, sub, env["status"], (env.get("error") or {}).get("code"), age, t0)
    return env


def _bad(tool: str, exc: BadArgument, rt: Runtime, board=None, sub=None) -> dict:
    src = {"board": board if board in BOARDS else None}
    return E.make(tool, exc.status, error=E.err(exc.code, exc.message, **exc.extra), source=src, now=rt.now())


def _unavailable(tool: str, code: str, rt: Runtime, source: Optional[dict] = None, data=None) -> dict:
    return E.make(tool, "unavailable", error=E.err(code, "Mongo did not answer the ping; nothing was read"),
                  source=source, data=data, now=rt.now())


def _timeout_env(tool: str, terr: str, source, now, data=None) -> dict:
    return E.make(tool, "fault", error=E.err(terr, "the build did not finish in time" if terr == "timeout"
                                             else "the build worker failed"), source=source, data=data, now=now)


def _ms(strategy: str, now: datetime) -> Optional[dict]:
    try:
        return FR.market_session(strategy, now)
    except Exception:                                               # noqa: BLE001 — a calendar raise never faults
        return None


def _session_iso(payload: dict) -> str:
    return str((payload.get("session") or {}).get("date") or "")[:10] if isinstance(payload, dict) else ""


def _pass_through(board: str, pass_doc: Optional[dict], session_iso: str) -> Optional[str]:
    """The pass's newest 5-minute bar label, only from a pass doc of the served session: Gajjala `bars_through_et`,
    Luk `bars_through.t5_et` (never `t1_et`, a 1-minute label — SPEC v2 §2.1)."""
    if not isinstance(pass_doc, dict) or str(pass_doc.get("date") or "")[:10] != session_iso:
        return None
    if board == "gajjala":
        v = pass_doc.get("bars_through_et")
    else:
        bt = pass_doc.get("bars_through")
        v = bt.get("t5_et") if isinstance(bt, dict) else None
    return v if isinstance(v, str) else None


def _card_of(board: str, sub: str, tile: dict, payload: dict, pass_doc, now: datetime, null_reasons: dict,
             fresh_in: Optional[list] = None) -> dict:
    """The slim card + `plan` (fresh.plan) + `symbol_freshness` (fresh.symbol_freshness). `fresh_in` (a list) gets
    the card's symbol_freshness inputs (all but `now`) appended, so a later snapshot page re-asks it on its clock."""
    card = slim_card(board, tile, null_reasons)
    side = "short" if _side_of(board, sub) == "short" else "long"
    card["plan"] = FR.plan(card.get("trigger"), card.get("stop"), side)
    if card["plan"]["state"] != "ok":
        null_reasons.setdefault("cards[].plan.risk_abs", PLAN_NULL_REASON)
    frame = ((tile.get("gajjala") or {}).get("frame") if board == "gajjala" else None) or tile.get("tf")
    sess = _session_iso(payload)
    fin = dict(strategy=_strategy_of(board, sub), frame=frame,
               bar_close_et=(card.get("last_closed_bar") or {}).get("t"),
               source=f"{board} board tile (stored read bars)", pass_at=(payload.get("pass") or {}).get("at"),
               read_at=card.get("read_at_text"), bars_through_et=_pass_through(board, pass_doc, sess),
               session_iso=sess)
    card["symbol_freshness"] = FR.symbol_freshness(now=now, **fin)
    if fresh_in is not None:
        fresh_in.append(fin)
    return card


def _track_rows(tr: dict, side: str) -> list:
    rows = []
    for day in (tr or {}).get("days") or []:
        for r in (day or {}).get("rows") or []:
            if not isinstance(r, dict):
                continue
            row = {k: r.get(k) for k in TRACK_FIELDS}
            row["plan"] = FR.plan(r.get("trigger"), r.get("stop"), side)
            rows.append(row)
    return rows


def _key_of(tool: str, *parts) -> tuple:
    return (tool,) + tuple("" if p is None else str(p) for p in parts)


# ── the page server (snapshots) ───────────────────────────────────────────────────────────────────────────────────
def _decode_page(tool: str, filters: dict, cursor: str) -> tuple:
    """(pass_at, build_id, offset) of a board cursor — else BadArgument(bad_cursor / cursor_mismatch)."""
    try:
        body = P.decode(tool, filters, cursor)
    except P.CursorError as exc:
        raise BadArgument(exc.code, exc.message) from None
    k, o = body.get("k"), body.get("o")
    if (not isinstance(k, list) or len(k) != 2 or not all(isinstance(x, str) for x in k)
            or _as_int(o) is None or _as_int(o) < 0):
        raise BadArgument("bad_cursor", P.BAD_CURSOR_TEXT)
    return k[0], k[1], int(o)


# ── serve-time freshness of a stored snapshot (refix 2026-12-24) ──────────────────────────────────────────────────
# A later page re-asks, on ITS clock, the board's own stale rule (gajjala/luk tab `pass_stale` on the pass inputs the
# build read), `judge` on the stored judge inputs with that stale flag, and every card's fresh.symbol_freshness on
# its stored inputs. The cards and their order stay frozen; no Mongo is read.
_PASS_KEYS = ("date", "at", "on_demand", "status")                  # all gajjala.tab._pass_block reads of a pass doc


def _pass_proj(d) -> Optional[dict]:
    return {k: d.get(k) for k in _PASS_KEYS if k in d} if isinstance(d, dict) else None


def _stale_in(board: str, built: dict) -> Optional[dict]:
    pin = built.get("pass_inputs") if isinstance(built, dict) else None
    if not isinstance(pin, dict):
        return None                                                 # an injected builder: the stored flag stays
    return {"board": board, "latest": _pass_proj(pin.get("latest")), "cron": _pass_proj(pin.get("cron")),
            "v": pin.get("v")}


def _stale_now(snap: dict, now: datetime) -> Optional[bool]:
    """The board's own `pass.stale` at `now` on the stored pass inputs; None when not known (the stored flag stays)."""
    si = snap.get("stale_in")
    if not isinstance(si, dict):
        return None
    try:
        if si.get("board") == "gajjala":
            from chart_maps.gajjala import tab as GT
            return bool(GT.pass_stale(si.get("latest"), si.get("cron"), now, v=si.get("v")))
        from chart_maps.luk import tab as LT
        return bool(LT.pass_stale(si.get("latest"), si.get("cron"), now))
    except Exception:                                               # noqa: BLE001 — the stored flag stays
        return None


def _judge_min(built: dict) -> dict:
    """What `judge` reads of a build, without the tiles: the log, the raise and the payload's sub / fault / counts /
    pass.stale."""
    p = built.get("payload")
    if isinstance(p, dict):
        p = {"sub": p.get("sub"), "fault": p.get("fault"), "counts": p.get("counts"),
             "pass": {"stale": (p.get("pass") or {}).get("stale") if isinstance(p.get("pass"), dict) else None}}
    return {"log": built.get("log"), "raised": built.get("raised"), "payload": p}


def _judge_snap(board: str, sub: str, built: dict, n: int, tr_fault: bool, stale: Optional[bool] = None) -> tuple:
    """`judge` (+ the track record's own fault flag); `stale` not None → judged with pass.stale = `stale`."""
    if stale is not None and isinstance(built.get("payload"), dict):
        p = dict(built["payload"])
        p["pass"] = dict(p.get("pass") if isinstance(p.get("pass"), dict) else {}, stale=stale)
        built = dict(built, payload=p)
    status, error, notes = judge(board, sub, built, n)
    if tr_fault and status != "fault":
        status, error = "fault", E.err("track_record_fault", "the track record read failed (its own fault flag)")
    return status, error, notes


def _snap_notes(snap: dict, judge_notes: list, rows: list) -> list:
    notes = list(judge_notes) + list(snap.get("notes_mid") or [])
    if snap.get("rows_key") == "cards":
        bn = FR.behind_note([r.get("symbol_freshness") for r in rows])
        if bn:
            notes.append(bn)
    return notes + list(snap.get("notes_tail") or [])


def _fresh_at(fresh, stale: Optional[bool], now: datetime) -> Optional[dict]:
    if not isinstance(fresh, dict):
        return None
    f = dict(fresh)
    at = _parse_at(f.get("pass_at"))
    f["pass_age_sec"] = round((now - at).total_seconds(), 1) if at is not None else None
    if stale is not None:
        f["stale"] = stale
    return f


def _serve_state(snap: dict, now: datetime) -> dict:
    """{rows, status, error, notes, freshness} of a cards / rows snapshot at `now`."""
    stale = _stale_now(snap, now)
    rows = snap["rows"]
    fin = snap.get("fresh_in")
    if isinstance(fin, list) and len(fin) == len(rows):
        rows = [dict(r, symbol_freshness=E.scrub(E.drop_live(FR.symbol_freshness(now=now, **i))))
                for r, i in zip(rows, fin)]
    ji = snap.get("judge_in")
    if isinstance(ji, dict) and stale is not None:
        status, error, jn = _judge_snap(ji["board"], ji["sub"], ji["built"], ji["n"], ji["tr_fault"], stale=stale)
    else:
        status, error, jn = snap["status"], snap.get("error"), snap.get("notes_judge") or []
    notes = _snap_notes(snap, jn, rows) if "notes_mid" in snap else list(snap.get("notes") or [])
    return {"rows": rows, "status": status, "error": error, "notes": notes,
            "freshness": _fresh_at(snap.get("freshness"), stale, now)}


def _series_state(snap: dict, now: datetime) -> dict:
    """{status, freshness} of a get_setup tile snapshot at `now` (its status is `ok` / `stale` by get_setup's rule)."""
    stale = _stale_now(snap, now)
    status = snap["status"]
    if stale is not None and status in ("ok", "stale"):
        status = "stale" if stale else "ok"
    return {"status": status, "freshness": _fresh_at(snap.get("freshness"), stale, now)}


def _serve_cards(tool: str, rt: Runtime, snap: dict, filters: dict, key: tuple, bid: str, offset: int, limit: int,
                 now: datetime, source: dict) -> dict:
    rows = snap["rows"]
    total = len(rows)
    if offset > total:
        raise BadArgument("bad_cursor", P.BAD_CURSOR_TEXT)
    st = _serve_state(snap, now)
    rows = st["rows"]
    rest = rows[offset:]
    extra = snap.get("extra") or {}

    def make(part, cursor=_CURSOR_EST):
        d = dict(extra)
        d[snap["rows_key"]] = part
        d["page"] = P.page_block(limit, len(part), total, True, cursor)
        return d

    n = P.fit(rest, make, limit)
    while True:
        more = offset + n < total
        nxt = P.encode(tool, filters, {"k": [key[-1], bid], "o": offset + n}) if more else None
        data = make(rest[:n], nxt)
        data["page"] = P.page_block(limit, n, total, more, nxt)
        fresh = st["freshness"]
        notes = list(st["notes"])
        if offset > 0:
            notes.append(SNAPSHOT_NOTE.format(at=snap["built_at"]))
        env = E.make(tool, st["status"], error=st["error"], source=source, freshness=fresh,
                     coverage=snap.get("coverage"), data=data if st["status"] != "fault" else None, notes=notes,
                     null_reasons=snap.get("null_reasons"), now=now,
                     market_session=_ms(snap["strategy"], now))
        if n <= 1 or E.wire_size(env) <= E.WIRE_CAP_BYTES:
            return env
        n -= 1


# ── the tools ─────────────────────────────────────────────────────────────────────────────────────────────────────
def list_setups(board=_MISSING, sub="", limit=_MISSING, cursor="", side="", **extra) -> dict:
    """The served cards of one board sub (slim card + plan + symbol_freshness), paged over ONE snapshot of the full
    list; or the 🏁 Luk track record rows (`sub=track_record`, `side` long | short)."""
    rt, t0, tool = _RT, time.monotonic(), "list_setups"
    s_log = sub
    try:
        _check_keys(tool, extra)
        b = _check_board(board)
        s = _check_sub(b, sub)
        s_log = s if sub else sub                                   # "" logs "-" on a bad argument, as before
        lim = _check_limit(limit)
        sd = _check_side(b, s, side)
        cur = _check_cursor(cursor)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt, board if isinstance(board, str) else None), board, s_log, t0)
    source = {"board": b, "sub": s, "side": _side_of(b, s, sd)}
    filters = {"board": b, "sub": s, "side": sd}
    if cur:
        try:
            pass_at, bid, off = _decode_page(tool, filters, cur)
            snap = rt.snapshots.get(_key_of(tool, b, s, sd, pass_at), bid)
            if snap is None:
                raise BadArgument("cursor_expired", EXPIRED_TEXT)
            env = _serve_cards(tool, rt, snap, filters, _key_of(tool, b, s, sd, pass_at), bid, off, lim, rt.now(),
                               source)
        except BadArgument as exc:
            return _finish(tool, _bad(tool, exc, rt, b), b, s, t0)
        return _finish(tool, env, b, s, t0)
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, source), b, s, t0)
    built, terr = _locked(lambda: _build(rt, b, s, FULL_LIST_MAX, side=sd if s == LUK_TRACK_SUB else "",
                                         limit_max=FULL_LIST_MAX, want_pass=True), rt.timeout)
    now = rt.now()
    if terr:
        return _finish(tool, _timeout_env(tool, terr, source, now), b, s, t0)
    snap = _snapshot_cards(b, s, sd, built, now)
    key = _key_of(tool, b, s, sd, (snap.get("freshness") or {}).get("pass_at"))
    bid = rt.snapshots.put(key, snap)
    return _finish(tool, _serve_cards(tool, rt, snap, filters, key, bid, 0, lim, now, source), b, s, t0)


def _snapshot_cards(b: str, s: str, sd: str, built: dict, now: datetime) -> dict:
    """The whole list of one build as a page snapshot: rows, status, coverage, freshness, notes, reasons."""
    payload = built["payload"] if isinstance(built.get("payload"), dict) else {}
    null_reasons: dict = {}
    dropped: set = set()
    sess = _session_iso(payload)
    extra: dict = {}
    mid: list = []
    if s == LUK_TRACK_SUB:
        tr = payload.get("track_record") if isinstance(payload.get("track_record"), dict) else None
        rows = [E.scrub(E.drop_live(r, dropped)) for r in _track_rows(tr, sd or "long")]
        fresh_in = None
        tr_fault = tr is None or tr.get("fault") is True
        n_judge = len(rows)
        status, error, notes = _judge_snap(b, s, built, n_judge, tr_fault)
        n_rows = (tr or {}).get("n_rows")
        cov, cov_r = FR.coverage(b, s, built.get("pass_doc"), sess)
        cov.update(shown_n=len(rows), n_rows=n_rows,
                   capped_n=max(0, int(n_rows) - len(rows)) if isinstance(n_rows, int) else None,
                   span=(tr or {}).get("span"))
        cov_r.pop("coverage.capped_n", None)
        if cov["capped_n"] is None:
            cov_r["coverage.capped_n"] = "the track record served no row count"
        null_reasons.update(cov_r)
        extra = E.scrub({"side": sd or "long", "counts": (tr or {}).get("counts"),
                         "counts_text": (tr or {}).get("counts_text"), "honesty": (tr or {}).get("honesty"),
                         "more_text": (tr or {}).get("more_text")})
        rows_key = "rows"
    else:
        tiles = [t for t in payload.get("tiles") or [] if isinstance(t, dict)]
        fresh_in = []
        rows = [E.scrub(E.drop_live(_card_of(b, s, t, payload, built.get("pass_doc"), now, null_reasons,
                                             fresh_in=fresh_in), dropped))
                for t in tiles]
        for t in tiles:                                             # the live keys the tiles serve (none reach output)
            E.drop_live(t, dropped)
        tr_fault = False
        n_judge = len(tiles)
        status, error, notes = _judge_snap(b, s, built, n_judge, tr_fault)
        cov, cov_r = FR.coverage(b, s, built.get("pass_doc"), sess)
        null_reasons.update(cov_r)
        cap = _cap_of(b, s)
        if cap is None:
            null_reasons.setdefault("coverage.cap", "the gajjala board serves no shortlist cap")
        cov.update(shown_n=len(tiles), counts=payload.get("counts"), cap=cap)
        if b == "luk":
            cov["counts_zero_may_mean_unknown"] = True
            mid.append(COUNTS_NOTE)
            ended = payload.get("ended") if isinstance(payload.get("ended"), dict) else None
            cov["ended_n"] = ended.get("n") if ended else None
            if ended is None:
                null_reasons.setdefault("coverage.ended_n", "the board served no ended block")
            elif (ended.get("n") or 0) > 0:
                mid.append(ENDED_NOTE)
        rows_key = "cards"
    fresh = freshness_of(payload, now, null_reasons) if payload else None
    snap = {"rows": rows, "rows_key": rows_key, "extra": extra, "status": status, "error": error,
            "notes_judge": list(notes), "notes_mid": mid, "notes_tail": _extra_notes(built, dropped),
            "null_reasons": null_reasons, "coverage": E.scrub(cov),
            "freshness": E.scrub(fresh) if fresh else None, "strategy": _strategy_of(b, s, sd),
            "built_at": E.iso_utc(now), "fresh_in": fresh_in, "stale_in": _stale_in(b, built),
            "judge_in": {"board": b, "sub": s, "built": _judge_min(built), "n": n_judge, "tr_fault": tr_fault}}
    snap["notes"] = _snap_notes(snap, snap["notes_judge"], rows)
    return snap


def _split_tile(tile: dict) -> tuple:
    """(tile without its series, series {bars, curves, vol_avg}, dropped duplicate names) — `bars5` / `curves5` /
    `vol_avg5` are dropped only when they EQUAL their base series."""
    t = dict(tile)
    dups = [k for k, base in SERIES_DUPES.items() if k in t and base in t and t[k] == t[base]]
    for k in dups:
        t.pop(k)
    series = {k: t.pop(k) for k in SERIES_KEYS if k in t}
    return t, series, dups


def _series_rows_n(series: dict) -> int:
    bars = series.get("bars")
    return len(bars) if isinstance(bars, list) else 0


def _slice_series(series: dict, o: int, n: int) -> dict:
    out = {}
    if "bars" in series:
        out["bars"] = list(series.get("bars") or [])[o:o + n]
    if "curves" in series:
        cs = series.get("curves")
        out["curves"] = ([dict(c, values=list(c.get("values") or [])[o:o + n]) if isinstance(c, dict) else c
                          for c in cs] if isinstance(cs, list) else cs)
    if "vol_avg" in series:
        v = series.get("vol_avg")
        out["vol_avg"] = dict(v, values=list(v.get("values") or [])[o:o + n]) if isinstance(v, dict) else v
    return out


def _serve_series(tool: str, snap: dict, filters: dict, key: tuple, bid: str, offset: int, now: datetime,
                  source: dict) -> dict:
    series, total = snap["series"], snap["rows_n"]
    if offset > total:
        raise BadArgument("bad_cursor", P.BAD_CURSOR_TEXT)
    st = _series_state(snap, now)
    idx = list(range(offset, total))

    def make(part, cursor=_CURSOR_EST):
        n = len(part)
        return {"symbol": snap["symbol"],
                "series": dict(_slice_series(series, offset, n), frames=list(series), rows_n=total, offset=offset),
                "page": P.page_block(None, n, total, True, cursor)}

    n = P.fit(idx, make, len(idx))
    while True:
        more = offset + n < total
        nxt = P.encode(tool, filters, {"k": [key[-1], bid], "o": offset + n}) if more else None
        data = make(idx[:n], nxt)
        data["page"] = P.page_block(None, n, total, more, nxt)
        env = E.make(tool, st["status"], error=snap.get("error"), source=source, freshness=st["freshness"],
                     data=data, notes=[SNAPSHOT_NOTE.format(at=snap["built_at"])], now=now,
                     market_session=_ms(snap["strategy"], now))
        if n <= 1 or E.wire_size(env) <= E.WIRE_CAP_BYTES:
            return env
        n -= 1


def get_setup(board=_MISSING, sub="", symbol=_MISSING, cursor="", **extra) -> dict:
    """ONE served card (slim + plan + symbol_freshness) and its tile WITHOUT the series; `series` {frames, rows_n} and
    `next_cursor` lead to the bars / curves / volume average page by page (one stored tile snapshot); `not_on_board`
    when absent."""
    rt, t0, tool = _RT, time.monotonic(), "get_setup"
    s_log = sub
    try:
        _check_keys(tool, extra)
        b = _check_board(board)
        s = _check_sub(b, sub)
        s_log = s if sub else sub                                   # "" logs "-" on a bad argument, as before
        sym = _check_symbol(symbol)
        cur = _check_cursor(cursor)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt, board if isinstance(board, str) else None), board, s_log, t0)
    source = {"board": b, "sub": s, "side": _side_of(b, s)}
    filters = {"board": b, "sub": s, "symbol": sym}
    if s == LUK_TRACK_SUB:
        exc = BadArgument("unsupported_sub", "the track record has rows, not cards; use list_setups",
                          status="unsupported_sub")
        return _finish(tool, _bad(tool, exc, rt, b), b, s, t0)
    if cur:
        try:
            pass_at, bid, off = _decode_page(tool, filters, cur)
            key = _key_of(tool, b, s, sym, pass_at)
            snap = rt.snapshots.get(key, bid)
            if snap is None:
                raise BadArgument("cursor_expired", EXPIRED_TEXT)
            env = _serve_series(tool, snap, filters, key, bid, off, rt.now(), source)
        except BadArgument as exc:
            return _finish(tool, _bad(tool, exc, rt, b), b, s, t0)
        return _finish(tool, env, b, s, t0)
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, source), b, s, t0)
    lim = int(_gc().TILE_LIMIT_MAX)
    built, terr = _locked(lambda: _build(rt, b, s, lim, focus=sym, want_pass=True), rt.timeout)
    now = rt.now()
    if terr:
        return _finish(tool, _timeout_env(tool, terr, source, now), b, s, t0)
    payload = built["payload"] if isinstance(built.get("payload"), dict) else {}
    tiles = [t for t in payload.get("tiles") or [] if isinstance(t, dict)]
    tile = next((t for t in tiles if str(t.get("symbol") or "").upper() == sym), None)
    null_reasons: dict = {}
    dropped: set = set()
    status, error, notes = judge(b, s, built, len(tiles))
    data = None
    if status not in ("fault", "partial"):
        if tile is None:
            status = "not_on_board"
            notes.append(NOT_ON_BOARD_NOTE)
        else:
            status = "stale" if status == "stale" else "ok"
    truncated = 0
    fresh = freshness_of(payload, now, null_reasons) if payload else None
    if tile is not None and status != "fault":
        card = E.drop_live(_card_of(b, s, tile, payload, built.get("pass_doc"), now, null_reasons), dropped)
        rest, series, dups = _split_tile(E.scrub(E.drop_live(tile, dropped)))
        rows_n = _series_rows_n(series)
        snap = {"series": series, "rows_n": rows_n, "symbol": sym, "status": status, "error": error,
                "freshness": E.scrub(fresh) if fresh else None, "strategy": _strategy_of(b, s),
                "built_at": E.iso_utc(now), "stale_in": _stale_in(b, built)}
        key = _key_of(tool, b, s, sym, (fresh or {}).get("pass_at"))
        bid = rt.snapshots.put(key, snap)
        nxt = P.encode(tool, filters, {"k": [key[-1], bid], "o": 0}) if rows_n > 0 else None
        data = E.scrub({"card": card, "tile": rest, "series": {"frames": list(series), "rows_n": rows_n},
                        "page": P.page_block(None, 0, rows_n, rows_n > 0, nxt)})
        notes.append(SERIES_NOTE)
        if dups:
            notes.append(DUPES_NOTE.format(keys=", ".join(dups)))
        if E.size_of(data) > E.DATA_CAP_BYTES:
            data["tile"] = None
            truncated = 1
            null_reasons["tile"] = f"the full tile is over the {E.DATA_CAP_BYTES}-byte cap; the slim card is served"
    cov, cov_r = FR.coverage(b, s, built.get("pass_doc"), _session_iso(payload))
    null_reasons.update(cov_r)
    cov.update(shown_n=len(tiles), counts=payload.get("counts"), cap=_cap_of(b, s), truncated_n=truncated)
    env = E.make(tool, status, error=error, source=source, freshness=fresh, coverage=cov, data=data,
                 notes=notes + _extra_notes(built, dropped), null_reasons=null_reasons, now=now,
                 market_session=_ms(_strategy_of(b, s), now))
    return _finish(tool, env, b, s, t0)


def _status_rank(st: str) -> int:
    return _STATUS_ORDER.index(st) if st in _STATUS_ORDER else 0


def _store_rows(rt: Runtime, now: datetime) -> tuple:
    """One row per stored list / cache (SPEC v2 §2.7 `source_status`): stockfessor (its newest pass), dual_momentum
    (the latest SEPA scan's time — the engine is NOT run), explosive_growth (the stored board's built_at), price_cache
    (SPY's last stored bar). Each {source, status ok | no_data | fault, at, age_sec, detail, reason} → (rows, log)."""
    rlog = D.ReadLog()
    rdb = rt.accessor().read_db()
    rdb.bind(rlog)
    rows = []

    def row(src, fn):
        try:
            at, detail = fn()
        except Exception as exc:                                    # noqa: BLE001 — class only, never the message
            rows.append({"source": src, "status": "fault", "at": None, "age_sec": None, "detail": None,
                         "reason": f"the read raised {type(exc).__name__}"})
            return
        if detail is None:
            rows.append({"source": src, "status": "no_data", "at": None, "age_sec": None, "detail": None,
                         "reason": E.NO_DATA_NOTE})
            return
        a = _parse_at(at) if not isinstance(at, (int, float)) or isinstance(at, bool) else (
            datetime.fromtimestamp(float(at), tz=timezone.utc) if float(at) > 0 else None)
        rows.append({"source": src, "status": "ok", "at": a, "age_sec":
                     round((now - a).total_seconds(), 1) if a is not None else None, "detail": detail,
                     "reason": None if a is not None else "no time stored"})

    def sf():
        from chart_maps.stockfessor import store as SFS
        d = rdb[SFS.COLL_PASS].find_one({}, {"at": 1, "session": 1, "state": 1}, sort=[("at", -1)])
        return (d or {}).get("at"), ({"session": d.get("session"), "state": d.get("state")} if d else None)

    def dm():
        d = rdb["scan_runs"].find_one({}, {"generated_at": 1, "universe_size": 1, "analyzed": 1},
                                      sort=[("generated_at", -1)])
        return (d or {}).get("generated_at"), ({"universe_size": d.get("universe_size"),
                                                 "analyzed": d.get("analyzed")} if d else None)

    def eg():
        from growth import tracker as GTR
        d = rdb[GTR.COLL].find_one({"_id": "latest"}, {"built_at": 1, "n": 1})
        return (d or {}).get("built_at"), ({"n": d.get("n")} if d else None)

    def pc():
        d = rdb["price_cache"].find_one({"symbol": "SPY"}, {"cached_at": 1, "bars": {"$slice": -1}})
        if not d:
            return None, None
        bars = d.get("bars") if isinstance(d.get("bars"), list) else []
        from sepa.prices import _stored_day
        return d.get("cached_at"), {"symbol": "SPY", "last_bar_day": _stored_day(bars[-1]) if bars else None}

    try:
        for src, fn in (("stockfessor", sf), ("dual_momentum", dm), ("explosive_growth", eg), ("price_cache", pc)):
            row(src, fn)
    finally:
        rdb.unbind()
    return E.scrub(rows), rlog


def source_status(**extra) -> dict:
    """Mongo ping yes / no (a code, never a host) and, per (gajjala, DEFAULT_SUB), (luk, DEFAULT_SUB), (luk, shorts),
    one build with limit=1: pass_at, pass_age_sec, stale, window_open, status, the scanner / entry windows, coverage.
    Plus one row per stored list (stores). Nothing about the entry feed (C5); the Dual Momentum engine never runs."""
    rt, t0, tool = _RT, time.monotonic(), "source_status"
    try:
        _check_keys(tool, extra)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, data={"mongo_ping": False, "error_code": code,
                                                                "sources": [], "stores": []}), None, None, t0)
    pairs = (("gajjala", default_sub("gajjala")), ("luk", default_sub("luk")), ("luk", _lc().LUK_SHORT_SUB))

    def run_all():
        builds = [(b, s, _build(rt, b, s, 1, want_pass=True)) for b, s in pairs]
        return builds, _store_rows(rt, rt.now())

    results, terr = _locked(run_all, rt.timeout)
    now = rt.now()
    if terr:
        return _finish(tool, _timeout_env(tool, terr, None, now, data={"mongo_ping": True, "error_code": None,
                                                                       "sources": [], "stores": []}), None, None, t0)
    builds, (stores, slog) = results
    rows, notes, worst, worst_err = [], [], "ok", None
    for b, s, built in builds:
        payload = built["payload"] if isinstance(built.get("payload"), dict) else {}
        n = len([t for t in payload.get("tiles") or [] if isinstance(t, dict)])
        st, er, nts = judge(b, s, built, n)
        fr = freshness_of(payload, now, {}) if payload else {}
        ms = _ms(_strategy_of(b, s), now) or {}
        cov, _r = FR.coverage(b, s, built.get("pass_doc"), _session_iso(payload))
        rows.append({"board": b, "sub": s, "status": st, "error_code": (er or {}).get("code"),
                     "pass_at": fr.get("pass_at"), "pass_age_sec": fr.get("pass_age_sec"),
                     "stale": fr.get("stale"), "window_open": fr.get("window_open"),
                     "scanner_window_open": (ms.get("scanner_window") or {}).get("is_open"),
                     "trade_window_open": (ms.get("trade_window") or {}).get("is_open"), "coverage": cov})
        notes += [f"{b}/{s}: {x}" for x in nts + _extra_notes(built, set())]
        if st in ("fault", "partial", "stale", "empty") and _status_rank(st) < _status_rank(worst):
            worst, worst_err = st, er
        if (er or {}).get("code") == "write_refused":
            worst, worst_err = "fault", er
    if slog.refused:
        worst, worst_err = "fault", E.err("write_refused", json.dumps([{"coll": r["coll"], "op": r["op"]}
                                                                      for r in slog.refused]))
    notes += [f"stores/{r['source']}: {r['reason']}" for r in stores if r.get("status") == "fault"]
    notes += _extra_notes({"log": slog}, set())
    env = E.make(tool, worst, error=worst_err, data={"mongo_ping": True, "error_code": None, "sources": rows,
                                                     "stores": stores},
                 notes=notes, now=now, market_session=_ms("gajjala", now))
    return _finish(tool, env, None, None, t0)


# ── the six readers ───────────────────────────────────────────────────────────────────────────────────────────────
def _reader(rt: Runtime, tool: str) -> Callable:
    fn = rt.readers.get(tool)
    if fn is not None:
        return fn
    return importlib.import_module(f"mcp_rs.{READER_OF[tool]}").read


def _read_tool(tool: str, args: dict, source: dict, t0: float, strategy: Optional[str] = None) -> dict:
    """ping → lock → `read(rdb, now, args)` with a fresh ReadLog → the envelope. The reader's status is kept unless
    the ReadLog says otherwise: a refused write → `fault` write_refused (data dropped); a read fault under a clean
    status → `partial`. A reader raise → `fault` reader_error; a CursorError / BadArgument → `bad_argument`."""
    rt = _RT
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, source), None, None, t0)

    def work():
        rlog = D.ReadLog()
        rdb = rt.accessor().read_db()
        rdb.bind(rlog)
        now = rt.now()
        box = {"log": rlog, "now": now, "res": None, "raised": None, "bad": None}
        try:
            box["res"] = _reader(rt, tool)(rdb, now, dict(args))
        except P.CursorError as exc:
            box["bad"] = BadArgument(exc.code, exc.message, **exc.extra)
        except BadArgument as exc:
            box["bad"] = exc
        except Exception as exc:                                    # noqa: BLE001 — class only
            box["raised"] = type(exc).__name__
        finally:
            rdb.unbind()
        return box

    box, terr = _locked(work, rt.timeout)
    now = rt.now()
    if terr:
        return _finish(tool, _timeout_env(tool, terr, source, now), None, None, t0)
    rlog, res = box["log"], box["res"]
    if tool == "list_signal_events" and _PROFILE == PROFILE_OPEN:
        res = _without_delivery(res)
    if box["bad"] is not None:
        return _finish(tool, _bad(tool, box["bad"], rt), None, None, t0)
    ms = None
    if isinstance(res, dict) and isinstance(res.get("market_session"), dict):
        ms = res["market_session"]
    elif strategy is not None:
        ms = _ms(strategy, now)
    notes = list((res or {}).get("notes") or []) if isinstance(res, dict) else []
    notes += _extra_notes({"log": rlog}, set())
    src = dict(source)
    if isinstance(res, dict) and isinstance(res.get("source"), dict):
        src.update(res["source"])
    if rlog.refused:
        env = E.make(tool, "fault", error=E.err("write_refused", json.dumps([{"coll": r["coll"], "op": r["op"]}
                                                                             for r in rlog.refused])),
                     source=src, notes=notes, now=now, market_session=ms)
        return _finish(tool, env, None, None, t0)
    if box["raised"] or not isinstance(res, dict) or res.get("status") not in E.STATUSES:
        why = f"the reader raised {box['raised']}" if box["raised"] else "the reader returned no envelope parts"
        env = E.make(tool, "fault", error=E.err("reader_error", why), source=src, notes=notes, now=now,
                     market_session=ms)
        return _finish(tool, env, None, None, t0)
    status, error = res["status"], res.get("error")
    if rlog.faults and status in ("ok", "empty", "no_data", "stale", "not_on_board"):
        status, error = "partial", E.err("read_faults", json.dumps(rlog.faults))
    if status == "no_data" and E.NO_DATA_NOTE not in notes:
        notes.append(E.NO_DATA_NOTE)
    if status in E.ERROR_STATUSES and not isinstance(error, dict):
        error = E.err("reader_error", "the reader gave no error")
    env = E.make(tool, status, error=error, source=src, freshness=res.get("freshness"), coverage=res.get("coverage"),
                 data=res.get("data") if status != "fault" else None, notes=notes,
                 null_reasons=res.get("null_reasons"), now=now, market_session=ms)
    if E.wire_size(env) > E.WIRE_CAP_BYTES:
        env = E.make(tool, "fault", error=E.err("reply_too_large", TOO_LARGE_TEXT.format(cap=E.WIRE_CAP_BYTES)),
                     source=src, notes=notes, now=now, market_session=ms)
    return _finish(tool, env, None, None, t0)


def list_signal_events(since=_MISSING, strategy="all", types="", symbol="", limit=_MISSING, cursor="",
                       **extra) -> dict:
    """The stored signal events (A+, not rung, potentials, stops, exits …) since a time, paged; see mcp_rs.events."""
    rt, t0, tool = _RT, time.monotonic(), "list_signal_events"
    try:
        _check_keys(tool, extra)
        cur = _check_cursor(cursor)
        st = _check_enum("strategy", strategy, EVENT_STRATEGIES, default="all")
        if since is _MISSING or since is None or (isinstance(since, str) and not since.strip()):
            if not cur:
                raise BadArgument("missing_argument", "since is required unless a cursor is given")
            sn = ""
        else:
            sn = check_since(since, rt.now())
        ty = _check_types(types)
        sym = _check_symbol(symbol, required=False)
        lo, hi, dflt = EVENTS_LIMIT
        lim = _check_limit(limit, lo=lo, hi=hi, default=dflt)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    args = {"since": sn or None, "strategy": st, "types": ty, "symbol": sym, "limit": lim, "cursor": cur}
    one = None if st == "all" else st
    return _read_tool(tool, args, {}, t0, strategy=one)


def get_entry_context(symbol=_MISSING, strategy=_MISSING, setup="", **extra) -> dict:
    """The stored context of one entry (setups, daily / weekly, RS, levels, liquidity, stop touch …); see
    mcp_rs.entry_context."""
    rt, t0, tool = _RT, time.monotonic(), "get_entry_context"
    try:
        _check_keys(tool, extra)
        sym = _check_symbol(symbol)
        st = _check_enum("strategy", strategy, ENTRY_STRATEGIES)
        su = _check_setup(st, setup)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    return _read_tool(tool, {"symbol": sym, "strategy": st, "setup": su}, {}, t0, strategy=st)


def check_section_served(section: str) -> None:
    """Open profile: a section of the app's own analysis is refused with its own code (never served as empty)."""
    if _PROFILE == PROFILE_OPEN and section in OPEN_REFUSED_SECTIONS:
        raise BadArgument("section_not_served", f"section {section} is not served here; use one of "
                          f"{', '.join(OPEN_TICKER_SECTIONS)}", allowed=list(OPEN_TICKER_SECTIONS))


def get_ticker_context(symbol=_MISSING, section="summary", cursor="", **extra) -> dict:
    """The stored context of one ticker on or off a board; see mcp_rs.ticker_context."""
    rt, t0, tool = _RT, time.monotonic(), "get_ticker_context"
    try:
        _check_keys(tool, extra)
        sym = _check_symbol(symbol)
        if isinstance(section, str):
            check_section_served(section.strip().lower())
        sec = _check_enum("section", section, OPEN_TICKER_SECTIONS if _PROFILE == PROFILE_OPEN else TICKER_SECTIONS,
                          default="summary")
        cur = _check_cursor(cursor)
        if cur and sec not in TICKER_CURSOR_SECTIONS:
            raise BadArgument("cursor_not_allowed", "a cursor pages daily_bars or weekly_bars only")
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    return _read_tool(tool, {"symbol": sym, "section": sec, "cursor": cur}, {}, t0)


def get_breakout_history(symbol=_MISSING, cursor="", **extra) -> dict:
    """The ticker Breakouts tab's history from the stored daily bars; see mcp_rs.breakouts."""
    rt, t0, tool = _RT, time.monotonic(), "get_breakout_history"
    try:
        _check_keys(tool, extra)
        sym = _check_symbol(symbol)
        cur = _check_cursor(cursor)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    return _read_tool(tool, {"symbol": sym, "cursor": cur}, {}, t0)


def get_quote(symbol=_MISSING, **extra) -> dict:
    """The last stored trade of one symbol with its exchange time and age (no bid / ask); see mcp_rs.quote."""
    rt, t0, tool = _RT, time.monotonic(), "get_quote"
    try:
        _check_keys(tool, extra)
        sym = _check_symbol(symbol)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    return _read_tool(tool, {"symbol": sym}, {}, t0)


def list_board(board=_MISSING, limit=_MISSING, cursor="", **extra) -> dict:
    """A stored list (stockfessor | dual_momentum | explosive_growth), paged; see mcp_rs.lists."""
    rt, t0, tool = _RT, time.monotonic(), "list_board"
    try:
        _check_keys(tool, extra)
        bd = _check_enum("board", board, LIST_BOARDS)
        lim = _check_limit(limit, default=LIST_LIMIT_DEFAULT)
        cur = _check_cursor(cursor)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    return _read_tool(tool, {"board": bd, "limit": lim, "cursor": cur}, {}, t0,
                      strategy="stockfessor" if bd == "stockfessor" else None)


# ── the rules of SEPA Short Term (spec sepa_short_term v2.1 §4, §7 WP-6) ───────────────────────────────────────────
SCAN_RULES_SOURCE = "sepa.short_term.rules"
SCAN_RULES_NOTE = ("Research. Unmeasured. Not the strict 8/8 list. The same module, rules_sha and versions as GET "
                   "/sepa/short-term/rules and docs/sepa/short_term_rules.md; every row of the view carries "
                   "rule_id@version")
SCAN_RULES_INDEX_NOTE = "the index of every rule; ask get_scan_rules(rule_id=...) for one rule's text, params and sources"
SCAN_RULE_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-]{1,31}(@[0-9][0-9.]{0,15})?$")


def _rules_mod():
    from sepa.short_term import rules as R                       # stdlib only: loads nothing from the app
    return R


def scan_rule_ids() -> tuple:
    """Every rule id, in the module's order (built from `sepa.short_term.rules`, never typed here)."""
    return tuple(_rules_mod().RULES)


def _check_rule_id(rule_id) -> tuple:
    """('' | id, version | None). Case and spaces are forgiven; `id@version` must name the live version."""
    if rule_id is None or (isinstance(rule_id, str) and not rule_id.strip()):
        return "", None
    if not isinstance(rule_id, str):
        raise BadArgument("bad_type", "rule_id must be a string")
    w = rule_id.strip().upper()
    if not SCAN_RULE_RE.match(w):
        raise BadArgument("bad_value", "rule_id must look like an id from the index (empty = the index)")
    rid, _, ver = w.partition("@")
    R = _rules_mod()
    if rid not in R.RULES:
        close = difflib.get_close_matches(rid, list(R.RULES), n=1, cutoff=0.6)
        raise BadArgument("unknown_rule", "no such rule; empty rule_id lists them", allowed=list(R.RULES),
                          **({"did_you_mean": close[0]} if close else {}))
    if ver and ver != R.RULES[rid]["version"]:
        raise BadArgument("version_mismatch", "that version is not the live one", live=R.ref(rid))
    return rid, ver or None


def _rules_index(R) -> list:
    out = []
    for rid in R.RULES:
        r = R.RULES[rid]
        labels: dict = {}
        for p in r["params"].values():
            labels[p["label"]] = labels.get(p["label"], 0) + 1
        out.append({"id": rid, "ref": R.ref(rid), "section": r["section"], "title": r["title"],
                    "status": r["status"], "labels": labels,
                    "unmeasured": [k for k, p in r["params"].items() if p["label"] == "UNMEASURED"],
                    "legal_states": list(R.LEGAL_STATES.get(rid, ()))})
    return out


def get_scan_rules(rule_id="", **extra) -> dict:
    """The SEPA Short Term ruleset (`sepa.short_term.rules.public()`): empty → the index; an id → that one rule.
    Reads no store: no Mongo ping, no lock, no write, no fetch (a module of constants)."""
    rt, t0, tool = _RT, time.monotonic(), "get_scan_rules"
    try:
        _check_keys(tool, extra)
        rid, _ver = _check_rule_id(rule_id)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    R = _rules_mod()
    pub = R.public()
    head = {k: pub[k] for k in ("ruleset_version", "effective", "rules_sha", "labels", "non_listed_states")}
    src = {"module": SCAN_RULES_SOURCE}
    if rid:
        rule = next(r for r in pub["rules"] if r["id"] == rid)
        data = dict(head, ref=R.ref(rid), rule=rule, legal_states=pub["legal_states"].get(rid))
        notes = [SCAN_RULES_NOTE]
    else:
        data = dict(head, section_order=pub["section_order"], rules=_rules_index(R))
        notes = [SCAN_RULES_NOTE, SCAN_RULES_INDEX_NOTE]
    env = E.make(tool, "ok", source=src, data=data, notes=notes, now=rt.now())
    if E.size_of(env["data"]) > E.DATA_CAP_BYTES or E.wire_size(env) > E.WIRE_CAP_BYTES:
        env = E.make(tool, "fault", error=E.err("reply_too_large", TOO_LARGE_TEXT.format(cap=E.WIRE_CAP_BYTES)),
                     source=src, notes=notes, now=rt.now())
    return _finish(tool, env, None, None, t0)


TOOLS = {"list_setups": list_setups, "get_setup": get_setup, "source_status": source_status,
         "list_signal_events": list_signal_events, "get_entry_context": get_entry_context,
         "get_ticker_context": get_ticker_context, "get_breakout_history": get_breakout_history,
         "get_quote": get_quote,
         "list_board": list_board, "get_scan_rules": get_scan_rules}


def call(name: str, arguments: Optional[dict] = None) -> dict:
    """Dispatch by name with a raw arguments dict (the server's path): a non-dict → bad_argument."""
    fn = TOOLS.get(name)
    if fn is None:
        raise KeyError(name)
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict) or not all(isinstance(k, str) for k in args):
        return E.make(name, "bad_argument", error=E.err("bad_type", "arguments must be an object"), now=_RT.now())
    return fn(**args)


__all__ = ["BOARDS", "CALL_TIMEOUT_SEC", "TOOL_ARGS", "READER_OF", "Runtime", "set_runtime", "runtime",
           "served_subs", "real_subs", "default_sub", "resolve_sub_word", "did_you_mean", "slim_card", "freshness_of",
           "judge", "check_since", "list_setups", "get_setup", "source_status", "list_signal_events",
           "get_entry_context", "get_ticker_context", "get_breakout_history", "list_board", "TOOLS", "call",
           "POSSIBLY_FAILED_NOTE", "NOT_ON_BOARD_NOTE", "BadArgument", "FULL_LIST_MAX", "SNAPSHOT_MAX",
           "SNAPSHOT_TTL_SEC", "EVENT_TYPES", "EVENT_STRATEGIES", "ENTRY_STRATEGIES", "TICKER_SECTIONS", "LIST_BOARDS",
           "EVENTS_LIMIT", "LIST_LIMIT_DEFAULT", "LUK_TRACK_SUB", "get_scan_rules", "scan_rule_ids",
           "TICKER_CURSOR_SECTIONS", "SCAN_RULES_SOURCE", "PROFILE_OWNER", "PROFILE_OPEN", "set_profile", "profile",
           "get_quote", "OPEN_TOOLS_DEFAULT", "OPEN_TICKER_SECTIONS", "OPEN_REFUSED_SECTIONS", "check_section_served"]
