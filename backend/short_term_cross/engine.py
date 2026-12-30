"""Short-Term Cross: the one engine for the study and the view (Ajay via Dot 2026-12-30; spec rev 2 §3.1, §3.2).

Research only. No threshold of a trade, no order, no alert, no rank. Pure: numpy, pandas and `vendor` only, no app import.

Bars are PRINTED daily bars of one name, oldest first, on one split basis, cut to one clean run (`clean_runs`). Every
read at bar i uses bars <= i and nothing after it. A missing, non-finite or non-positive price is unknown, and every
EMA from that bar on is unknown too. Unknown is None, never False.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from . import vendor as V

CROSS_FAST, CROSS_SLOW, CROSS_SLOW_ALT = 9, 30, 21      # Ajay via Dot 2026-12-30
HORIZONS = (5, 10, 20)                                  # Ajay via Dot 2026-12-30: "5/10/20 session outcomes"
K = V.EMA_READ_LOOKBACK
RS_SESSIONS = V.WINDOW_SHORT
MIN_BARS = V.MIN_ROWS
MIN_PRICE = 1.0                                         # spec §3.3; HIS CALL 5
RESTART_GAP_SESSIONS, MIN_GROUP = 20, 5                 # analyst choices (spec §7)
SHELL = "shell"

PAIRS = {"x930": CROSS_SLOW, "x921": CROSS_SLOW_ALT}
EMA_SPANS = (9, 12, 21, 26, 30, 50)
SHOWN_SPANS = (9, 21, 30, 50)
SMA_WINDOW = 50

# Kell's six tests, in the order of spec §3.2, then the two that make it a pullback after THIS cross.
KELL_TESTS = ("stack", "closes_above", "fast_rising", "touch", "green_close", "light_volume")
PULLBACK_TESTS = KELL_TESTS + ("after_cross", "real_dip")
SIGNAL, NONE_YET, CROSS_LOST, UNKNOWN = "signal", "none_yet", "cross_lost", "unknown"

FILTERS = ("rise", "fast", "macd", "rs_qqq", "rs_sector", "shrink", "tight", "all3")
FULL_FILTERS = ("rise", "fast", "macd", "rs_qqq", "rs_sector")
ARMS = ("x930", "x921", "rise", "fast", "macd", "rs_qqq", "rs_sector", "pb", "tight", "all3", "tight_all3", "full",
        "full_pb")


def _floats(xs) -> np.ndarray:
    return np.asarray(xs if isinstance(xs, np.ndarray) else list(xs), dtype=np.float64)


def _prices(xs) -> list:
    """Python floats; None where the price is missing, not finite or not positive."""
    return [v if v > 0 and v != np.inf else None for v in _floats(xs).tolist()]


def _all(values) -> Optional[bool]:
    """None when any input is unknown, even if another one already fails (spec §3.3: neither pass nor fail)."""
    values = list(values)
    return None if any(v is None for v in values) else all(values)


# ── the clean run ───────────────────────────────────────────────────────────────────────────────────────────────
def _jump(prev: float, now: float) -> bool:
    r = now / prev                                                    # sepa/prices.py:683
    return r >= V.GLITCH_RATIO or r <= 1.0 / V.GLITCH_RATIO


def clean_runs(session_idx, closes) -> list:
    """[(start, end)] of the clean runs, end exclusive. A new run starts at a close 5 times or more away from the printed
    close before it, or more than RESTART_GAP_SESSIONS sessions after it. `session_idx` = each bar's session number;
    `closes` on one split basis, so a split on file is no jump."""
    idx = np.asarray(session_idx, dtype=np.int64)
    px = _prices(closes)
    if idx.size != len(px):
        raise ValueError("session_idx and closes differ in length")
    if not px:
        return []
    starts, last = [0], None
    for i, c in enumerate(px):
        if c is None:
            continue
        if last is not None and (_jump(px[last], c) or int(idx[i] - idx[last]) > RESTART_GAP_SESSIONS):
            starts.append(i)
        last = i
    return list(zip(starts, starts[1:] + [len(px)]))


def clean_start(session_idx, closes) -> int:
    """First bar of the last clean run (0 when there are no bars)."""
    runs = clean_runs(session_idx, closes)
    return runs[-1][0] if runs else 0


def cohort_reason(type_ok, close, adv50, bars_since_restart, group) -> Optional[str]:
    """None = in; else the first reason out. `close` as printed; `bars_since_restart` = the bar's index in its clean run."""
    if not type_ok:
        return "type"
    if close is None or not close >= MIN_PRICE:
        return "price"
    if adv50 is None or not adv50 >= V.LIQ_THIN_USD:
        return "dollar_volume"
    if bars_since_restart is None or bars_since_restart < MIN_BARS:
        return "short"
    if group == SHELL:
        return SHELL
    return None


# ── the lines ───────────────────────────────────────────────────────────────────────────────────────────────────
def series(closes) -> dict:
    """{"n", "ema9", "ema12", "ema21", "ema26", "ema30", "ema50", "sma50", "macd", "spread"}: lists over one clean run;
    None in warm-up, and from the first missing close on."""
    px = _prices(closes)
    n = len(px)
    good = next((i for i, c in enumerate(px) if c is None), n)
    head, pad = px[:good], [None] * (n - good)
    ema = {k: (V.ema_series(head, k) if head else []) for k in EMA_SPANS}
    out = {"n": n}
    out.update({f"ema{k}": v + pad for k, v in ema.items()})
    out["sma50"] = (V.sma_series(head, SMA_WINDOW) if head else []) + pad
    out["macd"] = V.macd_line(ema[V.MACD_FAST], ema[V.MACD_SLOW]) + pad
    out["spread"] = [V.spread_at(ema, head, i) for i in range(good)] + pad
    return out


def up_crosses(s, slow) -> list:
    """Bars where the EMA9 closes over EMA `slow` after being at or under it the bar before; never before MIN_BARS."""
    n = s["n"]
    got = V.crosses_from_emas(s[f"ema{CROSS_FAST}"], s[f"ema{slow}"], range(n), None, range(MIN_BARS, n))
    return [x["i"] for x in got if x["dir"] == V.UP]


def slope(ema, i) -> Optional[float]:
    """Percent per session over the last K sessions."""
    if i - K < 0 or i >= len(ema) or ema[i] is None or ema[i - K] is None:
        return None
    return 100.0 * (ema[i] / ema[i - K] - 1.0) / K


def _rising(ema, i) -> Optional[bool]:
    if i - K < 0 or i >= len(ema) or ema[i] is None or ema[i - K] is None:
        return None
    return ema[i] > ema[i - K]


def group_medians(ret21, groups) -> dict:
    """{"28": median}. `ret21` = {symbol: 21-session return} of the names IN the cohort that day; `groups` = groups.json.
    Unknown returns, shells and names with no industry are left out; a group under MIN_GROUP names is absent."""
    by = {}
    for sym, r in ret21.items():
        g = groups.get(sym)
        if g is None or g == SHELL or r is None or not np.isfinite(r):
            continue
        by.setdefault(g, []).append(float(r))
    return {g: float(V.median(v)) for g, v in sorted(by.items()) if len(v) >= MIN_GROUP}


def trailing_return(closes, i) -> Optional[float]:
    """Percent return over the last RS_SESSIONS bars at bar `i`; None when either close is missing."""
    if not RS_SESSIONS <= i < len(closes):
        return None
    ends = _prices([closes[i - RS_SESSIONS], closes[i]])
    return V.trailing_return(ends, 1, 1)


def facts(s, closes, i, slow, qqq_ret=None, group_med=None) -> dict:
    """What is true at the close of bar `i`. `qqq_ret` and `group_med` = the 21-session returns, in percent, of QQQ and of
    the median name of the same industry that day; None = unknown."""
    at = lambda key: s[key][i] if 0 <= i < s["n"] else None                                     # noqa: E731
    if len(closes) != s["n"]:
        raise ValueError("closes and series differ in length")
    ret = trailing_return(closes, i)
    line = at("macd")
    spread, back = at("spread"), (s["spread"][i - K] if 0 <= i - K < s["n"] else None)
    minus = lambda other: None if ret is None or other is None or not np.isfinite(other) else ret - float(other)  # noqa: E731
    return {
        "pair": f"x{CROSS_FAST}{slow}",
        "ema": {k: at(f"ema{k}") for k in SHOWN_SPANS},
        "slope": {k: slope(s[f"ema{k}"], i) for k in SHOWN_SPANS},
        "both_rising": _all(_rising(s[f"ema{k}"], i) for k in (CROSS_FAST, slow)),
        "all_rising": _all(_rising(s[f"ema{k}"], i) for k in V.EMA_READ_SPANS),
        "spread_pct": spread,
        "spread_back_pct": back,
        "spread_state": V.width(spread, back),
        "macd_line": line,
        "macd_state": UNKNOWN if line is None else ("above" if line > 0 else "not_above"),
        "ret21": ret,
        "vs_qqq": minus(qqq_ret),
        "vs_industry": minus(group_med),
    }


# ── the first healthy pullback (OUR move of Kell's 10/20 test to 9/30, spec §3.2) ───────────────────────────────
def _bars(o, h, l, c, v) -> dict:                                                               # noqa: E741
    """Float arrays, NaN where a bar is missing: a price must be finite and positive, a volume finite and not negative."""
    out = {}
    for key, xs in (("o", o), ("h", h), ("l", l), ("c", c), ("v", v)):
        a = _floats(xs).copy()
        with np.errstate(invalid="ignore"):
            a[~np.isfinite(a) | ((a < 0) if key == "v" else (a <= 0))] = np.nan
        out[key] = a
    if len({a.size for a in out.values()}) != 1:
        raise ValueError("bars differ in length")
    return out


def _touches(b, j, ef, es) -> Optional[bool]:
    """The low of bar `j` is at or under 1.01 × the fast or the slow EMA."""
    if j < 0 or ef[j] is None or es[j] is None or np.isnan(b["l"][j]):
        return None
    return bool(b["l"][j] <= ef[j] * (1 + V.EMA_TOUCH_PCT) or b["l"][j] <= es[j] * (1 + V.EMA_TOUCH_PCT))


def _any(values) -> Optional[bool]:
    values = list(values)
    return True if any(v is True for v in values) else (None if any(v is None for v in values) else False)


def _kell(b, i, ef, es, sma) -> dict:
    """The six tests at bar `i` (kell/ema_crossback.py:65 `_detect`), each True, False or None."""
    out = dict.fromkeys(KELL_TESTS)
    if not 0 <= i < b["c"].size:
        return out
    o, c, v = b["o"], b["c"], b["v"]
    if None not in (ef[i], es[i], sma[i]):
        out["stack"] = bool(ef[i] > es[i] > sma[i])
    a = i - V.TREND_WIN + 1
    if a >= 0 and None not in ef[a:i + 1] and not np.isnan(c[a:i + 1]).any():
        out["closes_above"] = sum(1 for j in range(a, i + 1) if c[j] > ef[j]) >= V.TREND_MIN_CLOSES
    a = i - V.EMA_RISING_DAYS
    if a >= 0 and None not in ef[a:i + 1]:
        seg = ef[a:i + 1]
        steps = list(zip(seg, seg[1:]))
        out["fast_rising"] = all(x <= y for x, y in steps) and any(x < y for x, y in steps)
    out["touch"] = _any(_touches(b, i - k, ef, es) for k in range(V.PULLBACK_LOOKBACK))
    if ef[i] is not None and not np.isnan(o[i]) and not np.isnan(c[i]):
        out["green_close"] = bool(c[i] > o[i] and c[i] > ef[i])
    if i - V.AVG_VOL_WINDOW >= 0:
        before, now = v[i - V.AVG_VOL_WINDOW:i], v[i - V.LIGHT_VOL_WINDOW + 1:i + 1]
        if not np.isnan(before).any() and not np.isnan(now).any():
            out["light_volume"] = bool(before.mean() > 0 and now.mean() < before.mean())
    return out


def pullback_tests(o, h, l, c, v, i, fast, slow) -> dict:                                       # noqa: E741
    """Kell's six tests at bar `i` for the EMA pair `fast` / `slow` (spans), over one clean run."""
    b = _bars(o, h, l, c, v)
    px = _prices(b["c"])
    good = next((j for j, x in enumerate(px) if x is None), len(px))
    pad = [None] * (len(px) - good)
    ef, es = (V.ema_series(px[:good], n) + pad if good else pad for n in (fast, slow))
    sma = V.sma_series(px[:good], SMA_WINDOW) + pad if good else pad
    return _kell(b, i, ef, es, sma)


def _real_dip(b, k, ef, es, cross_i):
    """(test 8, touch bar): a touch bar of the 3-bar window, after the cross, whose close is at least MIN_PULLBACK_PCT
    under the highest high from the cross bar through the bar BEFORE it. The newest such bar is returned."""
    seen = []
    for j in range(k, max(cross_i, k - V.PULLBACK_LOOKBACK), -1):
        hit = _touches(b, j, ef, es)
        if hit is not True:
            seen.append(hit)
            continue
        high, close = b["h"][cross_i:j].max(), b["c"][j]                                        # NaN in = NaN out
        dip = None if np.isnan(high) or np.isnan(close) else bool(close <= high * (1 - V.MIN_PULLBACK_PCT / 100))
        if dip:
            return True, j
        seen.append(dip)
    return _any(seen), None


def first_pullback(o, h, l, c, v, s, slow, cross_i, end, *, need=PULLBACK_TESTS) -> dict:       # noqa: E741
    """The first bar after the cross at `cross_i` where every test in `need` holds, reading bars through `end` (inclusive)
    and none after it. {"state", "i", "touch_i", "failing"}:
      signal      `i` = the signal bar, `touch_i` = its dip bar
      cross_lost  `i` = the first close with the EMA9 at or under EMA `slow`
      unknown     a missing price or volume, a restart, or `end` past the last bar of the run; `i` = that bar, if any
      none_yet    `failing` = the tests not met on bar `end`
    `need` is for the study's side rows (spec §3.2); the signal is always all eight."""
    b, n = _bars(o, h, l, c, v), s["n"]
    ef, es, sma = s[f"ema{CROSS_FAST}"], s[f"ema{slow}"], s["sma50"]
    if b["c"].size != n:
        raise ValueError("bars and series differ in length")
    if not 0 <= cross_i < n or end < cross_i:
        raise ValueError("the read must start at a bar of the run and end at or after it")

    def out(state, i=None, touch_i=None, failing=()):
        return {"state": state, "i": i, "touch_i": touch_i, "failing": list(failing)}

    if ef[cross_i] is None or es[cross_i] is None:
        return out(UNKNOWN, cross_i)
    if not ef[cross_i] > es[cross_i]:
        raise ValueError("cross_i is not a bar with the EMA9 over the slow EMA")

    def tests_at(k):
        got = _kell(b, k, ef, es, sma)
        got["after_cross"] = k - cross_i >= V.PULLBACK_LOOKBACK
        got["real_dip"], touch = _real_dip(b, k, ef, es, cross_i)
        return got, touch

    for k in range(cross_i + 1, end + 1):
        if k >= n:
            return out(UNKNOWN)
        if any(np.isnan(b[key][k]) for key in "ohlcv") or ef[k] is None or es[k] is None \
                or _jump(b["c"][k - 1], b["c"][k]):
            return out(UNKNOWN, k)
        if ef[k] <= es[k]:
            return out(CROSS_LOST, k)
        if "after_cross" in need and k - cross_i < V.PULLBACK_LOOKBACK:
            continue
        if "green_close" in need and not (b["c"][k] > b["o"][k] and b["c"][k] > ef[k]):
            continue                                                  # one known failure settles the bar; the rest is saved
        got, touch = tests_at(k)
        values = [got[t] for t in need]
        if all(x is True for x in values):
            return out(SIGNAL, k, touch)
        if not any(x is False for x in values):                       # nothing fails, something cannot be read
            return out(UNKNOWN, k)
    got, _ = tests_at(end)
    return out(NONE_YET, failing=[t for t in need if got[t] is not True])


# ── the arms ────────────────────────────────────────────────────────────────────────────────────────────────────
def filters(facts, cuts) -> dict:                                                               # noqa: F811
    """The filters of either pair, read on the cross day. `cuts` = cutpoints.json, of which this reads
    {"x930" | "x921": {"slope_min": %/session, "spread_max": %}}; None = not set, so `fast` and `tight` are unknown."""
    cut = (cuts or {}).get(facts["pair"]) or {}
    over = lambda x: None if x is None else bool(x > 0)                                         # noqa: E731
    sl, slope_min = facts["slope"][CROSS_FAST], cut.get("slope_min")
    sp, spread_max = facts["spread_pct"], cut.get("spread_max")
    shrink = None if facts["spread_state"] == UNKNOWN else facts["spread_state"] == V.NARROWING
    return {
        "rise": facts["both_rising"],
        "fast": None if sl is None or slope_min is None else bool(sl >= slope_min),
        "macd": None if facts["macd_state"] == UNKNOWN else facts["macd_state"] == "above",
        "rs_qqq": over(facts["vs_qqq"]),
        "rs_sector": over(facts["vs_industry"]),
        "shrink": shrink,
        "tight": _all((None if sp is None or spread_max is None else bool(sp <= spread_max), shrink)),
        "all3": facts["all_rising"],
    }


def arms(facts, pullback, cuts) -> dict:                                                        # noqa: F811
    """{arm: True | False | None} for one cross (spec §3.4). None = an input is unknown; never False for unknown. The
    filtered arms are defined on the 9 × 30 cross, so a 9 × 21 cross answers `x921` only. `pullback` = `first_pullback`
    of the same cross, or None when it was not read."""
    if facts["pair"] == "x921":
        return {"x921": True}
    f = filters(facts, cuts)
    state = (pullback or {}).get("state", UNKNOWN)
    pb = None if state == UNKNOWN else state == SIGNAL
    full = _all(f[k] for k in FULL_FILTERS)
    out = {"x930": True, "pb": pb, "tight_all3": _all((f["tight"], f["all3"])), "full": full, "full_pb": _all((full, pb))}
    out.update({k: f[k] for k in ("rise", "fast", "macd", "rs_qqq", "rs_sector", "tight", "all3")})
    return {k: out[k] for k in ARMS if k in out}
