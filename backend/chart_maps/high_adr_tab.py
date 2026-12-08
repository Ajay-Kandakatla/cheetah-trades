"""📏 High ADR — a Chart Maps table of the scan's widest-ranging names (2026-12-07).

Ajay 2026-12-07 (on the SEPA "Average Daily Range (ADR)" drill for NLST): "Can you create me a tab with high ADR next
to Gajjala and gajjala watch.." · "Sort by highest ADR" · "Ignore the board cards" · "I need a new tab for high ADR.,
do they have a real edge?"

TABLE ONLY. The rows are the latest SEPA scan's `all_results` (sepa.scanner.load_latest_shared — a READ-ONLY shared
dict: this module copies the fields it serves and never writes to the payload or a row). The ADR number is the row's
own `adr_pct` (sepa.adr.adr_pct, 20 bars) — the same number the SEPA drill shows. The floor is sepa.adr.ADR_LEADER_MIN
and the strong tone sepa.adr.ADR_MOMENTUM_MIN; nothing else is a threshold here. No price fetch, no thread, no write.

Display only. MEASURED 2026-12-07: no edge (see NOTE) — nothing here gates, pushes, ranks for a lane or trades.
"""
from __future__ import annotations

import math
import threading
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sepa.adr import ADR_LEADER_MIN, ADR_MOMENTUM_MIN

ET = ZoneInfo("America/New_York")

API_PATH = "/chart-maps/high-adr"

# MEASURED 2026-12-07 (Ajay: "do they have a real edge?") — pinned field-for-field against
# backend/scripts/high_adr_measured.json by tests/test_high_adr_tab.py; the study, its results, report and the critic's
# rebuild live in eod-audits/research/2026-12-07_high_adr_edge/. Verdict: NOT SHOWN.
MEASURED_VERDICT = "not shown"
MEASURED_N_DATES = 59                 # monthly formation dates, 2021-12-01 .. 2026-10-09, $2M/day floor
MEASURED_GAP_PP = -0.69               # ADR >= 4 minus ADR < 4, mean 21-session excess vs the same-date universe
MEASURED_GAP_CI_PP = (-1.92, 1.12)    # moving-block bootstrap over dates, 95%
MEASURED_STOP_HIGH_PCT = 51           # share closing -10% within 21 sessions, ADR >= 4
MEASURED_STOP_LOW_PCT = 19            # same, ADR < 4

NOTE = (f"MEASURED 2026-12-07 \u2014 no edge. Over {MEASURED_N_DATES} monthly checks (Dec 2021 \u2013 Oct 2026), "
        f"names with ADR \u2265 4% returned about the same as the rest over the next 21 sessions "
        f"({MEASURED_GAP_PP:+.2f} pp, 95% CI {MEASURED_GAP_CI_PP[0]:+.2f} to {MEASURED_GAP_CI_PP[1]:+.2f}) but closed "
        f"\u221210% down {MEASURED_STOP_HIGH_PCT}% of the time vs {MEASURED_STOP_LOW_PCT}% \u2014 bigger swings both ways, "
        f"not a better average. ADR is a trailing 20-day range from the last scan. Display only. Not advice.")


def _num(x: Any) -> Optional[float]:
    """A finite float, else None (house NaN-scrub: no NaN / inf ever reaches JSON). bool is not a number here."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


def _int(x: Any) -> Optional[int]:
    v = _num(x)
    return int(v) if v is not None else None


def _str(x: Any) -> Optional[str]:
    return x if isinstance(x, str) and x.strip() else None


def _as_of(generated_at: Any) -> Optional[str]:
    """The scan's epoch-seconds `generated_at` as an ISO time in ET; None when missing / unreadable."""
    ts = _num(generated_at)
    if ts is None or ts <= 0:
        return None
    try:
        return datetime.fromtimestamp(ts, tz=ET).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _stage(x: Any) -> Optional[int]:
    """The scan row's `stage` is a dict ({stage, label, ...}); the table serves the stage number only."""
    if isinstance(x, dict):
        return _int(x.get("stage"))
    return _int(x)


def _row(r: dict, adr: float) -> dict:
    liq = r.get("liquidity") if isinstance(r.get("liquidity"), dict) else {}
    liquid = liq.get("liquid")
    return {
        "symbol": r.get("symbol"),
        "name": _str(r.get("name")),
        "last_close": _num(r.get("last_close")),
        "day_change_pct": _num(r.get("day_change_pct")),
        "adr_pct": adr,
        "liquid": liquid if isinstance(liquid, bool) else None,
        "avg_dollar_vol": _num(liq.get("avg_dollar_vol")),
        "stage": _stage(r.get("stage")),
        "rs_rank": _int(r.get("rs_rank")),
        "sector": _str(r.get("sector")),
        "industry": _str(r.get("industry")),
        "is_etf": bool(r.get("is_etf")),
    }


def build(payload: Optional[dict], *, include_etfs: bool = False) -> dict:
    """The tab's payload from ONE scan payload. Pure: reads `payload`, never mutates it or its rows.

    rows = scan rows with a finite adr_pct ≥ ADR_LEADER_MIN, adr_pct DESC (ties symbol A→Z). ETF rows (is_etf truthy)
    are left out unless `include_etfs` and counted in `hidden_etfs`. No scan → status "no_scan", rows []."""
    base = {"min_adr": ADR_LEADER_MIN, "momentum_min": ADR_MOMENTUM_MIN, "note": NOTE}
    rows_in = payload.get("all_results") if isinstance(payload, dict) else None
    if not isinstance(rows_in, list):
        return {"status": "no_scan", "as_of": None, "scan_rows": 0, "rated": 0, "hidden_etfs": 0, "count": 0,
                "rows": [], **base}
    rated = 0
    hidden = 0
    out: list = []
    for r in rows_in:
        if not isinstance(r, dict) or not _str(r.get("symbol")):
            continue
        adr = _num(r.get("adr_pct"))
        if adr is None:
            continue
        rated += 1
        if adr < ADR_LEADER_MIN:
            continue
        if r.get("is_etf") and not include_etfs:
            hidden += 1
            continue
        out.append(_row(r, adr))
    out.sort(key=lambda x: (-x["adr_pct"], x["symbol"]))
    return {"status": "ready", "as_of": _as_of(payload.get("generated_at")), "scan_rows": len(rows_in),
            "rated": rated, "hidden_etfs": hidden, "count": len(out), "rows": out, **base}


_MEMO_LOCK = threading.Lock()
_MEMO: dict = {"key": None, "value": {}}


def served(include_etfs: bool = False) -> dict:
    """build() over the latest scan, memoised per scan write (sepa.scanner.latest_key()) and per ETF toggle."""
    from sepa import scanner
    key = scanner.latest_key()
    flag = bool(include_etfs)
    with _MEMO_LOCK:
        if key is not None and _MEMO["key"] == key and flag in _MEMO["value"]:
            return _MEMO["value"][flag]
    out = build(scanner.load_latest_shared(), include_etfs=flag)
    if key is not None and out.get("status") == "ready":
        with _MEMO_LOCK:
            if _MEMO["key"] != key:
                _MEMO["key"], _MEMO["value"] = key, {}
            _MEMO["value"][flag] = out
    return out
