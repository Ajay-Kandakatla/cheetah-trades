"""🥇 Luk's watchlist tiers — his 2026 words (BUILD SPEC luk-shorts 2026-12-22 §3.3; first built luk-tab §3.5, 2026-11-01).

-XRflzsd2H0.txt [2:12:03] "like the the stock to stay above the 50 and the 150 EMA" (leading) · "probably in between the
50 and the 150 EMA" (mediocre) · "stock is below both the 50 and the 150 EMA" (lagging). Ajay 2026-12-22: "switch" — the
tier is the last close against the daily LC.LUK_TIER_EMAS (50, 150) EMAs; his 2025 9 > 21 > 50 order (substack U3) is
no longer served. Lead = the close strictly above both; Lag = strictly below both; anything else — a tie with either EMA
included — is Mediocre. A missing or non-finite input (under 150 daily bars) is no tier, never a guess.

The $-volume chip: [2:11:39] "either higher than 500 million dollar volume or like between 100 to 500 million dollar
volume" (LC.LUK_WATCH_PXVOL_SPLIT_USD) — a CHIP, never a gate. A tier is a label on a row, never a gate.
"""
from __future__ import annotations

from typing import Optional

from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC

LEAD, MEDIOCRE, LAG = "lead", "mediocre", "lag"
TIERS = (LEAD, MEDIOCRE, LAG)


def _tier_texts() -> dict:
    lo, hi = LC.LUK_TIER_EMAS
    return {LEAD: f"Lead — above the {lo} and the {hi} EMA",
            MEDIOCRE: f"Mediocre — between the {lo} and the {hi} EMA",
            LAG: f"Lag — below the {lo} and the {hi} EMA"}


TIER_TEXT = _tier_texts()
SMALL_CAP_TEXT = "small cap (<${b:g}B) — his second list"
PX_VOL_OVER_TEXT = "$ volume over {hi} — his first list"
PX_VOL_SPLIT_TEXT = "$ volume {lo}–{hi} — his second list"
_BILLION = 1_000_000_000                    # a unit, not a rule
_MILLION = 1_000_000                        # a unit, not a rule


def _num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if (v == v and v not in (float("inf"), float("-inf"))) else None      # NaN / ±inf → None


def tier_of(close, ema50, ema150) -> Optional[str]:
    """"lead" when the close is strictly above both EMAs, "lag" when strictly below both, else "mediocre" (between
    them in either order, or equal to either); None when any input is missing or non-finite."""
    c, a, b = _num(close), _num(ema50), _num(ema150)
    if c is None or a is None or b is None:
        return None
    dc, da, db = _D(c), _D(a), _D(b)
    if dc > da and dc > db:
        return LEAD
    if dc < da and dc < db:
        return LAG
    return MEDIOCRE


def tier_text(tier) -> Optional[str]:
    return TIER_TEXT.get(tier) if isinstance(tier, str) else None


def small_cap_text(cap) -> Optional[str]:
    """His second list's chip when the cap is known and under LUK_SMALL_CAP_USD; None otherwise (unknown is not small)."""
    v = _num(cap)
    if v is None or v <= 0 or v >= LC.LUK_SMALL_CAP_USD:
        return None
    return SMALL_CAP_TEXT.format(b=LC.LUK_SMALL_CAP_USD / _BILLION)


def _usd_m(v) -> str:
    return f"${v / _MILLION:g}M"


def px_vol_text(px_vol) -> Optional[str]:
    """The $-volume chip (the last close × its volume, `daily.FACT_KEYS` px_vol): over the upper split → his first
    list; inside the split, both ends included → his second list; under the lower split, missing or junk → None. The
    numbers are read from LC.LUK_WATCH_PXVOL_SPLIT_USD at call time. A chip, never a gate."""
    v = _num(px_vol)
    if v is None:
        return None
    lo, hi = LC.LUK_WATCH_PXVOL_SPLIT_USD
    dv = _D(v)
    if dv > _D(hi):
        return PX_VOL_OVER_TEXT.format(hi=_usd_m(hi))
    if _D(lo) <= dv:
        return PX_VOL_SPLIT_TEXT.format(lo=_usd_m(lo), hi=_usd_m(hi))
    return None
