"""🔌 The three read-only tools as plain functions (BUILD SPEC mcp 2026-12-24 §4.5). `server.py` only wraps them.

Every tool: validate the arguments (no DB call) → `acc.ping()` (a failure → `unavailable`, the builder is never called)
→ read / build under ONE threading.Lock with a 25 s wall timeout (→ `fault`, code `timeout`) → the envelope.
One log line per call (§4.7): tool, board, sub, status, code, pass age, ms — never an argument value beyond a validated
board / sub, never a URL, a db name, an exception message or an env value.

There is NO `owner`, `live`, `today` or `variant` argument: any such key is an unknown key → `bad_argument`.
`owner=False` is a literal at both builder call sites; GT gets `live_rows=None, today=None`.

Builders and constants are imported lazily inside the functions (after server.main's install_process_guards). This
module never imports chart_maps.api, main, live_feed, live_hub, a scan / stream route, card frames, entry tape or the
tvc bars. Validation reads the `constants` modules only (no builder).
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from . import db as D
from . import envelope as E

log = logging.getLogger("mcp_rs.tools")

BOARDS = ("gajjala", "luk")
CALL_TIMEOUT_SEC = 25.0                 # spec §4.5 — the wall timeout of one call's read / build
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")   # spec §4.5 (= GC BROKER_SYMBOL_MAX_LEN's ticker shape)
TOOL_ARGS = {"list_setups": ("board", "sub", "limit"), "get_setup": ("board", "sub", "symbol"), "source_status": ()}
_MISSING = object()

POSSIBLY_FAILED_NOTE = ("possibly failed pass: 0 cards and 0 counts (a Luk pass whose loads all failed reads ok)")
NOT_ON_BOARD_NOTE = "not on this board — says nothing about whether the name was screened"
LIVE_DROPPED_NOTE = "dropped live keys (no live price is served): {keys}"
STRAY_NOTE = ("{n} reader(s) that open their own Mongo client were refused (read-only by construction); what they "
              "feed is missing from this payload")
NOT_SERVED = "not served by the {board} tile"
COUNTS_NOTE = "Luk counts are int(... or 0) (luk/tab.py counts_block): a 0 may mean unknown"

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
_STATUS_ORDER = ("fault", "partial", "stale", "empty", "ok")


class Runtime:
    """The process seams: the accessor, the clock (None → the builders' own clock and the server clock), the two
    builders (None → GT.build / LT.build, imported lazily) and the call timeout. Tests swap it with set_runtime."""

    def __init__(self, acc: Optional[D.Accessor] = None, clock: Optional[Callable] = None,
                 gt_build: Optional[Callable] = None, lt_build: Optional[Callable] = None,
                 timeout: Optional[float] = None):
        self.acc = acc
        self.clock = clock
        self.gt_build = gt_build
        self.lt_build = lt_build
        self.timeout = CALL_TIMEOUT_SEC if timeout is None else float(timeout)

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


# ── the vocabularies, read at call time from the constants modules (never typed twice) ─────────────────────────────
def _gc():
    from chart_maps.gajjala import constants as GC
    return GC


def _lc():
    from chart_maps.luk import constants as LC
    return LC


def served_subs(board: str) -> tuple:
    """gajjala = GC.SETUPS + GC.POTENTIAL_SUB; luk = LC.SETUPS + LC.LUK_SHORT_SUB (spec §4.5)."""
    if board == "gajjala":
        GC = _gc()
        return tuple(GC.SETUPS) + (GC.POTENTIAL_SUB,)
    LC = _lc()
    return tuple(LC.SETUPS) + (LC.LUK_SHORT_SUB,)


def real_subs(board: str) -> frozenset:
    """Every sub the board itself answers (C12, derived): gajjala = GC.SUBS keys + the two off-strip keys GT.resolve_sub
    accepts (gajjala/tab.py:1924-1927); luk = LC.SUBS keys (= LT.SUB_KEYS)."""
    if board == "gajjala":
        GC = _gc()
        return frozenset({k for k, _e, _l in GC.SUBS} | {GC.PAST_APLUS_SUB, GC.STOCKFESSOR_SUB})
    return frozenset(k for k, _e, _l in _lc().SUBS)


def default_sub(board: str) -> str:
    return _gc().DEFAULT_SUB if board == "gajjala" else _lc().DEFAULT_SUB


def _side_of(board: str, sub: str) -> Optional[str]:
    """luk shorts → "short"; luk's other served subs are LC.SETUPS (the long setups — LC: LUK_SHORT_SETUPS are NEVER
    added to SETUPS) → "long"; gajjala serves no side → None."""
    if board != "luk":
        return None
    return "short" if sub == _lc().LUK_SHORT_SUB else "long"


def _cap_of(board: str, sub: str):
    """The board's own shortlist cap by name: luk longs LC.LUK_SHORTLIST_MAX, luk shorts LC.LUK_SHORT_SHORTLIST_MAX;
    gajjala serves none → None."""
    if board != "luk":
        return None
    LC = _lc()
    return LC.LUK_SHORT_SHORTLIST_MAX if sub == LC.LUK_SHORT_SUB else LC.LUK_SHORTLIST_MAX


# ── argument checks (no DB call) ──────────────────────────────────────────────────────────────────────────────────
class BadArgument(Exception):
    def __init__(self, code: str, message: str, status: str = "bad_argument"):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _as_int(v) -> Optional[int]:
    """A whole number: an int (never a bool) or a finite integral float (24.0 → 24); anything else (str "24") → None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return None


def _check_keys(tool: str, extra: dict) -> None:
    if extra:
        names = sorted(str(k)[:40] for k in extra)
        raise BadArgument("unknown_key", f"{tool} takes only {', '.join(TOOL_ARGS[tool]) or 'no arguments'}; "
                                         f"unknown: {', '.join(names)}")


def _check_board(board) -> str:
    if board is _MISSING:
        raise BadArgument("missing_argument", "board is required (gajjala or luk)")
    if not isinstance(board, str):
        raise BadArgument("bad_type", f"board must be a string; got {type(board).__name__}")
    if board not in BOARDS:
        raise BadArgument("unknown_board", "board must be one of gajjala, luk")
    return board


def _check_sub(board: str, sub) -> str:
    if sub is _MISSING:
        raise BadArgument("missing_argument", "sub is required (\"\" = the board's default sub)")
    if not isinstance(sub, str):
        raise BadArgument("bad_type", f"sub must be a string; got {type(sub).__name__}")
    s = sub or default_sub(board)
    served = served_subs(board)
    if s in served:
        return s
    if s in real_subs(board):
        raise BadArgument("unsupported_sub", f"{board} sub {s!r} is a board sub this tool does not serve; use one of "
                                             f"{', '.join(served)}", status="unsupported_sub")
    raise BadArgument("unknown_sub", f"that {board} sub is not one of {', '.join(served)}")   # never echoed


def _check_limit(limit) -> int:
    GC = _gc()
    if limit is _MISSING:
        return int(GC.TILE_LIMIT_DEFAULT)
    n = _as_int(limit)
    if n is None:
        raise BadArgument("bad_type", f"limit must be a whole number; got {type(limit).__name__}")
    if not 1 <= n <= int(GC.TILE_LIMIT_MAX):
        raise BadArgument("out_of_range", f"limit must be 1..{int(GC.TILE_LIMIT_MAX)}")
    return n


def _check_symbol(symbol) -> str:
    if symbol is _MISSING:
        raise BadArgument("missing_argument", "symbol is required")
    if not isinstance(symbol, str):
        raise BadArgument("bad_type", f"symbol must be a string; got {type(symbol).__name__}")
    s = symbol.strip().upper()
    if not SYMBOL_RE.match(s):
        raise BadArgument("bad_symbol", "symbol must be a ticker: one letter then up to 9 letters, digits, . or -")
    return s


# ── the build under the lock ──────────────────────────────────────────────────────────────────────────────────────
def _locked(fn: Callable, timeout: float):
    """(value, None) | (None, "timeout"). ONE call at a time: the worker holds the lock until its build ends, even
    past the timeout (a later call then waits on the lock inside its own budget)."""
    deadline = time.monotonic() + timeout
    if not _LOCK.acquire(timeout=max(0.0, timeout)):
        return None, "timeout"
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


def _build(rt: Runtime, board: str, sub: str, limit: int, focus: str = "") -> dict:
    """One build over the read-only stores with a fresh ReadLog bound (C10) → {payload, log, raised}."""
    acc = rt.accessor()
    rlog = D.ReadLog()
    rdb = acc.read_db()
    rdb.bind(rlog)
    payload, raised = None, None
    try:
        if board == "gajjala":
            store = D.read_store_gg(rdb, rlog)
            build = rt.gt_build
            if build is None:
                from chart_maps.gajjala import tab as GT
                build = GT.build
            payload = build(sub, focus=focus, limit=limit, now=rt.builder_now(), store=store,
                            owner=False, live_rows=None, today=None)
        else:
            store = D.read_store_luk(rdb, rlog)
            build = rt.lt_build
            if build is None:
                from chart_maps.luk import tab as LT
                build = LT.build
            payload = build(sub, focus=focus, limit=limit, now=rt.builder_now(), store=store,
                            gg5_store=None, owner=False)
    except Exception as exc:                                        # noqa: BLE001
        raised = type(exc).__name__
    finally:
        rdb.unbind()
    return {"payload": payload, "log": rlog, "raised": raised}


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


def _cap_cards(data: dict, key: str = "cards") -> int:
    """Drop cards from the end until the serialized `data` fits E.DATA_CAP_BYTES; → how many were dropped."""
    n = 0
    while data.get(key) and E.size_of(data) > E.DATA_CAP_BYTES:
        data[key].pop()
        n += 1
    return n


def _extra_notes(built: dict, dropped: set) -> list:
    out = []
    if dropped:
        out.append(LIVE_DROPPED_NOTE.format(keys=", ".join(sorted(dropped))))
    n = len(built["log"].stray) if built.get("log") is not None else 0
    if n:
        out.append(STRAY_NOTE.format(n=n))
    return out


def _log_call(tool: str, board, sub, status: str, code, age, t0: float) -> None:
    b = board if board in BOARDS else "-"
    s = sub if isinstance(sub, str) and b != "-" and sub in real_subs(b) | set(served_subs(b)) else "-"
    log.info("mcp_rs tool=%s board=%s sub=%s status=%s code=%s pass_age_s=%s ms=%d", tool, b, s, status,
             code or "-", "-" if age is None else age, int((time.monotonic() - t0) * 1000))


def _finish(tool: str, env: dict, board, sub, t0: float) -> dict:
    age = (env.get("freshness") or {}).get("pass_age_sec") if isinstance(env.get("freshness"), dict) else None
    _log_call(tool, board, sub, env["status"], (env.get("error") or {}).get("code"), age, t0)
    return env


def _bad(tool: str, exc: BadArgument, rt: Runtime, board=None, sub=None) -> dict:
    src = {"board": board if board in BOARDS else None}
    return E.make(tool, exc.status, error=E.err(exc.code, exc.message), source=src, now=rt.now())


def _unavailable(tool: str, code: str, rt: Runtime, source: Optional[dict] = None, data=None) -> dict:
    return E.make(tool, "unavailable", error=E.err(code, "Mongo did not answer the ping; nothing was read"),
                  source=source, data=data, now=rt.now())


# ── the tools ─────────────────────────────────────────────────────────────────────────────────────────────────────
def list_setups(board=_MISSING, sub="", limit=_MISSING, **extra) -> dict:
    """The served cards of one board sub (slim projection), its freshness and coverage, as stored in Mongo."""
    rt, t0, tool = _RT, time.monotonic(), "list_setups"
    try:
        _check_keys(tool, extra)
        b = _check_board(board)
        s = _check_sub(b, sub)
        lim = _check_limit(limit)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt, board if isinstance(board, str) else None), board, sub, t0)
    source = {"board": b, "sub": s, "side": _side_of(b, s)}
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, source), b, s, t0)
    built, terr = _locked(lambda: _build(rt, b, s, lim), rt.timeout)
    now = rt.now()
    if terr:
        env = E.make(tool, "fault", error=E.err(terr, "the board build did not finish in time" if terr == "timeout"
                                                else "the build worker failed"), source=source, now=now)
        return _finish(tool, env, b, s, t0)
    payload = built["payload"] if isinstance(built.get("payload"), dict) else {}
    tiles = [t for t in payload.get("tiles") or [] if isinstance(t, dict)]
    null_reasons: dict = {}
    dropped: set = set()
    cards = [E.drop_live(slim_card(b, t, null_reasons), dropped) for t in tiles]
    for t in tiles:                                                 # the live keys the tiles serve (none reach output)
        E.drop_live(t, dropped)
    status, error, notes = judge(b, s, built, len(tiles))
    data = E.scrub({"cards": cards})
    truncated = _cap_cards(data)
    cap = _cap_of(b, s)
    if cap is None:
        null_reasons.setdefault("coverage.cap", "the gajjala board serves no shortlist cap")
    coverage = {"shown_n": len(tiles), "limit": lim, "at_limit": len(tiles) >= lim,
                "counts": payload.get("counts"), "cap": cap, "capped_n": None, "unscreened_n": None,
                "coverage_known": False, "truncated_n": truncated}
    if b == "luk":
        coverage["counts_zero_may_mean_unknown"] = True
        notes.append(COUNTS_NOTE)
    fresh = freshness_of(payload, now, null_reasons) if payload else None
    env = E.make(tool, status, error=error, source=source, freshness=fresh, coverage=coverage,
                 data=data if status != "fault" else None, notes=notes + _extra_notes(built, dropped),
                 null_reasons=null_reasons, now=now)
    return _finish(tool, env, b, s, t0)


def get_setup(board=_MISSING, sub="", symbol=_MISSING, **extra) -> dict:
    """ONE served card (slim + the full served tile, scrubbed, live keys dropped); `not_on_board` when absent."""
    rt, t0, tool = _RT, time.monotonic(), "get_setup"
    try:
        _check_keys(tool, extra)
        b = _check_board(board)
        s = _check_sub(b, sub)
        sym = _check_symbol(symbol)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt, board if isinstance(board, str) else None), board, sub, t0)
    source = {"board": b, "sub": s, "side": _side_of(b, s)}
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, source), b, s, t0)
    lim = int(_gc().TILE_LIMIT_MAX)
    built, terr = _locked(lambda: _build(rt, b, s, lim, focus=sym), rt.timeout)
    now = rt.now()
    if terr:
        env = E.make(tool, "fault", error=E.err(terr, "the board build did not finish in time" if terr == "timeout"
                                                else "the build worker failed"), source=source, now=now)
        return _finish(tool, env, b, s, t0)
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
    if tile is not None and status != "fault":
        data = E.scrub({"card": E.drop_live(slim_card(b, tile, null_reasons), dropped),
                        "tile": E.drop_live(tile, dropped)})
        if E.size_of(data) > E.DATA_CAP_BYTES:
            data["tile"] = None
            truncated = 1
            null_reasons["tile"] = f"the full tile is over the {E.DATA_CAP_BYTES}-byte cap; the slim card is served"
    coverage = {"shown_n": len(tiles), "limit": lim, "at_limit": len(tiles) >= lim, "counts": payload.get("counts"),
                "cap": _cap_of(b, s), "capped_n": None, "unscreened_n": None, "coverage_known": False,
                "truncated_n": truncated}
    fresh = freshness_of(payload, now, null_reasons) if payload else None
    env = E.make(tool, status, error=error, source=source, freshness=fresh, coverage=coverage, data=data,
                 notes=notes + _extra_notes(built, dropped), null_reasons=null_reasons, now=now)
    return _finish(tool, env, b, s, t0)


def _status_rank(st: str) -> int:
    return _STATUS_ORDER.index(st) if st in _STATUS_ORDER else 0


def source_status(**extra) -> dict:
    """Mongo ping yes / no (a code, never a host) and, per (gajjala, DEFAULT_SUB), (luk, DEFAULT_SUB), (luk, shorts),
    one build with limit=1: pass_at, pass_age_sec, stale, window_open, status. Nothing about the entry feed (C5)."""
    rt, t0, tool = _RT, time.monotonic(), "source_status"
    try:
        _check_keys(tool, extra)
    except BadArgument as exc:
        return _finish(tool, _bad(tool, exc, rt), None, None, t0)
    code = rt.accessor().ping()
    if code:
        return _finish(tool, _unavailable(tool, code, rt, data={"mongo_ping": False, "error_code": code,
                                                                "sources": []}), None, None, t0)
    pairs = (("gajjala", default_sub("gajjala")), ("luk", default_sub("luk")), ("luk", _lc().LUK_SHORT_SUB))

    def run_all():
        return [(b, s, _build(rt, b, s, 1)) for b, s in pairs]

    results, terr = _locked(run_all, rt.timeout)
    now = rt.now()
    if terr:
        env = E.make(tool, "fault", error=E.err(terr, "the board builds did not finish in time" if terr == "timeout"
                                                else "the build worker failed"),
                     data={"mongo_ping": True, "error_code": None, "sources": []}, now=now)
        return _finish(tool, env, None, None, t0)
    rows, notes, worst, worst_err = [], [], "ok", None
    for b, s, built in results:
        payload = built["payload"] if isinstance(built.get("payload"), dict) else {}
        n = len([t for t in payload.get("tiles") or [] if isinstance(t, dict)])
        st, er, nts = judge(b, s, built, n)
        fr = freshness_of(payload, now, {}) if payload else {}
        rows.append({"board": b, "sub": s, "status": st, "error_code": (er or {}).get("code"),
                     "pass_at": fr.get("pass_at"), "pass_age_sec": fr.get("pass_age_sec"),
                     "stale": fr.get("stale"), "window_open": fr.get("window_open")})
        notes += [f"{b}/{s}: {x}" for x in nts + _extra_notes(built, set())]
        if st in ("fault", "partial", "stale", "empty") and _status_rank(st) < _status_rank(worst):
            worst, worst_err = st, er
        if (er or {}).get("code") == "write_refused":
            worst, worst_err = "fault", er
    env = E.make(tool, worst, error=worst_err, data={"mongo_ping": True, "error_code": None, "sources": rows},
                 notes=notes, now=now)
    return _finish(tool, env, None, None, t0)


TOOLS = {"list_setups": list_setups, "get_setup": get_setup, "source_status": source_status}


def call(name: str, arguments: Optional[dict] = None) -> dict:
    """Dispatch by name with a raw arguments dict (the server's path): a non-dict → bad_argument."""
    fn = TOOLS.get(name)
    if fn is None:
        raise KeyError(name)
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict) or not all(isinstance(k, str) for k in args):
        return E.make(name, "bad_argument", error=E.err("bad_type", "arguments must be an object"), now=_RT.now())
    return fn(**args)


__all__ = ["BOARDS", "CALL_TIMEOUT_SEC", "TOOL_ARGS", "Runtime", "set_runtime", "runtime", "served_subs",
           "real_subs", "default_sub", "slim_card", "freshness_of", "judge", "list_setups", "get_setup",
           "source_status", "TOOLS", "call", "POSSIBLY_FAILED_NOTE", "NOT_ON_BOARD_NOTE"]
