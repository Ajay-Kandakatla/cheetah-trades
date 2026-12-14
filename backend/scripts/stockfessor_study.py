"""🎓 Stock Fessor — the PRE-REGISTERED study (spec stockfessor rev 5 §3.10 + §1.5, WP-8 sf-study, 2026-12-13).

WRITTEN, NOT RUN. Precount first (HIS 2026-12-13 default: "build + precount"). Paper / display only — nothing here
pushes, trades, seats, writes Mongo, or touches a GG gate. The prereg is docs/research/stockfessor_2026_12_13_prereg.md.

QUESTIONS (frozen; co-primary, Holm across the two). On day-1 runners by `nightly.runners_of` (THE live rule — one engine),
with his day-2 entry (`setup.read`: a first push over PDH fails red back at/under → body-close reclaim, entry before
SF_WINDOW_TO_ET, ≤ SF_MAX_DAY_GAIN_PCT) and his exit (`ledger.walk`, `s3_partials`):
  H1 — does "held half" pick better day 2s?  A (held open→high, HIS Q2) − N (the SAME entry and exit on runners that did
       NOT hold, matched on cells, reweighted to A's mix), after costs.
  H2 — does his timing beat a random over-the-level entry on the same name-days?  A − P1 (P1 on every pre-registered held
       name-day E, reading nothing of A and nothing after its own minute), after costs.

ONE ENGINE. Nomination = `nightly.runners_of` (+ `nightly.fetch_grouped_day`); detection / entry = `setup.read` (N = the
SAME read with ONLY the hold step skipped — `_hold_skipped`, no second detector); exit = `ledger.walk`; costs =
`ledger.net_pct` with SF_COST_BPS / SF_SLIP_USD; Holm / CI / p = scripts.doji_sweep_study's. Nothing re-typed.

STAGES (refused out of order; every stage refused 09:30–16:00 ET on a weekday — scripts.gajjala_study.refused_window):
  nominate  — per day 1 in [STUDY_FROM, --to]: THREE grouped calls (adjusted day 1, adjusted prior day, as-traded day 1)
              → runners_of(adj, adj_prev, types, floor_rows=as-traded, resolve=dated type lookup) [D4]; one split list
              per symbol (`fetch_splits_strict`; execution dates only) → a split in (prior day, day 2] → excluded and
              counted; SF_EXCLUDE out (one line with it in). Writes manifest.json.
  precount  — COUNTS ONLY, no minute and no outcome read: name-days, held / not, per month, price band, run terciles
              (FROZEN here — the matching cells), planned fetches. Writes precount.json. ← the step that runs first.
  freeze    — sha256 of rules.py, setup.py, ledger.py, nightly.py, manifest.json, precount.json → freeze.json.
  outcomes  — refuses on any sha mismatch. Daily frame (closed_daily_frame, 2y, no cache) → setup.day1_from; day-2
              minutes = a fresh `_fetch_massive_minute` into the study's own file cache (never `_mongo_put_day`, never
              the Mongo 1-minute cache); a cached file older than a later split → fetched again. Arms A, N, P1, P1r,
              P2, P3 (+ the sensitivity variants, no verdict words). Writes outcomes.json.
  render    — the numbers + the words. Writes results.json + results.md beside the others.

RUN IT in a THROWAWAY container only — never the live api / cron container, never 09:30–16:00 ET:

    docker run --rm --cpus 2 --memory 3g --network cheetah-market-app_default --env-file <600-mode key file> \\
      -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York \\
      -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 \\
      -v <tree>/backend:/app:ro -v <outdir>:/out -w /app cheetah-api:latest \\
      python -m scripts.stockfessor_study nominate --out /out --to YYYY-MM-DD
    ... python -m scripts.stockfessor_study precount --out /out
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import logging
import random
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from catalysts.medical.reaction import next_market_day  # noqa: E402
from chart_maps.gajjala import bars as GB  # noqa: E402
from chart_maps.gajjala import break_rule as BR  # noqa: E402
from chart_maps.gajjala import constants as GC  # noqa: E402
from chart_maps.gajjala import ledger as LG  # noqa: E402
from chart_maps.stockfessor import ledger as SFL  # noqa: E402
from chart_maps.stockfessor import nightly as N  # noqa: E402
from chart_maps.stockfessor import rules as SFR  # noqa: E402
from chart_maps.stockfessor import setup as SU  # noqa: E402
from scripts.doji_sweep_study import ALPHA, CI_PCT, ci_from_boot, holm, p_from_boot  # noqa: E402
from supply_demand import key_levels as KL  # noqa: E402

log = logging.getLogger("scripts.stockfessor_study")
ET = ZoneInfo("America/New_York")

# ── frozen design (spec §3.10) ─────────────────────────────────────────────────────────────────────────────────────
PRIMARY = ("nightly_runners", "open_high", "s3_partials")      # spec §3.10 — == (SF_COHORT, SF_HOLD_RULE, SF_EXIT_RULE) (test pins)
STAGES = ("nominate", "precount", "freeze", "outcomes", "render")
ARTIFACT = {"nominate": "manifest.json", "precount": "precount.json", "freeze": "freeze.json",
            "outcomes": "outcomes.json", "render": "results.json"}
STUDY_FROM = date(2026, 1, 2)                                  # spec §3.10 "day1 ∈ [2026-01-02, freeze − 1 session]"
MIN_ARM_EVENTS = 30                                            # spec §3.10 "Each arm ≥ 30 events (MINE, 7B)"
P1_DRAWS = 200                                                 # spec §3.10 "200 seeded draws per E name-day"
P1_FROM_ET = "09:31"                                           # spec §3.10 "a clock minute uniform over [09:31, SF_WINDOW_TO_ET)"
BOOT_DRAWS = 10_000                                            # spec §3.10 "symbol-cluster bootstrap (10,000, fixed seed)"
SEED = 20261213                                                # MINE — the fixed seed (the spec's date)
OOS_FRAC = 0.25                                                # spec §3.10 "Last 25% of day2 dates (MINE, 7B), sealed"
PRICE_BAND_CUT = SFR.SF_PRICE_BAND[0]                          # derived (1.0) — spec §3.10 "close ≥ $1 / < $1" (his S11 "$1")
TERCILES = (1 / 3, 2 / 3)                                      # spec §3.10 "run tercile (frozen from the precount)"
ENGINE_FILES = ("rules.py", "setup.py", "ledger.py", "nightly.py")   # spec §3.10 Freeze
WORDS = ("EDGE", "NOT SHOWN", "NULL", "INVERTED", "TOO SMALL")  # spec §3.10 Words
OUTCOME_FIELDS = ("net", "gross", "r", "stopped", "metric", "walks", "read", "entry_px", "entry_t")   # never at matching time
SPLIT_LOOKBACK_DAYS = 7                                        # MINE — the split list starts a week before STUDY_FROM (covers its prior day)
EXCLUDED_WHY = ("split", "split_unchecked", "sf_exclude")       # APPEND only

# sensitivity variants (spec §3.10 "Sensitivity (no verdict words)") — overrides of rules constants BY NAME, one engine.
SENSITIVITY = {
    "stop_5": {"SF_STOP_PCT": 5.0},                            # spec §3.10 "stop 5 / 12" (5 = the low end of his S9 "5 to 8%")
    "stop_12": {"SF_STOP_PCT": 12.0},                          # spec §3.10 "stop 5 / 12"
    "rest_to_close": {"SF_REST_EXIT_ET": GC.LEDGER_FILL_TO_ET.strftime("%H:%M")},   # spec §3.10 "rest to the close" — no minute ≥ the close → "close" leg
    "round_lift": {"SF_ROUND_LIFTS_TRIGGER": True},            # spec §3.10 "round lift"
    "cap_20": {"SF_MAX_DAY_GAIN_PCT": SFR.SF_UP_AT_ENTRY_S3_PCT},   # spec §3.10 "caps 20 / 50"
    "cap_50": {"SF_MAX_DAY_GAIN_PCT": SFR.SF_UP_AT_ENTRY_S8_PCT},
    "fail_red_close": {"SF_PUSH_FAIL": SFR.SF_PUSH_FAILS[0]},  # spec §3.10 fail rules red_close_at_or_under / close_at_or_under
    "fail_close": {"SF_PUSH_FAIL": SFR.SF_PUSH_FAILS[1]},
    "wick_off": {"SF_PUSH_WICK_IN_FAIL_BAR": False},           # spec §3.10 "SF_PUSH_WICK_IN_FAIL_BAR False"
}
NOT_COMPUTED = {                                                # said in the render, never silently dropped
    "two_tries": "setup.read reads ONE try per name-day — a second try needs a detector change (spec §3.10 sensitivity)",
    "float_le_20m": "no point-in-time float history — the live float read is today's (spec §3.10 secondary)",
    "gap_and_fade": "needs day-1 premarket minutes, which the study never loads (spec §3.10 secondary, Q13)",
}
HOLD_SECONDARY = tuple(r for r in SFR.SF_HOLD_RULES if r != PRIMARY[1])   # "H1/H2 under each other hold reading"
EXIT_SECONDARY = tuple(r for r in SFR.SF_EXIT_RULES if r != PRIMARY[2])   # "the other exit rule"


class StageRefused(RuntimeError):
    """Out of order, inside the regular session, or a frozen file changed."""


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _now_et() -> datetime:
    return datetime.now(ET)


def _refused_now(now_et: Optional[datetime] = None) -> bool:
    from scripts.gajjala_study import refused_window
    return bool(refused_window(now_et or _now_et()))


def _iso(d) -> str:
    return d.isoformat()[:10] if isinstance(d, (date, datetime)) else str(d)[:10]


def _d(x) -> date:
    return x if isinstance(x, date) and not isinstance(x, datetime) else date.fromisoformat(_iso(x))


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str), encoding="utf-8")
    tmp.replace(path)


def _read(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def require(out: Path, stage: str) -> None:
    """Refuse `stage` unless every earlier stage's artifact exists in `out`."""
    if stage not in STAGES:
        raise StageRefused(f"unknown stage {stage}")
    for prev in STAGES[:STAGES.index(stage)]:
        if not (Path(out) / ARTIFACT[prev]).exists():
            raise StageRefused(f"{stage} refused: {prev} has not run ({ARTIFACT[prev]} missing)")


def market_days(start: date, end: date) -> list:
    out, d = [], start
    while d <= end:
        if KL._is_market_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


@contextlib.contextmanager
def overrides(**kw):
    """Temporarily set rules constants BY NAME (a sensitivity / a hold reading) — the engine reads SFR.* at call time.
    Only names that exist in rules may be set."""
    old = {}
    try:
        for k, v in kw.items():
            if not hasattr(SFR, k):
                raise AttributeError(f"rules has no {k}")
            old[k] = getattr(SFR, k)
            setattr(SFR, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(SFR, k, v)


@contextlib.contextmanager
def _hold_skipped():
    """The N arm: the SAME `setup.read` with ONLY the hold step skipped — `setup.holds` answers True for every rule for
    the duration (no forked detector)."""
    real = SU.holds
    SU.holds = lambda d: {r: True for r in SFR.SF_HOLD_RULES}
    try:
        yield
    finally:
        SU.holds = real


# ── the file cache (nothing in Mongo, ever) ───────────────────────────────────────────────────────────────────────
def _df_to_rows(df: pd.DataFrame) -> list:
    out = []
    for ts, r in df.iterrows():
        row = {"ts": pd.Timestamp(ts).isoformat()}
        for k in ("open", "high", "low", "close", "volume", "session"):
            if k in df.columns:
                v = r[k]
                row[k] = v if isinstance(v, str) else (None if pd.isna(v) else float(v))
        out.append(row)
    return out


def _rows_to_df(rows: list) -> Optional[pd.DataFrame]:
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("ts")))
    return df


def stale(fetched_at: Optional[str], splits: Optional[list], day: date) -> bool:
    """A cached bar file is stale when a split executed AFTER `day` on/after the day it was fetched (the adjusted bars
    it holds were scaled before that split). Execution dates only."""
    if not fetched_at:
        return True
    f = _iso(fetched_at)
    for s in splits or []:
        ex = _iso((s or {}).get("execution_date") or "")
        if ex and ex > _iso(day) and ex >= f:
            return True
    return False


def _fetch_splits(sym, since_iso):
    from chart_maps import drop10_tab
    return drop10_tab.fetch_splits_strict(sym, since_iso)


def _fetch_daily(sym, now):
    from sepa import prices
    return prices.closed_daily_frame(sym, now=now, period="2y", use_cache=False)


def _fetch_minutes(sym, day):
    from daytrading import data as dt_data
    df = dt_data._fetch_massive_minute(sym, day, day)
    if df is None or getattr(df, "empty", True):
        return None
    return dt_data._filter_sessions(df, True, False)


def _fetch_type_dated(sym, day):
    from scripts.gajjala_study import _fetch_type_dated_http
    return _fetch_type_dated_http(sym, day)


class Cache:
    """grouped/<D>_<adj|raw>.json · splits/<SYM>.json · daily/<SYM>.json · minutes/<D>/<SYM>.json · types/<D>/<SYM>.json.
    A failed fetch (None) is never written (a re-run retries it). `offline` = never fetch. `calls` counts fetches."""

    def __init__(self, root, *, offline: bool = False, grouped: Optional[Callable] = None,
                 splits: Optional[Callable] = None, daily: Optional[Callable] = None,
                 minutes: Optional[Callable] = None, type_dated: Optional[Callable] = None,
                 today: Optional[Callable] = None):
        self.root = Path(root)
        self.offline = offline
        self._g = grouped or (lambda day, adjusted: N.fetch_grouped_day(day, adjusted=adjusted))
        self._s = splits or _fetch_splits
        self._dl = daily or _fetch_daily
        self._m = minutes or _fetch_minutes
        self._t = type_dated or _fetch_type_dated
        self._today = today or (lambda: _now_et().date())
        self.calls: Counter = Counter()

    def _p(self, *parts) -> Path:
        return self.root.joinpath(*parts)

    def grouped(self, day: date, adjusted: bool) -> Optional[dict]:
        p = self._p("grouped", f"{_iso(day)}_{'adj' if adjusted else 'raw'}.json")
        if p.exists():
            return {k: tuple(v) for k, v in _read(p).items()}
        if self.offline:
            return None
        self.calls["grouped"] += 1
        got = self._g(day, adjusted)
        if got is None:
            return None
        _write(p, {k: list(v) for k, v in got.items()})
        return got

    def splits(self, sym: str, since: date) -> Optional[list]:
        """Execution dates only ([{"execution_date"}]); None = the check failed (split_unchecked)."""
        p = self._p("splits", f"{sym}.json")
        if p.exists():
            return _read(p)["rows"]
        if self.offline:
            return None
        self.calls["splits"] += 1
        try:
            got = self._s(sym, _iso(since))
        except Exception as exc:                                # noqa: BLE001 — type name only (the URL carries the key)
            log.warning("splits %s: %s", sym, type(exc).__name__)
            return None
        rows = [{"execution_date": _iso((r or {}).get("execution_date") or "")} for r in (got or [])
                if isinstance(r, dict)]
        _write(p, {"fetched_at": _iso(self._today()), "rows": rows})
        return rows

    def _bars(self, p: Path, day: date, splits: Optional[list], fetch: Callable, kind: str):
        if p.exists():
            doc = _read(p)
            if not stale(doc.get("fetched_at"), splits, day):
                return _rows_to_df(doc["rows"])
            self.calls[f"{kind}_stale"] += 1
        if self.offline:
            return None
        self.calls[kind] += 1
        df = fetch()
        if df is None or getattr(df, "empty", True):
            return None
        _write(p, {"fetched_at": _iso(self._today()), "rows": _df_to_rows(df)})
        return df

    def daily(self, sym: str, day2: date, splits: Optional[list]):
        now = datetime.combine(self._today(), dtime(12, 0), tzinfo=ET)
        return self._bars(self._p("daily", f"{sym}.json"), day2, splits, lambda: self._dl(sym, now), "daily")

    def minutes(self, sym: str, day2: date, splits: Optional[list]):
        return self._bars(self._p("minutes", _iso(day2), f"{sym}.json"), day2, splits,
                          lambda: self._m(sym, day2), "minutes")

    def type_dated(self, sym: str, day: date) -> Optional[str]:
        p = self._p("types", _iso(day), f"{sym}.json")
        if p.exists():
            return _read(p).get("type")
        if self.offline:
            return None
        self.calls["type_dated"] += 1
        got = self._t(sym, day)
        if got is None:
            return None
        _write(p, got)
        return got.get("type")


# ── stage 1: nominate ─────────────────────────────────────────────────────────────────────────────────────────────
def _band(c: float) -> str:
    return "ge1" if float(c) >= PRICE_BAND_CUT else "lt1"


def nominate_day(cache: Cache, day1: date, types: dict, *, dated_types: bool = True) -> tuple:
    """(units, counts | None) for ONE day 1 — THREE grouped reads → nightly.runners_of. None counts = a grouped read
    failed (the day is skipped and counted)."""
    prev = KL.prev_market_day(day1)
    adj = cache.grouped(day1, True)
    adj_prev = cache.grouped(prev, True)
    raw = cache.grouped(day1, False)
    if adj is None or adj_prev is None or raw is None:
        return [], None
    resolve = (lambda sym, _d=day1: cache.type_dated(sym, _d)) if dated_types else None
    rows, counts = N.runners_of(adj, adj_prev, types, floor_rows=raw, resolve=resolve)
    day2 = next_market_day(day1)
    units = []
    for r in rows:
        units.append({"symbol": r["symbol"], "day1": _iso(day1), "day2": _iso(day2), "prev_day": _iso(prev),
                      "row": dict(r), "type": r.get("type"), "holds": SU.holds_bar(r),
                      "month": _iso(day1)[:7], "band": _band(r["c"]), "excluded": None})
    return units, counts


def exclude(units: list, split_rows: dict) -> Counter:
    """In place: a split executed in (prev day, day 2] → "split"; the split list unreadable → "split_unchecked";
    (SYM, day2) in SF_EXCLUDE → "sf_exclude". Counted. Reads execution dates only."""
    n: Counter = Counter()
    ex = {(s.upper(), _iso(d)) for s, d in SFR.SF_EXCLUDE}
    for u in units:
        rows = split_rows.get(u["symbol"])
        if rows is None:
            u["excluded"] = "split_unchecked"
        elif any(u["prev_day"] < _iso(s.get("execution_date") or "") <= u["day2"] for s in rows):
            u["excluded"] = "split"
        elif (u["symbol"].upper(), u["day2"]) in ex:
            u["excluded"] = "sf_exclude"
        if u["excluded"]:
            n[u["excluded"]] += 1
    return n


def nominate(cache: Cache, out: Path, *, start: date = STUDY_FROM, end: date, types: dict,
             dated_types: bool = True) -> dict:
    """Stage 1 → manifest.json. `end` = the last day 1 (its day 2 a closed session)."""
    units, per_day, failed = [], {}, []
    for d1 in market_days(_d(start), _d(end)):
        got, counts = nominate_day(cache, d1, types, dated_types=dated_types)
        if counts is None:
            failed.append(_iso(d1))
            continue
        per_day[_iso(d1)] = counts
        units.extend(got)
    since = _d(start) - timedelta(days=SPLIT_LOOKBACK_DAYS)
    split_rows = {sym: cache.splits(sym, since) for sym in sorted({u["symbol"] for u in units})}
    excl = exclude(units, split_rows)
    man = {"stage": "nominate", "start": _iso(start), "end": _iso(end), "primary": list(PRIMARY),
           "units": units, "per_day": per_day, "grouped_failed": failed, "excluded": dict(excl),
           "calls": dict(cache.calls), "split_rows": split_rows}
    _write(Path(out) / ARTIFACT["nominate"], man)
    return man


# ── stage 2: precount (counts only — never a minute, never an outcome) ────────────────────────────────────────────
def tercile_cuts(units: list) -> list:
    runs = np.asarray([float(u["row"]["run_pct"]) for u in units], dtype=float)
    if runs.size == 0:
        return []
    return [float(x) for x in np.quantile(runs, TERCILES)]


def tercile_of(run_pct: float, cuts: list) -> int:
    return int(sum(float(run_pct) > c for c in cuts))


def cell_of(u: dict, cuts: list) -> str:
    """The matching cell: day-1 month × price band × run tercile. Raises when the unit carries an outcome column
    (matching is outcome-blind)."""
    bad = [k for k in OUTCOME_FIELDS if k in u]
    if bad:
        raise ValueError(f"outcome column(s) {bad} at matching time")
    return f"{u['month']}|{u['band']}|t{tercile_of(u['row']['run_pct'], cuts)}"


def precount(out: Path) -> dict:
    require(out, "precount")
    man = _read(Path(out) / ARTIFACT["nominate"])
    units = man["units"]
    kept = [u for u in units if not u["excluded"]]
    cuts = tercile_cuts(kept)
    held = [u for u in kept if u["holds"][PRIMARY[1]]]
    not_held = [u for u in kept if not u["holds"][PRIMARY[1]]]
    cells = defaultdict(lambda: {"held": 0, "not_held": 0})
    for u in kept:
        cells[cell_of(u, cuts)]["held" if u["holds"][PRIMARY[1]] else "not_held"] += 1
    pc = {"stage": "precount", "sessions": len(man["per_day"]), "grouped_failed": len(man["grouped_failed"]),
          "name_days": len(units), "kept": len(kept), "excluded": man["excluded"],
          "held": len(held), "not_held": len(not_held),
          "held_by_rule": {r: sum(bool(u["holds"][r]) for u in kept) for r in SFR.SF_HOLD_RULES},
          "type_unknown": sum(1 for u in kept if u.get("type") == GC.SCAN_UNKNOWN_TYPE),
          "by_month": dict(sorted(Counter(u["month"] for u in kept).items())),
          "by_band": dict(Counter(u["band"] for u in kept)),
          "tercile_cuts": cuts, "cells": dict(sorted(cells.items())),
          "matched_cells": sum(1 for c in cells.values() if c["held"] and c["not_held"]),
          "planned_fetches": {"daily": len({u["symbol"] for u in kept}), "minutes": len(kept)},
          "floor": MIN_ARM_EVENTS, "e_meets_floor": len(held) >= MIN_ARM_EVENTS,
          "n_meets_floor": len(not_held) >= MIN_ARM_EVENTS}
    _write(Path(out) / ARTIFACT["precount"], pc)
    return pc


# ── stage 3: freeze ───────────────────────────────────────────────────────────────────────────────────────────────
def engine_dir() -> Path:
    return Path(SU.__file__).resolve().parent


def shas(out: Path) -> dict:
    s = {f: _sha(engine_dir() / f) for f in ENGINE_FILES}
    for st in ("nominate", "precount"):
        s[ARTIFACT[st]] = _sha(Path(out) / ARTIFACT[st])
    return s


def freeze(out: Path) -> dict:
    require(out, "freeze")
    fr = {"stage": "freeze", "primary": list(PRIMARY), "sha256": shas(out), "frozen_on": _iso(_now_et())}
    _write(Path(out) / ARTIFACT["freeze"], fr)
    return fr


def check_frozen(out: Path) -> None:
    require(out, "outcomes")
    fr = _read(Path(out) / ARTIFACT["freeze"])
    now = shas(out)
    bad = sorted(k for k, v in fr["sha256"].items() if now.get(k) != v)
    if bad or tuple(fr.get("primary") or ()) != PRIMARY:
        raise StageRefused(f"outcomes refused: frozen file(s) changed: {bad or ['PRIMARY']}")


# ── the arms (pure; one engine) ───────────────────────────────────────────────────────────────────────────────────
def _frame(frames):
    return frames.frame(SFR.SF_FRAME) if hasattr(frames, "frame") else frames


def _et_minute(b) -> str:
    return LG._aware(b[0]).astimezone(ET).strftime("%H:%M")


def _session_minutes(bars1: list, session: date) -> list:
    return [b for b in bars1 or () if LG._aware(b[0]).astimezone(ET).date() == session]


def _last_bucket_over(F, t_utc: datetime, L: float) -> bool:
    """The latest 5-min bucket CLOSED by `t_utc` (its close stamp ≤ t) closed over L."""
    idx = [i for i in range(len(F.t)) if SU._close_utc(F.t[i]) <= t_utc]
    return bool(idx) and float(F.c[idx[-1]]) > float(L)


def _clock(lo: str, hi: str) -> list:
    t0 = datetime.strptime(lo, "%H:%M")
    t1 = datetime.strptime(hi, "%H:%M")
    out = []
    while t0 < t1:
        out.append(t0.strftime("%H:%M"))
        t0 += timedelta(minutes=1)
    return out


def _over_entry(bars1, frames, L, session, minute: str):
    F = _frame(frames)
    b = next((x for x in _session_minutes(bars1, session) if _et_minute(x) == minute), None)
    if b is None or not float(b[1]) > float(L):
        return None
    t = LG._aware(b[0])
    if not _last_bucket_over(F, t, L):
        return None
    return t, float(b[1])


def p1_draw(bars1, frames, L, session, seed):
    """P1: ONE seeded clock minute uniform over [P1_FROM_ET, SF_WINDOW_TO_ET); in at that minute's open only when the
    open > L AND the latest closed 5-min bucket closed > L. Reads nothing of A (the signature carries no A output) and
    nothing after its own minute. → (entry_t, entry_px) | None."""
    m = random.Random(seed).choice(_clock(P1_FROM_ET, SFR.SF_WINDOW_TO_ET))
    return _over_entry(bars1, frames, L, session, m)


def p1r_draw(bars1, frames, L, session, seed, not_before: datetime):
    """P1r (A's days only): as P1, the minute uniform over [max(P1_FROM_ET, A's entry minute), SF_WINDOW_TO_ET) —
    never before A's entry."""
    lo = max(P1_FROM_ET, LG._aware(not_before).astimezone(ET).strftime("%H:%M"))
    mins = _clock(lo, SFR.SF_WINDOW_TO_ET)
    if not mins:
        return None
    return _over_entry(bars1, frames, L, session, random.Random(seed).choice(mins))


def p2_entry(bars1, frames, L, session):
    """P2: the first regular-hours 5-min body close over L (BR.bar_over, SF_RECLAIM_MODE) — no push, no fail — in at the
    first minute after the settle (setup's own clock), before SF_WINDOW_TO_ET."""
    F = _frame(frames)
    rth = [i for i in F.today if F.session[i] == SU._RTH]
    k = next((i for i in rth if BR.bar_over(F, i, L, mode=SFR.SF_RECLAIM_MODE)), None)
    if k is None:
        return None
    settle = SU._close_utc(F.t[k]) + timedelta(seconds=GC.BAR_SETTLE_SEC)
    b = next((x for x in _session_minutes(bars1, session) if LG._aware(x[0]) >= settle), None)
    if b is None or _et_minute(b) >= SFR.SF_WINDOW_TO_ET:
        return None
    return LG._aware(b[0]), float(b[1])


def p3_entry(bars1, session):
    """P3: the first regular-hours minute's open."""
    lo = SFR.SF_WINDOW_FROM_ET.strftime("%H:%M")
    b = next((x for x in _session_minutes(bars1, session) if _et_minute(x) >= lo), None)
    return (LG._aware(b[0]), float(b[1])) if b is not None else None


def read_a(d1, frames, bars1) -> dict:
    return SU.read(d1, _frame(frames), bars1)


def read_n(d1, frames, bars1) -> dict:
    """N: the SAME setup.read with only the hold step skipped."""
    with _hold_skipped():
        return SU.read(d1, _frame(frames), bars1)


def grade(entry_px: float, entry_t, bars1, session, rule: str) -> Optional[dict]:
    """ledger.walk → net % after costs (ledger.net_pct, SF_COST_BPS / SF_SLIP_USD), R = net / SF_STOP_PCT, the race."""
    w = SFL.walk(entry_px, LG._aware(entry_t), bars1, session, rule)
    if not w.get("final"):
        return None
    net = SFL.net_pct(w["legs"], entry_px, bps=SFR.SF_COST_BPS, slip_usd=SFR.SF_SLIP_USD)
    if net is None:
        return None
    return {"net": net, "gross": w["pct"], "r": net / SFR.SF_STOP_PCT, "metric": w["metric"],
            "stopped": any(leg["why"] == SFL.STOP_WHY for leg in w["legs"])}


def _entry_of(rd: dict):
    if rd.get("state") != SU.TRIGGERED or rd.get("entry_px") is None or not rd.get("entry_t"):
        return None
    return datetime.fromisoformat(rd["entry_t"]), float(rd["entry_px"])


def unit_arms(u: dict, d1, frames, bars1, *, draws: int = P1_DRAWS, seed: int = SEED) -> list:
    """Every outcome row of ONE name-day (primary design). Held → A (+ P1 on every one, P1r on A's days, P2, P3); not
    held → N. Rows: {arm, rule, draw, net, gross, r, stopped, metric, gain_pct}."""
    session = _d(u["day2"])
    rows = []

    def add(arm, ent, draw=None, gain=None):
        if ent is None:
            return
        for rule in SFR.SF_EXIT_RULES:
            g = grade(ent[1], ent[0], bars1, session, rule)
            if g is not None:
                rows.append(dict(g, arm=arm, rule=rule, draw=draw, gain_pct=gain))

    L = SU.level_of(d1)
    base = f"{u['symbol']}|{u['day2']}"
    if u["holds"][SFR.SF_HOLD_RULE]:
        rd = read_a(d1, frames, bars1)
        a = _entry_of(rd)
        add("A", a, gain=rd.get("gain_pct"))
        for k in range(draws):
            add("P1", p1_draw(bars1, frames, L, session, f"{seed}|{base}|{k}"), draw=k)
        if a is not None:
            for k in range(draws):
                add("P1r", p1r_draw(bars1, frames, L, session, f"{seed}|r|{base}|{k}", a[0]), draw=k)
        add("P2", p2_entry(bars1, frames, L, session))
        add("P3", p3_entry(bars1, session))
    else:
        rd = read_n(d1, frames, bars1)
        add("N", _entry_of(rd), gain=rd.get("gain_pct"))
    return rows


def variant_rows(u: dict, d1, frames, bars1) -> list:
    """Secondary hold readings + sensitivities: A / N under each override (no placebo)."""
    out = []
    session = _d(u["day2"])
    plans = [(f"hold_{r}", {"SF_HOLD_RULE": r}) for r in HOLD_SECONDARY] + list(SENSITIVITY.items())
    for name, ov in plans:
        with overrides(**ov):
            held = u["holds"][SFR.SF_HOLD_RULE]
            rd = read_a(d1, frames, bars1) if held else read_n(d1, frames, bars1)
            ent = _entry_of(rd)
            if ent is None:
                continue
            for rule in SFR.SF_EXIT_RULES:
                g = grade(ent[1], ent[0], bars1, session, rule)
                if g is not None:
                    out.append(dict(g, arm=("A" if held else "N"), rule=rule, variant=name, draw=None,
                                    gain_pct=rd.get("gain_pct")))
    return out


# ── stage 4: outcomes ─────────────────────────────────────────────────────────────────────────────────────────────
def outcomes(cache: Cache, out: Path, *, draws: int = P1_DRAWS) -> dict:
    check_frozen(out)
    man = _read(Path(out) / ARTIFACT["nominate"])
    pc = _read(Path(out) / ARTIFACT["precount"])
    cuts = pc["tercile_cuts"]
    split_rows = man.get("split_rows") or {}
    rows, why = [], Counter()
    excluded_line = []
    for u in man["units"]:
        if u["excluded"] and u["excluded"] != "sf_exclude":
            continue
        cell = cell_of(u, cuts)
        sym, day2 = u["symbol"], _d(u["day2"])
        sp = split_rows.get(sym)
        daily = cache.daily(sym, day2, sp)
        d1, w = (SU.day1_from(daily, day2, u["row"]) if daily is not None else (None, "no_daily"))
        if d1 is None:
            why[w] += 1
            continue
        raw = cache.minutes(sym, day2, sp)
        now = datetime.combine(day2, dtime(23, 0), tzinfo=ET)
        frames = (GB.build_frames(sym, day2, now, None, raw, rules=((SFR.SF_FRAME, GB.RULE_OF[SFR.SF_FRAME]),))
                  if raw is not None and len(raw) else None)
        if frames is None:
            why["no_bars"] += 1
            continue
        bars1 = LG.bars_from_frame(raw)
        meta = {"symbol": sym, "day2": u["day2"], "cell": cell, "held": bool(u["holds"][PRIMARY[1]]),
                "band": u["band"], "type": u.get("type"), "c1": float(u["row"]["c"])}
        got = [dict(meta, **r) for r in unit_arms(u, d1, frames, bars1, draws=draws)]
        got += [dict(meta, **r) for r in variant_rows(u, d1, frames, bars1)]
        if u["excluded"] == "sf_exclude":
            excluded_line.extend(got)                            # one line with it in — never in a unit list
        else:
            rows.extend(got)
    oc = {"stage": "outcomes", "rows": rows, "excluded_line": excluded_line, "why": dict(why),
          "calls": dict(cache.calls)}
    _write(Path(out) / ARTIFACT["outcomes"], oc)
    return oc


# ── stats (one engine: doji_sweep_study's CI / p / Holm) ──────────────────────────────────────────────────────────
def summary(vals: list, stopped: Optional[list] = None) -> dict:
    v = np.asarray(vals, dtype=float)
    if v.size == 0:
        return {"n": 0, "mean": None, "median": None, "win_rate": None, "stop_rate": None}
    return {"n": int(v.size), "mean": float(v.mean()), "median": float(np.median(v)),
            "win_rate": float((v > 0).mean()),
            "stop_rate": (float(np.mean(stopped)) if stopped else None)}


def diff_boot(a: list, a_cl: list, b: list, b_cl: list, *, b_w: Optional[list] = None,
              draws: int = BOOT_DRAWS, seed: int = SEED) -> Optional[np.ndarray]:
    """Cluster bootstrap of mean(a) − weighted mean(b): clusters (symbols or dates) resampled with replacement, each
    carrying all its rows in both arms. None under 2 clusters or an empty arm."""
    if not a or not b:
        return None
    w = np.ones(len(b)) if b_w is None else np.asarray(b_w, dtype=float)
    cl = sorted(set(a_cl) | set(b_cl))
    if len(cl) < 2:
        return None
    ix = {c: i for i, c in enumerate(cl)}
    C = len(cl)
    sa, na, sb, nb = (np.zeros(C) for _ in range(4))
    np.add.at(sa, [ix[c] for c in a_cl], np.asarray(a, dtype=float))
    np.add.at(na, [ix[c] for c in a_cl], 1.0)
    np.add.at(sb, [ix[c] for c in b_cl], np.asarray(b, dtype=float) * w)
    np.add.at(nb, [ix[c] for c in b_cl], w)
    rng = np.random.default_rng(seed)
    out = np.empty(int(draws))
    step = 500
    for s in range(0, int(draws), step):
        k = min(step, int(draws) - s)
        pick = rng.integers(0, C, size=(k, C))
        cnt = np.zeros((k, C))
        np.add.at(cnt, (np.repeat(np.arange(k), C), pick.ravel()), 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):         # an empty resampled arm → NaN, dropped by the CI
            out[s:s + k] = ((cnt * sa).sum(1) / (cnt * na).sum(1)) - ((cnt * sb).sum(1) / (cnt * nb).sum(1))
    return out


def match_weights(a_cells: list, b_cells: list) -> tuple:
    """N reweighted to A's cell mix: each b row in cell c weighs (#A in c / #B in c). A rows in a cell with no B are
    unmatched (returned as a mask False)."""
    na, nb = Counter(a_cells), Counter(b_cells)
    w = [na[c] / nb[c] if na[c] else 0.0 for c in b_cells]
    a_ok = [nb[c] > 0 for c in a_cells]
    return w, a_ok


def verdict(n_a: int, n_b: int, ci, p_holm, oos_est) -> str:
    """TOO SMALL (an arm under MIN_ARM_EVENTS) · INVERTED (CI upper < 0) · EDGE (CI lower > 0, Holm p ≤ ALPHA, OOS
    point estimate > 0) · NOT SHOWN (CI lower > 0 but Holm or the OOS sign disagrees) · NULL (the CI holds 0 / none)."""
    if n_a < MIN_ARM_EVENTS or n_b < MIN_ARM_EVENTS:
        return "TOO SMALL"
    if ci is None:
        return "NULL"
    lo, hi = ci
    if hi < 0:
        return "INVERTED"
    if lo > 0:
        ok = p_holm is not None and p_holm <= ALPHA and oos_est is not None and oos_est > 0
        return "EDGE" if ok else "NOT SHOWN"
    return "NULL"


def oos_dates(rows: list) -> set:
    ds = sorted({r["day2"] for r in rows})
    k = int(np.ceil(len(ds) * OOS_FRAC)) if ds else 0
    return set(ds[len(ds) - k:]) if k else set()


def _pick(rows, arm, rule, variant=None):
    return [r for r in rows if r["arm"] == arm and r["rule"] == rule and r.get("variant") == variant]


def _per_nameday(rows: list) -> list:
    """Placebo rows (many draws) → one row per name-day: the mean net over the draws that traded."""
    by = defaultdict(list)
    for r in rows:
        by[(r["symbol"], r["day2"])].append(r)
    out = []
    for (sym, d2), rs in sorted(by.items()):
        out.append({"symbol": sym, "day2": d2, "cell": rs[0]["cell"], "net": float(np.mean([x["net"] for x in rs])),
                    "stopped": float(np.mean([x["stopped"] for x in rs]))})
    return out


def contrast(a_rows: list, b_rows: list, *, matched: bool, draws: int = BOOT_DRAWS, seed: int = SEED) -> dict:
    """A − B: point estimate, symbol-cluster CI (primary) and date-cluster CI beside, p, OOS estimate."""
    w = None
    if matched:
        w, a_ok = match_weights([r["cell"] for r in a_rows], [r["cell"] for r in b_rows])
        a_rows = [r for r, ok in zip(a_rows, a_ok) if ok]
    a = [r["net"] for r in a_rows]
    b = [r["net"] for r in b_rows]
    est = None
    if a and b:
        ww = np.ones(len(b)) if w is None else np.asarray(w)
        est = float(np.mean(a) - (np.sum(np.asarray(b) * ww) / np.sum(ww) if np.sum(ww) > 0 else np.nan))
    bs = diff_boot(a, [r["symbol"] for r in a_rows], b, [r["symbol"] for r in b_rows], b_w=w, draws=draws, seed=seed)
    bd = diff_boot(a, [r["day2"] for r in a_rows], b, [r["day2"] for r in b_rows], b_w=w, draws=draws, seed=seed)
    oos = oos_dates(a_rows + b_rows)
    a_o = [r for r in a_rows if r["day2"] in oos]
    b_o = [(r, wi) for r, wi in zip(b_rows, (w or [1.0] * len(b_rows))) if r["day2"] in oos]
    oos_est = None
    if a_o and b_o and sum(wi for _, wi in b_o) > 0:
        oos_est = float(np.mean([r["net"] for r in a_o])
                        - sum(r["net"] * wi for r, wi in b_o) / sum(wi for _, wi in b_o))
    return {"n_a": len(a), "n_b": len(b), "est": est, "ci_symbol": ci_from_boot(bs, ci_pct=CI_PCT),
            "ci_date": ci_from_boot(bd, ci_pct=CI_PCT), "p": p_from_boot(bs), "oos_est": oos_est,
            "a": summary(a, [r["stopped"] for r in a_rows]), "b": summary(b, [r["stopped"] for r in b_rows])}


def analyse(rows: list, *, draws: int = BOOT_DRAWS, seed: int = SEED) -> dict:
    """The frozen read: H1, H2 (Holm across the two). TOO SMALL on either → STOP: no secondary is computed, so none
    can be printed as a headline. Else the secondaries (Holm within) + the sensitivities (no words)."""
    rule = PRIMARY[2]
    A = _pick(rows, "A", rule)
    h1 = contrast(A, _pick(rows, "N", rule), matched=True, draws=draws, seed=seed)
    h2 = contrast(A, _per_nameday(_pick(rows, "P1", rule)), matched=False, draws=draws, seed=seed)
    ph = holm([h1["p"], h2["p"]])
    for h, p in zip((h1, h2), ph):
        h["p_holm"] = p
        h["word"] = verdict(h["n_a"], h["n_b"], h["ci_symbol"], p, h["oos_est"])
    res = {"primary": list(PRIMARY), "H1": h1, "H2": h2, "secondary": None, "sensitivity": None,
           "not_computed": NOT_COMPUTED}
    if "TOO SMALL" in (h1["word"], h2["word"]):
        res["stopped"] = "TOO SMALL — STOP (spec §3.10: no secondary is read)"
        return res
    sec = {
        "A-P1r": contrast(A, _per_nameday(_pick(rows, "P1r", rule)), matched=False, draws=draws, seed=seed),
        "A-P2": contrast(A, _pick(rows, "P2", rule), matched=False, draws=draws, seed=seed),
        "A-P3": contrast(A, _pick(rows, "P3", rule), matched=False, draws=draws, seed=seed),
    }
    for other in EXIT_SECONDARY:
        Ao = _pick(rows, "A", other)
        sec[f"H1|{other}"] = contrast(Ao, _pick(rows, "N", other), matched=True, draws=draws, seed=seed)
        sec[f"H2|{other}"] = contrast(Ao, _per_nameday(_pick(rows, "P1", other)), matched=False, draws=draws, seed=seed)
    for hr in HOLD_SECONDARY:
        v = f"hold_{hr}"
        sec[f"H1|{v}"] = contrast(_pick(rows, "A", rule, v), _pick(rows, "N", rule, v), matched=True, draws=draws,
                                  seed=seed)
    sec["H1|close_ge_1"] = contrast([r for r in A if r["c1"] >= PRICE_BAND_CUT],
                                    [r for r in _pick(rows, "N", rule) if r["c1"] >= PRICE_BAND_CUT],
                                    matched=True, draws=draws, seed=seed)
    sec["H1|types_known"] = contrast([r for r in A if r.get("type") != GC.SCAN_UNKNOWN_TYPE],
                                     [r for r in _pick(rows, "N", rule) if r.get("type") != GC.SCAN_UNKNOWN_TYPE],
                                     matched=True, draws=draws, seed=seed)
    keys = list(sec)
    for k, p in zip(keys, holm([sec[k]["p"] for k in keys])):
        sec[k]["p_holm"] = p
        sec[k]["word"] = verdict(sec[k]["n_a"], sec[k]["n_b"], sec[k]["ci_symbol"], p, sec[k]["oos_est"])
    res["secondary"] = sec
    res["sensitivity"] = {name: {"A": summary([r["net"] for r in _pick(rows, "A", rule, name)]),
                                 "N": summary([r["net"] for r in _pick(rows, "N", rule, name)])}
                          for name in SENSITIVITY}
    return res


# ── stage 5: render ───────────────────────────────────────────────────────────────────────────────────────────────
def _fmt(x, nd=2) -> str:
    return "—" if x is None else f"{x:+.{nd}f}"


def _line(name: str, h: dict) -> str:
    ci = h.get("ci_symbol")
    cd = h.get("ci_date")
    return (f"| {name} | {h.get('word', '—')} | {h['n_a']} / {h['n_b']} | {_fmt(h['est'])}% | "
            f"{'—' if ci is None else f'[{ci[0]:+.2f}, {ci[1]:+.2f}]'} | "
            f"{'—' if cd is None else f'[{cd[0]:+.2f}, {cd[1]:+.2f}]'} | {_fmt(h.get('p_holm'), 3)} | "
            f"{_fmt(h['a'].get('median'))}% | {_fmt(h['a'].get('stop_rate'))} | {_fmt(h['a'].get('win_rate'))} |")


def render_md(res: dict, pc: dict) -> str:
    head = "| read | word | n A / n B | A − B (net %) | 95% CI symbol | 95% CI date | p Holm | A median | A stop rate | A win rate |"
    sep = "|" + "---|" * 10
    out = ["# 🎓 Stock Fessor — study results (pre-registered 2026-12-13, spec rev 5 §3.10)", "",
           "UNMEASURED until this file says otherwise. Paper only. Never ranked on win rate (expectancy and the stop-out "
           "rate beside it). Net % after costs (SF_COST_BPS per side + SF_SLIP_USD per share per side).", "",
           f"Precount: {pc.get('kept')} name-days kept · {pc.get('held')} held · {pc.get('not_held')} not held · "
           f"excluded {pc.get('excluded')}", "", "## Primary (Holm across H1, H2)", "", head, sep,
           _line("H1 A − N (matched)", res["H1"]), _line("H2 A − P1", res["H2"]), ""]
    if res.get("stopped"):
        out += [f"**{res['stopped']}**", ""]
    else:
        out += ["## Secondary (Holm within — never a headline)", "", head, sep]
        out += [_line(k, v) for k, v in res["secondary"].items()]
        out += ["", "## Sensitivity (no verdict words)", "", "| variant | A n | A mean | N n | N mean |", "|---|---|---|---|---|"]
        out += [f"| {k} | {v['A']['n']} | {_fmt(v['A']['mean'])} | {v['N']['n']} | {_fmt(v['N']['mean'])} |"
                for k, v in res["sensitivity"].items()]
    out += ["", "## Not computed (said, never dropped)", ""] + [f"- {k}: {v}" for k, v in res["not_computed"].items()]
    return "\n".join(out) + "\n"


def render(out: Path, *, draws: int = BOOT_DRAWS) -> dict:
    require(out, "render")
    check_frozen(out)
    oc = _read(Path(out) / ARTIFACT["outcomes"])
    pc = _read(Path(out) / ARTIFACT["precount"])
    res = analyse(oc["rows"], draws=draws)
    ex = _pick(oc.get("excluded_line") or [], "A", PRIMARY[2])
    res["sf_exclude_line"] = {"rows": len(ex), "with_it_A": summary([r["net"] for r in _pick(oc["rows"], "A", PRIMARY[2]) + ex])}
    _write(Path(out) / ARTIFACT["render"], res)
    (Path(out) / "results.md").write_text(render_md(res, pc), encoding="utf-8")
    return res


# ── CLI ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _types_today():
    from chart_maps.gajjala import scanner as GS
    types, complete, _calls = GS.fetch_type_map()
    return types or {}, bool(complete)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.stockfessor_study", description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--out", required=True, help="the study directory (artifacts + the file cache)")
    ap.add_argument("--to", help="the last day 1 (nominate; its day 2 must be a closed session)")
    ap.add_argument("--offline", action="store_true", help="never fetch — the file cache only")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if _refused_now():
        print("refused: never 09:30–16:00 ET on a weekday", file=sys.stderr)
        return 2
    out = Path(a.out)
    cache = Cache(out / "cache", offline=a.offline)
    try:
        if a.stage == "nominate":
            if not a.to:
                print("refused: nominate needs --to YYYY-MM-DD", file=sys.stderr)
                return 2
            end = _d(a.to)
            if next_market_day(end) >= _now_et().date():
                print("refused: --to's day 2 is not a closed session", file=sys.stderr)
                return 2
            types, complete = _types_today()
            man = nominate(cache, out, end=end, types=types)
            print(json.dumps({"units": len(man["units"]), "excluded": man["excluded"], "calls": man["calls"],
                              "types_complete": complete}))
        elif a.stage == "precount":
            print(json.dumps(precount(out), indent=1, default=str))
        elif a.stage == "freeze":
            print(json.dumps(freeze(out), indent=1))
        elif a.stage == "outcomes":
            oc = outcomes(cache, out)
            print(json.dumps({"rows": len(oc["rows"]), "why": oc["why"], "calls": oc["calls"]}))
        else:
            render(out)
            print((out / "results.md").read_text(encoding="utf-8"))
    except StageRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
