"""🇯🇵 BNF 25-day dip — a Chart Maps table (2026-12-10). 🔴 Outside Gajjala. Display only.

Ajay 2026-12-10: "Creat a new tab for BNF's strategy" — after the report that the quick test shows a LEAD that is not
proven; the tab ships WITH that honesty line.

THE DETECTOR is chart_maps.bnf_dip (BD) — the same module the shipped study imports. Rules: close at least
BD.DEV_MIN_PCT under its BD.SMA_N-day average (BNF's numbers); a signal candle the same day (volume at least BD.VOL_MULT x
its prior BD.VOL_N-day average and a lower wick at least BD.WICK_MIN_FRAC of the range — Cheetah defaults, HIS CALL);
the measured trade buys that close, stop = that day's low, target = the average.

READ ORDER, one clean CLOSED frame per name: no bars -> short (under BD.MIN_BARS) -> stale (last bar before
KL.prev_market_day) -> a one-session close move the price layer calls impossible (FAL._suspect) -> ok. A name that fails
a step is HELD OUT: counted and named, never a row. An ok name is a row when its last close is a dip: section "signal"
when that close is a signal candle, else "watch". Each ok read also counts the last BD.MIN_BARS market days on which the
name has no bar (`missing_sessions`) — the name is still read and listed, marked "gap".

UNIVERSE: cached stock/ADR symbols with known reference type, independently of SEPA filters. Frames: one
cached read per chunk, never a fetch. The old SEPA study population was different.

THE MEMO: one background build per session key, independent of SEPA scan generations; stale-while-revalidate inside
a session; an older
session is never served. WRITES NOTHING. Never pushes, never gates, never sizes, never enters a lane.

SERVED NUMBERS come from BD, a house constant, a count, or one of two json files written by the study script:
MEASURED_FILE (the 2026-12-09 run he was shown, parsed from its results file) and RERUN_FILE (the re-run with the
many-draw comparison and the missing-session check; may be absent). No measured figure is typed in this file.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from chart_maps import bnf_dip as BD
from chart_maps import bnf_universe as BU
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from sepa import adr as ADR
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.bnf_dip_tab")

MARK = "\U0001F1EF\U0001F1F5"                 # 🇯🇵 (two code points) — HIS CALL #15
TAB_KEY = "bnf_dip"
TAB_LABEL = f"{MARK} BNF {BD.SMA_N}-day dip"
API_PATH = "/chart-maps/bnf-dip"
STATES = ("ok", "no_bars", "short", "stale", "suspect")     # read order: no_bars -> short -> stale -> suspect -> ok
SECTIONS = ("signal", "watch")                               # common watch adapter / entry-like sections
RECOVERED = "recovered"
DISPLAY_SECTIONS = SECTIONS + (RECOVERED,)
RECOVERY_SESSIONS = 5       # display only: inspect the five prior completed market sessions
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
MEASURED_FILE = SCRIPTS / "bnf_25dma_measured.json"          # the 12-09 run he was shown — parsed, never typed
RERUN_FILE = SCRIPTS / "bnf_25dma_rerun.json"                # the re-run: many draws + the missing-session check; may be absent
GLITCH_RATIO = FAL.GLITCH_RATIO     # imported, never typed (words only; the test is FAL._suspect)
YEAR_BARS = FAL.YEAR_BARS           # imported, never typed (words only)
UNREAD_LINES_MAX = OT.UNREAD_LINES_MAX      # per state; display cap — counts stay whole
FRAMES_CHUNK = OT.FRAMES_CHUNK              # transport, not a rule
MEMO_TTL_SEC = FAL.MEMO_TTL_SEC             # cache freshness, NOT a rule
FAIL_RETRY_SEC = FAL.FAIL_RETRY_SEC
WARM_RETRY_SEC = OT.WARM_RETRY_SEC
NO_BARS_TEXT = OT.NO_BARS_TEXT

_memo: dict = {}                # (session_iso, scan_key) -> entry; ONE entry held after any store
_warming: set = set()
_failures: dict = {}            # key -> (ts, reason)
_warm_started: dict = {}        # key -> time.time() of the build in flight; cleared with `_warming` (🔄 2026-12-10)
_lock = threading.Lock()

# ---------------------------------------------------------------------------
# served words that carry no number
# ---------------------------------------------------------------------------
HEADLINE = "\U0001F534 Outside Gajjala — LEAD, not proven."
HONESTY_LINE = ("LEAD, not proven. Most trades lose; a few big winners carry it. Survivorship — only names in the "
                "old SEPA scan were tested; delisted, dropped and thinned-out names are missing. The expanded cached "
                "stock universe and recovered list are unmeasured. Not a Gajjala rule. Not advice.")
NOT_AVAILABLE_LINE = "The measured study is not available."
NOT_RUN_LINE = "The re-run (many-draw comparison, missing-session check) has not been run."
CLEAN_DRAWS_NOT_RUN = ("The same comparison on the trades that exit on consecutive sessions only has not been run — "
                       "the figures above include the trades whose fill is unknown.")
DISPLAY_ONLY_LINE = "Display only — no alert, no lane, no order."
SCOPE_LINE = ("The table lists every signal day. The measured trades are one open position per name — a signal inside "
              "an open trade was not counted — and a name under \U0001F440 may have printed its signal candle on an "
              "earlier close.")


# ---------------------------------------------------------------------------
# sources (each injectable; the defaults only READ)
# ---------------------------------------------------------------------------
def _cache_key() -> str:
    # Independent of SEPA's hourly generation. Session roll, TTL and manual refresh handle cached price changes.
    return "bnf-stock-cache-v1"


def _scan_source():
    return BU.scan_source()


def _frames_source(symbols) -> dict:
    return BU.frames_source(symbols)


# ---------------------------------------------------------------------------
# the house calendar (PURE apart from market_hours.reminder)
# ---------------------------------------------------------------------------
def _as_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return datetime.fromisoformat(str(d)[:10]).date()


def bar_dates(frame) -> list:
    """The ET calendar date of every bar of `frame`, in frame order."""
    if frame is None or len(frame) == 0:
        return []
    return [ts.date() for ts in KL._norm_index(frame)]


def session_days(end: date, n: int) -> list:
    """The n market days ending at `end` (the market day on or before it), oldest first."""
    if n <= 0:
        return []
    d = KL.prev_market_day(_as_date(end) + timedelta(days=1))
    out = [d]
    while len(out) < n:
        d = KL.prev_market_day(d)
        out.append(d)
    return out[::-1]


def calendar_from() -> date:
    """Jan 1 of the first year the house holiday list holds; before it a session cannot be checked."""
    from market_hours.reminder import ALL_HOLIDAYS
    return date(min(int(str(s)[:4]) for s in ALL_HOLIDAYS), 1, 1)


def consecutive_sessions(days) -> Optional[bool]:
    """True: each date is the market day after the one before. None: the first date is before calendar_from()."""
    ds = [_as_date(d) for d in days]
    if not ds:
        return True
    if ds[0] < calendar_from():
        return None
    return all(KL.prev_market_day(b) == a for a, b in zip(ds, ds[1:]))


def missing_sessions(dates, want) -> int:
    """How many of the market days `want` are absent from `dates`."""
    have = {_as_date(d) for d in dates}
    return sum(1 for d in want if _as_date(d) not in have)


# ---------------------------------------------------------------------------
# one name
# ---------------------------------------------------------------------------
_READ_KEYS = ("close", "sma25", "dev_pct", "vol_x", "wick_pct", "entry", "stop", "target", "risk_pct", "reward_pct",
              "reward_risk")


def _liquid(good) -> Optional[bool]:
    """The scan's own liquidity check, guarded as the Oversold tab guards it: unknown -> None, never a guess."""
    try:
        liq = ADR.liquidity_check(good) or {}
    except Exception:                                           # noqa: BLE001
        liq = {}
    if liq.get("reason") == "insufficient history" or OT._num(liq.get("avg_dollar_vol")) is None:
        return None
    return bool(liq.get("liquid"))


def _recent_dip(good, wanted_days) -> Optional[dict]:
    """Last prior completed dip within the display window; no current signal."""
    if len(good) <= BD.MIN_BARS:
        return None
    ordered = good.sort_index()
    unique = ordered[~ordered.index.duplicated(keep="last")]
    p = BD.prep(unique.tail(BD.MIN_BARS + RECOVERY_SESSIONS))
    mask = BD.dip_mask(p)
    dates = bar_dates(p)
    for i in range(len(p) - 2, BD.MIN_BARS - 2, -1):
        if dates[i] in wanted_days and bool(mask.iloc[i]):
            return {"last_dip_as_of": dates[i].isoformat(),
                    "last_dip_dev_pct": round(float(p["dev"].iloc[i]) * 100, 2)}
    return None


def read_one(sym: str, df, session: date, want=None) -> dict:
    """ONE clean closed frame; every later step reads `good` only. Order: no_bars -> short -> stale -> suspect -> ok."""
    out = {"symbol": str(sym or "").strip().upper(), "state": "no_bars", "reason": NO_BARS_TEXT, "as_of": None,
           "n_bars": None, "dip": False, "signal": False, "liquid": None, "missing_sessions": None,
           **{k: None for k in _READ_KEYS}}
    try:
        closed = KL.closed_frame(df, session) if df is not None else None
    except Exception:                                           # noqa: BLE001
        closed = None
    good = OT.clean_frame(closed)
    if good is None:
        return out
    as_of = KL._norm_index(good)[-1].date()
    out.update({"as_of": as_of.isoformat(), "n_bars": int(len(good))})
    if len(good) < BD.MIN_BARS:
        out.update({"state": "short", "reason": f"{len(good)} sessions — {BD.MIN_BARS} needed"})
        return out
    if as_of < KL.prev_market_day(session):
        out.update({"state": "stale", "reason": f"last bar {as_of.isoformat()}"})
        return out
    pair = FAL._suspect(good)
    if pair is not None:
        out.update({"state": "suspect", "reason": OT.jump_text(pair)})
        return out
    rd = BD.read_last(good) or {}
    if want is None:
        want = session_days(KL.prev_market_day(session), BD.MIN_BARS)
    out.update({"state": "ok", "reason": None, "dip": bool(rd.get("dip")), "signal": bool(rd.get("signal")),
                **{k: rd.get(k) for k in _READ_KEYS}, "liquid": _liquid(good),
                "missing_sessions": missing_sessions(bar_dates(good.tail(BD.MIN_BARS)), want)})
    if not out["dip"] and rd.get("dev_pct") is not None:
        prior_days = set(want[-(RECOVERY_SESSIONS + 1):-1])
        out["recovered"] = _recent_dip(good, prior_days)
    return out


# ---------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------
_ROW_KEYS = ("as_of",) + _READ_KEYS + ("liquid", "missing_sessions")


def _order(r: dict) -> tuple:
    return (DISPLAY_SECTIONS.index(r["section"]), r["dev_pct"] if r["dev_pct"] is not None else 0.0, r["symbol"])


def build(session: date, *, scan_fn=None, frames_fn=None) -> dict:
    scan = (scan_fn or _scan_source)()
    rows_by_sym, _skipped, scan_meta = OT.scan_universe(scan)
    universe = list(rows_by_sym)
    coverage = scan.get("bnf_coverage") if isinstance(scan, dict) else None
    frames_fn = frames_fn or _frames_source
    want = session_days(KL.prev_market_day(session), BD.MIN_BARS)
    reads: list = []
    held: list = []
    rows: list = []
    n_frames = 0
    for i in range(0, len(universe), FRAMES_CHUNK):
        chunk = universe[i:i + FRAMES_CHUNK]
        frames = frames_fn(chunk) or {}
        for s in chunk:
            df = frames.get(s)
            if df is not None and len(df):
                n_frames += 1
            rd = read_one(s, df, session, want)
            ok = rd["state"] == "ok"
            reads.append({"symbol": s, "state": rd["state"],
                          "gappy": bool(ok and (rd["missing_sessions"] or 0) > 0)})
            if not ok:
                held.append({"symbol": s, "state": rd["state"], "reason": rd["reason"]})
                continue
            recovered = rd.get("recovered")
            if not rd["dip"] and not recovered:
                continue
            srow = rows_by_sym.get(s) or {}
            row = {"symbol": s, "name": OT._str(srow.get("name")), "is_etf": bool(srow.get("is_etf")),
                   "section": "signal" if rd["signal"] else "watch" if rd["dip"] else RECOVERED}
            row.update({k: rd[k] for k in _ROW_KEYS})
            if row["section"] == RECOVERED:
                row.update(recovered)
            rows.append(row)
        del frames
    if universe and n_frames == 0:
        raise RuntimeError(f"no cached bars for any of {len(universe):,} names")
    rows.sort(key=_order)
    gen = OT._et_dt(scan_meta.get("generated_at"))
    return {"built_ts": time.time(), "session_iso": session.isoformat(), "scan_key": _cache_key(),
            "scan_meta": {"generated_at": scan_meta.get("generated_at"), "as_of": gen.isoformat() if gen else None},
            "reads": reads, "held": held, "rows": rows, "coverage": coverage}


# ---------------------------------------------------------------------------
# words — every string that carries a number is built at CALL time
# ---------------------------------------------------------------------------
def thresholds() -> dict:
    return {"sma_n": BD.SMA_N, "dev_min_pct": BD.DEV_MIN_PCT, "vol_n": BD.VOL_N, "vol_mult": BD.VOL_MULT,
            "wick_min_pct": BD.WICK_MIN_FRAC * 100, "min_bars": BD.MIN_BARS}


def sections_block(counts: dict, expected_as_of: str) -> list:
    c = counts or {}
    return [{"key": "signal", "label": "✅ Signal candle", "count": int(c.get("signal") or 0),
             "empty": f"No signal candle on the {expected_as_of} close."},
            {"key": "watch", "label": f"\U0001F440 {BD.DEV_MIN_PCT:g}%+ under — no signal candle on this close",
             "count": int(c.get("watch") or 0),
             "empty": (f"No name is {BD.DEV_MIN_PCT:g}%+ under its {BD.SMA_N}-day average without a signal candle "
                       f"on the {expected_as_of} close.")},
            {"key": RECOVERED, "label": f"Recently recovered — prior {RECOVERY_SESSIONS} sessions, watch only",
             "count": int(c.get(RECOVERED) or 0),
             "empty": "No recently recovered names on this close."}]


def rule_lines() -> list:
    wk = BD.WICK_MIN_FRAC * 100
    return [
        f"1. Close at least {BD.DEV_MIN_PCT:g}% under its {BD.SMA_N}-day average — BNF's numbers (the video).",
        (f"2. Signal candle, same day: volume at least {BD.VOL_MULT:g}× its prior {BD.VOL_N}-day average, and a lower "
         f"wick at least {wk:g}% of the day's range. The video says “volume spike” and “long lower "
         f"wick”; {BD.VOL_MULT:g}×, {BD.VOL_N} days and {wk:g}% are Cheetah defaults — yours to change."),
        (f"3. The measured trade: buy that day's close. Stop = that day's low. Target = the {BD.SMA_N}-day average; "
         "it moves every day — shown as of that close."),
        (f"Closed daily bars only. A signal shows here from {KL.ROLL_AT:%H:%M} ET that evening and through the next "
         "session. “Signal close” is the price the trade was measured at — it has passed; a later entry was "
         "not measured."),
        SCOPE_LINE,
        DISPLAY_ONLY_LINE,
    ]


def _load(path: Path) -> Optional[dict]:
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:                                           # noqa: BLE001
        return None
    return got if isinstance(got, dict) else None


def _n(x) -> float:
    """A finite number or KeyError — a missing or damaged field makes its whole block unavailable."""
    v = OT._num(x)
    if v is None:
        raise KeyError("number")
    return v


def _i(x) -> int:
    v = _n(x)
    if v != int(v):
        raise KeyError("integer")
    return int(v)


def _ci(x) -> tuple:
    if not isinstance(x, (list, tuple)) or len(x) != 2:
        raise KeyError("ci")
    return _n(x[0]), _n(x[1])


def _s(x) -> str:
    if not isinstance(x, str) or not x.strip():
        raise KeyError("string")
    return x.strip()


def _d(m: dict, k: str) -> dict:
    v = m[k]
    if not isinstance(v, dict):
        raise KeyError(k)
    return v


def _spans(lo: float, hi: float) -> str:
    return ", spans zero" if lo < 0 < hi else ""


def _measured_lines(m: dict) -> list:
    """Lines 1-7 from the 12-09 json; raises KeyError on any missing / damaged field."""
    p = _d(m, "primary")
    lo, hi = _ci(p["ci_pct"])
    out = [(f"MEASURED {_s(m['run_date'])} — quick run on that day's scan names ({_i(m['universe_n']):,} by its notes; "
            f"the names actually read were not saved), up to {_n(m['years_max']):g} years of daily bars: "
            f"{_i(p['n'])} trades, {_n(p['avg_pct']):+.2f}% a trade after {_n(m['cost_pct']):g}% cost "
            f"(95% CI {lo:+.2f} to {hi:+.2f}, by week). Median {_n(p['median_pct']):+.1f}%. "
            f"{_n(p['won_pct']):g}% won, {_n(p['stop_pct']):g}% hit the stop.")]
    a, b = sorted((_n(m["diff_vs_printed_placebo_pct"]), _n(m["diff_vs_matched_pct"])))
    out.append(f"The candle's share — against the same dip with no signal candle and the same stop width: {a:+.2f}% "
               f"and {b:+.2f}% a trade on two random draws of that comparison. One draw each, so no interval is shown.")
    items = []
    for it in m["minus_top"]:
        lo, hi = _ci(it["ci_pct"])
        items.append(f"{_i(it['k'])} out {_n(it['avg_pct']):+.2f}% (CI {lo:+.2f} to {hi:+.2f}{_spans(lo, hi)})")
    if not items:
        raise KeyError("minus_top")
    out.append("Without its best trades: " + " · ".join(items) + ".")
    items = []
    for it in m["halves"]:
        lo, hi = _ci(it["ci_pct"])
        items.append(f"{_s(it['half'])} {_n(it['avg_pct']):+.2f}% (CI {lo:+.2f} to {hi:+.2f}{_spans(lo, hi)})")
    if not items:
        raise KeyError("halves")
    out.append("By half of the dates: " + " · ".join(items) + ".")
    items = [f"{_n(it['dev_pct']):g}% {_n(it['avg_pct']):+.2f}% vs {_n(it['placebo_avg_pct']):+.2f}%"
             for it in m["depth_ladder"]]
    if not items:
        raise KeyError("depth_ladder")
    out.append("By depth under the average, signal candle vs the same dip with none: " + " · ".join(items)
               + ". A deeper dip sits farther from its target, so both rise.")
    lz = _d(m, "loose")
    lo, hi = _ci(lz["ci_pct"])
    out.append(f"Looser candle ({_n(lz['vol_mult']):g}× volume, {_n(lz['wick_pct']):g}% wick): "
               f"{_n(lz['avg_pct']):+.2f}% (CI {lo:+.2f} to {hi:+.2f}) against {_n(lz['placebo_avg_pct']):+.2f}% for "
               "the same dip with no candle.")
    out.append(f"{_i(m['variants_looked_at'])} variants were looked at. No delisted names, no out-of-sample split — "
               "a frozen study is still owed.")
    return out


def _clean_draws_text(mc) -> str:
    """The many-draw comparison on the clean trades only (no exit across a missing session), next to the full one so
    the served words never claim more than the clean trades show. Absent / null -> the not-run words, no number;
    present but damaged -> KeyError (the whole re-run block becomes unavailable)."""
    if mc is None:
        return CLEAN_DRAWS_NOT_RUN
    if not isinstance(mc, dict):
        raise KeyError("multi_seed_clean")
    seeds = _i(mc["seeds"])
    return (f"On the {_i(mc['n'])} trades that exit on consecutive sessions only: {_n(mc['diff_mean_pct']):+.2f}% on "
            f"average, from {_n(mc['diff_min_pct']):+.2f}% to {_n(mc['diff_max_pct']):+.2f}%; "
            f"{_i(mc['above_zero'])} of {seeds} draws clear zero.")


def _rerun_lines(r: dict) -> list:
    """Lines 8-10 from the re-run json; raises KeyError on any missing / damaged field."""
    p = _d(r, "primary")
    ms = _d(r, "multi_seed")
    pc = _d(r, "path_check")
    lo, hi = _ci(p["ci_pct"])
    n = _i(p["n"])
    out = [(f"RE-RUN {_s(r['run_date'])}, bars through {_s(r['end'])}: {_i(r['frames_read']):,} names read, "
            f"{_i(r['eligible_names']):,} with {_i(r['min_rows'])}+ usable sessions; {n} trades, "
            f"{_n(p['avg_pct']):+.2f}% a trade (95% CI {lo:+.2f} to {hi:+.2f}, by week).")]
    seeds = _i(ms["seeds"])
    draws = (f"The candle's share over {seeds} random draws: {_n(ms['diff_mean_pct']):+.2f}% a trade on average, "
             f"from {_n(ms['diff_min_pct']):+.2f}% to {_n(ms['diff_max_pct']):+.2f}%; {_i(ms['above_zero'])} of "
             f"{seeds} draws clear zero on their own interval.")
    out.append(draws + " " + _clean_draws_text(r.get("multi_seed_clean")))
    clean = _d(pc, "clean")
    m_n = _i(clean["n"])
    head = (f"{_i(pc['crosses_hole_n'])} of the {n} trades exit across a missing session — the fill there is "
            "unknown. Without them: ")
    if clean.get("avg_pct") is None:                         # the study prints no average for too few trades
        line = head + f"{m_n} trades — too few for an average."
    else:
        clo, chi = _ci(clean["ci_pct"])
        line = head + (f"{m_n} trades, {_n(clean['avg_pct']):+.2f}% (CI {clo:+.2f} to {chi:+.2f}"
                       f"{_spans(clo, chi)}).")
    u = _i(pc["unchecked_n"])
    if u > 0:
        line += f" {u} more could not be checked (before {_s(pc['calendar_from'])})."
    out.append(line)
    return out


def measured_lines(m: Optional[dict], r: Optional[dict]) -> list:
    if not isinstance(m, dict):
        return [NOT_AVAILABLE_LINE]
    try:
        out = _measured_lines(m)
    except (KeyError, TypeError, ValueError, AttributeError):
        return [NOT_AVAILABLE_LINE]
    try:
        out += _rerun_lines(r) if isinstance(r, dict) else [NOT_RUN_LINE]
    except (KeyError, TypeError, ValueError, AttributeError):
        out.append(NOT_RUN_LINE)
    return out


def rr_note(m: Optional[dict]) -> Optional[str]:
    """The R/R header's hover / screen-reader text — json fields only; None when the measured json is unreadable or
    damaged (the same test as lines 1-7)."""
    if not isinstance(m, dict):
        return None
    try:
        _measured_lines(m)                                      # a damaged measured json serves no note at all
        p = _d(m, "primary")
        return (f"Reward ÷ risk to the {BD.SMA_N}-day average. Every row is {BD.DEV_MIN_PCT:g}%+ under it, so this "
                f"is large on every row. Measured: {_n(p['target_pct']):g}% of trades reached the target, "
                f"{_n(p['stop_pct']):g}% hit the stop, {_n(p['r']):+.2f}R a trade.")
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def data_lines(counts: dict, *, expected_as_of: str) -> list:
    c = counts or {}
    out = [f"{c.get('read', 0):,} of {c.get('universe', 0):,} cached stock names read on closes through {expected_as_of}."]
    parts = []
    if c.get("no_bars"):
        parts.append(f"{c['no_bars']:,} with no cached bars")
    if c.get("short"):
        parts.append(f"{c['short']:,} with under {BD.MIN_BARS} sessions")
    if c.get("stale"):
        parts.append(f"{c['stale']:,} whose bars end before {expected_as_of}")
    if c.get("suspect"):
        parts.append(f"{c['suspect']:,} with a one-session close move of {GLITCH_RATIO:g}× or more in the last "
                     f"{YEAR_BARS} sessions — the price layer's split guard; a real collapse can trip it too, so check "
                     "the chart")
    if parts:
        out.append("Not read, so never listed: " + "; ".join(parts) + ".")
    if c.get("gappy"):
        out.append(f"{c['gappy']:,} of the names read have no bar on at least one of their last {BD.MIN_BARS} "
                   f"sessions. A hole in the last {BD.SMA_N} stretches the {BD.SMA_N}-day average back past {BD.SMA_N} "
                   "sessions; an older hole leaves it untouched. "
                   f"{c.get('gappy_listed', 0):,} of them are listed, marked “gap”.")
    if c.get("thin"):
        listed = sum(int(c.get(key) or 0) for key in DISPLAY_SECTIONS)
        out.append(f"thin = under the house liquidity reference (not excluded): {c['thin']:,} of the {listed:,} listed.")
    return out


def coverage_text(c: dict, expected: str) -> str:
    as_of = c.get("type_as_of") or "unknown"
    state = "complete" if c.get("type_complete") else "partial"
    if as_of == "unknown" or as_of < expected:
        state += ", stale reference"
    return (f"Independent cache: {c['cached_symbols']:,} symbols; {c['eligible']:,} known common stocks/ADRs; "
            f"{c['excluded_type']:,} other instrument types excluded; {c['unknown_type']:,} unknown types excluded. "
            f"{c['reference_without_cache']:,} reference stocks have no cached price history. "
            f"Type reference {as_of} ({state}); no provider fetch or SEPA liquidity gate.")


def lines_block(counts: dict, *, expected_as_of: str, measured: Optional[dict], rerun: Optional[dict],
                with_data: bool = True) -> dict:
    return {"honesty": HONESTY_LINE, "rules": rule_lines(), "measured": measured_lines(measured, rerun),
            "data": data_lines(counts, expected_as_of=expected_as_of) if with_data else [],
            "rr_note": rr_note(measured), "source_url": BD.SOURCE_URL}


COUNT_KEYS = ("universe", "read", "no_bars", "short", "stale", "suspect", "signal", "watch", "thin", "gappy",
              "gappy_listed", "unread_unnamed", RECOVERED)


def _zero_counts() -> dict:
    return {k: 0 for k in COUNT_KEYS}


# ---------------------------------------------------------------------------
# the view (one view — no flags)
# ---------------------------------------------------------------------------
def view(entry: dict) -> dict:
    session = date.fromisoformat(entry["session_iso"])
    expected = KL.prev_market_day(session).isoformat()
    reads = entry.get("reads") or []
    rows = [dict(r) for r in (entry.get("rows") or []) if r.get("section") in DISPLAY_SECTIONS]
    rows.sort(key=_order)
    counts = _zero_counts()
    counts["universe"] = len(reads)
    for r in reads:
        if r["state"] == "ok":
            counts["read"] += 1
            counts["gappy"] += int(bool(r.get("gappy")))
        elif r["state"] in counts:
            counts[r["state"]] += 1
    for r in rows:
        counts[r["section"]] += 1
        counts["thin"] += int(r.get("liquid") is False)
        counts["gappy_listed"] += int((r.get("missing_sessions") or 0) > 0)
    named, per_state, unnamed = [], {}, 0
    for h in sorted(entry.get("held") or [], key=lambda h: (STATES.index(h["state"]) if h["state"] in STATES else 99,
                                                             h["symbol"])):
        k = per_state.get(h["state"], 0)
        if k < UNREAD_LINES_MAX:
            named.append({"symbol": h["symbol"], "state": h["state"], "reason": h["reason"]})
            per_state[h["state"]] = k + 1
        else:
            unnamed += 1
    counts["unread_unnamed"] = unnamed
    sm = entry.get("scan_meta") or {}
    measured, rerun = _load(MEASURED_FILE), _load(RERUN_FILE)
    built_ts = OT._num(entry.get("built_ts"))
    coverage = entry.get("coverage")
    lines = lines_block(counts, expected_as_of=expected, measured=measured, rerun=rerun)
    if coverage:
        lines["data"].insert(0, coverage_text(coverage, expected))
    return {"status": "ready", "tab": TAB_KEY, "label": TAB_LABEL, "session": entry["session_iso"],
            "expected_as_of": expected,
            "built_at": stamp_iso(built_ts),
            "stale_scan": False, "scan_as_of": sm.get("as_of"), "display_only": True, "headline": HEADLINE,
            "thresholds": thresholds(), "sections": sections_block(counts, expected), "counts": counts,
            "lines": lines, "coverage": coverage,
            "measured": measured, "rerun": rerun, "rows": rows, "unread": named}


# ---------------------------------------------------------------------------
# 🔄 scan now (2026-12-10) — clock / word helpers the button's module (chart_maps.bnf_dip_scan) reads
# ---------------------------------------------------------------------------
def stamp_iso(ts) -> Optional[str]:
    """The ET iso (seconds) `view()` prints as built_at — view() calls this, so the bytes are the same."""
    v = OT._num(ts)
    return datetime.fromtimestamp(v, tz=KL.ET).isoformat(timespec="seconds") if v else None


def when_text(ts, *, now: datetime) -> Optional[str]:
    """HH:MM:SS ET when the stamp is on now's ET day, else YYYY-MM-DD HH:MM:SS ET; None for no stamp."""
    v = OT._num(ts)
    if not v:
        return None
    at = datetime.fromtimestamp(v, tz=KL.ET)
    if at.date() == now.astimezone(KL.ET).date():
        return f"{at:%H:%M:%S} ET"
    return f"{at:%Y-%m-%d %H:%M:%S} ET"


def roll_text() -> str:
    return f"{KL.ROLL_AT:%H:%M} ET"


def reads_text(*, now: datetime) -> str:
    """What a build at `now` reads: the closes through the prior market day of the session; on a market day before the
    roll (now's ET date == the session) today's bar is named as not read."""
    session = OT.session_for(now)
    out = f"closes through {KL.prev_market_day(session).isoformat()}"
    if now.astimezone(KL.ET).date() == session:
        out += f" — today's bar ({session.isoformat()}) is not read until {roll_text()}"
    return out


def closed_bars_line() -> str:
    return (f"Closed bars only. On a market day before {roll_text()} a build reads closes through the prior market "
            f"day — today's bar is not read, also after the closing bell. From {roll_text()} it reads today's close.")


def _row_sig(row) -> str:
    return json.dumps(row, sort_keys=True, default=str)


def _delta(prev: Optional[dict], entry: dict) -> Optional[dict]:
    """PURE. What `entry` changed against `prev` (the build it replaces, same session). None when there is no prev.
    Two rows are equal when their sorted json dumps are equal — a NaN field reads equal to itself."""
    if prev is None:
        return None
    old = {r.get("symbol"): _row_sig(r) for r in (prev.get("rows") or [])}
    new = {r.get("symbol"): _row_sig(r) for r in (entry.get("rows") or [])}
    held_old = {(h.get("symbol"), h.get("state")) for h in (prev.get("held") or [])}
    held_new = {(h.get("symbol"), h.get("state")) for h in (entry.get("held") or [])}
    return {"prev_built_ts": prev.get("built_ts"), "same_scan": prev.get("scan_key") == entry.get("scan_key"),
            "rows": len(entry.get("rows") or []),
            "added": sorted(str(s) for s in new.keys() - old.keys()),
            "removed": sorted(str(s) for s in old.keys() - new.keys()),
            "changed": sorted(str(s) for s in new.keys() & old.keys() if new[s] != old[s]),
            "held_changed": len(held_old ^ held_new)}


# ---------------------------------------------------------------------------
# memo — this module's own; key = (session_iso, scan_key)
# ---------------------------------------------------------------------------
def _spawn(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _store(key: tuple, entry: dict, *, current_scan=None) -> bool:
    """Under `_lock`. A late older-session build is dropped; a late build of an older scan is dropped when the memo
    already holds the current scan's build (`current_scan` given — the background worker only); otherwise every other
    key is evicted (one entry held). The stored entry carries `delta` against the build it replaces (same session)."""
    newest = max((k[0] for k in _memo), default=key[0])
    if key[0] < newest:
        log.info("bnf dip tab: dropped a late %s build (memo holds %s)", key[0], newest)
        return False
    if current_scan is not None and key[1] != current_scan and (key[0], current_scan) in _memo:
        log.info("bnf dip tab: dropped a late build of an older scan (memo holds the current one)")
        return False
    prev = max((v for k, v in _memo.items() if k[0] == key[0]),
               key=lambda v: float(v.get("built_ts") or 0), default=None)
    try:
        entry["delta"] = _delta(prev, entry)                    # None = nothing to compare with (same session)
    except Exception:                                           # noqa: BLE001 — a delta fault never drops a build
        entry.pop("delta", None)                                # absent = unknown: the line then carries no clause
    for k in [k for k in _memo if k != key]:
        _memo.pop(k, None)
    _memo[key] = entry
    _failures.pop(key, None)
    return True


def _warm(key: tuple, session: date) -> bool:
    """ONE background build per key. True = started, False = one is already in flight (joined)."""
    def _work():
        t0 = time.time()
        try:
            entry = build(session)
            entry["scan_key"] = key[1]
            try:
                current = _cache_key()
            except Exception:                                   # noqa: BLE001
                current = None
            with _lock:
                stored = _store(key, entry, current_scan=current)
            if stored:
                log.info("bnf dip tab: built %s in %.1f s (%d names, %d rows)", key[0], time.time() - t0,
                         len(entry.get("reads") or []), len(entry.get("rows") or []))
        except Exception as exc:                                # noqa: BLE001
            log.warning("bnf dip tab: build failed for %s: %s", key[0], type(exc).__name__)
            with _lock:
                _failures[key] = (time.time(), FAL._safe_reason(exc))
        finally:
            with _lock:
                _warming.discard(key)
                _warm_started.pop(key, None)

    with _lock:
        if key in _warming:
            return False
        _warming.add(key)
        _warm_started[key] = time.time()
    _spawn(_work, f"bnf-dip-tab-{key[0]}")
    return True


def scan_state(*, now: Optional[datetime] = None) -> dict:
    """A read-only snapshot for the 🔄 button; starts nothing. `running` = ANY build of the current session is in flight;
    `held` = an entry of the current session is in the memo (any scan); built_ts / delta / failed_* = the CURRENT key's;
    `delta_known` = the current key's entry carries a `delta` (None there = nothing to compare with)."""
    now = now or datetime.now(KL.ET)
    session = OT.session_for(now)
    key = (session.isoformat(), _cache_key())
    with _lock:
        running = [k for k in _warming if k[0] == key[0]]
        started = [float(_warm_started[k]) for k in running if k in _warm_started]
        held = any(k[0] == key[0] for k in _memo)
        entry = _memo.get(key)
        failed = _failures.get(key)
    return {"session": key[0], "expected_as_of": KL.prev_market_day(session).isoformat(),
            "reads": reads_text(now=now), "running": bool(running), "started_ts": min(started) if started else None,
            "held": held, "built_ts": OT._num(entry.get("built_ts")) if entry is not None else None,
            "delta": entry.get("delta") if entry is not None else None,
            "delta_known": bool(entry is not None and "delta" in entry),
            "failed_ts": float(failed[0]) if failed is not None else None,
            "failed_reason": (failed[1] or "unknown") if failed is not None else None}


def rebuild(*, now: Optional[datetime] = None) -> bool:
    """The 🔄 tap: ONE background build of the CURRENT key through `_warm` (skips MEMO_TTL_SEC and the failure back-off —
    those stay the GET's). True = started, False = joined the one in flight."""
    now = now or datetime.now(KL.ET)
    session = OT.session_for(now)
    return _warm((session.isoformat(), _cache_key()), session)


def cached_or_warm(*, now: datetime, sync: bool = False) -> dict:
    """{"state": "ready"|"warming"|"error", "entry", "reason", "stale_scan"}. An older session is never served."""
    session = OT.session_for(now)
    key = (session.isoformat(), _cache_key())
    with _lock:
        entry = _memo.get(key)
    if entry is not None and (time.time() - float(entry.get("built_ts") or 0)) < MEMO_TTL_SEC:
        return {"state": "ready", "entry": entry, "reason": None, "stale_scan": False}
    if sync:
        try:
            built = build(session)
        except Exception as exc:
            with _lock:
                _failures[key] = (time.time(), FAL._safe_reason(exc))
            raise
        built["scan_key"] = key[1]
        with _lock:
            _store(key, built)
        return {"state": "ready", "entry": built, "reason": None, "stale_scan": False}
    with _lock:
        failed = _failures.get(key)
    backing_off = failed is not None and (time.time() - float(failed[0])) < FAIL_RETRY_SEC
    if not backing_off:
        _warm(key, session)
    with _lock:
        if key in _memo:
            held_key = key
        else:
            held_key = max((k for k in _memo if k[0] == key[0]),
                           key=lambda k: float(_memo[k].get("built_ts") or 0), default=None)
        held = _memo.get(held_key) if held_key is not None else None
        failed = _failures.get(key)
    if held is not None:
        return {"state": "ready", "entry": held, "reason": None, "stale_scan": held_key != key}
    if failed is not None:
        return {"state": "error", "entry": None, "reason": failed[1] or "unknown", "stale_scan": False}
    return {"state": "warming", "entry": None, "reason": None, "stale_scan": False}


def served(*, now: Optional[datetime] = None) -> dict:
    """The route's whole answer. Never raises."""
    try:
        now = now or datetime.now(KL.ET)
        try:
            got = cached_or_warm(now=now)
        except Exception as exc:                                # noqa: BLE001
            got = {"state": "error", "entry": None, "reason": FAL._safe_reason(exc), "stale_scan": False}
        if got["state"] == "ready" and got["entry"] is not None:
            out = view(got["entry"])
            out["stale_scan"] = bool(got["stale_scan"])
            return out
        session = OT.session_for(now)
        expected = KL.prev_market_day(session).isoformat()
        return _empty(got["state"], session.isoformat(), expected, got.get("reason"))
    except Exception as exc:                                    # noqa: BLE001
        return _empty("error", None, None, FAL._safe_reason(exc))


def _empty(state: str, session_iso: Optional[str], expected: Optional[str], reason) -> dict:
    """The warming / error payload: the ready payload's keys, zero counts, no rows."""
    counts = _zero_counts()
    measured, rerun = _load(MEASURED_FILE), _load(RERUN_FILE)
    out = {"status": state, "tab": TAB_KEY, "label": TAB_LABEL, "session": session_iso, "expected_as_of": expected,
           "built_at": None, "stale_scan": False, "scan_as_of": None, "display_only": True, "headline": HEADLINE,
           "thresholds": thresholds(), "sections": sections_block(counts, expected or "last"), "counts": counts,
           "lines": lines_block(counts, expected_as_of=expected or "last", measured=measured, rerun=rerun,
                                with_data=False),
           "measured": measured, "rerun": rerun, "rows": [], "unread": [], "coverage": None}
    if state == "warming":
        out["retry_sec"] = WARM_RETRY_SEC
    else:
        out["reason"] = str(reason or "unknown")
    return out
