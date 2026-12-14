"""🇸🇪 Qullamaggie — the Chart Maps tab: READS and formats only (2026-12-13, qulla spec §3.6, WP-3). 🔴 Outside Gajjala.

Ajay 2026-12-13 (relayed by the workflow task text):
  "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"
  "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
   strategies are mentioned"

Display only — no alert, no lane, no gate, no sizing, no order. The cron writer (chart_maps.qulla_scan) builds the
nightly doc (`qulla_scan`) and the EP doc (`qulla_ep`); this module reads them and nothing else — no fetch, no write,
never the daily store, never the shared scan parse.

SELECTION: expected = KL.prev_market_day(KL.levels_session(now)); the scan doc whose _id is expected, else the newest
older one served with `stale: true`; none -> status "empty". EP doc: today's (ET) on a market day, else the newest one
on or before today (its date is printed).

VERDICT: only from MEASURED_FILE (the frozen study's json, scripts/qullamaggie_study.py render). Absent -> NOT
MEASURED (pending his word: the json ships only when he says so); damaged -> NOT AVAILABLE. No measured number is
typed in this file. Every Δ line (matched entries, halves, best trades out) is served in % net only or not at all;
Δ R is his call (DELTA_R_NOT_SERVED).

Every rule line and plan line is built at CALL time from chart_maps.qulla_rules (QR) and carries {text, tag, url}.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.qulla_tab")

TAB_KEY = QR.TAB_KEY
TAB_LABEL = QR.TAB_LABEL
API_PATH = QR.API_PATH
COLL_SCAN = "qulla_scan"            # == qulla_scan.COLL_SCAN (pinned; this module does not import the writer)
COLL_EP = "qulla_ep"                # == qulla_scan.COLL_EP
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
MEASURED_FILE = SCRIPTS / "qullamaggie_measured.json"
WORDS = ("EDGE", "LEAD", "NULL", "INVERTED", "TOO_SMALL")
FAMILIES = ("breakout", "ep")
LIST_KEYS = tuple(k for k, _l, _n in QR.GAIN_LOOKBACKS)
FILTER_KEYS = ("price", "unknown", "dollar_vol", "adr")
P5_FILTER_KEYS = ("price", "unknown", "shares", "dollar_vol", "adr")
EP_FILTER_KEYS = ("no_print", "type", "price", "no_bars")
COUNT_KEYS = ("universe", "read", "short", "stale", "suspect", "type_unknown")

# ---------------------------------------------------------------------------
# served words that carry no number
# ---------------------------------------------------------------------------
HEADLINE_UNMEASURED = "\U0001F534 Outside Gajjala — NOT MEASURED yet. Display only."
HEADLINE_NOT_AVAILABLE = "\U0001F534 Outside Gajjala — the measured study is not available. Display only."
HONESTY_LINE = ("His rules, from his own pages; numbers we had to fill in are marked ours. His fortune is "
                "self-reported. Outside backtests found a small edge before costs — one only after loosening his "
                "stop. He loses on most trades. Not a Gajjala rule. Not advice.")
DISPLAY_ONLY_LINE = "Display only — no alert, no lane, no order."
NOT_MEASURED_LINE = ("NOT MEASURED on this tab — the frozen study's numbers "
                     "(docs/research/qullamaggie_2026_12_13_prereg.md) are pending his word. Nothing on this tab is a "
                     "measured edge.")
# Audit defect 3 (R = net / risk, no floor) is HIS call: the matched-entry difference is served in % net only.
DELTA_R_NOT_SERVED = "Δ R: his call — not served"
NOT_AVAILABLE_LINE = "The measured study is not available."
P5_LABELS = {"gainers": "5-day gainers — his parabolic short list. This app does not short.",
             "losers": "5-day losers — his parabolic reversal list."}
CATALYST_NONE = "Catalyst: nothing on file (our cache only — not the same as no news)."


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _num(x) -> Optional[float]:
    return OT._num(x)


def _px(x) -> str:
    v = _num(x)
    return "—" if v is None else f"{v:,.2f}"


def _g(x, scale: float = 1.0) -> str:
    v = _num(x)
    return "—" if v is None else f"{v / scale:g}"


def _pct(x, dp: int = 2) -> str:
    v = _num(x)
    return "—" if v is None else f"{v:.{dp}f}"


def _src(key: Optional[str]) -> Optional[str]:
    for s in QR.SOURCES:
        if s["key"] == key:
            return s["url"]
    return None


def _tagged(const: str) -> tuple:
    """(tag, url) of a QR constant — read from QR.TAGS at call time."""
    tag, key = QR.TAGS.get(const, ("INFERRED", QR.OURS))
    return tag, _src(key)


def _line(text: str, const: Optional[str] = None, *, tag: Optional[str] = None, source: Optional[str] = None) -> dict:
    if const is not None:
        t, url = _tagged(const)
    else:
        t, url = tag, _src(source)
    return {"text": text, "tag": t, "url": url}


def _pick(const: str) -> str:
    note = QR.HIS_PICKS.get(const)
    return f" ({note})" if note else ""


def _et_iso(ts) -> Optional[str]:
    v = _num(ts)
    return datetime.fromtimestamp(v, tz=KL.ET).isoformat(timespec="seconds") if v else None


def _thr(doc: Optional[dict]) -> dict:
    """The thresholds the doc was built under, falling back to QR's current value per key."""
    cur = QR.thresholds()
    got = (doc or {}).get("thresholds") if isinstance((doc or {}).get("thresholds"), dict) else {}
    return {k: got.get(k, v) for k, v in cur.items()}


# ---------------------------------------------------------------------------
# rule lines (the ⓘ fold) — every number from QR at call time
# ---------------------------------------------------------------------------
def rule_lines() -> list:
    lb = " / ".join(str(n) for _k, _l, n in QR.GAIN_LOOKBACKS)
    f10, f20 = QR.TILE_MA_SPECS[0][2], QR.TILE_MA_SPECS[1][2]
    return [
        _line(f"Gainer scans: the close against the lowest low of the last {lb} sessions, ranked across the "
              f"universe; the top {QR.TOP_PCT:g}% are listed{_pick('TOP_PCT')}.", "GAIN_LOOKBACKS"),
        _line(f"At most {QR.LIST_CAP} names a scan — over that he tightens the floors; this tab shows them all and "
              "says so.", "LIST_CAP"),
        _line(f"Dollar volume at least ${QR.DVOL_MIN / 1e6:g}M a day{_pick('DVOL_MIN')}; averaged over "
              f"{QR.DVOL_N} sessions (ours — he gives no window).", "DVOL_MIN"),
        _line(f"ADR at least {QR.ADR_MIN_PCT:g}%{_pick('ADR_MIN_PCT')}. ADR% = 100 × (the average of high ÷ low "
              f"over {QR.ADR_N} sessions − 1), today included.", "ADR_MIN_PCT"),
        _line(f"Price at least ${QR.PRICE_MIN:g}; the rank is taken before this floor.", "PRICE_MIN"),
        _line(f"Prior move: at least {QR.LEG_MIN_PCT:g}% up, its peak inside the last {QR.LOOKBACK_SESSIONS} "
              f"sessions, made in {QR.LEG_MAX_SESSIONS} sessions or fewer (that length is ours).", "LEG_MIN_PCT"),
        _line(f"Base: {QR.BASE_MIN} to {QR.BASE_MAX} sessions since that peak.", "BASE_MIN"),
        _line(f"Higher lows: at least {QR.HIGHER_LOWS_MIN} rising swing lows in the base ({QR.SWING_WINDOW}-bar "
              "swings — ours).", "HIGHER_LOWS_MIN"),
        _line(f"Tightening: the last 1/{QR.TIGHT_THIRDS} of the base ranges less than the first 1/{QR.TIGHT_THIRDS} "
              "(ours).", "TIGHT_THIRDS"),
        _line(f"Surfing: the close within {QR.SURF_ADR_MULT:g}× ADR of a rising {f10}- or {f20}-day average "
              "(ours).", "SURF_ADR_MULT"),
        _line(f"Must-haves: the prior move and the base. Shown as rules met n/{QR.RULES_TOTAL} — a count, not his "
              "own star rating.", "RULES_TOTAL"),
        _line(f"Volume dry-up: the last {QR.VOL_DRY_SESSIONS} sessions at most {QR.VOL_DRY_RATIO:g}× the "
              f"{QR.VOL_DRY_SESSIONS} before — a vendor's rule, shown, never rated.", "VOL_DRY_RATIO"),
        _line(f"Skip: within about {QR.EARNINGS_SKIP_DAYS} days of earnings.", "EARNINGS_SKIP_DAYS"),
        _line(f"Skip: up more than {QR.EXTENDED_ADR_MULT:g}× its ADR on the day.", "EXTENDED_ADR_MULT"),
        _line(f"Market: {QR.MARKET_SYMBOL} {QR.MARKET_FAST}-day above {QR.MARKET_SLOW}-day, both rising — a banner, "
              "never a filter.", "MARKET_FAST"),
        _line(f"EP: a gap of {QR.EP_GAP_MIN_PCT:g}% or more with its whole average day traded in the first "
              f"{QR.EP_PACE_MIN} minutes (the average over {QR.EP_ADV_N} sessions is ours); stop cap "
              f"{QR.STOP_ADR_MULT_EP:g}× ADR.", "EP_GAP_MIN_PCT"),
        _line(f"5-day lists: price at least ${QR.BASE_PRICE_MIN:g}, {QR.BASE_SHARES_MIN:,} shares, "
              f"${QR.BASE_DVOL_MIN / 1e6:g}M dollar volume, ADR at least {QR.BASE_ADR_MIN:g}%.", "BASE_DVOL_MIN"),
        _line(f"Parabolic: {QR.PARA_STREAK_MIN}+ up days in a row; large caps +{QR.PARA_LARGE_MIN_PCT:g}% or more, "
              f"small caps +{QR.PARA_SMALL_MIN_PCT:g}% or more (the ${QR.PARA_CAP_SPLIT / 1e9:g}B split is ours).",
              "PARA_LARGE_MIN_PCT"),
        _line(f"Long side: a name down {QR.PARA_LONG_DROP_PCT:g}% or more in a few days — his parabolic reversal.",
              "PARA_LONG_DROP_PCT"),
        _line(DISPLAY_ONLY_LINE, tag="ENGINEERING", source=None),
    ]


# ---------------------------------------------------------------------------
# the measured verdict — parsed field by field; a damaged json serves NOT AVAILABLE
# ---------------------------------------------------------------------------
def _load(path: Path) -> Optional[dict]:
    try:
        got = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:                                           # noqa: BLE001
        return {"__damaged__": True}
    return got if isinstance(got, dict) else {"__damaged__": True}


def _n(x) -> float:
    v = _num(x)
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


def _word(fam: dict) -> str:
    w = _s(fam["word"]).upper()
    if w not in WORDS:
        raise KeyError("word")
    return w


def _flags(fam: dict) -> list:
    flags = fam.get("flags") or []
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise KeyError("flags")
    return flags


def _family_lines(name: str, fam: dict) -> list:
    w = _word(fam)
    if w == "TOO_SMALL":
        # A TOO_SMALL family has no CI (fewer weeks than the CI needs) and may have no means: it prints its size and
        # the word only — never a bare point estimate. The counts are still parsed strictly.
        out = [f"{name}: {w} — {_i(fam['n'])} trades of {_i(fam['n_candidates'])} candidates, {_i(fam['weeks'])} "
               f"weeks, {_i(fam['symbols'])} names."]
        flags = _flags(fam)
        if flags:
            out.append("Flags: " + ", ".join(flags) + ".")
        return out
    r, p, dl, dp = _d(fam, "r_net"), _d(fam, "pct_net"), _d(fam, "delta"), _d(fam, "delta_pct")
    rlo, rhi = _ci(r["ci"])
    plo, phi = _ci(p["ci"])
    _ci(dl["ci_week"]), _ci(dl["ci_symbol"]), _n(dl["mean"])      # still parsed strictly; not served (his call)
    dlo, dhi = _ci(dp["ci_week"])
    out = [f"{name}: {w} — {_i(fam['n'])} trades of {_i(fam['n_candidates'])} candidates, {_i(fam['weeks'])} weeks, "
           f"{_i(fam['symbols'])} names. After costs {_n(r['mean']):+.2f}R a trade (CI {rlo:+.2f} to {rhi:+.2f}), "
           f"{_n(p['mean']):+.2f}% (CI {plo:+.2f} to {phi:+.2f}).",
           f"Against matched entries with the same rules: {_n(dp['mean']):+.2f}% (by week {dlo:+.2f} to {dhi:+.2f}); "
           f"{DELTA_R_NOT_SERVED}.",
           f"Won {_n(fam['win_pct']):.1f}%, stopped {_n(fam['stop_pct']):.1f}%, median {_n(fam['median_pct']):+.2f}%, "
           f"median hold {_n(fam['hold_median']):g} sessions, longest losing run {_i(fam['longest_losing_streak'])}."]
    # The halves and best-trades-out lines are Δ R (qulla_study_stats.family_numbers builds them from the per-event Δ
    # R). Δ is served in % net only (audit round 3, defect 1): still parsed strictly, their numbers not served.
    halves = [(_s(h["half"]), _n(h["mean"]), _ci(h["ci"]), _i(h["n"])) for h in fam["halves"]]
    if halves:
        out.append(f"By half of the dates: {DELTA_R_NOT_SERVED}.")
    tops = [(_i(t["k"]), _n(t["mean"]), _ci(t["ci"])) for t in fam["minus_top"]]
    if tops:
        out.append(f"Without its best trades: {DELTA_R_NOT_SERVED}.")
    flags = _flags(fam)
    if flags:
        out.append("Flags: " + ", ".join(flags) + ".")
    return out


def measured_block(m: Optional[dict]) -> dict:
    """{"headline","verdict","lines"} from the study json. Absent -> NOT MEASURED; damaged -> NOT AVAILABLE."""
    if m is None:
        return {"headline": HEADLINE_UNMEASURED, "verdict": None, "lines": [NOT_MEASURED_LINE]}
    try:
        if m.get("__damaged__"):
            raise KeyError("damaged")
        fams = _d(m, "families")
        verdict, lines = {}, []
        win = m["window"]
        if not isinstance(win, list) or len(win) != 2:
            raise KeyError("window")
        lines.append(f"MEASURED {_s(m['run_date'])} on {_s(win[0])} → {_s(win[1])}, frozen "
                     f"{_s(m['frozen_sha12'])}.")
        for key, name in (("breakout", "Breakouts"), ("ep", "EPs")):
            fam = _d(fams, key)
            fl = _family_lines(name, fam)
            verdict[key] = {"word": _word(fam), "lines": fl}
            lines += fl
        limits = m.get("limits") or []
        if not isinstance(limits, list) or not all(isinstance(x, str) for x in limits):
            raise KeyError("limits")
        if limits:
            lines.append("Limits: " + "; ".join(limits) + ".")
        head = (f"\U0001F534 Outside Gajjala — breakouts {verdict['breakout']['word']} · EPs "
                f"{verdict['ep']['word']}.")
        return {"headline": head, "verdict": verdict, "lines": lines}
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return {"headline": HEADLINE_NOT_AVAILABLE, "verdict": None, "lines": [NOT_AVAILABLE_LINE]}


# ---------------------------------------------------------------------------
# blocks
# ---------------------------------------------------------------------------
def market_block(m: Optional[dict]) -> Optional[dict]:
    if not isinstance(m, dict) or _num(m.get("close")) is None:
        return None
    sym, fast, slow = QR.MARKET_SYMBOL, QR.MARKET_FAST, QR.MARKET_SLOW
    above, mom = bool(m.get("above")), bool(m.get("momentum"))
    if mom:
        line = f"{sym} {fast}-day above {slow}-day, both rising — his momentum market."
    else:
        line = (f"{sym} {fast}-day {'above' if above else 'under'} {slow}-day{', not both rising' if above else ''} "
                "— he says breakouts fail more here; cash is fine.")
    tag, _url = _tagged("MARKET_FAST")
    return {"symbol": sym, "as_of": m.get("as_of"), "close": _num(m.get("close")),
            "sma_fast": _num(m.get("sma_fast")), "sma_slow": _num(m.get("sma_slow")), "above": above,
            "rising_fast": bool(m.get("rising_fast")), "rising_slow": bool(m.get("rising_slow")), "momentum": mom,
            "line": line, "tag": tag}


def _filtered(d, keys) -> dict:
    d = d if isinstance(d, dict) else {}
    return {k: int(_num(d.get(k)) or 0) for k in keys}


def lists_block(doc: dict, thr: dict, as_of: str) -> list:
    out = []
    src = doc.get("lists") if isinstance(doc.get("lists"), dict) else {}
    for key, label, n in QR.GAIN_LOOKBACKS:
        blk = src.get(key) if isinstance(src.get(key), dict) else {}
        rows = [r for r in (blk.get("rows") or []) if isinstance(r, dict)]
        count = int(_num(blk.get("count")) or len(rows))
        cap = int(thr.get("LIST_CAP") or QR.LIST_CAP)
        over = count > cap
        top = _num(thr.get("TOP_PCT"))
        out.append({
            "key": key, "label": f"{label} gainers", "lookback": int(_num(blk.get("lookback")) or n),
            "top_pct": top, "ranked": int(_num(blk.get("ranked")) or 0), "count": count, "over_cap": over,
            "cap": cap, "over_cap_line": f"{count} names — more than his {cap}; he tightens the floors." if over
            else None, "filtered": _filtered(blk.get("filtered"), FILTER_KEYS),
            "candidates": int(_num(blk.get("candidates")) or 0),
            "rows": [{k: r.get(k) for k in ("symbol", "name", "close", "gain_pct", "rank_pct", "adr_pct",
                                             "dollar_vol", "in_lists", "rules_met", "must")} for r in rows],
            "empty": (f"No name in the top {_g(top)}% on the {as_of} close cleared the floors (price "
                      f"${_g(thr.get('PRICE_MIN'))}, ${_g(thr.get('DVOL_MIN'), 1e6)}M dollar volume, ADR "
                      f"{_g(thr.get('ADR_MIN_PCT'))}%).")})
    return out


_RULE_CONST = {"leg": "LEG_MIN_PCT", "base": "BASE_MIN", "higher_lows": "HIGHER_LOWS_MIN",
               "tightening": "TIGHT_THIRDS", "surfing": "SURF_ADR_MULT"}


def _rule(sub, const: str) -> dict:
    sub = dict(sub) if isinstance(sub, dict) else {"ok": None}
    tag, url = _tagged(const)
    ok = sub.get("ok")
    sub["ok"] = ok if isinstance(ok, bool) else None
    sub.update({"tag": tag, "url": url})
    return sub


def breakout_plan(row: dict, market: Optional[dict]) -> list:
    """§3.9 — every line {text, tag, url}; numbers from the stored row + QR. A line whose number is unknown is left
    out (never a guessed number)."""
    pivot, ceiling, stop_floor = _num(row.get("pivot")), _num(row.get("ceiling")), _num(row.get("stop_floor"))
    adr = _num(row.get("adr_pct"))
    out = []
    if pivot is not None:
        out.append(_line("Buy the break of the opening-range high — the first 1-minute, 5-minute or 60-minute candle "
                         f"(his 60-minute candle is 9:30–10:00). Base high ${_px(pivot)}.",
                         tag="STATED", source="timeless_setups"))
    out.append(_line("Gap over the base high → the 1-minute high from 9:31; a break in the first 5 minutes → the "
                     "5-minute high from 9:35; 9:35–10:00 → the 9:30–9:59 high from 10:00; later → the base high as "
                     "it trades through.", tag="SECONDARY", source="cwt212"))
    if ceiling is not None and adr is not None:
        m = QR.EXTENDED_ADR_MULT
        what = "one ADR" if m == 1 else f"{m:g}× ADR"
        out.append(_line(f"No entry above ${_px(ceiling)} — up more than {what} ({_pct(m * adr)}%) on the day.",
                         "EXTENDED_ADR_MULT"))
    if pivot is not None and stop_floor is not None and adr is not None:
        out.append(_line(f"Stop = the day's low. If the low is more than {_pct(QR.STOP_ADR_MULT_BREAKOUT * adr)}% "
                         f"under your entry — under ${_px(stop_floor)} on a ${_px(pivot)} entry — skip the trade.",
                         "STOP_ADR_MULT_BREAKOUT"))
    e = row.get("earnings")
    if isinstance(e, dict) and e.get("soon") is True:
        out.append(_line(f"Earnings {e.get('date')} ({e.get('days_to')} days after the next session opens) — he never "
                         f"buys within about {QR.EARNINGS_SKIP_DAYS} days of earnings.", "EARNINGS_SKIP_DAYS"))
    d0, d1 = QR.PARTIAL_DAYS
    f0, f1 = QR.PARTIAL_FRACS
    out.append(_line(f"After {d0}–{d1} days sell {f0} to {f1} into strength; stop to breakeven.", "PARTIAL_FRACS"))
    t0, t1 = QR.TRAIL_SMAS
    m0, m1 = _num(row.get(f"sma{t0}")), _num(row.get(f"sma{t1}"))
    if m0 is not None and m1 is not None:
        out.append(_line(f"The rest: out on the first daily close under the {t0}-day (his advice for beginners) or "
                         f"the {t1}-day — now ${_px(m0)} / ${_px(m1)}.", "TRAIL_SMAS"))
    r0, r1 = QR.RISK_PCT_WORDS
    out.append(_line(f"He risks {r0:g}–{r1:g}% of the account on most trades. This app sizes nothing.",
                     "RISK_PCT_WORDS"))
    if not (isinstance(market, dict) and market.get("momentum") is True):
        out.append(_line(f"{QR.MARKET_SYMBOL} is not in his momentum state — he says breakouts fail more; cash is "
                         "fine.", "MARKET_FAST"))
    return out


def watch_block(doc: dict, market: Optional[dict]) -> dict:
    wl = doc.get("watchlist") if isinstance(doc.get("watchlist"), dict) else {}
    rows = []
    for r in wl.get("rows") or []:
        if not isinstance(r, dict):
            continue
        e = r.get("earnings") if isinstance(r.get("earnings"), dict) else None
        rows.append({
            "symbol": r.get("symbol"), "name": r.get("name"), "as_of": r.get("as_of"), "close": _num(r.get("close")),
            "rules_met": int(_num(r.get("rules_met")) or 0),
            "rules": {k: _rule(r.get(k), c) for k, c in _RULE_CONST.items()},
            "vol_dry": {"ratio": _num((r.get("vol_dry") or {}).get("ratio")),
                        "met": (r.get("vol_dry") or {}).get("met"), "tag": "VENDOR"},
            "pivot": _num(r.get("pivot")), "base_low": _num(r.get("base_low")), "depth_pct": _num(r.get("depth_pct")),
            "adr_pct": _num(r.get("adr_pct")), "sma10": _num(r.get("sma10")), "sma20": _num(r.get("sma20")),
            "sma50": _num(r.get("sma50")), "ceiling": _num(r.get("ceiling")), "stop_floor": _num(r.get("stop_floor")),
            "earnings": ({"date": e.get("date"), "days_to": e.get("days_to"), "soon": bool(e.get("soon"))}
                         if e else None),
            "flags": [f for f in (r.get("flags") or []) if isinstance(f, str)],
            "plan": breakout_plan(r, market), "in_lists": list(r.get("in_lists") or [])})
    tiles = [t for t in (doc.get("tiles") or []) if isinstance(t, dict)]
    return {"count": len(rows), "rules_total": QR.RULES_TOTAL, "rows": rows, "tiles": tiles,
            "tile_cap": QR.TILE_CAP,
            "empty": (f"No listed name has both must-haves (a {QR.LEG_MIN_PCT:g}%+ prior move and a "
                      f"{QR.BASE_MIN}–{QR.BASE_MAX}-session base) on the {doc.get('as_of')} close.")}


def p5_block(doc: dict, thr: dict, as_of: str) -> dict:
    p5 = doc.get("p5") if isinstance(doc.get("p5"), dict) else {}
    out = {}
    for side in ("gainers", "losers"):
        blk = p5.get(side) if isinstance(p5.get(side), dict) else {}
        rows = [{k: r.get(k) for k in ("symbol", "name", "close", "g5_pct", "streak", "streak_move_pct", "cap",
                                        "size_met", "drop_met", "tags")}
                for r in (blk.get("rows") or []) if isinstance(r, dict)]
        out[side] = {"label": P5_LABELS[side], "count": len(rows), "filtered": _filtered(blk.get("filtered"),
                                                                                       P5_FILTER_KEYS),
                     "cap_unknown": int(_num(blk.get("cap_unknown")) or 0), "rows": rows,
                     "empty": (f"No name cleared the 5-day floors on the {as_of} close (price "
                               f"${_g(thr.get('BASE_PRICE_MIN'))}, {_g(thr.get('BASE_SHARES_MIN'))} shares, "
                               f"${_g(thr.get('BASE_DVOL_MIN'), 1e6)}M dollar volume, ADR "
                               f"{_g(thr.get('BASE_ADR_MIN'))}%).")}
    return out


def ep_plan(row: dict) -> list:
    out = [_line("Buy the break of the first 1-minute candle's high.", tag="STATED", source="ep_post")]
    adr, last, floor = _num(row.get("adr_pct")), _num(row.get("last")), _num(row.get("stop_floor"))
    if adr is not None and last is not None and floor is not None:
        out.append(_line(f"Stop = the day's low; skip if it is more than {_pct(QR.STOP_ADR_MULT_EP * adr)}% under "
                         f"your entry (under ${_px(floor)} at ${_px(last)}).", "STOP_ADR_MULT_EP"))
    adv = _num(row.get("adv_shares"))
    if adv is not None:
        txt = (f"He wants its whole average day ({adv:,.0f} shares) traded in the first {QR.EP_PACE_MIN} minutes.")
        pace = _num(row.get("pace_x"))
        if pace is not None:
            txt += f" First {row.get('pace_minutes') or QR.EP_PACE_MIN} minutes: {pace:.2f}× of it."
        out.append(_line(txt, "EP_PACE_MIN"))
    gaps = [g for g in (row.get("prior_gaps") or []) if isinstance(g, str)]
    if gaps:
        out.append(_line(f"Prior gap {gaps[-1]} — he says a stock with a recent EP fails more.", tag="STATED",
                         source="ep_post"))
    cat = row.get("catalyst")
    # Our cache's text, not his words -> ENGINEERING, no source.
    if isinstance(cat, dict) and isinstance(cat.get("text"), str) and cat["text"].strip():
        out.append(_line(f"Catalyst on file: {cat['text'].strip()}", tag="ENGINEERING", source=None))
    else:
        out.append(_line(CATALYST_NONE, tag="ENGINEERING", source=None))
    return out


def ep_block(ep_doc: Optional[dict]) -> Optional[dict]:
    if not isinstance(ep_doc, dict):
        return None
    pre = ep_doc.get("pre") if isinstance(ep_doc.get("pre"), dict) else None
    if pre is None:
        return None
    pace = ep_doc.get("pace") if isinstance(ep_doc.get("pace"), dict) else None
    prows = (pace or {}).get("rows") if isinstance((pace or {}).get("rows"), dict) else {}
    minutes = (pace or {}).get("minutes")
    rows = []
    for r in pre.get("rows") or []:
        if not isinstance(r, dict):
            continue
        pr = prows.get(r.get("symbol")) if isinstance(prows.get(r.get("symbol")), dict) else {}
        adr, last = _num(r.get("adr_pct")), _num(r.get("last"))
        cap = _num(QR.STOP_ADR_MULT_EP * adr) if adr is not None else None
        floor = QS.plan_numbers({"pivot": last, "adr_pct": adr}, adr_mult=QR.STOP_ADR_MULT_EP)["stop_floor"]
        sales = r.get("sales") if isinstance(r.get("sales"), dict) else None
        cat = r.get("catalyst") if isinstance(r.get("catalyst"), dict) else None
        row = {"symbol": r.get("symbol"), "name": r.get("name"), "gap_pct": _num(r.get("gap_pct")), "last": last,
               "prev_close": _num(r.get("prev_close")), "last_trade_et": r.get("last_trade_et"),
               "pm_shares": _num(r.get("pm_shares")), "adv_shares": _num(r.get("adv_shares")),
               "pm_vol_x": _num(r.get("pm_vol_x")), "pace_x": _num(pr.get("pace_x")),
               "pace_minutes": minutes if pace else None, "full_by": pr.get("full_by") if pr else None,
               "adr_pct": adr, "stop_cap_pct": cap, "stop_floor": floor, "dollar_vol": _num(r.get("dollar_vol")),
               "g3_pct": _num(r.get("g3_pct")), "g6_pct": _num(r.get("g6_pct")),
               "prior_gaps": [g for g in (r.get("prior_gaps") or []) if isinstance(g, str)],
               "sales_yoy_pct": _num((sales or {}).get("pct")),
               "sales_read": ("not on file" if sales is None else
                              ("comparable" if sales.get("comparable") else str(sales.get("reason") or "unknown"))),
               "catalyst": ({k: cat.get(k) for k in ("kind", "date", "text", "url")} if cat else None),
               "catalyst_count": int(_num(r.get("catalyst_count")) or 0),
               "earnings_today": True if r.get("earnings_today") is True else None}
        row["plan"] = ep_plan(row)
        rows.append(row)
    passed = "pace" if pace else "pre"
    built = (pace or pre).get("built_ts")
    return {"date": ep_doc.get("_id"), "pass": passed, "built_at": _et_iso(built),
            "all_gappers": int(_num(pre.get("all_gappers")) or 0), "count": len(rows),
            "filtered": _filtered(pre.get("filtered"), EP_FILTER_KEYS), "rows": rows,
            "empty": (f"No gapper of {QR.EP_GAP_MIN_PCT:g}%+ with a premarket print cleared the list on "
                      f"{ep_doc.get('_id')}.")}


def data_lines(doc: dict, lists: list, *, stale: bool, expected: str, market_reason: Optional[str]) -> list:
    c = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    st = doc.get("store") if isinstance(doc.get("store"), dict) else {}
    ranked = max((b["ranked"] for b in lists), default=0)
    out = [f"Ranked across {ranked:,} US common stocks and ADRs (every age, our daily store) — his TC2000 ranks his "
           "own list."]
    if stale:
        out.append(f"Stale: the newest scan is the {doc.get('as_of')} close; the {expected} close has not been "
                   "scanned.")
    out.append(f"{int(_num(c.get('read')) or 0):,} of {int(_num(c.get('universe')) or 0):,} names read on closes "
               f"through {doc.get('as_of')}.")
    parts = []
    if c.get("short"):
        parts.append(f"{int(c['short']):,} with under {QR.SHORT_MIN_BARS} sessions")
    if c.get("stale"):
        parts.append(f"{int(c['stale']):,} with no bar on {doc.get('as_of')}")
    if c.get("suspect"):
        parts.append(f"{int(c['suspect']):,} with a one-session close move the price layer calls impossible "
                     "(a missed split looks like this) — check the chart")
    if parts:
        out.append("Not read, so never listed: " + "; ".join(parts) + ".")
    if _num(c.get("type_unknown")):
        out.append(f"{int(c['type_unknown']):,} names the type map does not know were left out of the store.")
    missing = st.get("missing") if isinstance(st.get("missing"), list) else []
    out.append(f"Store: {int(_num(st.get('sessions')) or 0)} sessions, {st.get('from')} → {st.get('to')}"
               + (f"; {len(missing)} missing" if missing else "")
               + ("" if st.get("types_complete") is not False else "; the type map was incomplete")
               + ("" if st.get("splits_complete") is not False else "; the split read was incomplete") + ".")
    if market_reason:
        out.append(f"Market banner unavailable: {market_reason}.")
    sm = doc.get("scan_meta") if isinstance(doc.get("scan_meta"), dict) else {}
    if sm.get("as_of"):
        out.append(f"Company names from the house scan of {sm['as_of']}.")
    return out


def _store_block(doc: dict) -> dict:
    st = doc.get("store") if isinstance(doc.get("store"), dict) else {}
    return {"sessions": st.get("sessions"), "from": st.get("from"), "to": st.get("to"),
            "missing": list(st.get("missing") or []), "types_complete": st.get("types_complete"),
            "splits_complete": st.get("splits_complete")}


def _unread(doc: dict) -> list:
    return [{"symbol": h.get("symbol"), "state": h.get("state"), "reason": h.get("reason")}
            for h in (doc.get("held") or []) if isinstance(h, dict)]


# ---------------------------------------------------------------------------
# reads
# ---------------------------------------------------------------------------
def _db():
    from sepa import history
    return history._get_db()


def _newest(coll, flt: dict) -> Optional[dict]:
    for d in coll.find(flt).sort("_id", -1).limit(1):
        return d
    return None


def _pick_docs(db, now: datetime) -> tuple:
    et = KL._et(now)
    session = KL.levels_session(et)
    expected = KL.prev_market_day(session).isoformat()
    scan = db[COLL_SCAN].find_one({"_id": expected})
    stale = False
    if scan is None:
        scan = _newest(db[COLL_SCAN], {"_id": {"$lt": expected}})
        stale = scan is not None
    today = et.date()
    if KL._is_market_day(today):
        ep = db[COLL_EP].find_one({"_id": today.isoformat()})
    else:
        ep = _newest(db[COLL_EP], {"_id": {"$lte": today.isoformat()}})
    return scan, stale, ep, expected


def _base(status: str, expected: Optional[str], measured: dict) -> dict:
    return {"status": status, "tab": TAB_KEY, "label": TAB_LABEL, "display_only": True,
            "headline": measured["headline"], "verdict": measured["verdict"], "as_of": None,
            "expected_as_of": expected, "stale": False, "built_at": None, "ep_date": None, "ep_pass": None,
            "ep_empty": None,
            "market": None, "lists": [], "watchlist": {"count": 0, "rules_total": QR.RULES_TOTAL, "rows": [],
                                                       "tiles": [], "tile_cap": QR.TILE_CAP, "empty": None},
            "p5": None, "ep": None, "counts": {k: 0 for k in COUNT_KEYS},
            "store": {"sessions": None, "from": None, "to": None, "missing": [], "types_complete": None,
                      "splits_complete": None},
            "thresholds": QR.thresholds(), "built_under": None,
            "lines": {"honesty": HONESTY_LINE, "display_only": DISPLAY_ONLY_LINE, "rules": rule_lines(),
                      "sources": [dict(s) for s in QR.SOURCES], "data": [], "measured": measured["lines"]},
            "unread": []}


def ep_absent_line(ep_day: Optional[str]) -> str:
    """Why the EP section is empty when no premarket pass is on file (no `pre` sub-doc for the day)."""
    if ep_day:
        return f"No premarket EP pass yet for {ep_day}."
    return "No premarket EP pass on file."


def view(scan: Optional[dict], stale: bool, ep_doc: Optional[dict], expected: str, *,
         ep_day: Optional[str] = None) -> dict:
    measured = measured_block(_load(MEASURED_FILE))
    out = _base("ready" if scan else "empty", expected, measured)
    ep = ep_block(ep_doc)
    out["ep"] = ep
    out["ep_date"] = ep["date"] if ep else None
    out["ep_pass"] = ep["pass"] if ep else None
    out["ep_empty"] = None if ep else ep_absent_line(ep_day)
    if not scan:
        out["reason"] = f"No nightly scan on file yet — the first one runs after the {expected} close."
        out["lines"]["data"] = [out["reason"]]
        return out
    as_of = str(scan.get("as_of") or scan.get("_id"))
    thr = _thr(scan)
    market = market_block(scan.get("market"))
    lists = lists_block(scan, thr, as_of)
    c = scan.get("counts") if isinstance(scan.get("counts"), dict) else {}
    out.update({"as_of": as_of, "stale": bool(stale), "built_at": _et_iso(scan.get("built_ts")), "market": market,
                "lists": lists, "watchlist": watch_block(scan, market), "p5": p5_block(scan, thr, as_of),
                "counts": {k: (int(_num(c.get(k))) if _num(c.get(k)) is not None else (None if k == "type_unknown"
                                                                                       else 0)) for k in COUNT_KEYS},
                "store": _store_block(scan), "built_under": scan.get("thresholds"), "unread": _unread(scan)})
    out["lines"]["data"] = data_lines(scan, lists, stale=stale, expected=expected,
                                      market_reason=scan.get("market_reason") if market is None else None)
    return out


def served(*, now: Optional[datetime] = None, db=None) -> dict:
    """The route's whole answer. Never raises."""
    try:
        now = now or datetime.now(KL.ET)
        db = db if db is not None else _db()
        if db is None:
            raise RuntimeError("mongo unavailable")
        scan, stale, ep_doc, expected = _pick_docs(db, now)
        today = KL._et(now).date()
        return view(scan, stale, ep_doc, expected, ep_day=today.isoformat() if KL._is_market_day(today) else None)
    except Exception as exc:                                    # noqa: BLE001
        try:
            measured = measured_block(_load(MEASURED_FILE))
        except Exception:                                       # noqa: BLE001
            measured = {"headline": HEADLINE_UNMEASURED, "verdict": None, "lines": [NOT_MEASURED_LINE]}
        out = _base("error", None, measured)
        out["reason"] = FAL._safe_reason(exc)
        return out
