"""⇄ TV-style chart bars (2026-12-06, spec tvchart rev 2 §3.2 / WP be-bars).

Ajay 2026-12-06 ~23:00 ET (as relayed): "Since we have full night trading enabled.. Can you actually use Traderview
charts please. Give me a toggle for traderview.. I will add the indicators manually. but I want you to hook up our
massive data in to trader view."

ONE owner-gated GET that reads Massive's native aggregates at request time (`adjusted=true`) through the house minute
fetcher (`daytrading.data._fetch_massive_minute`, three keyword-only arguments) with this module's OWN breaker. It never
reads the per-day minute cache, never calls the day loader, never touches Mongo.

  * Live read (no `before`): sized from the FIRST VIEW through the house calendar (`catalysts.medical.reaction`) and
    cut to that view — a 60 s poll carries the view only. History comes by pages (`before` = the oldest held bar START).
  * Bars stay stamped at their START, as the provider serves them; `x` = the ET wall clock of the START written as-if-UTC.
  * Sessions: 🌙 overnight (20:00→04:00 ET), pre-market, after-hours — judged on a bucket's LAST minute.
  * Splits: ONE `basis` per symbol per clock, the same on every frame, read from the whole 2-year split answer; the
    newest in-horizon split is checked against an unadjusted read (the nearer of two readings — no threshold).

Display only — nothing here rings, seats, gates, sorts, stores or changes a rule. UNMEASURED.
"""
from __future__ import annotations

import calendar
import logging
import math
import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as C

log = logging.getLogger("chart_maps.tvc_bars")
ET = ZoneInfo("America/New_York")
UTC = timezone.utc

# ── constants (spec §3.2) ────────────────────────────────────────────────────────────────────────────────────────────
ON = True                                           # False → state "off", nothing read
API_PATH = "/chart-maps/tvc/bars/{symbol}"          # == FE lib/tvcBars.TVC_BARS_PATH + "/{symbol}"
READERS_OWNER, READERS_SIGNED_IN = "owner", "signed_in"
READERS = READERS_OWNER                             # HIS CALL #2 — any other value fails CLOSED (owner)
FRAMES = (("1m", 1, "minute", 60), ("5m", 5, "minute", 300), ("15m", 15, "minute", 900),
          ("1h", 60, "minute", 3600), ("1D", 1, "day", 86400))      # key, multiplier, timespan, bar seconds
DEFAULT_TF = GC.RUN_BASE_FRAME                      # "5m"
SPAN_DAYS_OWN = {"1m": 3, "5m": 7}                  # TRANSPORT — MINE (HIS CALL #8): calendar days per HISTORY page
PAGE_TRIES = 3                                      # TRANSPORT — MINE: empty history spans walked back before has_more = False
VIEW = {"1m": ("bars", 240), "5m": ("dates", 1), "15m": ("dates", 2), "1h": ("dates", 10),
        "1D": ("bars", 126)}                        # DRAWING — MINE (HIS CALL #8): the first view == ALL a live read serves
LIVE_MIN_DATES = 1                                  # TRANSPORT — MINE: counted trade dates a ("bars", n) INTRADAY frame reads live
LIVE_TTL_SEC = C.RUNCHART_MEMO_SEC - C.RUNCHART_MEMO_SLACK_SEC      # 55 — a 60 s poll always gets a new read
HIST_TTL_SEC = 600                                  # TRANSPORT — MINE
SPLITS_TTL_SEC = 3600                               # TRANSPORT — MINE
SPLIT_CHECK_DAYS = 10                               # TRANSPORT — MINE: calendar days before a split read for the adjusted check
CACHE_MAX = 128                                     # TRANSPORT — MINE (encoded bodies held)
PX_DP, VOL_DP = 4, 2                                # 4 = support._frame_bars' rounding
SESSION_WORDS = {"on": "🌙 overnight", "pre": C.RUNCHART_WORDS["pre"], "ah": C.RUNCHART_WORDS["ah"]}
STATES = ("ok", "empty", "error", "busy", "bad_symbol", "owner_only", "off")
NOTE_KINDS = ("split", "split_unadjusted", "split_unchecked", "dropped", "daily_today")
EMPTY_TEXT = "No {frame} bars for {sym} in the last {n} days."
ERROR_TEXT = "The bars for {sym} could not be read — the price feed did not answer."
FAULT_TEXT = "The chart for {sym} could not be built."
OWNER_ONLY_TEXT = "The TV-style chart is the owner's only."
SPLIT_ADJUSTED_TEXT = ("🔀 {to:g}-for-{frm:g} split on {day} — earlier bars are on the new share count (adjusted by the "
                       "provider, checked ×{ratio:g})")
SPLIT_UNADJUSTED_TEXT = ("🔀 {to:g}-for-{frm:g} split on {day} — the provider has not adjusted earlier bars yet: a jump "
                         "at that date is the share count, not a move")
SPLIT_LISTED_TEXT = "🔀 {to:g}-for-{frm:g} split on {day}"
DROPPED_TEXT = "{n} bars with a bad price were left out"
DAILY_TODAY_TEXT = "1D: the provider has not printed {day}'s bar yet — the last bar is {last}"
SOURCE_TEXT = "Massive aggregates · split-adjusted when read · times ET · display only, UNMEASURED"

_FRAME = {k: (m, ts, sec) for k, m, ts, sec in FRAMES}
_COLS = ("t", "x", "o", "h", "l", "c", "v", "s")

# ── state — `_LOCK` guards these dicts and NOTHING else (never held across a read) ───────────────────────────────────
_LOCK = threading.Lock()
_CACHE: dict = {}           # {(SYM, tf, before | None): (expires, bytes)}
_GATES: dict = {}           # {(SYM, tf, before | None): threading.Lock()}
_SPLITS: dict = {}          # {SYM: (clock(), list)} — answered split checks only
_SPLIT_DOWN: dict = {}      # {SYM: clock() until which no split read is tried}
_CHECKS: dict = {}          # {(SYM, split key): (clock(), True | False | None, ratio | None)}
_BREAKER: Optional[dict] = None


def reset() -> None:
    """Clear every module dict and the module's breaker (tests)."""
    global _BREAKER
    with _LOCK:
        _CACHE.clear()
        _GATES.clear()
        _SPLITS.clear()
        _SPLIT_DOWN.clear()
        _CHECKS.clear()
        _BREAKER = None


def _dt():
    from daytrading import data as dt_data
    return dt_data


def _breaker() -> dict:
    """The module's OWN breaker (`daytrading.data.new_breaker()`, the rest.breaker() shape) — never the shared `_CB`."""
    global _BREAKER
    b = _BREAKER
    if b is not None:
        return b
    with _LOCK:
        if _BREAKER is None:
            _BREAKER = _dt().new_breaker()
        return _BREAKER


def _et(now) -> datetime:
    if isinstance(now, datetime):
        return now.replace(tzinfo=ET) if now.tzinfo is None else now.astimezone(ET)
    return datetime.now(ET)


def _wall(x: int) -> datetime:
    """The as-if-UTC `x` back to a naive ET wall-clock datetime (UTC getters only)."""
    return datetime.fromtimestamp(int(x), tz=UTC).replace(tzinfo=None)


def _xsec(d: date, t) -> int:
    return int(calendar.timegm(datetime.combine(d, t).timetuple()))


def _rth_close(d: date, memo: Optional[dict] = None):
    """That date's regular close (alerts._closes(d)[0], half days 13:00); any fault → ET_RTH_CLOSE."""
    if memo is not None and d in memo:
        return memo[d]
    try:
        from chart_maps.gajjala import alerts as AL
        c = AL._closes(d)[0]
    except Exception as exc:                                    # noqa: BLE001
        log.debug("tvc_bars: close lookup failed: %s", type(exc).__name__)
        c = _dt().ET_RTH_CLOSE
    if memo is not None:
        memo[d] = c
    return c


# ── 1. small parsers ─────────────────────────────────────────────────────────────────────────────────────────────────
def tf_of(raw) -> str:
    """A key of FRAMES, else DEFAULT_TF (a non-str, a Query object, "3m", "")."""
    return raw if isinstance(raw, str) and raw in _FRAME else DEFAULT_TF


def span_days(tf: str) -> int:
    """Calendar days per HISTORY page: SPAN_DAYS_OWN (1m, 5m) | the house 15m / 1h frame spans | 2 years for 1D."""
    tf = tf_of(tf)
    if tf in SPAN_DAYS_OWN:
        return int(SPAN_DAYS_OWN[tf])
    if tf == "1D":
        from sepa.prices import PERIOD_DAYS
        return int(PERIOD_DAYS["2y"])
    from supply_demand.timeframes import H1, M15, tf_spec
    return int(tf_spec(M15 if tf == "15m" else H1)["days"])


def trade_date(start_et: datetime) -> date:
    """A bar that STARTS at/after the overnight open (20:00 ET) belongs to the NEXT calendar day."""
    from overnight.session import SESSION_OPEN_ET
    return start_et.date() + timedelta(days=1) if start_et.time() >= SESSION_OPEN_ET else start_et.date()


def session_code(start_et: datetime, bar_sec: int, *, memo: Optional[dict] = None) -> Optional[str]:
    """"on" | "pre" | "ah" | None (regular) — judged on the bucket's LAST minute (start + bar_sec − 60 s, ET)."""
    from overnight.session import SESSION_OPEN_ET
    D = _dt()
    s = start_et if start_et.tzinfo is not None else start_et.replace(tzinfo=ET)
    last = (s.astimezone(UTC) + timedelta(seconds=int(bar_sec) - 60)).astimezone(ET)
    t = last.time()
    if t >= SESSION_OPEN_ET or t < D.ET_PREMARKET_OPEN:
        return "on"
    if t < D.ET_RTH_OPEN:
        return "pre"
    if t >= _rth_close(last.date(), memo):
        return "ah"
    return None


def before_of(raw) -> Optional[int]:
    """Epoch seconds when `raw` is digits only (or an int) and > 0, else None (junk, a Query object, a bool)."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    if isinstance(raw, str) and raw.isascii() and raw.isdigit():
        v = int(raw)
        return v if v > 0 else None
    return None


# ── 2. windows ───────────────────────────────────────────────────────────────────────────────────────────────────────
def live_from(tf: str, today: date) -> date:
    """[C8] The live read's first date. M = today when it trades, else the market day before. Intraday: k + 1 market
    days back plus the evening before the oldest (k = the view's dates, or LIVE_MIN_DATES for 1m). 1D: n market days
    back. A calendar fault → today − span_days(tf) (bigger, never empty)."""
    tf = tf_of(tf)
    try:
        from catalysts.medical.reaction import add_market_days, is_market_day, prev_market_day
        m = today if is_market_day(today) else prev_market_day(today)
        kind, n = VIEW[tf]
        if tf == "1D":
            return add_market_days(m, -int(n))
        k = int(n) if kind == "dates" else int(LIVE_MIN_DATES)
        return add_market_days(m, -k) - timedelta(days=1)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: calendar fault: %s", type(exc).__name__)
        return today - timedelta(days=span_days(tf))


def window(tf: str, now: datetime, before: Optional[int], k: int = 1) -> tuple:
    """(from_date, to_date, hi_sec | None). Live: live_from → today + 1 day. History: to = ET date of `before` + 1,
    from = to − 1 − k·span_days(tf), rows kept t <= before."""
    tf = tf_of(tf)
    today = _et(now).date()
    if before is None:
        return live_from(tf, today), today + timedelta(days=1), None
    to = datetime.fromtimestamp(int(before), tz=UTC).astimezone(ET).date() + timedelta(days=1)
    return to - timedelta(days=1 + int(k) * span_days(tf)), to, int(before)


# ── 3. the read ──────────────────────────────────────────────────────────────────────────────────────────────────────
def read(msym: str, tf: str, frm: date, to: date, *, fetch_fn=None, cb=None, adjusted: bool = True) -> tuple:
    """(DataFrame | None, "loaded" | "no_bars" | "failed") — one fetch through the house fetcher. Never raises."""
    D = _dt()
    m, ts, _sec = _FRAME[tf_of(tf)]
    fn = fetch_fn if fetch_fn is not None else D._fetch_massive_minute
    try:
        D.clear_fetch_failed()
        df = fn(msym, frm, to, cb=cb if cb is not None else _breaker(), multiplier=m, timespan=ts, adjusted=adjusted)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: read failed: %s", type(exc).__name__)
        return None, "failed"
    if df is None or len(df) == 0:
        return None, ("failed" if D.last_fetch_failed() else "no_bars")
    return df, "loaded"


# ── 4. columns ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _empty_cols() -> dict:
    return {k: [] for k in _COLS}


def columns(raw, tf: str, *, hi_sec: Optional[int] = None) -> dict:
    """{"bars": {t, x, o, h, l, c, v, s lists}, "dropped": int} — runchart.clean, then t = the bar START (epoch s),
    x = the ET wall clock of the START as-if-UTC (1D: midnight of the stamp's UTC date); a bar whose x does not rise is
    dropped and counted; prices PX_DP, volume VOL_DP; s = session_code (1D: None).

    1D date (fix 2026-12-13): Massive moved a day bar's `t` at the 12-07 bar from 05:00 UTC (00:00 ET) to 02:00 UTC
    (21:00 ET the evening BEFORE, the overnight open of the trade date). The ET date of the new stamp is the day before,
    so every 1D bar from 12-07 was drawn one day early (Monday at Sunday). The UTC date is the trade date under both
    stamps; intraday frames keep the ET wall clock unchanged."""
    import pandas as pd
    from chart_maps.gajjala_watch import runchart as RC
    tf = tf_of(tf)
    bar_sec = _FRAME[tf][2]
    if raw is None or len(raw) == 0:
        return {"bars": _empty_cols(), "dropped": 0}
    df, dropped = RC.clean({"w": raw})
    out = _empty_cols()
    if df is None or len(df) == 0:
        return {"bars": out, "dropped": int(dropped)}
    idx = df.index
    if getattr(idx, "tz", None) is None:
        idx = idx.tz_localize("UTC")
    else:
        idx = idx.tz_convert("UTC")
    ts = [int(v) for v in ((idx - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1))]
    starts = idx.tz_convert("America/New_York")
    if tf == "1D":
        xs = [_xsec(d, datetime.min.time()) for d in idx.date]     # 2026-12-13: the UTC date of the stamp (docstring)
    else:
        xs = RC.chart_x(starts)
    o, h, l, c = (df[k].tolist() for k in ("open", "high", "low", "close"))
    v = df["volume"].tolist()
    memo: dict = {}
    prev_x = None
    for i in range(len(ts)):
        if hi_sec is not None and ts[i] > int(hi_sec):
            continue
        if prev_x is not None and xs[i] <= prev_x:
            dropped += 1
            continue
        prev_x = xs[i]
        out["t"].append(ts[i])
        out["x"].append(int(xs[i]))
        out["o"].append(round(float(o[i]), PX_DP))
        out["h"].append(round(float(h[i]), PX_DP))
        out["l"].append(round(float(l[i]), PX_DP))
        out["c"].append(round(float(c[i]), PX_DP))
        vv = float(v[i]) if pd.notna(v[i]) else 0.0
        out["v"].append(round(vv, VOL_DP) if math.isfinite(vv) else 0.0)
        out["s"].append(None if tf == "1D" else session_code(starts[i].to_pydatetime(), bar_sec, memo=memo))
    return {"bars": out, "dropped": int(dropped)}


def _td_of_x(x: int, tf: str) -> date:
    w = _wall(x)
    return w.date() if tf_of(tf) == "1D" else trade_date(w)


# ── 5. the first view ────────────────────────────────────────────────────────────────────────────────────────────────
def view_cut(cols: dict, tf: str) -> int:
    """[C2] Index of the first bar of the first view. ("bars", n) → max(0, len − n). ("dates", k) → walking back from
    the newest bar, a trade date COUNTS once it holds a bar that is not 🌙; the cut is the first bar of the k-th newest
    counted date; fewer than k counted dates → 0."""
    tf = tf_of(tf)
    xs = list((cols or {}).get("x") or [])
    ss = list((cols or {}).get("s") or [])
    n = len(xs)
    if n == 0:
        return 0
    kind, k = VIEW[tf]
    if kind == "bars":
        return max(0, n - int(k))
    tds = [_td_of_x(x, tf) for x in xs]
    counted: list = []
    target = None
    for i in range(n - 1, -1, -1):
        s = ss[i] if i < len(ss) else None
        if s != "on" and tds[i] not in counted:
            counted.append(tds[i])
            if len(counted) == int(k):
                target = tds[i]
                break
    if target is None:
        return 0
    return next(i for i in range(n) if tds[i] >= target)


def cut_to_view(cols: dict, tf: str) -> dict:
    """[C8] A live read keeps only the bars from view_cut on."""
    i = view_cut(cols, tf)
    return {k: list((cols or {}).get(k) or [])[i:] for k in _COLS}


def forming(cols: dict, tf: str, now: datetime) -> bool:
    """Intraday: now < last t + bar_sec + GC.BAR_SETTLE_SEC. 1D: the last bar's date is today's ET date."""
    tf = tf_of(tf)
    ts = (cols or {}).get("t") or []
    xs = (cols or {}).get("x") or []
    if not ts or not xs:
        return False
    n = _et(now)
    if tf == "1D":
        return _wall(xs[-1]).date() == n.date()
    return n.timestamp() < int(ts[-1]) + _FRAME[tf][2] + int(GC.BAR_SETTLE_SEC)


def tick_until(cols: dict, tf: str) -> Optional[int]:
    """[C3] The first session edge strictly after the last bar's START, on the x scale: the next of ET_PREMARKET_OPEN,
    ET_RTH_OPEN, that date's regular close and SESSION_OPEN_ET on the bar's ET date; none left → the next calendar
    day's ET_PREMARKET_OPEN. None on 1D or with no bars."""
    from overnight.session import SESSION_OPEN_ET
    tf = tf_of(tf)
    xs = (cols or {}).get("x") or []
    if tf == "1D" or not xs:
        return None
    D = _dt()
    start = _wall(xs[-1])
    d = start.date()
    edges = sorted({D.ET_PREMARKET_OPEN, D.ET_RTH_OPEN, _rth_close(d), SESSION_OPEN_ET})
    for e in edges:
        if datetime.combine(d, e) > start:
            return _xsec(d, e)
    return _xsec(d + timedelta(days=1), D.ET_PREMARKET_OPEN)


# ── 6. splits ────────────────────────────────────────────────────────────────────────────────────────────────────────
def horizon(today: date) -> date:
    """[C4] reaction.next_market_day(today); a calendar fault → today + 1 day."""
    try:
        from catalysts.medical.reaction import next_market_day
        return next_market_day(today)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: horizon fault: %s", type(exc).__name__)
        return today + timedelta(days=1)


def _f(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def _norm_splits(got) -> list:
    rows = []
    for s in got or []:
        if not isinstance(s, dict):
            continue
        e = s.get("execution_date")
        if not (isinstance(e, str) and len(e) >= 10):
            continue
        try:
            date.fromisoformat(e[:10])
        except ValueError:
            continue
        rows.append({"execution_date": e[:10], "split_from": _f(s.get("split_from")) or 1.0,
                     "split_to": _f(s.get("split_to")) or 1.0})
    return sorted(rows, key=lambda r: r["execution_date"])


def splits_for(sym: str, now: datetime, *, splits_fn=None, clock=time.monotonic) -> Optional[list]:
    """The whole 2-year split answer, date order; [] = none; None = not checked. ONE answered check per symbol per
    SPLITS_TTL_SEC; a raise → None and no retry for C.RUNCHART_SPLIT_RETRY_SEC. Holds no lock while it reads."""
    with _LOCK:
        row = _SPLITS.get(sym)
        if row is not None and clock() - row[0] < SPLITS_TTL_SEC:
            return list(row[1])
        if clock() < _SPLIT_DOWN.get(sym, 0.0):
            return None
    from sepa.prices import PERIOD_DAYS
    since_iso = (_et(now).date() - timedelta(days=int(PERIOD_DAYS["2y"]))).isoformat()
    if splits_fn is None:
        from chart_maps.drop10_tab import fetch_splits_strict as fn
    else:
        fn = splits_fn
    try:
        got = fn(sym, since_iso)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: split check failed: %s", type(exc).__name__)
        with _LOCK:
            _SPLIT_DOWN[sym] = clock() + float(C.RUNCHART_SPLIT_RETRY_SEC)
        return None
    rows = _norm_splits(got)
    with _LOCK:
        _SPLITS[sym] = (clock(), rows)
        for k in [k for k in _CHECKS if k[0] == sym]:
            _CHECKS.pop(k, None)
    return list(rows)


def _key(split: dict) -> str:
    return f"{split['execution_date']}:{float(split['split_from']):g}:{float(split['split_to']):g}"


def _last_close(df) -> dict:
    """{ET date: close} of a daily read (finite, > 0 only)."""
    out: dict = {}
    if df is None or len(df) == 0 or "close" not in df.columns:
        return out
    idx = df.index
    idx = idx.tz_localize("UTC") if getattr(idx, "tz", None) is None else idx.tz_convert("UTC")
    for ts, c in zip(idx.tz_convert("America/New_York"), df["close"].tolist()):
        v = _f(c)
        if v is not None:
            out[ts.date()] = v
    return out


def adjusted_check(msym: str, split: dict, *, fetch_fn=None, cb=None) -> tuple:
    """(True | False | None, ratio | None) — two 1-day reads of [E − SPLIT_CHECK_DAYS, E − 1 d], adjusted and raw;
    ratio = close_adj / close_raw on the last common day; adjusted = the ratio sits nearer the split's from/to than 1
    (abs(log(ratio / expected)) < abs(log(ratio))). expected == 1, no common bar or a failed read → (None, None)."""
    try:
        e = date.fromisoformat(str(split["execution_date"])[:10])
        expected = float(split["split_from"]) / float(split["split_to"])
        if not math.isfinite(expected) or expected <= 0 or expected == 1:
            return None, None
        frm, to = e - timedelta(days=int(SPLIT_CHECK_DAYS)), e - timedelta(days=1)
        adj, st_a = read(msym, "1D", frm, to, fetch_fn=fetch_fn, cb=cb, adjusted=True)
        if st_a != "loaded":
            return None, None
        raw, st_r = read(msym, "1D", frm, to, fetch_fn=fetch_fn, cb=cb, adjusted=False)
        if st_r != "loaded":
            return None, None
        a, r = _last_close(adj), _last_close(raw)
        common = sorted(set(a) & set(r))
        if not common:
            return None, None
        d = common[-1]
        ratio = a[d] / r[d]
        if not math.isfinite(ratio) or ratio <= 0:
            return None, None
        return bool(abs(math.log(ratio / expected)) < abs(math.log(ratio))), ratio
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: adjusted check failed: %s", type(exc).__name__)
        return None, None


def _in_horizon(splits, today: date) -> list:
    h = horizon(today).isoformat()
    return [s for s in (splits or []) if s["execution_date"] <= h]


def basis_of(splits: Optional[list], checked, today: date) -> Optional[str]:
    """[C1] ONE value per symbol per clock — handed the whole split answer and the check of its newest in-horizon
    split, never a bar or a frame. None = unknown; "" = no split; else "{date}:{from:g}:{to:g}"."""
    if splits is None:
        return None
    inh = _in_horizon(_norm_splits(splits), today)
    if not inh:
        return ""
    latest = inh[-1]
    if checked is True:
        return _key(latest)
    if checked is None:
        return None
    if len(inh) < 2:
        return ""
    prior = inh[-2]
    return _key(prior) if prior["execution_date"] < today.isoformat() else None


def _checked(sym: str, msym: str, split: dict, *, fetch_fn=None, clock=time.monotonic) -> tuple:
    """The memoised adjusted_check of the newest in-horizon split: True held with the splits, False / None re-checked
    after LIVE_TTL_SEC."""
    k = (sym, _key(split))
    with _LOCK:
        row = _CHECKS.get(k)
    if row is not None:
        age = clock() - row[0]
        if (row[1] is True and age < SPLITS_TTL_SEC) or age < LIVE_TTL_SEC:
            return row[1], row[2]
    ans, ratio = adjusted_check(msym, split, fetch_fn=fetch_fn)
    with _LOCK:
        _CHECKS[k] = (clock(), ans, ratio)
    return ans, ratio


# ── 7. clock ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def market_open(now: datetime) -> bool:
    """[C7] A market day 04:00–20:00 ET, or the 🌙 overnight session (overnight.session.session_for)."""
    from catalysts.medical.reaction import is_market_day
    from overnight.session import session_for
    D = _dt()
    n = _et(now)
    if is_market_day(n.date()) and D.ET_PREMARKET_OPEN <= n.time() < D.ET_AFTERHOURS_CLOSE:
        return True
    return bool(session_for(n)["open"])


def refresh_sec(now: datetime, before) -> int:
    """[C7] 0 ONLY on a history page. Open → GC.GG1M_CADENCE_SEC; closed → the seconds to the next session's open
    (never under the cadence); a calendar fault → the cadence."""
    if before is not None:
        return 0
    cad = int(GC.GG1M_CADENCE_SEC)
    try:
        if market_open(now):
            return cad
        from overnight.session import session_for
        n = _et(now)
        nxt = session_for(n)["next_open"]
        secs = (nxt.astimezone(UTC) - n.astimezone(UTC)).total_seconds()
        return max(cad, int(math.ceil(secs)))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: refresh clock fault: %s", type(exc).__name__)
        return cad


# ── 8. build ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _frames_list() -> list:
    return [{"key": k, "label": k} for k, _m, _t, _s in FRAMES]


def _bad(tf) -> dict:
    return {"state": "bad_symbol", "symbol": None, "tf": tf_of(tf), "text": C.RUNCHART_BAD_SYMBOL_TEXT}


def _fault(sym, tf) -> dict:
    return {"state": "error", "symbol": sym, "tf": tf_of(tf), "text": FAULT_TEXT.format(sym=sym)}


def _busy(sym, tf) -> dict:
    return {"state": "busy", "symbol": sym, "tf": tf_of(tf),
            "text": C.RUNCHART_BUSY_TEXT.format(sym=sym, sec=C.RUNCHART_BUSY_RETRY_SEC),
            "retry_sec": C.RUNCHART_BUSY_RETRY_SEC}


def _daily_trade_date(now: datetime) -> Optional[date]:
    """The trade date in progress: the 🌙 session's trade date, else today on a market day from 04:00 ET."""
    from catalysts.medical.reaction import is_market_day
    from overnight.session import session_for
    n = _et(now)
    s = session_for(n)
    if s.get("open"):
        return s.get("trade_date")
    if is_market_day(n.date()) and n.time() >= _dt().ET_PREMARKET_OPEN:
        return n.date()
    return None


def _split_rows(inh: list, latest_check: tuple, first_td: Optional[date]) -> tuple:
    rows, notes = [], []
    if first_td is None:
        return rows, notes
    newest = inh[-1] if inh else None
    for s in inh:
        if s["execution_date"] < first_td.isoformat():
            continue
        frm, to = float(s["split_from"]), float(s["split_to"])
        adj, ratio = (latest_check if s is newest else (None, None))
        if s is newest and adj is True:
            text, kind = SPLIT_ADJUSTED_TEXT.format(to=to, frm=frm, day=s["execution_date"], ratio=ratio), "split"
        elif s is newest and adj is False:
            text, kind = SPLIT_UNADJUSTED_TEXT.format(to=to, frm=frm, day=s["execution_date"]), "split_unadjusted"
        else:
            text, kind = SPLIT_LISTED_TEXT.format(to=to, frm=frm, day=s["execution_date"]), "split"
        rows.append({"date": s["execution_date"], "from": frm, "to": to, "adjusted": adj, "text": text})
        notes.append({"kind": kind, "text": text})
    return rows, notes


def build(symbol, now=None, *, tf=None, before=None, fetch_fn=None, splits_fn=None, clock=None) -> dict:
    """One frame of one name (§3.2). Never raises: a fault → state `error` with FAULT_TEXT."""
    clock = clock or time.monotonic
    if not ON:
        return {"state": "off"}
    from chart_maps.gajjala_watch import store as ST
    sym = ST.normalize(symbol)
    if sym is None:
        return _bad(tf)
    frame = tf_of(tf)
    try:
        from sepa.symbols import for_massive, resolve
        n = _et(now)
        today = n.date()
        b = before_of(before)
        msym = for_massive(resolve(sym))
        bar_sec = _FRAME[frame][2]
        if b is None:
            frm, to, _hi = window(frame, n, None)
            df, st = read(msym, frame, frm, to, fetch_fn=fetch_fn)
            if st == "failed":
                return {"state": "error", "symbol": sym, "tf": frame, "text": ERROR_TEXT.format(sym=sym)}
            got = columns(df, frame) if st == "loaded" else {"bars": _empty_cols(), "dropped": 0}
            if not got["bars"]["t"]:
                return {"state": "empty", "symbol": sym, "tf": frame,
                        "text": EMPTY_TEXT.format(frame=frame, sym=sym, n=(to - frm).days)}
            cols = cut_to_view(got["bars"], frame)
            dropped = got["dropped"]
            has_more = bool(cols["t"])
        else:
            cols, dropped, has_more = _empty_cols(), 0, False
            for k in range(1, int(PAGE_TRIES) + 1):
                frm, to, hi = window(frame, n, b, k)
                df, st = read(msym, frame, frm, to, fetch_fn=fetch_fn)
                if st == "failed":
                    return {"state": "error", "symbol": sym, "tf": frame, "text": ERROR_TEXT.format(sym=sym)}
                if st != "loaded":
                    continue
                got = columns(df, frame, hi_sec=hi)
                cols, dropped = got["bars"], got["dropped"]
                if any(t < b for t in cols["t"]):
                    has_more = True
                    break

        splits = splits_for(sym, n, splits_fn=splits_fn, clock=clock)
        notes: list = []
        rows: list = []
        if splits is None:
            basis = None
            notes.append({"kind": "split_unchecked", "text": C.RUNCHART_SPLIT_UNCHECKED_TEXT})
        else:
            inh = _in_horizon(splits, today)
            check = _checked(sym, msym, inh[-1], fetch_fn=fetch_fn, clock=clock) if inh else (None, None)
            basis = basis_of(splits, check[0], today)
            first_td = _td_of_x(cols["x"][0], frame) if cols["x"] else None
            rows, sn = _split_rows(inh, check, first_td)
            notes.extend(sn)
        if dropped:
            notes.append({"kind": "dropped", "text": DROPPED_TEXT.format(n=dropped)})
        if frame == "1D" and b is None and cols["x"]:
            try:
                day = _daily_trade_date(n)
            except Exception as exc:                            # noqa: BLE001
                log.warning("tvc_bars: daily clock fault: %s", type(exc).__name__)
                day = None
            last = _wall(cols["x"][-1]).date()
            if day is not None and last < day:
                notes.append({"kind": "daily_today", "text": DAILY_TODAY_TEXT.format(day=day.isoformat(),
                                                                                       last=last.isoformat())})
        from overnight.session import SESSION_OPEN_ET
        live = b is None
        return {
            "state": "ok", "symbol": sym, "tf": frame, "bar_sec": bar_sec, "frames": _frames_list(),
            "bars": cols, "has_more": bool(has_more), "forming": bool(live and forming(cols, frame, n)),
            "view_bars": len(cols["t"]) if live else 0, "right_gap_bars": C.RUNCHART_RIGHT_GAP_BARS,
            "roll_hour": SESSION_OPEN_ET.hour, "tick_until": tick_until(cols, frame) if live else None,
            "session_words": dict(SESSION_WORDS), "splits": rows, "basis": basis, "notes": notes,
            "as_of_et": n.strftime("%H:%M:%S"), "refresh_sec": refresh_sec(n, b), "source": SOURCE_TEXT,
            "text": None,
        }
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: build failed: %s", type(exc).__name__)
        return _fault(sym, frame)


# ── 9. body: cache + single-flight + scrub + JSON ────────────────────────────────────────────────────────────────────
def _encode(out: dict) -> bytes:
    from fastapi.responses import JSONResponse
    from growth.api import _scrub
    return JSONResponse(_scrub(out)).body


def fault_body(symbol, tf=None) -> bytes:
    """The FAULT_TEXT error body (the route's last guard)."""
    from chart_maps.gajjala_watch import store as ST
    sym = ST.normalize(symbol) if isinstance(symbol, str) else None
    try:
        return _encode(_fault(sym, tf))
    except Exception:                                           # noqa: BLE001
        return b'{"state":"error","text":"The chart could not be built."}'


def _gate(key) -> threading.Lock:
    with _LOCK:
        g = _GATES.get(key)
        if g is None:
            g = _GATES[key] = threading.Lock()
        return g


def _hit(key, clock) -> Optional[bytes]:
    with _LOCK:
        row = _CACHE.get(key)
    return row[1] if row is not None and clock() < row[0] else None


def _hold(key, ttl: float, data: bytes, clock) -> None:
    with _LOCK:
        _CACHE[key] = (clock() + float(ttl), data)
        while len(_CACHE) > int(CACHE_MAX):
            old = min(_CACHE, key=lambda k: _CACHE[k][0])
            _CACHE.pop(old, None)
        if len(_GATES) > int(CACHE_MAX):
            for k in [k for k, g in _GATES.items() if k not in _CACHE and not g.locked()]:
                _GATES.pop(k, None)


def body(symbol, tf, before, now, *, fetch_fn=None, splits_fn=None, clock=None, wait_sec=None) -> bytes:
    """The encoded answer — called ONLY inside asyncio.to_thread. Key (SYM, tf, before | None); `ok` / `empty` held
    LIVE_TTL_SEC (live) or HIST_TTL_SEC (history); `error` / `busy` never. One gate per key: a second caller waits
    C.RUNCHART_WAIT_SEC, then answers `busy`. `_LOCK` guards the dicts only."""
    clock = clock or time.monotonic
    try:
        from chart_maps.gajjala_watch import store as ST
        sym = ST.normalize(symbol)
        frame = tf_of(tf)
        b = before_of(before)
        if sym is None or not ON:
            return _encode(build(symbol, now, tf=frame, before=b, fetch_fn=fetch_fn, splits_fn=splits_fn,
                                 clock=clock))
        key = (sym, frame, b)
        hit = _hit(key, clock)
        if hit is not None:
            return hit
        gate = _gate(key)
        held = gate.acquire(timeout=float(C.RUNCHART_WAIT_SEC if wait_sec is None else wait_sec))
        if not held:
            return _encode(_busy(sym, frame))
        try:
            hit = _hit(key, clock)
            if hit is not None:
                return hit
            out = build(sym, now, tf=frame, before=b, fetch_fn=fetch_fn, splits_fn=splits_fn, clock=clock)
            data = _encode(out)
            if out.get("state") in ("ok", "empty"):
                _hold(key, LIVE_TTL_SEC if b is None else HIST_TTL_SEC, data, clock)
            return data
        finally:
            gate.release()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("tvc_bars: body failed: %s", type(exc).__name__)
        return fault_body(symbol, tf)


# ── 10. who reads ────────────────────────────────────────────────────────────────────────────────────────────────────
def reader_ok(email) -> bool:
    """[C9] A non-empty str FIRST (a Depends object / "" / None is nobody), then READERS: only the exact
    READERS_SIGNED_IN opens it to every signed-in reader; anything else = the primary owner only (fails closed)."""
    if not isinstance(email, str) or email.strip() == "":
        return False
    if READERS == READERS_SIGNED_IN:
        return True
    from ollama_chat.api import is_primary_admin                     # lazy: tests monkeypatch it
    return bool(is_primary_admin(email))


def owner_only_payload() -> dict:
    return {"state": "owner_only", "text": OWNER_ONLY_TEXT}
