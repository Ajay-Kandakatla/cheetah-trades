"""🏆 Big winners — Stage 2 & Dual Momentum, a hindsight track record (Ajay 2026-12-18). PURE CORE.

"I wanna see all the winners like from S2 and Dual momentum and study their charts ... all the one that have been
more than double or triple ... from beginning of this year."

Every 2026 session is RE-READ point-in-time: each name's fresh, adjusted, closed daily frame is first cut at its last
dark hole (`cut_dark_head`, the two tests `prices.splice_history` applies), then cut at the session, and handed to the
scan's own engines by import (`rs_rank.rs_ranks(frame_fn=)`, `trend_template.evaluate`, `volume.analyze`,
`stage.classify`, `adr.liquidity_check`, `dual_momentum.compute(scan=, frame_fn=)`). Nothing here reads a clock, the
network or Mongo; every outside answer (`splits_fn`, `adjusted_fn`, `resolve`) is a parameter.

A record, not a signal: nothing here gates an alert, a score, a sort or a lane. Every served string is authored once
below and filled from a constant or from the payload (spec 3.3).
"""
from __future__ import annotations

import calendar
import math
from collections import Counter, OrderedDict
from datetime import date, datetime, timezone
from typing import Callable, Optional

import numpy as np
import pandas as pd

from . import adr, prices, rs_rank, stage, symbols, trend_template, volume
from . import dual_momentum
from . import scanner

# ── constants (no new trading threshold: every number is a named engine constant or the ask) ──────────────────────
REPLAY_VERSION = 1                     # bump -> every stored session is recomputed on the next run
LISTS = ("s2", "dm")
ROW_MIN_BARS = 220                     # scanner.py `len(df) < 220` literal — source-pinned by the tests
RS_MIN = 70                            # scanner.py `rs >= 70` literal — source-pinned by the tests
MULTIPLE_CHIPS = (2.0, 3.0, 5.0)       # the ask: "double or triple" (+ 5x)
WINNER_MIN_MULTIPLE = MULTIPLE_CHIPS[0]
MARK_MULTIPLES = (2.0, 3.0)            # the ask: +100% / +200%
FRAME_PERIOD = "3y"                    # a prices.PERIOD_DAYS key
UNIVERSE_MODE = "broad"                # crontab: sepa.cli fast-scan --mode broad
FIRST_YEAR = 2026


def dm_pool_n() -> int:
    """The 🏎️ Dual Momentum tab's "top 80" (`chart_maps.board.LIMIT_MAX`). Imported here only: a heavy module."""
    from chart_maps import board
    return int(board.LIMIT_MAX)


def chart_lead_sessions() -> int:
    """~3 months of chart lead before the first listing = `dual_momentum.LOOKBACKS["return_3m"]`."""
    return int(dual_momentum.LOOKBACKS["return_3m"])


def split_lookback_sessions() -> int:
    """[C8] The longest lookback either list reads (`dual_momentum.LOOKBACKS["return_12m"]`, = rs_score's 252)."""
    return int(dual_momentum.LOOKBACKS["return_12m"])


# ── wording (spec 3.3) — authored once; the page prints it ──────────────────────────────────────────────────────────
TITLE = "🏆 Big winners — Stage 2 & Dual Momentum, {year}"
ASOF_LINE = "Closed daily bars through {dow} {asof} · {n} sessions from {first} · rebuilt {built_at_et}"
HINDSIGHT_LINE = ("Hindsight record, not a signal. Multiple = peak close ÷ the close of the first session of {year} "
                  "the name was listed.")
BASE_LINE = ("{x2} of {measured} at least doubled, listed close to peak close ({pct}%). Any liquid name from the same "
             "dates: {cmp}%. One year, hindsight.")
BASE_LINE_NOCMP = "{x2} of {measured} at least doubled, listed close to peak close ({pct}%). One year, hindsight."
BASE_EMPTY = "No first appearances measured yet."

NOTE_1 = ("Stage 2 list = Stage 2 and a SEPA candidate (Trend Template with RS at least {rs_min}, and liquid) at that "
          "session's close.")
NOTE_2 = ("Dual Momentum list = the top {n} by the Dual Momentum score among names with a positive 12-month return, "
          "ranked that session.")
NOTE_3_REPLAY = ("Each session's lists are re-read from daily bars cut at that session, with the scan's own engines. "
                 "Every session so far was re-read later, under the universe and rules of the rebuild day. It is not a "
                 "copy of what the SEPA page showed that day.")
NOTE_3_RECORDED = ("Each session's lists are re-read from daily bars cut at that session, with the scan's own engines. "
                   "Sessions before {d} were re-read later, under the universe and rules of the rebuild day; from {d} "
                   "each was read on its own night. Neither is a copy of what the SEPA page showed that day.")
NOTE_4 = ("Universe = today's broad list plus the {delisted_n} recorded delisted names. A name that left the universe "
          "earlier this year with no recorded fate is not here.")
NOTE_5 = "Liquidity is read from the bars at each session; the live scan reads it from the weekly research refresh."
NOTE_5_LIVE = " On {asof} the replay scanned {rows} names, the live scan {live_rows_n}."
NOTE_6 = ("Listed close = the close of the first session of {year} the name was listed. The list is built after that "
          "close.")
NOTE_6_CARRIED = (" {carried_s2} Stage 2 and {carried_dm} Dual Momentum names were already listed on {carry_session}: "
                  "for them it is the year's first session, not a new listing.")
NOTE_6_UNKNOWN = " Whether a name was already listed before {first_session} is not known."
NOTE_7 = "Peak and latest are closes, not intraday highs."
NOTE_8 = ("Prices are split-adjusted as of the rebuild. A name with a listed split its bars are not adjusted for, from "
          "{lookback} sessions before its listing on, shows no multiple ({withheld} tonight); {unchecked} could not "
          "be checked.")
NOTE_9 = ("{one_s2} Stage 2 names and {one_dm} Dual Momentum names were listed for one session only. They are "
          "counted.")
NOTE_10 = ("Any liquid name from the same dates = every name the replay scanned on each member's listed date (liquid, "
           "{row_min_bars}+ daily bars), measured the same way and weighted by how many members were listed that day. "
           "It is not split-checked.")
NOTE_11 = ("{listed_pct}% of the {ever_rows} names scanned this year were on a list at some point. A name that runs "
           "gets listed, so being listed is partly the outcome. The earlier the listed date, the more time to double: "
           "see the table by month.")
NOTE_12 = ("Of the {x2} that doubled, {now_under_x2} are back under 2× and {now_under_first} are below their listed "
           "close.")
NOTE_13 = ("{cut_n} names had older bars behind a trading hole of more than {gap} days with a price jump past {ratio}×; "
           "only the bars after the hole are read.")

STATE_SPLIT = "Bars not adjusted for the {to}-for-{frm} split on {date} — multiple withheld."
STATE_UNCHECK = "Split check failed at the rebuild — numbers unchecked."
STATE_NOBARS = "No daily bars at the rebuild — not measured."
STATE_STALE = "Bars did not load at the rebuild — numbers as of {stale_asof}."
STATE_ENDED = "Last traded {last_bar}."
API_NONE = "No big-winners record is built yet."
API_NO_YEAR = "No record for {year}."

LABELS = {
    "first": "First listed in {year}",
    "carried": "On the list at the start of {year}",
    "peak": "Peak close",
    "now": "now",
    "sessions": "sessions",
    "on_list": "Sessions on the list",
    "still_on": "still on",
    "etf": "ETF",
    "stale": "stale",
    "chart": "Chart",
    "open_symbol": "Open {symbol}",
    "chart_owner_only": "Charts are for the owner account.",
    "chart_ended": "No chart: the last bar is older than the chart's window.",
    "show_more": "Show {n} more",
    "s2": "Stage 2",
    "dm": "Dual Momentum",
    "tbl_month": "Listed in",
    "tbl_members": "Names",
    "tbl_x2": "≥ 2×",
    "tbl_x3": "≥ 3×",
    "tbl_cmp": "Same dates, any liquid name ≥ 2×",
}
MARK_LABELS = {
    "s2": "S2",
    "dm": "DM",
    "carried_s2": "S2 from {prev_year}",
    "carried_dm": "DM from {prev_year}",
    "x2": "2×",
    "x3": "3×",
    "peak": "Peak",
}
LIST_LABELS = (("any", "Either list"), ("s2", "Stage 2"), ("dm", "Dual Momentum"))
SORTS = (("multiple", "Biggest multiple"), ("first", "First listed"), ("double", "Fastest to double"))

# Block fields: membership facts (tonight's) vs price facts (from the frame; None when no bar / withheld / copied stale).
MEMBER_FIELDS = ("first_date", "sessions_on", "still_on", "last_on", "months_on", "carried")
PRICE_FIELDS = ("first_close", "peak_date", "peak_close", "multiple", "pct_peak", "pct_last", "sessions_to_peak",
                "x2_date", "x2_sessions", "x3_date", "x3_sessions", "x5_date", "x5_sessions", "chart_from")


# ── small pure helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def _iso(d) -> Optional[str]:
    if d is None:
        return None
    if isinstance(d, str):
        return d[:10]
    if isinstance(d, np.datetime64):
        return str(d.astype("datetime64[D]"))
    if isinstance(d, (pd.Timestamp, datetime)):
        return d.strftime("%Y-%m-%d")
    if isinstance(d, date):
        return d.isoformat()
    return str(d)[:10]


def _mkey(m: float) -> str:
    return "x%d" % int(m)


def _fmt_n(n) -> str:
    return "{:,}".format(int(n))


def _fmt_pct(p) -> str:
    return ("%.1f" % p) if p is not None else "—"


def _fmt_ratio(x: float) -> str:
    return "{:g}".format(float(x))


def day_values(df) -> "np.ndarray":
    """The frame's bar days as datetime64[D] (`prices._day_index`: UTC date of the stamp, never an ET convert)."""
    return prices._day_index(df).values.astype("datetime64[D]")


def cut_dark_head(df) -> tuple:
    """[C1] (frame, info | None). PURE. Walk the boundaries from the newest back; the first one with a calendar gap
    > `prices.SPLICE_MAX_GAP_DAYS` AND a boundary jump max(o/c, c/o) > `prices.SPLICE_MAX_JUMP_RATIO` (c = last old
    close, o = first new open, both finite and > 0) cuts: the suffix after it is returned. Otherwise the SAME object.
    The two tests are `splice_history`'s, strict `>` on both."""
    if df is None or len(df) < 2:
        return df, None
    try:
        dd = day_values(df)
        c = df["close"].to_numpy(dtype=float)
        o = df["open"].to_numpy(dtype=float)
    except Exception:
        return df, None
    gaps = np.diff(dd).astype("timedelta64[D]").astype(int)
    for k in np.flatnonzero(gaps > prices.SPLICE_MAX_GAP_DAYS)[::-1]:
        pc, no = float(c[k]), float(o[k + 1])
        if not (math.isfinite(pc) and math.isfinite(no) and pc > 0 and no > 0):
            continue
        ratio = max(no / pc, pc / no)
        if ratio > prices.SPLICE_MAX_JUMP_RATIO:
            info = {"last_old": _iso(dd[k]), "first_new": _iso(dd[k + 1]), "gap_days": int(gaps[k]),
                    "ratio": round(float(ratio), 3), "old_bars": int(k + 1), "new_bars": int(len(dd) - k - 1)}
            return df.iloc[k + 1:], info
    return df, None


def sessions_of(bench_df, year: int, through) -> list:
    """ISO dates of the benchmark's bars in `year` and <= `through`, ascending. Never a date > through."""
    if bench_df is None or len(bench_df) == 0:
        return []
    lim = np.datetime64(_iso(through))
    dv = day_values(bench_df)
    y0, y1 = np.datetime64("%04d-01-01" % int(year)), np.datetime64("%04d-01-01" % (int(year) + 1))
    keep = dv[(dv >= y0) & (dv < y1) & (dv <= lim)]
    return [_iso(d) for d in np.unique(keep)]


def carry_session(bench_df, year: int) -> Optional[str]:
    """[C4] The benchmark's last bar dated before Jan 1 of `year`; none -> None."""
    if bench_df is None or len(bench_df) == 0:
        return None
    dv = day_values(bench_df)
    before = dv[dv < np.datetime64("%04d-01-01" % int(year))]
    return _iso(before.max()) if before.size else None


def asof_frames(frames: dict, days: dict, session: str) -> dict:
    """{sym: frame cut to bars dated <= session} for names with >= 1 bar by then. Nothing later is visible."""
    d = np.datetime64(_iso(session))
    out = {}
    for s, df in frames.items():
        dv = days.get(s)
        if df is None or dv is None:
            continue
        n = int(np.searchsorted(dv, d, side="right"))
        if n:
            out[s] = df.iloc[:n]
    return out


# ── the replay ─────────────────────────────────────────────────────────────────────────────────────────────────────
def replay_session(frames: dict, days: dict, session: str, *, pool_n: Optional[int] = None) -> dict:
    """One session's two lists, read from the frames as of that session's close through the scan's engines.
    Raises ValueError for a date that is not a bar of the `SPY` frame (a future / non-session date). Touches no store."""
    session = _iso(session)
    spy_days = days.get("SPY")
    if spy_days is None or not bool((spy_days == np.datetime64(session)).any()):
        raise ValueError("not a session of the benchmark: %s" % session)
    sub = asof_frames(frames, days, session)
    bench = set(scanner._BENCHMARKS)
    ts = pd.Timestamp(session)
    pool = [s for s in sub if s not in bench and not prices.is_stale(sub[s], asof=ts)]
    rs_map = rs_rank.rs_ranks(pool, workers=8, frame_fn=sub.get)
    rows = []
    for s in pool:
        df = sub[s]
        if len(df) < ROW_MIN_BARS:
            continue
        if not adr.liquidity_check(df)["liquid"]:
            continue
        rows.append({"symbol": s, "name": s, "rs_rank": rs_map.get(s)})
    s2, cand = [], 0
    for r in rows:
        s = r["symbol"]
        rs = r["rs_rank"]
        tr = trend_template.evaluate(s, sub[s])
        if tr is None:
            continue
        tr.checks["rs_rank_at_least_70"] = bool(rs and rs >= RS_MIN)
        if not all(tr.checks.values()):
            continue
        cand += 1                                        # tr.pass_all and liq["liquid"] (liquidity held above)
        stg = stage.classify(sub[s], vol=volume.analyze(sub[s]))
        if stg and stg.get("stage") == 2:
            s2.append(s)
    res = dual_momentum.compute(top_n=int(pool_n or dm_pool_n()), scan={"all_results": rows}, frame_fn=sub.get)
    picks = [p["symbol"] for p in (res.get("picks") or [])]
    spy = (res.get("regime") or {}).get("spy_return_12m")
    return {"date": session, "s2": sorted(s2), "dm": picks, "row_syms": [r["symbol"] for r in rows],
            "pool": len(pool), "rows": len(rows), "ranked": len(rs_map), "cand": cand,
            "spy_12m": (float(spy) if spy is not None else None), "v": REPLAY_VERSION}


_FORK_STATE: dict = {}


def _replay_forked(session: str) -> dict:
    st = _FORK_STATE
    return replay_session(st["frames"], st["days"], session, pool_n=st["pool_n"])


def replay(frames: dict, sessions: list, *, procs: int = 1, pool_n: Optional[int] = None,
           stop: Optional[Callable[[], bool]] = None) -> Optional[list]:
    """Every session's doc, sorted by date. `procs > 1` forks (copy-on-write frames, one session per task). `stop()`
    answering True -> nothing partial: the pool is terminated and None comes back. [C12b]"""
    days = {s: day_values(df) for s, df in frames.items() if df is not None and len(df)}
    sessions = [_iso(s) for s in sessions]
    out = []
    if int(procs or 1) <= 1 or len(sessions) <= 1:
        for s in sessions:
            if stop is not None and stop():
                return None
            out.append(replay_session(frames, days, s, pool_n=pool_n))
        return sorted(out, key=lambda x: x["date"])
    if stop is not None and stop():
        return None
    import multiprocessing as mp
    _FORK_STATE.update(frames=frames, days=days, pool_n=pool_n)
    pool = mp.get_context("fork").Pool(int(procs))
    try:
        for doc in pool.imap_unordered(_replay_forked, sessions, chunksize=1):
            out.append(doc)
            if stop is not None and stop():
                pool.terminate()
                return None
        pool.close()
        pool.join()
    finally:
        pool.terminate()
        _FORK_STATE.clear()
    return sorted(out, key=lambda x: x["date"])


# ── membership ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _valid(doc, asof_iso: str) -> bool:
    return (isinstance(doc, dict) and doc.get("v") == REPLAY_VERSION and isinstance(doc.get("date"), str)
            and doc["date"][:10] <= asof_iso)


def membership(day_docs: list, *, asof, carry_doc: Optional[dict] = None, resolve=symbols.resolve) -> dict:
    """Per list: `first` {sym: iso}, `on` {sym: [iso...]}, `still` {sym: bool on the last doc}, `carried` (set: first on
    the first session AND on the same list in `carry_doc`). Docs after `asof` or of another `v` are ignored."""
    asof_iso = _iso(asof)
    docs, ignored = [], 0
    for d in day_docs or []:
        if _valid(d, asof_iso):
            docs.append(d)
        else:
            ignored += 1
    docs.sort(key=lambda d: d["date"])
    first_session = docs[0]["date"][:10] if docs else None
    last_session = docs[-1]["date"][:10] if docs else None
    carry_known = bool(isinstance(carry_doc, dict) and carry_doc.get("v") == REPLAY_VERSION)
    out = {"first_session": first_session, "last_session": last_session, "ignored": ignored,
           "carry_known": carry_known, "sessions": len(docs)}
    for L in LISTS:
        on: dict = {}
        for d in docs:
            di = d["date"][:10]
            for s in d.get(L) or []:
                r = resolve(s)
                lst = on.setdefault(r, [])
                if not lst or lst[-1] != di:
                    lst.append(di)
        first = {s: v[0] for s, v in on.items()}
        last_set = {resolve(s) for s in (docs[-1].get(L) or [])} if docs else set()
        still = {s: (s in last_set) for s in on}
        carried = set()
        if carry_known and first_session:
            cset = {resolve(s) for s in (carry_doc.get(L) or [])}
            carried = {s for s, f in first.items() if f == first_session and s in cset}
        out[L] = {"first": first, "on": on, "still": still, "carried": carried,
                  "first_session": first_session, "last_session": last_session}
    return out


def recorded_from(day_docs: list) -> Optional[str]:
    """[C5] The earliest date D such that every doc dated >= D is `by == "nightly"`; the last doc not nightly -> None."""
    docs = sorted((d for d in (day_docs or []) if isinstance(d, dict) and d.get("date")), key=lambda d: d["date"])
    out = None
    for d in reversed(docs):
        if d.get("by") != "nightly":
            break
        out = d["date"][:10]
    return out


# ── per-name blocks ──────────────────────────────────────────────────────────────────────────────────────────────────
def _finite_closes(df, dayvals):
    c = df["close"].to_numpy(dtype=float)
    ok = np.isfinite(c)
    return c[ok], np.asarray(dayvals)[ok]


def _member_fields(first_iso: str, on_dates: list, last_session: Optional[str], carried: bool) -> dict:
    on = sorted(on_dates or [])
    months = Counter(d[:7] for d in on)
    return {"first_date": first_iso, "sessions_on": len(on),
            "still_on": bool(on and last_session and on[-1] == last_session),
            "last_on": on[-1] if on else None,
            "months_on": [[m, int(n)] for m, n in sorted(months.items())],
            "carried": bool(carried)}


def _empty_block(first_iso: str, *, on_dates: list, last_session: Optional[str], carried: bool = False) -> dict:
    out = _member_fields(first_iso, on_dates, last_session, carried)
    out.update({k: None for k in PRICE_FIELDS})
    return out


def block(df, dayvals, first_iso: str, *, on_dates: list, last_session: str, carried: bool = False) -> Optional[dict]:
    """The measured block from the bar dated exactly `first_iso` (none -> None). Peak = max CLOSE on / after it
    (earliest on a tie), so `peak_date >= first_date`, `multiple >= 1.0`, `sessions_to_peak >= 0` by construction."""
    if df is None or len(df) == 0:
        return None
    c, dd = _finite_closes(df, dayvals)
    d0 = np.datetime64(_iso(first_iso))
    i0 = int(np.searchsorted(dd, d0, side="left"))
    if i0 >= len(dd) or dd[i0] != d0:
        return None
    f = float(c[i0])
    if not (f > 0):
        return None
    seg = c[i0:]
    ip = int(np.argmax(seg))
    peak = float(seg[ip])
    r = seg / f
    out = _member_fields(_iso(first_iso), on_dates, last_session, carried)
    out.update({"first_close": round(f, 4), "peak_date": _iso(dd[i0 + ip]), "peak_close": round(peak, 4),
                "multiple": round(peak / f, 4), "pct_peak": round((peak / f - 1.0) * 100.0, 1),
                "pct_last": round((float(seg[-1]) / f - 1.0) * 100.0, 1), "sessions_to_peak": ip})
    for m in MULTIPLE_CHIPS:
        w = np.flatnonzero(r >= m)
        k = _mkey(m)
        out[k + "_date"] = _iso(dd[i0 + int(w[0])]) if w.size else None
        out[k + "_sessions"] = int(w[0]) if w.size else None
    out["chart_from"] = _iso(dd[max(0, i0 - chart_lead_sessions())])
    return out


def jump_dates(df, dayvals, first_iso: str, *, lookback: Optional[int] = None) -> tuple:
    """[C8] (dates, since_iso | None). since = the bar `lookback` bars before the anchor (floor bar 0; None -> the
    anchor). dates = every bar dated after `since` whose close / previous close is >= SPLICE_MAX_JUMP_RATIO or <= 1/that."""
    if df is None or len(df) == 0:
        return [], None
    c, dd = _finite_closes(df, dayvals)
    d0 = np.datetime64(_iso(first_iso))
    i0 = int(np.searchsorted(dd, d0, side="left"))
    if i0 >= len(dd) or dd[i0] != d0:
        return [], None
    si = i0 if lookback is None else max(0, i0 - int(lookback))
    jr = prices.SPLICE_MAX_JUMP_RATIO
    out = []
    for j in range(si + 1, len(c)):
        prev = c[j - 1]
        if not prev > 0:
            continue
        q = c[j] / prev
        if q >= jr or q <= 1.0 / jr:
            out.append(_iso(dd[j]))
    return out, _iso(dd[si])


def split_state(sym: str, jumps: list, since_iso: Optional[str], *, asof, splits_fn, adjusted_fn) -> tuple:
    """("none" | "clean" | "unadjusted" | "unchecked", split | None). Only a LISTED split dated in [since, asof] with
    from != to that `adjusted_fn` reads unadjusted withholds a number; a failed lookup is "unchecked"."""
    if not jumps:
        return "none", None
    asof_iso = _iso(asof)
    try:
        listed = list(splits_fn(sym, since_iso) or [])
    except Exception:
        return "unchecked", None
    unchecked = False
    msym = symbols.for_massive(symbols.resolve(sym))
    for sp in listed:
        try:
            ex = str(sp.get("execution_date") or "")[:10]
            if not ex or (since_iso and ex < since_iso) or ex > asof_iso:
                continue
            if float(sp.get("split_from")) == float(sp.get("split_to")):
                continue
        except Exception:
            continue
        try:
            adj = (adjusted_fn(msym, sp) or (None, None))[0]
        except Exception:
            adj = None
        if adj is False:
            return "unadjusted", dict(sp)
        if adj is None:
            unchecked = True
    return ("unchecked", None) if unchecked else ("clean", None)


# ── the comparison (C3) ──────────────────────────────────────────────────────────────────────────────────────────────
def comparison(day_docs: list, frames: dict, days: dict, *, resolve=symbols.resolve) -> dict:
    """{"rate": {date: {2.0: r, 3.0: r, 5.0: r} | None}, "ever_rows": n}. r = share of that session's (resolved) row
    symbols with a bar dated exactly that day whose max close on / after it ÷ that close >= m."""
    suf: dict = {}

    def _suffix(s):
        if s not in suf:
            df = frames.get(s)
            dv = days.get(s)
            if df is None or dv is None or len(df) == 0:
                suf[s] = None
            else:
                c = df["close"].to_numpy(dtype=float)
                cc = np.where(np.isfinite(c), c, -np.inf)
                suf[s] = (np.asarray(dv), c, np.maximum.accumulate(cc[::-1])[::-1])
        return suf[s]

    rate: dict = {}
    ever: set = set()
    for d in sorted((x for x in (day_docs or []) if isinstance(x, dict) and x.get("date")), key=lambda x: x["date"]):
        di = d["date"][:10]
        rows = d.get("row_syms")
        if not isinstance(rows, list):
            rate[di] = None
            continue
        d64 = np.datetime64(di)
        vals = []
        seen = set()
        for s0 in rows:
            s = resolve(s0)
            ever.add(s)
            if s in seen:
                continue
            seen.add(s)
            t = _suffix(s)
            if t is None:
                continue
            dv, c, sm = t
            i = int(np.searchsorted(dv, d64, side="left"))
            if i >= len(dv) or dv[i] != d64:
                continue
            f = c[i]
            if not (np.isfinite(f) and f > 0):
                continue
            vals.append(float(sm[i] / f))
        if not vals:
            rate[di] = None
            continue
        arr = np.asarray(vals)
        rate[di] = {m: float((arr >= m).mean()) for m in MULTIPLE_CHIPS}
    return {"rate": rate, "ever_rows": len(ever)}


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _row_block(row: dict, L: str) -> Optional[dict]:
    if L == "any":
        return row.get(row.get("first_list") or "s2")
    return row.get(L)


def _cmp_sum(items, rate: dict, m: float):
    """Σ n_d × rate[d][m] over (first_date) items; any date with no rate -> None."""
    tot = 0.0
    for d, n in items.items():
        r = rate.get(d)
        if r is None:
            return None
        tot += n * r[m]
    return tot


def _base(rows: list, L: str, rate: dict, ever_rows: int) -> dict:
    with_block = [(r, _row_block(r, L)) for r in rows]
    with_block = [(r, b) for r, b in with_block if b is not None]
    measured = [(r, b) for r, b in with_block if r["state"] == "ok" and b.get("multiple") is not None]
    out = {"members": len(with_block), "measured": len(measured)}
    for m in MULTIPLE_CHIPS:
        out[_mkey(m)] = sum(1 for _, b in measured if b["multiple"] >= m)
    out["withheld"] = sum(1 for r, _ in with_block if r["state"] == "split_unadjusted")
    out["unchecked"] = sum(1 for r, _ in with_block if r.get("split_check") == "unchecked")
    out["stale"] = sum(1 for r, _ in with_block if r.get("stale"))
    out["one_session"] = sum(1 for _, b in with_block if b.get("sessions_on") == 1)
    # "any" reads the first_list block (spec 3.2), so a name new on S2 but carried on DM (tie -> s2) is not counted:
    # any.carried can sit below the union of s2/dm carried (probe 4: 322 vs 324). Intended, not a defect.
    out["carried"] = sum(1 for _, b in with_block if b.get("carried"))
    n = len(measured)
    firsts = Counter(b["first_date"] for _, b in measured)
    cmp = None
    if n:
        sums = {m: _cmp_sum(firsts, rate, m) for m in MULTIPLE_CHIPS}
        if all(v is not None for v in sums.values()):
            cmp = {_mkey(m) + "_pct": round(100.0 * sums[m] / n, 1) for m in MULTIPLE_CHIPS}
    out["cmp"] = cmp
    out["ever_rows"] = int(ever_rows)
    out["listed_pct"] = round(100.0 * len(with_block) / ever_rows, 1) if ever_rows else None
    dbl = [b for _, b in measured if b["multiple"] >= WINNER_MIN_MULTIPLE]
    out["now_under_x2"] = sum(1 for b in dbl if b.get("pct_last") is not None and b["pct_last"] < 100)
    out["now_under_first"] = sum(1 for b in dbl if b.get("pct_last") is not None and b["pct_last"] < 0)
    months: "OrderedDict[str, dict]" = OrderedDict()
    for r, b in sorted(with_block, key=lambda rb: rb[1]["first_date"]):
        mo = months.setdefault(b["first_date"][:7], {"members": 0, "meas": [], "firsts": Counter()})
        mo["members"] += 1
        if r["state"] == "ok" and b.get("multiple") is not None:
            mo["meas"].append(b["multiple"])
            mo["firsts"][b["first_date"]] += 1
    by_month = []
    for k, mo in months.items():
        mn = len(mo["meas"])
        x2 = sum(1 for v in mo["meas"] if v >= MULTIPLE_CHIPS[0])
        x3 = sum(1 for v in mo["meas"] if v >= MULTIPLE_CHIPS[1])
        cs = _cmp_sum(mo["firsts"], rate, MULTIPLE_CHIPS[0]) if mn else None
        by_month.append({"month": k, "members": mo["members"], "x2": x2, "x3": x3,
                         "x2_pct": round(100.0 * x2 / mn, 1) if mn else None,
                         "cmp_x2_pct": round(100.0 * cs / mn, 1) if (mn and cs is not None) else None})
    out["by_month"] = by_month
    if not n:
        out["line"] = BASE_EMPTY
    else:
        pct = round(100.0 * out["x2"] / n, 1)
        if cmp is None:
            out["line"] = BASE_LINE_NOCMP.format(x2=_fmt_n(out["x2"]), measured=_fmt_n(n), pct=_fmt_pct(pct))
        else:
            out["line"] = BASE_LINE.format(x2=_fmt_n(out["x2"]), measured=_fmt_n(n), pct=_fmt_pct(pct),
                                           cmp=_fmt_pct(cmp["x2_pct"]))
    return out


def _built_at_et(built_at) -> str:
    try:
        from zoneinfo import ZoneInfo
        t = datetime.fromtimestamp(float(built_at), tz=timezone.utc).astimezone(ZoneInfo("America/New_York"))
        return t.strftime("%Y-%m-%d %H:%M ET")
    except Exception:
        return "—"


def _dow(iso: Optional[str]) -> str:
    try:
        return calendar.day_abbr[date.fromisoformat(iso).weekday()]
    except Exception:
        return ""


def _last_bar(df, dv):
    if df is None or len(df) == 0:
        return None, None
    c, dd = _finite_closes(df, dv)
    if not len(c):
        return None, None
    return _iso(dd[-1]), round(float(c[-1]), 4)


def _prior_rows(prior, year) -> tuple:
    if not isinstance(prior, dict) or prior.get("year") != year or prior.get("v") != REPLAY_VERSION:
        return {}, None
    rows = prior.get("rows") or []
    return {r.get("symbol"): r for r in rows if isinstance(r, dict)}, prior.get("asof")


def build_payload(day_docs, frames, *, year, asof, built_at, etfs, delisted_n, splits_fn, adjusted_fn,
                  carry_doc=None, prior=None, cut_n=0, live_rows_n=None) -> dict:
    """The year's payload: one row per name ever listed (spec 3.2 Row / Top level). Never raises on a bad name."""
    year = int(year)
    asof_iso = _iso(asof)
    ystr = "%04d-" % year
    docs = [d for d in (day_docs or []) if isinstance(d, dict) and str(d.get("date") or "").startswith(ystr)]
    mem = membership(docs, asof=asof_iso, carry_doc=carry_doc)
    valid_docs = sorted((d for d in docs if _valid(d, asof_iso)), key=lambda d: d["date"])
    days = {s: day_values(df) for s, df in (frames or {}).items() if df is not None and len(df)}
    cmpr = comparison(valid_docs, frames or {}, days)
    rate, ever_rows = cmpr["rate"], cmpr["ever_rows"]
    prior_rows, prior_asof = _prior_rows(prior, year)
    last_session = mem["last_session"]
    etfs = set(etfs or ())
    look = split_lookback_sessions()

    rows = []
    for sym in sorted(set(mem["s2"]["first"]) | set(mem["dm"]["first"])):
        df = (frames or {}).get(sym)
        if df is not None and len(df) == 0:
            df = None
        dv = days.get(sym)
        blocks = {}
        for L in LISTS:
            ml = mem[L]
            if sym not in ml["first"]:
                continue
            f, on, car = ml["first"][sym], ml["on"][sym], sym in ml["carried"]
            b = block(df, dv, f, on_dates=on, last_session=last_session, carried=car) if df is not None else None
            blocks[L] = b if b is not None else _empty_block(f, on_dates=on, last_session=last_session, carried=car)
        first_list = min(blocks, key=lambda L: (blocks[L]["first_date"], LISTS.index(L)))
        row = {"symbol": sym, "is_etf": sym in etfs, "first_list": first_list, "state": "ok", "state_text": None,
               "split_check": "none", "stale": False, "stale_asof": None, "ended": False, "last_bar": None,
               "last_close": None, "winner": False, "s2": blocks.get("s2"), "dm": blocks.get("dm")}
        if df is None:
            pr = prior_rows.get(sym)
            usable = (isinstance(pr, dict) and pr.get("state") == "ok"
                      and all(isinstance(pr.get(L), dict) and pr[L].get("first_date") == blocks[L]["first_date"]
                              for L in blocks))
            if usable:
                for L in blocks:
                    for k in PRICE_FIELDS:
                        blocks[L][k] = pr[L].get(k)
                row.update(stale=True, stale_asof=(pr.get("stale_asof") if pr.get("stale") else prior_asof),
                           split_check=pr.get("split_check") or "none", ended=bool(pr.get("ended")),
                           last_bar=pr.get("last_bar"), last_close=pr.get("last_close"))
                row["state_text"] = STATE_STALE.format(stale_asof=row["stale_asof"])
            else:
                row["state"] = "no_bars"
                row["state_text"] = STATE_NOBARS
        else:
            row["last_bar"], row["last_close"] = _last_bar(df, dv)
            row["ended"] = bool(row["last_bar"] is not None and row["last_bar"] < asof_iso)
            priced = [b for b in blocks.values() if b.get("multiple") is not None]
            if not priced:
                row["state"] = "no_bars"
                row["state_text"] = STATE_NOBARS
            else:
                anchor = min(b["first_date"] for b in priced)
                jumps, since = jump_dates(df, dv, anchor, lookback=look)
                st, sp = split_state(sym, jumps, since, asof=asof_iso, splits_fn=splits_fn, adjusted_fn=adjusted_fn)
                row["split_check"] = st
                if st == "unadjusted":
                    for b in blocks.values():
                        for k in PRICE_FIELDS:
                            b[k] = None
                    row["state"] = "split_unadjusted"
                    row["state_text"] = STATE_SPLIT.format(to=_fmt_ratio(sp.get("split_to")),
                                                           frm=_fmt_ratio(sp.get("split_from")),
                                                           date=str(sp.get("execution_date"))[:10])
                else:
                    texts = []
                    if st == "unchecked":
                        texts.append(STATE_UNCHECK)
                    if row["ended"]:
                        texts.append(STATE_ENDED.format(last_bar=row["last_bar"]))
                    row["state_text"] = " ".join(texts) or None
        mults = [b["multiple"] for b in blocks.values() if b.get("multiple") is not None]
        row["winner"] = bool(row["state"] == "ok" and mults and max(mults) >= WINNER_MIN_MULTIPLE)
        rows.append(row)

    def _order(r):
        b = _row_block(r, "any") or {}
        m = b.get("multiple")
        return (m is None, -(m or 0.0), b.get("first_date") or "", r["symbol"])

    rows.sort(key=_order)
    base = {L: _base(rows, L, rate, ever_rows) for L, _ in LIST_LABELS}

    carry_iso = _iso(carry_doc.get("date")) if isinstance(carry_doc, dict) and carry_doc.get("date") else None
    rec_from = recorded_from(valid_docs)
    first_session = mem["first_session"]
    last_doc = valid_docs[-1] if valid_docs else {}
    notes = [NOTE_1.format(rs_min=RS_MIN), NOTE_2.format(n=dm_pool_n()),
             NOTE_3_REPLAY if rec_from is None else NOTE_3_RECORDED.format(d=rec_from),
             NOTE_4.format(delisted_n=_fmt_n(delisted_n))]
    n5 = NOTE_5
    if live_rows_n is not None:
        n5 += NOTE_5_LIVE.format(asof=asof_iso, rows=_fmt_n(last_doc.get("rows") or 0), live_rows_n=_fmt_n(live_rows_n))
    notes.append(n5)
    n6 = NOTE_6.format(year=year)
    if mem["carry_known"]:
        if base["s2"]["carried"] or base["dm"]["carried"]:
            n6 += NOTE_6_CARRIED.format(carried_s2=_fmt_n(base["s2"]["carried"]),
                                        carried_dm=_fmt_n(base["dm"]["carried"]), carry_session=carry_iso)
    else:
        n6 += NOTE_6_UNKNOWN.format(first_session=first_session or asof_iso)
    notes.append(n6)
    notes.append(NOTE_7)
    notes.append(NOTE_8.format(lookback=look, withheld=_fmt_n(base["any"]["withheld"]),
                               unchecked=_fmt_n(base["any"]["unchecked"])))
    notes.append(NOTE_9.format(one_s2=_fmt_n(base["s2"]["one_session"]), one_dm=_fmt_n(base["dm"]["one_session"])))
    notes.append(NOTE_10.format(row_min_bars=ROW_MIN_BARS))
    notes.append(NOTE_11.format(listed_pct=_fmt_pct(base["any"]["listed_pct"]), ever_rows=_fmt_n(ever_rows)))
    notes.append(NOTE_12.format(x2=_fmt_n(base["any"]["x2"]), now_under_x2=_fmt_n(base["any"]["now_under_x2"]),
                                now_under_first=_fmt_n(base["any"]["now_under_first"])))
    if cut_n and int(cut_n) > 0:
        notes.append(NOTE_13.format(cut_n=_fmt_n(cut_n), gap=prices.SPLICE_MAX_GAP_DAYS,
                                    ratio=_fmt_ratio(prices.SPLICE_MAX_JUMP_RATIO)))

    built_at_et = _built_at_et(built_at)
    labels = {k: (v.format(year=year) if "{year}" in v else v) for k, v in LABELS.items()}
    mark_labels = {k: (v.format(prev_year=year - 1) if "{prev_year}" in v else v) for k, v in MARK_LABELS.items()}
    chips = [{"key": _mkey(m), "min": float(m), "label": "≥ %d×" % int(m)} for m in MULTIPLE_CHIPS]
    chips.append({"key": "all", "min": None, "label": "All members"})
    winners = sum(1 for r in rows if r["winner"])
    return {
        "state": "ok", "year": year, "prev_year": year - 1, "v": REPLAY_VERSION, "title": TITLE.format(year=year),
        "asof": asof_iso, "first_session": first_session, "carry_session": carry_iso,
        "sessions": len(valid_docs), "built_at": int(built_at) if built_at is not None else None,
        "built_at_et": built_at_et, "recorded_from": rec_from,
        "asof_line": ASOF_LINE.format(dow=_dow(asof_iso), asof=asof_iso, n=_fmt_n(len(valid_docs)),
                                      first=first_session or asof_iso, built_at_et=built_at_et),
        "hindsight_line": HINDSIGHT_LINE.format(year=year),
        "chips": chips,
        "lists": [{"key": k, "label": v} for k, v in LIST_LABELS],
        "sorts": [{"key": k, "label": v} for k, v in SORTS],
        "base": base, "labels": labels, "mark_labels": mark_labels, "notes": notes,
        "counts": {"members": len(rows), "winners": winners, "rows": len(rows)},
        "rows_scope": "all", "rows": rows,
    }


def winners_view(payload: dict) -> dict:
    """Same payload, rows = the winners only. The input is not mutated."""
    out = dict(payload)
    rows = [r for r in (payload.get("rows") or []) if r.get("winner")]
    out["rows"] = rows
    out["rows_scope"] = "winners"
    out["counts"] = dict(payload.get("counts") or {}, rows=len(rows))
    return out


def scrub(o):
    """NaN / inf -> None, recursively (growth.api._scrub semantics; numpy scalars become Python scalars)."""
    if isinstance(o, dict):
        return {k: scrub(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [scrub(v) for v in o]
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float):
        return None if (o != o or math.isinf(o)) else o
    return o

