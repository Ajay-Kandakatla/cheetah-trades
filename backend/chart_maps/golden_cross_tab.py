"""📈 Golden Cross tab on Chart Maps (Ajay 2026-12-20).

The asks, verbatim, in order:
  1. "Also can you give me a new page for Golden cross. Where 50day MA crosses
     over 200 MA? I need this in chart maps left of Gajjala.. Even if the cross
     happened with in a week show me that.."
  2. "The cross has to be angled really well like atleast 50%"
  3. "In an uptrend"
  4. (asked how to measure the angle) "Show all, I pick" — every cross listed
     with its angle printed and a slider, no cut by default.
  5. "May be worth showing MAC D to be over the zero line? to find the right
     uptrends?"
  6. (2026-12-21) "In the golder cross just give am filter that says
     reclaiming 200 MA" — the rule sentence of the read is the RELAYED card
     pick "Back above in last week" (spec gc_reclaim rev 2, HIS CALL 1);
     READING L is built (HIS CALL 2): the close below must be one of the last
     `CROSS_WINDOW_SESSIONS` closes, the latest one included.

THE LIST. Every universe name whose `SMA_FAST`-day simple average of the close
closed above its `SMA_SLOW`-day simple average on one of the last
`CROSS_WINDOW_SESSIONS` CLOSED daily sessions, after being at or below it the
session before, and is still above it at the latest close. The pair is compared
at `PX_DP` decimals (two means of the same closes can differ by 1e-13). Closed
bars only: `KL.closed_frame` drops every bar dated the session, and the session
rolls at `KL.ROLL_AT` (20:00 ET) — today's unfinished bar never makes a cross.

READ OFF THE FRAME, NEVER A FILTER HERE: the angle (the 50-day's mean daily %
change over `SLOPE_SESSIONS` ending at the cross, as atan degrees; 1 %/session
= 45°), the 200-day's direction (the SIGN of the served 200-day slope), how far
the close already sits above each average, how many sessions the 50 spent at
or below the 200 right before this cross, the MACD (12/26/9) line at the
latest close, and the 200-day reclaim (`reclaim_read`: the latest close above
the `SMA_SLOW`-day after a close below it on one of the `_reclaim_prior()`
closed sessions before it; true / false / null = unknown). The MACD, reclaim
and angle filters are client-side views over the served tiles; MACD starts ON
(`MACD_DEFAULT_ON`, his uptrend test), the reclaim OFF (`RECLAIM_DEFAULT_ON`),
the angle at 0 (`ANGLE_DEFAULT_DEG`).

THE MEMO. The whole read is built in a background thread on ONE
`prices.bulk_cached_frames` read (Mongo, never a fetch), keyed (session,
universe) — the 📉 / 🕯️ shape; a request only orders the held rows.
WRITES NOTHING. No push, no alert, no lane.

MEASURED. The plain 50/200 cross was measured 2026-12-18 on names trading
`DR.LIQ_THIN_USD` to under `DR.LIQ_DEEP_USD` a day — NULL at 1 / 5 / 20
sessions (eod-audits/research/2026-12-17_cross_alerts/report.md:142-156). The
angle, the 200-day direction, the MACD filter and the reclaim filter are not
measured. Every served
sentence is a FUNCTION built at call time from the constants below; none is a
module constant.
"""
from __future__ import annotations

import copy
import logging
import math
import threading
import time
from datetime import date, datetime
from typing import Optional

import pandas as pd

from chart_maps import fallen_tab as FAL
from sepa import prices
from supply_demand import demand_reentry as DR
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.golden_cross_tab")

# ---------------------------------------------------------------------------
# constants (spec 2026-12-20 rev 2 §3.1 — each tagged with its source)
# ---------------------------------------------------------------------------
TAB_KEY = "golden_cross"
MARK = "\U0001F4C8"                             # 📈 (no VS16)
TAB_LABEL = f"{MARK} Golden Cross"             # == TAB_META.golden_cross.label (contract)
BLOCK_KEY = "golden_cross_board"
TILE_KEY = "golden_cross"
SMA_FAST = 50                 # Ajay 2026-12-20: "Where 50day MA crosses over 200 MA"
SMA_SLOW = 200                # same sentence
CROSS_WINDOW_SESSIONS = 5     # Ajay 2026-12-20: "Even if the cross happened with in a week" — one trading week (HIS CALL 5)
SLOPE_SESSIONS = CROSS_WINDOW_SESSIONS   # the same week; never a second number
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9   # Ajay 2026-12-20 "MAC D" — the standard setting (== frontend tvcIndicators)
ANGLE_UNIT_PCT = 1.0          # convention: 1 %/session = 45° (HIS CALL 3)
MIN_BARS = SMA_SLOW + 1       # derived: the pair on two consecutive closed bars
READ_SPAN = SMA_SLOW + CROSS_WINDOW_SESSIONS + SLOPE_SESSIONS   # derived: bars the read touches
PX_DP = 4                     # == board._frame_to_bars precision (transport; HIS CALL 8)
ANGLE_MIN_DEG, ANGLE_MAX_DEG, ANGLE_DEFAULT_DEG = 0, 90, 0     # atan's range; "Show all, I pick"
MACD_DEFAULT_ON = True        # his uptrend test: "In an uptrend" + "May be worth showing MAC D to be over the zero line? to find the right uptrends?" (main session 2026-12-20; hidden names are counted, one click shows all)
RECLAIM_KEY = "reclaim200"
RECLAIM_DEFAULT_ON = False    # Ajay 2026-12-21: "just give am filter that says reclaiming 200 MA" — nothing hidden until he ticks it (== frontend GC_RECLAIM_DEFAULT_ON, contract)
MACD_STATES = ("above", "not_above", "unknown")
SMA200_DIRS = ("rising", "falling", "flat", "unknown")         # the SIGN of the served slope200_pct — no number
STATUSES = ("no_bars", "stale", "short_history", "bad_bars", "data_suspect", "no_cross", "crossed_back", "fired")
COUNT_KEYS = ("scanned",) + STATUSES
COHORT_KEYS = ("macd_above", "macd_not_above", "macd_unknown", "macd_same_as_close50",
               "sma200_rising", "sma200_falling", "sma200_flat", "sma200_unknown", "outside_measured")
MARKER_KIND = "ma_cross"
EXTRA_MA = (("sma50", f"{SMA_FAST} SMA", SMA_FAST, "sma"),)   # board.MA_SPECS tuple shape
MEMO_TTL_SEC = FAL.MEMO_TTL_SEC          # imported — cache freshness, NOT a rule
FAIL_RETRY_SEC = FAL.FAIL_RETRY_SEC      # imported — retry cadence, NOT a rule
MEASURED_ON = "2026-12-18"               # eod-audits/research/2026-12-17_cross_alerts/report.md:148-154
MEASURED_HORIZONS = (1, 5, 20)           # same report — sessions after the cross
MEASURED_ADV_MIN_USD = DR.LIQ_THIN_USD   # the study's range, by name (prereg.md:180-181)
MEASURED_ADV_MAX_USD = DR.LIQ_DEEP_USD   # same — the study binds "< LIQ_DEEP_USD"
DEFAULT_SORT = "default"                 # == board.DEFAULT_SORT (test-pinned; no board import here)

_memo: dict = {}                # (session_iso, ukey) -> entry
_warming: set = set()
_failures: dict = {}            # key -> (ts, reason)
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _f(v) -> Optional[float]:
    return KL._f(v)


def _r(v, dp: int) -> Optional[float]:
    """NaN-safe round; -0.0 is served as 0.0."""
    x = _f(v)
    return None if x is None else round(x, dp) + 0.0


def _n(x) -> str:
    return f"{int(x or 0):,}"


def _c(counts: dict, k: str) -> int:
    try:
        return int((counts or {}).get(k) or 0)
    except (TypeError, ValueError):
        return 0


def _crosses(n: int) -> str:
    return "cross" if int(n) == 1 else "crosses"


def _pair() -> str:
    return f"{SMA_FAST}-over-{SMA_SLOW}"


def _usd_m(x: float) -> str:
    return f"${float(x) / 1e6:g}M"


def _deg_at_unit() -> int:
    """The degrees one ANGLE_UNIT_PCT per session reads as (45 by atan)."""
    return int(round(math.degrees(math.atan(1.0))))


def _vals(series) -> list:
    return [_f(v) for v in list(series)]


# ---------------------------------------------------------------------------
# the read (PURE)
# ---------------------------------------------------------------------------
def session_for(now: datetime) -> date:
    """== FAL.session_for (KL.levels_session): the session rolls at KL.ROLL_AT."""
    return FAL.session_for(now)


def sma_pair(close) -> tuple:
    """(SMA_FAST, SMA_SLOW) simple averages of the close as raw floats, None in
    the warm-up (`close.rolling(n).mean()`, the board convention)."""
    s = close if isinstance(close, pd.Series) else pd.Series(list(close), dtype=float)
    s = s.astype(float)
    return _vals(s.rolling(SMA_FAST).mean()), _vals(s.rolling(SMA_SLOW).mean())


def _rd(v) -> Optional[float]:
    return _r(v, PX_DP)


def find_cross(fast: list, slow: list) -> tuple:
    """("fired" | "crossed_back" | "no_cross", cross index or None). The pair is
    compared at PX_DP; the LATEST up-cross inside the last CROSS_WINDOW_SESSIONS
    bars (`f[i] > s[i] and f[i-1] <= s[i-1]`) is the cross bar."""
    n = min(len(fast), len(slow))
    if n < 2:
        return "no_cross", None
    lo = max(SMA_SLOW, n - CROSS_WINDOW_SESSIONS)
    for i in range(n - 1, lo - 1, -1):
        if i < 1:
            break
        a, b, pa, pb = _rd(fast[i]), _rd(slow[i]), _rd(fast[i - 1]), _rd(slow[i - 1])
        if None in (a, b, pa, pb):
            continue
        if a > b and pa <= pb:
            la, lb = _rd(fast[n - 1]), _rd(slow[n - 1])
            above = la is not None and lb is not None and la > lb
            return ("fired" if above else "crossed_back"), i
    return "no_cross", None


def below_run(fast: list, slow: list, i: int) -> tuple:
    """(sessions in a row the fast average sat at or below the slow one right
    before bar i, capped). `capped` = the walk ran out of readable 200-day
    values (the start of the stored history), not into a bar above."""
    count = 0
    j = int(i) - 1
    while True:
        if j < SMA_SLOW - 1:
            return count, True
        a, b = _rd(fast[j]), _rd(slow[j])
        if a is None or b is None:
            return count, True
        if a <= b:
            count += 1
            j -= 1
            continue
        return count, False


def slope_pct(vals: list, i: int, k: int = SLOPE_SESSIONS) -> Optional[float]:
    """Mean daily % change of `vals` over the k sessions ending at bar i; None
    when any of vals[i-k..i] is missing or <= 0."""
    i, k = int(i), int(k)
    if k < 1 or i - k < 0 or i >= len(vals):
        return None
    seg = [_f(v) for v in vals[i - k:i + 1]]
    if any(v is None or v <= 0 for v in seg):
        return None
    return sum((seg[j] / seg[j - 1] - 1.0) * 100.0 for j in range(1, len(seg))) / k


def angle_deg(slope: Optional[float]) -> Optional[float]:
    s = _f(slope)
    return None if s is None else math.degrees(math.atan(s / ANGLE_UNIT_PCT))


def sma200_dir(slope200_served: Optional[float]) -> str:
    """The sign of the SERVED slope: > 0 rising, < 0 falling, == 0 flat, None unknown."""
    s = _f(slope200_served)
    if s is None:
        return "unknown"
    if s > 0:
        return "rising"
    if s < 0:
        return "falling"
    return "flat"


def _reclaim_prior() -> int:
    """Closed sessions BEFORE the latest close that the reclaim read looks at.
    READING L: the last CROSS_WINDOW_SESSIONS closed sessions with the latest
    close as one of them. READING E (HIS CALL 2, spec gc_reclaim) is
    `return int(CROSS_WINDOW_SESSIONS)` — the event window of find_cross."""
    return int(CROSS_WINDOW_SESSIONS) - 1


def reclaim_read(close_vals, slow) -> Optional[bool]:
    """Ajay 2026-12-21 "reclaiming 200 MA"; the rule is the relayed pick "Back
    above in last week". Read on the latest close and the `_reclaim_prior()`
    closed sessions before it:
    True  — the latest close is above the SMA_SLOW-day average AND a close on
            one of those earlier sessions was below it;
    False — the latest close is not above it, or none of those closes was below;
    None  — UNKNOWN: one of the sessions read lacks a close or the average.
    Compared at PX_DP like the cross; equal is neither above nor below. Unknown
    is never False. Under READING L this is one session narrower than the
    cross's own listing rule, which reads the prior state one bar further back."""
    prior = _reclaim_prior()
    n = min(len(close_vals), len(slow))
    if prior < 0 or n < prior + 1:
        return None
    pairs = [(_rd(close_vals[j]), _rd(slow[j])) for j in range(n - prior - 1, n)]
    if any(c is None or s is None for c, s in pairs):
        return None
    c_last, s_last = pairs[-1]
    if not c_last > s_last:
        return False
    return any(c < s for c, s in pairs[:-1])


def macd_read(close) -> dict:
    """MACD_FAST / MACD_SLOW / MACD_SIGNAL on every close (ewm, adjust=False),
    last values. `state` is read off the SERVED line (> 0 above, else not_above)."""
    unknown = {"line": None, "signal": None, "hist": None, "state": "unknown"}
    s = close if isinstance(close, pd.Series) else pd.Series(list(close), dtype=float)
    s = s.astype(float)
    if len(s) < MACD_SLOW:
        return unknown
    line = s.ewm(span=MACD_FAST, adjust=False).mean() - s.ewm(span=MACD_SLOW, adjust=False).mean()
    last = _f(line.iloc[-1])
    if last is None:
        return unknown
    served = _r(last, PX_DP)
    signal = hist = None
    if len(s) >= MACD_SLOW + MACD_SIGNAL - 1:
        sig = _f(line.ewm(span=MACD_SIGNAL, adjust=False).mean().iloc[-1])
        if sig is not None:
            signal = _r(sig, PX_DP)
            hist = _r(last - sig, PX_DP)
    return {"line": served, "signal": signal, "hist": hist,
            "state": "above" if served > 0 else "not_above"}


def read(sym: str, df, *, session: date) -> dict:
    """One name on the closed daily bars of `session`. {"symbol", "status", …row}."""
    from supply_demand import quick_bounce as QB
    sym = str(sym or "").upper()
    closed = KL.closed_frame(df, session) if df is not None else None
    if closed is None or len(closed) == 0:
        return {"symbol": sym, "status": "no_bars"}
    idx = KL._norm_index(closed)
    if idx[-1].date() < KL.prev_market_day(session):
        return {"symbol": sym, "status": "stale"}
    n = len(closed)
    if n < MIN_BARS:
        return {"symbol": sym, "status": "short_history"}
    tail = [_f(v) for v in closed["close"].tail(READ_SPAN).tolist()]
    if any(v is None or v <= 0 for v in tail):
        return {"symbol": sym, "status": "bad_bars"}
    cl = closed["close"].astype(float)
    fast, slow = sma_pair(cl)
    status, i = find_cross(fast, slow)
    if status != "fired":
        return {"symbol": sym, "status": status}
    suspect = FAL._suspect(closed)
    if suspect:
        return {"symbol": sym, "status": "data_suspect", "suspect": suspect}
    last = n - 1
    close = _f(cl.iloc[-1])
    sl50, sl200 = slope_pct(fast, i), slope_pct(slow, i)
    slope200 = _r(sl200, 4)
    below, capped = below_run(fast, slow, i)
    close_r, sma50, sma200 = _r(close, PX_DP), _r(fast[last], PX_DP), _r(slow[last], PX_DP)

    def _pct(a, b, dp):
        a, b = _f(a), _f(b)
        return None if a is None or b is None or b == 0 else _r((a / b - 1.0) * 100.0, dp)

    return {"symbol": sym, "status": "fired", "date": idx[-1].date().isoformat(), "close": close_r,
            "cross_date": idx[i].date().isoformat(), "sessions_ago": int(last - i),
            "below_sessions": int(below), "below_capped": bool(capped),
            "sma50": sma50, "sma200": sma200, "gap_pct": _pct(fast[last], slow[last], 3),
            "ext50_pct": _pct(close, fast[last], 2), "ext200_pct": _pct(close, slow[last], 2),
            "close_above_sma50": bool(close_r is not None and sma50 is not None and close_r > sma50),
            "slope50_pct": _r(sl50, 4), "angle_deg": _r(angle_deg(sl50), 2),
            "slope200_pct": slope200, "angle200_deg": _r(angle_deg(sl200), 2),
            "sma200_dir": sma200_dir(slope200), RECLAIM_KEY: reclaim_read(_vals(cl), slow), "macd": macd_read(cl),
            "adv50": _r(QB.avg_dollar_vol(closed), 0), "n_bars": int(n)}


# ---------------------------------------------------------------------------
# the board read (I/O in the background thread only) — the 📉 memo shape
# ---------------------------------------------------------------------------
def _syms(raw) -> list:
    out: list = []
    seen: set = set()
    for s in raw or []:
        s = str(s or "").strip().upper()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _resolve(ukey: str, universe_fn=None) -> list:
    if universe_fn is None:
        return _syms(DR._resolve_universe(ukey)[0])
    return _syms(universe_fn(ukey))


def build(universe, session: date, *, universe_fn=None, frames_fn=None) -> dict:
    """ONE cached-frames read (bulk_cached_frames — Mongo, never a fetch). Raises
    on an empty frames read for a non-empty list (never memoised). WRITES
    NOTHING. `sum(counts[s] for s in STATUSES) == counts["scanned"]`."""
    ukey = FAL._ukey(universe)
    syms = _resolve(ukey, universe_fn)
    frames = (frames_fn or prices.bulk_cached_frames)(syms) or {}
    if syms and not frames:
        raise RuntimeError(f"golden cross tab: the price-cache read returned no frames for "
                           f"{len(syms):,} names — not memoising an empty read")
    counts = {k: 0 for k in COUNT_KEYS}
    rows: dict = {}
    suspects: list = []
    for sym in syms:
        counts["scanned"] += 1
        try:
            r = read(sym, frames.get(sym), session=session)
        except Exception as exc:                                    # noqa: BLE001
            log.debug("golden cross tab: %s read failed: %s", sym, exc)
            r = {"symbol": sym, "status": "no_bars"}
        st = r.get("status") if r.get("status") in STATUSES else "no_bars"
        counts[st] += 1
        if st == "data_suspect" and isinstance(r.get("suspect"), dict):
            suspects.append({"symbol": sym, **r["suspect"]})
        if st == "fired":
            rows[sym] = r
    del frames
    suspects.sort(key=lambda d: d["symbol"])
    built = time.time()
    return {"syms": syms, "rows": rows, "counts": counts, "suspects": suspects,
            "session": session.isoformat(), "as_of": KL.prev_market_day(session).isoformat(),
            "built_ts": built,
            "built_at": datetime.fromtimestamp(built, tz=KL.ET).isoformat(timespec="seconds"),
            "ukey": ukey}


def _safe_reason(exc: BaseException) -> str:
    return FAL._safe_reason(exc)


def _spawn(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _store(key: tuple, entry: dict) -> bool:
    """Under `_lock`. A late older-session build is dropped; storing evicts
    older sessions."""
    newest = max((k[0] for k in _memo), default=key[0])
    if key[0] < newest:
        log.info("golden cross tab: dropped a late %s build (memo holds %s)", key[0], newest)
        return False
    for k in [k for k in _memo if k[0] < key[0]]:
        _memo.pop(k, None)
    _memo[key] = entry
    _failures.pop(key, None)
    return True


def _warm(key: tuple, universe: str, session: date) -> None:
    def _work():
        try:
            entry = build(universe, session)
            with _lock:
                _store(key, entry)
        except Exception as exc:                                    # noqa: BLE001
            log.warning("golden cross tab: build failed for %s: %s", key, type(exc).__name__)
            with _lock:
                _failures[key] = (time.time(), _safe_reason(exc))
        finally:
            with _lock:
                _warming.discard(key)

    with _lock:
        if key in _warming:
            return
        _warming.add(key)
    _spawn(_work, f"golden-cross-tab-{key[0]}-{key[1]}")


def cached_or_warm(universe, *, now: datetime, sync: bool = False) -> dict:
    """{"state": "ready"|"warming"|"error", "entry", "reason"}. Fresh exact entry
    -> ready. `sync=True` builds inline (never spawns). Otherwise ONE background
    build (unless one failed under FAIL_RETRY_SEC ago) and the newest held entry
    of the same universe is served (the 📉 memo, keyed (session, universe))."""
    session = session_for(now)
    ukey = FAL._ukey(universe)
    key = (session.isoformat(), ukey)
    with _lock:
        entry = _memo.get(key)
    fresh = entry is not None and (time.time() - float(entry.get("built_ts") or 0)) < MEMO_TTL_SEC
    if fresh:
        return {"state": "ready", "entry": entry, "reason": None}
    if sync:
        try:
            built = build(ukey, session)
        except Exception as exc:
            with _lock:
                _failures[key] = (time.time(), _safe_reason(exc))
            raise
        with _lock:
            _store(key, built)
        return {"state": "ready", "entry": built, "reason": None}
    with _lock:
        failed = _failures.get(key)
    backing_off = failed is not None and (time.time() - float(failed[0])) < FAIL_RETRY_SEC
    if not backing_off:
        _warm(key, ukey, session)
    with _lock:
        held_key = key if key in _memo else max(
            (k for k in _memo if k[1] == key[1]),
            key=lambda k: float(_memo[k].get("built_ts") or 0), default=None)
        held = _memo.get(held_key) if held_key is not None else None
    if held is not None:
        return {"state": "ready", "entry": held, "reason": None}
    if failed is not None:
        return {"state": "error", "entry": None, "reason": failed[1] or "unknown"}
    return {"state": "warming", "entry": None, "reason": None}


# ---------------------------------------------------------------------------
# order (PURE)
# ---------------------------------------------------------------------------
def order_key(row: dict) -> tuple:
    """Newest cross first (smaller sessions_ago), then steepest, unknown angle
    last in its day, symbol tie-break. `cross_date` is never parsed."""
    a = _f(row.get("angle_deg"))
    return (int(row.get("sessions_ago") or 0), a is None, -(a or 0.0), str(row.get("symbol") or ""))


def rank(entry: dict) -> list:
    """The held fired rows in `order_key` order, deep-copied (the memo is never
    handed out)."""
    rows = (entry or {}).get("rows") or {}
    vals = list(rows.values()) if isinstance(rows, dict) else list(rows)
    return [copy.deepcopy(r) for r in sorted(vals, key=order_key)]


def order_label() -> str:
    return "Newest cross, then steepest"


def served_sorts() -> list:
    return [{"key": DEFAULT_SORT, "label": order_label()}]


# ---------------------------------------------------------------------------
# tile words (PURE, built at call time)
# ---------------------------------------------------------------------------
def ago_text(n: int) -> str:
    n = int(n or 0)
    if n == 0:
        return "at the latest close"
    return "1 session ago" if n == 1 else f"{n} sessions ago"


def below_text(n: int, capped: bool) -> str:
    n = int(n or 0)
    if capped:
        return f"{n}+ sessions at or below"
    return "1 session at or below" if n == 1 else f"{n} sessions at or below"


def _macd_num(x: float) -> str:
    return f"{x:+.2f}" if abs(x) >= 0.01 else f"{x:+.4f}"


def _macd_badge(r) -> dict:
    m = r.get("macd") if isinstance(r.get("macd"), dict) else {}
    line, state = _f(m.get("line")), m.get("state")
    if line is None or state not in ("above", "not_above"):
        return {"text": "MACD — not enough history", "tone": "muted"}
    if state == "above":
        return {"text": f"MACD {_macd_num(line)} · above zero", "tone": "good"}
    return {"text": f"MACD {_macd_num(line)} · at or below zero", "tone": "muted"}


def _dir_badge(r) -> dict:
    d = r.get("sma200_dir")
    if d == "rising":
        return {"text": f"{SMA_SLOW}-day rising", "tone": "good"}
    if d == "falling":
        return {"text": f"{SMA_SLOW}-day falling", "tone": "warn"}
    if d == "flat":
        return {"text": f"{SMA_SLOW}-day flat", "tone": "muted"}
    return {"text": f"{SMA_SLOW}-day — not enough history", "tone": "muted"}


def tile_badges(r) -> list:
    return [{"text": f"{MARK} crossed {ago_text(r.get('sessions_ago'))}", "tone": "muted"},
            _macd_badge(r), _dir_badge(r)]


def tile_stats(r) -> list:
    out = [{"k": "Cross", "v": (f"{r.get('cross_date') or '—'} · {ago_text(r.get('sessions_ago'))} · "
                                f"after {below_text(r.get('below_sessions'), bool(r.get('below_capped')))}")}]
    a, s = _f(r.get("angle_deg")), _f(r.get("slope50_pct"))
    out.append({"k": "Angle", "v": f"{a:.1f}° · {s:+.2f}%/session" if a is not None and s is not None
                else "not read"})
    a2, s2 = _f(r.get("angle200_deg")), _f(r.get("slope200_pct"))
    if a2 is not None and s2 is not None:
        out.append({"k": f"{SMA_SLOW} SMA slope",
                    "v": f"{r.get('sma200_dir')} · {a2:.1f}° · {s2:+.3f}%/session"})
    g = _f(r.get("gap_pct"))
    out.append({"k": "Gap", "v": f"{g:+.2f}% · {SMA_FAST} over {SMA_SLOW}" if g is not None else "not read"})
    e = _f(r.get("ext200_pct"))
    out.append({"k": f"Close vs {SMA_SLOW} SMA", "v": f"{e:+.1f}%" if e is not None else "not read"})
    return out


def tile_markers(r) -> list:
    return [{"date": r.get("cross_date"), "label": f"{SMA_FAST} × {SMA_SLOW}", "kind": MARKER_KIND}]


def why_text(r) -> str:
    return (f"{SMA_FAST}-day SMA closed above the {SMA_SLOW}-day SMA on {r.get('cross_date')} "
            f"({ago_text(r.get('sessions_ago'))}).")


def tile_block(r) -> dict:
    """The served `tile.golden_cross`."""
    m = r.get("macd") if isinstance(r.get("macd"), dict) else {}
    return {"cross_date": r.get("cross_date"), "sessions_ago": r.get("sessions_ago"), "asof": r.get("date"),
            "below_sessions": r.get("below_sessions"), "below_capped": r.get("below_capped"),
            "sma50": r.get("sma50"), "sma200": r.get("sma200"), "gap_pct": r.get("gap_pct"),
            "ext50_pct": r.get("ext50_pct"), "ext200_pct": r.get("ext200_pct"),
            "close_above_sma50": r.get("close_above_sma50"),
            "slope50_pct": r.get("slope50_pct"), "angle_deg": r.get("angle_deg"),
            "slope200_pct": r.get("slope200_pct"), "angle200_deg": r.get("angle200_deg"),
            "sma200_dir": r.get("sma200_dir"),
            RECLAIM_KEY: r.get(RECLAIM_KEY) if isinstance(r.get(RECLAIM_KEY), bool) else None,
            "macd": {"line": m.get("line"), "signal": m.get("signal"), "hist": m.get("hist"),
                     "state": m.get("state") if m.get("state") in MACD_STATES else "unknown"},
            "n_bars": r.get("n_bars")}


# ---------------------------------------------------------------------------
# counts over the LISTED rows (PURE)
# ---------------------------------------------------------------------------
def cohort_counts(rows: list) -> dict:
    out = {k: 0 for k in COHORT_KEYS}
    for r in rows or []:
        m = r.get("macd") if isinstance(r.get("macd"), dict) else {}
        st = m.get("state")
        if st == "above":
            out["macd_above"] += 1
        elif st == "not_above":
            out["macd_not_above"] += 1
        else:
            out["macd_unknown"] += 1
        if st in ("above", "not_above") and (st == "above") == bool(r.get("close_above_sma50")):
            out["macd_same_as_close50"] += 1
        d = r.get("sma200_dir")
        out["sma200_" + (d if d in ("rising", "falling", "flat") else "unknown")] += 1
        adv = _f(r.get("adv50"))
        if adv is None or adv < MEASURED_ADV_MIN_USD or adv >= MEASURED_ADV_MAX_USD:
            out["outside_measured"] += 1
    return out


# ---------------------------------------------------------------------------
# served sentences (PURE, every one built at call time)
# ---------------------------------------------------------------------------
def header_text(counts: dict, *, as_of: str, min_tier_label: str) -> str:
    listed = _c(counts, "listed")
    out = f"{_n(listed)} fresh {_pair()} {_crosses(listed)} · closes through {as_of}"
    if _c(counts, "stale") > 0:
        out += f" · {_n(_c(counts, 'stale'))} of {_n(_c(counts, 'scanned'))} names lack that bar"
    if _c(counts, "sma200_falling") > 0:
        out += f" · {_n(_c(counts, 'sma200_falling'))} crossed a falling {SMA_SLOW}-day"
    if _c(counts, "dropped_thin") > 0:
        out += f" · {_n(_c(counts, 'dropped_thin'))} under the {min_tier_label} liquidity floor not drawn"
    if _c(counts, "no_turnover") > 0:
        out += f" · {_n(_c(counts, 'no_turnover'))} with no turnover to check not drawn"
    if _c(counts, "cut") > 0:
        out += f" · showing the first {_n(_c(counts, 'shown'))}"
    if _c(counts, "not_drawn") > 0:
        out += f" · {_n(_c(counts, 'not_drawn'))} without cached bars not drawn"
    return out


def empty_note(counts: dict, *, as_of: str, min_tier_label: str) -> str:
    fired, listed = _c(counts, "fired"), _c(counts, "listed")
    window = f"in the last {CROSS_WINDOW_SESSIONS} closed sessions"
    if fired == 0:
        out = f"No {_pair()} cross {window}."
    elif listed == 0 and _c(counts, "dropped_thin") == 0 and _c(counts, "no_turnover") > 0:
        out = (f"{_n(fired)} fresh {_pair()} {_crosses(fired)} {window}, none with turnover "
               f"to check against the {min_tier_label} liquidity floor — not drawn.")
    elif listed == 0 and _c(counts, "no_turnover") > 0:
        out = (f"{_n(fired)} fresh {_pair()} {_crosses(fired)} {window}: "
               f"{_n(_c(counts, 'dropped_thin'))} under the {min_tier_label} liquidity floor, "
               f"{_n(_c(counts, 'no_turnover'))} with no turnover to check — not drawn.")
    elif listed == 0:
        out = (f"{_n(fired)} fresh {_pair()} {_crosses(fired)} {window}, all under the "
               f"{min_tier_label} liquidity floor — not drawn.")
    else:
        out = f"{_n(listed)} fresh {_pair()} {_crosses(listed)} listed, none could be drawn (no cached bars)."
    if _c(counts, "stale") > 0:
        out += f" {_n(_c(counts, 'stale'))} of {_n(_c(counts, 'scanned'))} names have no bar for {as_of}."
    return out


def warming_note() -> str:
    return "Reading the daily closes for the whole list — the crosses appear here in a few seconds."


def error_note(reason) -> str:
    mins = max(1, int(FAIL_RETRY_SEC // 60))
    return (f"The {TAB_LABEL} list could not be built ({reason or 'unknown'}). It is retried every "
            f"{mins} minutes — this is not a warming state.")


def cross_line() -> str:
    return (f"Listed: the {SMA_FAST}-day simple average closed above the {SMA_SLOW}-day simple average "
            f"on one of the last {CROSS_WINDOW_SESSIONS} closed daily sessions, after being at or below it "
            "the session before, and is still above it at the latest close. Closed daily bars only — "
            "today's unfinished bar never makes a cross. “After N sessions at or below” counts the "
            f"sessions in a row the {SMA_FAST}-day spent at or below the {SMA_SLOW}-day right before this "
            "cross; a small number means the two lines were tangled, not a first cross, and “+” means "
            "the count ran to the start of the stored history.")


def angle_line() -> str:
    return (f"Angle: the {SMA_FAST}-day average's mean daily % change over the {SLOPE_SESSIONS} sessions "
            "ending at the cross, shown as degrees = atan(% per session). "
            f"{ANGLE_UNIT_PCT:g}% per session = {_deg_at_unit()}°. The slope you see on a chart depends on "
            "its scale; this number does not. A steep angle means the price already ran: each session "
            f"the {SMA_FAST}-day average moves by the close's change over {SMA_FAST} sessions, divided by "
            f"{SMA_FAST}. “Close vs {SMA_SLOW} SMA” on the tile shows how far above the line the price "
            "already is.")


def _macd_label() -> str:
    return "MACD above zero"


def macd_line(counts: dict) -> str:
    out = (f"MACD: the {MACD_FAST}-day EMA minus the {MACD_SLOW}-day EMA of daily closes "
           f"(signal {MACD_SIGNAL}), at the latest close. “{_macd_label()}” hides names whose MACD line "
           "is at or below zero. A name without enough history for MACD is shown and counted, never hidden.")
    known = _c(counts, "macd_above") + _c(counts, "macd_not_above")
    if known > 0:
        out += (f" Of the {_n(known)} listed names with a MACD read, {_n(_c(counts, 'macd_same_as_close50'))} "
                f"give the same answer as “close above the {SMA_FAST}-day average”.")
    return out


def _reclaim_label() -> str:
    return f"Reclaiming {SMA_SLOW} MA"


def reclaim_line() -> str:
    return (f"“{_reclaim_label()}”: ticked, it keeps a name whose latest close is above its {SMA_SLOW}-day simple "
            f"average after a close below that average on one of the {_reclaim_prior()} closed daily sessions "
            f"before it — the last {CROSS_WINDOW_SESSIONS} closed sessions, the latest one included. It hides a "
            "name whose latest close is at or below the average, or that did not close below it on those sessions. "
            "A name without enough history for the read is shown and counted, never hidden. Off until you tick it. "
            "Not measured — a view of the chart, not a signal.")


def uptrend_line(counts: dict) -> str:
    out = (f"{SMA_SLOW}-day direction: the {SMA_SLOW}-day average's mean daily % change over the "
           f"{SLOPE_SESSIONS} sessions ending at the cross — rising, falling or flat by its sign. "
           f"Of the {_n(_c(counts, 'listed'))} listed names, {_n(_c(counts, 'sma200_falling'))} crossed a "
           f"{SMA_SLOW}-day average that was still falling")
    if _c(counts, "sma200_unknown") > 0:
        out += f"; {_n(_c(counts, 'sma200_unknown'))} have too little history to say"
    return out + ". A badge, not a filter."


def not_listed_line(counts: dict, *, as_of: str) -> str:
    return (f"Not read: {_n(_c(counts, 'short_history'))} under {MIN_BARS} daily bars · "
            f"{_n(_c(counts, 'stale'))} without a bar for {as_of} · "
            f"{_n(_c(counts, 'data_suspect'))} held out for a bad price · "
            f"{_n(_c(counts, 'bad_bars'))} with a bad close.")


def honesty_line(counts: dict) -> str:
    hz = [str(h) for h in MEASURED_HORIZONS]
    hz_text = hz[0] if len(hz) == 1 else ", ".join(hz[:-1]) + " or " + hz[-1]
    return (f"A golden cross is a fact about two averages. Measured here {MEASURED_ON} on names trading "
            f"{_usd_m(MEASURED_ADV_MIN_USD)} to under {_usd_m(MEASURED_ADV_MAX_USD)} a day: a fresh "
            f"{_pair()} cross did no better than matched names after {hz_text} sessions. Names outside "
            f"that range were not measured — {_n(_c(counts, 'outside_measured'))} of the "
            f"{_n(_c(counts, 'listed'))} listed here. The angle, the {SMA_SLOW}-day direction and the MACD "
            "filter are not measured. Display only — nothing here alerts, sizes or enters.")


def info_lines(counts: dict, *, as_of: str) -> list:
    return [cross_line(), angle_line(), macd_line(counts), reclaim_line(), uptrend_line(counts),
            not_listed_line(counts, as_of=as_of), honesty_line(counts)]


# ---------------------------------------------------------------------------
# served blocks (PURE)
# ---------------------------------------------------------------------------
def ready_block(counts, *, entry, min_tier_label) -> dict:
    entry = entry or {}
    as_of = str(entry.get("as_of") or "")
    counts = dict(counts or {})
    return {"state": "ready", "tab": TAB_KEY, "label": TAB_LABEL,
            "header": header_text(counts, as_of=as_of, min_tier_label=min_tier_label),
            "info": info_lines(counts, as_of=as_of), "order_label": order_label(),
            "counts": counts,
            "macd": {"label": _macd_label(), "default_on": bool(MACD_DEFAULT_ON),
                     "fast": MACD_FAST, "slow": MACD_SLOW, "signal": MACD_SIGNAL,
                     "hidden_text": "MACD at or below zero",
                     "unknown_text": "not enough history for MACD (shown)"},
            "reclaim": {"label": _reclaim_label(), "default_on": bool(RECLAIM_DEFAULT_ON),
                        "prior_sessions": _reclaim_prior(),
                        "hidden_text": f"not reclaiming the {SMA_SLOW} MA",
                        "unknown_text": f"not enough history for the {SMA_SLOW} MA reclaim (shown)"},
            "angle": {"label": "min angle", "min_deg": ANGLE_MIN_DEG, "max_deg": ANGLE_MAX_DEG,
                      "default_deg": ANGLE_DEFAULT_DEG, "unit_pct": ANGLE_UNIT_PCT,
                      "slope_sessions": SLOPE_SESSIONS, "hidden_fmt": "angle under {deg}°",
                      "unknown_text": "no angle read (shown)", "all_text": "all"},
            "hidden_fmt": "{hidden} of {total} drawn hidden", "show_all_text": "show all",
            "sma_fast": SMA_FAST, "sma_slow": SMA_SLOW, "window_sessions": CROSS_WINDOW_SESSIONS,
            "measured": {"on": MEASURED_ON, "adv_min_usd": float(MEASURED_ADV_MIN_USD),
                         "adv_max_usd": float(MEASURED_ADV_MAX_USD), "horizons": list(MEASURED_HORIZONS)},
            "session": entry.get("session"), "as_of": as_of, "built_at": entry.get("built_at"),
            "universe": entry.get("ukey"), "min_tier_label": min_tier_label,
            "suspects": [dict(s) for s in (entry.get("suspects") or [])]}


def warming_block(*, now) -> dict:
    return {"state": "warming", "tab": TAB_KEY, "label": TAB_LABEL, "header": warming_note()}


def error_block(reason, *, now) -> dict:
    return {"state": "error", "tab": TAB_KEY, "label": TAB_LABEL, "header": error_note(reason)}
