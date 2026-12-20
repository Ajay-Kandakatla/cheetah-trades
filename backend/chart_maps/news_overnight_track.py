"""🧾 Track record of the 🌙 overnight-news label — the ACTUAL win rate (spec news_track/build/spec.md §3.3, WP be-track).

Ajay 2026-12-20, verbatim: "During our scan for all stocks use this new results to have a bullish or bearish sentiment
and also maintaing a track record... of if the reaction is actual winrate"

Mongo READS only (labels, reactions, the newest verdict). Every number comes from the measure engine
(`studies.news_overnight_measure`, imported lazily as M); this module adds NO statistic and owns NO resampling code:
  rows, guard, final-only rule, counted drops, `live`   M.build_rows
  per-side counts / rates / means                        M._side_stats
  vs the same day's names (the one estimate with an      M.long_only on a win-indicator copy of the rows, and on the
  interval)                                              rows themselves; M.boot_ci under BOTH of M's clusters, the
                                                         wider pair served, only above M's floors (M._too_small)
  floors, have                                           M._counts, M.NO_MIN_*
  cost line                                              M.long_short at every M.COSTS_BPS level
Labels scored before the open and labels scored after it are NEVER pooled: two cumulative blocks split on r["live"]
exactly as M.measure. Never writes, never settles a session, never starts a scoring run. UNMEASURED; display only.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import threading
from datetime import date, datetime, timezone
from typing import Callable, Optional

from . import news_overnight_core as C

log = logging.getLogger("chart_maps.news_overnight_track")

TR_PAPER_BREAK_BPS = 20     # a CITATION, not a pick: Lopez-Lira & Tang, arXiv 2304.07619v6 §6.2 — "A transaction cost of 20 bps round-trip makes the strategy unprofitable."
TR_COST_SECTION = "\u00a76.2"
TR_RATE_DP, TR_PCT_DP = 1, 2                      # display precision only
TRACK_PATH = "/chart-maps/news/overnight/track"
STATE_EMPTY, STATE_TOO_SMALL, STATE_DESCRIPTIVE = "empty", "too_small", "descriptive"
ROW_FINAL, ROW_PARTIAL, ROW_PENDING, ROW_OPEN, ROW_NO_BARS = "final", "partial", "pending", "open", "no_bars"
KIND_LIVE, KIND_LATE = "live", "late"                                         # [fixed: C2] M.measure's `live` / `backfill` split
KIND_LABEL = {KIND_LIVE: "Scored before the open", KIND_LATE: "Scored after the open"}
SCORED_BEFORE, SCORED_AFTER, SCORED_MIXED = "before_open", "after_open", "mixed"
SIDE_WORD = {"bull": "\U0001F7E2 bullish", "bear": "\U0001F534 bearish"}
CI_METHOD = "the wider of the symbol-clustered and the session-clustered bootstrap"

EXIT_OK, EXIT_ARGS, EXIT_STORE = 0, 2, 3
_BADGE_UNMEASURED = "UNMEASURED"             # the same word news_overnight.served()["badge"] falls back to (pinned by test)
_LINE_THREAD = "news-overnight-track-line"
_REACTION_FIELDS = {"session": 1, "symbol": 1, "state": 1, "oc": 1, "gap": 1, "prev_close": 1}
_SIDE_NAME = {"bull": "bullish", "bear": "bearish"}
_EMPTY_LINE = "No session scored before the open has settled yet. A session's row fills from the day after it " \
              "closes, once it is settled."
_EMPTY_SUMMARY = "Track record: no session scored before the open has settled yet."
_LINKS_LABEL = "StockTwits-linked news"
_LINKS_APART = "StockTwits-linked news is its own record. It is never pooled with the news feed."
_LINKS_HEAD = "Track record \u00b7 StockTwits-linked \u00b7 "
_LINKS_EMPTY_SUMMARY = "Track record \u00b7 StockTwits-linked: no session scored before the open has settled yet."
_LABEL_PROJECTION = {"title": 0}             # `url` is KEPT: C.read_excluded reads it (spec 2026-12-21 F8)

_MEMO_LOCK = threading.Lock()
_MEMO = {"line": None, "links_line": None, "at": 0.0, "running": False}
_MEMO_KEY = {C.NO_FEED_MASSIVE: "line", C.NO_FEED_ST: "links_line"}      # one line per feed, filled by ONE served()


def _m():
    from studies import news_overnight_measure as M
    return M


def _store_down_reason() -> str:
    from . import news_overnight as NO
    return NO.STATE_STORE_DOWN


# ── formatting (display precision only) ───────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _signed(x, dp) -> str:
    """'+4.9' / '\u22122.0' (U+2212) / '0.0'; non-finite or None → '\u2014'."""
    v = _fin(x)
    if v is None:
        return "\u2014"
    r = round(v, dp)
    if r > 0:
        return ("+%." + str(dp) + "f") % r
    if r < 0:
        return ("\u2212%." + str(dp) + "f") % -r
    return ("%." + str(dp) + "f") % 0.0


def _pct(x, dp) -> Optional[float]:
    """A FRACTION → percent through C.frac_to_pct, rounded; None-safe, non-finite → None."""
    v = _fin(x)
    if v is None:
        return None
    p = _fin(C.frac_to_pct(v))
    return None if p is None else round(p, dp)


def _pair(pr, dp) -> list:
    if not pr or len(pr) != 2:
        return [None, None]
    lo, hi = _pct(pr[0], dp), _pct(pr[1], dp)
    return [None, None] if lo is None or hi is None else [lo, hi]


def _now(now) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, str):
        return datetime.fromisoformat(now.replace("Z", "+00:00"))
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _plural(n) -> str:
    return "" if int(n) == 1 else "s"


# ── the pieces of a row ───────────────────────────────────────────────────────────────────────────────────────
def _base(rows, field="oc") -> dict:
    """All FINAL names, any label: n, up (v > 0), down (v < 0), up_rate, down_rate (None when n == 0). FRACTIONS."""
    vals = [v for v in (_fin(r.get(field)) for r in rows) if v is not None]
    n = len(vals)
    up = sum(1 for v in vals if v > 0)
    down = sum(1 for v in vals if v < 0)
    return {"n": n, "up": up, "down": down,
            "up_rate": (up / n if n else None), "down_rate": (down / n if n else None)}


def _side_out(stats: dict) -> dict:
    """One side of M._side_stats → counts and percents. An empty side is BLANK (None), never 0%."""
    n = int((stats or {}).get("n") or 0)
    hit = _fin((stats or {}).get("hit_rate"))
    mean = _fin((stats or {}).get("mean"))
    if n <= 0 or hit is None:
        return {"final": n if n > 0 else 0, "wins": 0, "win_rate_pct": None, "mean_pct": None}
    return {"final": n, "wins": int(round(hit * n)), "win_rate_pct": _pct(hit, TR_RATE_DP),
            "mean_pct": _pct(mean, TR_PCT_DP)}


def _side_block(oc: dict, gp: dict) -> dict:
    a, g = _side_out(oc), _side_out(gp)
    return {"final": a["final"], "wins": a["wins"], "win_rate_pct": a["win_rate_pct"], "mean_pct": a["mean_pct"],
            "gap_final": g["final"], "gap_wins": g["wins"], "gap_win_rate_pct": g["win_rate_pct"],
            "gap_mean_pct": g["mean_pct"]}


def _base_block(b: dict, bg: dict) -> dict:
    return {"final": b["n"], "up": b["up"], "up_rate_pct": _pct(b["up_rate"], TR_RATE_DP),
            "down": b["down"], "down_rate_pct": _pct(b["down_rate"], TR_RATE_DP),
            "gap_final": bg["n"], "gap_up_rate_pct": _pct(bg["up_rate"], TR_RATE_DP),
            "gap_down_rate_pct": _pct(bg["down_rate"], TR_RATE_DP)}


def _gap_rows(rows) -> list:
    return [r for r in rows if r.get("gap") is not None]


# ── the excess (vs the same day's names) — the one estimate that carries an interval ─────────────────────────
def _win_rows(rows, side) -> list:
    """Copies. bull → oc := 1.0 if oc > 0 else 0.0 · bear → total := -total, oc := 1.0 if oc < 0 else 0.0."""
    if side == "bull":
        return [{**r, "oc": 1.0 if r["oc"] > 0 else 0.0} for r in rows]
    return [{**r, "total": -r["total"], "oc": 1.0 if r["oc"] < 0 else 0.0} for r in rows]


def _mean_rows(rows, side) -> list:
    """bull → the rows as they are · bear → copies with total := -total (oc untouched)."""
    if side == "bull":
        return rows
    return [{**r, "total": -r["total"]} for r in rows]


def _wider(a, b) -> list:
    """A None in either pair → [None, None]; else the pair with the larger hi − lo; a tie → b."""
    if a is None or b is None or len(a) != 2 or len(b) != 2 or None in tuple(a) or None in tuple(b):
        return [None, None]
    return list(a) if (a[1] - a[0]) > (b[1] - b[0]) else list(b)


def _excess_ci(derived, *, seed=None, draws=None) -> list:
    """[lo, hi] FRACTIONS or [None, None]. `draws` None → M.BOOT_DRAWS (the probe script passes a smaller one)."""
    M = _m()
    v, n = M.long_only(derived)
    if v is None or n < 2 or len({r["symbol"] for r in derived if r["total"] > 0}) < 2:
        return [None, None]                               # fewer than 2 sessions or 2 symbols on the side → no interval, never a zero-width one
    level, s = 1.0 - M.ALPHA, int(seed or M.SEED)
    d = M.BOOT_DRAWS if draws is None else int(draws)
    sym = M.boot_ci(derived, "long_only", M._rng(s, "lo_boot_sym"), cluster="symbol", level=level, draws=d)
    ses = M.boot_ci(derived, "long_only", M._rng(s, "lo_boot_sess"), cluster="session", level=level, draws=d)
    return _wider(sym, ses)


def excess(rows, *, ci=True, too_small=True, seed=None) -> dict:
    M = _m()
    out = {}
    for side in ("bull", "bear"):
        w, n = M.long_only(_win_rows(rows, side))        # mean over sessions of (side win rate − that day's base ↑ / ↓ rate)
        m, _ = M.long_only(_mean_rows(rows, side))       # mean over sessions of (side mean − mean of ALL that day's names)
        do = ci and not too_small and w is not None
        out[side] = {"sessions": int(n),
                     "win_pts": _pct(w, TR_RATE_DP),
                     "win_ci_pts": _pair(_excess_ci(_win_rows(rows, side), seed=seed) if do else [None, None],
                                         TR_RATE_DP),
                     "mean_pct": _pct(m, TR_PCT_DP),
                     "mean_ci_pct": _pair(_excess_ci(_mean_rows(rows, side), seed=seed) if do else [None, None],
                                          TR_PCT_DP)}
    return out


# ── splits and blocks ─────────────────────────────────────────────────────────────────────────────────────────
def price_split(rows) -> dict:
    """M.measure's own price split (`price_le_5` / `price_gt_5`), the same two filters by name."""
    M = _m()
    le = [r for r in rows if r["prev_close"] is not None and r["prev_close"] <= M.PRICE_SPLIT_USD]
    gt = [r for r in rows if r["prev_close"] is not None and r["prev_close"] > M.PRICE_SPLIT_USD]

    def bucket(rs, label):
        st = M._side_stats(rs, "oc")
        b = _base(rs, "oc")
        return {"label": label, "bull": _side_out(st["bull"]), "bear": _side_out(st["bear"]),
                "base": {"final": b["n"], "up_rate_pct": _pct(b["up_rate"], TR_RATE_DP),
                         "down_rate_pct": _pct(b["down_rate"], TR_RATE_DP)}}

    return {"split_usd": M.PRICE_SPLIT_USD, "unknown": len(rows) - len(le) - len(gt),
            "le": bucket(le, "prior close \u2264 $%g" % M.PRICE_SPLIT_USD),
            "gt": bucket(gt, "prior close > $%g" % M.PRICE_SPLIT_USD)}


def _excess_line(kind, side, ex, too_small, ci_level_pct) -> str:
    M = _m()
    n = ex["sessions"]
    if too_small:
        tail = " \u00b7 %s, no interval" % C.VERDICT_BADGES["too_small"]
    elif ex["win_ci_pts"][0] is not None and ex["win_ci_pts"][1] is not None:
        tail = " \u00b7 %d%% interval %s to %s pts" % (ci_level_pct, _signed(ex["win_ci_pts"][0], TR_RATE_DP),
                                                     _signed(ex["win_ci_pts"][1], TR_RATE_DP))
    else:
        tail = ""
    return ("%s \u00b7 %s vs the same day's names: win rate %s pts \u00b7 mean %s%% (%d session%s with %d+ %s names)%s"
            % (KIND_LABEL[kind], SIDE_WORD[side], _signed(ex["win_pts"], TR_RATE_DP),
               _signed(ex["mean_pct"], TR_PCT_DP), n, _plural(n), M.MIN_LEG_NAMES, _SIDE_NAME[side], tail))


def kind_block(rows, kind, *, ci=True, seed=None) -> Optional[dict]:
    """One cumulative block: the rows scored before the open (KIND_LIVE) or after it (KIND_LATE), never both."""
    M = _m()
    want = kind == KIND_LIVE
    rows = [r for r in rows if r["live"] is want]
    if not rows:
        return None
    oc, gp = M._side_stats(rows, "oc"), M._side_stats(_gap_rows(rows), "gap")
    have = M._counts(rows)
    too_small = bool(M._too_small(have))
    s = int(seed or M.SEED)
    ci_level_pct = int(round((1.0 - M.ALPHA) * 100))
    ex = excess(rows, ci=ci, too_small=too_small, seed=s)
    bull, bear = _side_block(oc["bull"], gp["bull"]), _side_block(oc["bear"], gp["bear"])
    bull = {"final": bull["final"], "symbols": have["bull_symbols"], **{k: v for k, v in bull.items() if k != "final"}}
    bear = {"final": bear["final"], "symbols": have["bear_symbols"], **{k: v for k, v in bear.items() if k != "final"}}
    lines = [_excess_line(kind, side, ex[side], too_small, ci_level_pct)
             for side in ("bull", "bear") if ex[side]["sessions"] >= 1]
    return {"kind": kind, "label": KIND_LABEL[kind], "sessions": len({r["session"] for r in rows}),
            "study_sessions": int(have["sessions"]),
            "bull": bull, "bear": bear,
            "base": _base_block(_base(rows, "oc"), _base(_gap_rows(rows), "gap")),
            "excess": ex, "excess_lines": lines, "price": price_split(rows),
            "too_small": too_small,
            "floors": {"sessions": M.NO_MIN_SESSIONS, "names": M.NO_MIN_NAMES, "symbols": M.NO_MIN_SYMBOLS},
            "have": {k: int(v) for k, v in have.items()},
            "ci_level_pct": ci_level_pct, "ci_method": CI_METHOD, "draws": M.BOOT_DRAWS, "seed": s}


# ── per-session rows ──────────────────────────────────────────────────────────────────────────────────────────
def session_rows(labels, reactions, *, now, feed=C.NO_FEED_MASSIVE) -> tuple:
    """(rows_out newest first, rows_all = M.build_rows(all labels, all reactions)[0], left counts). ONE feed's labels
    only (`feed` None → every feed); a label of another feed or with C.read_excluded is skipped before grouping, so a
    session with no label left is not listed (spec 2026-12-21 §3.6)."""
    M = _m()
    now = _now(now)
    lab_by, rx_by = {}, {}
    for d in labels or ():
        if not isinstance(d, dict) or d.get("prompt_version") != C.NO_PROMPT_VERSION:
            continue
        if (feed is not None and C.feed_of(d) != feed) or C.read_excluded(d):
            continue
        s = M._skey(d.get("session"))
        if s is not None:
            lab_by.setdefault(s, []).append(d)
    for r in reactions or ():
        if not isinstance(r, dict):
            continue
        s = M._skey(r.get("session"))
        if s is not None:
            rx_by.setdefault(s, []).append(r)
    left = {"names_before_cutoff": 0, "sessions_before_cutoff": 0, "sessions_refused_only": 0}
    out, every = [], []
    for s in sorted(lab_by, reverse=True):
        rows_s, info_s = M.build_rows(lab_by[s], rx_by.get(s, []), feed=feed)
        cov, drops = info_s["coverage"], info_s["drops"]
        kept = len(rows_s) + drops["unsettled"] + drops["no_bars"]
        left["names_before_cutoff"] += drops["before_guard"]
        if kept == 0:
            if drops["before_guard"] > 0:
                left["sessions_before_cutoff"] += 1
            else:
                left["sessions_refused_only"] += 1
            continue
        try:
            closed = C.settle_due(date.fromisoformat(s), now)
        except (TypeError, ValueError):
            closed = False
        if not closed:
            state = ROW_OPEN
        elif len(rows_s) == 0 and drops["unsettled"] > 0:
            state = ROW_PENDING
        elif len(rows_s) == 0:
            state = ROW_NO_BARS
        elif drops["unsettled"] > 0:
            state = ROW_PARTIAL
        else:
            state = ROW_FINAL
        oc, gp = M._side_stats(rows_s, "oc"), M._side_stats(_gap_rows(rows_s), "gap")
        b, bg = _base(rows_s, "oc"), _base(_gap_rows(rows_s), "gap")
        n_live = sum(1 for r in rows_s if r["live"])
        if not rows_s:
            scored = None
        elif n_live == len(rows_s):
            scored = SCORED_BEFORE
        elif n_live == 0:
            scored = SCORED_AFTER
        else:
            scored = SCORED_MIXED
        row = {"session": s, "state": state, "scored": scored}
        for side, pick in (("bull", lambda t: t > 0), ("bear", lambda t: t < 0)):
            sb = _side_block(oc[side], gp[side])
            row[side] = {"names": cov[side]["name_sessions"], "final": cov[side]["final"],
                         "live": sum(1 for r in rows_s if r["live"] and pick(r["total"])),
                         "pending": cov[side]["unsettled"], "no_bars": cov[side]["no_bars"],
                         **{k: v for k, v in sb.items() if k != "final"}}
        bb = _base_block(b, bg)
        row["base"] = {"names": kept, "final": len(rows_s), "live": n_live, "pending": drops["unsettled"],
                       "no_bars": drops["no_bars"], **{k: v for k, v in bb.items() if k != "final"}}
        out.append(row)
        every.extend(rows_s)
    every.sort(key=lambda r: (r["session"], r["symbol"]))
    return out, every, left


# ── cost ──────────────────────────────────────────────────────────────────────────────────────────────────────
def cost_block(rows, *, ci=True, too_small=True, seed=None) -> dict:
    """The long-short at every M.COSTS_BPS level, on the rows given (served() passes the LIVE rows only)."""
    M = _m()
    gross, n = M.long_short(rows)                                       # mean over sessions with both legs >= M.MIN_LEG_NAMES
    net = {str(b): M.long_short(rows, b)[0] for b in M.COSTS_BPS}       # pays M._ROUND_TRIPS["long_short"] round trips
    pr = [None, None]
    if ci and not too_small and n >= 2:
        lvl, s = 1.0 - M.ALPHA, int(seed or M.SEED)
        pr = _wider(M.boot_ci(rows, "long_short", M._rng(s, "ls_boot_sym"), cluster="symbol", level=lvl),
                    M.boot_ci(rows, "long_short", M._rng(s, "ls_boot_sess"), cluster="session", level=lvl))
    gross_pct = _pct(gross, TR_PCT_DP)
    net_pct = {k: _pct(v, TR_PCT_DP) for k, v in net.items()}
    if n >= 1:
        line = ("Long-short, mean a session: %s%% before costs \u00b7 after %s bps a round trip on each side: %s "
                "(%d session%s with %d+ names a side). The verdict is read at %d bps."
                % (_signed(gross_pct, TR_PCT_DP), " / ".join(str(b) for b in M.COSTS_BPS),
                   " / ".join(_signed(net_pct[str(b)], TR_PCT_DP) + "%" for b in M.COSTS_BPS),
                   n, _plural(n), M.MIN_LEG_NAMES, M.VERDICT_COST_BPS))
    else:
        line = ("Long-short: no session scored before the open yet with %d or more names on both sides."
                % M.MIN_LEG_NAMES)
    return {"levels_bps": list(M.COSTS_BPS), "verdict_bps": M.VERDICT_COST_BPS, "paper_break_bps": TR_PAPER_BREAK_BPS,
            "round_trips": M._ROUND_TRIPS["long_short"], "n_sessions": int(n), "gross_pct": gross_pct,
            "net_pct": net_pct, "gross_ci_pct": _pair(pr, TR_PCT_DP), "line": line,
            "paper_line": "The paper's own trade is unprofitable at %d bps round-trip." % TR_PAPER_BREAK_BPS,
            "citation_label": C.NO_CITATION_LABEL + " " + TR_COST_SECTION, "citation_url": C.NO_CITATION_URL}


# ── the payload ───────────────────────────────────────────────────────────────────────────────────────────────
def _note() -> str:
    return ("A win: open\u2192close above 0 for a bullish name, below 0 for a bearish name; exactly 0 is neither. Costs "
            "are not in a win. The gap happens before the open and cannot be bought at the prior close \u2014 a record "
            "only. Base \u2191 / \u2193: the share of ALL labelled names that day, any label, whose open\u2192close was "
            "above / below 0. Vs the same day's names: a side's win rate minus that day's base, and its mean minus the "
            "mean of all that day's names, averaged over the sessions with %d or more names on that side. Scored after "
            "the open: the label was written after the session opened and was not on screen before the move. Pending "
            "and no-bar names are counted and left out of every rate. Sessions from the model's cutoff date on. "
            "Display only." % _m().MIN_LEG_NAMES)


def _zero_counts() -> dict:
    return {"sessions_listed": 0, "sessions_open": 0, "sessions_pending": 0, "sessions_settled": 0,
            "sessions_no_bars": 0, "names_final": 0, "names_final_live": 0, "names_final_late": 0,
            "names_pending": 0, "names_no_bars": 0, "names_before_cutoff": 0, "sessions_before_cutoff": 0,
            "sessions_refused_only": 0}


def _down(now: datetime) -> dict:
    reason = _store_down_reason()
    return {"ok": False, "reason": reason, "generated_at_iso": C.iso_z(now.timestamp()),
            "prompt_version": C.NO_PROMPT_VERSION, "badge": _BADGE_UNMEASURED, "measured": False,
            "verdict_line": None, "state": STATE_EMPTY, "state_line": reason, "late_line": None,
            "pending_line": None, "sessions": [], "cumulative": {"live": None, "late": None}, "cost": None,
            "counts": _zero_counts(), "left_out_line": None, "summary_line": None, "note": _note(),
            "min_leg_names": _m().MIN_LEG_NAMES, "links": None}


def _verdict(verdicts) -> Optional[dict]:
    """The newest verdict doc at C.NO_PROMPT_VERSION by written_at_iso, through C.verdict_view. Any failure → None."""
    try:
        coll = C.coll(C.VERDICTS) if verdicts is None else verdicts
        if coll is None:
            return None
        docs = [d for d in coll.find({"prompt_version": C.NO_PROMPT_VERSION}) if isinstance(d, dict)]
        if not docs:
            return None
        vdoc = max(docs, key=lambda d: str(d.get("written_at_iso") or ""))
        return C.verdict_view(vdoc)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("news_overnight_track: verdict read failed: %s", exc)
        return None


def _state_line(state, live) -> str:
    M = _m()
    if state == STATE_EMPTY:
        return _EMPTY_LINE
    if state == STATE_TOO_SMALL:
        h, f = live["have"], live["floors"]
        return ("%s to read \u2014 %d of %d sessions with %d+ names a side \u00b7 %d bullish / %d bearish of %d "
                "name-sessions a side \u00b7 %d / %d of %d symbols a side. Descriptive only."
                % (C.VERDICT_BADGES["too_small"], h["sessions"], f["sessions"], M.MIN_LEG_NAMES, h["bull_names"],
                   h["bear_names"], f["names"], h["bull_symbols"], h["bear_symbols"], f["symbols"]))
    return ("Descriptive only \u2014 the verdict is read at the pre-set looks (%s sessions), not here."
            % ", ".join(map(str, M.LOOK_SESSIONS)))


def _population(label_docs, reaction_docs, *, now, ci, feed) -> dict:
    """ONE feed's record: rows, the two cumulative blocks, counts and the lines. Never pools two feeds."""
    rows_out, rows_all, left = session_rows(label_docs, reaction_docs, now=now, feed=feed)
    live_rows = [r for r in rows_all if r["live"] is True]
    late_rows = [r for r in rows_all if r["live"] is False]
    live = kind_block(live_rows, KIND_LIVE, ci=ci)
    late = kind_block(late_rows, KIND_LATE, ci=ci)
    state = STATE_EMPTY if live is None else (STATE_TOO_SMALL if live["too_small"] else STATE_DESCRIPTIVE)

    counts = _zero_counts()
    counts["sessions_listed"] = len(rows_out)
    closed_pending_s = closed_pending_n = 0
    for r in rows_out:
        st = r["state"]
        if st == ROW_OPEN:
            counts["sessions_open"] += 1
        elif st == ROW_PENDING:
            counts["sessions_pending"] += 1
        elif st == ROW_NO_BARS:
            counts["sessions_no_bars"] += 1
        else:
            counts["sessions_settled"] += 1
        b = r["base"]
        counts["names_final"] += b["final"]
        counts["names_final_live"] += b["live"]
        counts["names_final_late"] += b["final"] - b["live"]
        counts["names_pending"] += b["pending"]
        counts["names_no_bars"] += b["no_bars"]
        if st != ROW_OPEN and b["pending"] > 0:
            closed_pending_s += 1
            closed_pending_n += b["pending"]
    counts.update(left)

    late_line = None
    if late is not None:
        nn, ns = late["base"]["final"], late["sessions"]
        late_line = ("%d name-session%s in %d session%s were scored after the open \u2014 the label was not on screen "
                     "before the move. Shown apart, never pooled." % (nn, _plural(nn), ns, _plural(ns)))
    pending_line = None
    if closed_pending_s > 0:
        pending_line = ("%d closed session%s not settled yet (%d names). The nightly job settles a session after its "
                        "close." % (closed_pending_s, _plural(closed_pending_s), closed_pending_n))
    left_out_line = None
    if counts["names_before_cutoff"] > 0:
        sb = counts["sessions_before_cutoff"]
        left_out_line = ("Left out: %d name-sessions from %d session%s before the model's cutoff date."
                         % (counts["names_before_cutoff"], sb, _plural(sb)))
    return {"state": state, "state_line": _state_line(state, live), "late_line": late_line,
            "pending_line": pending_line, "sessions": rows_out, "cumulative": {"live": live, "late": late},
            "counts": counts, "left_out_line": left_out_line, "live_rows": live_rows}


def _build(label_docs, reaction_docs, *, now, vview, ci) -> dict:
    pop = _population(label_docs, reaction_docs, now=now, ci=ci, feed=C.NO_FEED_MASSIVE)
    live = pop["cumulative"]["live"]
    cost = cost_block(pop["live_rows"], ci=ci, too_small=(live is None or live["too_small"]))
    payload = {"ok": True, "reason": None, "generated_at_iso": C.iso_z(now.timestamp()),
               "prompt_version": C.NO_PROMPT_VERSION,
               "badge": (vview or {}).get("badge") or _BADGE_UNMEASURED,
               "measured": bool(vview) and vview.get("verdict") != "too_small",
               "verdict_line": (vview or {}).get("line"),
               "state": pop["state"], "state_line": pop["state_line"],
               "late_line": pop["late_line"], "pending_line": pop["pending_line"],
               "sessions": pop["sessions"], "cumulative": pop["cumulative"], "cost": cost,
               "counts": pop["counts"], "left_out_line": pop["left_out_line"], "summary_line": None,
               "note": _note(), "min_leg_names": _m().MIN_LEG_NAMES}
    st = _population(label_docs, reaction_docs, now=now, ci=ci, feed=C.NO_FEED_ST)
    st.pop("live_rows", None)
    payload["links"] = {"label": _LINKS_LABEL, "apart_line": _LINKS_APART, **st, "summary_line": None}
    payload["summary_line"] = summary_line(payload)
    payload["links"]["summary_line"] = summary_line(payload, feed=C.NO_FEED_ST)
    return payload


def served(now=None, *, labels=None, reactions=None, verdicts=None, ci=True) -> dict:
    """The track GET's payload. Reads labels, reactions and the newest verdict with `find` — nothing else. Never
    raises: a store that is down or a read that raises → the not-ok payload."""
    now = _now(now)
    try:
        labels = C.coll(C.LABELS) if labels is None else labels
        reactions = C.coll(C.REACTIONS) if reactions is None else reactions
        if labels is None or reactions is None:
            return _down(now)
        label_docs = [d for d in labels.find({"prompt_version": C.NO_PROMPT_VERSION}, dict(_LABEL_PROJECTION))]
        reaction_docs = [d for d in reactions.find({}, dict(_REACTION_FIELDS))]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_track: read failed: %s", exc)
        return _down(now)
    vview = _verdict(verdicts)
    try:
        payload = _build(label_docs, reaction_docs, now=now, vview=vview, ci=ci)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("news_overnight_track: build failed: %s", exc)
        return _down(now)
    if ci and payload.get("ok") is True and isinstance(payload.get("summary_line"), str):
        _memo_put(payload, now)
    return payload


# ── the chip tooltip's one line ───────────────────────────────────────────────────────────────────────────────
def _rate_txt(pct) -> str:
    v = _fin(pct)
    return "\u2014" if v is None else ("%." + str(TR_RATE_DP) + "f%%") % v


def _mean_txt(pct) -> str:
    v = _fin(pct)
    return "\u2014" if v is None else _signed(v, TR_PCT_DP) + "%"


def summary_line(payload, feed=None) -> Optional[str]:
    """One line from the LIVE block of ONE feed; a win rate never alone (the base and the mean ride with it).
    `feed` None / C.NO_FEED_MASSIVE → the top level (today's line) · C.NO_FEED_ST → payload["links"]. Not ok, an
    unknown feed or no links block → None."""
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        return None
    if feed is None or feed == C.NO_FEED_MASSIVE:
        block, head, empty = payload, "Track record \u00b7 ", _EMPTY_SUMMARY
    elif feed == C.NO_FEED_ST:
        block, head, empty = payload.get("links"), _LINKS_HEAD, _LINKS_EMPTY_SUMMARY
    else:
        return None
    if not isinstance(block, dict):
        return None
    live = (block.get("cumulative") or {}).get("live")
    if not isinstance(live, dict):
        return empty
    bu, be, ba = live["bull"], live["bear"], live["base"]
    n = int(live["sessions"])
    tail = (" \u00b7 " + C.VERDICT_BADGES["too_small"]) if live.get("too_small") else ""
    return (head + "%d session%s scored before the open: bullish won %d/%d (%s) vs base \u2191 %s, mean %s "
            "\u00b7 bearish won %d/%d (%s) vs base \u2193 %s, mean %s%s"
            % (n, _plural(n), bu["wins"], bu["final"], _rate_txt(bu["win_rate_pct"]), _rate_txt(ba["up_rate_pct"]),
               _mean_txt(bu["mean_pct"]), be["wins"], be["final"], _rate_txt(be["win_rate_pct"]),
               _rate_txt(ba["down_rate_pct"]), _mean_txt(be["mean_pct"]), tail))


# ── the board path's reader (memo + one single-flight daemon thread) ──────────────────────────────────────────
def _spawn_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True, name=_LINE_THREAD).start()


def _memo_put(payload, at: datetime) -> None:
    """Both feeds' lines from ONE payload, one clock. Called only when the news feed's line is a str."""
    lines = {f: summary_line(payload, feed=f) for f in C.NO_FEEDS}
    with _MEMO_LOCK:
        for f, key in _MEMO_KEY.items():
            if isinstance(lines.get(f), str):
                _MEMO[key] = lines[f]
        _MEMO["at"] = at.timestamp()


def _refresh(at: datetime) -> None:
    """Both feeds' lines from ONE served(ci=False). A str news-feed line replaces the memo and stamps its clock; None
    or an exception leaves the memo's lines AND clock exactly as they were."""
    try:
        payload = served(at, ci=False)
        if isinstance(summary_line(payload), str):
            _memo_put(payload, at)
    except Exception as exc:                                    # noqa: BLE001
        log.debug("news_overnight_track: line refresh failed: %s", exc)
    finally:
        with _MEMO_LOCK:
            _MEMO["running"] = False


def cached_line(now=None, *, start=True, spawn=None, feed=None) -> Optional[str]:
    """The memo's line of `feed` (None / C.NO_FEED_MASSIVE → the news feed's, today's behaviour; C.NO_FEED_ST → the
    StockTwits-linked line; None while cold). Stale or cold and `start` → ONE background refresh (single-flight) that
    fills both. The request thread never reads the store here and never runs a bootstrap. Never raises."""
    try:
        key = _MEMO_KEY.get(C.NO_FEED_MASSIVE if feed is None else feed)
        if key is None:
            return None
        at = _now(now)
        with _MEMO_LOCK:
            line, stamp, running = _MEMO["line"], _MEMO["at"], _MEMO["running"]
            want = _MEMO[key]
            fresh = line is not None and at.timestamp() - stamp < C.NO_REFRESH_SEC
            go = bool(start) and not fresh and not running
            if go:
                _MEMO["running"] = True
        if go:
            try:
                (spawn or _spawn_thread)(lambda: _refresh(at))
            except Exception as exc:                            # noqa: BLE001
                log.debug("news_overnight_track: spawn failed: %s", exc)
                with _MEMO_LOCK:
                    _MEMO["running"] = False
        return want
    except Exception:                                           # noqa: BLE001
        return None


def _reset() -> None:
    with _MEMO_LOCK:
        _MEMO.update({"line": None, "links_line": None, "at": 0.0, "running": False})


# ── CLI ───────────────────────────────────────────────────────────────────────────────────────────────────────
class _BadArgs(Exception):
    pass


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m chart_maps.news_overnight_track")
    sub = p.add_subparsers(dest="cmd")
    sh = sub.add_parser("show", help="print the track record payload (reads only)")
    sh.add_argument("--no-ci", action="store_true", help="skip the intervals (no bootstrap)")

    def _err(msg):
        raise _BadArgs(msg)

    p.error = _err
    sh.error = _err
    return p


def main(argv=None, stdout=None, **io) -> int:
    """`show` — one JSON line through rotation.api._scrub; exit 0 ok / 2 bad args / 3 store down."""
    from rotation.api import _scrub
    stdout = sys.stdout if stdout is None else stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        a = _parser().parse_args(argv)
        if a.cmd != "show":
            raise _BadArgs("a command is required: show")
    except (_BadArgs, SystemExit) as exc:
        stdout.write(json.dumps({"ok": False, "reason": "bad_args", "error": str(exc)[:160]}) + "\n")
        return EXIT_ARGS
    body = served(io.get("now"), labels=io.get("labels"), reactions=io.get("reactions"),
                  verdicts=io.get("verdicts"), ci=not a.no_ci)
    stdout.write(json.dumps(_scrub(body), default=str, ensure_ascii=False, allow_nan=False) + "\n")
    return EXIT_OK if body.get("ok") else EXIT_STORE


if __name__ == "__main__":                                     # pragma: no cover
    sys.exit(main())
