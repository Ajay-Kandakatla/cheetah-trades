"""Research context study (spec 2026-12-24 §4, WP-6). RESEARCH ONLY — read-only, offline, UNMEASURED.

WHAT THIS IS. The pre-registered test of ONE added context field against today's A+ signals (§4.1), its trade model
(§4.4), its observed latency table (§4.4a), its spread- and size-dependent costs (§4.5), its verdict words (§4.7), the
size rule (§4.8), the freeze check (§4.9) and the Massive history DRY RUN (§4.10). Nothing here is a gate, a filter, a
score or a second A+ rule. Strict SEPA 8/8, the A+ gates, scanners, broker, orders and risk are untouched; no module of
the app imports this file.

IN THIS BUILD (Ajay 2026-12-24 14:44 CT, relayed: "Yes please" — research hypotheses accepted, Massive = dry run only):
  * the engine, tested on SYNTHETIC rows and quotes only. No outcome is computed on a real signal; HOLDOUT has not
    started; there is no freeze yet, so the `study` mode refuses (no design / prereg hash).
  * `latency`: the §4.4a table from the rows the WP-5 probe dumped (`latency.jsonl`). A timing, not a result.
  * `dry-run`: counts what the study WOULD fetch from local study-cache files and dumped rows, prints it, stops.
    No HTTP call, no key read, no Mongo client. Any fetch mode exits 3 (`scope_not_approved`) before a request is built.

CLOCKS (`chart_maps/gajjala/latency.py`, critique C4 there): `entry_bar_t` is a NAIVE ET stamp of the bar's CLOSE
(`latency.close_of`); every other stamp is UTC (`research_context.sessions.parse_ts`). `claimed_at` is the publication
time P. `at` (the pass start) is NEVER publication.

WORDS. Every threshold is an UNMEASURED research hypothesis (`research_context.constants`, tagged MINE / HYP / SPEC /
SOURCE). Verdict words (EDGE, COST EFFECT, PAYS, NULL, INVERTED, TOO SMALL) are printed for HOLDOUT only; DEV and OLDER
are descriptive. "Reversal", never the b-word.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

# `python scripts/research_context_study.py` puts backend/scripts FIRST on sys.path, where scripts/research_context.py
# (the WP-5 recorder) would shadow the `research_context` package. Backend goes first and the scripts folder leaves the
# path, so the package always wins; `python -m scripts.research_context_study` is unchanged.
_SCRIPTS_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = str(_SCRIPTS_DIR.parent)
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != _SCRIPTS_DIR]
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import numpy as np                                              # noqa: E402

from research_context import bar_sources as BS                  # noqa: E402 — local bars before any fetch
from research_context import constants as RC                    # noqa: E402
from research_context import sessions as SS                     # noqa: E402
from research_context import snapshot as SN                     # noqa: E402 — ONE signal definition (WP-5 = WP-6)
from scripts.gajjala_study import cluster_ci, cluster_delta_ci, trim_mean   # §5 WP-6: reused, never retyped
from scripts import research_context_probe as PROBE            # the WP-5 recorder's source names, never retyped
from chart_maps.gajjala import break_rule as BR                 # `break_on` / "body_close", never retyped

ET = ZoneInfo("America/New_York")
UTC = timezone.utc

# ── derived from the constants (never a new number) ────────────────────────────────────────────────────────────────
# §4.3 "Alpha is split by cohort now, then Holm inside each cohort"; §4.8 "First Holm step of three tests
# (α = 0.0056)" = 0.05 / 3 cohorts / 3 tests. So one cohort's family alpha = ALPHA_PER_COHORT / number of cohorts.
N_COHORTS = len(RC.TESTS)
COHORT_ALPHA = RC.ALPHA_PER_COHORT / N_COHORTS
WINDOWS = ("DEV", "OLDER", "HOLDOUT")
VERDICT_WINDOW = "HOLDOUT"                                    # §4.7 "Only HOLDOUT gets a word"
MISS_KINDS = ("no_quote", "stop_first", "window_closed", "zero_risk", "invalid_stop")   # §4.4 counted, never dropped
SEPARATE_CELL = {"G3": ("no_obstacle_found",)}                # §4.3 "G3: no_obstacle_found is a separate cell"
UNKNOWN_UNTIL_CALL = "unknown until one approved call"        # §4.10
DRY_RUN_UNKNOWNS = ("whether the Massive plan serves dated quotes that far back",
                    "how many pages busy names need",
                    "the unit of displayed size (shares or round lots)")
SIZE_UNITS = {"shares": 1, "round_lots": 100}                 # §4.5: the unit must be confirmed per date
FETCH_MODES = ("fetch", "fetch-quotes", "fetch-bars", "fetch-history")
MODES = ("dry-run", "latency", "study") + FETCH_MODES
EXIT_OK = 0
EXIT_REFUSED = 4                                              # study refused: hash missing / inside regular hours
DESIGN_HASH, PREREG_HASH = "design.sha256", "prereg.sha256"
RESEARCH_HEADER = "research only, UNMEASURED hypotheses; not a reason to take or skip a trade"


class StudyRefused(RuntimeError):
    """The study refuses to run: inside regular hours, a missing / changed freeze hash, a mixed segment, a join of
    `mkt.*` to an outcome, a quote after P used as a feature, or a non-positive delay."""


class ScopeNotApproved(RuntimeError):
    """Any Massive fetch: HIS CALL #10 (dry run only, 2026-12-24)."""


# ── guards (§4.9, §4.10) ───────────────────────────────────────────────────────────────────────────────────────────
def refuse_inside_rth(now: datetime) -> None:
    """§4.9 "Run ... outside 09:30–16:00 ET": raises inside a session's regular hours (13:00 close on a half day)."""
    from catalysts.medical.reaction import is_market_day, rth_close_time
    from daytrading.data import ET_RTH_OPEN
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise StudyRefused("an aware `now` is required")
    t = now.astimezone(ET)
    d = t.date()
    if is_market_day(d) and ET_RTH_OPEN <= t.time() < rth_close_time(d):
        raise StudyRefused(f"inside regular hours ({t.strftime('%Y-%m-%d %H:%M')} ET): run after the close")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_freeze(freeze_dir) -> dict:
    """§4.9 "The runner refuses to compute an outcome when a hash is missing or differs". The freeze folder holds
    design.json + design.sha256 and prereg.json + prereg.sha256; each .sha256 must equal the file's own hash."""
    if freeze_dir is None:
        raise StudyRefused("no freeze folder: HOLDOUT has not started (no design / prereg hash)")
    root = Path(freeze_dir)
    out = {}
    for hname in (DESIGN_HASH, PREREG_HASH):
        hp, body = root / hname, root / hname.replace(".sha256", ".json")
        if not hp.is_file() or not body.is_file():
            raise StudyRefused(f"missing {hname} or its file in {root}")
        want = hp.read_text().strip().split()[0] if hp.read_text().strip() else ""
        got = sha256_file(body)
        if want != got:
            raise StudyRefused(f"{hname} differs from {body.name} ({want[:12]} != {got[:12]})")
        out[hname] = got
    return out


def fetch_history(plan: dict, *, fetcher: Callable) -> None:
    """§4.10 "The script has no working fetch path ... The fetcher is an injected argument with no default."
    Refuses BEFORE `fetcher` is called or a request is built: the scope is HIS CALL #10."""
    raise ScopeNotApproved(RC.SCOPE_NOT_APPROVED)


# ── clocks (§4.4a; the latency module's rules) ─────────────────────────────────────────────────────────────────────
def bar_close_et(entry_bar_t) -> Optional[datetime]:
    """`entry_bar_t` → aware ET close of the entry bar. NAIVE = ET, never UTC (`latency.close_of`)."""
    from chart_maps.gajjala import latency as LAT
    if entry_bar_t is None:
        return None
    return LAT.close_of(entry_bar_t)


def published_utc(alert: dict) -> Optional[datetime]:
    """P = `claimed_at` only (UTC). `at` is the pass start and is never publication (§4.4a)."""
    return SS.parse_ts((alert or {}).get("claimed_at"))


def publish_delay_s(alert: dict) -> Optional[float]:
    """`entry_bar_t` → `claimed_at` in seconds; None when either is missing."""
    close = bar_close_et((alert or {}).get("entry_bar_t"))
    pub = published_utc(alert)
    if close is None or pub is None:
        return None
    return (pub - close).total_seconds()


def clock_bucket(t: datetime) -> str:
    """The ET clock hour of a moment: the random-removal stratum beside the date (§4.7; the same-ET-hour placebo
    matching of scripts/gajjala_study.py m1)."""
    return t.astimezone(ET).strftime("%H")


# ── quantiles (numpy linear, as chart_maps/gajjala/latency.py) ─────────────────────────────────────────────────────
def quantiles(vals: Iterable, qs: Sequence[int]) -> dict:
    a = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    if not a:
        return {f"p{q}": None for q in qs}
    return {f"p{q}": float(np.percentile(np.asarray(a), q)) for q in qs}


def fill_delays(delays_s: Iterable) -> Tuple[float, ...]:
    """§4.4: the five fill delays d = the p10 / p25 / p50 / p75 / p90 of an OBSERVED distribution. A delay of 0 or
    less is REFUSED (the feature quote ≤ P and the fill quote ≥ P + d must be different reads)."""
    q = quantiles(delays_s, RC.FILL_DELAY_QUANTILES)
    out = tuple(q[f"p{k}"] for k in RC.FILL_DELAY_QUANTILES)
    if any(v is None for v in out):
        raise StudyRefused("no observed delays: the five fill delays cannot be built")
    for v in out:
        check_delay(v)
    return out


def check_delay(d) -> float:
    if d is None or not isinstance(d, (int, float)) or isinstance(d, bool) or not math.isfinite(d) or d <= 0:
        raise StudyRefused(f"a fill delay must be > 0 s, not {d!r}")
    return float(d)


# ── latency table (§4.4a) ──────────────────────────────────────────────────────────────────────────────────────────
# ONE format, the WP-5 recorder's (`scripts/research_context.py latency` → `latency.jsonl`): every line is
# {"source": <recorder key>, "row": {...the probe's fields...}}. The recorder keys are the probe's `dump()["latency"]`
# keys; the table labels are the collections they come from (the probe's own names). A pinned end-to-end test runs
# probe → recorder → file → this table. An unknown key, a flat row, or a row carrying its own `source` is REFUSED,
# never skipped: a silent skip once produced an empty table and an exit 0.
LAT_SOURCE_OF = {**PROBE.COLL, "lane": PROBE.LANE, "push": PROBE.PUSH_HISTORY}
LAT_SOURCES = tuple(LAT_SOURCE_OF.values())
LAT_LIMITS = (
    "The fills are PAPER market orders from the Gajjala lane; a paper fill time is not a real broker's.",
    "They mix two order paths (hub_claim and the older once-a-minute orders); hub_claim alone is shown beside.",
    "Long waits (the lane holding back) stay in the count, above the p90.",
    "His own reaction time is not recorded anywhere; no row claims to measure it.",
    "Luk has no lane: Luk longs and shorts borrow Gajjala's time to fill, labelled borrowed.",
    "claimed_at is stamped just before the send: a stand-in for published, not proof of delivery.",
)


def _pushed(row: dict) -> str:
    """pushed / shadow / the stored state word (unknown when none). A SHADOW: claim is shadow whatever its state says:
    the shadow sender is never called (chart_maps/gajjala/alerts.py), so it was never pushed."""
    st = str(row.get("state") or "").lower()
    if st == "shadow" or str(row.get("claim") or row.get("_id") or "").startswith(PROBE.SHADOW):
        return "shadow"
    if st == "pushed":
        return "pushed"
    return st or "unknown"


def _luk_group(row: dict) -> Tuple[str, str]:
    """Luk is split by frame AND by pushed / shadow before any quantile (§4.4a). A row without a frame is its own
    group `frame:unknown`, never pooled into 1m or 5m."""
    fr = row.get("frame")
    fr = str(fr) if fr not in (None, "") else "unknown"
    return f"frame:{fr}", _pushed(row)


def is_signal_row(row: dict, strategy: str) -> bool:
    """ONE signal definition for WP-5 and WP-6: `research_context.snapshot.is_signal` on the stored `_id` (the claim).
    Gajjala `GG:` or `SHADOW:GG:` without `#`, never `GGD:` / `GGX:` / `GGS:`; Luk long `LUK:` / `SHADOW:LUK:` without
    `#`; every Luk short row without `#`. A SHADOW claim is the same gate's A+ recorded while the push mode was shadow:
    a signal, labelled shadow (the latency table keeps pushed and shadow apart). Refix 2026-12-24: WP-6 had its own
    `GG:`-only test that dropped SHADOW:GG: rows (WP-5 kept them) and kept `#` rows (WP-5 dropped them)."""
    return SN.is_signal((row or {}).get("_id") or (row or {}).get("claim"), strategy)


def _gg_signal(row: dict) -> bool:
    return is_signal_row(row, "gajjala")


def latency_rows_of(lines: Iterable[dict]) -> List[dict]:
    """Recorder lines → flat rows tagged with their table label (`source` = a LAT_SOURCES value). Refuses an unknown
    recorder key, a line that is not {source, row}, and a row that carries its own `source`."""
    out = []
    for i, ln in enumerate(lines):
        if not isinstance(ln, dict) or set(ln) != {"source", "row"} or not isinstance(ln.get("row"), dict):
            raise StudyRefused(f"latency line {i}: not a recorder line {{source, row}} "
                               f"(keys {sorted(ln) if isinstance(ln, dict) else type(ln).__name__})")
        src = ln["source"]
        if src not in LAT_SOURCE_OF:
            raise StudyRefused(f"latency line {i}: unknown source {src!r} (known: {sorted(LAT_SOURCE_OF)})")
        if "source" in ln["row"]:
            raise StudyRefused(f"latency line {i}: the row carries its own `source`")
        out.append(dict(ln["row"], source=LAT_SOURCE_OF[src]))
    return out


def latency_table(lines: Iterable[dict]) -> List[dict]:
    """The §4.4a table from the recorder's lines (`latency_rows_of`). Returns rows {step, source, group, n, p10, p50,
    p90, basis}. `basis`: measured (stored stamps) or borrowed (Luk time to fill). Never reads `at` as publication;
    Luk frames never pool. Push → device = first `receipts_at` minus `ts`."""
    by: Dict[Tuple[str, str, str], list] = defaultdict(list)
    lane = {}
    alerts_gg = {}
    for r in latency_rows_of(lines):
        src = r.get("source")
        if src == PROBE.COLL["gajjala"]:
            if not _gg_signal(r) or _pushed(r) != "pushed":
                continue
            alerts_gg[str(r.get("_id"))] = r
            by[("publish_delay", src, "GG: pushed")].append(publish_delay_s(r))
        elif src in (PROBE.COLL["luk_long"], PROBE.COLL["luk_short"]):
            fr, ps = _luk_group(r)
            by[("publish_delay", src, f"{fr} {ps}")].append(publish_delay_s(r))
        elif src == PROBE.LANE:
            lane[str(r.get("_id"))] = r
        elif src == PROBE.PUSH_HISTORY:
            ts = SS.parse_ts(r.get("ts"))
            rec = [SS.parse_ts(x) for x in (r.get("receipts_at") or [])]
            rec = [x for x in rec if x is not None]
            if ts is not None and rec:
                by[("push_to_device", src, str(r.get("kind") or "all"))].append((min(rec) - ts).total_seconds())
    for _id, ln in lane.items():
        al = alerts_gg.get(_id)
        fill = SS.parse_ts(ln.get("fill_t"))
        order = SS.parse_ts(ln.get("ordered_at"))
        pub = published_utc(al) if al else None
        path = str(ln.get("order_source") or "tick")
        groups = ("all", path) if path == "hub_claim" else ("all",)
        for grp in groups:
            if pub is not None and order is not None:
                by[("time_to_order", PROBE.LANE, grp)].append((order - pub).total_seconds())
            if pub is not None and fill is not None:
                by[("time_to_fill", PROBE.LANE, grp)].append((fill - pub).total_seconds())
            if order is not None and fill is not None:
                by[("order_to_fill", PROBE.LANE, grp)].append((fill - order).total_seconds())
    out = []
    for (step, src, grp), vals in sorted(by.items()):
        v = [x for x in vals if x is not None]
        q = quantiles(v, RC.LATENCY_REPORT_QUANTILES)
        out.append(dict(step=step, source=src, group=grp, n=len(v), basis="measured", **q))
    ttf = next((x for x in out if x["step"] == "time_to_fill" and x["group"] == "all"), None)
    if ttf is not None:
        for strat in (PROBE.COLL["luk_long"], PROBE.COLL["luk_short"]):
            out.append(dict(ttf, source=strat, group=f"borrowed from {PROBE.LANE}", basis="borrowed"))
    return out


def lane_notionals(lines: Iterable[dict]) -> dict:
    """§4.5 order size Q$: p10 / p50 / p90 of `gajjala_lane.notional` on FILLED lane orders (data, paper; a lane doc
    that never filled is not an order size). p50 is primary. Reads the recorder's lines (`latency_rows_of`)."""
    v = [float(r["notional"]) for r in latency_rows_of(lines) if r["source"] == PROBE.LANE
         and SS.parse_ts(r.get("fill_t")) and isinstance(r.get("notional"), (int, float))
         and not isinstance(r.get("notional"), bool) and r["notional"] > 0]
    q = quantiles(v, RC.ORDER_SIZE_QUANTILES)
    q["n"] = len(v)
    q["primary"] = q[f"p{RC.ORDER_SIZE_PRIMARY_Q}"]
    return q


def measured_time_to_fill(tab: Sequence[dict]) -> Optional[dict]:
    """The lane's measured time to fill over all orders (the §4.4 fill delays come from it); None when absent / n 0."""
    t = next((x for x in tab if x["step"] == "time_to_fill" and x["source"] == PROBE.LANE and x["group"] == "all"
              and x["basis"] == "measured"), None)
    return t if t is not None and t["n"] else None


def check_latency_inputs(tab: Sequence[dict], notionals: Optional[dict] = None) -> None:
    """Refuse, never print an empty result: no step with an observed value, no measured time to fill, or (when the
    order size is asked for) no filled lane order."""
    if not any(x["n"] for x in tab):
        raise StudyRefused("the latency table is empty: no step has an observed value")
    if measured_time_to_fill(tab) is None:
        raise StudyRefused(f"no measured time to fill on {PROBE.LANE}: the fill delays cannot be built")
    if notionals is not None and not notionals["n"]:
        raise StudyRefused(f"no filled {PROBE.LANE} order: the order size Q$ is unknown")


# ── quotes (§3.3; local copy of EQ trading.pounce.pit.quote_at until EQ lands, parity-tested) ──────────────────────
def _aware(t) -> datetime:
    if not isinstance(t, datetime) or t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("an aware datetime is required, got %r" % (t,))
    return t


def quote_at(quotes, t: datetime) -> Optional[dict]:
    """The quote in force at t: the last quote (by quote_t) with quote_t <= t. Quotes without a quote_t are skipped.
    = EQ `trading.pounce.pit.quote_at` (a test pins parity once EQ lands; this copy is then deleted, spec §1.2)."""
    _aware(t)
    best = None
    for q in quotes or []:
        qt = (q or {}).get("quote_t") if isinstance(q, dict) else None
        if qt is None or _aware(qt) > t:
            continue
        if best is None or qt >= best["quote_t"]:
            best = q
    return best


def executable(q: Optional[dict]) -> bool:
    """A real two-sided quote: bid > 0, ask > 0, not crossed, both stamped."""
    if not isinstance(q, dict) or q.get("quote_t") is None:
        return False
    b, a = q.get("bid"), q.get("ask")
    return isinstance(b, (int, float)) and isinstance(a, (int, float)) and b > 0 and a > 0 and a >= b


def feature_quote(quotes, P: datetime) -> Tuple[Optional[dict], Optional[str]]:
    """§3.2 the quote used as a FEATURE: the last quote stamped at or before P. A quote after P is never returned.
    Older than QUOTE_MAX_AGE_SEC at P → stale_quote; crossed → quote_crossed; none → no_quote."""
    q = quote_at(quotes, _aware(P))
    if q is None:
        return None, "no_quote"
    if not executable(q):
        return None, "quote_crossed"
    if (P - q["quote_t"]).total_seconds() > RC.QUOTE_MAX_AGE_SEC:
        return None, "stale_quote"
    return q, None


def assert_feature_before_fill(feature_q: Optional[dict], fill_q: Optional[dict]) -> None:
    """§4.4 "a test asserts feature time < fill time": the two are always different reads."""
    if feature_q is None or fill_q is None:
        return
    if not feature_q["quote_t"] < fill_q["quote_t"]:
        raise StudyRefused("feature quote is not strictly before the fill quote")


def first_quote(quotes, t0: datetime, t1: datetime, ok: Callable = executable) -> Optional[dict]:
    """The first quote with t0 <= quote_t <= t1 that passes `ok`."""
    rows = [q for q in quotes or [] if isinstance(q, dict) and q.get("quote_t") is not None
            and t0 <= q["quote_t"] <= t1 and ok(q)]
    return min(rows, key=lambda q: q["quote_t"]) if rows else None


def mid(q: dict) -> float:
    return (float(q["bid"]) + float(q["ask"])) / 2.0


# ── returns across a split (§4.2) ──────────────────────────────────────────────────────────────────────────────────
def split_return(anchor_close, end_close, splits, anchor_day: date, end_day: date) -> dict:
    """Price return over (anchor_day, end_day] on AS-PRINTED closes. Each split executed inside the window
    (anchor_day < execution_date <= end_day) is applied to the anchor close: anchor × split_from / split_to
    (Massive's fields; a 4-for-1 = from 1, to 4). `splits` None = the split list was not read → the value is kept
    with split "unchecked" (left out of tests)."""
    if not anchor_close or not end_close or anchor_close <= 0 or end_close <= 0:
        return {"value": None, "split": None, "reason": "missing_anchor" if not anchor_close else "missing_end"}
    adj = float(anchor_close)
    applied = []
    if splits is None:
        state = "unchecked"
    else:
        for s in splits:
            ex = SS.as_day(s["execution_date"])
            if anchor_day < ex <= end_day:
                fr, to = float(s["split_from"]), float(s["split_to"])
                if fr <= 0 or to <= 0:
                    return {"value": None, "split": "suspect", "reason": "split_suspect"}
                adj *= fr / to
                applied.append({"execution_date": ex.isoformat(), "split_from": fr, "split_to": to})
        state = "applied" if applied else "none"
    return {"value": float(end_close) / adj - 1.0, "split": state, "applied": applied, "reason": None}


# ── costs (§4.5) ───────────────────────────────────────────────────────────────────────────────────────────────────
def half_spread(q: dict) -> float:
    return (float(q["ask"]) - float(q["bid"])) / 2.0


def depth_slip(hs: float, q_shares: float, displayed_shares: float) -> float:
    """half-spread × max(0, Q / S − 1): an order inside the displayed size pays 0 here."""
    return hs * max(0.0, q_shares / displayed_shares - 1.0)


def volume_slip(bars5: Sequence[dict], q_usd: float) -> Optional[float]:
    """(H5 − L5) × √(Q$ ÷ V5$) over the last five closed 1-minute bars; None when V5$ is 0 or a bar is missing."""
    if len(bars5) < RC.SLIP_VOLUME_BARS:
        return None
    v5 = sum(float(b["c"]) * float(b["v"]) for b in bars5)
    if not v5 > 0:
        return None
    h5 = max(float(b["h"]) for b in bars5)
    l5 = min(float(b["l"]) for b in bars5)
    return (h5 - l5) * math.sqrt(q_usd / v5)


def last_closed_bars(bars_1m: Sequence[dict], t: datetime, n: int = RC.SLIP_VOLUME_BARS) -> List[dict]:
    """The last `n` 1-minute bars CLOSED by t (start + 1 min <= t), oldest first."""
    closed = [b for b in bars_1m if b["t"] + timedelta(minutes=1) <= t]
    closed.sort(key=lambda b: b["t"])
    return closed[-n:]


def side_cost(q: dict, *, buy: bool, q_usd: Optional[float], bars5: Sequence[dict],
              size_unit: Optional[str]) -> dict:
    """Slippage per share for one side at its own quote (the half-spread is already in the ask / bid fill, counted
    once). -> {slip, half_spread, depth, volume, reason}. Missing quote, size, unit, order size or V5$ → slip None,
    reason cost_unknown: NEVER 0, never filled in from 5 bps."""
    unknown = {"slip": None, "half_spread": None, "depth": None, "volume": None, "reason": "cost_unknown"}
    if not executable(q) or q_usd is None or not q_usd > 0 or size_unit not in SIZE_UNITS:
        return unknown
    disp = q.get("ask_size") if buy else q.get("bid_size")
    if not isinstance(disp, (int, float)) or isinstance(disp, bool) or not disp > 0:
        return unknown
    px = float(q["ask"] if buy else q["bid"])
    hs = half_spread(q)
    dep = depth_slip(hs, q_usd / px, float(disp) * SIZE_UNITS[size_unit])
    vol = volume_slip(bars5, q_usd)
    if vol is None:
        return unknown
    slip = max(RC.SLIP_DEPTH_MULT * dep, RC.SLIP_VOLUME_MULT * vol)
    return {"slip": slip, "half_spread": hs, "depth": dep, "volume": vol, "reason": None}


def fees_per_share(px: float, *, sell: bool) -> float:
    """Commission each side; SEC Section 31 + FINRA TAF on the sell side (scalping/costs.py, imported)."""
    from scalping import costs as K
    fee = K.COMMISSION_PER_SHARE
    if sell:
        fee += px * K.SEC_FEE_PCT_SELL / 100.0 + K.FINRA_TAF_PER_SHARE_SELL
    return fee


def borrow_per_share(px: float, annual_pct: Optional[float], days_held: int) -> Optional[float]:
    """The `ibkr_borrow` annual fee % in force, per calendar day held (short_interest/borrow.py BR_DAYS_PER_YEAR).
    An intraday hold is charged one day (MINE, conservative). No rate → None (borrow_unknown, never zero)."""
    from short_interest.borrow import BR_DAYS_PER_YEAR
    if annual_pct is None or not isinstance(annual_pct, (int, float)) or annual_pct < 0:
        return None
    return px * annual_pct / 100.0 * max(1, int(days_held)) / BR_DAYS_PER_YEAR


# ── trade model (§4.4) ─────────────────────────────────────────────────────────────────────────────────────────────
def risk_state(side: str, trigger, stop) -> Tuple[Optional[float], Optional[str]]:
    """§3.2 risk_ps: long trigger − stop, short stop − trigger. 0 → zero_risk; negative → invalid_stop."""
    if trigger is None or stop is None:
        return None, "invalid_stop"
    r = (float(trigger) - float(stop)) if side == "long" else (float(stop) - float(trigger))
    if abs(r) < 1e-12:
        return None, "zero_risk"
    if r < 0:
        return None, "invalid_stop"
    return r, None


PRICE_EPS = 1e-9                                              # float noise only, never a price tolerance


def _crossed_stop(side: str, stop: float) -> Callable:
    if side == "long":
        return lambda q: executable(q) and float(q["bid"]) <= stop + PRICE_EPS
    return lambda q: executable(q) and float(q["ask"]) >= stop - PRICE_EPS


def _hit_target(side: str, target: float) -> Callable:
    if side == "long":
        return lambda q: executable(q) and float(q["bid"]) >= target - PRICE_EPS
    return lambda q: executable(q) and float(q["ask"]) <= target + PRICE_EPS


def _exit_event(sig: dict, entry_px: float, bars_1m: Sequence[dict], fill_t: datetime, session_end: datetime,
                exit_times: Sequence[datetime]) -> Tuple[str, datetime, Optional[Callable]]:
    """The first exit event after the fill, on 1-minute bars starting at the first whole minute after the fill.
    Stop and a favourable extreme in the same minute → the STOP (as gajjala/ledger.py _walk). Gajjala: stop, +1R
    (LEDGER_R_MULT) or the session end; Luk: stop or an injected 9-EMA-close time (luk/ledger.py)."""
    side, stop = sig["side"], float(sig["stop"])
    risk = (entry_px - stop) if side == "long" else (stop - entry_px)
    target = None
    if sig.get("exit_rule", "gajjala") == "gajjala":
        target = entry_px + RC.LEDGER_R_MULT * risk if side == "long" else entry_px - RC.LEDGER_R_MULT * risk
    start = (fill_t.replace(second=0, microsecond=0) + timedelta(minutes=1))
    ext = sorted(t for t in exit_times or [] if t > fill_t)
    for b in sorted(bars_1m, key=lambda b: b["t"]):
        if b["t"] < start or b["t"] >= session_end:
            continue
        if ext and ext[0] <= b["t"]:
            return "rule_exit", ext[0], None
        lo, hi = float(b["l"]), float(b["h"])
        stop_hit = lo <= stop + PRICE_EPS if side == "long" else hi >= stop - PRICE_EPS
        if stop_hit:
            return "stop", b["t"], _crossed_stop(side, stop)
        if target is not None and (hi >= target - PRICE_EPS if side == "long" else lo <= target + PRICE_EPS):
            return "target", b["t"], _hit_target(side, target)
    if ext and ext[0] < session_end:
        return "rule_exit", ext[0], None
    return "session_end", session_end, None


def fill_one(sig: dict, quotes, bars_1m, d: float, *, session_end: datetime, q_usd: Optional[float],
             size_unit: Optional[str], borrow_annual_pct: Optional[float] = None,
             exit_times: Sequence[datetime] = (), fixed_bps: Optional[float] = None,
             half_spread_only: bool = False) -> dict:
    """One simulated fill at delay d. Entry: the first real ask (long) / bid (short) at or after P + d, waiting at most
    FILL_QUOTE_WAIT_SEC. Exit fills at the first executable quote of the exit event, never at the stop. Gross =
    midpoint to midpoint; net = real ask / bid ± slippage − fees − borrow. Risk from each one's OWN fill to the stop;
    also R on the planned risk. A SIMULATED fill, never written into a snapshot row or a ledger."""
    check_delay(d)
    side, P = sig["side"], _aware(sig["P"])
    risk_ps, rr = risk_state(side, sig.get("trigger"), sig.get("stop"))
    if rr:
        return {"filled": False, "miss": rr}
    stop = float(sig["stop"])
    t0 = P + timedelta(seconds=d)
    if t0 >= session_end:
        return {"filled": False, "miss": "window_closed"}
    eq = first_quote(quotes, t0, min(t0 + timedelta(seconds=RC.FILL_QUOTE_WAIT_SEC), session_end))
    if eq is None:
        return {"filled": False, "miss": "no_quote"}
    if first_quote(quotes, P, eq["quote_t"], _crossed_stop(side, stop)) is not None:
        return {"filled": False, "miss": "stop_first"}
    buy_in = side == "long"
    e_px = float(eq["ask"] if buy_in else eq["bid"])
    e_mid = mid(eq)
    own_risk = (e_px - stop) if buy_in else (stop - e_px)
    mid_risk = (e_mid - stop) if buy_in else (stop - e_mid)
    if own_risk <= 0 or mid_risk <= 0:
        return {"filled": False, "miss": "stop_first"}
    kind, ev_t, cond = _exit_event(sig, e_px, bars_1m, eq["quote_t"], session_end, exit_times)
    if kind == "session_end":
        xq = quote_at(quotes, session_end)
        xq = xq if executable(xq) and xq["quote_t"] > eq["quote_t"] else None
    else:
        minute_end = ev_t + timedelta(minutes=1)
        xq = first_quote(quotes, ev_t, minute_end, cond) if cond else None
        if xq is None:
            xq = first_quote(quotes, ev_t if not cond else minute_end, session_end + timedelta(days=30))
    if xq is None:
        return {"filled": False, "miss": "no_quote"}
    x_px = float(xq["bid"] if buy_in else xq["ask"])
    x_mid = mid(xq)
    sgn = 1.0 if buy_in else -1.0
    gross_r = sgn * (x_mid - e_mid) / mid_risk
    out = {"filled": True, "miss": None, "exit": kind, "entry_t": eq["quote_t"], "exit_t": xq["quote_t"],
           "entry_px": e_px, "exit_px": x_px, "gross_r": gross_r, "net_r": None, "net_reason": None,
           "planned_r_gross": sgn * (x_mid - e_mid) / risk_ps, "cost_r": None}
    if fixed_bps is not None:                      # sensitivity row (1): 5 bps per side beyond the real spread
        e_slip, x_slip = e_px * fixed_bps / 1e4, x_px * fixed_bps / 1e4
    elif half_spread_only:                         # sensitivity row (2): half-spread only (already in ask / bid)
        e_slip = x_slip = 0.0
    else:
        ec = side_cost(eq, buy=buy_in, q_usd=q_usd, bars5=last_closed_bars(bars_1m, eq["quote_t"]),
                       size_unit=size_unit)
        xc = side_cost(xq, buy=not buy_in, q_usd=q_usd, bars5=last_closed_bars(bars_1m, xq["quote_t"]),
                       size_unit=size_unit)
        if ec["slip"] is None or xc["slip"] is None:
            out["net_reason"] = "cost_unknown"
            return out
        e_slip, x_slip = ec["slip"], xc["slip"]
    fees = fees_per_share(e_px, sell=not buy_in) + fees_per_share(x_px, sell=buy_in)
    borrow = 0.0
    if not buy_in:
        days = (xq["quote_t"].astimezone(ET).date() - eq["quote_t"].astimezone(ET).date()).days
        borrow = borrow_per_share(e_px, borrow_annual_pct, days)
        if borrow is None:
            out["net_reason"] = "borrow_unknown"
            return out
    pnl = sgn * (x_px - e_px) - e_slip - x_slip - fees - borrow
    out["net_r"] = pnl / own_risk
    out["planned_r_net"] = pnl / risk_ps
    out["cost_r"] = gross_r - out["net_r"]
    return out


def simulate(sig: dict, quotes, bars_1m, delays: Sequence[float], **kw) -> dict:
    """§4.4: the trade filled at each of the five delays; its R = the mean over the delays that filled. A delay with
    no fill is counted as missed and enters no mean; "not filled" only when all five miss. Net is known only when
    every filled delay's net is known (else its reason: cost_unknown / borrow_unknown)."""
    legs = [fill_one(sig, quotes, bars_1m, d, **kw) for d in delays]
    filled = [x for x in legs if x["filled"]]
    misses = Counter(x["miss"] for x in legs if not x["filled"])
    if not filled:
        miss = sorted(misses, key=lambda k: (-misses[k], MISS_KINDS.index(k)))[0]
        return {"filled": False, "miss": miss, "misses": dict(misses), "gross_r": None, "net_r": None,
                "net_reason": None, "legs": legs}
    net_reasons = [x["net_reason"] for x in filled if x["net_r"] is None]
    net = None if net_reasons else float(np.mean([x["net_r"] for x in filled]))
    return {"filled": True, "miss": None, "misses": dict(misses), "n_filled": len(filled),
            "gross_r": float(np.mean([x["gross_r"] for x in filled])), "net_r": net,
            "net_reason": (sorted(set(net_reasons))[0] if net_reasons else None), "legs": legs}


def sensitivity_rows(sig: dict, quotes, bars_1m, delays: Sequence[float], hub_delays: Optional[Sequence[float]],
                     **kw) -> List[dict]:
    """§4.5 rows beside the primary, NEVER a verdict word: (1) the old fixed P + 30 s and 5 bps per side as ONE row;
    (2) observed latency, half-spread only; (3) hub_claim delays only (None when there are none)."""
    rows = []
    one = simulate(sig, quotes, bars_1m, (RC.SENS_FIXED_DELAY_SEC,), fixed_bps=RC.SENS_FIXED_BPS_PER_SIDE, **kw)
    rows.append({"row": "fixed 30 s / 5 bps per side (old assumption)", "gross_r": one["gross_r"],
                 "net_r": one["net_r"], "filled": one["filled"]})
    two = simulate(sig, quotes, bars_1m, delays, half_spread_only=True, **kw)
    rows.append({"row": "observed latency, half-spread only", "gross_r": two["gross_r"], "net_r": two["net_r"],
                 "filled": two["filled"]})
    if hub_delays:
        three = simulate(sig, quotes, bars_1m, hub_delays, **kw)
        rows.append({"row": "hub_claim delays only", "gross_r": three["gross_r"], "net_r": three["net_r"],
                     "filled": three["filled"]})
    return rows


def modeled_publication(bar_close: datetime, publish_delays: Sequence[float], fill_delay_s: Sequence[float]) -> list:
    """§4.4 OLDER has no stored P: bar close + the five publish-delay quantiles of that strategy, crossed with the
    five fill delays (25 cells), labelled `modeled`."""
    pub = fill_delays(publish_delays)
    fd = [check_delay(x) for x in fill_delay_s]
    return [{"P": bar_close + timedelta(seconds=p), "d": d, "basis": "modeled"} for p in pub for d in fd]


# ── features, cuts, coverage (§4.3) ────────────────────────────────────────────────────────────────────────────────
def refuse_mkt_join(field_name: str) -> None:
    """§2.3 / C6: `mkt.*` is never joined to an outcome until the shadow day tags' 30-week read is done."""
    if str(field_name).startswith("mkt."):
        raise StudyRefused(f"{field_name}: mkt.* is never joined to an outcome (shadow day tags read pending)")


def feature_of(row: dict, name: str) -> Tuple[object, Optional[str]]:
    """(value, reason) of field `name` in a snapshot row, wherever its block keeps it: a key equal to the name, or
    any field object whose `def` is `<name>@...`. Not found → (None, "not_covered")."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            d = o.get("def")
            if isinstance(d, str) and d.split("@", 1)[0] == name and "value" in o:
                found.append(o)
                return
            for k, v in o.items():
                if k == name and isinstance(v, dict) and "value" in v:
                    found.append(v)
                    continue
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(row)
    if not found:
        return None, "not_covered"
    f = found[0]
    return f.get("value"), (f.get("reason") if f.get("value") is None else None)


STRATEGY_OF_COHORT = {"gajjala_long": "gajjala", "luk_long": "luk_long", "luk_short": "luk_short"}   # RC.TESTS keys
LIVE_BREAK_ON = {"gajjala": BR.BODY}                          # §2.6: Gajjala's live rule = the body-close break


def _row_day(r: dict) -> Optional[date]:
    d = r.get("date") or r.get("D")
    try:
        return date.fromisoformat(str(d)[:10]) if d else None
    except ValueError:
        return None


def live_segment(rows: Sequence[dict], strategy: str) -> str:
    """§2.6 the rule segment in force for one strategy = the `rule_segment` of its latest-dated row. Gajjala: only
    rows with `break_on == "body_close"` count, so its live segment is never `pre_body_close`. Luk has no `break_on`
    switch: `snapshot.row` gives every Luk row `pre_body_close`, and that is its live segment. A row of another
    strategy, a row without a segment or a date, or two segments on the latest day → refused."""
    strat = STRATEGY_OF_COHORT.get(strategy, strategy)
    if strat not in PROBE.COLL:
        raise StudyRefused(f"unknown strategy {strategy!r}")
    want = LIVE_BREAK_ON.get(strat)
    cand = []
    for r in rows:
        if r.get("strategy") not in (None, strat):
            raise StudyRefused(f"a {r.get('strategy')!r} row in a {strat} cut: strategies never pool")
        if want is not None and r.get(BR.STAMP_KEY) != want:
            continue
        seg, d = r.get("rule_segment"), _row_day(r)
        if not isinstance(seg, str) or not seg or d is None:
            raise StudyRefused("a row without a rule_segment or a date cannot be placed in a segment")
        cand.append((d, seg))
    if not cand:
        raise StudyRefused(f"no {strat} row of the live rule (break_on {want!r}): the cut waits")
    last = max(d for d, _ in cand)
    segs = {seg for d, seg in cand if d == last}
    if len(segs) != 1:
        raise StudyRefused(f"two rule segments on {last}: {sorted(segs)}; never pooled, never guessed")
    seg = next(iter(segs))
    if want is not None and seg == RC.SEGMENT_PRE_BODY_CLOSE:
        raise StudyRefused(f"{strat}: a body-close row labelled {seg!r}")
    return seg


def median_cut(rows: Sequence[dict], strategy: str) -> float:
    """§4.3 a numeric field is cut at its median over the strategy's LIVE-RULE rows only (Gajjala: body-close rows of
    the live segment; Luk: its live segment), from the feature alone (no outcome read), at least CUT_MIN_ROWS rows,
    else the freeze waits."""
    seg = live_segment(rows, strategy)
    want = LIVE_BREAK_ON.get(STRATEGY_OF_COHORT.get(strategy, strategy))
    vals = [r["value"] for r in rows if r.get("rule_segment") == seg
            and (want is None or r.get(BR.STAMP_KEY) == want)
            and isinstance(r.get("value"), (int, float)) and not isinstance(r.get("value"), bool)
            and math.isfinite(r["value"])]
    if len(vals) < RC.CUT_MIN_ROWS:
        raise StudyRefused(f"only {len(vals)} live-rule rows in segment {seg} (< {RC.CUT_MIN_ROWS}): the cut waits")
    return float(np.median(vals))


def arm_of(value, keep, cut: Optional[float]) -> str:
    """kept / dropped / unknown for one row. keep low: value <= cut kept; keep high: value >= cut kept; keep True: a
    True flag kept, False dropped. None = unknown, never dropped."""
    if value is None:
        return "unknown"
    if keep is True:
        if not isinstance(value, bool):
            raise StudyRefused("a flag test needs a true / false / null value")
        return "kept" if value else "dropped"
    if cut is None or isinstance(value, bool):
        raise StudyRefused("a numeric test needs a frozen cut and a number")
    if keep == "low":
        return "kept" if value <= cut else "dropped"
    if keep == "high":
        return "kept" if value >= cut else "dropped"
    raise StudyRefused(f"unknown keep direction {keep!r}")


def coverage_rule(rows: Sequence[dict], keep, cut: Optional[float], test_key: str = "") -> dict:
    """§4.3 applied before the freeze with NO outcome shown: drop a test when its smaller arm is under
    COVERAGE_MIN_ARM or its null rate over COVERAGE_MAX_NULL."""
    sep = SEPARATE_CELL.get(test_key, ())
    arms = Counter()
    for r in rows:
        if r.get("value") is None and r.get("reason") in sep:
            arms["separate"] += 1
            continue
        arms[arm_of(r.get("value"), keep, cut)] += 1
    n = arms["kept"] + arms["dropped"] + arms["unknown"]
    known = arms["kept"] + arms["dropped"]
    null_rate = arms["unknown"] / n if n else None
    small = min(arms["kept"], arms["dropped"]) / known if known else None
    ok = bool(n) and small is not None and small >= RC.COVERAGE_MIN_ARM and null_rate <= RC.COVERAGE_MAX_NULL
    return {"n": n, "kept": arms["kept"], "dropped": arms["dropped"], "unknown": arms["unknown"],
            "separate": arms["separate"], "null_rate": null_rate, "smaller_arm": small, "registered": ok}


def assert_one_segment(rows: Sequence[dict]) -> str:
    """§2.6 segments are never pooled: every row of one read must carry the same `rule_segment`."""
    segs = {r.get("rule_segment") for r in rows}
    if len(segs) != 1 or None in segs:
        raise StudyRefused(f"rule segments never pool: {sorted(str(s) for s in segs)}")
    return next(iter(segs))


# ── statistics (§4.7, §4.8) ────────────────────────────────────────────────────────────────────────────────────────
def holm(pvals: Dict[str, Optional[float]], alpha: float) -> Dict[str, bool]:
    """Holm step-down inside one cohort. None p (not registered / not computed) never passes and is not a step."""
    items = sorted(((p, k) for k, p in pvals.items() if p is not None))
    out = {k: False for k in pvals}
    m = len(items)
    for i, (p, k) in enumerate(items):
        if p <= alpha / (m - i):
            out[k] = True
        else:
            break
    return out


def holm_first_step(n_tests: int) -> float:
    return COHORT_ALPHA / max(1, int(n_tests))


def _z(p: float) -> float:
    return NormalDist().inv_cdf(p)


def power_per_arm(sigma: float, delta: float, alpha_step: float, power: float = RC.POWER,
                  inflation: float = RC.CLUSTER_INFLATION_GUESS) -> float:
    """§4.8 per-arm n for a two-sided gap `delta` at `alpha_step`, `power`, with the clustering inflation."""
    zz = _z(1 - alpha_step / 2) + _z(power)
    return 2.0 * (zz * sigma / delta) ** 2 * inflation


def smallest_visible_gap(sigma: float, n_per_arm: float, alpha_step: float, power: float = RC.POWER,
                         inflation: float = RC.CLUSTER_INFLATION_GUESS) -> Optional[float]:
    if not n_per_arm or n_per_arm <= 0:
        return None
    zz = _z(1 - alpha_step / 2) + _z(power)
    return zz * sigma * math.sqrt(2.0 * inflation / n_per_arm)


def cohort_gate(sigma: float, n_per_arm_expected: float, n_tests: int) -> dict:
    """§4.8 "If [the smallest visible gap] is over RECORDING_ONLY_GAP_R for a cohort, the cohort is recording only:
    no test, no verdict." A status, never a verdict word."""
    gap = smallest_visible_gap(sigma, n_per_arm_expected, holm_first_step(n_tests))
    rec = gap is None or gap > RC.RECORDING_ONLY_GAP_R
    return {"smallest_gap_r": gap, "recording_only": rec, "alpha_first_step": holm_first_step(n_tests),
            "status": "recording_only" if rec else "registered"}


def random_removal_p(rows: Sequence[dict], arms: Sequence[str], *, draws: int = RC.RANDOM_REMOVALS,
                     seed: int = 20261224, value: str = "gross_r") -> dict:
    """§4.7 p = share of `draws` random removals (same date and clock bucket, the same count removed there) whose
    statistic is at least as far from the removals' mean as the real one, two-sided, with the +1 correction.
    Statistic = mean R kept − mean R dropped. Strata where nothing can vary are counted."""
    vals = np.asarray([float(r[value]) for r in rows])
    is_drop = np.asarray([a == "dropped" for a in arms])
    obs = float(vals[~is_drop].mean() - vals[is_drop].mean())
    strata = defaultdict(list)
    for i, r in enumerate(rows):
        strata[(r["date"], r["bucket"])].append(i)
    rng = np.random.default_rng(seed)
    drop_sum = np.zeros(draws)
    frozen = 0
    fixed_drop = 0.0
    n_drop = int(is_drop.sum())
    for idx in strata.values():
        idx = np.asarray(idx)
        k = int(is_drop[idx].sum())
        if k == 0 or k == len(idx):
            frozen += 1
            fixed_drop += float(vals[idx].sum()) if k else 0.0
            continue
        u = rng.random((draws, len(idx)))
        pick = np.argsort(u, axis=1)[:, :k]
        drop_sum += vals[idx][pick].sum(axis=1)
    drop_sum += fixed_drop
    total, n = float(vals.sum()), len(vals)
    stat = (total - drop_sum) / (n - n_drop) - drop_sum / n_drop
    centre = float(stat.mean())
    far = int((np.abs(stat - centre) >= abs(obs - centre) - 1e-12).sum())
    return {"stat": obs, "p": (far + 1) / (draws + 1), "draws": draws, "strata": len(strata),
            "frozen_strata": frozen}


def _mean(v):
    return float(np.mean(v)) if len(v) else None


def _ci_pair(kv, kd, ks, dv, dd, ds) -> Tuple[Optional[list], Optional[list]]:
    return cluster_delta_ci(kv, kd, dv, dd), cluster_delta_ci(kv, ks, dv, ds)


def _diff(rows_k, rows_d, key):
    a = [r[key] for r in rows_k if r.get(key) is not None]
    b = [r[key] for r in rows_d if r.get(key) is not None]
    return (_mean(a) - _mean(b)) if a and b else None


def _without_top(rows_k, rows_d, key: str, sign: float, by: str) -> Optional[float]:
    """The statistic without the CONCENTRATION_TOP_N names (or dates) that push it most in its own direction."""
    contrib = defaultdict(float)
    nk, nd = max(1, len(rows_k)), max(1, len(rows_d))
    for r in rows_k:
        contrib[r[by]] += r[key] / nk
    for r in rows_d:
        contrib[r[by]] -= r[key] / nd
    top = set(sorted(contrib, key=lambda s: -sign * contrib[s])[:RC.CONCENTRATION_TOP_N])
    return _diff([r for r in rows_k if r[by] not in top], [r for r in rows_d if r[by] not in top], key)


def _sep(ci_a, ci_b) -> int:
    """+1 when both intervals sit above 0, −1 when both below, else 0."""
    if ci_a is None or ci_b is None:
        return 0
    if ci_a[0] > 0 and ci_b[0] > 0:
        return 1
    if ci_a[1] < 0 and ci_b[1] < 0:
        return -1
    return 0


def read_test(rows: Sequence[dict], test: Tuple[str, str, object], *, cut: Optional[float], window: str,
              target_per_arm: Optional[float], draws: int = RC.RANDOM_REMOVALS) -> dict:
    """One pre-registered test on study rows. A row: event_id, symbol, date, bucket, rule_segment, value, reason,
    filled, miss, gross_r (midpoint gross R), net_r (None when cost / borrow unknown), price.
    Refuses a mixed segment and any `mkt.*` field. Returns the read WITHOUT a verdict word (see `cohort_verdicts`)."""
    key, field_name, keep = test
    refuse_mkt_join(field_name)
    if window not in WINDOWS:
        raise StudyRefused(f"unknown window {window!r}")
    seg = assert_one_segment(rows)
    sep = SEPARATE_CELL.get(key, ())
    cells: Dict[str, list] = {"kept": [], "dropped": [], "unknown": [], "separate": []}
    for r in rows:
        if r.get("value") is None and r.get("reason") in sep:
            cells["separate"].append(r)
        else:
            cells[arm_of(r.get("value"), keep, cut)].append(r)
    fk, fd, fu = ([r for r in cells[a] if r.get("filled") and r.get("gross_r") is not None]
                  for a in ("kept", "dropped", "unknown"))
    out = {"test": key, "field": field_name, "keep": keep, "cut": cut, "window": window, "rule_segment": seg,
           "n": {a: len(v) for a, v in cells.items()}, "n_filled": {"kept": len(fk), "dropped": len(fd),
                                                                     "unknown": len(fu)},
           "gross": {"kept": _mean([r["gross_r"] for r in fk]), "dropped": _mean([r["gross_r"] for r in fd]),
                     "unknown": _mean([r["gross_r"] for r in fu])},
           "stat": None, "p": None, "ci_date": None, "ci_symbol": None, "net_diff": None, "net_ci_date": None,
           "net_ci_symbol": None, "without_top_names": None, "without_top_dates": None,
           "unknown_as_dropped": None, "pays_ci": None, "target_per_arm": target_per_arm}
    if not fk or not fd:
        return out
    both = fk + fd
    arms = ["kept"] * len(fk) + ["dropped"] * len(fd)
    rr = random_removal_p(both, arms, draws=draws)
    out.update(stat=rr["stat"], p=rr["p"], frozen_strata=rr["frozen_strata"], strata=rr["strata"])
    out["ci_date"], out["ci_symbol"] = _ci_pair([r["gross_r"] for r in fk], [r["date"] for r in fk],
                                                [r["symbol"] for r in fk], [r["gross_r"] for r in fd],
                                                [r["date"] for r in fd], [r["symbol"] for r in fd])
    nk = [r for r in fk if r.get("net_r") is not None]
    nd = [r for r in fd if r.get("net_r") is not None]
    out["n_net_unknown"] = (len(fk) - len(nk)) + (len(fd) - len(nd))
    if nk and nd:
        out["net_diff"] = _diff(nk, nd, "net_r")
        out["net_ci_date"], out["net_ci_symbol"] = _ci_pair(
            [r["net_r"] for r in nk], [r["date"] for r in nk], [r["symbol"] for r in nk],
            [r["net_r"] for r in nd], [r["date"] for r in nd], [r["symbol"] for r in nd])
    if nk:
        out["pays_ci"] = [cluster_ci([r["net_r"] for r in nk], [r["date"] for r in nk]),
                          cluster_ci([r["net_r"] for r in nk], [r["symbol"] for r in nk])]
    sign = 1.0 if rr["stat"] >= 0 else -1.0
    out["without_top_names"] = _without_top(fk, fd, "gross_r", sign, "symbol")
    out["without_top_dates"] = _without_top(fk, fd, "gross_r", sign, "date")
    out["unknown_as_dropped"] = _diff(fk, fd + fu, "gross_r")
    out["trim_mean"] = {"kept": trim_mean([r["gross_r"] for r in fk]), "dropped": trim_mean([r["gross_r"] for r in fd])}
    return out


def size_met(read: dict) -> bool:
    t = read.get("target_per_arm")
    nf = read["n_filled"]
    return (t is not None and nf["kept"] >= t and nf["dropped"] >= t
            and read.get("ci_date") is not None and read.get("ci_symbol") is not None)


def verdict_word(read: dict, holm_pass: bool) -> Optional[str]:
    """§4.7. Only HOLDOUT gets a word; else None (descriptive). TOO SMALL under the size target; EDGE needs Holm, both
    gross intervals above 0, net difference above 0, the same sign without the top names; INVERTED is its mirror;
    COST EFFECT = net separates, gross does not; otherwise NULL."""
    if read.get("window") != VERDICT_WINDOW:
        return None
    if not size_met(read):
        return "TOO SMALL"
    g = _sep(read["ci_date"], read["ci_symbol"])
    n = _sep(read.get("net_ci_date"), read.get("net_ci_symbol"))
    wt = read.get("without_top_names")
    nd = read.get("net_diff")
    if holm_pass and g == 1 and nd is not None and nd > 0 and wt is not None and wt > 0:
        return "EDGE"
    if holm_pass and g == -1 and nd is not None and nd < 0 and wt is not None and wt < 0:
        return "INVERTED"
    if g == 0 and n != 0:
        return "COST EFFECT"
    return "NULL"


def pays_word(read: dict) -> Optional[str]:
    """§4.7 PAYS is separate: the kept trades' own net interval above 0 on both clusterings. HOLDOUT only."""
    if read.get("window") != VERDICT_WINDOW or not read.get("pays_ci"):
        return None
    a, b = read["pays_ci"]
    return "PAYS" if a is not None and b is not None and a[0] > 0 and b[0] > 0 else None


def cohort_verdicts(reads: Dict[str, dict], gate: dict) -> Dict[str, dict]:
    """Holm inside the cohort, then the words. A recording-only cohort gets no test and no verdict."""
    out = {}
    if gate.get("recording_only"):
        for k, r in reads.items():
            out[k] = dict(r, verdict=None, pays=None, status="recording_only")
        return out
    m = len(reads)
    passes = holm({k: r.get("p") for k, r in reads.items()}, COHORT_ALPHA)
    for k, r in reads.items():
        out[k] = dict(r, holm_pass=passes[k], holm_m=m, verdict=verdict_word(r, passes[k]), pays=pays_word(r),
                      status="registered")
    return out


# ── funnel (§4.6 #1) ───────────────────────────────────────────────────────────────────────────────────────────────
def funnel(rows: Sequence[dict], test: Tuple[str, str, object], cut: Optional[float]) -> dict:
    """signals → field known / unknown (+ separate cell) → kept / dropped → filled / each missed kind. Raises when a
    sum does not close or a miss kind is not one of MISS_KINDS (counted, never dropped)."""
    key, _f, keep = test
    sep = SEPARATE_CELL.get(key, ())
    f = {"signals": len(rows), "separate": 0, "unknown": 0, "kept": 0, "dropped": 0,
         "filled": Counter(), "missed": defaultdict(Counter)}
    for r in rows:
        if r.get("value") is None and r.get("reason") in sep:
            arm = "separate"
        else:
            arm = arm_of(r.get("value"), keep, cut)
        f[arm] += 1
        if r.get("filled"):
            f["filled"][arm] += 1
        else:
            m = r.get("miss")
            if m not in MISS_KINDS:
                raise StudyRefused(f"miss kind {m!r} is not counted (never drop a signal)")
            f["missed"][arm][m] += 1
    if f["separate"] + f["unknown"] + f["kept"] + f["dropped"] != f["signals"]:
        raise StudyRefused("funnel does not close: arms")
    for arm in ("separate", "unknown", "kept", "dropped"):
        if f["filled"][arm] + sum(f["missed"][arm].values()) != f[arm]:
            raise StudyRefused(f"funnel does not close: {arm}")
    f["filled"] = dict(f["filled"])
    f["missed"] = {a: dict(c) for a, c in f["missed"].items()}
    f["closes"] = True
    return f


def regime_counts(rows: Sequence[dict], regime_key: str = "mkt.regime") -> dict:
    """§4.6 "Index regime: signal counts only, no R" until the shadow day tags' 30-week read is done."""
    return {"by_regime": dict(Counter(str(r.get(regime_key)) for r in rows)), "note": "counts only, no R"}


# ── rendering ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x, nd=3):
    if x is None:
        return "—"
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(_f(v, nd) for v in x) + "]"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def render_read(r: dict) -> str:
    lines = [f"{r['test']} {r['field']} keep {r['keep']} — window {r['window']}, segment {r['rule_segment']}"]
    n, g = r["n"], r["gross"]
    lines.append(f"  n kept {n['kept']} · dropped {n['dropped']} · unknown {n['unknown']} · separate {n['separate']}")
    lines.append(f"  gross mean R kept {_f(g['kept'])} · dropped {_f(g['dropped'])} · unknown {_f(g['unknown'])}")
    lines.append(f"  kept − dropped {_f(r.get('stat'))} · p {_f(r.get('p'), 4)} · CI date {_f(r.get('ci_date'))} "
                 f"· CI symbol {_f(r.get('ci_symbol'))}")
    lines.append(f"  unknown counted as dropped: kept − rest {_f(r.get('unknown_as_dropped'))}")
    lines.append(f"  net kept − dropped {_f(r.get('net_diff'))} · net CI {_f(r.get('net_ci_date'))} / "
                 f"{_f(r.get('net_ci_symbol'))} · net unknown {r.get('n_net_unknown', 0)}")
    lines.append(f"  without top {RC.CONCENTRATION_TOP_N} names {_f(r.get('without_top_names'))} · dates "
                 f"{_f(r.get('without_top_dates'))}")
    if r.get("window") == VERDICT_WINDOW and r.get("status") == "registered":
        lines.append(f"  verdict: {r.get('verdict')}" + (f" · {r['pays']}" if r.get("pays") else ""))
    elif r.get("status") == "recording_only":
        lines.append("  recording only: no test (smallest visible gap over the line)")
    else:
        lines.append(f"  descriptive ({r['window']}): no verdict word")
    return "\n".join(lines)


def render_sensitivity(rows: Sequence[dict]) -> str:
    return "\n".join(f"  {x['row']}: gross {_f(x['gross_r'])} · net {_f(x['net_r'])}" for x in rows)


def render_latency(tab: Sequence[dict]) -> str:
    out = ["Observed latency (§4.4a) — a timing, not a result. p10 / p50 / p90 (n)"]
    for t in tab:
        out.append(f"  {t['step']:<15} {t['source']:<17} {t['group']:<28} "
                   f"{_f(t['p10'], 1)} / {_f(t['p50'], 1)} / {_f(t['p90'], 1)} ({t['n']}) [{t['basis']}]")
    out.append("Limits:")
    out.extend(f"  - {x}" for x in LAT_LIMITS)
    return "\n".join(out)


# ── dry run (§4.10) ────────────────────────────────────────────────────────────────────────────────────────────────
STRATEGY_OF_SOURCE = {coll: strat for strat, coll in PROBE.COLL.items()}


def load_jsonl(p, *, must_exist: bool = False) -> List[dict]:
    out = []
    path = Path(p)
    if not path.is_file():
        if must_exist:
            raise StudyRefused(f"{p}: no such file")
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def signals_from_rows(rows: Iterable[dict]) -> List[dict]:
    """Dumped alert rows → signals {strategy, symbol, D, P, bar_close, shadow}. A row is a signal only under the ONE
    shared definition (`is_signal_row` = `research_context.snapshot.is_signal`), for every strategy."""
    out = []
    for r in rows:
        if isinstance(r, dict) and set(r) == {"source", "row"} and isinstance(r.get("row"), dict):
            if r["source"] not in LAT_SOURCE_OF:                  # a recorder line: the same one format
                raise StudyRefused(f"unknown recorder source {r['source']!r}")
            if r["source"] not in PROBE.COLL:
                continue                                         # lane / push lines are timings, never signals
            r = dict(r["row"], strategy=r["source"])
        strat = r.get("strategy") or STRATEGY_OF_SOURCE.get(r.get("source"))
        if strat not in ("gajjala", "luk_long", "luk_short"):
            continue
        if not is_signal_row(r, strat):
            continue
        close = bar_close_et(r.get("entry_bar_t"))
        sym = str(r.get("symbol") or "").upper()
        if close is None or not sym:
            continue
        out.append({"strategy": strat, "symbol": sym, "D": close.date(), "P": published_utc(r), "bar_close": close,
                    "shadow": str(r.get("_id") or r.get("claim") or "").startswith(PROBE.SHADOW)})
    return out


def window_of(strategy: str, D: date, freeze_day: Optional[date]) -> Optional[str]:
    """§4.2 DEV (to the freeze day) / OLDER (Gajjala 2025-02-03 → 2025-10-14) / HOLDOUT (after the freeze)."""
    if freeze_day is not None and D > freeze_day:
        return "HOLDOUT"
    base = "gajjala" if strategy == "gajjala" else "luk"
    if strategy == "gajjala" and RC.OLDER_START <= D <= RC.OLDER_END:
        return "OLDER"
    if D >= RC.DEV_START[base]:
        return "DEV"
    return None


def _minute_file(cache: Path, sym: str, d: date) -> Path:
    return cache / "minutes" / d.isoformat() / f"{sym.replace('/', '_')}.json"


def _sessions_between(a: date, b: date) -> List[date]:
    out, d = [], a
    while d <= b:
        if SS.is_session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def daily_need(strategy: str, D: date, today: Optional[date] = None) -> Tuple[List[date], List[date], Optional[str]]:
    """The sessions whose DAILY bar one signal's tested fields and outcomes read -> (sessions, not_printed_yet, reason).

    Prior: the `sessions.window` of max(`USABLE_PRIOR_SESSIONS`) sessions ending the session before D (spec §4.2
    "Usable = 60 prior sessions on file for beta and 20 for excess"; ADV 50 and the prior-week levels sit inside it);
    Luk short widens it to `PRIOR_LEADER_SESSIONS` (its S1 test). Forward, Luk only: D+1 .. D+max(`LUK_HORIZON_SESSIONS`)
    (its outcome closes, §6 #4); Gajjala's outcomes are intraday (minute bars). Sessions on or after `today` cannot have
    a final file yet: left out of the need and returned apart. A window outside the calendar tables -> reason
    "calendar" (never a guessed session)."""
    from catalysts.medical.reaction import add_market_days
    n = max(RC.USABLE_PRIOR_SESSIONS.values())
    if strategy == "luk_short":
        n = max(n, RC.PRIOR_LEADER_SESSIONS)
    try:
        anchor, end = SS.window(D, n)
        days = _sessions_between(anchor, end)
        if strategy in ("luk_long", "luk_short"):
            days += _sessions_between(add_market_days(D, 1), add_market_days(D, max(RC.LUK_HORIZON_SESSIONS)))
    except (SS.CalendarError, ValueError, KeyError):
        return [], [], "calendar"
    later = [d for d in days if today is not None and d >= today]
    return [d for d in days if not (today is not None and d >= today)], later, None


def _massive_key(sym: str) -> str:
    from sepa import symbols
    return symbols.for_massive(str(sym).upper())


def dry_run(signals: Sequence[dict], cache_root, *, freeze_day: Optional[date] = None,
            publish_delays: Optional[Dict[str, Sequence[float]]] = None, fill_delays_s: Optional[Sequence[float]] = None,
            quotes_file=None, today: Optional[date] = None, grouped_sources: Optional[Sequence] = None) -> dict:
    """§4.10: what the study WOULD fetch, from local files only. No HTTP call, no key read, no Mongo client.

    Daily and grouped-day needs are read from LOCAL grouped-daily files first (`research_context.bar_sources`: the
    `--cache` study cache, then `grouped_sources` in order; as printed only, final files only, agreement-checked). A
    name's daily need counts as covered only when every session it needs is served AND the name is in each served
    file. Minute-days and quote windows cannot come from daily bars and are counted exactly as before."""
    from catalysts.medical.reaction import add_market_days
    from orderflow.quotes import QUOTE_PAGES_PER_WINDOW
    cache = Path(cache_root) if cache_root else None
    sources = ([BS.GroupedSource("study_cache", "gst_cache", cache)] if cache is not None else []) + \
        list(grouped_sources or [])
    quoted = {(q.get("symbol"), q.get("P")) for q in load_jsonl(quotes_file)} if quotes_file else set()
    by = defaultdict(list)
    for s in signals:
        w = window_of(s["strategy"], s["D"], freeze_day)
        if w:
            by[(s["strategy"], w)].append(s)
    span = None
    if fill_delays_s:
        span = RC.QUOTE_MAX_AGE_SEC + max(fill_delays_s) + RC.FILL_QUOTE_WAIT_SEC
    out = {"rows": [], "unknowns": {k: UNKNOWN_UNTIL_CALL for k in DRY_RUN_UNKNOWNS}, "requests_made": 0,
           "page_cap": QUOTE_PAGES_PER_WINDOW, "freeze_day": freeze_day.isoformat() if freeze_day else None}
    for strat in ("gajjala", "luk_long", "luk_short"):
        for w in WINDOWS:
            sigs = by.get((strat, w), [])
            if w == "HOLDOUT" and freeze_day is None:
                out["rows"].append({"strategy": strat, "window": w, "note": "HOLDOUT has not started (no freeze)"})
                continue
            if w == "OLDER" and strat != "gajjala":
                continue
            if w == "OLDER" and not sigs:
                out["rows"].append(_older_range(by.get(("gajjala", "DEV"), []), today))
                continue
            if w == "DEV" and strat == "gajjala" and sigs:
                first = min(s["D"] for s in sigs)
                if first > RC.DEV_START["gajjala"]:
                    out["rows"].append(_older_range(sigs, today, start=RC.DEV_START["gajjala"],
                                                    end=first - timedelta(days=1),
                                                    label="DEV rebuilt (before the first stored alert)"))
            names = {s["symbol"] for s in sigs}
            days = {s["D"] for s in sigs}
            name_days = {(s["symbol"], s["D"]) for s in sigs}
            on_file = {nd for nd in name_days if cache is not None and _minute_file(cache, *nd).is_file()}
            extra = set()
            if strat == "gajjala":
                for sym, d in name_days:
                    for k in range(1, RC.RVOL_SAME_CLOCK_SESSIONS + 1):
                        try:
                            extra.add((sym, add_market_days(d, -k)))
                        except Exception:                          # noqa: BLE001 — outside the tables: still counted
                            extra.add((sym, d - timedelta(days=k)))
                extra -= name_days
            extra_on = {nd for nd in extra if cache is not None and _minute_file(cache, *nd).is_file()}
            win = defaultdict(list)
            for s in sigs:
                if s["P"] is not None:
                    win[(s["symbol"], s["D"])].append(s["P"])
            entry_windows = 0
            for ps in win.values():
                ps.sort()
                cur_end = None
                for p in ps:
                    if span is None:
                        if cur_end is None or p != cur_end:
                            entry_windows += 1
                        cur_end = p
                        continue
                    if cur_end is None or p - timedelta(seconds=RC.QUOTE_MAX_AGE_SEC) > cur_end:
                        entry_windows += 1
                        cur_end = p + timedelta(seconds=span - RC.QUOTE_MAX_AGE_SEC)
                    else:
                        cur_end = max(cur_end, p + timedelta(seconds=span - RC.QUOTE_MAX_AGE_SEC))
            no_p = sum(1 for s in sigs if s["P"] is None)
            exit_windows = len(sigs) - no_p
            windows = entry_windows + exit_windows
            ready = sum(1 for s in sigs if (s["symbol"], s["D"]) in on_file
                        and (s["symbol"], s["P"].isoformat() if s["P"] else None) in quoted)
            need: Dict[str, set] = defaultdict(set)
            outside, later = set(), set()
            for s in sigs:
                ds, nxt, why = daily_need(strat, s["D"], today)
                if why:
                    outside.add(s["symbol"])
                need[s["symbol"]] |= set(ds)
                later |= set(nxt)
            if sigs:
                union = set().union(*need.values()) if need else set()
                for b in RC.INDEX_BENCHMARKS:
                    need[b] |= union
            out["rows"].append({
                "strategy": strat, "window": w, "signals": len(sigs), "names": len(names), "sessions": len(days),
                "shadow_signals": sum(1 for s in sigs if s.get("shadow")),
                "minute_days_needed": len(name_days), "minute_days_on_file": len(on_file),
                "minute_days_missing": len(name_days) - len(on_file),
                "logged_rvol_minute_days_missing": len(extra) - len(extra_on),
                "_need": need, "_outside": outside, "_later": later,
                "quote_windows": windows, "entry_windows_merged": entry_windows, "exit_windows": exit_windows,
                "signals_without_P": no_p, "quote_calls_one_page": windows,
                "quote_calls_page_cap": windows * QUOTE_PAGES_PER_WINDOW,
                "coverage_now": (ready / len(sigs)) if sigs else None,
                "coverage_after": ((len(sigs) - no_p) / len(sigs)) if sigs else None,
                "coverage_after_note": "if every call answers; OLDER / no-P signals use modeled P",
            })
    _local_daily(out, sources)
    return out


def _local_daily(out: dict, sources: Sequence) -> None:
    """Fill each row's daily / grouped counts from the local grouped-daily panel (`bar_sources.Panel`)."""
    need_days, syms_by_day = set(), defaultdict(set)
    for r in out["rows"]:
        need_days |= set(r.get("_span", ()))
        for sym, ds in (r.get("_need") or {}).items():
            k = _massive_key(sym)
            for d in ds:
                syms_by_day[d].add(k)
            need_days |= ds
    panel = BS.Panel(sources, need_days, syms_by_day)
    missing_any = set()
    for r in out["rows"]:
        if "_span" in r:
            sp = r.pop("_span")
            on = [d for d in sp if panel.on_file(d)]
            missing_any |= {d for d in sp if not panel.on_file(d)}
            r.update(grouped_files_before_local=len(sp), grouped_files_on_file=len(on),
                     grouped_files_missing=len(sp) - len(on))
        if "_need" not in r:
            continue
        need, outside, later = r.pop("_need"), r.pop("_outside"), r.pop("_later")
        covered, off, absent, gap_days = 0, 0, 0, set()
        for sym, ds in need.items():
            if sym in outside:
                continue
            k = _massive_key(sym)
            miss = {d for d in ds if not panel.on_file(d)}
            gone = [d for d in ds if panel.on_file(d) and not panel.has(k, d)]
            gap_days |= miss
            if not miss and not gone:
                covered += 1
            elif gone:
                absent += 1
            else:
                off += 1
        missing_any |= gap_days
        r.update(daily_calls_before_local=len(need), daily_names_covered_local=covered,
                 daily_calls_at_least=len(need) - covered,
                 daily_uncovered={"sessions_not_on_file": off, "name_absent_from_a_served_file": absent,
                                  "outside_calendar": len(outside)},
                 daily_sessions_missing=len(gap_days), daily_sessions_not_printed_yet=len(later),
                 daily_calls_if_missing_sessions_grouped=absent + len(outside),
                 daily_note="one range call per name not covered by local as-printed grouped files (or one grouped "
                            "call per missing session); SPY / QQQ / IWM over the row's sessions; sector ETFs not "
                            "counted")
    out["local_sources"] = panel.status
    out["never_sources"] = dict(BS.NEVER_SOURCES)
    out["grouped_days_missing_distinct"] = len(missing_any)
    out["daily_basis"] = BS.STUDY_BASIS


def _older_range(dev_sigs: Sequence[dict], today: Optional[date], *, start: date = RC.OLDER_START,
                 end: date = RC.OLDER_END, label: str = "OLDER") -> dict:
    """OLDER signals are not known before the rebuild: a stated range = OLDER sessions × the p10..p90 of stored DEV
    signals per session, over the sessions from the FIRST stored signal to the last (the alert store starts long after
    the DEV window does, so earlier DEV sessions hold no stored rows). The basis is printed; a dry-run estimate only.
    The rebuild needs one grouped file per session (`_span`, counted against the local panel)."""
    older = _sessions_between(start, end)
    per = Counter(s["D"] for s in dev_sigs)
    dev_days = _sessions_between(min(per), max(per)) if per else []
    counts = [per.get(d, 0) for d in dev_days]
    q = quantiles(counts, (10, 90)) if counts else {"p10": None, "p90": None}
    lo = None if q["p10"] is None else int(round(q["p10"] * len(older)))
    hi = None if q["p90"] is None else int(round(q["p90"] * len(older)))
    return {"strategy": "gajjala", "window": label, "span": f"{start.isoformat()}..{end.isoformat()}",
            "signals_range": [lo, hi], "sessions": len(older),
            "basis": f"{label} sessions x p10..p90 of stored signals per session, first to last stored signal "
                     f"({len(dev_days)} sessions; estimate, signals unknown until rebuilt)",
            "_span": older,
            "minute_days": "unknown until the rebuild names the signals (at least one per signal)",
            "note": ("descriptive window: never a verdict word" if label == "OLDER"
                     else "rebuilt by replay; the match check decides whether these rows are used")}


def render_dry_run(d: dict) -> str:
    out = ["Massive history DRY RUN (§4.10) — nothing fetched, no key read, 0 requests.",
           f"page cap per quote window {d['page_cap']} · freeze {d['freeze_day'] or 'none (HOLDOUT not started)'}",
           f"Local daily bars read first ({d.get('daily_basis')} only; final = written on a later ET day; "
           "agreement-checked):"]
    for st in d.get("local_sources") or []:
        state = "ACCEPTED" if st["accepted"] else "REFUSED"
        out.append(f"  {state} {st['name']} [{st['layout']}] files {st['files']} span {st['span']} · basis "
                   f"{st['basis']} · {st['proof'] if st['accepted'] else st['reason']} · served {st['served_days']} "
                   f"needed sessions · same-day (not final) {st['not_final_days']} · as-of {st.get('as_of')}")
    if not d.get("local_sources"):
        out.append("  (none given: every daily and grouped need is counted as missing)")
    for k, why in (d.get("never_sources") or {}).items():
        out.append(f"  NEVER {k}: {why}")
    for r in d["rows"]:
        out.append("  " + " · ".join(f"{k} {v}" for k, v in r.items()))
    tot = Counter()
    for r in d["rows"]:
        for k in ("minute_days_missing", "logged_rvol_minute_days_missing", "daily_calls_before_local",
                  "daily_calls_at_least", "daily_calls_if_missing_sessions_grouped", "quote_calls_one_page", "quote_calls_page_cap", "grouped_files_before_local",
                  "grouped_files_missing"):
            if isinstance(r.get(k), int):
                tot[k] += r[k]
    out.append("Totals, summed over the rows above (a name shared by two strategies counts once per row; one call "
               "per minute-day, per daily name, per grouped day; quotes at one page and at the page cap): "
               + " · ".join(f"{k} {v}" for k, v in sorted(tot.items())))
    if "grouped_days_missing_distinct" in d:
        out.append(f"Grouped days missing, distinct over every row (rebuild spans + daily gaps; one call each serves "
                   f"every name that day): {d['grouped_days_missing_distinct']}")
    out.append("Minute bars and quotes cannot come from daily bars: those counts are unchanged by local daily files.")
    out.append("Unknown until one approved call:")
    out.extend(f"  - {k}: {v}" for k, v in d["unknowns"].items())
    out.append(f"requests made: {d['requests_made']}")
    return "\n".join(out)


# ── CLI ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Research context study (WP-6). Offline; dry run only for Massive.")
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("--signals", help="JSONL of dumped alert rows (the WP-5 probe output)")
    ap.add_argument("--latency", help="JSONL of dumped timing rows (latency.jsonl)")
    ap.add_argument("--cache", help="study bar cache root (scripts/gajjala_study.py Cache layout)")
    ap.add_argument("--quotes", help="study quotes.jsonl (none until the fetch is approved)")
    ap.add_argument("--freeze", help="freeze folder with design / prereg and their .sha256")
    ap.add_argument("--freeze-day", help="ISO day of the freeze (none yet)")
    ap.add_argument("--local-bars", action="store_true",
                    help="dry run: read the inventoried grouped-daily folders (research_context.bar_sources."
                         "DEFAULT_SOURCES) before counting any daily or grouped call")
    ap.add_argument("--fetch", action="store_true", help="refused: scope not approved (exit 3)")
    return ap


def main(argv: Optional[Sequence[str]] = None, *, now: Optional[datetime] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--fetch" in argv or any(a in FETCH_MODES for a in argv):
        print(RC.SCOPE_NOT_APPROVED, file=sys.stderr)
        return RC.EXIT_SCOPE_NOT_APPROVED
    a = _parser().parse_args(argv)
    now = now or datetime.now(UTC)
    print(RESEARCH_HEADER)
    try:
        refuse_inside_rth(now)
        if a.mode == "study":
            check_freeze(a.freeze)
            print("study: freeze verified; outcomes are computed only after the fetch scope is approved")
            return EXIT_OK
        if a.mode == "latency":
            if not a.latency:
                raise StudyRefused("latency mode needs --latency <latency.jsonl>")
            lines = load_jsonl(a.latency, must_exist=True)
            tab, nq = latency_table(lines), lane_notionals(lines)
            check_latency_inputs(tab, nq)
            print(render_latency(tab))
            print(f"Order size Q$ (paper lane, n {nq['n']}): p10 {_f(nq['p10'], 0)} · p50 {_f(nq['p50'], 0)} · "
                  f"p90 {_f(nq['p90'], 0)}")
            return EXIT_OK
        sigs = signals_from_rows(load_jsonl(a.signals, must_exist=True)) if a.signals else []
        fd = None
        if a.latency:                                          # given → it must yield the time to fill, never lose it
            tab = latency_table(load_jsonl(a.latency, must_exist=True))
            check_latency_inputs(tab)
            ttf = measured_time_to_fill(tab)
            fd = [ttf[k] for k in ("p10", "p50", "p90")]
        fz = date.fromisoformat(a.freeze_day) if a.freeze_day else None
        srcs = BS.default_sources() if a.local_bars else None
        print(render_dry_run(dry_run(sigs, a.cache, freeze_day=fz, fill_delays_s=fd, quotes_file=a.quotes,
                                     today=now.astimezone(ET).date(), grouped_sources=srcs)))
        return EXIT_OK
    except StudyRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
