"""12-minus-1 stock momentum: the "Pounce stock-selection adaptation".

Not Antonacci's ETF strategy. The paper (Zarattini & Antonacci, 2024) tests
industry ETFs only; ranking single stocks inside an industry is ours.

Pure: no fetch, no Mongo, no write, no clock. Every input is passed in.

The rule (spec §2.1)
--------------------
- ``mom_12_1`` = close[t-21] / close[t-252] - 1 on closed bars, where t is
  the last closed session of the market calendar the caller passes. The
  counts are the house lookbacks ``sepa.dual_momentum.LOOKBACKS``
  (``return_12m`` = 252, ``return_1m`` = 21), imported, never retyped.
- The SAME two dates are used for the stock, SPY, the industry ETF and the
  bill. The dates come from one session calendar; each series is read AT
  those dates. A series that lacks either date has no value.
- Fewer than 253 closed bars = no value, not ranked.
- A bar dated after the last closed session (a developing candle) is
  dropped before anything is read.

Three kinds of return, three separate types (never mixed)
----------------------------------------------------------
- ``PriceReturn``  basis ``price_close_ratio``: close ratio only. Massive
  bars are split-adjusted and carry no dividends.
- ``TotalReturn``  basis ``dividend_reinvested_total_return``: the close
  ratio with each cash dividend reinvested on its ex-date. ``value`` is None
  (unknown) unless dividend data covering the whole window is passed in.
  "No dividend data" is never read as "no dividends".
- ``BillReturn``   basis ``bill_yield_accrual``: the Treasury-bill return
  over the window. Accrued elsewhere (WP-B ``sepa/bills.py`` owns the stored
  shape and the accrual); this module only checks its dates and compares.

Checks (spec §2.1)
------------------
- Absolute: stock above the bill over the same dates.
  * total return known: above = pass, at or below = fail.
  * only the price return known: above = pass (dividends could only add);
    at or below = UNKNOWN, "price return, dividends not counted". Never fail.
  * bill missing = unknown: no stock qualifies.
- Relative: stock above SPY, one basis on both sides (total return when both
  are known, else price). SPY missing = unknown, never a pass.
- Industry: stock minus its ETF, one basis, shown only, never a gate.
- Rank: by ``mom_12_1`` alone. The 1/3/6/12-month returns are context only
  and never enter the rank.

Exclusions (spec §2.2) come from the shared eligibility function
(``sepa.eligibility.judge``, WP-A). Its status is passed through, never
recomputed here. Only ``eligible`` can qualify; ``unknown`` never does.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

BASIS_PRICE = "price_close_ratio"
BASIS_TOTAL = "dividend_reinvested_total_return"
BASIS_BILL = "bill_yield_accrual"

PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"

ELIGIBLE = "eligible"

# Reason codes (machine words; the page turns them into text).
R_NO_FRAME = "no_frame"
R_CALENDAR_SHORT = "calendar_short"
R_UNDER_BARS = "under_253_closed_bars"
R_STALE = "last_bar_not_last_session"
R_MISSING_DATE = "missing_window_date"
R_BAD_CLOSE = "bad_close"
R_DIVIDENDS_NOT_LOADED = "dividends_not_loaded"
R_DIVIDENDS_PARTIAL = "dividends_do_not_cover_window"
R_DIVIDEND_OFF_BAR = "dividend_on_missing_bar"
R_BAD_DIVIDEND = "bad_dividend_amount"
R_BILL_NOT_LOADED = "bill_not_loaded"
R_PRICE_NOT_ABOVE_BILL = "price_return_dividends_not_counted"
R_BELOW_BILL = "not_above_bill"
R_SPY_MISSING = "spy_not_known"
R_BELOW_SPY = "not_above_spy"
R_NO_MOMENTUM = "no_12_1_value"
R_NOT_JUDGED = "eligibility_not_judged"
R_NOT_ELIGIBLE = "not_eligible"


def _lookbacks() -> Dict[str, int]:
    """House lookbacks, read lazily so importing this module never pulls in
    ``sepa.scanner`` (``dual_momentum`` imports it at module level)."""
    from sepa.dual_momentum import LOOKBACKS
    return dict(LOOKBACKS)


def lookback_sessions() -> int:
    """252: sessions back to the window start (``LOOKBACKS['return_12m']``)."""
    return _lookbacks()["return_12m"]


def skip_sessions() -> int:
    """21: sessions skipped at the recent end (``LOOKBACKS['return_1m']``)."""
    return _lookbacks()["return_1m"]


def bars_needed() -> int:
    """253 closed bars: the start bar plus 252 sessions after it."""
    return lookback_sessions() + 1


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Window:
    """The two 12-minus-1 dates plus the last closed session."""
    start: date   # sessions[-253]
    end: date     # sessions[-22]
    last: date    # sessions[-1]


@dataclass(frozen=True)
class PriceReturn:
    start: Optional[date]
    end: Optional[date]
    value: Optional[float]          # fraction, 0.10 = +10%
    reason: Optional[str] = None
    basis: str = BASIS_PRICE


@dataclass(frozen=True)
class TotalReturn:
    start: Optional[date]
    end: Optional[date]
    value: Optional[float]          # fraction; None = unknown
    reason: Optional[str] = None
    dividends_counted: int = 0
    basis: str = BASIS_TOTAL


@dataclass(frozen=True)
class BillReturn:
    """Treasury-bill return over exactly the window dates (fraction).

    Interface WP-B's accrual must fill: ``start``/``end`` equal to the
    momentum window, ``value`` None when the bill is not loaded."""
    start: date
    end: date
    value: Optional[float]
    as_of: Optional[str] = None
    source: Optional[str] = None
    basis: str = BASIS_BILL
    # 2026-12-26: why `value` is None (code, words, first bad day) and what the number is; no check reads them
    reason: Optional[str] = None
    text: Optional[str] = None
    missing_date: Optional[date] = None
    label: Optional[str] = None

    @property
    def blocked(self) -> bool:
        """A bill series was read (`source`), and it is not known over these dates."""
        return self.value is None and self.source is not None


@dataclass(frozen=True)
class Dividends:
    """Cash dividends by ex-date, on the same adjustment basis as the bars.

    ``covered_from`` / ``covered_to`` say which dates the source was read
    for. A window outside that span gives an unknown total return. An empty
    ``cash`` with full coverage means "read, none paid"."""
    covered_from: date
    covered_to: date
    cash: Mapping[date, float] = field(default_factory=dict)


@dataclass(frozen=True)
class SeriesMomentum:
    symbol: str
    window: Optional[Window]
    price: PriceReturn
    total: TotalReturn
    context: Dict[str, Optional[float]]   # price basis, context only
    closed_bars: int
    reason: Optional[str] = None

    @property
    def mom_12_1(self) -> Optional[float]:
        return self.price.value


@dataclass(frozen=True)
class Check:
    state: str                      # pass / fail / unknown
    basis: Optional[str]
    stock: Optional[float]
    other: Optional[float]
    reason: Optional[str] = None


@dataclass(frozen=True)
class StockRead:
    symbol: str
    window: Optional[Window]
    mom_12_1: Optional[float]
    price: PriceReturn
    total: TotalReturn
    context: Dict[str, Optional[float]]
    absolute: Check
    relative: Check
    industry_diff: Optional[float]
    industry_basis: Optional[str]
    eligibility_status: Optional[str]
    eligibility_reasons: Tuple[str, ...]
    eligibility_tags: Tuple[str, ...]
    qualifies: bool
    reasons: Tuple[str, ...]


# ---------------------------------------------------------------------------
# Calendar and frames
# ---------------------------------------------------------------------------

def _d(x: Any) -> date:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    if hasattr(x, "to_pydatetime"):
        return x.to_pydatetime().date()
    return datetime.strptime(str(x)[:10], "%Y-%m-%d").date()


def sessions_from(frame: Any, last_closed: Any) -> List[date]:
    """Session calendar from a reference frame (e.g. SPY): its bar dates up
    to and including ``last_closed``."""
    if frame is None or len(frame) == 0:
        return []
    cut = _d(last_closed)
    return [d for d in (_d(i) for i in frame.index) if d <= cut]


def window_of(sessions: Sequence[Any]) -> Optional[Window]:
    s = [_d(x) for x in sessions]
    need = bars_needed()
    if len(s) < need:
        return None
    if any(b <= a for a, b in zip(s, s[1:])):
        raise ValueError("sessions must be strictly ascending")
    return Window(start=s[-need], end=s[-(skip_sessions() + 1)], last=s[-1])


def _closed_closes(frame: Any, last: date) -> List[Tuple[date, float]]:
    out: List[Tuple[date, float]] = []
    for idx, c in zip(frame.index, frame["close"]):
        d = _d(idx)
        if d <= last:
            out.append((d, float(c) if c is not None else float("nan")))
    return out


def _ok(c: Optional[float]) -> bool:
    return c is not None and not math.isnan(c) and c > 0


def _total_return(closes: List[Tuple[date, float]], win: Window,
                  dividends: Optional[Dividends]) -> TotalReturn:
    if dividends is None:
        return TotalReturn(win.start, win.end, None, R_DIVIDENDS_NOT_LOADED)
    if dividends.covered_from > win.start or dividends.covered_to < win.end:
        return TotalReturn(win.start, win.end, None, R_DIVIDENDS_PARTIAL)
    in_win = [(d, c) for d, c in closes if win.start <= d <= win.end]
    bar_dates = {d for d, _ in in_win}
    cash: Dict[date, float] = {}
    for k, v in dividends.cash.items():
        dk = _d(k)
        if not (win.start < dk <= win.end):
            continue
        if v is None or not isinstance(v, (int, float)) or math.isnan(float(v)) or float(v) < 0:
            return TotalReturn(win.start, win.end, None, R_BAD_DIVIDEND)
        if dk not in bar_dates:
            return TotalReturn(win.start, win.end, None, R_DIVIDEND_OFF_BAR)
        cash[dk] = cash.get(dk, 0.0) + float(v)
    growth = 1.0
    counted = 0
    for (_, c0), (d1, c1) in zip(in_win, in_win[1:]):
        if not (_ok(c0) and _ok(c1)):
            return TotalReturn(win.start, win.end, None, R_BAD_CLOSE)
        dv = cash.get(d1, 0.0)
        if dv:
            counted += 1
        growth *= (c1 + dv) / c0
    return TotalReturn(win.start, win.end, growth - 1.0, None, counted)


def series_momentum(symbol: str, frame: Any, sessions: Sequence[Any],
                    dividends: Optional[Dividends] = None) -> SeriesMomentum:
    """12-minus-1 for one series (stock, SPY or ETF) on the given calendar.

    ``frame``: DataFrame indexed by date with a ``close`` column (the
    ``prices.load_prices`` shape). ``sessions``: closed market sessions,
    ascending, the last one being the last closed session."""
    win = window_of(sessions)
    ctx_keys = list(_lookbacks().keys())
    empty_ctx: Dict[str, Optional[float]] = {k: None for k in ctx_keys}

    def none(reason: str, bars: int = 0) -> SeriesMomentum:
        s = win.start if win else None
        e = win.end if win else None
        return SeriesMomentum(symbol, win, PriceReturn(s, e, None, reason),
                              TotalReturn(s, e, None, reason), dict(empty_ctx), bars, reason)

    if win is None:
        return none(R_CALENDAR_SHORT)
    if frame is None or len(frame) == 0:
        return none(R_NO_FRAME)
    closes = _closed_closes(frame, win.last)
    bars = len(closes)
    if bars < bars_needed():
        return none(R_UNDER_BARS, bars)
    if closes[-1][0] != win.last:
        return none(R_STALE, bars)
    by_date = dict(closes)
    if win.start not in by_date or win.end not in by_date:
        return none(R_MISSING_DATE, bars)
    c0, c1 = by_date[win.start], by_date[win.end]
    if not (_ok(c0) and _ok(c1)):
        return none(R_BAD_CLOSE, bars)

    price = PriceReturn(win.start, win.end, c1 / c0 - 1.0)
    total = _total_return(closes, win, dividends)

    s = [_d(x) for x in sessions]
    last_c = by_date[win.last]
    context: Dict[str, Optional[float]] = {}
    for key, n in _lookbacks().items():
        base = by_date.get(s[-(n + 1)]) if len(s) > n else None
        context[key] = (last_c / base - 1.0) if (_ok(base) and _ok(last_c)) else None
    return SeriesMomentum(symbol, win, price, total, context, bars)


# ---------------------------------------------------------------------------
# Comparisons
# ---------------------------------------------------------------------------

def _same_window(*items: Any) -> None:
    pairs = [(getattr(i, "start", None), getattr(i, "end", None)) for i in items if i is not None]
    pairs = [p for p in pairs if p != (None, None)]
    if len(set(pairs)) > 1:
        raise ValueError(f"refused: series on different windows {sorted(set(pairs))}")


def difference(a: Any, b: Any) -> Optional[float]:
    """a - b for two returns of ONE basis on ONE window. A mixed pair
    (price against total return, anything against the bill) is refused."""
    if type(a) is not type(b) or a.basis != b.basis:
        raise TypeError(f"refused: mixed basis {getattr(a, 'basis', a)!r} vs {getattr(b, 'basis', b)!r}")
    if isinstance(a, BillReturn):
        raise TypeError("refused: bill against bill is not a momentum comparison")
    _same_window(a, b)
    if a.value is None or b.value is None:
        return None
    return a.value - b.value


def absolute_check(stock: SeriesMomentum, bill: Optional[BillReturn]) -> Check:
    if bill is not None and not isinstance(bill, BillReturn):
        raise TypeError("refused: the hurdle must be a BillReturn (bill yield accrual)")
    if stock.window is not None and bill is not None:
        if (bill.start, bill.end) != (stock.window.start, stock.window.end):
            raise ValueError("refused: bill window differs from the momentum window")
    if bill is None or bill.value is None:
        return Check(UNKNOWN, None, stock.price.value, None, R_BILL_NOT_LOADED)
    h = bill.value
    if stock.total.value is not None:
        tr = stock.total.value
        return Check(PASS if tr > h else FAIL, BASIS_TOTAL, tr, h, None if tr > h else R_BELOW_BILL)
    pr = stock.price.value
    if pr is None:
        return Check(UNKNOWN, None, None, h, R_NO_MOMENTUM)
    if pr > h:
        return Check(PASS, BASIS_PRICE, pr, h)
    return Check(UNKNOWN, BASIS_PRICE, pr, h, R_PRICE_NOT_ABOVE_BILL)


def _pick_basis(a: SeriesMomentum, b: SeriesMomentum) -> Tuple[Optional[str], Optional[float]]:
    if a.total.value is not None and b.total.value is not None:
        return BASIS_TOTAL, difference(a.total, b.total)
    return BASIS_PRICE, difference(a.price, b.price)


def relative_check(stock: SeriesMomentum, spy: Optional[SeriesMomentum]) -> Check:
    if spy is None or spy.price.value is None or stock.price.value is None:
        return Check(UNKNOWN, None, stock.price.value,
                     spy.price.value if spy is not None else None,
                     R_SPY_MISSING if (spy is None or spy.price.value is None) else R_NO_MOMENTUM)
    basis, diff = _pick_basis(stock, spy)
    src = (stock.total, spy.total) if basis == BASIS_TOTAL else (stock.price, spy.price)
    ok = diff is not None and diff > 0
    return Check(PASS if ok else FAIL, basis, src[0].value, src[1].value, None if ok else R_BELOW_SPY)


def industry_difference(stock: SeriesMomentum,
                        etf: Optional[SeriesMomentum]) -> Tuple[Optional[float], Optional[str]]:
    """Stock minus its industry ETF, one basis. Shown, never a gate."""
    if etf is None or etf.price.value is None or stock.price.value is None:
        return None, None
    basis, diff = _pick_basis(stock, etf)
    return diff, basis


# ---------------------------------------------------------------------------
# Eligibility (WP-A) and the read
# ---------------------------------------------------------------------------

def judge_eligibility(symbol: str, frame: Any, facts: Any, at: Any,
                      judge: Optional[Callable[..., Mapping[str, Any]]] = None) -> Mapping[str, Any]:
    """Call the shared ``sepa.eligibility.judge`` (WP-A), imported here, at
    call time, so this module stays light. ``judge`` may be injected."""
    if judge is None:
        from sepa.eligibility import judge as _judge  # WP-A
        judge = _judge
    return judge(symbol, frame, facts, at)


def read(stock: SeriesMomentum, spy: Optional[SeriesMomentum],
         etf: Optional[SeriesMomentum], bill: Optional[BillReturn],
         eligibility: Optional[Mapping[str, Any]]) -> StockRead:
    """One stock's full momentum read. Refuses series on different windows."""
    _same_window(stock.window, spy.window if spy else None,
                 etf.window if etf else None, bill)
    absolute = absolute_check(stock, bill)
    relative = relative_check(stock, spy)
    ind_diff, ind_basis = industry_difference(stock, etf)

    status = None
    e_reasons: Tuple[str, ...] = ()
    e_tags: Tuple[str, ...] = ()
    if isinstance(eligibility, Mapping):
        status = eligibility.get("status")
        e_reasons = tuple(eligibility.get("reasons") or ())
        e_tags = tuple(eligibility.get("tags") or ())

    reasons: List[str] = []
    if stock.mom_12_1 is None:
        reasons.append(stock.reason or R_NO_MOMENTUM)
    if eligibility is None:
        reasons.append(R_NOT_JUDGED)
    elif status != ELIGIBLE:
        reasons.append(R_NOT_ELIGIBLE)
        reasons.extend(e_reasons)
    if absolute.state != PASS:
        reasons.append(absolute.reason or R_BELOW_BILL)
    if relative.state != PASS:
        reasons.append(relative.reason or R_BELOW_SPY)

    return StockRead(
        symbol=stock.symbol, window=stock.window, mom_12_1=stock.mom_12_1,
        price=stock.price, total=stock.total, context=dict(stock.context),
        absolute=absolute, relative=relative,
        industry_diff=ind_diff, industry_basis=ind_basis,
        eligibility_status=status, eligibility_reasons=e_reasons, eligibility_tags=e_tags,
        qualifies=not reasons, reasons=tuple(dict.fromkeys(reasons)),
    )


def rank(reads: Sequence[StockRead]) -> Dict[str, List[Any]]:
    """Qualifying reads ordered by ``mom_12_1`` (then symbol). One number, no
    blend, no cap, never padded. The rest are kept with their reasons."""
    ok = [r for r in reads if r.qualifies and r.mom_12_1 is not None]
    ok.sort(key=lambda r: (-r.mom_12_1, r.symbol))
    ranked = [(i + 1, r) for i, r in enumerate(ok)]
    held = {id(r) for r in ok}
    rest = sorted((r for r in reads if id(r) not in held), key=lambda r: r.symbol)
    return {"ranked": ranked, "not_ranked": rest}
