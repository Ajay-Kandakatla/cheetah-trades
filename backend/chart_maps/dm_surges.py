"""📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (2026-12-20).

Ajay 2026-12-20, verbatim:
  "On all the DUAL MOMENTUM stocks can you add when there are breakouts and
   rapid. Add a small note on charts like Quallmaggie does. if they are tied
   to earning reports or analyst rating or theme related increase. Like for
   Semis usually. Add notes on the charts with pointers on when the bursts
   happened and why when there are huge surges of 20 to 30% in a month or
   sometimes a week... like SLS had one recently and NTSK also"

WHAT THIS IS. Per Dual Momentum leader: every SURGE of `SURGE_MIN_PCT` or more
inside `SURGE_WEEK` or `SURGE_MONTH` closed sessions (overlapping stretches are
one surge, low close to high close), the Breakouts page's own breakout days
(`sepa.volume.breakout_points`, verbatim), and what this app had ON FILE around
each surge, read through the 📉 tab's catalyst engine (`fallen_catalysts`).
Each dated item gets a ROLE by the first session that could react to it
(`FC.public_by_close` asked per session): at the START of the surge, LATER
inside it, or AFTER its high. Only a start item can be the word beside the
surge's %; nothing dated after the first session's close is ever that word.

FACTS, NEVER CAUSES. "A date that lines up, never proof of cause." Item text is
the STORED text; this module composes no reason.

CACHE ONLY. `build` runs inside the 🏎️ tab's background memo build: ONE cached
frames read for the pool, ONE `FC.load`, ONE more cached frames read for the
group members. It never fetches, never raises, and WRITES NOTHING.

UNMEASURED and DISPLAY ONLY: no study says a surge, a breakout or a word beside
it tells what the name does next. It changes no gate, filter, sort or alert.
"""
from __future__ import annotations

import bisect
import copy
import logging
import math
import statistics
import time
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps import fallen_catalysts as FC
from rotation import tracker as T
from sepa import volume as V

log = logging.getLogger("chart_maps.dm_surges")

ET = ZoneInfo("America/New_York")

# ---------------------------------------------------------------------------
# constants — the ONLY numbers this module may type (spec §3.1)
# ---------------------------------------------------------------------------
SURGE_MIN_PCT = 20.0                    # his words "huge surges of 20 to 30%" — the floor
SURGE_WEEK = T.WINDOW_FAST              # "sometimes a week"
SURGE_MONTH = T.WINDOW_SHORT            # "in a month"
LOOKBACK = V.BREAKOUT_COUNT_LOOKBACK    # the breakout engine's own year
TAG_BEFORE = FC.WINDOW_BEFORE           # the 📉 tab's window
TAG_KINDS = ("earnings", "analyst", "medical", "filing", "news")
WORD_KINDS = ("earnings", "analyst", "medical", "filing")       # news is never a word
ANALYST_WORD_ACTIONS = FC.ANALYST_CHANGE_ACTIONS                # None = every action (HIS CALL 12)
EVENT_MARKS = True                      # a later-inside item gets its own mark (HIS CALL 11)
THEME_TAG_CUT = None                    # mirrors FC.GROUP_DAY_CUT: no cut until he gives one
NOTE_ITEMS_MAX = 3                      # display cap per role (payload size, not a rule)
_WORD_SHORT = {"analyst action": "analyst", "8-K / offering": "8-K"}
WORD_LABELS = {k: _WORD_SHORT.get(v, v) for k, v in FC.KIND_LABELS.items()}
NO_CAUSE = "no tagged cause"
AFTER_HIGH = "after the high"
CAVEAT = "A date that lines up, never proof of cause."
BREAKOUT_AVG_WORDS = "its 50-day average"
BREAKOUT_LEGEND = ("Breakout = the Breakouts page's rule: a close above the prior 21-session "
                   f"closing high on volume above 1.5× {BREAKOUT_AVG_WORDS}, with the close in "
                   "the upper half of the day.")
MARK = "\U0001F4DD"                     # 📝
SURGE_KIND = "dm_surge"
EVENT_KIND = "dm_event"
BREAKOUT_KIND = "dm_breakout"
ROLE_START = "start"
ROLE_DURING = "during"
ROLE_AFTER = "after"
ROLES = (ROLE_START, ROLE_DURING, ROLE_AFTER)
BOARD_HEADLINE_WORDS = "Surge and breakout notes"
UNMEASURED_LINE = ("UNMEASURED: no study here says a surge, a breakout or a word beside it "
                   "tells what the name does next. It changes no gate, filter, sort or alert.")
_EPS = 1e-9                             # float allowance on the floor (120/100 - 1 < 0.2)

# the served keys of one surge (full detail) and of the one-line form
FULL_KEYS = ("date", "high_date", "pct", "sessions", "open", "label", "word", "theme_note",
             "start_kind", "head", "start_line", "during_line", "items", "items_more",
             "group_line", "gaps_line")
LINE_KEYS = ("date", "high_date", "pct", "sessions", "open", "in_window", "label", "word",
             "theme_note", "start_kind", "head")


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _fin(v) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _iso(ts) -> str:
    """The bar date — identical to `board._row_date` and `volume._date_str`.
    Never converted to ET (Massive stamps day bars 02:00 UTC)."""
    return ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}" + ("" if n == 1 else "s")


# ---------------------------------------------------------------------------
# 3.1 — surges (PURE)
# ---------------------------------------------------------------------------
def find_surges(days: list, closes: list, *, lookback: int = LOOKBACK) -> list:
    """Every surge on EVERY closed bar given (oldest first, no tail).

    1. per bar j: the LATEST i in [j - SURGE_MONTH, j - 1] with a rise of
       SURGE_MIN_PCT or more -> window (i, j) (the shortest that qualifies);
    2. windows sorted by (i, j), interval union (i <= J joins, J = max);
    3. per cluster: P = first highest close, L = last lowest close in [I, P];
       dropped when L == P or the rise is under the floor;
    4. kept when the first session (L + 1) is inside the last `lookback` bars.
    A non-finite or non-positive close breaks the series: only the bars after
    the last such close are read."""
    days = list(days or [])
    raw = list(closes or [])
    n = min(len(days), len(raw))
    if n < 2:
        return []
    c = [_fin(x) for x in raw[:n]]
    start = 0
    for k in range(n):
        if c[k] is None or c[k] <= 0:
            start = k + 1
    if n - start < 2:
        return []
    floor = SURGE_MIN_PCT - _EPS
    windows = []
    for j in range(start + 1, n):
        for i in range(j - 1, max(start, j - SURGE_MONTH) - 1, -1):
            if (c[j] / c[i] - 1.0) * 100.0 >= floor:
                windows.append((i, j))
                break
    windows.sort()
    clusters: list = []
    for i, j in windows:
        if clusters and i <= clusters[-1][1]:
            clusters[-1][1] = max(clusters[-1][1], j)
            clusters[-1][2].append((i, j))
        else:
            clusters.append([i, j, [(i, j)]])
    out = []
    for I, J, members in clusters:
        hi = max(c[I:J + 1])
        P = next(k for k in range(I, J + 1) if c[k] == hi)
        lo = min(c[I:P + 1])
        L = max(k for k in range(I, P + 1) if c[k] == lo)
        if L == P:
            continue
        pct = (c[P] / c[L] - 1.0) * 100.0
        if pct < floor:
            continue
        if L + 1 < n - lookback:
            continue
        out.append({"base_i": L, "first_i": L + 1, "high_i": P,
                    "base_date": str(days[L]), "date": str(days[L + 1]),
                    "high_date": str(days[P]),
                    "base_close": round(c[L], 4), "high_close": round(c[P], 4),
                    "pct": round(pct, 1), "sessions": P - L,
                    "fast": any(jj - ii <= SURGE_WEEK for ii, jj in members),
                    "open": P == n - 1})
    return out


# ---------------------------------------------------------------------------
# 3.2 — breakouts (the engine, verbatim)
# ---------------------------------------------------------------------------
def breakout_text(bp: dict) -> str:
    d = (bp or {}).get("date")
    text = f"breakout {d}"
    close = _fin((bp or {}).get("close"))
    if close is not None:
        text += f" · close {close:.2f}"
    ratio = _fin((bp or {}).get("vol_ratio"))
    if ratio is not None:
        text += f" · volume {ratio:.2f}× {BREAKOUT_AVG_WORDS}"
    return text


def breakouts_of(closed) -> list:
    """`V.breakout_points(closed)` -> [{"date", "text"}], oldest first."""
    out = []
    for bp in V.breakout_points(closed) or []:
        if isinstance(bp, dict) and bp.get("date"):
            out.append({"date": str(bp["date"]), "text": breakout_text(bp)})
    return out


# ---------------------------------------------------------------------------
# 3.3 — what was on file, by ROLE (PURE)
# ---------------------------------------------------------------------------
def reaction_day(item: dict, days: list) -> Optional[str]:
    """The first session `d` in `days` with d >= the item's date and the item
    public by that session's close (`FC.public_by_close`). None when none."""
    d0 = str((item or {}).get("date") or "")
    if not d0:
        return None
    k = bisect.bisect_left(days, d0)
    while k < len(days):
        if FC.public_by_close(item, days[k]):
            return days[k]
        k += 1
    return None


def wordable(item: dict) -> bool:
    """May this item be a word on the chart? A kind in WORD_KINDS; an analyst
    item only for a rating change / new coverage while ANALYST_WORD_ACTIONS is
    set. A headline never is."""
    kind = (item or {}).get("kind")
    if kind not in WORD_KINDS:
        return False
    if kind == "analyst":
        return ANALYST_WORD_ACTIONS is None or (item or {}).get("action") in ANALYST_WORD_ACTIONS
    return True


def _tag_lo(run: dict, days: list) -> str:
    """The session TAG_BEFORE before the surge's first session."""
    d = str(run.get("date") or "")
    k = bisect.bisect_left(days, d)
    if k < len(days) and days[k] == d:
        return days[max(0, k - TAG_BEFORE)]
    return str(run.get("base_date") or d)


def surge_items(sym: str, run: dict, days: list, src: dict) -> list:
    """FC's items inside [TAG_BEFORE before the first session, the high day],
    each with `role` and `reaction`."""
    lo = _tag_lo(run, days)
    hi = str(run.get("high_date") or "")
    items = FC.items_for(sym, {"date": hi, "window": {"lo": lo, "hi": hi}}, src,
                         after_label=AFTER_HIGH, kinds=TAG_KINDS)
    first = str(run.get("date") or "")
    for it in items:
        if it.get("after_drop"):
            it["role"], it["reaction"] = ROLE_AFTER, None
            continue
        r = reaction_day(it, days)
        it["reaction"] = r
        it["role"] = ROLE_START if (r is not None and r <= first) else ROLE_DURING
    return items


def start_word(items: list) -> Optional[str]:
    """The kind of the first wordable START item, in WORD_KINDS order."""
    kinds = {it.get("kind") for it in (items or [])
             if it.get("role") == ROLE_START and wordable(it)}
    return next((k for k in WORD_KINDS if k in kinds), None)


def _served(it: dict) -> dict:
    return {"role": it.get("role"), "kind": it.get("kind"), "date": it.get("date"),
            "text": it.get("text"), "url": it.get("url") or None}


def serve_items(items: list) -> tuple:
    """(served items, {role: n not served}). Per role: wordable items first
    (start by kind order then date; during by reaction then kind order, at most
    one per (kind, reaction)), then the rest by kind order then date, the first
    NOTE_ITEMS_MAX. After the high: the first NOTE_ITEMS_MAX in FC's order."""
    items = list(items or [])
    served: list = []
    more = {r: 0 for r in ROLES}
    for role in (ROLE_START, ROLE_DURING):
        mine = [it for it in items if it.get("role") == role]
        words = [it for it in mine if wordable(it)]
        rest = [it for it in mine if not wordable(it)]
        if role == ROLE_START:
            words.sort(key=lambda it: (WORD_KINDS.index(it["kind"]), str(it.get("date"))))
            kept = words
        else:
            words.sort(key=lambda it: (str(it.get("reaction") or ""),
                                       WORD_KINDS.index(it["kind"])))
            kept, seen = [], set()
            for it in words:
                k = (it["kind"], it.get("reaction"))
                if k in seen:
                    continue
                seen.add(k)
                kept.append(it)
        rest.sort(key=lambda it: (TAG_KINDS.index(it["kind"]), str(it.get("date"))))
        shown_rest = rest[:NOTE_ITEMS_MAX]
        more[role] = len(mine) - len(kept) - len(shown_rest)
        for it in kept:
            s = _served(it)
            if role == ROLE_DURING and EVENT_MARKS and it.get("reaction"):
                s["mark"] = it["reaction"]
                s["word"] = WORD_LABELS[it["kind"]]
            served.append(s)
        served.extend(_served(it) for it in shown_rest)
    after = [it for it in items if it.get("role") == ROLE_AFTER]
    served.extend(_served(it) for it in after[:NOTE_ITEMS_MAX])
    more[ROLE_AFTER] = max(0, len(after) - NOTE_ITEMS_MAX)
    return served, more


def closes_map(frame, *, tail: Optional[int] = None) -> dict:
    """{iso_day: close} off a daily frame (finite, positive closes only)."""
    if frame is None or not len(frame):
        return {}
    try:
        df = frame.tail(tail) if tail else frame
        out = {}
        for ts, v in zip(df.index, df["close"].tolist()):
            x = _fin(v)
            if x is not None and x > 0:
                out[_iso(ts)] = x
        return out
    except Exception:                                           # noqa: BLE001
        return {}


def _span_ret(closes: dict, lo: str, hi: str) -> Optional[float]:
    a, b = (closes or {}).get(lo), (closes or {}).get(hi)
    if a is None or b is None or a <= 0:
        return None
    return (b / a - 1.0) * 100.0


def group_span(sym, lo, hi, sector, closes_by_sym) -> dict:
    """`FC.group_day`'s keys + "line", over the surge's sessions (close on
    `hi` / close on `lo` - 1): the sector ETF, the theme's median member (the
    name left out; a member missing either date skipped) and RSP."""
    from sepa import universe as U
    sym = str(sym or "").upper()
    cb = closes_by_sym or {}
    etf = T.SECTOR_ETF.get(sector) if sector else None
    etf_pct = _span_ret(cb.get(etf), lo, hi) if etf else None
    theme = U.THEME_BY_TICKER.get(sym)
    vals = []
    if theme:
        for m in U.THEME_UNIVERSE.get(theme) or []:
            m = str(m).upper()
            if m == sym:
                continue
            v = _span_ret(cb.get(m), lo, hi)
            if v is not None:
                vals.append(v)
    med = statistics.median(vals) if vals else None
    rsp = _span_ret(cb.get(T.BENCHMARK), lo, hi)
    parts = []
    if etf and etf_pct is not None:
        parts.append(f"{etf} {FC._pct_txt(etf_pct, 1)}")
    if theme and med is not None:
        parts.append(f"theme {theme} median {FC._pct_txt(med, 1)} (n={len(vals)})")
    if rsp is not None:
        parts.append(f"{T.BENCHMARK} {FC._pct_txt(rsp, 1)}")
    return {"sector": sector, "sector_etf": etf,
            "sector_etf_pct": None if etf_pct is None else round(etf_pct, 2),
            "theme": theme, "theme_median_pct": None if med is None else round(med, 2),
            "theme_n": len(vals), "rsp_pct": None if rsp is None else round(rsp, 2),
            "line": (" · ".join(parts) + " over the same sessions") if parts else ""}


def theme_note(group: dict) -> str:
    """The chart's theme part: only for a roster name whose median ROSE (his
    word "increase"; no other cut while THEME_TAG_CUT is None) and whose
    printed text is not +0%."""
    g = group or {}
    theme, med = g.get("theme"), _fin(g.get("theme_median_pct"))
    if not theme or med is None or med <= 0:
        return ""
    if THEME_TAG_CUT is not None and med < THEME_TAG_CUT:
        return ""
    num = f"{med:+.0f}"
    if num.lstrip("+-") == "0":
        return ""
    return f"{str(theme).replace('_', ' ')} {FC._m(num)}%"


def coverage(sym: str, src: dict) -> dict:
    """{kind: {"available", "n", "first", "last"}} — the SYMBOL's own items."""
    sym = str(sym or "").upper()
    out = {}
    for kind in TAG_KINDS:
        s = (src or {}).get(kind) or {}
        dates = sorted(str(it.get("date")) for it in (s.get("by_sym") or {}).get(sym, [])
                       if it.get("date"))
        out[kind] = {"available": bool(s.get("available")), "n": len(dates),
                     "first": dates[0] if dates else None,
                     "last": dates[-1] if dates else None}
    return out


def gaps_line(run: dict, items: list, cov: dict) -> str:
    """What this app could NOT see at the start, per kind with no start item:
    an unreadable source, a kind with nothing for this name, a name's first
    item after the first session, or its last item before the tag window."""
    have = {it.get("kind") for it in (items or []) if it.get("role") == ROLE_START}
    first = str((run or {}).get("date") or "")
    lo = str((run or {}).get("tag_lo") or (run or {}).get("base_date") or first)
    parts, none = [], []
    for kind in TAG_KINDS:
        if kind in have:
            continue
        c = (cov or {}).get(kind) or {}
        label = FC.KIND_LABELS[kind]
        if not c.get("available"):
            parts.append(f"{label}: source unreadable")
        elif not c.get("n"):
            none.append(label)
        elif c.get("first") and c["first"] > first:
            parts.append(f"{label}: first on file {c['first']}")
        elif c.get("last") and c["last"] < lo:
            parts.append(f"{label}: last on file {c['last']}")
    if none:
        parts.append("none for this name: " + ", ".join(none))
    return ("Not covered at the start — " + " · ".join(parts)) if parts else ""


def label_of(run: dict) -> str:
    return FC._m("%+.0f%%/%dd" % (float(run["pct"]), int(run["sessions"])))


def head_of(run: dict) -> str:
    n = int(run["sessions"])
    pct = FC._m("%+.1f" % float(run["pct"]))
    unit = "session" if n == 1 else "sessions"
    txt = (f"{pct}% in {n:,} {unit} · {run['date']} → {run['high_date']}"
           f" · {float(run['base_close']):.2f} → {float(run['high_close']):.2f}")
    return txt + (" · still at its high" if run.get("open") else "")


def note_for(sym, run, days, src, sector, closes_by_sym, cov) -> dict:
    """One surge, full detail (the memo form; `in_window` is the tile's)."""
    lo = _tag_lo(run, days)
    items = surge_items(sym, run, days, src)
    kind = start_word(items)
    served, more = serve_items(items)
    n_start = sum(1 for it in items if it.get("role") == ROLE_START)
    n_during = sum(1 for it in items if it.get("role") == ROLE_DURING)
    grp = group_span(sym, lo, run["high_date"], sector, closes_by_sym)
    if n_start:
        start_line = f"At the start ({lo} to {run['date']}): {n_start:,} dated on file."
    else:
        start_line = f"At the start ({lo} to {run['date']}): {NO_CAUSE} — nothing dated on file."
    during_line = (f"Later inside the surge (to {run['high_date']}): {n_during:,} dated on file."
                   if n_during else "")
    return {"date": run["date"], "high_date": run["high_date"], "pct": float(run["pct"]),
            "sessions": int(run["sessions"]), "open": bool(run.get("open")),
            "label": label_of(run), "word": WORD_LABELS[kind] if kind else "",
            "theme_note": theme_note(grp), "start_kind": kind, "head": head_of(run),
            "start_line": start_line, "during_line": during_line,
            "items": served, "items_more": more, "group_line": grp["line"],
            "gaps_line": gaps_line({**run, "tag_lo": lo}, items, cov)}


# ---------------------------------------------------------------------------
# 3.4 — build (I/O, never raises, never fetches, writes nothing)
# ---------------------------------------------------------------------------
def _norm(df):
    if df is None or getattr(df, "empty", True):
        return None
    out = df.rename(columns={col: str(col).lower() for col in df.columns})
    return out if "close" in out.columns else None


def _earnings_history(syms, names, db):
    """Every stored report a name has (`reports_map`) when the module has it,
    else the latest one (`last_report_map`)."""
    from sepa import earnings_watch as EW
    fn = getattr(EW, "reports_map", None) or EW.last_report_map
    return fn(list(syms)) or {}


def _median_date(dates: list) -> Optional[str]:
    dates = sorted(d for d in dates if d)
    return statistics.median_low(dates) if dates else None


def _sources(src: dict, syms: list) -> list:
    out = []
    for kind in TAG_KINDS:
        s = (src or {}).get(kind) or {}
        by = s.get("by_sym") or {}
        firsts, lasts, names = [], [], 0
        for sym in syms:
            ds = [str(it.get("date")) for it in by.get(sym, []) if it.get("date")]
            if ds:
                names += 1
                firsts.append(min(ds))
                lasts.append(max(ds))
        out.append({"key": kind, "label": FC.KIND_LABELS[kind],
                    "available": bool(s.get("available")), "names": names,
                    "first_median": _median_date(firsts),
                    "last": max(lasts) if lasts else None})
    return out


def _empty(t0: float) -> dict:
    return {"as_of": None, "lookback_bars": LOOKBACK, "by_sym": {}, "sources": [],
            "counts": {"names": 0, "surges": 0, "start_word": 0, "later_only": 0,
                       "no_word": 0, "breakouts": 0},
            "build_ms": round((time.time() - t0) * 1000.0, 2)}


def build(syms, *, now_et=None, frames_fn=None, profiles_fn=None, load_fn=None) -> dict:
    """ONE pass for the pool (newest first per name). Each step in its own try."""
    t0 = time.time()
    try:
        return _build(syms, now_et=now_et, frames_fn=frames_fn, profiles_fn=profiles_fn,
                      load_fn=load_fn, t0=t0)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm surges: build failed: %s", exc)
        return _empty(t0)


def _build(syms, *, now_et, frames_fn, profiles_fn, load_fn, t0) -> dict:
    from supply_demand.demand_reentry import split_today_partial
    syms = [s for s in dict.fromkeys(str(x or "").strip().upper() for x in (syms or [])) if s]
    if frames_fn is None:
        from sepa import prices
        frames_fn = prices.bulk_cached_frames
    now = now_et or datetime.now(ET)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ET)
    now = now.astimezone(ET)

    # 1 — cached frames, closed bars only
    try:
        frames = frames_fn(syms) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm surges: frames unavailable: %s", exc)
        frames = {}
    closed: dict = {}
    for s in syms:
        try:
            df = _norm(frames.get(s))
            if df is None:
                continue
            df = split_today_partial(df, now)[0]
            if df is not None and len(df):
                closed[s] = df
        except Exception as exc:                                # noqa: BLE001
            log.debug("dm surges: %s frame unusable: %s", s, exc)
    if not closed:
        return _empty(t0)

    # 2 — surges on every closed close, breakouts by the engine
    per: dict = {}
    for s, df in closed.items():
        try:
            days = [_iso(ts) for ts in df.index]
            runs = find_surges(days, df["close"].tolist())
        except Exception as exc:                                # noqa: BLE001
            log.debug("dm surges: %s surges unreadable: %s", s, exc)
            days, runs = [], []
        try:
            bos = breakouts_of(df)
        except Exception as exc:                                # noqa: BLE001
            log.debug("dm surges: %s breakouts unreadable: %s", s, exc)
            bos = []
        per[s] = {"days": days, "runs": runs, "breakouts": bos}

    # 3 — names and sectors
    try:
        profiles = (profiles_fn or FC.company_profiles)(sorted(closed)) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm surges: profiles unavailable: %s", exc)
        profiles = {}
    names = {s: (profiles.get(s) or {}).get("name") for s in closed}
    sectors = {s: (profiles.get(s) or {}).get("sector") for s in closed}

    # 4 — what was on file (ONE load), coverage per name
    loaded = sorted(closed)
    try:
        src = (load_fn or FC.load)(loaded, names=names,
                                   readers={"earnings": _earnings_history}) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm surges: catalyst sources unavailable: %s", exc)
        src = {}
    cov = {s: coverage(s, src) for s in loaded}

    # 5 — ONE more cached read for the group members not already held
    from sepa import universe as U
    tail = LOOKBACK + SURGE_MONTH + 1
    want = {T.BENCHMARK}
    for s in loaded:
        if not per[s]["runs"]:
            continue
        etf = T.SECTOR_ETF.get(sectors.get(s)) if sectors.get(s) else None
        if etf:
            want.add(etf)
        th = U.THEME_BY_TICKER.get(s)
        if th:
            want |= {str(m).upper() for m in (U.THEME_UNIVERSE.get(th) or [])}
    closes_by_sym = {s: closes_map(df, tail=tail) for s, df in closed.items() if s in want}
    missing = sorted(g for g in want if g not in closed)
    if missing and any(per[s]["runs"] for s in loaded):
        try:
            extra = frames_fn(missing) or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("dm surges: group frames unavailable: %s", exc)
            extra = {}
        for g in missing:
            try:
                df = _norm(extra.get(g))
                if df is not None:
                    df = split_today_partial(df, now)[0]
                    closes_by_sym[g] = closes_map(df, tail=tail)
            except Exception as exc:                            # noqa: BLE001
                log.debug("dm surges: group frame %s unusable: %s", g, exc)

    # 6 — one note per surge, full detail
    by_sym: dict = {}
    counts = {"names": 0, "surges": 0, "start_word": 0, "later_only": 0, "no_word": 0,
              "breakouts": 0}
    as_of = None
    for s in loaded:
        p = per[s]
        notes = []
        for run in p["runs"]:
            try:
                notes.append(note_for(s, run, p["days"], src, sectors.get(s), closes_by_sym,
                                      cov[s]))
            except Exception as exc:                            # noqa: BLE001
                log.debug("dm surges: %s note %s failed: %s", s, run.get("date"), exc)
        notes.reverse()
        bos = list(reversed(p["breakouts"]))
        last = p["days"][-1] if p["days"] else None
        by_sym[s] = {"runs": notes, "breakouts": bos, "bars": len(p["days"]), "as_of": last}
        if last and (as_of is None or last > as_of):
            as_of = last
        counts["names"] += 1
        counts["breakouts"] += len(bos)
        for n in notes:
            counts["surges"] += 1
            if n.get("start_kind"):
                counts["start_word"] += 1
            elif any(it.get("mark") for it in n.get("items") or []):
                counts["later_only"] += 1
            else:
                counts["no_word"] += 1
    return {"as_of": as_of, "lookback_bars": LOOKBACK, "by_sym": by_sym,
            "sources": _sources(src, loaded), "counts": counts,
            "build_ms": round((time.time() - t0) * 1000.0, 2)}


# ---------------------------------------------------------------------------
# the served blocks (PURE; fresh dicts every call, the memo is never touched)
# ---------------------------------------------------------------------------
def _line_form(run: dict) -> dict:
    out = {k: copy.deepcopy(run.get(k)) for k in LINE_KEYS if k != "in_window"}
    out["in_window"] = False
    return {k: out[k] for k in LINE_KEYS}


def tile_block(sym_notes, *, first_bar, last_bar,
               drawn_bars: Optional[int] = None) -> Optional[dict]:
    """{"block": the tile's `dm_surges`, "markers": [{"date", "kind"}]} — or
    None for a name with no surge and no breakout. A surge is ON the chart
    when its FIRST session is inside [first_bar, last_bar]. `drawn_bars` = the
    bars the tile draws (None = unknown): at `LOOKBACK` or more the window note
    drops "Window: 1 year draws them." — that window is already on screen (an
    in-session today bar shifts the first drawn bar one session right)."""
    if not isinstance(sym_notes, dict):
        return None
    runs = [r for r in (sym_notes.get("runs") or []) if isinstance(r, dict)]
    bos = [b for b in (sym_notes.get("breakouts") or []) if isinstance(b, dict)]
    if not runs and not bos:
        return None
    fb, lb = str(first_bar or ""), str(last_bar or "")

    def inside(d) -> bool:
        return bool(fb) and bool(lb) and fb <= str(d or "") <= lb

    served_runs, markers, marks = [], [], []
    for r in runs:
        if inside(r.get("date")):
            full = {k: copy.deepcopy(r.get(k)) for k in FULL_KEYS}
            full["in_window"] = True
            served_runs.append(full)
            markers.append({"date": str(r["date"]), "kind": SURGE_KIND})
            for it in full.get("items") or []:
                m = it.get("mark")
                if m and inside(m) and m not in marks:
                    marks.append(m)
        else:
            served_runs.append(_line_form(r))
    markers.extend({"date": m, "kind": EVENT_KIND} for m in marks)
    served_bos = []
    for b in bos:
        iw = inside(b.get("date"))
        served_bos.append({"date": str(b.get("date")), "in_window": iw,
                           "text": str(b.get("text") or "")})
        if iw:
            markers.append({"date": str(b["date"]), "kind": BREAKOUT_KIND})
    bars = int(sym_notes.get("bars") or 0)
    lookback = min(LOOKBACK, bars) if bars else LOOKBACK
    runs_line = ""
    if runs:
        latest = runs[0]
        runs_line = (f"{MARK} {_plural(len(runs), 'surge')} of +{SURGE_MIN_PCT:g}% or more in "
                     f"{lookback:,} sessions — latest {latest.get('label')} from "
                     f"{latest.get('date')}")
        if latest.get("word"):
            runs_line += f" · {latest['word']}"
        if latest.get("theme_note"):
            runs_line += f" · {latest['theme_note']}"
    breakouts_line = (f"{_plural(len(bos), 'breakout')} — latest {bos[0].get('date')}"
                      if bos else "")
    left = [r for r in runs if fb and str(r.get("date") or "") < fb]
    into = [r for r in left if str(r.get("high_date") or "") >= fb]
    window_note = None
    if left:
        window_note = (f"{_plural(len(left), 'surge')} began before this chart's first bar "
                       f"({fb})")
        if into:
            window_note += (f"; {len(into):,} of them "
                            f"{'runs' if len(into) == 1 else 'run'} into it")
        try:
            full_year = drawn_bars is not None and int(drawn_bars) >= LOOKBACK
        except (TypeError, ValueError, OverflowError):
            full_year = False
        window_note += "." if full_year else ". Window: 1 year draws them."
    block = {"as_of": sym_notes.get("as_of"), "lookback_bars": lookback,
             "runs": served_runs, "breakouts": served_bos, "runs_line": runs_line,
             "breakouts_line": breakouts_line, "window_note": window_note, "caveat": CAVEAT}
    return {"block": block, "markers": markers}


def _sources_line(sources: list) -> str:
    parts = []
    for i, s in enumerate(sources or []):
        label = s.get("label") or FC.KIND_LABELS.get(s.get("key"), s.get("key"))
        if not s.get("available"):
            parts.append(f"{label}: source unreadable")
            continue
        n = int(s.get("names") or 0)
        if not n:
            parts.append(f"{label}: none on file")
            continue
        txt = f"{label}: {n:,}{' names' if not parts else ''}, newest {s.get('last')}"
        if s.get("first_median"):
            txt += f", half start {s['first_median']} or later"
        parts.append(txt)
    return ("On file — " + " · ".join(parts)) if parts else ""


def _counts_line(c: dict) -> str:
    c = c or {}

    def n(k):
        return int(c.get(k) or 0)
    return (f"{n('surges'):,} surges on {n('names'):,} names in {LOOKBACK:,} sessions · "
            f"{n('start_word'):,} start on a dated item · {n('later_only'):,} more have one "
            f"later inside · {n('no_word'):,} with no word · {n('breakouts'):,} breakouts")


def board_block(notes) -> Optional[dict]:
    """`dual_momentum_board.surge_notes` — None when there are no notes."""
    if not isinstance(notes, dict) or not notes.get("by_sym"):
        return None
    sources = copy.deepcopy(notes.get("sources") or [])
    counts = copy.deepcopy(notes.get("counts") or {})
    return {"headline": f"{MARK} {BOARD_HEADLINE_WORDS} — how to read them",
            "lines": rules_lines(), "sources_line": _sources_line(sources),
            "counts_line": _counts_line(counts), "as_of": notes.get("as_of"),
            "sources": sources, "counts": counts}


def rules_lines() -> list:
    """The fold's lines AND the ⓘ section's picks — every number from the
    constants above, read at call time."""
    words = ", ".join(
        WORD_LABELS[k] + (" (rating change or new coverage)"
                          if k == "analyst" and ANALYST_WORD_ACTIONS is not None else "")
        for k in WORD_KINDS)
    never = ("Headlines and maintained ratings are" if ANALYST_WORD_ACTIONS is not None
             else "Headlines are")
    lines = [
        (f"Surge = closes up {SURGE_MIN_PCT:g}% or more inside {SURGE_WEEK} sessions (a week) "
         f"or {SURGE_MONTH} sessions (a month). Stretches that overlap are one surge, measured "
         f"from its low close to its high close. The note sits on its first session; the last "
         f"{LOOKBACK} sessions are read."),
        BREAKOUT_LEGEND,
        (f"The word beside the % is what this app had on file when the surge BEGAN: dated from "
         f"{TAG_BEFORE} session before its first session to that session's close. In order: "
         f"{words}. {CAVEAT}"),
    ]
    if EVENT_MARKS:
        lines.append(f"A small word on a later bar is a dated item that came out during the "
                     f"surge, on the first session that could react to it. {never} never a "
                     f"word; they are in the fold under the chart.")
    lines += [
        ("A theme and a % = the median of the name's theme roster over the same sessions, the "
         "name left out. It moved with its group; nothing here says why."),
        (f"No word = {NO_CAUSE}: this app holds nothing dated at the start. It does not mean "
         f"nothing happened — each fold says what is on file for that name and from when."),
        UNMEASURED_LINE,
    ]
    return lines
