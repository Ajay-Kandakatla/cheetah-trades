"""Antonacci industry channel engine (spec antonacci 2026-12-24 §1, WP-D). PURE: closed daily bars in, states out.
No fetch, no clock, no Mongo, no write.

THE RULE, as printed (Zarattini & Antonacci, "A Century of Profitable Industry Trends"; HIS ANSWER 3: "exactly
replicate paper's close-based Donchian and EMA +/- 2.8 x mean absolute daily close changes"):

    KeltnerUp(t)   = EMA(close, 20) + 1.4 x 2 x mean(|close change|, last 20)      Eq 3, p7
    DonchianUp(t)  = max(close[t-19 .. t])      closes, day t included             Eq 5, p8
    UpperBand(t)   = min(DonchianUp(t), KeltnerUp(t))                              Eq 7, p8
    ENTER on t     : close(t) >= UpperBand(t-1)                                    p8
    KeltnerDown(t) = EMA(close, 40) - 1.4 x 2 x mean(|close change|, last 40)      Eq 4, p7
    DonchianDown(t)= min(close[t-39 .. t])                                         Eq 6, p8
    LowerBand(t)   = max(DonchianDown(t), KeltnerDown(t))                          Eq 11, p9
    Stop(t+1)      = max(Stop(t), LowerBand(t)), never lowered                     Eq 12, p10
    EXIT on t      : close(t) < Stop(t)                                            p10, p14
    Long only (p8). Volatility = 14-day volatility of daily returns (p8-9), shown, never a gate.

The p9 prose and Eq 12 disagree on which day's lower band applies; Eq 12 (day t, the same one-day lag as the entry)
is followed (spec §1.3). True ATR is NOT the rule: `bands_true_atr` is a separately labelled research variant.
Its ATR is the SIMPLE MEAN of the true range over n rows, not Wilder's smoothing. In that variant:
  * a band whose true-range window is incomplete (an open, high, low or close missing or impossible on any row of the
    window, or the window's first row has no valid previous close) is UNKNOWN (None): it fires no entry and moves no
    stop, and the paper close-change width is never put in its place (review R1, 2026-12-25);
  * an entry needs a KNOWN stop. The first stop is the entry day's LowerBand; when that is unknown the entry is
    REFUSED: no event, not in trend, one row in the separate `refused` list (2026-12-25).

GAPS THE PAPER LEAVES (OURS, spec §1.3, fixed once):
  * EMA alpha = 2/(n+1), seeded with the first close on file.
  * No signal in the first WARMUP_BARS (252) bars of a series without a seed.
  * First stop = LowerBand of the entry day, in force from the next bar; no exit check on the entry day.
  * "Below" is strict. Re-entry on any later close (never on the exit bar itself).
  * Windows count BARS. A session with no bar gives no signal and no exit check; a window holding a missing session
    is flagged `gappy`. A live ETF with a missing session in its last 40 is `stale`, never `active`.
  * Fill = the next executable session's OPEN after the signal close, never the signal close.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

# ── paper constants (one place) ────────────────────────────────────────────────────────────────────────────────
ENTRY_N = 20            # p7: Keltner upper n, Donchian upper n
EXIT_N = 40             # p7: Keltner lower n, Donchian lower n
K_MULT = 2.0            # p7: k
ATR_PROXY = 1.4         # Eq 3-4, p7: long-run ATR / mean |close change|
BAND_MULT = ATR_PROXY * K_MULT      # 2.8, HIS ANSWER 3
VOL_N = 14              # p8-9: 14-day volatility of daily returns
PAPER_ETFS = tuple("XLF XLK XLE XLV XLI XBI XLU XLP XLY KRE XLB XLC XRT XOP XLRE XHB KBE XME KIE XSD XAR XES KCE "
                   "XNTK XHE XSW XPH XTN XHS XITK XTL".split())     # p23-24, the paper's 31 ETFs

# ── OURS (spec §1.3) ───────────────────────────────────────────────────────────────────────────────────────────
WARMUP_BARS = 252       # spec §1.3: no signal in the first 252 sessions of an unseeded series
WINDOW_CLOSES = EXIT_N + 1      # 41 closes carry every band forward (40 changes)

FORM_PAPER = "paper_close_change"
FORM_TRUE_ATR = "true_atr_research"     # HIS ANSWER 3: "true ATR only separately labeled research variant"

BASIS_PRICE = "price"
BASIS_TOTAL_RETURN = "total_return"
BASES = (BASIS_PRICE, BASIS_TOTAL_RETURN)
RULES_VERSION = {BASIS_PRICE: "zarattini-antonacci-channel/1/price",
                 BASIS_TOTAL_RETURN: "zarattini-antonacci-channel/1/total_return"}   # spec §1.4: basis is versioned

ACTIVE, INACTIVE, STALE, NO_HISTORY, NO_ETF = "active", "inactive", "stale", "no_history", "no_etf"
STATES = (ACTIVE, INACTIVE, STALE, NO_HISTORY, NO_ETF)
QUALIFYING_STATES = (ACTIVE,)           # spec §1.4: only `active` qualifies

SEED_MISMATCH = "seed does not match prices"
SEED_NO_OVERLAP = "seed does not match prices: no overlapping bar"
CENT = 0.005            # spec §1.4 "equal to the cent": half a cent either way

ENTRY, EXIT = "entry", "exit"
REFUSED_NO_STOP = "stop_not_known"      # research form only: the entry day's lower band (the first stop) is unknown


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _day(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if hasattr(d, "date") and callable(getattr(d, "date")):        # pandas Timestamp
        return d.date()
    return date.fromisoformat(str(d)[:10])


def rules_version(basis: str) -> str:
    if basis not in RULES_VERSION:
        raise ValueError(f"unknown basis {basis!r}")
    return RULES_VERSION[basis]


def _bands_from(ema20: float, ema40: float, closes: Sequence[float], width20: Optional[float] = None,
                width40: Optional[float] = None, *, atr: bool = False) -> dict:
    """Bands at the last close of `closes` (oldest first). Paper form unless `atr` (the research variant), where
    `width20` / `width40` are the true-ATR widths and None means UNKNOWN: that Keltner line and its band stay None,
    never the paper close-change width (review R1)."""
    out = {"ema20": ema20, "ema40": ema40, "keltner_up": None, "donchian_up": None, "upper": None,
           "keltner_dn": None, "donchian_dn": None, "lower": None}
    n = len(closes)
    if atr:
        if n >= ENTRY_N:
            out["donchian_up"] = max(closes[-ENTRY_N:])
            if width20 is not None:
                out["keltner_up"] = ema20 + width20
                out["upper"] = min(out["donchian_up"], out["keltner_up"])
        if n >= EXIT_N:
            out["donchian_dn"] = min(closes[-EXIT_N:])
            if width40 is not None:
                out["keltner_dn"] = ema40 - width40
                out["lower"] = max(out["donchian_dn"], out["keltner_dn"])
        return out
    if n >= ENTRY_N + 1:
        if width20 is None:
            w = closes[-(ENTRY_N + 1):]
            width20 = BAND_MULT * sum(abs(w[i] - w[i - 1]) for i in range(1, len(w))) / ENTRY_N
    if n >= ENTRY_N and width20 is not None:
        out["keltner_up"] = ema20 + width20
        out["donchian_up"] = max(closes[-ENTRY_N:])
        out["upper"] = min(out["donchian_up"], out["keltner_up"])
    if n >= EXIT_N + 1:
        if width40 is None:
            w = closes[-(EXIT_N + 1):]
            width40 = BAND_MULT * sum(abs(w[i] - w[i - 1]) for i in range(1, len(w))) / EXIT_N
    if n >= EXIT_N and width40 is not None:
        out["keltner_dn"] = ema40 - width40
        out["donchian_dn"] = min(closes[-EXIT_N:])
        out["lower"] = max(out["donchian_dn"], out["keltner_dn"])
    return out


def vol_14(closes: Sequence[float]) -> Optional[float]:
    """Sample std (ddof 1, OURS: the paper does not print it) of the last VOL_N daily close returns, a daily
    fraction. Display only (p8-9 uses it for sizing, which is shown nowhere)."""
    c = [x for x in closes if _fin(x) is not None]
    if len(c) < VOL_N + 1:
        return None
    w = c[-(VOL_N + 1):]
    r = [w[i] / w[i - 1] - 1.0 for i in range(1, len(w)) if w[i - 1] > 0]
    if len(r) < VOL_N:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))


# ── the core: one bar at a time, for a full run and for a roll from a seed alike ───────────────────────────────
def _new_state() -> dict:
    return {"ema20": None, "ema40": None, "closes": [], "dates": [], "bars_seen": 0, "in_trend": False,
            "entry_date": None, "entry_bar": None, "stop": None, "bands": None, "seeded": False}


def _step(st: dict, d: date, close: float, *, warmup: int, widths=None) -> Optional[dict]:
    """Process one closed bar. Returns the event it produced (or None). Uses the PREVIOUS bar's bands for the
    decision (Eq 7/12 lag), then updates the EMAs, the window and the bands with this close.
    Research form (`widths` given): an entry whose own day's lower band is unknown has no stop, so it is undone and
    noted in `st["refusal"]` instead of returned."""
    prev = st["bands"]
    ev = None
    stop_today = None
    if st["in_trend"]:
        lo = prev.get("lower") if prev else None
        cand = [x for x in (st["stop"], lo) if x is not None]
        stop_today = max(cand) if cand else None                      # Eq 12: never lowered
        st["stop"] = stop_today
        if stop_today is not None and close < stop_today:             # strict "below"
            ev = {"kind": EXIT, "date": d, "close": close, "level": stop_today}
            st["in_trend"], st["entry_date"], st["entry_bar"], st["stop"] = False, None, None, None
    elif st["bars_seen"] >= warmup and prev and prev.get("upper") is not None and close >= prev["upper"]:
        ev = {"kind": ENTRY, "date": d, "close": close, "level": prev["upper"]}
        st["in_trend"], st["entry_date"], st["entry_bar"], st["stop"] = True, d, st["bars_seen"], None
    a20, a40 = 2.0 / (ENTRY_N + 1), 2.0 / (EXIT_N + 1)
    st["ema20"] = close if st["ema20"] is None else st["ema20"] + a20 * (close - st["ema20"])
    st["ema40"] = close if st["ema40"] is None else st["ema40"] + a40 * (close - st["ema40"])
    st["closes"].append(close)
    st["dates"].append(d)
    if len(st["closes"]) > WINDOW_CLOSES:
        del st["closes"][0]
        del st["dates"][0]
    w20 = w40 = None
    if widths is not None:
        w20, w40 = widths
    st["bands"] = _bands_from(st["ema20"], st["ema40"], st["closes"], w20, w40, atr=widths is not None)
    if widths is not None:
        st["refusal"] = None
        if ev is not None and ev["kind"] == ENTRY and st["bands"]["lower"] is None:
            st["refusal"] = {"date": d, "close": close, "level": ev["level"], "reason": REFUSED_NO_STOP}
            st["in_trend"], st["entry_date"], st["entry_bar"], st["stop"] = False, None, None, None
            ev = None
    st["bars_seen"] += 1
    st["stop_today"] = stop_today
    return ev


def _missing_in(dates: Sequence[date], sessions: Optional[Sequence[date]]) -> Optional[List[date]]:
    """Expected sessions with no bar between the first and last of `dates` (inclusive). None = calendar does not
    cover the span (unknown, never "clean")."""
    if sessions is None or not dates:
        return None
    lo, hi = dates[0], dates[-1]
    ss = sorted(sessions)
    if not ss or ss[0] > lo or ss[-1] < hi:
        return None
    have = set(dates)
    return [s for s in ss if lo <= s <= hi and s not in have]


def run(frame, *, warmup: int = WARMUP_BARS, sessions: Optional[Iterable] = None, seed_state: Optional[dict] = None,
        form: str = FORM_PAPER) -> dict:
    """Walk the rule over closed daily bars.

    `frame`: a pandas DataFrame indexed by day with `close` (and `open` for fills; `high`/`low` only for the ATR
    research form). Highs and lows never enter the paper form. `sessions`: expected market days (for `gappy`).
    `seed_state`: a reconciled seed (see `reconcile_seed`); bars on or before its date are skipped.
    Returns {events, state, bars, seeded, form, first_signal_bar_date}; the research form adds `refused`, the
    entries it did not take because the stop was not known. A refusal is never in `events`."""
    if form not in (FORM_PAPER, FORM_TRUE_ATR):
        raise ValueError(f"unknown form {form!r}")
    if form == FORM_TRUE_ATR and seed_state is not None:
        raise ValueError("the true-ATR research form has no seed")
    ss = sorted({_day(s) for s in sessions}) if sessions is not None else None
    days = [_day(x) for x in frame.index]
    closes = [_fin(x) for x in frame["close"].tolist()]
    opens = [_fin(x) for x in frame["open"].tolist()] if "open" in frame.columns else [None] * len(days)
    widths = None
    if form == FORM_TRUE_ATR:
        widths = _atr_widths(frame)
        clean = _clean_ohlc(frame)                    # an impossible price is a missing price, here only
        opens, closes = [r[0] for r in clean], [r[3] for r in clean]

    st = _new_state()
    start = 0
    if seed_state is not None:
        st = _state_from_seed(seed_state)
        sd = _day(seed_state["seed_date"])
        while start < len(days) and days[start] <= sd:
            start += 1
    events: List[dict] = []
    refused: List[dict] = []
    first_signal = None
    bar_rows: List[dict] = []
    for i in range(start, len(days)):
        c = closes[i]
        if c is None:
            continue                                  # no close = no bar: no signal, no exit check
        if first_signal is None and st["bars_seen"] >= warmup:
            first_signal = days[i]
        ev = _step(st, days[i], c, warmup=warmup, widths=(widths[i] if widths is not None else None))
        if st.get("refusal"):
            refused.append(st["refusal"])
        win = st["dates"][-EXIT_N:]
        miss = _missing_in(win, ss)
        if ev is not None:
            ev["bar"] = i
            ev["gappy"] = None if miss is None else bool(miss)
            ev["on_or_before"] = bool(ev["kind"] == ENTRY and not st["seeded"] and days[i] == first_signal)
            events.append(ev)
        bar_rows.append({"date": days[i], "close": c, "in_trend": st["in_trend"], "stop": st.get("stop_today"),
                         **st["bands"]})
    for ev in events:                                  # fill = next executable session's open, never the close
        ev["fill_date"], ev["fill_open"] = None, None
        for j in range(ev["bar"] + 1, len(days)):
            if opens[j] is not None and closes[j] is not None:
                ev["fill_date"], ev["fill_open"] = days[j], opens[j]
                break
        ev["fill_pending"] = ev["fill_date"] is None
    out = {"events": events, "state": st, "bars": bar_rows, "seeded": st["seeded"], "form": form,
           "first_signal_bar_date": first_signal}
    if form == FORM_TRUE_ATR:
        out["refused"] = refused
    return out


def _clean_ohlc(frame) -> List[tuple]:
    """RESEARCH VARIANT ONLY. One (open, high, low, close) per frame row, with None for every price that is missing
    or impossible: not finite, <= 0, or an open / close outside the row's own [low, high] by more than CENT. A row
    whose high is below its low says nothing reliable: all four are None."""
    for col in ("open", "high", "low", "close"):
        if col not in frame.columns:
            raise ValueError("the true-ATR research form needs open, high, low and close")

    def price(x):
        v = _fin(x)
        return v if v is not None and v > 0 else None

    rows: List[tuple] = []
    for raw in zip(*(frame[col].tolist() for col in ("open", "high", "low", "close"))):
        o, h, lo, c = (price(x) for x in raw)
        if h is not None and lo is not None and h < lo:
            rows.append((None, None, None, None))
            continue

        def inside(x):
            bad = x is None or (h is not None and x > h + CENT) or (lo is not None and x < lo - CENT)
            return None if bad else x
        rows.append((inside(o), h, lo, inside(c)))
    return rows


def _true_ranges(rows: Sequence[tuple]) -> List[Optional[float]]:
    """max(high - low, |high - previous close|, |low - previous close|) per `_clean_ohlc` row. None (UNKNOWN) unless
    the row is whole AND the previous row has a valid close."""
    tr: List[Optional[float]] = []
    for i, (o, h, lo, c) in enumerate(rows):
        pc = rows[i - 1][3] if i else None
        if None in (o, h, lo, c, pc):
            tr.append(None)
        else:
            tr.append(max(h, pc) - min(lo, pc))
    return tr


def _atr_widths(frame) -> List[Optional[tuple]]:
    """RESEARCH VARIANT ONLY (HIS ANSWER 3): k x SIMPLE MEAN of the true range over n (not Wilder's smoothing), in
    place of 1.4 x k x mean |close change|. Never the served rule. Returns one (width20, width40) per frame row; a
    width is None (UNKNOWN) unless all n rows of its window have a known true range (review R1: no high-low stand-in
    for a missing previous close, no paper width for a missing or impossible price)."""
    tr = _true_ranges(_clean_ohlc(frame))
    out: List[Optional[tuple]] = []
    for i in range(len(tr)):
        def w(n):
            seg = tr[i - n + 1:i + 1] if i - n + 1 >= 0 else []
            if len(seg) < n or any(x is None for x in seg):
                return None
            return K_MULT * sum(seg) / n
        out.append((w(ENTRY_N), w(EXIT_N)))
    return out


def bands_true_atr(frame, **kw) -> dict:
    """The labelled research variant: same rule, true ATR widths. Its result carries `form = true_atr_research`."""
    return run(frame, form=FORM_TRUE_ATR, **kw)


# ── seeds (spec §1.4) ──────────────────────────────────────────────────────────────────────────────────────────
def seed_from_run(symbol: str, result: dict, *, basis: str = BASIS_PRICE, source_hashes: Optional[dict] = None
                  ) -> dict:
    """The seed row of one ETF at its last processed bar: state, entry date, stop, both EMAs, the last 41 closes,
    the seed's own date and close, basis, rules_version, source hashes."""
    st = result["state"]
    if result["form"] != FORM_PAPER:
        raise ValueError("only the paper form is seeded")
    if not st["dates"]:
        raise ValueError(f"{symbol}: no bars to seed from")
    on_or_before = any(e["kind"] == ENTRY and e["on_or_before"] and e["date"] == st["entry_date"]
                       for e in result["events"])
    return {"symbol": symbol, "seed_date": st["dates"][-1].isoformat(), "seed_close": st["closes"][-1],
            "state": ACTIVE if st["in_trend"] else INACTIVE,
            "entry_date": st["entry_date"].isoformat() if st["entry_date"] else None,
            "entry_on_or_before": bool(on_or_before),
            "stop": st["stop"], "ema20": st["ema20"], "ema40": st["ema40"],
            "closes": [[d.isoformat(), c] for d, c in zip(st["dates"], st["closes"])],
            "bars_seen": st["bars_seen"], "basis": basis, "rules_version": rules_version(basis),
            "source_hashes": dict(source_hashes or {})}


def _state_from_seed(seed: dict) -> dict:
    st = _new_state()
    st["ema20"], st["ema40"] = float(seed["ema20"]), float(seed["ema40"])
    st["dates"] = [_day(d) for d, _ in seed["closes"]]
    st["closes"] = [float(c) for _, c in seed["closes"]]
    st["bars_seen"] = max(int(seed.get("bars_seen") or 0), WARMUP_BARS)
    st["in_trend"] = seed["state"] == ACTIVE
    st["entry_date"] = _day(seed["entry_date"]) if seed.get("entry_date") else None
    st["stop"] = _fin(seed.get("stop"))
    st["seeded"] = True
    st["entry_on_or_before"] = bool(seed.get("entry_on_or_before"))
    st["bands"] = _bands_from(st["ema20"], st["ema40"], st["closes"])
    return st


def _split_multiplier(splits: Optional[Iterable[dict]], after: date, upto: date) -> float:
    """Price multiplier a back-adjusted history applies to bars before each split executed in (after, upto]:
    split_from / split_to (Massive's split rows; AAPL 1->4 = x0.25)."""
    m = 1.0
    for s in splits or []:
        try:
            ex = _day(s["execution_date"])
            f, t = float(s["split_from"]), float(s["split_to"])
        except (KeyError, TypeError, ValueError):
            continue
        if f > 0 and t > 0 and after < ex <= upto:
            m *= f / t
    return m


def reconcile_seed(seed: dict, frame, *, splits: Optional[Iterable[dict]] = None) -> dict:
    """Compare the seed's stored closes with the same dates in the live bars (spec §1.4).
    equal to the cent -> as is; all moved by the one ratio the splits on file explain -> stop, EMAs and closes
    multiplied by it; anything else, or no overlapping bar -> refused.
    Returns {ok, seed (rescaled copy or None), ratio, reason}."""
    live = {}
    for d, c in zip(frame.index, frame["close"].tolist()):
        v = _fin(c)
        if v is not None:
            live[_day(d)] = v
    pairs = [(_day(d), float(c)) for d, c in seed.get("closes") or []]
    overlap = [(d, c, live[d]) for d, c in pairs if d in live]
    if not overlap:
        return {"ok": False, "seed": None, "ratio": None, "reason": SEED_NO_OVERLAP}
    if all(abs(lv - sc) <= CENT for _, sc, lv in overlap):
        return {"ok": True, "seed": dict(seed), "ratio": 1.0, "reason": "seed equals prices"}
    if not live:
        return {"ok": False, "seed": None, "ratio": None, "reason": SEED_MISMATCH}
    m = _split_multiplier(splits, _day(seed["seed_date"]), max(live))
    if m != 1.0 and all(abs(lv - sc * m) <= CENT for _, sc, lv in overlap):
        s2 = dict(seed)
        s2["closes"] = [[d, float(c) * m] for d, c in seed["closes"]]
        s2["seed_close"] = float(seed["seed_close"]) * m
        s2["ema20"], s2["ema40"] = float(seed["ema20"]) * m, float(seed["ema40"]) * m
        s2["stop"] = None if seed.get("stop") is None else float(seed["stop"]) * m
        s2["rescaled_by"] = m
        return {"ok": True, "seed": s2, "ratio": m, "reason": "rescaled by a split on file"}
    return {"ok": False, "seed": None, "ratio": None, "reason": SEED_MISMATCH}


def load_seed_file(path) -> dict:
    """{SYM: seed row} from a seed file; refuses a row whose rules_version does not match its basis."""
    doc = json.loads(Path(path).read_text())
    out = {}
    for sym, row in (doc.get("etfs") or {}).items():
        if row.get("rules_version") != RULES_VERSION.get(row.get("basis")):
            raise ValueError(f"{sym}: rules_version does not match basis")
        out[sym.upper()] = row
    return out


# ── the live state of one ETF ──────────────────────────────────────────────────────────────────────────────────
def _r(x, k=4):
    return None if x is None else round(float(x), k)


def live_state(symbol: Optional[str], frame, *, sessions: Optional[Iterable], seed: Optional[dict] = None,
               splits: Optional[Iterable[dict]] = None, basis: str = BASIS_PRICE) -> dict:
    """The served state of one ETF on CLOSED bars (`sepa/short_term/bars.py` `load` + `closed` upstream).

    `sessions`: the expected market days ending at the evaluation day (at least the last 40). Without them the
    state cannot be proven fresh and reads `stale`. States: active / inactive / stale / no_history / no_etf."""
    rv = rules_version(basis)
    base = {"symbol": symbol, "state": None, "reason": None, "basis": basis, "rules_version": rv,
            "form": FORM_PAPER, "seeded": False, "as_of": None, "close": None, "entry_date": None,
            "entry_on_or_before": None, "stop_next_session": None, "upper_band": None, "lower_band": None,
            "keltner_up": None, "donchian_up": None, "keltner_dn": None, "donchian_dn": None,
            "vol_14": None, "gappy_last_40": None, "last_event": None}
    if not symbol:
        return {**base, "state": NO_ETF, "reason": "no industry ETF"}
    if frame is None or len(frame) == 0:
        return {**base, "state": NO_HISTORY, "reason": "no bars on file"}
    ss = sorted({_day(s) for s in sessions}) if sessions else []
    # a row whose close is null / NaN / inf is NOT a bar: freshness, as_of and the bar count read finite closes only
    days = [_day(x) for x, c in zip(frame.index, frame["close"].tolist()) if _fin(c) is not None]
    if not days:
        return {**base, "state": NO_HISTORY, "reason": "no bars on file"}
    base["as_of"] = days[-1].isoformat()
    seed_used = None
    if seed is not None:
        rec = reconcile_seed(seed, frame, splits=splits)
        if not rec["ok"]:
            return {**base, "state": STALE, "reason": rec["reason"]}
        seed_used = rec["seed"]
        if (seed_used.get("basis") or BASIS_PRICE) != basis:
            return {**base, "state": STALE, "reason": "seed basis differs from the served basis"}
    elif len(days) <= WARMUP_BARS:
        return {**base, "state": NO_HISTORY, "reason": f"fewer than {WARMUP_BARS + 1} bars and no seed"}
    res = run(frame, sessions=ss or None, seed_state=seed_used)
    st = res["state"]
    b = st["bands"] or {}
    nxt = None
    if st["in_trend"]:
        cand = [x for x in (st["stop"], b.get("lower")) if x is not None]
        nxt = max(cand) if cand else None
    entry_oob = None
    if st["in_trend"]:
        if seed_used is not None and st["entry_date"] == _day(seed_used["entry_date"] or "1900-01-01"):
            entry_oob = bool(seed_used.get("entry_on_or_before"))
        else:
            entry_oob = any(e["kind"] == ENTRY and e["on_or_before"] and e["date"] == st["entry_date"]
                            for e in res["events"])
    last_ev = res["events"][-1] if res["events"] else None
    out = {**base, "seeded": res["seeded"], "close": _r(st["closes"][-1] if st["closes"] else None),
           "entry_date": st["entry_date"].isoformat() if st["entry_date"] else None,
           "entry_on_or_before": entry_oob, "stop_next_session": _r(nxt),
           "upper_band": _r(b.get("upper")), "lower_band": _r(b.get("lower")),
           "keltner_up": _r(b.get("keltner_up")), "donchian_up": _r(b.get("donchian_up")),
           "keltner_dn": _r(b.get("keltner_dn")), "donchian_dn": _r(b.get("donchian_dn")),
           "vol_14": _r(vol_14(st["closes"]), 6),
           "last_event": None if last_ev is None else {
               "kind": last_ev["kind"], "date": last_ev["date"].isoformat(),
               "fill_date": last_ev["fill_date"].isoformat() if last_ev["fill_date"] else None,
               "fill_open": last_ev["fill_open"], "gappy": last_ev["gappy"]}}
    # freshness: a stale ETF is never active (spec §1.3)
    if not ss:
        return {**out, "state": STALE, "reason": "market calendar not given: freshness cannot be proven"}
    if days[-1] < ss[-1]:
        return {**out, "state": STALE, "reason": f"last bar {days[-1].isoformat()} is older than the session "
                                                 f"of {ss[-1].isoformat()}"}
    last40 = [s for s in ss if s <= days[-1]][-EXIT_N:]
    have = set(days)
    miss = [s for s in last40 if s not in have]
    out["gappy_last_40"] = bool(miss)
    if len(last40) < EXIT_N:
        return {**out, "state": STALE, "reason": "market calendar shorter than the last 40 sessions"}
    if miss:
        return {**out, "state": STALE, "reason": "missing session(s) in the last 40: "
                                                 + ", ".join(d.isoformat() for d in miss[:5])}
    if res["first_signal_bar_date"] is None and not res["seeded"]:
        return {**out, "state": NO_HISTORY, "reason": f"fewer than {WARMUP_BARS + 1} bars and no seed"}
    return {**out, "state": ACTIVE if st["in_trend"] else INACTIVE}


def qualifies(state: dict) -> bool:
    return bool(state) and state.get("state") in QUALIFYING_STATES


# ── industry -> ETF map (spec §1.5, HIS ANSWERS: closest fund only after holdings verification) ─────────────────
MAP_PATH = Path(__file__).with_name("industry_map.json")
HOLDINGS_VERIFIED = "verified"
HOLDINGS_UNVERIFIED = "unverified"
MAP_FIELDS = ("label", "etf", "alternative", "in_paper", "holdings", "note", "reviewed_at")


def _sector_spdrs() -> set:
    from rotation.tracker import SECTOR_ETF                 # house list, never retyped
    return set(SECTOR_ETF.values())


def load_industry_map(path=None) -> Dict[str, dict]:
    """{label: row}. Refuses (ValueError) a malformed row, a duplicate label, a sector SPDR as an industry
    stand-in, an `in_paper` flag that disagrees with PAPER_ETFS, or a `verified` row with no review date."""
    doc = json.loads(Path(path or MAP_PATH).read_text())
    spdr = _sector_spdrs()
    out: Dict[str, dict] = {}
    for row in doc.get("rows") or []:
        missing = [f for f in MAP_FIELDS if f not in row]
        if missing:
            raise ValueError(f"map row {row.get('label')!r} lacks {missing}")
        lab = row["label"]
        if lab in out:
            raise ValueError(f"duplicate map label {lab!r}")
        etf = row["etf"]
        for f in (etf, row["alternative"]):
            if f and f.upper() in spdr:
                raise ValueError(f"{lab}: sector SPDR {f} is never an industry stand-in")
        if etf and bool(row["in_paper"]) != (etf.upper() in PAPER_ETFS):
            raise ValueError(f"{lab}: in_paper disagrees with the paper's ETF list")
        if row["holdings"] not in (HOLDINGS_VERIFIED, HOLDINGS_UNVERIFIED):
            raise ValueError(f"{lab}: holdings must be verified or unverified")
        if row["holdings"] == HOLDINGS_VERIFIED and not (etf and row["reviewed_at"]):
            raise ValueError(f"{lab}: a verified row needs an ETF and a review date")
        out[lab] = dict(row)
    return out


def industry_etf(label: Optional[str], imap: Dict[str, dict]) -> dict:
    """{label, etf, holdings, usable, reason}. No synthetic substitution: an unlisted label, a row with no ETF, or a
    row whose holdings are not verified is not usable."""
    row = imap.get(label or "")
    if not row or not row.get("etf"):
        return {"label": label, "etf": None, "holdings": None, "usable": False, "reason": "no industry ETF"}
    if row["holdings"] != HOLDINGS_VERIFIED:
        return {"label": label, "etf": row["etf"], "holdings": row["holdings"], "usable": False,
                "reason": "fund holdings not verified"}
    return {"label": label, "etf": row["etf"], "holdings": row["holdings"], "usable": True, "reason": None}


def industry_qualifies(label: Optional[str], imap: Dict[str, dict], etf_states: Dict[str, dict]) -> dict:
    """{qualified, label, etf, state, reason}: only a usable map row whose ETF is `active`."""
    m = industry_etf(label, imap)
    if not m["usable"]:
        st = NO_ETF if m["etf"] is None else None
        return {"qualified": False, "label": label, "etf": m["etf"], "state": st, "reason": m["reason"]}
    s = etf_states.get(m["etf"]) or {}
    state = s.get("state") or NO_HISTORY
    return {"qualified": state in QUALIFYING_STATES, "label": label, "etf": m["etf"], "state": state,
            "reason": None if state in QUALIFYING_STATES else (s.get("reason") or f"industry ETF {state}")}


__all__ = ["ENTRY_N", "EXIT_N", "K_MULT", "ATR_PROXY", "BAND_MULT", "VOL_N", "PAPER_ETFS", "WARMUP_BARS",
           "FORM_PAPER", "FORM_TRUE_ATR", "REFUSED_NO_STOP", "BASIS_PRICE", "BASIS_TOTAL_RETURN",
           "RULES_VERSION", "STATES",
           "ACTIVE", "INACTIVE", "STALE", "NO_HISTORY", "NO_ETF", "run", "bands_true_atr", "vol_14",
           "seed_from_run", "reconcile_seed", "load_seed_file", "live_state", "qualifies", "load_industry_map",
           "industry_etf", "industry_qualifies", "rules_version"]
