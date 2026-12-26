"""Dual Momentum — Gary Antonacci's two-gate ranking.

Antonacci's "Dual Momentum Investing" (2014) combines two ideas:

  1. Absolute momentum (the "trend filter")
       The asset's own 12-month total return must beat the risk-free rate
       (T-bills). If not, you're in a defensive regime — go to bonds/cash.
       We approximate the risk-free hurdle with SPY's 12-month return: when
       SPY 12m return is negative, the regime is "defensive" and the screen
       returns no risk-on picks. (That is v1. v2, behind DM_V2_ON, uses the
       Treasury bill and keeps SPY as a separate benchmark: see the v2 block
       at the end of this module, spec 2026-12-24 §5.1.)

  2. Relative momentum (the "winner filter")
       Among assets that pass absolute momentum, rank by 12-month return
       and own the top performers.

Why this complements SEPA:
  - SEPA = pattern-based entry signal (tight base + pivot)
  - Dual Momentum = systematic top-down ranking that ignores chart shape
  - Together: SEPA tells you WHEN to buy a leader, Dual Momentum tells you
    WHICH leaders the market is already rewarding.

Reuses existing scan data:
  - The latest persisted scan (`scanner.load_latest()`) supplies the universe,
    company names, RS rank, and stage info — no second universe.
  - Returns are computed from the same Mongo-cached daily bars (`prices.load_prices`)
    so we don't re-hit any provider.

Output rows:
  {
    symbol, name, return_12m, return_6m, return_3m, return_1m,
    abs_mom_pass (12m > 0), beats_spy (12m > SPY 12m),
    rs_rank, stage, score (composite for ranking)
  }

The page also returns regime info: SPY 12m return + a "risk_on" flag.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

from . import prices, company_names
from . import scanner as sepa_scanner

log = logging.getLogger("sepa.dual_momentum")


def _return_pct(df, lookback_days: int) -> Optional[float]:
    """Return percentage change over the given lookback in trading days."""
    if df is None or len(df) < lookback_days + 1:
        return None
    start = float(df["close"].iloc[-lookback_days - 1])
    end = float(df["close"].iloc[-1])
    if start == 0:
        return None
    return round((end / start - 1.0) * 100.0, 2)


# Lookback bucket mapping — Antonacci uses 12m as the gate, but exposing
# 1/3/6/12 lets the UI show a momentum waterfall per name.
LOOKBACKS = {
    "return_1m": 21,    # ~1 month
    "return_3m": 63,    # ~3 months
    "return_6m": 126,   # ~6 months
    "return_12m": 252,  # ~12 months
}


def _benchmark_return(symbol: str = "SPY", lookback_days: int = 252) -> Optional[float]:
    df = prices.load_prices(symbol)
    return _return_pct(df, lookback_days)


def metrics_for_df(df, spy_12m: Optional[float] = None) -> dict:
    """Compute per-symbol Dual Momentum metrics from an already-loaded price df.

    Used by the SEPA scanner to attach DM data to every row so the UI can
    sort/filter by 1m/3m/6m/12m return + abs_mom_pass + beats_spy without
    making the caller run a separate /sepa/dual-momentum query.

    Args:
        df: pandas DataFrame with a 'close' column (daily bars).
        spy_12m: SPY's 12-month % return. If None, beats_spy is left null.

    Returns dict with the same keys the dual-momentum UI uses:
        return_1m, return_3m, return_6m, return_12m, abs_mom_pass, beats_spy,
        and a 0-100 dm_score (50/25/15/10 weighted blend, only when 12m>0).
    """
    returns = {k: _return_pct(df, days) for k, days in LOOKBACKS.items()}
    r12 = returns.get("return_12m")
    abs_mom_pass = bool(r12 is not None and r12 > 0)
    beats_spy = (
        None if (r12 is None or spy_12m is None)
        else bool(r12 > spy_12m)
    )
    # Composite DM score: weighted blend of 12m/6m/3m/1m, only meaningful
    # when abs_mom_pass is True (otherwise Antonacci says go defensive).
    parts = [
        (returns.get("return_12m"), 0.50),
        (returns.get("return_6m"),  0.25),
        (returns.get("return_3m"),  0.15),
        (returns.get("return_1m"),  0.10),
    ]
    weighted = sum(v * w for v, w in parts if v is not None)
    dm_score = round(weighted, 2) if abs_mom_pass else None
    return {
        **returns,
        "abs_mom_pass": abs_mom_pass,
        "beats_spy":    beats_spy,
        "dm_score":     dm_score,
    }


def compute(top_n: int = 15, gate_lookback_days: int = 252,
            min_rs_rank: int = 0,
            *, scan: Optional[dict] = None, frame_fn=None, version: str = "v1",
            bill=None, at=None, facts_fn=None, spy_dividends=None, splits_fn=None) -> dict:
    """Run dual momentum ranking against the latest scan universe.

    `version="v1"` (the default) is the baseline below, its output pinned byte-identical by
    tests/test_dual_momentum_v2_2026_12_24.py. `version="v2"` (spec 2026-12-24 §5.1, the v2 block at the end of this
    module) takes the keyword-only extras
        bill          `sepa.bills.BillSeries` | None (None = "Treasury-bill rate not loaded": regime unknown, no
                      active picks)
        at            the as-of moment (`sepa.deal_status.as_moment`; None = now): bars after it and filings
                      accepted after it are invisible
        facts_fn      `facts_fn(symbol) -> dict` extra `sepa.eligibility.judge` facts (splits, deals_doc)
        spy_dividends `sepa.antonacci.momentum.Dividends` for SPY: lets the regime read `defensive`
        splits_fn     `splits_fn(symbols) -> {SYM: sepa.eligibility.SplitRows}`, called ONCE with the universe
                      (`read_splits`, the one shared reader). Each name then gets facts "splits" (its rows and the
                      evidence of which days were read). None, a read that raises, or rows without evidence = blocked
                      `splits_not_read`, tag "splits not read" (fail closed, R2 2026-12-25)
    The v2-only keywords are refused under v1, so a caller cannot believe it asked for v2.

    Pulls every symbol from the latest persisted scan (so universe + names + RS
    are reused for free), recomputes 1/3/6/12-month returns from cached prices,
    applies absolute momentum vs SPY, and returns ranked picks.

    Args:
        top_n: number of risk-on names to return.
        gate_lookback_days: trading days for the absolute momentum gate (default 252 = 12m).
        min_rs_rank: optional RS floor; 0 disables.
        scan: (keyword-only, 🏆 Big winners 2026-12-18) the scan dict to rank
            instead of `scanner.load_latest()`; absent -> today's read.
        frame_fn: (keyword-only, same) `frame_fn(symbol) -> DataFrame | None`
            read instead of `prices.load_prices` for SPY and every row; absent
            -> today's read.

    Returns:
        {
          generated_at, generated_at_iso,
          regime: { spy_return_12m, risk_on, label },
          gate_lookback_days,
          rows: [...all symbols with returns + flags...],
          picks: [...top N risk-on picks...],
          universe_size,
        }
    """
    if version != "v1":
        if version == "v2":
            return _compute_v2(top_n, gate_lookback_days, min_rs_rank, scan=scan, frame_fn=frame_fn, bill=bill,
                               at=at, facts_fn=facts_fn, spy_dividends=spy_dividends, splits_fn=splits_fn)
        raise ValueError(f"unknown Dual Momentum version {version!r}; one of {VERSIONS}")
    if any(x is not None for x in (bill, at, facts_fn, spy_dividends, splits_fn)):
        raise TypeError("bill / at / facts_fn / spy_dividends / splits_fn are v2 keywords; v1 takes none of them")
    t0 = time.time()
    if scan is None:
        latest = sepa_scanner.load_latest() or {}
    else:
        latest = scan or {}
    universe_results = latest.get("all_results") or []
    if not universe_results:
        log.warning("dual_momentum: no scan data found — run /sepa/scan first")
        return {
            "generated_at": int(t0),
            "regime": {"spy_return_12m": None, "risk_on": False,
                       "label": "no scan data — run /sepa/scan first"},
            "gate_lookback_days": gate_lookback_days,
            "rows": [],
            "picks": [],
            "universe_size": 0,
            "error": "no_scan",
        }

    if frame_fn is None:
        spy_12m = _benchmark_return("SPY", gate_lookback_days)
    else:
        spy_12m = _return_pct(frame_fn("SPY"), gate_lookback_days)
    risk_on = (spy_12m is not None and spy_12m > 0)

    rows: list[dict] = []
    for rec in universe_results:
        sym = rec["symbol"]
        if frame_fn is None:
            df = prices.load_prices(sym)
        else:
            df = frame_fn(sym)
        if df is None or len(df) < 30:
            continue
        returns = {key: _return_pct(df, days) for key, days in LOOKBACKS.items()}
        ret_gate = returns.get("return_12m") if gate_lookback_days == 252 else _return_pct(df, gate_lookback_days)

        abs_mom_pass = (ret_gate is not None and ret_gate > 0)
        beats_spy = (
            ret_gate is not None and spy_12m is not None and ret_gate > spy_12m
        )

        # Composite score for ranking (the page sorts by this when picks tie)
        # Weight: 50% 12m + 25% 6m + 15% 3m + 10% 1m → favors longer trends.
        weights = [
            (returns.get("return_12m"), 0.50),
            (returns.get("return_6m"),  0.25),
            (returns.get("return_3m"),  0.15),
            (returns.get("return_1m"),  0.10),
        ]
        score = None
        if all(r is not None for r, _ in weights):
            score = round(sum(r * w for r, w in weights), 2)

        rows.append({
            "symbol": sym,
            "name": rec.get("name") or company_names.name_for(sym),
            **returns,
            "return_gate": ret_gate,
            "abs_mom_pass": abs_mom_pass,
            "beats_spy": beats_spy,
            "rs_rank": rec.get("rs_rank"),
            "stage": (rec.get("stage") or {}).get("stage"),
            "score": score,
            "is_sepa_candidate": bool(rec.get("is_candidate")),
            "entry_setup": rec.get("entry_setup"),
        })

    # Sort universe table by gate return (descending) so the UI's "all symbols"
    # view is naturally ranked.
    rows.sort(key=lambda r: (r["return_gate"] is None, -(r["return_gate"] or 0)))

    # Build the top-N picks
    eligible = [r for r in rows if r["abs_mom_pass"] and (r["rs_rank"] or 0) >= min_rs_rank]
    eligible.sort(key=lambda r: -(r["score"] or r["return_gate"] or 0))
    picks = eligible[:top_n]
    for i, p in enumerate(picks, start=1):
        p["rank"] = i

    label = (
        "RISK-ON — SPY 12m return positive, take leaders"
        if risk_on else
        "DEFENSIVE — SPY 12m return ≤ 0, classic Antonacci says cash/bonds"
    )

    return {
        "generated_at": int(time.time()),
        "generated_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_sec": round(time.time() - t0, 2),
        "regime": {
            "spy_return_12m": spy_12m,
            "risk_on": risk_on,
            "label": label,
        },
        "gate_lookback_days": gate_lookback_days,
        "rows": rows,
        "picks": picks,
        "universe_size": len(rows),
        "scan_generated_at": latest.get("generated_at"),
    }


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# v2 (spec 2026-12-24 §5.1), served only when `sepa.antonacci.constants.DM_V2_ON` is on (False; read at call time by
# the surfaces through `served_version()`). `compute()` with no `version` is v1, byte-identical, for every caller
# that does not ask (big_winners, the dm_ahead parity code, dm_next_store).
#
#   hurdle      each stock's gate-lookback return against the Treasury-bill return accrued over THE SAME DATES
#               (`sepa.bills.accrue`), read by `sepa.antonacci.momentum.absolute_check`: a price return above the bill
#               passes (dividends could only add); at or below reads UNKNOWN, "price return, dividends not counted";
#               bill missing = unknown. Never a pass. 2026-12-26: judged at the engine's own moment `t`: a rate not
#               out by then, or a bill read made after it, blocks; `bill.text` / `regime.label` say why and the day.
#   regime      SPY's gate return minus the bill (FAQ), same reader: risk_on / defensive / unknown. `defensive` needs
#               SPY's total return (pass `spy_dividends`); on price alone SPY at or below the bill reads unknown.
#               SPY or bill missing = unknown.
#   benchmark   `spy_benchmark {value, beats}` shown, not a gate (HC-4); `beats_spy` null when SPY is not known.
#   eligibility `sepa.eligibility.judge` (WP-A), imported here only, so importing `sepa.scanner` loads no
#               `sepa.short_term`. ETFs, deals, the tripwire, split errors, short or stale history, the SST-F5
#               liquidity floor and a missing leg block; a name nobody has deal-checked is `needs_deal_check` and is
#               never a pick [his answer 4]. Surfaces print the engine's `status` / `reasons`, never recompute them.
#   order       the 50/25/15/10 blend, unchanged ("Order: old blend, unproven"); no raw-return fallback. The
#               skip-last-month rank `rank_12_1` (`sepa.antonacci.momentum`, 252-to-21 on SPY's calendar) is computed
#               beside it over the same pool, for testing only: it orders nothing.
#   defensive   `picks: []`; the names move to `research[]` under "Research only: market defensive" (or "market state
#   / unknown   not known"). Never risk-on.
#   bars        closed bars only. A `{frame, cached_at}` from `frame_fn` is closed by `sepa.short_term.bars.closed`
#               (proof from the store stamp); a bare frame by the clock: a bar dated the as-of day counts only from
#               its close + the house settle (`mcp_rs.bars_ro.close_epoch`, `settle_sec`).
#   session     the last session is the HOUSE CALENDAR's at the as-of moment (`sepa.short_term.build.last_session`,
#               the Antonacci build's reader), never SPY's own last bar: a stale SPY cannot hide its own staleness.
#               SPY's last closed bar older than that session = regime unknown (`momentum.R_STALE`); every name is
#               judged against the same session (eligibility `history`). (refix 2026-12-25)
#               NO session (the calendar gives none, or its read raises) = regime unknown, `session_not_read`: with no
#               session a stale SPY would read risk-on (Dot R2, 2026-12-25).
#   splits      `read_splits` (one find each on `si_share_basis` and the by-day corporate-action docs, never a write) is
#               the ONE splits reader of the page, Chart Maps, MCP and the Antonacci build, so a split on file that the
#               price jump matches blocks the same name everywhere.
#   coverage    FAIL CLOSED in the judge (R2, 2026-12-25): no session, no splits read = every name blocked
#               `session_not_read` / `splits_not_read`, never a pick. A name also needs its splits READ for every market
#               day from its first judged bar to the session (`sepa.split_coverage`). Only the market-wide read
#               (`sepa.split_market_read`) proves a day; a stored record, status "ok" included, is no proof.
#               `splits.not_covered` counts the blocked names by reason.
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
VERSIONS = ("v1", "v2")

REGIME_RISK_ON = "risk_on"
REGIME_DEFENSIVE = "defensive"
REGIME_UNKNOWN = "unknown"
REGIMES = (REGIME_RISK_ON, REGIME_DEFENSIVE, REGIME_UNKNOWN)

ORDER_NOTE = "Order: old blend, unproven"
BLEND_WEIGHTS = (("return_12m", 0.50), ("return_6m", 0.25), ("return_3m", 0.15), ("return_1m", 0.10))
RESEARCH_HEADER = {
    REGIME_DEFENSIVE: "Research only: market defensive",
    REGIME_UNKNOWN: "Research only: market state not known",
}
RANK_12_1_NOTE = ("12-minus-1 rank over the same names, for testing; it orders nothing until the study passes "
                  "(spec §6)")

BARS_PROVEN = "store_stamp"
BARS_CLOCK = "clock_after_close"

R_WINDOW_DIFFERS = "window_differs_from_spy"


def served_version() -> str:
    """What the page, Chart Maps and MCP ask for: "v2" only while DM_V2_ON is on (read now, never cached)."""
    from sepa.antonacci.constants import dm_v2_on
    return "v2" if dm_v2_on() else "v1"


SPLIT_FIELDS = ("status", "since", "rows", "read_at", "error", "error_at")   # what `sepa.split_coverage` reads


class _Served:
    """The docs of the one find, handed to `load_splits` so its own parse makes the rows (one engine, one find)."""

    def __init__(self, docs):
        self._docs = docs

    def find(self, *a, **k):
        return list(self._docs)


def _split_docs(db=None, ids=None) -> tuple:
    """(`si_share_basis` splits sub-docs of `ids`, or all, the stored by-day corporate-action docs): ONE find each, READ
    ONLY, never a fetch. Default database: the price cache's own. Raises when either store cannot be read."""
    from sepa import split_coverage as SC
    from sepa.short_term import build as SB
    from short_interest.ssr_lists import SSR_COLL
    if db is None:
        from sepa.short_term import bars as SBARS
        coll = prices._get_mongo()
        if coll is None:
            raise SBARS.BarsUnavailable(SBARS.STORE_UNAVAILABLE)
        db = coll.database
    proj = dict({"_id": 1}, **{f"splits.{k}": 1 for k in SPLIT_FIELDS})
    recs = db[SB.SPLITS_COLL].find({} if ids is None else {"_id": {"$in": ids}}, proj)
    # "}" is the character after "|": every "corp|<day>" id and nothing else of that collection
    days = db[SSR_COLL].find({"_id": {"$gte": SC.DAY_ID, "$lt": "corp}"}},
                             {"_id": 1, "date": 1, "splits": 1, "n_split": 1, "read_at": 1, "after_open": 1})
    return [d for d in recs if isinstance(d, dict)], [d for d in days if isinstance(d, dict)]


def read_splits(symbols, db=None, market=None) -> dict:
    """{SYM: `sepa.eligibility.SplitRows`} for EVERY asked name: its split rows on file (`sepa.short_term.build.
    load_splits`' own parse, [] = none) with the evidence of which days were read (`sepa.split_coverage.Evidence`: the
    market-wide read, the only proof, plus the name's `si_share_basis` record and the by-day corporate-action docs, which
    only count against it). READ ONLY (`_split_docs`). `db` = a database handle (MCP passes its read-only one). `market` =
    a `sepa.split_market_read.MarketRead`; default the file its `ENV` names (unset = no proof = blocked). Raises when a
    store cannot be read: the engine then blocks every name "splits_not_read". Imported here, inside the function, so
    importing this module loads no `sepa.short_term`."""
    syms = sorted({str(s or "").strip().upper() for s in symbols or [] if s})
    if not syms:
        return {}
    from sepa import eligibility as E
    from sepa import split_coverage as SC
    from sepa import split_market_read as MR
    from sepa.short_term import build as SB
    market = MR.on_file() if market is None else market
    docs, day_docs = _split_docs(db, sorted({x for s in syms for x in SC.spellings(s)}))
    by_id = {str(d.get("_id") or "").upper(): d for d in docs}
    days = SC.day_reads(day_docs)
    rows = SB.load_splits(list(by_id), db={SB.SPLITS_COLL: _Served(docs)}) if by_id else {}
    out = {}
    for s in syms:
        held = next((x for x in [s] + SC.spellings(s) if x in by_id), None)      # its own spelling first
        out[s] = E.SplitRows(rows.get(held) or [], SC.Evidence(s, (by_id.get(held) or {}).get("splits"), days,
                                                              market))
    return out


def splits_stamp(db=None) -> tuple:
    """`sepa.split_coverage.stamp` of everything `read_splits` can read: the part of every v2 / Antonacci memo key that
    moves when any coverage evidence changes, the market-wide read's hash included. Raises when a store cannot be
    read."""
    from sepa import split_coverage as SC
    from sepa import split_market_read as MR
    return SC.stamp(*_split_docs(db), market=MR.on_file())


def last_session(t):
    """The last completed session at `t` on the house calendar — the Antonacci build's reader
    (`sepa.short_term.build.last_session`: market days, the 13:00 half-day close, plus the house settle)."""
    from sepa.short_term import build as SB
    return SB.last_session(t)


def session_or_none(t):
    """`last_session(t)`, None when the calendar cannot be read: the regime is then not known and no name qualifies."""
    try:
        return last_session(t)
    except Exception as exc:                                    # noqa: BLE001 — served as session_not_read
        log.warning("dual_momentum v2: last session not read: %s", type(exc).__name__)
        return None


def gate_label(lookback_days: int) -> str:
    """The real lookback in words: a whole number of house months (LOOKBACKS["return_1m"] sessions) or sessions."""
    m = LOOKBACKS["return_1m"]
    n = int(lookback_days)
    return f"{n // m}-month" if n % m == 0 else f"{n}-session"


def _closed_frame(raw, t):
    """(closed DataFrame | None, basis | None). See "bars" in the block above."""
    from mcp_rs import bars_ro
    day = t.astimezone(_et()).date()
    if isinstance(raw, dict):
        from sepa.short_term import bars as SB
        got = SB.closed(raw, as_of=day)
        c = got.get("closed")
        if c is None or len(c) == 0:
            return None, None
        return c, BARS_PROVEN
    if raw is None or len(raw) == 0:
        return None, None
    days = [bars_ro.stored_day(ts) for ts in raw.index]
    df = raw[[d is not None and d <= day for d in days]]
    if len(df) and bars_ro.stored_day(df.index[-1]) == day:
        if t.timestamp() < bars_ro.close_epoch(day) + bars_ro.settle_sec():
            df = df.iloc[:-1]
    return (df if len(df) else None), BARS_CLOCK


def _et():
    from sepa.deal_status import ET
    return ET


def _frac(df, lookback_days: int) -> Optional[float]:
    """Unrounded close ratio - 1 over `lookback_days` closed bars (the comparison value; `_return_pct` is the shown
    one)."""
    if df is None or len(df) < lookback_days + 1:
        return None
    a, b = float(df["close"].iloc[-lookback_days - 1]), float(df["close"].iloc[-1])
    if not (a > 0 and b > 0):
        return None
    return b / a - 1.0


def _window(df, lookback_days: int):
    from mcp_rs import bars_ro
    if df is None or len(df) < lookback_days + 1:
        return None
    return bars_ro.stored_day(df.index[-lookback_days - 1]), bars_ro.stored_day(df.index[-1])


def _series(sym, df, win, frac, dividends=None):
    """A `momentum.SeriesMomentum` over the gate window (end = last closed bar), so the momentum readers apply."""
    from sepa.antonacci import momentum as M
    if win is None:
        return M.SeriesMomentum(sym, None, M.PriceReturn(None, None, None, M.R_UNDER_BARS),
                                M.TotalReturn(None, None, None, M.R_UNDER_BARS), {}, 0 if df is None else len(df),
                                M.R_UNDER_BARS)
    s, e = win
    w = M.Window(start=s, end=e, last=e)
    if dividends is None:
        total = M.TotalReturn(s, e, None, M.R_DIVIDENDS_NOT_LOADED)
    else:
        total = M._total_return(M._closed_closes(df, e), w, dividends)
    return M.SeriesMomentum(sym, w, M.PriceReturn(s, e, frac), total, {}, len(df))


def _pct(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x * 100.0, 2)


def _hurdle(sm, bill_ret) -> dict:
    from sepa.antonacci import momentum as M
    chk = M.absolute_check(sm, bill_ret) if sm.window is not None else M.Check(M.UNKNOWN, None, None, None,
                                                                                 M.R_NO_MOMENTUM)
    return {
        "state": chk.state,
        "pass": True if chk.state == M.PASS else (False if chk.state == M.FAIL else None),
        "value": _pct(bill_ret.value) if bill_ret is not None else None,
        "stock": _pct(chk.stock),
        "basis": chk.basis,
        "bill_basis": M.BASIS_BILL,
        "as_of": bill_ret.as_of if bill_ret is not None else None,
        "series": bill_ret.source if bill_ret is not None else None,
        "window": ({"start": sm.window.start.isoformat(), "end": sm.window.end.isoformat()}
                   if sm.window is not None else None),
        "reason": chk.reason,
        **_bill_why(bill_ret),
    }


def _bill_why(bill_ret) -> dict:
    """Why a LOADED bill is not known over the window: code, words, first missing day. {} when it is known, or when no
    bill is loaded (the reply is then exactly the old one)."""
    if bill_ret is None or not bill_ret.blocked:
        return {}
    return {"bill_reason": bill_ret.reason, "bill_text": bill_ret.text,
            "bill_missing_date": bill_ret.missing_date.isoformat() if bill_ret.missing_date else None}


def _benchmark(sm, spy_sm) -> dict:
    from sepa.antonacci import momentum as M
    spy_v = spy_sm.price.value if spy_sm is not None else None
    if spy_sm is None or spy_v is None:
        return {"value": None, "beats": None, "basis": None, "reason": M.R_SPY_MISSING}
    if sm.price.value is None:
        return {"value": _pct(spy_v), "beats": None, "basis": None, "reason": M.R_NO_MOMENTUM}
    try:
        chk = M.relative_check(sm, spy_sm)
    except ValueError:
        return {"value": _pct(spy_v), "beats": None, "basis": None, "reason": R_WINDOW_DIFFERS}
    beats = True if chk.state == M.PASS else (False if chk.state == M.FAIL else None)
    return {"value": _pct(chk.other), "beats": beats, "basis": chk.basis, "reason": chk.reason}


def _regime(spy_sm, bill_ret, label: str, spy_12m: Optional[float], session=None, spy_last=None) -> dict:
    from sepa import bills as B
    from sepa import eligibility as E
    from sepa.antonacci import momentum as M
    base = {"spy_return_12m": spy_12m, "spy_return_gate": None, "bill_return_gate": None, "excess": None,
            "basis": None, "window": None, "lookback_label": label,
            "session": session.isoformat() if session is not None else None,
            "spy_last_bar": spy_last.isoformat() if spy_last is not None else None}
    if session is None:
        return dict(base, state=REGIME_UNKNOWN, risk_on=False, reason=E.SESSION_NOT_READ,
                    label="NOT KNOWN — the last market session could not be read, so stale prices cannot be ruled out")
    if spy_sm is None or spy_sm.price.value is None or spy_last is None:
        return dict(base, state=REGIME_UNKNOWN, risk_on=False, reason=M.R_SPY_MISSING,
                    label=f"NOT KNOWN — SPY {label} return not loaded")
    base.update(spy_return_gate=_pct(spy_sm.price.value),
                window={"start": spy_sm.window.start.isoformat(), "end": spy_sm.window.end.isoformat()})
    if spy_last < session:
        return dict(base, state=REGIME_UNKNOWN, risk_on=False, reason=M.R_STALE,
                    label=(f"NOT KNOWN — SPY's last closed bar {spy_last.isoformat()} is older than the last "
                           f"session {session.isoformat()}"))
    chk = M.absolute_check(spy_sm, bill_ret)
    base.update(bill_return_gate=_pct(bill_ret.value) if bill_ret is not None else None, basis=chk.basis)
    base.update(_bill_why(bill_ret))
    if chk.stock is not None and chk.other is not None:
        base["excess"] = _pct(chk.stock - chk.other)
    if chk.state == M.PASS:
        return dict(base, state=REGIME_RISK_ON, risk_on=True, reason=None,
                    label=f"RISK-ON — SPY {label} return above the Treasury bill over the same dates")
    if chk.state == M.FAIL:
        return dict(base, state=REGIME_DEFENSIVE, risk_on=False, reason=chk.reason,
                    label=f"DEFENSIVE — SPY {label} total return at or below the Treasury bill")
    why = {M.R_BILL_NOT_LOADED: base.get("bill_text") or B.TEXT[B.R_NOT_LOADED],
           M.R_PRICE_NOT_ABOVE_BILL: (f"SPY {label} price return at or below the Treasury bill; "
                                      "dividends not counted")}.get(chk.reason, chk.reason)
    return dict(base, state=REGIME_UNKNOWN, risk_on=False, reason=chk.reason, label=f"NOT KNOWN — {why}")


def _blend(returns: dict) -> Optional[float]:
    vals = [(returns.get(k), w) for k, w in BLEND_WEIGHTS]
    if any(v is None for v, _ in vals):
        return None
    return round(sum(v * w for v, w in vals), 2)


def _compute_v2(top_n: int, gate_lookback_days: int, min_rs_rank: int, *, scan, frame_fn, bill, at, facts_fn,
                spy_dividends, splits_fn=None) -> dict:
    from sepa import bills as B
    from sepa import deal_status as DS
    from sepa import eligibility as E
    from sepa.antonacci import momentum as M

    t0 = time.time()
    t = DS.as_moment(at)
    L = int(gate_lookback_days)
    label = gate_label(L)
    latest = (sepa_scanner.load_latest() or {}) if scan is None else (scan or {})
    universe_results = latest.get("all_results") or []
    bill_meta = {"series": bill.series if bill is not None else None,
                 "basis": bill.basis if bill is not None else None,
                 "covered_to": bill.covered_to.isoformat() if bill is not None and bill.covered_to else None,
                 "last_observation": (bill.last_observation.isoformat()
                                      if bill is not None and bill.last_observation else None),
                 "read_at": bill.read_at if bill is not None else None,
                 "loaded": bill is not None and bool(bill.observations),
                 "text": None if (bill is not None and bill.observations) else B.TEXT[B.R_NOT_LOADED]}
    if bill is not None:
        bill_meta["label"] = bill.label                          # what the number is: a proxy, not an observed return
    head = {"served_version": "v2", "as_of": t.isoformat().replace("+00:00", "Z"),
            "gate_lookback_days": L, "gate_label": label, "order_note": ORDER_NOTE,
            "rank_12_1_note": RANK_12_1_NOTE, "bill": bill_meta}
    if not universe_results:
        log.warning("dual_momentum v2: no scan data found — run /sepa/scan first")
        return dict(head, generated_at=int(t0),
                    regime={"state": REGIME_UNKNOWN, "risk_on": False, "reason": "no_scan",
                            "label": "no scan data — run /sepa/scan first", "lookback_label": label},
                    rows=[], picks=[], research=[], research_header=RESEARCH_HEADER[REGIME_UNKNOWN],
                    needs_deal_check=[], needs_deal_check_count=0, counts={}, universe_size=0, error="no_scan")

    def load(sym):
        return frame_fn(sym) if frame_fn is not None else prices.load_prices(sym)

    spy_df, _ = _closed_frame(load("SPY"), t)
    spy_win = _window(spy_df, L)
    spy_sm = (_series("SPY", spy_df, spy_win, _frac(spy_df, L), spy_dividends)
              if spy_win is not None and _frac(spy_df, L) is not None else None)
    spy_bill = B.bill_return(bill, *spy_win, t) if spy_win is not None else None
    why_not = _bill_why(spy_bill)                                # over SPY's window, the regime's
    if why_not:
        bill_meta.update(text=why_not["bill_text"], reason=why_not["bill_reason"],
                         missing_date=why_not["bill_missing_date"])
    session = session_or_none(t)                                # the house calendar, never SPY's own last bar
    spy_last = M._d(spy_df.index[-1]) if spy_df is not None else None
    regime = _regime(spy_sm, spy_bill, label, _return_pct(spy_df, LOOKBACKS["return_12m"]), session, spy_last)
    calendar = M.sessions_from(spy_df, spy_last) if spy_last is not None else []

    splits, splits_reason = None, None
    if splits_fn is None:
        splits_reason = "no splits reader"
    else:
        try:
            got = splits_fn([rec["symbol"] for rec in universe_results])
            splits = {str(k).upper(): v for k, v in (got or {}).items()}
        except Exception as exc:                                # noqa: BLE001 — a tag on every row, never a pass
            log.warning("dual_momentum v2: splits on file not read: %s", type(exc).__name__)
            splits, splits_reason = None, f"splits on file not read: {type(exc).__name__}"
    not_covered: dict = {}
    head["splits"] = {"read": splits is not None, "reason": splits_reason, "not_covered": not_covered}
    head["session"] = session.isoformat() if session is not None else None

    rows: list = []
    for rec in universe_results:
        sym = rec["symbol"]
        df, bars_basis = _closed_frame(load(sym), t)
        returns = {key: _return_pct(df, days) for key, days in LOOKBACKS.items()}
        ret_gate = returns.get("return_12m") if L == LOOKBACKS["return_12m"] else _return_pct(df, L)
        win = _window(df, L)
        sm = _series(sym, df, win, _frac(df, L))
        bill_ret = B.bill_return(bill, *win, t) if win is not None else None
        hurdle = _hurdle(sm, bill_ret)
        bench = _benchmark(sm, spy_sm)

        fx = {"legs": dict(returns), "bill": bill_ret.value if bill_ret is not None else None,
              "spy": spy_sm.price.value if spy_sm is not None else None, "window_bars": L + 1}
        if session is not None:
            fx["session"] = session
        if splits is not None:
            fx["splits"] = splits.get(str(sym).upper(), [])     # a name the reader did not answer has no evidence
        if facts_fn is not None:
            fx.update(facts_fn(sym) or {})
        verdict = E.judge(sym, df, fx, t)
        why = verdict["checks"][E.SPLITS_NOT_READ].get("reason")
        if why:
            not_covered[why] = not_covered.get(why, 0) + 1

        r121 = None
        if df is not None and calendar:
            r121 = _pct(M.series_momentum(sym, df, calendar).mom_12_1)

        rows.append({
            "symbol": sym,
            "name": rec.get("name") or company_names.name_for(sym),
            **returns,
            "return_gate": ret_gate,
            "abs_mom_pass": hurdle["pass"],
            "tbill_hurdle": hurdle,
            "spy_benchmark": bench,
            "beats_spy": bench["beats"],
            "rs_rank": rec.get("rs_rank"),
            "stage": (rec.get("stage") or {}).get("stage"),
            "score": _blend(returns),
            "return_12_1": r121,
            "rank_12_1": None,
            "rank": None,
            "status": verdict["status"],
            "reasons": list(verdict["reasons"]),
            "tags": list(verdict["tags"]),
            "bars_basis": bars_basis,
            "is_sepa_candidate": bool(rec.get("is_candidate")),
            "entry_setup": rec.get("entry_setup"),
        })

    rows.sort(key=lambda r: (r["return_gate"] is None, -(r["return_gate"] or 0), r["symbol"]))

    def passes(r, status):
        return (r["status"] == status and r["tbill_hurdle"]["state"] == M.PASS and r["score"] is not None
                and (r["rs_rank"] or 0) >= min_rs_rank)

    pool = sorted((r for r in rows if passes(r, E.ELIGIBLE)), key=lambda r: (-r["score"], r["symbol"]))
    by_121 = sorted((r for r in pool if r["return_12_1"] is not None), key=lambda r: (-r["return_12_1"], r["symbol"]))
    for i, r in enumerate(by_121, start=1):
        r["rank_12_1"] = i
    ndc = sorted((r for r in rows if passes(r, E.NEEDS_DEAL_CHECK)), key=lambda r: (-r["score"], r["symbol"]))

    if regime["state"] == REGIME_RISK_ON:
        picks, research = pool[:top_n], []
        for i, p in enumerate(picks, start=1):
            p["rank"] = i
    else:
        picks, research = [], pool[:top_n]

    counts: dict = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    return dict(
        head,
        generated_at=int(time.time()),
        generated_at_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        duration_sec=round(time.time() - t0, 2),
        regime=regime,
        rows=rows,
        picks=picks,
        research=research,
        research_header=None if regime["state"] == REGIME_RISK_ON else RESEARCH_HEADER[regime["state"]],
        needs_deal_check=ndc[:top_n],
        needs_deal_check_count=len(ndc),
        counts=counts,
        universe_size=len(rows),
        scan_generated_at=latest.get("generated_at"),
    )
