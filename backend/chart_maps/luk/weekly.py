"""🥇 Luk weekly context — PURE, display only (BUILD SPEC entry-quality 2026-12-23 §5 A1).

His words behind it (-XRflzsd2H0): "potential reversal um weekly candle" [1:22:27] with "the volume starting to
increase" [1:22:23]; a "failed breakout … this weekly candle is really bearish … for the trend change … with the
increasing volume too" [1:47:26–1:47:46]; "a daily or like a weekly um resistance level" confirmed intraday [1:32:28];
leaders "maybe a week ago, maybe a month ago, maybe like one year ago … degraded to the mediocre and the lagging"
[2:13:40–2:14:02]; and "I don't have a particular scans for the shorts" [2:14:02]. So this module is EVIDENCE for his
manual pre-open review. It never triggers a short, never gates, never pushes; no `shorts.*` detector reads it. Every
numeric definition is ours (weekly_params.py, all UNMEASURED); there is no score and no grade.

`context(df_daily, session, now, *, splits=None, sector=None, bench=None)` — no fetch, no Mongo, no clock read beyond
`now`. `df_daily` is a trusted daily frame indexed by trade date (for Luk: the frame `daily.warm` holds, rows before
`session`). `sector` / `bench` are the STORED `rel_basis` blocks of those symbols, never frames.

THE WEEK (one rule, `week_bins`): `ema_frames.resample_ohlcv(df, "weekly")` (W-FRI, Mon–Fri, labelled by the Friday).
A bin is COMPLETE iff its last market day `d` (the latest day of its Mon–Fri with `reaction.is_market_day(d)` — Good
Friday makes it Thursday) is in the frame, every market day of the bin is in the frame, and `daily.trusted_through(now,
d)` holds (that test matters where a frame can hold today's in-progress bar, e.g. TVC 1D; for Luk's rows-before-session
frame it is always true). The FIRST bin with fewer sessions than market days is `partial_start` (served, never counted).
Only the LAST bin can be `developing` (its sessions so far contiguous from the week's first market day). Any other
short bin, a week with market days but no row between the first and last bin, or an untrusted non-last bin is
`data_gap` → state "data_gap" and every dependent value None. Every series counts COMPLETE weeks only.

Conservative readings the spec left open (noted in the doc): the failed weekly breakout and the change-of-character
components judge the LAST complete week only; a last bin whose final day is in but an earlier day is missing is a
data_gap, never complete; rows dated after `now`'s ET date are dropped; a split inside the frame whose adjacent closes
are not both in the frame is `split_unchecked`; the house scale-glitch line (`sepa.prices._is_scale_glitch`) runs as the
second check and its hit is `split_suspect`.
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from functools import lru_cache
from typing import Optional

from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC
from chart_maps.luk import tiers as TI
from chart_maps.luk import weekly_params as WP

log = logging.getLogger("chart_maps.luk.weekly")

WK_VERSION = WP.WK_VERSION
WK_STATES = ("ok", "short_history", "partial_start_only", "data_gap", "split_suspect", "split_unchecked", "no_frame")
WEEKLY_KEYS = ("version", "state", "state_text", "session", "as_of", "complete_n", "weeks", "developing",
               "partial_start", "data_gap_week", "emas", "failed_breakout", "failed_breakout_why", "coc",
               "deterioration_n", "tier_history", "liquidity", "rel_basis", "relative", "split", "notes")
KIND_COMPLETE, KIND_PARTIAL_START, KIND_DEVELOPING, KIND_DATA_GAP = "complete", "partial_start", "developing", "data_gap"
SPLIT_OK, SPLIT_UNCHECKED, SPLIT_SUSPECT = "ok", "unchecked", "suspect"
ADV_OVER, ADV_SPLIT, ADV_UNDER = "over_500m", "100m_500m", "under_100m"
NOT_SERVED = "not served"
COC_KEYS = ("bear_range_expansion", "elevated_volume", "close_deterioration", "extended_before")

_COLS = ("open", "high", "low", "close", "volume")
_FRI = 4                                    # date.weekday() of a Friday — the W-FRI anchor (calendar, not a rule)
_WEEK_DAYS = 7                              # calendar
_PCT = 100.0                                # a unit, not a rule
_ZERO = 0.0                                 # arithmetic sign, not a threshold
_PRICE_DP, _PCT_DP = 4, 2                   # rounding of served values (display)

STATE_TEXT = {
    "ok": "weekly context from complete weeks only — evidence for your pre-open review, not a short signal",
    "short_history": "fewer than {n} complete weeks — the weekly {n} EMA cannot be computed yet",
    "partial_start_only": "only a partial first week in the frame — nothing counted",
    "data_gap": "the week of {week} is missing sessions — every weekly value withheld",
    "split_suspect": "a split in the frame looks unadjusted — every weekly value withheld ({why})",
    "split_unchecked": "split list not read — values served with this note, never ranked",
    "no_frame": "no daily frame — no weekly read",
}
DEVELOPING_TEXT = "partial week ({n} sessions)"
PARTIAL_START_TEXT = "the frame's first week is partial ({n} of {m} sessions) — served, never counted"
TIER_NOTE = ("tier history judges a day only with {n} daily bars before it, so on a 1-year frame 'former Lead' covers "
             "roughly the last {k} sessions, not a year")


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _r(x, dp) -> Optional[float]:
    v = _f(x)
    return None if v is None else round(v, dp)


def _iso(d) -> Optional[str]:
    return None if d is None else d.isoformat()


def _as_date(d) -> Optional[date]:
    if d is None:
        return None
    if hasattr(d, "date") and callable(d.date):
        try:
            return d.date()
        except TypeError:
            pass
    if isinstance(d, date):
        return d
    try:
        return date.fromisoformat(str(d)[:10])
    except ValueError:
        return None


@lru_cache(maxsize=4096)
def _market_day(d: date) -> bool:
    from catalysts.medical.reaction import is_market_day
    return bool(is_market_day(d))


def week_label(d: date) -> date:
    """The W-FRI label of `d`: bins are (Fri_{k-1}, Fri_k], so Mon–Fri map to that Friday and Sat/Sun to the next."""
    return d + timedelta(days=(_FRI - d.weekday()) % _WEEK_DAYS)


def market_days(label: date) -> list:
    """The market days of the Mon–Fri week labelled `label` (a Friday), oldest first."""
    return [label - timedelta(days=k) for k in range(_FRI, -1, -1) if _market_day(label - timedelta(days=k))]


def _now_et_date(now_ep: float) -> date:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.fromtimestamp(now_ep, ZoneInfo("America/New_York")).date()


def _clean(df, now_ep: float):
    """The frame as a sorted, de-duplicated (last wins) DataFrame indexed by naive ET dates, rows with a non-finite
    O/H/L/C/V dropped (the day then reads as missing → data_gap), rows dated after `now`'s ET date dropped. None when
    unusable."""
    import pandas as pd
    from chart_maps.luk import daily as D
    if df is None or not len(df):
        return None
    d = df.rename(columns={c: str(c).lower() for c in df.columns})
    if not set(_COLS) <= set(d.columns):
        return None
    d = d[list(_COLS)].astype(float).copy()
    d.index = D._dates(df)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    import numpy as np
    d = d[np.isfinite(d.to_numpy(dtype=float)).all(axis=1)]
    d = d[d.index <= pd.Timestamp(_now_et_date(now_ep))]
    return d if len(d) else None


def _trusted_n(dates: list, now_ep: float) -> int:
    """How many leading rows are trusted closed days (`daily.trusted_through(now, d)`; monotone in d)."""
    from chart_maps.luk import daily as D
    n = 0
    for d in dates:
        if not D.trusted_through(now_ep, d):
            break
        n += 1
    return n


# ── the weekly bins ──────────────────────────────────────────────────────────────────────────────────────────────
def week_bins(df_daily, now) -> dict:
    """{"bins": [bin], "missing_weeks": [iso], "frame": clean frame | None, "trusted_n": int}. A bin = {week, o, h, l,
    c, v, sessions_n, market_days_n, first, through, last_market_day, kind, complete}. PURE; the ONE week rule."""
    from chart_maps import ema_frames as EF
    from chart_maps.luk import daily as D
    now_ep = D._epoch(now)
    frame = _clean(df_daily, now_ep)
    out = {"bins": [], "missing_weeks": [], "frame": frame, "trusted_n": 0}
    if frame is None:
        return out
    dates = [ts.date() for ts in frame.index]
    out["trusted_n"] = _trusted_n(dates, now_ep)
    wk = EF.resample_ohlcv(frame, "weekly")
    agg = {}
    if wk is not None:
        for ts, row in wk.iterrows():
            agg[ts.date()] = row
    by_week: dict = {}
    for d in dates:
        by_week.setdefault(week_label(d), []).append(d)
    labels = sorted(by_week)
    last_i = len(labels) - 1
    for i, lab in enumerate(labels):
        sess = by_week[lab]
        mdays = market_days(lab)
        row = agg.get(lab)
        last_md = mdays[-1] if mdays else None
        b = {"week": lab.isoformat(), "sessions_n": len(sess), "market_days_n": len(mdays), "first": _iso(sess[0]),
             "through": _iso(sess[-1]), "last_market_day": _iso(last_md)}
        for k, col in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume")):
            b[k] = _f(row[col]) if row is not None else None
        exact = set(sess) == set(mdays) and bool(mdays)
        trusted = last_md is not None and D.trusted_through(now_ep, last_md)
        contiguous = bool(mdays) and sess == mdays[:len(sess)]
        if row is None or any(b[k] is None for k in ("o", "h", "l", "c", "v")):
            kind = KIND_DATA_GAP
        elif exact and trusted:
            kind = KIND_COMPLETE
        elif i == last_i and contiguous:
            kind = KIND_DEVELOPING
        elif not i and len(sess) < len(mdays) and set(sess) <= set(mdays):
            kind = KIND_PARTIAL_START
        else:
            kind = KIND_DATA_GAP
        b["kind"], b["complete"] = kind, kind == KIND_COMPLETE
        out["bins"].append(b)
    if labels:
        lab = labels[0] + timedelta(days=_WEEK_DAYS)
        while lab < labels[-1]:
            if lab not in by_week and market_days(lab):
                out["missing_weeks"].append(lab.isoformat())
            lab += timedelta(days=_WEEK_DAYS)
    return out


# ── weekly series (complete weeks only) ──────────────────────────────────────────────────────────────────────────
def _range_pct(b) -> Optional[float]:
    h, l, c = _f(b.get("h")), _f(b.get("l")), _f(b.get("c"))
    if h is None or l is None or c is None or not _D(c) > _D(_ZERO):
        return None
    return (h - l) / c * _PCT


def _vol_unit(b) -> Optional[float]:
    """The week's volume on LUK_WK_RVOL_BASIS; None on an unknown basis."""
    v, n = _f(b.get("v")), b.get("sessions_n")
    if v is None:
        return None
    if WP.LUK_WK_RVOL_BASIS == WP.LUK_WK_RVOL_BASES[0]:
        return v / n if n else None
    if WP.LUK_WK_RVOL_BASIS == WP.LUK_WK_RVOL_BASES[1]:
        return v
    return None


def _rvol(b, prior: list) -> Optional[float]:
    """`b`'s volume unit ÷ the mean unit of the last LUK_WK_RVOL_WEEKS of `prior` (complete weeks); None with fewer."""
    k = int(WP.LUK_WK_RVOL_WEEKS)
    if not k or len(prior) < k:
        return None
    units = [_vol_unit(p) for p in prior[-k:]]
    me = _vol_unit(b)
    if me is None or any(u is None for u in units):
        return None
    base = sum(units) / len(units)
    return me / base if _D(base) > _D(_ZERO) else None


def _spans() -> list:
    out = []
    for s in tuple(WP.LUK_WK_EMAS) + (LC.LUK_WEEKLY_EMA,):
        if int(s) not in out:
            out.append(int(s))
    return out


def _slope(last, prev) -> Optional[str]:
    if last is None or prev is None:
        return None
    if _D(last) > _D(prev):
        return "up"
    if _D(last) < _D(prev):
        return "down"
    return "flat"


def _series(bins: list) -> tuple:
    """(complete, developing | None): complete weeks annotated with range_pct, rvol and ema{span}; the developing
    week annotated with range_pct and rvol (never an EMA)."""
    from chart_maps import ema_frames as EF
    complete = [dict(b) for b in bins if b["kind"] == KIND_COMPLETE]
    closes = [b["c"] for b in complete]
    for span in _spans():
        vals = EF.ema_values(closes, span=span, min_periods=span) if closes else []
        for b, v in zip(complete, vals):
            b[f"ema{span}"] = v
    for i, b in enumerate(complete):
        b["range_pct"] = _r(_range_pct(b), _PCT_DP)
        rv = _rvol(b, complete[:i])
        b["rvol"] = _r(rv, _PCT_DP)
        b["rvol_text"] = None
    dev = None
    if bins and bins[-1]["kind"] == KIND_DEVELOPING:
        dev = dict(bins[-1])
        dev["range_pct"] = _r(_range_pct(dev), _PCT_DP)
        dev["rvol"] = _r(_rvol(dev, complete), _PCT_DP)
        dev["rvol_text"] = DEVELOPING_TEXT.format(n=dev["sessions_n"])
        for span in _spans():
            dev[f"ema{span}"] = None
    return complete, dev


def _served_week(b) -> dict:
    out = {k: b.get(k) for k in ("week", "kind", "complete", "sessions_n", "market_days_n", "first", "through",
                                 "last_market_day")}
    for k in ("o", "h", "l", "c"):
        out[k] = _r(b.get(k), _PRICE_DP)
    out["v"] = _f(b.get("v"))
    for k in ("range_pct", "rvol", "rvol_text"):
        out[k] = b.get(k)
    for span in _spans():
        out[f"ema{span}"] = b.get(f"ema{span}")
    return out


def _emas(complete: list) -> dict:
    out = {}
    for span in (int(s) for s in WP.LUK_WK_EMAS):
        key = f"ema{span}"
        last = complete[-1].get(key) if complete else None
        prev = complete[-2].get(key) if complete[:-1] else None
        out[key] = {"span": span, "value": last, "prev": prev, "slope": _slope(last, prev),
                    "week": complete[-1]["week"] if complete else None}
    return out


# ── failed weekly breakout ───────────────────────────────────────────────────────────────────────────────────────
def failed_breakout(complete: list) -> tuple:
    """(record | None, why). The LAST complete week whose high is strictly above `level` and whose close is at or
    under it; `level` = the max high of the prior complete weeks in the frame (LUK_WK_RESIST "horizon_high"), only with
    at least LUK_WK_RESIST_MIN_WEEKS prior complete weeks. Mirrors `daily._failed_breakout_date`."""
    if WP.LUK_WK_RESIST != "horizon_high":
        return None, f"unknown resistance definition {WP.LUK_WK_RESIST!r}"
    if not complete:
        return None, "no complete week"
    last, prior = complete[-1], complete[:-1]
    need = int(WP.LUK_WK_RESIST_MIN_WEEKS)
    if len(prior) < need:
        return None, f"too few prior weeks ({len(prior)} of {need})"
    lvl_b = prior[0]
    for p in prior[1:]:
        if _D(p["h"]) >= _D(lvl_b["h"]):
            lvl_b = p                                           # the latest week at the max high
    level = lvl_b["h"]
    if not _D(last["h"]) > _D(level):
        return None, f"the week of {last['week']} stayed under the prior high {_r(level, _PRICE_DP)}"
    if _D(last["c"]) > _D(level):
        return None, f"the week of {last['week']} closed above the prior high {_r(level, _PRICE_DP)} — a breakout, not a failed one"
    return ({"level": _r(level, _PRICE_DP), "level_week": lvl_b["week"], "week": last["week"],
             "high": _r(last["h"], _PRICE_DP), "close": _r(last["c"], _PRICE_DP), "volume": _f(last["v"]),
             "rvol": last.get("rvol"), "prior_weeks_n": len(prior), "definition": WP.FB_DEFINITION,
             "version": WK_VERSION}, "")


# ── change of character (components, never a grade) ─────────────────────────────────────────────────────────────
def _crit(key, label, ok, value, need) -> dict:
    from chart_maps.luk import detectors as DT
    c = DT.crit(key, label, ok, value, need)
    c["value_text"], c["need_text"] = c["value"], c["need"]
    return c


def _px(x) -> str:
    v = _f(x)
    return NOT_SERVED if v is None else f"{v:.2f}"


def _close_rule(rule, last, prior) -> Optional[bool]:
    w9 = last.get(f"ema{int(LC.LUK_WEEKLY_EMA)}")
    if rule == "below_prior_low":
        return None if prior is None else _D(last["c"]) < _D(prior["l"])
    if rule == "below_w9":
        return None if w9 is None else _D(last["c"]) < _D(w9)
    return None


def _combine(oks: list, mode) -> Optional[bool]:
    if mode == "any":
        if any(o is True for o in oks):
            return True
        return False if oks and all(o is False for o in oks) else None
    if mode == "all":
        if any(o is False for o in oks):
            return False
        return True if oks and all(o is True for o in oks) else None
    return None


def coc(complete: list, frame_trusted) -> list:
    """The four change-of-character components of the LAST complete week, each `DT.crit`-shaped (+ value_text /
    need_text). `ok` None = not computable. Every threshold is a weekly_params name (HIS CALL #35 / #6)."""
    from chart_maps.luk import daily as D
    last = complete[-1] if complete else None
    prior = complete[-2] if complete[:-1] else None
    out = []
    # bear range expansion
    k = int(WP.LUK_WK_RANGE_PRIOR_WEEKS)
    prev_rngs = [p.get("range_pct") for p in complete[:-1][-k:]] if (last and k) else []
    rng = last.get("range_pct") if last else None
    if last is None or not k or len(prev_rngs) < k or rng is None or any(r is None for r in prev_rngs):
        ok = None
    else:
        ok = bool(_D(rng) > _D(max(prev_rngs)) and _D(last["c"]) < _D(last["o"]))
    out.append(_crit("bear_range_expansion", f"weekly range wider than the prior {k} week(s), closing under its open",
                     ok, (f"range {rng:.2f}% vs {max(prev_rngs):.2f}%" if ok is not None else NOT_SERVED),
                     f"range over the max of the prior {k} complete week(s) and close < open"))
    # elevated volume
    rv = last.get("rvol") if last else None
    ok = None if rv is None else bool(_D(rv) > _D(WP.LUK_WK_RVOL_MIN))
    out.append(_crit("elevated_volume", "weekly volume above its own average", ok,
                     NOT_SERVED if rv is None else f"{rv:.2f}× its {WP.LUK_WK_RVOL_WEEKS}-week average",
                     f"over {WP.LUK_WK_RVOL_MIN:g}× ({WP.LUK_WK_RVOL_BASIS})"))
    # close deterioration
    rules = tuple(WP.LUK_WK_CLOSE_DETERIORATION)
    oks = [_close_rule(r, last, prior) for r in rules] if last else []
    ok = _combine(oks, WP.LUK_WK_CLOSE_DETERIORATION_MODE) if last else None
    vtxt = NOT_SERVED if last is None else (
        f"close {_px(last['c'])} · prior low {_px(prior['l'] if prior else None)} · "
        f"weekly {LC.LUK_WEEKLY_EMA} EMA {_px(last.get(f'ema{int(LC.LUK_WEEKLY_EMA)}'))}")
    out.append(_crit("close_deterioration", "weekly close deteriorating", ok, vtxt,
                     f"{WP.LUK_WK_CLOSE_DETERIORATION_MODE} of {', '.join(rules)}"))
    # extended before (value always shown; ok None while the multiple is None)
    ext = None
    if prior is not None and frame_trusted is not None and len(frame_trusted):
        cut = frame_trusted[[ts.date() <= date.fromisoformat(prior["through"]) for ts in frame_trusted.index]]
        if len(cut):
            ext = D._ext_w9_adr(cut)[1]
    mult = WP.LUK_WK_EXT_ADR_MULT
    ok = None if (mult is None or ext is None) else bool(_D(ext) >= _D(mult))
    out.append(_crit("extended_before", f"extended over the weekly {LC.LUK_WEEKLY_EMA} EMA at the prior week's close",
                     ok, NOT_SERVED if ext is None else f"{ext:.2f}× its daily range over the weekly {LC.LUK_WEEKLY_EMA} EMA",
                     "value only — no threshold set (HIS CALL #6)" if mult is None else f"{mult:g}× or more"))
    return out


# ── tier history ─────────────────────────────────────────────────────────────────────────────────────────────────
def tier_history(frame_trusted) -> dict:
    """`tiers.tier_of(close, ema50, ema150)` per day, the EMAs by `orderflow.signals.ema` (adjust=False, no warm-up —
    the daily.py engine). A day is judged only with at least LUK_WK_TIER_MIN_BARS bars before it."""
    from orderflow.signals import ema
    lo, hi = (int(x) for x in LC.LUK_TIER_EMAS)
    min_bars = int(WP.LUK_WK_TIER_MIN_BARS)
    out = {"transitions": [], "last_lead_date": None, "former_lead": None, "current": None, "judged_n": 0,
           "unjudged_n": 0, "first_judged_date": None, "min_bars": min_bars}
    if frame_trusted is None or not len(frame_trusted):
        return out
    close = frame_trusted["close"].astype(float)
    e_lo, e_hi = ema(close, lo), ema(close, hi)
    prev_tier, any_lead = None, False
    for i, ts in enumerate(frame_trusted.index):
        if i < min_bars:
            out["unjudged_n"] += 1
            continue
        t = TI.tier_of(close.iloc[i], e_lo.iloc[i], e_hi.iloc[i])
        if t is None:
            out["unjudged_n"] += 1
            continue
        d = ts.date().isoformat()
        out["judged_n"] += 1
        out["first_judged_date"] = out["first_judged_date"] or d
        if prev_tier is not None and t != prev_tier:
            out["transitions"].append({"date": d, "from": prev_tier, "to": t})
        if t == TI.LEAD:
            any_lead, out["last_lead_date"] = True, d
        prev_tier = t
    out["current"] = prev_tier
    if out["judged_n"]:
        out["former_lead"] = bool(any_lead and prev_tier != TI.LEAD)
    return out


# ── liquidity ────────────────────────────────────────────────────────────────────────────────────────────────────
def adv_bucket(adv_usd) -> Optional[str]:
    """The tiers.px_vol_text edges on LC.LUK_WATCH_PXVOL_SPLIT_USD: over the upper → over_500m; inside, both ends
    included → 100m_500m; under the lower → under_100m; missing → None."""
    v = _f(adv_usd)
    if v is None:
        return None
    lo, hi = LC.LUK_WATCH_PXVOL_SPLIT_USD
    if _D(v) > _D(hi):
        return ADV_OVER
    if _D(lo) <= _D(v):
        return ADV_SPLIT
    return ADV_UNDER


def liquidity(frame_trusted) -> dict:
    k = int(LC.LUK_AVG_VOL_SESSIONS)
    adv = None
    if frame_trusted is not None and k and len(frame_trusted) >= k:
        pv = (frame_trusted["close"].astype(float) * frame_trusted["volume"].astype(float)).iloc[-k:]
        adv = _f(pv.mean())
    return {"adv_usd": None if adv is None else round(adv, _PCT_DP), "adv_sessions": k, "adv_bucket": adv_bucket(adv),
            "liquid": None if adv is None else bool(_D(adv) >= _D(WP.LUK_WK_LIQUID_MIN_USD))}


# ── rel_basis + relative performance ─────────────────────────────────────────────────────────────────────────────
def _int_windows(windows) -> list:
    return [int(w) for w in (windows or ()) if isinstance(w, int) and not isinstance(w, bool)]


def rel_basis(frame_trusted, complete: list) -> dict:
    """{"daily": [[iso, close]] of the last max(int windows)+1 trusted sessions, "weeks": [[label, last_session,
    close]] of the complete weeks}. Small; stored so the relative step (A3) needs no sector / QQQ frame."""
    ints = _int_windows(WP.LUK_WK_REL_WINDOWS)
    need = (max(ints) + 1) if ints else 0
    daily = []
    if frame_trusted is not None and len(frame_trusted) and need:
        tail = frame_trusted.iloc[-need:]
        daily = [[ts.date().isoformat(), round(float(c), _PRICE_DP)] for ts, c in zip(tail.index, tail["close"])]
    weeks = [[b["week"], b["through"], _r(b["c"], _PRICE_DP)] for b in complete]
    return {"daily": daily, "weeks": weeks}


def _closes_by_date(basis) -> dict:
    out: dict = {}
    if not isinstance(basis, dict):
        return out
    for row in basis.get("daily") or []:
        try:
            v = _f(row[1])
            if v is not None and _D(v) > _D(_ZERO):
                out[str(row[0])[:10]] = v
        except (TypeError, IndexError, KeyError):
            continue
    for row in basis.get("weeks") or []:
        try:
            v = _f(row[2])
            if v is not None and _D(v) > _D(_ZERO):
                out.setdefault(str(row[1])[:10], v)
        except (TypeError, IndexError, KeyError):
            continue
    return out


def _window_dates(stock_basis, w) -> tuple:
    """(anchor iso, end iso, label) on the STOCK's basis: the anchor = the last close strictly before the window start
    (rotation/tracker.py decision 2); the same dates are then read on every leg."""
    if not isinstance(stock_basis, dict):
        return None, None, str(w)
    if w == "1w":
        weeks = stock_basis.get("weeks") or []
        if weeks[:-1]:
            return str(weeks[-2][1])[:10], str(weeks[-1][1])[:10], "1w"
        return None, None, "1w"
    if isinstance(w, int) and not isinstance(w, bool):
        daily = stock_basis.get("daily") or []
        if len(daily) > w:
            return str(daily[-1 - w][0])[:10], str(daily[-1][0])[:10], f"{w}d"
        return None, None, f"{w}d"
    return None, None, str(w)


def _leg_pct(closes: dict, anchor, end) -> Optional[float]:
    a, e = closes.get(anchor), closes.get(end)
    if a is None or e is None:
        return None
    return round((e / a - 1) * _PCT, _PCT_DP)


def relative(stock_basis, sector_basis, bench_basis, windows=None) -> list:
    """PURE. Per window: the stock's, the sector ETF's and the bench's % change between the SAME two dates, then stock
    vs sector and sector vs bench in percentage points. A leg whose basis lacks either date → None + "not served",
    never 0."""
    windows = WP.LUK_WK_REL_WINDOWS if windows is None else windows
    legs = {"stock": _closes_by_date(stock_basis), "sector": _closes_by_date(sector_basis),
            "bench": _closes_by_date(bench_basis)}
    out = []
    for w in windows:
        anchor, end, label = _window_dates(stock_basis, w)
        row = {"window": label, "anchor": anchor, "end": end, "why": {}}
        for leg, closes in legs.items():
            pct = _leg_pct(closes, anchor, end) if anchor and end else None
            row[f"{leg}_pct"] = pct
            if pct is None:
                row["why"][leg] = NOT_SERVED
        s, x, b = row["stock_pct"], row["sector_pct"], row["bench_pct"]
        row["stock_vs_sector"] = None if s is None or x is None else round(s - x, _PCT_DP)
        row["sector_vs_bench"] = None if x is None or b is None else round(x - b, _PCT_DP)
        out.append(row)
    return out


def sector_etf_for(industry, sector) -> tuple:
    """(etf | None, basis): his own ETF when the industry string holds a LUK_WK_SECTOR_ETFS substring (case-folded),
    else the SPDR ETF of the GICS sector (rotation.tracker.SECTOR_ETF), else (None, None). PURE."""
    ind = str(industry or "").casefold()
    for needle, etf in WP.LUK_WK_SECTOR_ETFS:
        if ind and str(needle).casefold() in ind:
            return etf, "industry"
    from rotation.tracker import SECTOR_ETF
    etf = SECTOR_ETF.get(str(sector or "").strip())
    return (etf, "sector") if etf else (None, None)


# ── split guard ──────────────────────────────────────────────────────────────────────────────────────────────────
def ratio_matches_split(ratio, expected) -> Optional[bool]:
    """The `tvc_bars.adjusted_check` test (`:458`), as a pure function: the ratio sits nearer `expected` than 1
    (abs(log(ratio / expected)) < abs(log(ratio))). None on a non-finite / non-positive input or expected == 1. A
    test pins parity with tvc_bars.adjusted_check through its fetch seam."""
    r, e = _f(ratio), _f(expected)
    if r is None or e is None or not _D(r) > _D(_ZERO) or not _D(e) > _D(_ZERO) or math.log(e) == _ZERO:
        return None
    return bool(abs(math.log(r / e)) < abs(math.log(r)))


def split_check(frame, splits) -> dict:
    """{"check": ok | unchecked | suspect, "splits_n", "reason", "split"}. From the split LIST: a split inside the frame
    whose adjacent-close ratio across its date matches its from/to ratio → the provider has not adjusted → suspect.
    `splits=None` (list not read) → unchecked. The house scale-glitch line runs as a second check only."""
    from sepa.prices import _is_scale_glitch
    out = {"check": SPLIT_OK, "splits_n": None, "reason": "", "split": None}
    dates = [ts.date() for ts in frame.index] if frame is not None else []
    closes = [float(c) for c in frame["close"]] if frame is not None else []
    for i in range(1, len(closes)):
        if _is_scale_glitch(closes[i], closes[i - 1]):
            out.update(check=SPLIT_SUSPECT, reason=f"a scale-glitch close jump on {dates[i].isoformat()} "
                                                   f"(sepa.prices line)")
            return out
    if splits is None:
        out.update(check=SPLIT_UNCHECKED, reason="split list not read")
        return out
    out["splits_n"] = len(splits)
    if not dates:
        return out
    first, last = dates[0], dates[-1]
    for s in splits:
        e = _as_date((s or {}).get("execution_date"))
        if e is None:
            out.update(check=SPLIT_UNCHECKED, reason="a split row without an execution date")
            continue
        if not (first < e <= last):
            continue                                            # outside the frame: one basis throughout
        try:
            expected = float(s["split_from"]) / float(s["split_to"])
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            out.update(check=SPLIT_UNCHECKED, reason=f"split on {e.isoformat()} has no usable ratio")
            continue
        after = next((j for j, d in enumerate(dates) if d >= e), None)
        if after is None or not after:
            out.update(check=SPLIT_UNCHECKED, reason=f"split on {e.isoformat()} has no adjacent closes")
            continue
        m = ratio_matches_split(closes[after] / closes[after - 1] if closes[after - 1] else None, expected)
        if m is True:
            out.update(check=SPLIT_SUSPECT, split={"execution_date": e.isoformat(), "split_from": s.get("split_from"),
                                                   "split_to": s.get("split_to")},
                       reason=f"the close across the {e.isoformat()} split moved by its ratio — not adjusted")
            return out
        if m is None:
            out.update(check=SPLIT_UNCHECKED, reason=f"split on {e.isoformat()} could not be checked")
    return out


# ── context ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _blank(session, state: str, **fmt) -> dict:
    out = {k: None for k in WEEKLY_KEYS}
    out.update(version=WK_VERSION, state=state, state_text=STATE_TEXT[state].format(**fmt),
               session=_iso(_as_date(session)), notes=[])
    return out


def context(df_daily, session, now, *, splits=None, sector=None, bench=None) -> dict:
    """The weekly context of one name (WEEKLY_KEYS, version=WK_VERSION). PURE: no fetch, no Mongo. A fault is served
    as "no_frame" with the fault's type in `notes`, never raised."""
    try:
        return _context(df_daily, session, now, splits=splits, sector=sector, bench=bench)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("luk.weekly: context failed: %s", type(exc).__name__)
        out = _blank(session, "no_frame")
        out["notes"] = [f"weekly read failed ({type(exc).__name__})"]
        return out


def _context(df_daily, session, now, *, splits, sector, bench) -> dict:
    wb = week_bins(df_daily, now)
    frame, bins = wb["frame"], wb["bins"]
    if frame is None or not bins:
        return _blank(session, "no_frame")
    trusted = frame.iloc[:wb["trusted_n"]]
    as_of = trusted.index[-1].date().isoformat() if len(trusted) else None
    sp = split_check(frame, splits)
    if sp["check"] == SPLIT_SUSPECT:
        out = _blank(session, "split_suspect", why=sp["reason"])
        out.update(split=sp, as_of=as_of)
        return out
    gaps = sorted([b["week"] for b in bins if b["kind"] == KIND_DATA_GAP] + list(wb["missing_weeks"]))
    if gaps:
        out = _blank(session, "data_gap", week=gaps[0])
        out.update(data_gap_week=gaps[0], split=sp, as_of=as_of)
        out["notes"] = [f"data gap in the week of {g}" for g in gaps]
        return out
    complete, dev = _series(bins)
    n_need = max(int(s) for s in WP.LUK_WK_EMAS)
    if not complete:
        state = "partial_start_only" if bins[0]["kind"] == KIND_PARTIAL_START else "short_history"
    elif len(complete) < n_need:
        state = "short_history"
    elif sp["check"] == SPLIT_UNCHECKED:
        state = "split_unchecked"
    else:
        state = "ok"
    out = _blank(session, state, n=n_need)
    served = []
    by_week = {b["week"]: b for b in complete}
    for b in bins:
        if b["kind"] == KIND_COMPLETE:
            served.append(_served_week(by_week[b["week"]]))
        elif b["kind"] == KIND_DEVELOPING and dev is not None:
            served.append(_served_week(dev))
        else:
            served.append(_served_week(b))
    notes = []
    if bins[0]["kind"] == KIND_PARTIAL_START:
        out["partial_start"] = {"week": bins[0]["week"], "sessions_n": bins[0]["sessions_n"],
                                "market_days_n": bins[0]["market_days_n"]}
        notes.append(PARTIAL_START_TEXT.format(n=bins[0]["sessions_n"], m=bins[0]["market_days_n"]))
    if dev is not None:
        out["developing"] = dict(_served_week(dev), complete=False)
        notes.append(f"the week of {dev['week']} is developing — {dev['rvol_text']}, served, never counted")
    if sp["check"] == SPLIT_UNCHECKED:
        notes.append(STATE_TEXT["split_unchecked"])
    fb, fb_why = failed_breakout(complete)
    comps = coc(complete, trusted)
    th = tier_history(trusted)
    k = max(len(trusted) - int(WP.LUK_WK_TIER_MIN_BARS), 0)
    notes.append(TIER_NOTE.format(n=WP.LUK_WK_TIER_MIN_BARS, k=k))
    basis = rel_basis(trusted, complete)
    rel = relative(basis, sector, bench) if (sector is not None or bench is not None) else None
    out.update(as_of=as_of, complete_n=len(complete), weeks=served, emas=_emas(complete), failed_breakout=fb,
               failed_breakout_why=fb_why, coc=comps, deterioration_n=sum(1 for c in comps if c["ok"] is True),
               tier_history=th, liquidity=liquidity(trusted), rel_basis=basis, relative=rel, split=sp, notes=notes)
    return out
