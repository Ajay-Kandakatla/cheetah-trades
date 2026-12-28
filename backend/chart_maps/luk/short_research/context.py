"""🥇 Luk short research — does a short fit its selection context? PURE: no fetch, no store, no clock.

`evaluate` returns one row per rule: ok True / False / None (not known), its value, what it needs, the date it was read
from, and whose rule it is. A required False rejects; else a required None is "unknown"; else no trigger is a "screen";
else "qualified". Unknown is never qualified. Context is never an entry: a screen waits for the 5-minute failed rally.

The pullback short asks for a broken leader in a weak tape. The parabolic short is judged by its own list and never
asked for weekly weakness. Weekly rules read complete weeks only. An inverse ETF never qualifies: a short there is a
bet the sector rises. Every number lives in `params.py`; nothing here is measured.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

from catalysts.medical import reaction as RX
from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as D
from chart_maps.luk import detectors as DT
from chart_maps.luk import weekly as W
from chart_maps.luk import weekly_params as WP
from chart_maps.luk.short_research import levels as LV
from chart_maps.luk.short_research import params as SP
from orderflow.signals import ema
from sepa.adr import adr_pct

VERDICTS = ("screen", "qualified", "rejected", "unknown")
INSTRUMENTS = ("stock", "sector_etf", "etf", "inverse_etf")
PRE, TRIGGER = "pre", "trigger"
NOT_KNOWN = "not known"
NO_TRIGGER = "no trigger yet"
INVERSE_TEXT = "a short here is a bet the sector rises"
VALUE_ONLY = "shown only"
UNMEASURED = " · UNMEASURED"

_W9 = f"ema{LC.LUK_WEEKLY_EMA}"
_B50 = LC.LUK_SHORT_BREAK_EMA
_FAST, _SLOW = LC.LUK_SHORT_PULLBACK_EMAS
_M = 1_000_000                              # a unit

# key -> (label, whose rule it is)
RULES = {
    "former_leader": ("Former leader", "IDEA LUK, RULE MINE 2:13:40-2:14:02: how names reach his watch list; he runs no scan for shorts"),
    "weekly_break": ("Weekly trend broke", "IDEA LUK, RULE MINE: any one of the four signs below"),
    "wk_failed_breakout": ("Failed weekly breakout", "IDEA LUK, RULE MINE 1:47:26: one July turn he read as a trend change"),
    "wk_pivot_lost": ("Weekly close under the prior pivot low", "ASKED, test MINE"),
    "wk_lower_high": ("Lower weekly high", "ASKED, test MINE"),
    "wk_bear_engulf": ("Weekly bearish engulfing", "MINE, not found as his"),
    "daily_emas_down": (f"Daily {', '.join(str(n) for n in SP.DAILY_EMAS)} EMA falling, {_FAST} under {_SLOW}",
                        "LUK 1:27:31 (9 down, under the 21); 21 and 50 falling ASKED"),
    "sector_or_market_weak": (f"Sector or {WP.LUK_WK_BENCH} under its {_B50} EMA",
                              "IDEA LUK, RULE MINE 1:27:16, 0:50:26: examples, never stated as a must"),
    "rel_20": (f"Weaker than {WP.LUK_WK_BENCH}, {SP.REL_REQUIRED} sessions", "ASKED"),
    "rel_5": (f"Against {WP.LUK_WK_BENCH}, {SP.REL_WINDOWS[0]} sessions", "ASKED"),
    "rel_vs_sector": ("Against its sector", "ASKED"),
    "sector_vs_market": (f"Sector against {WP.LUK_WK_BENCH}", "ASKED"),
    "liquid": ("Dollar volume", "MINE, a research default: he splits his watch list at $100M and $500M (-XRflzsd2H0 2:11:32), "
                               "never a rule on shorts"),
    "earnings_clear": ("No earnings close by", "IDEA LUK, RULE MINE YXWBRbXQGBk 20:41: about five days, about 95% of the "
                                               "time, on any trade; sessions are ours"),
    "not_extended_down": (f"Not extended under the weekly {LC.LUK_WEEKLY_EMA} EMA", "IDEA LUK, RULE MINE YXWBRbXQGBk 35:24: "
                          "shorting an already extended name is a little like chasing; the distance is ours"),
    "no_panic_flush": ("No fresh panic day", "IDEA LUK, RULE MINE QGPxe8TH27Y 1:00:10: he prefers not to short one week "
                                             "after a panic flush; the size and the wait are ours"),
    "rally_failed_5m": ("5-minute rally failed", "LUK 1:32:50"),
    "no_chase_day": ("Trigger close to the high of day", "MINE: his long rule mirrored"),
    "room": ("Room to the next low", "MINE, by analogy to his long partial"),
    "extended_up": (f"Extended over the weekly {LC.LUK_WEEKLY_EMA} EMA", "LUK 0:09:23: one gold trade; last complete week MINE"),
    "gap_up": ("Gapped up", "LUK 0:08:54-0:17:59: one gold trade"),
    "broke_vwap_1m": ("1-minute break under the open VWAP", "LUK 0:16:25"),
    "weekly_trend": ("Weekly trend", "MINE: a parabolic is not asked to be weak"),
    "ext_live": (f"Over the weekly {LC.LUK_WEEKLY_EMA} EMA, this week counted", "HOUSE: the detector's own number"),
    "coc": ("", "IDEA LUK, RULE MINE 1:22:21-1:22:27: one semis week"),
}
# key -> what is true of the stock when the rule is NOT met: a rejection names this, never the condition it missed
FAILED = {
    "former_leader": "Not a former leader",
    "weekly_break": "Weekly trend not broken",
    "daily_emas_down": f"Daily {', '.join(str(n) for n in SP.DAILY_EMAS)} EMA not all falling with {_FAST} under {_SLOW}",
    "sector_or_market_weak": f"Sector and {WP.LUK_WK_BENCH} not under the {_B50} EMA",
    "rel_20": f"Not weaker than {WP.LUK_WK_BENCH}, {SP.REL_REQUIRED} sessions",
    "liquid": f"Dollar volume under ${SP.LIQUID_MIN_USD / _M:,.0f}M a day",
    "earnings_clear": "Earnings close by",
    "not_extended_down": f"Too extended under the weekly {LC.LUK_WEEKLY_EMA} EMA",
    "no_panic_flush": "Fresh panic day",
    "rally_failed_5m": "5-minute rally did not fail",
    "no_chase_day": "Trigger too far under the high of day",
    "room": "Too little room to the next low",
    "extended_up": f"Not extended over the weekly {LC.LUK_WEEKLY_EMA} EMA",
    "gap_up": "Did not gap up",
    "broke_vwap_1m": "No 1-minute break under the open VWAP",
}
# the weekly engine writes some labels and needs in its builder's words; the same in plain ones, in this order
SETTING_WORDS = (
    (r"value only .*", VALUE_ONLY),
    (r"below_prior_low", "close under the prior week's low"),
    (r"below_w9", f"close under the weekly {LC.LUK_WEEKLY_EMA} EMA"),
    (r"over 1× \((\w+)\)", r"over its average (\1)"),
    (r"(over [\d.]+×) \((\w+)\)", r"\1 its average (\2)"),
    (r"\(per_session\)", "per session"),
    (r"\(total\)", "for the whole week"),
    (r"range over the max of", "range over that of"),
    (r" and close < open", ", closing under the open"),
    (r"complete week\(s\)", "full week(s)"),
    (r"prior 1 (full )?week\(s\)", r"prior \1week"),
    (r"week\(s\)", "weeks"),
)
BREAK_SIGNS = ("wk_failed_breakout", "wk_pivot_lost", "wk_lower_high", "wk_bear_engulf")


def failed_words(key: str, label: str) -> str:
    return FAILED.get(key) or f"{label}: not met"


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _pp(x) -> str:
    return NOT_KNOWN if x is None else f"{x:+.2f} pts"


def _row(key, ok, value, need, as_of, *, required=False, phase=PRE, implied=False, label=None, src=None) -> dict:
    words, tag = RULES.get(src or key, ("", ""))
    c = DT.crit(key, label or words, ok, value, need)
    c.update(phase=phase, required=required, shown=not required, implied=implied, as_of=as_of,
             src_text=tag + UNMEASURED)
    return c


# ── weekly signs (complete weeks only) ───────────────────────────────────────────────────────────────────────────
def _lookback(weeks: list) -> range:
    return range(max(len(weeks) - SP.WK_LOOKBACK_WEEKS, 0), len(weeks))


def _any_week(oks: dict, weeks, hit_text) -> tuple:
    """(ok, value, as_of) of a sign tested week by week: the latest week it held, else the last week looked at."""
    ok = W._combine(list(oks.values()), "any")
    if ok is True:
        j = max(k for k, v in oks.items() if v is True)
        return True, hit_text(j), weeks[j]["through"]
    return ok, NOT_KNOWN if ok is None else "none", weeks[-1]["through"] if weeks else None


def _failed_breakout(weeks: list) -> tuple:
    oks, level = {}, {}
    for j in _lookback(weeks):
        hit, _ = W.failed_breakout(weeks[:j + 1])
        if hit is None:
            oks[j] = False if j >= WP.LUK_WK_RESIST_MIN_WEEKS else None
        else:
            level[j] = hit["level"]
            oks[j] = not any(_D(w["c"]) > _D(level[j]) for w in weeks[j + 1:])
    return _any_week(oks, weeks, lambda j: f"failed at {level[j]:.2f}, week to {weeks[j]['through']}")


def _pivot_lost(weeks: list) -> tuple:
    lows, _ = LV.week_pivots(weeks)
    oks, pivot = {}, {}
    for j in _lookback(weeks):
        known = [p for i, p in lows if i + SP.FRACTAL_WINDOW <= j - 1]
        if not known:
            oks[j] = False
            continue
        pivot[j] = known[-1]
        oks[j] = _D(weeks[j]["c"]) < _D(known[-1]) <= _D(weeks[j - 1]["c"]) and _D(weeks[-1]["c"]) < _D(known[-1])
    return _any_week(oks, weeks, lambda j: f"closed {weeks[j]['c']:.2f} under {pivot[j]:.2f}, week to {weeks[j]['through']}")


def _lower_high(weeks: list) -> tuple:
    _, highs = LV.week_pivots(weeks)
    last = weeks[-1]["through"] if weeks else None
    if len(highs) < 2:
        return (False, "fewer than two weekly highs", last) if weeks else (None, NOT_KNOWN, None)
    (_, old), (i, new) = highs[-2:]
    seen = i + SP.FRACTAL_WINDOW
    ok = _D(new) < _D(old) and seen in _lookback(weeks)
    return ok, f"{old:.2f} then {new:.2f}, known {weeks[seen]['through']}", weeks[seen]["through"]


def _engulfing(weeks: list) -> tuple:
    oks = {}
    for j in _lookback(weeks):
        if not j:
            oks[j] = None
            continue
        a, b = weeks[j - 1], weeks[j]
        oks[j] = (_D(a["c"]) > _D(a["o"]) and _D(b["c"]) < _D(b["o"]) and _D(b["o"]) >= _D(a["c"])
                  and _D(b["c"]) <= _D(a["o"]) and not any(_D(w["c"]) > _D(b["h"]) for w in weeks[j + 1:]))
    return _any_week(oks, weeks, lambda j: f"week to {weeks[j]['through']}")


# ── daily and weekly numbers ─────────────────────────────────────────────────────────────────────────────────────
def _daily_emas(rows) -> tuple:
    if rows is None or len(rows) <= max(SP.DAILY_EMAS):
        return None, NOT_KNOWN
    lines = {n: ema(rows["close"], n) for n in SP.DAILY_EMAS}
    down = {n: _D(e.iloc[-1]) < _D(e.iloc[-2]) for n, e in lines.items()}
    under = _D(lines[_FAST].iloc[-1]) < _D(lines[_SLOW].iloc[-1])
    words = " · ".join(f"{n} {'down' if d else 'not down'}" for n, d in down.items())
    return all(down.values()) and under, f"{words} · {_FAST} {'under' if under else 'not under'} {_SLOW}"


def _ext_w9(rows, weeks) -> Optional[float]:
    """The last close over the last COMPLETE week's 9 EMA, in daily ranges (negative = under it); None."""
    base = weeks[-1].get(_W9) if weeks else None
    adr = adr_pct(rows, LC.LUK_ADR_SESSIONS) if rows is not None else None
    if not base or not adr:
        return None
    return (float(rows["close"].iloc[-1]) / base - 1) * 100 / adr


def _panic(rows, weeks) -> tuple:
    """(ok, value). A panic day falls FLUSH_DROP_ADR daily ranges from the prior close and closes under its open. It is
    over after FLUSH_WAIT_WEEKS complete weeks, or once a later high reaches the prior day's 21 EMA. `weeks` None = the
    weekly read is not usable."""
    if rows is None:
        return None, NOT_KNOWN
    n = len(rows)
    for i in range(n - 1, max(n - SP.FLUSH_LOOKBACK, 0) - 1, -1):
        adr = adr_pct(rows.iloc[:i], LC.LUK_ADR_SESSIONS)
        if not adr:
            return None, NOT_KNOWN
        prev, day = float(rows["close"].iloc[i - 1]), rows.iloc[i]
        drop = (prev - float(day["low"])) / prev * 100
        if _D(drop) < _D(SP.FLUSH_DROP_ADR * adr) or not _D(day["close"]) < _D(day["open"]):
            continue
        at = rows.index[i].date()
        line = ema(rows["close"], _SLOW)
        back = any(_D(rows["high"].iloc[k]) >= _D(line.iloc[k - 1]) for k in range(i + 1, n))
        label = W.week_label(at).isoformat()
        waited = None if weeks is None else sum(1 for w in weeks if w["week"] > label)
        ok = W._combine([back, None if waited is None else waited >= SP.FLUSH_WAIT_WEEKS], "any")
        since = (f"back at the {_SLOW} EMA" if back else NOT_KNOWN if waited is None else
                 f"{waited} full week{'' if waited == 1 else 's'} since")
        return ok, f"panic day {at.isoformat()}, {since}"
    return True, "none"


def _other_rows(frame, session):
    """A sector or market frame, only when it ends on the last market day and holds no split jump; else None."""
    rows = LV.prior_rows(frame, session)
    if rows is None or LV.last_date(rows) != D._prev_market_day(session).isoformat() or LV.jump_date(rows):
        return None
    return rows


def _under_50(rows) -> Optional[bool]:
    if rows is None or len(rows) < _B50:
        return None
    return bool(_D(rows["close"].iloc[-1]) < _D(ema(rows["close"], _B50).iloc[-1]))


def _earnings(doc, session, cutoff, instrument) -> tuple:
    """(ok, value, as_of). Not known when no doc, when it was fetched after `cutoff`, or when its date has passed."""
    if instrument != "stock":
        return True, "no earnings", None
    got = RX.as_et((doc or {}).get("fetched_at"))
    nxt = W._as_date((doc or {}).get("next_date"))
    if got is None or nxt is None:
        return None, "no date on file", None
    stamp = got.isoformat()
    if got > cutoff:
        return None, "date read after the trigger", stamp
    if nxt < session:
        return None, f"date on file has passed, {nxt.isoformat()}", stamp
    return nxt > RX.add_market_days(session, SP.EARN_BLOCK_SESSIONS), f"next report {nxt.isoformat()}", stamp


# ── the trigger ──────────────────────────────────────────────────────────────────────────────────────────────────
def _same_price(a, b) -> bool:
    x, y = D._f(a), D._f(b)
    return x is not None and y is not None and _D(x) == _D(y)


def _read_rows(trigger, keys) -> tuple:
    """(ok, value) of rows the detector already judged. Not known when the saved read is not this trigger."""
    read = trigger.get("read") or {}
    if not (_same_price(read.get("trigger"), trigger.get("trigger")) and _same_price(read.get("stop"), trigger.get("stop"))):
        return None, "the saved read is not this trigger"
    found = {c.get("key"): c for c in read.get("criteria") or []}
    rows = [found.get(k) or {} for k in keys]
    return W._combine([r.get("ok") for r in rows], "all"), " · ".join(str(r.get("value") or NOT_KNOWN) for r in rows)


def _chase(trigger) -> tuple:
    t, s = D._f(trigger.get("trigger")), D._f(trigger.get("stop"))
    if t is None or s is None or s <= 0:
        return None, NOT_KNOWN
    pct = (_D(s) - _D(t)) / _D(s) * 100
    return pct <= _D(SP.NO_CHASE_DAY_PCT), f"{pct:.2f}% under the high of day"


def _room(trigger, levels, usable, setup) -> tuple:
    if not usable or levels["state"] != LV.LV_OK:
        return None, LV.NOT_KNOWN
    t, s = D._f(trigger.get("trigger")), D._f(trigger.get("stop"))
    if t is None or s is None or not _D(s) > _D(t):
        return None, NOT_KNOWN
    near = LV.nearest_below(levels["levels"], t)
    if near is None:
        if setup == LV.PARABOLIC:
            return None, f"the daily {_SLOW} EMA is not under the trigger"
        return True, f"no prior low under it in {levels['sessions_n']} sessions"
    r = (_D(t) - _D(near["price"])) / (_D(s) - _D(t))
    return r >= _D(SP.ROOM_MIN_R), f"{r:.1f}R to {near['price']:.2f}, {near['label']}"


# ── the rows ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _tape_rows(rows, session, instrument, sector_etf, sector_frame, bench_frame, *, required) -> tuple:
    """(criteria, relative) — sector, market and relative strength. All not known on an inverse ETF."""
    bench = WP.LUK_WK_BENCH
    as_of = LV.last_date(rows)
    inverse = instrument == "inverse_etf"
    usable = rows is not None and not inverse
    sector = _other_rows(sector_frame, session) if usable else None
    market = _other_rows(bench_frame, session) if usable else None
    weak = {sector_etf or "sector": _under_50(sector), bench: _under_50(market)}
    rel = W.relative(*(W.rel_basis(x, []) for x in (rows if usable else None, sector, market)), windows=SP.REL_WINDOWS)
    by = {r["window"]: r for r in rel}

    def vs_bench(n):
        a, b = by[f"{n}d"]["stock_pct"], by[f"{n}d"]["bench_pct"]
        return None if a is None or b is None else round(a - b, 2)

    def both(key):
        return " · ".join(f"{n}d {_pp(by[f'{n}d'][key])}" for n in SP.REL_WINDOWS)

    state = {True: "under", False: "not under", None: NOT_KNOWN}
    d20, d5 = vs_bench(SP.REL_REQUIRED), vs_bench(SP.REL_WINDOWS[0])
    text = (lambda v: INVERSE_TEXT) if inverse else (lambda v: v)
    # an inverse ETF must never qualify, so its unknown sector row is asked for on both setups
    return [_row("sector_or_market_weak", W._combine(list(weak.values()), "any"),
                 text(" · ".join(f"{k} {state[v]}" for k, v in weak.items())), "either one", as_of,
                 required=required or inverse),
            _row("rel_20", None if d20 is None else d20 < 0, text(_pp(d20)), "under 0", as_of, required=required),
            _row("rel_5", None, text(_pp(d5)), VALUE_ONLY, as_of),
            _row("rel_vs_sector", None, text(both("stock_vs_sector")), VALUE_ONLY, as_of),
            _row("sector_vs_market", None, text(both("sector_vs_bench")), VALUE_ONLY, as_of)], rel


def _liquid(rows) -> dict:
    usd = W.liquidity(rows)["adv_usd"]
    return _row("liquid", None if usd is None else _D(usd) >= _D(SP.LIQUID_MIN_USD),
                NOT_KNOWN if usd is None else f"${usd / _M:,.1f}M a day",
                f"${SP.LIQUID_MIN_USD / _M:,.0f}M, {LC.LUK_AVG_VOL_SESSIONS}-session mean", LV.last_date(rows), required=True)


def _in_words(text: str) -> str:
    for pattern, words in SETTING_WORDS:
        text = re.sub(pattern, words, text)
    return text


def _coc_rows(weekly, week_of) -> list:
    rows = weekly["coc"] if week_of else W.coc([], None)
    return [_row(c["key"], c["ok"], c["value"], _in_words(c["need"]), week_of, label=_in_words(c["label"]), src="coc") for c in rows]


def _pullback_pre(rows, weekly, weeks, week_of) -> list:
    """`weeks` None = weekly read not usable."""
    day = LV.last_date(rows)
    wk = weeks or []
    signs = [f(wk) if wk else (None, NOT_KNOWN, None)
             for f in (_failed_breakout, _pivot_lost, _lower_high, _engulfing)]
    broke = W._combine([s[0] for s in signs], "any")
    hits = [RULES[k][0] for k, s in zip(BREAK_SIGNS, signs) if s[0] is True]
    tiers = (weekly.get("tier_history") or {}) if wk else {}
    lead = tiers.get("former_lead")
    ext = _ext_w9(rows, wk)
    panic_ok, panic = _panic(rows, weeks)
    emas_ok, emas = _daily_emas(rows)
    span = f"in the last {SP.WK_LOOKBACK_WEEKS} full weeks"
    out = [_row("former_leader", lead, NOT_KNOWN if lead is None else
                f"last lead day {tiers['last_lead_date'] or 'none'}, now {tiers['current']}",
                f"once over the {' and '.join(str(n) for n in LC.LUK_TIER_EMAS)} EMA, not now", day, required=True),
           _row("weekly_break", broke, ", ".join(hits) or ("none" if broke is False else NOT_KNOWN),
                f"any one {span}", week_of, required=True)]
    out += [_row(k, ok, value, span, at) for k, (ok, value, at) in zip(BREAK_SIGNS, signs)]
    out += [_row("daily_emas_down", emas_ok, emas, "all down", day, required=True, implied=True),
            _row("not_extended_down", None if ext is None else _D(ext) > _D(-SP.EXT_DOWN_MAX_ADR),
                 NOT_KNOWN if ext is None else f"{ext:+.2f} daily ranges", f"over -{SP.EXT_DOWN_MAX_ADR:g}", week_of,
                 required=True),
            _row("no_panic_flush", panic_ok, panic,
                 f"none in {SP.FLUSH_LOOKBACK} sessions, or {SP.FLUSH_WAIT_WEEKS} full weeks since, or back at the {_SLOW} EMA",
                 day, required=True)]
    return out


def _parabolic_pre(rows, facts, weeks, week_of) -> list:
    ext = _ext_w9(rows, weeks or [])
    live = D._f((facts or {}).get("ext_w9_adr"))
    mult = LC.LUK_PARABOLIC_ADR_MULT
    return [_row("extended_up", None if ext is None else _D(ext) >= _D(mult),
                 NOT_KNOWN if ext is None else f"{ext:+.2f} daily ranges", f"{mult:g} or more", week_of, required=True,
                 implied=True),
            _row("weekly_trend", None, "not asked, a strong weekly trend is expected", VALUE_ONLY, week_of),
            _row("ext_live", None, NOT_KNOWN if live is None else
                 f"{live:+.2f} daily ranges, counts this week so far, not used", VALUE_ONLY, LV.last_date(rows))]


def _trigger_rows(setup, trigger, levels, usable) -> list:
    at = (trigger or {}).get("entry_bar_t")
    if setup == LV.PULLBACK:
        tests = [("rally_failed_5m", lambda: _read_rows(trigger, ("rally", "trigger_break")), "rally, then a break"),
                 ("no_chase_day", lambda: _chase(trigger), f"{SP.NO_CHASE_DAY_PCT:g}% or less")]
    else:
        tests = [("gap_up", lambda: _read_rows(trigger, ("gap_up",)), "an open over the prior close"),
                 ("broke_vwap_1m", lambda: _read_rows(trigger, ("trigger_break",)), "close under it and the prior low")]
    tests.append(("room", lambda: _room(trigger, levels, usable, setup), f"{SP.ROOM_MIN_R:g}R or more"))
    out = []
    for key, test, need in tests:
        ok, value = test() if trigger else (None, NO_TRIGGER)
        out.append(_row(key, ok, value, need, at, required=True, phase=TRIGGER))
    return out


# ── verdict ──────────────────────────────────────────────────────────────────────────────────────────────────────
def verdict_of(criteria: list, has_trigger: bool) -> tuple:
    """(verdict, failed keys, unknown keys) from the required rows; trigger rows count only with a trigger."""
    asked = [c for c in criteria if c["required"] and (has_trigger or c["phase"] == PRE)]
    failed = [c["key"] for c in asked if c["ok"] is False]
    unknown = [c["key"] for c in asked if c["ok"] is not True and c["ok"] is not False]
    verdict = "rejected" if failed else "unknown" if unknown else "qualified" if has_trigger else "screen"
    return verdict, failed, unknown


def _verdict_text(verdict, failed, unknown, criteria) -> str:
    label = {c["key"]: c["label"] for c in criteria}
    if verdict == "rejected":
        return "Rejected: " + ", ".join(failed_words(k, label[k]) for k in failed)
    if verdict == "unknown":
        return "Not known: " + ", ".join(label[k] for k in unknown)
    return "Fits the context" if verdict == "qualified" else "Screen only, no trigger yet"


def evaluate(*, setup, symbol, session: date, facts, frame, gate, levels, sector_etf, sector_frame, bench_frame,
             earnings, instrument, trigger=None, now) -> dict:
    """ContextResult. `now` = the trigger time (the session's open for a screen), the same value `frame_gate` was given.
    `trigger` = None or {"at", "entry_bar_t", "trigger", "stop", "read": the detector's own read of this setup}."""
    if setup not in LC.LUK_SHORT_SETUPS:
        raise ValueError(f"unknown short setup {setup!r}")
    if instrument not in INSTRUMENTS:
        raise ValueError(f"unknown instrument {instrument!r}")
    session = D._as_date(session)
    pullback = setup == LV.PULLBACK
    rows = LV.prior_rows(frame, session) if gate["daily_ok"] else None
    weekly = gate["weekly"]
    weeks = gate["weeks"] if rows is not None and gate["weekly_ok"] else None
    week_of = weeks[-1]["through"] if weeks else None
    read_at = RX.as_et(now)
    trigger_at = RX.as_et(trigger["at"]) if trigger else None
    if instrument == "sector_etf":
        sector_etf, sector_frame = symbol, frame
    tape, relative = _tape_rows(rows, session, instrument, sector_etf, sector_frame, bench_frame, required=pullback)
    clear, value, fetched = _earnings(earnings, session, trigger_at or read_at, instrument)
    criteria = _pullback_pre(rows, weekly, weeks, week_of) if pullback else _parabolic_pre(rows, facts, weeks, week_of)
    criteria += tape
    criteria += [_liquid(rows), _row("earnings_clear", clear, value, f"more than {SP.EARN_BLOCK_SESSIONS} sessions away",
                                     fetched, required=True)]
    criteria += _coc_rows(weekly, week_of)
    criteria += _trigger_rows(setup, trigger, levels, rows is not None and (weeks is not None or not pullback))
    verdict, failed, unknown = verdict_of(criteria, bool(trigger))
    return {"version": SP.CTX_VERSION, "fingerprint": SP.fingerprint("context"), "setup": setup, "symbol": symbol,
            "session": session.isoformat(), "instrument": instrument, "verdict": verdict,
            "verdict_text": _verdict_text(verdict, failed, unknown, criteria), "criteria": criteria, "failed": failed,
            "unknown": unknown, "frame_state": gate["state"], "as_of": gate["as_of"], "levels": levels,
            "relative": relative,
            "weekly": {"state": weekly["state"], "last_week": week_of, "failed_breakout": weekly["failed_breakout"],
                       "tier": (weekly["tier_history"] or {}).get("current")},
            "sector_etf": sector_etf, "trigger_at": trigger_at.isoformat() if trigger_at else None,
            "read_at": read_at.isoformat() if read_at else None}
