"""ATR9 / ADR9: two DAILY numbers printed on the minute and daily charts (Ajay via Dot 2026-12-30).

The ask: "ATR(9 sessions) and ADR(9 sessions) ... Use completed split-consistent daily OHLC: ATR9 Wilder true range =
max(H-L, abs(H-prevClose), abs(L-prevClose)); ADR9 = mean daily H-L in dollars ... no mixing 9 minutes with 9 days."

DISPLAY ONLY, UNMEASURED: nothing ranks, gates, alerts or trades on it. The block is attached at the ROUTE layer (the
`chart_maps.ema_overlay` pattern), never in a stored doc, never seen by an engine or the MCP.

  ATR9          classic Wilder: the seed is the plain mean of the first N true ranges, then (prev * (N - 1) + TR) / N over
                the rest of the history. NOT `keltner._atr`, which is seeded on the first true range alone.
  ADR9          the mean of the last N sessions' high - low, in dollars
  ADR9 percent  the mean of (high - low) / PRIOR close, in percent. NOT `sepa.adr.adr_pct` (high / low - 1).

THE BASE: completed sessions BEFORE the chart's session, so today's bar can never enter. One reader (`bars.load`, one find
with the write stamp), one closed-bar rule (`bars.closed`), one split engine (`cross.split_read`, line
`split_cliff_ratio`), one gap rule (`cross.gap_read`). The history starts again after the last day `split_read` cannot
read. A split dated after the last session used must be proven by the first price since; until then nothing is shown.

UNAVAILABLE IS NEVER A ZERO and never a shorter period: every state but "ok" has null numbers and its reason. A dead bar
store is said too (`store_down`), unlike the drawing overlays.

Lives in `sepa/` because `tests/test_sst_live_unchanged.py` keeps the short-term package out of `chart_maps/`. Every
project import is inside a function. One batched cached read for each payload: no provider call, no write.
"""
from __future__ import annotations

import copy
import logging
import math
import threading
from collections import OrderedDict
from datetime import date, datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

log = logging.getLogger("sepa.daily_range")
ET = ZoneInfo("America/New_York")

KEY = "daily_range"
DAILY_RANGE_ON = True       # kill switch: False -> nothing is read and no key is served
N = 9                       # Ajay via Dot 2026-12-30, "9 sessions". UNMEASURED
MIN_BARS = N + 1            # every true range and every percent needs a prior close
MAX_BEHIND = 1              # sessions the stored bars may miss at the end and still show a value (with a note)

OK, UNAVAILABLE = "ok", "unavailable"
SERVED, NONE_YET, UNREAD = "served", "none", "unread"       # `day_state`
TEXTS = {
    "store_down": "daily bars could not be read",
    "no_bars": "no completed daily bars on file",
    "marked_bad": "stored daily bars are marked for a re-read",
    "no_calendar": "the market calendar does not cover these dates",
    "stale": "stored daily bars end {end}, {m} sessions missing",
    "scale_changed": "price scale breaks inside the window ({why}), {k} of {need} sessions since",
    "short": "{k} of {need} completed daily sessions on file",
    "bad_bar": "a stored daily bar cannot be used ({day})",
    "gap": "{m} market days have no stored bar between {first} and {as_of}",
    "split_today": "{what}: stored daily bars are on the old price scale",
    "split_unproven": "{what}: stored bars not proven adjusted",
    "read_failed": "the daily read failed ({name})",
}
NOTES = {"behind": "stored daily bars end {end}, {day} is missing", "split_unchecked": "split not checked"}
_NUMBERS = ("atr9", "adr9", "adr9_pct", "prev_close")

_LOCK = threading.Lock()
_MEMO: "OrderedDict[tuple, tuple]" = OrderedDict()          # (SYM, session) -> (epoch read, block, pending)
_DOWN: Dict[str, float] = {}                                # "bars" / "splits" -> epoch of a read that failed


def _wall() -> datetime:
    return datetime.now(ET)


def reset() -> None:
    """Forget every remembered read (tests)."""
    with _LOCK:
        _MEMO.clear()
        _DOWN.clear()


# ── the math ─────────────────────────────────────────────────────────────────────────────────────────────────────
def true_ranges(h, l, c) -> list:
    """max(H - L, |H - prior close|, |L - prior close|) of bars 1..n-1. The first bar has no prior close: it makes none."""
    return [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]


def wilder(trs, n: int = N) -> Optional[float]:
    """Wilder's average, seeded on the plain mean of the first `n`. None under `n`: never a shorter period."""
    if len(trs) < n:
        return None
    v = sum(trs[:n]) / n
    for t in trs[n:]:
        v = (v * (n - 1) + t) / n
    return v


def adr(h, l, n: int = N) -> Optional[float]:
    """The mean of the last `n` (high - low), in dollars."""
    if len(h) < n:
        return None
    return sum(a - b for a, b in zip(h[-n:], l[-n:])) / n


def adr_pct_prior_close(h, l, c, n: int = N) -> Optional[float]:
    """100 * the mean of (high - low) / prior close over the last `n` bars. Needs `n` + 1 bars."""
    if len(c) < n + 1:
        return None
    return 100.0 * sum((h[i] - l[i]) / c[i - 1] for i in range(len(c) - n, len(c))) / n


# ── splits: the house engine decides ─────────────────────────────────────────────────────────────────────────────
def last_break(b, rows) -> tuple:
    """(first index of the run on today's price scale, `split_read`'s reason | None)."""
    from sepa.short_term import cross as CR
    if not CR.split_read(b, 0, rows).get("unreadable"):
        return 0, None
    for i in range(b.n - 1, 0, -1):
        r = CR.split_read(b, i - 1, rows, end=i)
        if r.get("unreadable"):
            return i, r.get("reason")
    return 0, None


def _split_day(row) -> Optional[date]:
    """The day of a usable split row; None for a bad date, a side that is not above zero, or a 1-for-1."""
    try:
        d = date.fromisoformat(str(row.get("execution_date"))[:10])
        a, b = float(row.get("split_from")), float(row.get("split_to"))
    except (TypeError, ValueError, AttributeError):
        return None
    good = math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0 and a != b
    return d if good else None


def split_after(as_of: date, session: date, rows) -> Optional[tuple]:
    """The earliest (day, row) of a split on file after the last session used, up to the chart's session."""
    got = [(d, r) for r in rows or [] for d in [_split_day(r)] if d is not None and as_of < d <= session]
    return min(got, key=lambda x: x[0]) if got else None


def same_scale(as_of: date, close: float, day: date, price: float, rows) -> bool:
    """The last stored close and the first price since the split, read by the same `split_read` as two daily bars."""
    import pandas as pd
    from sepa.short_term import cross as CR
    df = pd.DataFrame({k: [close, price] for k in ("open", "high", "low", "close")}, index=pd.DatetimeIndex([as_of, day]))
    df["volume"] = 0.0
    return not CR.split_read(CR.Bars(df), 0, rows).get("unreadable")


def _read_day(v) -> Optional[date]:
    """The ET day a record was read. A bare ISO date is that date; anything else is a moment."""
    from catalysts.medical.reaction import as_et
    if isinstance(v, str):
        try:
            return date.fromisoformat(v)
        except ValueError:
            pass
    at = as_et(v)
    return at.date() if at else None


def split_checked(record, first: date, as_of: date) -> bool:
    """The split list was read well, reaches back to `first`, and was read on or after the last session used."""
    try:
        if not record or record.get("status") != "ok":
            return False
        since, seen = date.fromisoformat(str(record.get("since"))[:10]), _read_day(record.get("read_at"))
    except (TypeError, ValueError, AttributeError):
        return False
    return since <= first and seen is not None and seen >= as_of


# ── one symbol ───────────────────────────────────────────────────────────────────────────────────────────────────
def _block(session: date, **kw) -> dict:
    from catalysts.medical.reaction import _rth_bounds, rth_close_time
    from sepa.short_term import rules as R
    rth = [t.strftime("%H:%M") for t in (_rth_bounds()[0], rth_close_time(session))]
    out = {"state": UNAVAILABLE, "code": None, "text": None, "n": N, "session": session.isoformat(), "is_today": False,
           "as_of": None, "from": None, "since": None, "bars": 0, "atr9": None, "adr9": None, "adr9_pct": None,
           "prev_close": None, "rth": rth, "scale_max": float(R.param("SST-STATE", "split_cliff_ratio")),
           "split_checked": False, "notes": [], "day": None, "day_state": None}
    out.update(kw)
    return out


def _un(session: date, code: str, base: Optional[dict] = None, **words) -> dict:
    return _block(session, code=code, text=TEXTS[code].format(**words), **(base or {}))


def _bad_day(b, start: int) -> Optional[date]:
    """The first used bar whose high, low or close is not a number above zero, or whose high is under its low."""
    for h, l, c, d in zip(b.h[start:], b.l[start:], b.c[start:], b.days[start:]):
        if not all(math.isfinite(x) and x > 0 for x in (h, l, c)) or h < l:
            return d
    return None


def _one_bar_a_day(frame):
    """The frame with each session once. A day stored under two stamps keeps its last bar."""
    from sepa.short_term import cross as CR
    days = CR.days_of(frame)
    last = {d: i for i, d in enumerate(days)}
    return frame if len(last) == len(days) else frame.iloc[sorted(last.values())]


def _pending(meta: dict, b, session: date, rows: list) -> Optional[dict]:
    """A split after the last session used, with the first price since from the SAME stored frame (or None)."""
    from sepa.short_term import cross as CR
    got = split_after(b.days[-1], session, rows)
    if got is None:
        return None
    day, row = got
    what = f"{float(row['split_to']):g}-for-{float(row['split_from']):g} split on {day.isoformat()}"
    full = CR.Bars(meta["frame"])
    price = next((float(c) for d, c in zip(full.days, full.c) if d >= day and math.isfinite(c) and c > 0), None)
    return {"day": day, "what": what, "close": float(b.c[-1]), "as_of": b.days[-1], "rows": rows, "price": price}


def read(meta, session: date, record, *, expected: date) -> tuple:
    """(block, pending | None). Pure on its inputs. `meta` = one `bars.load` value, `record` = one `load_records` value,
    `expected` = the last market day before the chart's session."""
    from chart_maps.ema_last import number
    from sepa.short_term import bars as SB
    from sepa.short_term import cross as CR
    rows = list((record or {}).get("rows") or [])
    closed = SB.closed(meta, as_of=expected).get("closed")
    if closed is None and meta and meta.get("frame") is not None and len(meta["frame"]):
        return _un(session, "marked_bad"), None
    if closed is None or len(closed) == 0:
        return _un(session, "no_bars"), None
    b = CR.Bars(_one_bar_a_day(closed))
    as_of = b.days[-1]
    base = {"as_of": as_of.isoformat()}
    missing = SB.market_days(as_of + timedelta(days=1), expected)
    if missing is None:
        return _un(session, "no_calendar", base), None
    if len(missing) > MAX_BEHIND:
        return _un(session, "stale", base, end=f"{as_of:%m-%d}", m=len(missing)), None

    cut, why = last_break(b, rows)
    k = b.n - cut
    base.update(bars=k, since=b.days[cut].isoformat() if cut else None)
    if k < MIN_BARS:
        return _un(session, "scale_changed" if cut else "short", base, why=why, k=k, need=MIN_BARS), None
    bad = _bad_day(b, cut)
    if bad is not None:
        return _un(session, "bad_bar", base, day=bad.isoformat()), None
    last = b.days[-MIN_BARS:]
    gap = CR.gap_read(b, b.n - MIN_BARS)
    if not gap["checked"]:
        return _un(session, "no_calendar", base), None
    if gap["gap"]:
        m = len(set(SB.market_days(last[0], as_of) or []) - set(last))
        out = _un(session, "gap", base, m=m, first=last[0].isoformat(), as_of=as_of.isoformat())
        if not m:
            out["text"] = gap["reason"]                     # a bar on a closed day: the house rule's own words
        return out, None

    h, l, c = ([float(x) for x in a[cut:]] for a in (b.h, b.l, b.c))
    checked = split_checked(record, last[0], as_of)
    notes = []
    if missing:
        notes.append({"code": "behind", "text": NOTES["behind"].format(end=f"{as_of:%m-%d}", day=f"{missing[0]:%m-%d}")})
    if not checked:
        notes.append({"code": "split_unchecked", "text": NOTES["split_unchecked"]})
    out = _block(session, **{**base, "state": OK, "from": b.days[-N].isoformat(), "atr9": number(wilder(true_ranges(h, l, c))),
                             "adr9": number(adr(h, l)), "adr9_pct": number(adr_pct_prior_close(h, l, c)),
                             "prev_close": None if missing else number(c[-1]), "split_checked": checked, "notes": notes})
    return out, _pending(meta, b, session, rows)


def settle(block: dict, pending: Optional[dict], prints) -> dict:
    """A split after the last session used: the first price since proves the stored bars adjusted, or nothing is shown.
    `prints` = [(iso day, price)], oldest first; one dated before the split, or after the chart's session, proves
    nothing. A new dict; never remembered, so the next price is read again."""
    out = copy.deepcopy(block)
    if not pending:
        return out
    day, price = pending["day"].isoformat(), pending.get("price")
    if price is None:
        price = next((p for d, p in prints or [] if day <= d <= block["session"]), None)
    if price is not None and same_scale(pending["as_of"], pending["close"], pending["day"], price, pending["rows"]):
        return out
    code = "split_unproven" if price is None else "split_today"
    out.update(dict.fromkeys(_NUMBERS), state=UNAVAILABLE, code=code, text=TEXTS[code].format(what=pending["what"]),
               notes=[])
    out["from"] = None
    return out


def _et_day_utc(ts) -> Optional[str]:
    """`/day/bars` stamps are UTC with no zone mark: the ET day of that moment."""
    from catalysts.medical.reaction import as_et
    at = as_et(ts)
    return at.date().isoformat() if at else None


def prints_of(bars) -> list:
    """[(iso ET day, close)] of a payload's bars, in their order. Closes only: the open of the made-up pre-market bar is
    yesterday's close. The day is the date part of the stamp, except for `ts`, which is UTC."""
    out = []
    for b in bars or []:
        if not isinstance(b, dict):
            continue
        try:
            stamp = b.get("t") or b.get("time")
            day = date.fromisoformat(str(stamp)[:10]).isoformat() if stamp else _et_day_utc(b.get("ts"))
            px = float(b["c"] if b.get("c") is not None else b.get("close"))
        except (TypeError, ValueError, OverflowError):
            continue
        if day and math.isfinite(px) and px > 0:
            out.append((day, px))
    return out


# ── today's range from a live row the route already holds ─────────────────────────────────────────────────────────
def day_of_live(row, block: dict, now: datetime) -> tuple:
    """(day | None, day_state): the regular-hours high and low of the chart's session. A row whose last trade is not of
    that session (a pre-market snapshot can repeat the old day's numbers) or a clock before the open has none yet."""
    from catalysts.medical.reaction import as_et
    from chart_maps.ema_last import number
    if not isinstance(row, dict) or not row:
        return None, UNREAD
    at, session, (start, end) = now.astimezone(ET), block["session"], block["rth"]
    clock, today = at.strftime("%H:%M"), at.date().isoformat() == session
    hi, lo, last = (number(row.get(k)) for k in ("high", "low", "price"))
    try:
        traded = as_et(row.get("last_trade_ts_ms"))
    except (TypeError, ValueError, OverflowError, OSError):
        traded = None
    if (today and clock < start) or any(x is None or x <= 0 for x in (hi, lo, last)) or hi < lo \
            or traded is None or traded.date().isoformat() != session:
        return None, NONE_YET
    return {"hi": hi, "lo": lo, "last": last, "from": start, "to": min(clock, end) if today else end}, SERVED


# ── many symbols, one read ───────────────────────────────────────────────────────────────────────────────────────
def load_records(symbols: Iterable[str], *, db=None) -> Dict[str, dict]:
    """{SYM: {"rows", "status", "since", "read_at"}}: the split list on file WITH its status and read date, which
    `build.load_splits` drops. ONE find, never a fetch, never a write. Raises when the store cannot be read."""
    from sepa.short_term import bars as SB
    from sepa.short_term import build as BD
    syms = sorted({str(s or "").strip().upper() for s in symbols or []} - {""})
    if not syms:
        return {}
    if db is None:
        from sepa import prices
        coll = prices._get_mongo()
        if coll is None:
            raise SB.BarsUnavailable(SB.STORE_UNAVAILABLE)
        db = coll.database
    fields = ("rows", "status", "since", "read_at")
    out: Dict[str, dict] = {}
    for d in db[BD.SPLITS_COLL].find({"_id": {"$in": syms}}, {"_id": 1, **{f"splits.{k}": 1 for k in fields}}):
        sp = d.get("splits")
        if isinstance(sp, dict):
            out[str(d.get("_id") or "").upper()] = {
                **{k: sp.get(k) for k in fields}, "rows": [dict(r) for r in sp.get("rows") or [] if isinstance(r, dict)]}
    return out


def _held(keys: list, at: float) -> dict:
    from chart_maps.tvc_bars import HIST_TTL_SEC
    out = {}
    with _LOCK:
        for key in keys:
            got = _MEMO.get(key)
            if got is not None and 0 <= at - got[0] < HIST_TTL_SEC:
                _MEMO.move_to_end(key)
                out[key[0]] = got[1:]
    return out


def _hold(session_iso: str, at: float, fresh: dict) -> None:
    from chart_maps.ema_overlay import MEMO_MAX
    with _LOCK:
        for sym, (block, pending) in fresh.items():
            _MEMO[(sym, session_iso)] = (at, block, pending)
            _MEMO.move_to_end((sym, session_iso))
        while len(_MEMO) > MEMO_MAX:
            _MEMO.popitem(last=False)


def _read_one(sym: str, meta, session: date, record, expected: date) -> tuple:
    try:
        return read(meta, session, record, expected=expected)
    except Exception as exc:                                        # noqa: BLE001 - one bad doc never sinks the rest
        log.debug("daily range: %s failed: %s", sym, type(exc).__name__)
        return _un(session, "read_failed", name=type(exc).__name__), None


def _is_down(what: str, at: float) -> bool:
    """That store failed less than the house's short retry time ago (`drop10_tab.FAIL_RETRY_SEC`)."""
    with _LOCK:
        failed = _DOWN.get(what)
    if failed is None:
        return False
    from chart_maps.drop10_tab import FAIL_RETRY_SEC
    return 0 <= at - failed < FAIL_RETRY_SEC


def _fail(what: str, at: float) -> None:
    with _LOCK:
        _DOWN[what] = at


def _read_many(syms: List[str], session: date, expected: date, at: float, bars_fn, records_fn) -> tuple:
    """({SYM: (block, pending)}, may it be remembered). At most two finds. A store that failed is not asked again for the
    retry time: a dead Mongo costs one wait, not one for each page opened."""
    from sepa.short_term import bars as SB
    if _is_down("bars", at):
        return {s: (_un(session, "store_down"), None) for s in syms}, False
    try:
        metas = (bars_fn or SB.load)(syms) or {}
    except Exception as exc:                                        # noqa: BLE001 - said on the page, not silent
        log.warning("daily range: bars not read: %s", type(exc).__name__)
        _fail("bars", at)
        return {s: (_un(session, "store_down"), None) for s in syms}, False
    records, known = {}, False
    if not _is_down("splits", at):
        try:
            records, known = (records_fn or load_records)(syms) or {}, True
        except Exception as exc:                                    # noqa: BLE001 - every name says "split not checked"
            log.warning("daily range: splits not read: %s", type(exc).__name__)
            _fail("splits", at)
    return {s: _read_one(s, metas.get(s), session, records.get(s), expected) for s in syms}, known


def blocks(symbols: Iterable[str], now: Optional[datetime] = None, *, prints_fn: Optional[Callable] = None,
           bars_fn: Optional[Callable] = None, records_fn: Optional[Callable] = None,
           clock: Optional[Callable] = None) -> Dict[str, dict]:
    """{SYM: block} for every asked symbol. `now` picks the chart's session; `is_today` is the wall clock's (`clock`).
    `prints_fn(SYM)` = the payload's own prices, asked only while a split is waiting for its first price."""
    syms = list(OrderedDict.fromkeys(str(s or "").strip().upper() for s in symbols or []))
    syms = [s for s in syms if s]
    if not DAILY_RANGE_ON or not syms:
        return {}
    from catalysts.medical.reaction import prev_market_day
    from chart_maps.gajjala.tab import session_for
    wall = (clock or _wall)()
    session, live, _w = session_for(now or wall)
    is_today = bool(live and session == wall.astimezone(ET).date())
    iso, at = session.isoformat(), wall.timestamp()
    got = _held([(s, iso) for s in syms], at)
    cold = [s for s in syms if s not in got]
    if cold:
        fresh, keep = _read_many(cold, session, prev_market_day(session), at, bars_fn, records_fn)
        if keep:
            _hold(iso, at, fresh)
        got.update(fresh)
    out = {}
    for s in syms:
        block, pending = got[s]
        prints = prints_fn(s) if pending and pending.get("price") is None and prints_fn else []
        out[s] = {**settle(block, pending, prints), "is_today": is_today}
    return out


# ── the attach points ────────────────────────────────────────────────────────────────────────────────────────────
def _payload_prints(items: list, bars=None) -> list:
    """Every close the payload already holds, by day: `bars`, then each item's own bars, tile and frames. The weekly
    Support chart is left out: a week's bar is stamped with its Friday, which does not date its last price."""
    from supply_demand.timeframes import WEEKLY
    out = prints_of(bars)
    for it in items:
        if it.get("timeframe") == WEEKLY:
            continue
        out += prints_of(it.get("bars")) + prints_of((it.get("tile") or {}).get("bars"))
        for f in it.get("frames") or []:
            out += prints_of(((f or {}).get("tile") or {}).get("bars"))
    return sorted(out, key=lambda p: p[0])


def _attach(by_symbol: Dict[str, list], now, *, bars=None, blocks_fn: Optional[Callable] = None, **kw) -> int:
    if not DAILY_RANGE_ON or not by_symbol:
        return 0
    got = (blocks_fn or blocks)(list(by_symbol), now, prints_fn=lambda s: _payload_prints(by_symbol.get(s) or [], bars),
                                **kw) or {}
    n = 0
    for sym, items in by_symbol.items():
        for it in items:
            if got.get(sym):
                it[KEY] = copy.deepcopy(got[sym])
                n += 1
    return n


def _sym(v) -> str:
    return str(v or "").strip().upper()


def attach_rows(rows, now: Optional[datetime] = None, **kw) -> int:
    """`row[KEY]` for each dict with a `symbol`, in ONE `blocks` call. Returns how many got it. Never raises."""
    try:
        by: Dict[str, list] = {}
        for r in rows or []:
            if isinstance(r, dict) and _sym(r.get("symbol")):
                by.setdefault(_sym(r["symbol"]), []).append(r)
        return _attach(by, now, **kw)
    except Exception as exc:                                        # noqa: BLE001 - the payload as it was
        log.warning("daily range: rows not attached: %s", type(exc).__name__)
        return 0


def attach_tiles(by_symbol, now: Optional[datetime] = None, **kw) -> int:
    """The same for {SYM: tile}. Never raises."""
    try:
        return _attach({_sym(s): [t] for s, t in (by_symbol or {}).items() if isinstance(t, dict) and _sym(s)}, now, **kw)
    except Exception as exc:                                        # noqa: BLE001 - the payload as it was
        log.warning("daily range: tiles not attached: %s", type(exc).__name__)
        return 0


def attach_payload(out, now: Optional[datetime] = None, *, bars=None, live: Optional[dict] = None,
                   blocks_fn: Optional[Callable] = None) -> int:
    """`out[KEY]` for one symbol's payload. `live` = the {SYM: row} the route already holds (the Support chart): today's
    regular-hours range is served with it. None = this surface serves no range. Never raises."""
    try:
        if not isinstance(out, dict) or not _sym(out.get("symbol")):
            return 0
        sym = _sym(out["symbol"])
        n = _attach({sym: [out]}, now, bars=bars, blocks_fn=blocks_fn)
        if n and live is not None:
            out[KEY]["day"], out[KEY]["day_state"] = day_of_live(live.get(sym), out[KEY], now or _wall())
        return n
    except Exception as exc:                                        # noqa: BLE001 - the payload as it was
        log.warning("daily range: payload not attached: %s", type(exc).__name__)
        return 0
