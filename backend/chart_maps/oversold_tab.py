"""🪫 Oversold — a Chart Maps table of names that read oversold on a PUBLISHED RSI rule (2026-12-09).

Ajay 2026-12-09: "can you create me an over sold tab based on RSI or some research bunch of people have been using
that word even Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good
small caps you researched to be considered in for over sold tab" · "Just display only and also add SOXL in to that
list" · "Whole scan universe".

THE TWO RULES (published values only, on CLOSED daily bars):
  * `wilder`  — Wilder RSI-14 < 30 (J. Welles Wilder Jr., New Concepts in Technical Trading Systems, 1978;
    StockCharts ChartSchool "Relative Strength Index (RSI)").
  * `connors` — Wilder-smoothed RSI-2 < 10 AND close > its 200-day simple average (Connors & Alvarez, Short Term
    Trading Strategies That Work; StockCharts ChartSchool "RSI(2)").
The RSI is `sepa.rsi.rsi_wilder` — the ONE Wilder engine (main.rsi_wilder delegates to it). NOT `mood._rsi`.

READ ORDER, one clean frame per name: no bars -> stale (last bar before KL.prev_market_day) -> a one-session close
move the price layer calls impossible (FAL._suspect, the 📉 rule) -> RSI / tags. A name that fails a step is HELD
OUT: no tag, no RSI printed, counted and named. SOXL is pinned (always a row).

UNIVERSE: the latest scan's rows ∪ its skipped names (thin small caps included) ∪ 📅 Long Term ∪ 🚀 Explosive Growth ∪
SOXL. Long Term marks reach only the owner + the Long Term tab's shared viewers; the public view is built from STRIPPED
cohorts so it equals a build that never saw the seed (order, counts, kept ETFs).

THE MEMO: ONE background build per (session, scan generation), stale-while-revalidate inside a session; the "same
board" match is on the SESSION (k[0]) — this key is a 2-tuple. Reads cached bars only (prices.bulk_cached_frames —
a find, never a fetch). WRITES NOTHING. Display only — nothing here gates, pushes, sizes or enters a lane.
UNMEASURED as rules (see measured_block).

🩳 SHORT INTEREST (2026-12-09, his "yes" to an SI column plus an "oversold + high SI" view): each LISTED row carries the
house 🩳 cell (chart_maps.oversold_si — the served chip text verbatim, classified on % of FLOAT) and every view an
`si_view` (the names tagged oversold at or above SIC.SI_HIGH_PCT, lowest RSI-14 first) plus five fold lines. ONE
chunked short-interest read per build (the house reader, Mongo finds only — never a fetch, never a write); a read
that cannot be proved reads "unread" and the entry then expires at FAIL_RETRY_SEC. The default rows, order, counts
and columns are untouched. Display only; UNMEASURED as a pairing.
"""
from __future__ import annotations

import inspect
import logging
import math
import numbers
import re
import threading
import time
from datetime import date, datetime, timezone
from typing import Optional

from chart_maps import fallen_tab as FAL
from chart_maps import oversold_si as OSI
from sepa import adr as ADR
from sepa import rsi as RSI
from supply_demand import key_levels as KL
from supply_demand import mood as MD

log = logging.getLogger("chart_maps.oversold_tab")

MARK = "\U0001FAAB"                 # 🪫 (no VS16; == FE literal) — HIS CALL #1
TAB_KEY = "oversold"
TAB_LABEL = f"{MARK} Oversold"
API_PATH = "/chart-maps/oversold"
WILDER_PERIOD = MD.RSI_PERIOD       # 14 — Wilder's default (ChartSchool RSI)
WILDER_OVERSOLD = 30.0              # "oversold below 30" (Wilder, via ChartSchool RSI)
CONNORS_PERIOD = 2                  # RSI(2) (Connors, via ChartSchool RSI(2))
CONNORS_OVERSOLD = 10.0             # "2-period RSI moves below 10" (ChartSchool RSI(2))
CONNORS_TREND_SMA = 200             # "above its 200-day SMA" (ChartSchool RSI(2))
CONNORS_EXIT_SMA = 5                # WORDS ONLY — "a move above the 5-day SMA"; no column, no verdict
PINNED = ("SOXL",)                  # Ajay 2026-12-09: "also add SOXL in to that list"
COHORTS = ("long_term", "explosive", "added", "scan")   # also the order rank
LIST_COHORTS = ("long_term", "explosive", "added")      # "his lists": always named when not read, never capped
RULE_KEYS = ("wilder", "connors")
STATES = ("ok", "no_bars", "stale", "suspect")          # read order: no_bars -> stale -> suspect -> ok
GLITCH_RATIO = FAL.GLITCH_RATIO     # imported, never typed (words only; the test is FAL._suspect)
YEAR_BARS = FAL.YEAR_BARS           # imported, never typed (words only)
UNREAD_LINES_MAX = FAL.SUSPECT_LINES_MAX   # per state, scan-only names; display cap — counts stay whole
FRAMES_CHUNK = 500                  # transport — bounds the frames read's peak memory; not a rule
MEMO_TTL_SEC = FAL.MEMO_TTL_SEC     # cache freshness, NOT a rule
FAIL_RETRY_SEC = FAL.FAIL_RETRY_SEC
WARM_RETRY_SEC = 5                  # served to the FE while warming — freshness, not a rule
NO_BARS_TEXT = "no bars"
SCAN_NOTE_MAX = 80                  # display length of the scan's own skip reason
SOURCE_WILDER = ('J. Welles Wilder Jr., New Concepts in Technical Trading Systems (Trend Research, 1978); '
                 'StockCharts ChartSchool, "Relative Strength Index (RSI)"')
SOURCE_CONNORS = ('Larry Connors & Cesar Alvarez, Short Term Trading Strategies That Work (TradingMarkets); '
                  'StockCharts ChartSchool, "RSI(2)"')
URL_WILDER = ("https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/"
              "technical-indicators/relative-strength-index-rsi")
URL_CONNORS = ("https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/"
               "trading-strategies/rsi-2")
COHORT_LABELS = {"long_term": "\U0001F4C5 Long Term",          # == TAB_META.long_term.label
                 "explosive": "\U0001F680 Explosive Growth",   # == TAB_META.growth.label
                 "added": ", ".join(PINNED),
                 "scan": "the scan"}
CONDITION_WORDS = {"ci_excludes_0": "the confidence interval",
                   "outside_date_placebo": "the date-block placebo",
                   "one_per_date_symbol": "the one-per-date-and-name check",
                   "reweighted_sign": "the reweighted sign",
                   "room_risk_kept": "the room-to-risk check",
                   "stop_not_raised": "the stop-out check"}     # keys == EX.MEASURED rsi14_pre top.conditions
EXPLOSIVE_FEATURE = "rsi14_pre"
# The ONLY typed measurement (no machine artefact of T01 exists in the repo) — pinned field for field to
# docs/studies/strategy_lab_2026_10_29.md (scoreboard row, gate-B line, setup table) and to the script's C5 constants.
PRIOR_C5 = {"run_date": "2026-10-29", "trial": "T01", "verdict": "NOT POSITIVE", "mean_net_pct": 0.277,
            "ci_pct": (-1.190, 1.767),
            "placebo_diff_pp": -0.007, "placebo_ci_pp": (-1.171, 1.231), "placebo_sets": 1000,
            "placebo_beat_share_pct": 44.9, "placebo_needed_pct": 95, "stop": None,
            "n_trades": 7446, "entry_weeks": 31, "window": ("2026-03-20", "2026-10-21"),
            "universe_top_n": 500, "r_lookback": 5, "bins": 10, "hold": 5,
            "doc": "docs/studies/strategy_lab_2026_10_29.md", "script": "backend/scripts/strategy_lab_2026_10_29.py"}

_memo: dict = {}                # (session_iso, scan_key) -> entry; ONE entry held after any store
_warming: set = set()
_failures: dict = {}            # key -> (ts, reason)
_lock = threading.Lock()

_BINS_WORD = {2: "half", 3: "third", 4: "quarter", 5: "fifth", 10: "tenth"}


# ---------------------------------------------------------------------------
# served words (constants)
# ---------------------------------------------------------------------------
HEADLINE = "\U0001F534 Outside Gajjala's playbook — display only. Nothing here has measured an edge."
PLAYBOOK_LINE = ("Gajjala's playbook has no RSI or oversold rule. Gajjala and Minervini trade strength; Minervini's "
                 "stage rules (Trade Like a Stock Market Wizard, ch. 5) mark a Stage 4 decline as one to avoid — "
                 "the Stage column is the scan's read.")
DEFINITION_LINES = (
    f"RSI-{WILDER_PERIOD} < {WILDER_OVERSOLD:g} — Wilder's oversold line (J. Welles Wilder, New Concepts in "
    f"Technical Trading Systems, 1978): RSI over {WILDER_PERIOD} daily closes with his smoothing, oversold below "
    f"{WILDER_OVERSOLD:g}.",
    f"RSI-{CONNORS_PERIOD} < {CONNORS_OVERSOLD:g} above the {CONNORS_TREND_SMA}-day average — Connors & "
    f"Alvarez's short-term pullback (Short Term Trading Strategies That Work): a {CONNORS_PERIOD}-day RSI under "
    f"{CONNORS_OVERSOLD:g} on a stock still above its {CONNORS_TREND_SMA}-day average. Their rule exits on a close "
    f"above the {CONNORS_EXIT_SMA}-day average and uses no stop; the same write-up warns that can mean outsized "
    "losses.",
    "Closed daily bars only — today's unfinished bar is never read. Every row shows the date of its last bar.",
)
UNMEASURED_LINE = (f"UNMEASURED: neither rule on this tab was measured as a rule here. RSI-{WILDER_PERIOD} < "
                   f"{WILDER_OVERSOLD:g} across the universe was never run, and the RSI-{CONNORS_PERIOD} rule is "
                   "queued (Q08) — the 2-year price cache is too short for it.")
PINNED_LINE = (f"{', '.join(PINNED)} is listed whether or not it reads oversold — you asked for it (2026-12-09). "
               "It is a leveraged ETF: its swings are a multiple of its index's, so its RSI is not comparable to a "
               "stock's.")
NOT_AVAILABLE_LINE = "The measured RSI study is not available."


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _num(x) -> Optional[float]:
    """A finite float, else None. bool is not a number here."""
    if x is None or isinstance(x, bool) or not isinstance(x, numbers.Real):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _int(x) -> Optional[int]:
    v = _num(x)
    return int(v) if v is not None else None


def _str(x) -> Optional[str]:
    return x.strip() if isinstance(x, str) and x.strip() else None


def _stage(x) -> Optional[int]:
    """The scan row's `stage` is a dict ({stage, label, ...}); the table serves the number only."""
    if isinstance(x, dict):
        return _int(x.get("stage"))
    return _int(x)


def _et_dt(ts) -> Optional[datetime]:
    v = _num(ts)
    if v is None or v <= 0:
        return None
    try:
        return datetime.fromtimestamp(v, tz=KL.ET)
    except (OverflowError, OSError, ValueError):
        return None


def _iso(x) -> Optional[str]:
    if x is None:
        return None
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, date):
        return x.isoformat()
    return str(x)


def _utc_iso(x) -> Optional[str]:
    """A Mongo-read stamp: pymongo hands back a NAIVE datetime that is UTC (growth.tracker stores
    `datetime.now(timezone.utc)`); serve it with its offset so it cannot be read as ET. Anything else -> `_iso`."""
    if isinstance(x, datetime) and x.tzinfo is None:
        return x.replace(tzinfo=timezone.utc).isoformat()
    return _iso(x)


def session_for(now: datetime) -> date:
    return KL.levels_session(now)


def liquidity_floor() -> tuple:
    """(floor in $M, sessions) — the defaults of the scan's own liquidity_check, never typed."""
    ps = inspect.signature(ADR.liquidity_check).parameters
    return float(ps["min_dollar_vol"].default) / 1e6, int(ps["period"].default)


def clean_frame(closed):
    """Rows of `closed` whose close is finite and > 0 (same index / columns). None / no rows -> None."""
    if closed is None or len(closed) == 0:
        return None
    try:
        import numpy as np
        import pandas as pd
        c = pd.to_numeric(closed["close"], errors="coerce").astype(float)
        mask = np.isfinite(c.to_numpy()) & (c.to_numpy() > 0)
        good = closed[mask]
    except Exception:                                           # noqa: BLE001
        return None
    return good if len(good) else None


def jump_text(pair: dict) -> str:
    """'77.65 → 12.57 on 2026-10-01 (0.16× in one session)' — from FAL._suspect's dict."""
    p = pair or {}
    return (f"{float(p.get('prev_close') or 0):.2f} → {float(p.get('close') or 0):.2f} on {p.get('date')} "
            f"({float(p.get('ratio') or 0):.2f}× in one session)")


_DERIVED = ("rsi14", "rsi2", "sma200", "above_200", "pct_vs_200", "chg_pct", "liquid", "avg_dollar_vol")


def read_one(sym: str, df, session: date) -> dict:
    """ONE clean frame; every later step reads `good` and nothing else. Order: no_bars -> stale -> suspect -> ok."""
    from sepa import entry_exit as EE
    out = {"symbol": str(sym or "").strip().upper(), "state": "no_bars", "note": NO_BARS_TEXT,
           "close": None, "as_of": None, "n_bars": None, **{k: None for k in _DERIVED},
           "tags": [], "suspect": None}
    try:
        closed = KL.closed_frame(df, session) if df is not None else None
    except Exception:                                           # noqa: BLE001
        closed = None
    good = clean_frame(closed)
    if good is None:
        return out
    as_of = KL._norm_index(good)[-1].date()
    closes = [float(v) for v in good["close"].tolist()]
    close = closes[-1]
    out.update({"as_of": as_of.isoformat(), "n_bars": int(len(good)), "close": round(close, 4)})
    if as_of < KL.prev_market_day(session):
        out.update({"state": "stale", "note": f"last bar {as_of.isoformat()}"})
        return out
    pair = FAL._suspect(good)
    if pair is not None:
        out.update({"state": "suspect", "note": jump_text(pair), "suspect": pair})
        return out
    rsi14 = _num(RSI.rsi_wilder(closes, WILDER_PERIOD))
    rsi2 = _num(RSI.rsi_wilder(closes, CONNORS_PERIOD))
    sma = _num(EE._sma(good, CONNORS_TREND_SMA))
    above = (close > sma) if sma is not None else None
    pct_vs = round((close / sma - 1) * 100, 2) if sma else None
    chg = round((close / closes[-2] - 1) * 100, 2) if len(closes) >= 2 and closes[-2] > 0 else None
    # 2026-12-09 refix: a frame with an all-NaN or missing volume column made
    # liquidity_check raise (ValueError / KeyError), which took the whole tab to
    # error. Such a name reads liquid=None / avg_dollar_vol=None, never a guess.
    try:
        liq = ADR.liquidity_check(good) or {}
    except Exception:                                           # noqa: BLE001
        liq = {}
    adv = _num(liq.get("avg_dollar_vol"))
    if liq.get("reason") == "insufficient history" or adv is None:
        liquid, adv = None, None
    else:
        liquid = bool(liq.get("liquid"))
    tags = []
    if rsi14 is not None and rsi14 < WILDER_OVERSOLD:
        tags.append("wilder")
    if rsi2 is not None and rsi2 < CONNORS_OVERSOLD and above is True:
        tags.append("connors")
    out.update({"state": "ok", "note": None, "rsi14": rsi14, "rsi2": rsi2,
                "sma200": round(sma, 4) if sma is not None else None, "above_200": above,
                "pct_vs_200": pct_vs, "chg_pct": chg, "liquid": liquid, "avg_dollar_vol": adv, "tags": tags})
    return out


# ---------------------------------------------------------------------------
# sources (each injectable; the defaults only READ)
# ---------------------------------------------------------------------------
def _scan_source():
    from sepa import scanner
    return scanner.load_latest_shared()


def _frames_source(symbols) -> dict:
    from sepa import prices
    return prices.bulk_cached_frames(symbols)


def _seed_source():
    from long_term_list import seed as SEED
    return SEED.load()


def _growth_source():
    from growth import tracker
    return tracker.board()


def _etf_source() -> set:
    return FAL._static_etfs()


def _si_source(symbols, today) -> Optional[dict]:
    return OSI.read(symbols, today=today)


def scan_universe(payload) -> tuple:
    """(rows_by_sym, skipped {SYM: reason}, meta {generated_at}). Reads the shared scan dict; never mutates it."""
    rows: dict = {}
    skipped: dict = {}
    if not isinstance(payload, dict):
        return rows, skipped, {"generated_at": None}
    for r in payload.get("all_results") or []:
        if isinstance(r, dict):
            s = _str(r.get("symbol"))
            if s and s.upper() not in rows:
                rows[s.upper()] = r
    for f in payload.get("permanent_failures") or []:
        if isinstance(f, dict):
            s = _str(f.get("symbol"))
            if s and s.upper() not in rows and s.upper() not in skipped:
                skipped[s.upper()] = str(f.get("error") or f.get("reason") or "")[:SCAN_NOTE_MAX]
    return rows, skipped, {"generated_at": payload.get("generated_at")}


def long_term_cohort(seed_fn=None) -> dict:
    """{"state": "ready"|"unreadable", "reason", "names": {SYM: [list labels]}, "as_of"}."""
    from long_term_list import seed as SEED
    try:
        seed = (seed_fn or _seed_source)()
        labels = {}
        for cat in SEED.categories(seed):
            if isinstance(cat, dict) and cat.get("key"):
                labels[cat["key"]] = str(cat.get("label") or cat["key"])
        names = {sym: [labels.get(k, k) for k in keys] for sym, keys in SEED.chips(seed).items() if sym}
        return {"state": "ready", "reason": None, "names": names, "as_of": _iso(seed.get("saved_on"))}
    except Exception as exc:                                    # noqa: BLE001 — SeedChanged included
        return {"state": "unreadable", "reason": FAL._safe_reason(exc), "names": {}, "as_of": None}


def explosive_cohort(growth_fn=None) -> dict:
    """{"state": "ready"|"empty"|"unreadable", "reason", "names": set, "as_of"} — the stored 🚀 board, one find."""
    try:
        doc = (growth_fn or _growth_source)() or {}
        names = set()
        for r in doc.get("rows") or []:
            s = _str(r.get("symbol")) if isinstance(r, dict) else None
            if s:
                names.add(s.upper())
        return {"state": "ready" if names else "empty", "reason": None, "names": names,
                "as_of": _utc_iso(doc.get("built_at"))}
    except Exception as exc:                                    # noqa: BLE001
        return {"state": "unreadable", "reason": FAL._safe_reason(exc), "names": set(), "as_of": None}


# ---------------------------------------------------------------------------
# the build (no count, no order, no unread — those are per view)
# ---------------------------------------------------------------------------
def build(session: date, *, scan_fn=None, frames_fn=None, seed_fn=None, growth_fn=None, etf_fn=None, si_fn=None,
          today: Optional[date] = None) -> dict:
    scan = (scan_fn or _scan_source)()
    rows_by_sym, skipped, scan_meta = scan_universe(scan)
    lt = long_term_cohort(seed_fn)
    ex = explosive_cohort(growth_fn)
    frames_fn = frames_fn or _frames_source
    etf_fn = etf_fn or _etf_source

    union: list = []
    seen: set = set()
    for s in list(lt["names"]) + sorted(ex["names"]) + list(PINNED) + list(rows_by_sym) + list(skipped):
        if s not in seen:
            seen.add(s)
            union.append(s)

    def _cohorts(s: str) -> tuple:
        m = {"long_term": s in lt["names"], "explosive": s in ex["names"], "added": s in PINNED,
             "scan": s in rows_by_sym or s in skipped}
        return tuple(c for c in COHORTS if m[c])

    reads: list = []
    held: list = []
    rows: list = []
    n_frames = 0
    etfs = None
    for i in range(0, len(union), FRAMES_CHUNK):
        chunk = union[i:i + FRAMES_CHUNK]
        frames = frames_fn(chunk) or {}
        for s in chunk:
            df = frames.get(s)
            if df is not None and len(df):
                n_frames += 1
            rd = read_one(s, df, session)
            coh = _cohorts(s)
            ok = rd["state"] == "ok"
            reads.append({"symbol": s, "cohorts": coh, "state": rd["state"],
                          "short_200": bool(ok and rd["sma200"] is None)})
            if not ok:
                held.append({"symbol": s, "cohorts": coh, "state": rd["state"], "reason": rd["note"]})
            pinned = s in PINNED
            if not (rd["tags"] or pinned):
                continue
            srow = rows_by_sym.get(s)
            if srow is not None:
                is_etf = bool(srow.get("is_etf"))
            else:
                if etfs is None:
                    try:
                        etfs = {str(x).upper() for x in (etf_fn() or ())}
                    except Exception:                           # noqa: BLE001
                        etfs = set()
                is_etf = s in etfs
            row = {"symbol": s, "name": _str(srow.get("name")) if srow else None, "cohorts": coh,
                   "lt_lists": list(lt["names"].get(s) or []) if "long_term" in coh else None,
                   "pinned": pinned, "is_etf": is_etf, "state": rd["state"]}
            if not ok:
                row["note"] = rd["note"]
            row.update({k: rd[k] for k in ("close", "as_of", "n_bars") + _DERIVED[:6]})
            row["tags"] = list(rd["tags"])
            row["liquid"], row["avg_dollar_vol"] = rd["liquid"], rd["avg_dollar_vol"]
            row.update({"stage": _stage(srow.get("stage")) if srow else None,
                        "rs_rank": _int(srow.get("rs_rank")) if srow else None,
                        "sector": _str(srow.get("sector")) if srow else None,
                        "in_scan": "row" if srow is not None else ("skipped" if s in skipped else "no"),
                        "scan_note": skipped.get(s) if s in skipped else None})
            rows.append(row)
        del frames
    if union and n_frames == 0:
        raise RuntimeError(f"no cached bars for any of {len(union):,} names")
    # 🩳 ONE short-interest read for the LISTED rows only; an SI failure never fails the build
    today = today or datetime.now(KL.ET).date()
    try:
        blocks = (si_fn or _si_source)([r["symbol"] for r in rows], today)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("oversold tab: short-interest read failed: %s", type(exc).__name__)
        blocks = None
    si_meta = OSI.attach(rows, blocks if isinstance(blocks, dict) else None, today=today)

    gen = _et_dt(scan_meta.get("generated_at"))
    now_ts = time.time()
    return {"built_ts": now_ts, "session_iso": session.isoformat(), "scan_key": FAL._scan_key(),
            "scan_meta": {"generated_at": scan_meta.get("generated_at"),
                          "as_of": gen.isoformat() if gen else None,
                          "session": gen.date().isoformat() if gen else None},
            "cohort_meta": {"long_term": {k: lt[k] for k in ("state", "reason", "as_of")},
                            "explosive": {k: ex[k] for k in ("state", "reason", "as_of")},
                            "added": {"state": "ready", "reason": None, "as_of": None},
                            "scan": {"state": "ready" if isinstance(scan, dict) else "unreadable",
                                     "reason": None if isinstance(scan, dict) else "no scan on file",
                                     "as_of": gen.isoformat() if gen else None}},
            "reads": reads, "rows": rows, "held": held, "si_meta": si_meta, "_views": {}}


# ---------------------------------------------------------------------------
# words (every number from a constant, a count or an artefact)
# ---------------------------------------------------------------------------
def rules_block() -> list:
    return [{"key": "wilder", "chip": f"RSI-{WILDER_PERIOD} < {WILDER_OVERSOLD:g}", "period": WILDER_PERIOD,
             "below": WILDER_OVERSOLD, "source": SOURCE_WILDER, "url": URL_WILDER},
            {"key": "connors",
             "chip": f"RSI-{CONNORS_PERIOD} < {CONNORS_OVERSOLD:g} · above {CONNORS_TREND_SMA}-day",
             "period": CONNORS_PERIOD, "below": CONNORS_OVERSOLD, "trend_sma": CONNORS_TREND_SMA,
             "exit_sma": CONNORS_EXIT_SMA, "source": SOURCE_CONNORS, "url": URL_CONNORS}]


def _explosive_feature():
    from supply_demand import explosive as EX
    m = EX.MEASURED if isinstance(EX.MEASURED, dict) else {}
    for f in m.get("per_feature") or []:
        if isinstance(f, dict) and f.get("name") == EXPLOSIVE_FEATURE:
            return m, f
    return m, None


def measured_block() -> dict:
    m, f = _explosive_feature()
    top = (f or {}).get("top") or {}
    ex = {"feature": EXPLOSIVE_FEATURE, "available": f is not None,
          **{k: m.get(k) for k in ("status", "n_episodes", "run_date", "hold", "primary_outcome", "script")}}
    if f is not None:
        ex.update({"orientation": f.get("orientation"), "label": top.get("label"),
                   **{k: top.get(k) for k in ("d_hit5", "ci", "d_R", "ci_R", "d_stop", "ci_stop", "conditions",
                                              "verdict")}})
    return {"explosive_rsi": ex, "c5": dict(PRIOR_C5),
            "connors": {"status": "unmeasured", "queue": "Q08"}}


def explosive_line() -> str:
    """lines.measured[0] — EVERY number and both horizons from EX.MEASURED; anything missing -> not available."""
    try:
        m, f = _explosive_feature()
        if f is None:
            return NOT_AVAILABLE_LINE
        top = f.get("top") or {}
        if top.get("label") != "Q1" or f.get("orientation") != -1:
            return NOT_AVAILABLE_LINE
        digits = re.sub(r"\D", "", str(m.get("primary_outcome") or ""))
        hold = _int(m.get("hold"))
        vals = [_num(top.get(k)) for k in ("d_hit5", "d_R", "d_stop")]
        cis = [top.get(k) for k in ("ci", "ci_R", "ci_stop")]
        if not digits or hold is None or any(v is None for v in vals) or any(
                not isinstance(c, (list, tuple)) or len(c) != 2 or _num(c[0]) is None or _num(c[1]) is None
                for c in cis):
            return NOT_AVAILABLE_LINE
        d_hit5, d_r, d_stop = vals
        ci, ci_r, ci_s = cis
        conds = top.get("conditions") or {}
        failing = [w for k, w in CONDITION_WORDS.items() if conds.get(k) is False]
        status = str(m.get("status") or "")
        verdict = "no signal" if status in ("no_signal", "pending", "") else status.replace("_", " ")
        tail = f"It failed {' and '.join(failing)} — {verdict}." if failing else f"Status: {verdict}."
        return (f"MEASURED {m.get('run_date')} ({int(m.get('n_episodes') or 0):,} reversal episodes at demand bands): "
                f"the lowest fifth by RSI-{WILDER_PERIOD} reached +{digits}% within {hold} sessions "
                f"{d_hit5:+.1f} pp more often (95% CI {float(ci[0]):+.1f} to {float(ci[1]):+.1f}); expectancy "
                f"{d_r:+.2f}R (CI {float(ci_r[0]):+.2f} to {float(ci_r[1]):+.2f}); stop-out rate {d_stop:+.1f} pp "
                f"(CI {float(ci_s[0]):+.1f} to {float(ci_s[1]):+.1f}). {tail} That study's RSI used a simple "
                "average, not Wilder's smoothing.")
    except Exception:                                           # noqa: BLE001
        return NOT_AVAILABLE_LINE


def c5_line() -> str:
    """lines.measured[1] — from PRIOR_C5, the placebo named as the doc names it."""
    p = PRIOR_C5
    bins = int(p["bins"])
    part = _BINS_WORD.get(bins, f"1/{bins}")
    stop = "no stop" if p["stop"] is None else f"stop {p['stop']}"
    return (f"MEASURED {p['run_date']} (short-term reversal: bottom {part} by {p['r_lookback']}-session return among "
            f"the {p['universe_top_n']} most liquid, held {p['hold']} sessions, {stop}): {p['mean_net_pct']:+.3f}% a "
            f"trade after costs (95% CI {p['ci_pct'][0]:+.3f} to {p['ci_pct'][1]:+.3f}). Against the same names on "
            f"random dates in the same month it did no better: {p['placebo_diff_pp']:+.3f} pp (CI "
            f"{p['placebo_ci_pp'][0]:+.3f} to {p['placebo_ci_pp'][1]:+.3f}), ahead of {p['placebo_beat_share_pct']:g}% "
            f"of {p['placebo_sets']:,} placebo sets ({p['placebo_needed_pct']:g}% needed) — {p['verdict']}. "
            f"{p['n_trades']:,} trades, {p['window'][0]} to {p['window'][1]}.")


def order_line(include_long_term: bool) -> str:
    keys = [c for c in LIST_COHORTS if include_long_term or c != "long_term"]
    chain = " → ".join(COHORT_LABELS[c] for c in keys)
    return (f"Order: your lists first ({chain}), then the lowest "
            f"RSI-{WILDER_PERIOD}. An order, not a ranking of which is better.")


def data_lines(counts: dict, *, expected_as_of: str, scan_ahead: bool, scan_as_of: Optional[str]) -> list:
    c = counts or {}
    out = []
    first = f"{c.get('read', 0):,} of {c.get('universe', 0):,} names read on closes through {expected_as_of}."
    if c.get("short_200"):
        first += (f" {c['short_200']:,} of them have under {CONNORS_TREND_SMA} sessions, so the RSI-{CONNORS_PERIOD} "
                  "rule cannot apply to them.")
    out.append(first)
    parts = []
    if c.get("stale"):
        parts.append(f"{c['stale']:,} whose bars end before {expected_as_of}")
    if c.get("suspect"):
        parts.append(f"{c['suspect']:,} with a one-session close move of {GLITCH_RATIO:g}× or more in the last "
                     f"{YEAR_BARS} sessions — the price layer's split / decimal-shift guard, and a real collapse "
                     "can trip it too, so check the chart")
    if c.get("no_bars"):
        parts.append(f"{c['no_bars']:,} with no cached bars")
    if parts:
        out.append(f"Not read, so never tagged: {'; '.join(parts)}. They are named below.")
    if c.get("thin"):
        floor, n = liquidity_floor()
        out.append(f"thin = under the scan's liquidity floor (${floor:g}M a day over {n} sessions): "
                   f"{c['thin']:,} of the {c.get('listed', 0):,} listed.")
    if c.get("hidden_etfs"):
        out.append(f"{c['hidden_etfs']:,} ETFs are hidden until you show them.")
    if scan_ahead and scan_as_of:
        try:
            sa = datetime.fromisoformat(scan_as_of)
            out.append(f"Stage and RS come from the scan of {sa:%m-%d %H:%M} ET, which is newer than these closes "
                       f"(through {expected_as_of}); the closes roll at {KL.ROLL_AT:%H:%M} ET.")
        except ValueError:
            pass
    return out


def lines_block(counts: dict, *, include_long_term: bool, expected_as_of: str, scan_ahead: bool,
                scan_as_of: Optional[str], si_lines=None) -> dict:
    out = {"playbook": PLAYBOOK_LINE, "definition": list(DEFINITION_LINES),
           "measured": [explosive_line(), c5_line()], "unmeasured": UNMEASURED_LINE, "pinned": PINNED_LINE,
           "order": order_line(include_long_term),
           "data": data_lines(counts, expected_as_of=expected_as_of, scan_ahead=scan_ahead, scan_as_of=scan_as_of)}
    if isinstance(si_lines, list) and si_lines:
        out["short_interest"] = list(si_lines)
    return out


COUNT_KEYS = ("universe", "read", "no_bars", "stale", "suspect", "short_200", "listed", "wilder", "connors", "both",
              "thin", "liquid", "hidden_etfs", "etfs_shown", "unread_unnamed")


def _zero_counts() -> dict:
    return {k: 0 for k in COUNT_KEYS}


# ---------------------------------------------------------------------------
# per view: strip -> ETF filter -> sort -> counts -> unread (PURE apart from the per-entry memo)
# ---------------------------------------------------------------------------
def _rank(cohorts) -> int:
    return min((COHORTS.index(c) for c in cohorts), default=len(COHORTS))


def _scan_fields(entry: dict) -> dict:
    sm = entry.get("scan_meta") or {}
    session = date.fromisoformat(entry["session_iso"])
    expected = KL.prev_market_day(session).isoformat()
    ss = sm.get("session")
    return {"session": entry["session_iso"], "expected_as_of": expected, "scan_as_of": sm.get("as_of"),
            "scan_session": ss, "scan_ahead": bool(ss and ss > expected)}


def view(entry: dict, *, include_etfs: bool = False, include_long_term: bool = False) -> dict:
    vk = (bool(include_etfs), bool(include_long_term))
    views = entry.setdefault("_views", {})
    got = views.get(vk)
    if got is not None:
        return got
    lt = vk[1]

    def _strip(coh) -> tuple:
        return tuple(c for c in coh if lt or c != "long_term")

    # 1. STRIP
    reads = []
    for r in entry.get("reads") or []:
        coh = _strip(r["cohorts"])
        if coh:
            reads.append({**r, "cohorts": coh})
    held = []
    for h in entry.get("held") or []:
        coh = _strip(h["cohorts"])
        if coh:
            held.append({**h, "cohorts": coh})
    rows = []
    for r in entry.get("rows") or []:
        coh = _strip(r["cohorts"])
        if not coh:
            continue
        row = {}
        for k, v in r.items():
            if k == "lt_lists":
                continue
            row[k] = v
            if k == "cohorts":
                row["cohorts"] = list(coh)
                if lt and "long_term" in coh:
                    row["lt_lists"] = list(r.get("lt_lists") or [])
        rows.append(row)
    # 2. ETF FILTER
    kept, hidden = [], 0
    for r in rows:
        if r["is_etf"] and not vk[0] and not r["pinned"] and not ({"long_term", "explosive"} & set(r["cohorts"])):
            hidden += 1
            continue
        kept.append(r)
    # 3. SORT
    kept.sort(key=lambda r: (_rank(r["cohorts"]), r["rsi14"] is None,
                             r["rsi14"] if r["rsi14"] is not None else 0.0, r["symbol"]))
    # 4. COUNTS
    counts = _zero_counts()
    counts["universe"] = len(reads)
    for r in reads:
        if r["state"] == "ok":
            counts["read"] += 1
            counts["short_200"] += int(bool(r["short_200"]))
        elif r["state"] in counts:
            counts[r["state"]] += 1
    counts["listed"] = len(kept)
    for r in kept:
        t = set(r["tags"])
        counts["wilder"] += int("wilder" in t)
        counts["connors"] += int("connors" in t)
        counts["both"] += int({"wilder", "connors"} <= t)
        counts["thin"] += int(r["liquid"] is False)
        counts["liquid"] += int(r["liquid"] is True)
        counts["etfs_shown"] += int(bool(r["is_etf"]))
    counts["hidden_etfs"] = hidden
    # 5. UNREAD
    named, per_state, unnamed = [], {}, 0
    lists = set(LIST_COHORTS)
    for h in sorted(held, key=lambda h: h["symbol"]):
        if lists & set(h["cohorts"]):
            named.append(h)
            continue
        n = per_state.get(h["state"], 0)
        if n < UNREAD_LINES_MAX:
            named.append(h)
            per_state[h["state"]] = n + 1
        else:
            unnamed += 1
    named.sort(key=lambda h: (_rank(h["cohorts"]), STATES.index(h["state"]) if h["state"] in STATES else 99,
                              h["symbol"]))
    unread = [{"symbol": h["symbol"], "cohorts": list(h["cohorts"]), "state": h["state"], "reason": h["reason"]}
              for h in named]
    counts["unread_unnamed"] = unnamed
    # 6. cohort blocks, headline, lines
    cmeta = entry.get("cohort_meta") or {}
    cohorts = []
    for c in COHORTS:
        if c == "long_term" and not lt:
            continue
        in_c = [r for r in reads if c in r["cohorts"]]
        meta = cmeta.get(c) or {}
        n_read = sum(1 for r in in_c if r["state"] == "ok")
        cohorts.append({"key": c, "names": len(in_c), "read": n_read, "not_read": len(in_c) - n_read,
                        "listed": sum(1 for r in kept if c in r["cohorts"]), "as_of": meta.get("as_of"),
                        "state": meta.get("state"), "reason": meta.get("reason")})
    sf = _scan_fields(entry)
    # 7. 🩳 short interest — derived from THIS view's rows (never the whole build's)
    siv = OSI.view_block(kept, entry.get("si_meta"))
    out = {"status": "ready", "tab": TAB_KEY, "label": TAB_LABEL, **sf, "stale_scan": False,
           "rules": rules_block(), "cohorts": cohorts, "counts": counts, "headline": HEADLINE,
           "lines": lines_block(counts, include_long_term=lt, expected_as_of=sf["expected_as_of"],
                                scan_ahead=sf["scan_ahead"], scan_as_of=sf["scan_as_of"],
                                si_lines=OSI.fold_lines(siv, rsi_period=WILDER_PERIOD)),
           "measured": measured_block(), "rows": kept, "unread": unread, "si_view": siv, "display_only": True}
    views[vk] = out
    return out


# ---------------------------------------------------------------------------
# memo — this module's own; key = (session_iso, scan_key); "same board" = same SESSION (k[0])
# ---------------------------------------------------------------------------
def _spawn(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _store(key: tuple, entry: dict) -> bool:
    """Under `_lock`. A late older-session build is dropped; otherwise every other key is evicted (one entry held)."""
    newest = max((k[0] for k in _memo), default=key[0])
    if key[0] < newest:
        log.info("oversold tab: dropped a late %s build (memo holds %s)", key[0], newest)
        return False
    for k in [k for k in _memo if k != key]:
        _memo.pop(k, None)
    _memo[key] = entry
    _failures.pop(key, None)
    return True


def _warm(key: tuple, session: date) -> None:
    def _work():
        try:
            entry = build(session)
            entry["scan_key"] = key[1]
            with _lock:
                _store(key, entry)
        except Exception as exc:                                # noqa: BLE001
            log.warning("oversold tab: build failed for %s: %s", key[0], type(exc).__name__)
            with _lock:
                _failures[key] = (time.time(), FAL._safe_reason(exc))
        finally:
            with _lock:
                _warming.discard(key)

    with _lock:
        if key in _warming:
            return
        _warming.add(key)
    _spawn(_work, f"oversold-tab-{key[0]}")


def _ttl(entry: dict) -> float:
    """Freshness of a held entry: an entry whose 🩳 read is unread retries at FAIL_RETRY_SEC, else MEMO_TTL_SEC."""
    return FAIL_RETRY_SEC if OSI.unread(entry.get("si_meta")) else MEMO_TTL_SEC


def cached_or_warm(*, now: datetime, sync: bool = False) -> dict:
    """{"state": "ready"|"warming"|"error", "entry", "reason", "stale_scan"}. An older session is never served."""
    session = session_for(now)
    key = (session.isoformat(), FAL._scan_key())
    with _lock:
        entry = _memo.get(key)
    if entry is not None and (time.time() - float(entry.get("built_ts") or 0)) < _ttl(entry):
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


def served(*, now: Optional[datetime] = None, include_etfs: bool = False, include_long_term: bool = False) -> dict:
    """The route's whole answer. Never raises."""
    now = now or datetime.now(KL.ET)
    try:
        got = cached_or_warm(now=now)
    except Exception as exc:                                    # noqa: BLE001
        got = {"state": "error", "entry": None, "reason": FAL._safe_reason(exc), "stale_scan": False}
    if got["state"] == "ready" and got["entry"] is not None:
        entry = got["entry"]
        out = dict(view(entry, include_etfs=include_etfs, include_long_term=include_long_term))
        out["stale_scan"] = bool(got["stale_scan"])
        out["built_at"] = datetime.fromtimestamp(float(entry.get("built_ts") or 0), tz=KL.ET).isoformat(
            timespec="seconds")
        return out
    session = session_for(now)
    expected = KL.prev_market_day(session).isoformat()
    out = {"status": got["state"], "tab": TAB_KEY, "label": TAB_LABEL, "session": session.isoformat(),
           "expected_as_of": expected, "built_at": None, "stale_scan": False, "scan_as_of": None,
           "scan_session": None, "scan_ahead": False, "rules": rules_block(), "cohorts": [],
           "counts": _zero_counts(), "headline": HEADLINE,
           "lines": {**lines_block(_zero_counts(), include_long_term=bool(include_long_term),
                                   expected_as_of=expected, scan_ahead=False, scan_as_of=None), "data": []},
           "measured": measured_block(), "rows": [], "unread": [], "si_view": None, "display_only": True}
    if got["state"] == "warming":
        out["retry_sec"] = WARM_RETRY_SEC
    else:
        out["reason"] = str(got.get("reason") or "unknown")
    return out
