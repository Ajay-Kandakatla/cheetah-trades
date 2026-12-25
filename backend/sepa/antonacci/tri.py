"""Total-return index for the channel engine (spec antonacci 2026-12-24 §1.3, §2.3; WP-D). PURE.

    T(t) = T(t-1) x (close(t) + dividend(t)) / close(t-1)        dividend(t) = cash paid with ex-date t

Bands are computed on T, then multiplied by close(t) / T(t) so a card shows today's dollars. Until dividends are
approved and loaded (HC-3, D3) the served basis is "price" and every level says so: `channel.BASIS_PRICE`.

Rules here (spec §2.3 "Dividend traps"):
  * dividends must be on the same split basis as the closes; reconciling old cash amounts is the fetcher's job
    (WP-F), never guessed here;
  * a non-USD amount is dropped and counted;
  * a dividend whose ex-date falls INSIDE the bars on file but on a day with no bar is NOT applied: it is counted as
    unplaced and the index is `complete=False` (a caller must not serve an incomplete index as total return);
  * an ex-date on or before the first bar, or after the last bar, is outside the index: T(first bar) already sits
    after it, and a declared future dividend has no close yet. It is counted (`out_of_range`) and changes nothing;
  * rows come as the fetcher (WP-F, `antonacci_fetch.dividend_rows`) stores them, `ex_dividend_date` and
    `cash_amount`, or as `ex_date` and `amount`; a row with neither is `malformed` (complete=False), never
    miscounted as non-USD;
  * `anchor=(day, value)` pins T(day) = value, so a total-return seed (whose closes are T) still reconciles once
    the rolling cache no longer starts where the seed's history started. The anchor day must be a bar on file;
  * a special dividend counts like any other and is FLAGGED when over SPECIAL_DIV_FLAG of the prior close
    (OURS, spec §2.3, a flag only, it gates nothing).
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Iterable, List, Optional

from sepa.antonacci.channel import BASIS_TOTAL_RETURN

SPECIAL_DIV_FLAG = 0.10     # spec §2.3: OURS, a flag only
USD = "USD"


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
    return date.fromisoformat(str(d)[:10])


def normalise_dividend(dv: dict) -> dict:
    """One dividend row in this module's names: {ex_date, amount, currency}. Reads the fetcher's v3 names
    (`ex_dividend_date`, `cash_amount`) or this module's; when both spellings are present they must agree."""
    ex = dv.get("ex_date")
    ex2 = dv.get("ex_dividend_date")
    amt, amt2 = dv.get("amount"), dv.get("cash_amount")
    if ex is not None and ex2 is not None and str(ex)[:10] != str(ex2)[:10]:
        ex = None                                       # two disagreeing ex-dates: malformed
        ex2 = None
    if amt is not None and amt2 is not None and _fin(amt) != _fin(amt2):
        amt = None
        amt2 = None
    return {"ex_date": ex if ex is not None else ex2, "amount": amt if amt is not None else amt2,
            "currency": dv.get("currency")}


def seed_anchor(seed: Optional[dict], frame) -> Optional[tuple]:
    """(day, T) to pin a total-return index to a total-return seed: the newest of the seed's stored closes whose day
    is a bar on file. None for a price seed, no seed, or no overlap (the seed then refuses on its own)."""
    if not seed or seed.get("basis") != BASIS_TOTAL_RETURN:
        return None
    have = {_day(d) for d, c in zip(frame.index, frame["close"].tolist()) if _fin(c) is not None}
    for d, v in reversed(seed.get("closes") or []):
        if _day(d) in have and _fin(v) is not None:
            return (_day(d), float(v))
    return None


def total_return_index(frame, dividends: Optional[Iterable[dict]], anchor: Optional[tuple] = None) -> dict:
    """{frame, complete, dropped_non_usd, malformed, unplaced, out_of_range, specials, applied, anchored}.

    `frame`: closed daily bars (index = day, `close`, optional `open`). `dividends`: rows with an ex-date, a cash
    amount and `currency` (missing currency = refused as non-USD: unknown is never assumed). The returned frame is a
    copy whose `close` is T, whose `price_close` / `price_open` keep the printed close / open; T starts at the first
    close, or is scaled so T(anchor day) = anchor value. An anchor day with no bar raises ValueError."""
    import pandas as pd
    days = [_day(x) for x in frame.index]
    closes = [_fin(x) for x in frame["close"].tolist()]
    pos = {d: i for i, d in enumerate(days) if closes[i] is not None}
    first = min(pos) if pos else None
    last = max(pos) if pos else None
    per_day = {}
    dropped, malformed, unplaced, out_of_range, specials, applied = 0, 0, [], [], [], 0
    for raw in dividends or []:
        dv = normalise_dividend(raw or {})
        amt = _fin(dv.get("amount"))
        if dv.get("ex_date") is None or amt is None or amt < 0:
            malformed += 1
            continue
        try:
            ex = _day(dv.get("ex_date"))
        except (TypeError, ValueError):
            malformed += 1
            continue
        cur = str(dv.get("currency") or "").upper()
        if first is None or ex <= first or ex > last:
            out_of_range.append(ex.isoformat())      # outside the index: counted, changes nothing
            continue
        if cur != USD:
            dropped += 1
            continue
        if ex not in pos:
            unplaced.append(ex.isoformat())
            continue
        per_day[ex] = per_day.get(ex, 0.0) + amt
    t: List[Optional[float]] = []
    prev_c, prev_t = None, None
    for i, d in enumerate(days):
        c = closes[i]
        if c is None:
            t.append(None)
            continue
        if prev_c is None:
            cur_t = c
        else:
            div = per_day.get(d, 0.0)
            if div:
                applied += 1
                if prev_c > 0 and div / prev_c > SPECIAL_DIV_FLAG:
                    specials.append({"ex_date": d.isoformat(), "amount": div, "frac_of_close": div / prev_c})
            cur_t = prev_t * (c + div) / prev_c
        t.append(cur_t)
        prev_c, prev_t = c, cur_t
    anchored = False
    if anchor is not None:
        ad, av = _day(anchor[0]), _fin(anchor[1])
        if ad not in pos or av is None or av <= 0:
            raise ValueError("total-return anchor day is not a bar on file")
        k = av / t[pos[ad]]
        t = [None if v is None else v * k for v in t]
        anchored = True
    out = frame.copy()
    out["price_close"] = frame["close"]
    out["close"] = pd.Series(t, index=frame.index, dtype="float64")
    if "open" in frame.columns:
        out["price_open"] = frame["open"]
        ratio = [None if (tv is None or cv in (None, 0)) else tv / cv for tv, cv in zip(t, closes)]
        out["open"] = [None if (r is None or _fin(o) is None) else _fin(o) * r
                       for r, o in zip(ratio, frame["open"].tolist())]
    return {"frame": out, "complete": not unplaced and dropped == 0 and malformed == 0,
            "dropped_non_usd": dropped, "malformed": malformed, "unplaced": unplaced, "out_of_range": out_of_range,
            "specials": specials, "applied": applied, "anchored": anchored}


def to_dollars(level_on_t: Optional[float], close_t: Optional[float], t_t: Optional[float]) -> Optional[float]:
    """A level computed on T, in today's dollars: level x close / T."""
    lv, c, t = _fin(level_on_t), _fin(close_t), _fin(t_t)
    if lv is None or c is None or t is None or t == 0:
        return None
    return lv * c / t


LEVEL_FIELDS = ("close", "stop_next_session", "upper_band", "lower_band", "keltner_up", "donchian_up",
                "keltner_dn", "donchian_dn")


def state_in_dollars(state: dict, close_t: float, t_t: float, tri_frame=None) -> dict:
    """A `channel.live_state` computed on T, with every level converted to today's dollars.

    `last_event.fill_open` is a level on T of ITS OWN day, so it is converted with that day's close / T ratio
    from `tri_frame` (the `total_return_index` frame). Without the frame, or when the fill day is not on it, the
    fill open is set to None: an index-unit open is never shown as dollars."""
    out = dict(state)
    for f in LEVEL_FIELDS:
        if out.get(f) is not None:
            v = to_dollars(out[f], close_t, t_t)
            out[f] = None if v is None else round(v, 4)
    ev = out.get("last_event")
    if isinstance(ev, dict) and ev.get("fill_open") is not None:
        ev = dict(ev)
        v = None
        if tri_frame is not None and ev.get("fill_date"):
            fd = _day(ev["fill_date"])
            for d, pc, tv in zip(tri_frame.index, tri_frame["price_close"].tolist(), tri_frame["close"].tolist()):
                if _day(d) == fd:
                    v = to_dollars(ev["fill_open"], pc, tv)
                    break
        ev["fill_open"] = None if v is None else round(v, 4)
        out["last_event"] = ev
    return out


__all__ = ["total_return_index", "normalise_dividend", "seed_anchor", "to_dollars", "state_in_dollars",
           "SPECIAL_DIV_FLAG"]
