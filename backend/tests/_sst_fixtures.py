"""SEPA Short Term — frozen bars of 2026-12-24 and small synthetic builders (spec sepa_short_term v2.1 §5, WP-1).

The files under `tests/fixtures/sst_2026_12_24/` are `price_cache` docs as stored on 2026-12-24 (cached 16:00 ET, after
the 13:00 half-day close): `{symbol, cached_at, bars: [[stamp, open, high, low, close, volume], …]}`. They were read
once, read-only, by the design probe; nothing here fetches or writes. `scan_rows.json` holds the latest scan's RS rank,
template count, stage, candidate flag, ETF flag and entry-setup type for the same names, as the scan stored them.

THESE NAMES CANNOT CHOOSE A NUMBER (spec §5.1). They are frozen to prove behaviour, never to fit a cut.

Shared by test_sst_core.py, test_sst_live_unchanged.py and the WP-2..WP-6 tests. Import, never copy.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable, List, Optional
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "sst_2026_12_24"
AS_OF = date(2026, 12, 24)


def names() -> List[str]:
    """Every frozen symbol, in the order of meta.json."""
    return list(json.loads((FIXTURE_DIR / "meta.json").read_text())["names"])


def doc(symbol: str) -> dict:
    """The stored price_cache doc, as frozen: {symbol, cached_at, bars: [{date, open, high, low, close, volume}]}."""
    raw = json.loads((FIXTURE_DIR / f"{symbol.upper()}.json").read_text())
    bars = [{"date": datetime.fromisoformat(b[0]), "open": b[1], "high": b[2], "low": b[3], "close": b[4],
             "volume": b[5]} for b in raw["bars"]]
    return {"symbol": raw["symbol"], "cached_at": raw["cached_at"], "bars": bars}


def frame(symbol: str) -> pd.DataFrame:
    """The frame the app reads for `symbol`: `prices.cached_frame_meta`'s reshaping (DatetimeIndex; o/h/l/c/v), then
    `_cut_foreign_head` and `_drop_phantom_tail`. The live helpers, imported, never retyped."""
    from sepa import prices
    d = doc(symbol)
    df = pd.DataFrame(d["bars"])
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
    return prices._drop_phantom_tail(prices._cut_foreign_head(df, d["symbol"]))


def meta(symbol: str) -> dict:
    """{"frame", "cached_at"} — the shape of `sepa.short_term.bars.load(...)[SYM]`."""
    return {"frame": frame(symbol), "cached_at": float(doc(symbol)["cached_at"])}


def scan_rows() -> dict:
    """{SYM: {rs, passed, stage, cand, etf, es}} as the latest scan stored them on 2026-12-24."""
    return json.loads((FIXTURE_DIR / "scan_rows.json").read_text())


# ── synthetic builders ──────────────────────────────────────────────────────────────────────────────────────────
def epoch_et(d: date, hh: int, mm: int = 0, ss: int = 0) -> float:
    """Epoch seconds of `d hh:mm:ss` in ET — a `cached_at`."""
    return datetime.combine(d, time(hh, mm, ss), tzinfo=ET).timestamp()


def market_days(start: date, end: date) -> List[date]:
    """Market days between `start` and `end` inclusive, from the app's own holiday table (`market_hours.reminder`)."""
    from market_hours.reminder import is_market_day
    out, d = [], start
    while d <= end:
        if is_market_day(datetime(d.year, d.month, d.day, 12, 0)):
            out.append(d)
        d += timedelta(days=1)
    return out


def synth(days: Iterable[date], closes: Optional[Iterable[float]] = None, *, high_pad: float = 0.01,
          low_pad: float = 0.01, volume: float = 1_000_000.0, stamp_hour: int = 5) -> pd.DataFrame:
    """A daily frame on `days`; close defaults to a flat 100. high/low = close ± pad × close, open = close."""
    days = list(days)
    cl = [100.0] * len(days) if closes is None else [float(c) for c in closes]
    assert len(cl) == len(days)
    idx = pd.DatetimeIndex([datetime.combine(d, time(stamp_hour, 0)) for d in days], name="date")
    return pd.DataFrame({"open": cl, "high": [c * (1 + high_pad) for c in cl], "low": [c * (1 - low_pad) for c in cl],
                         "close": cl, "volume": [float(volume)] * len(cl)}, index=idx)


def append_flat(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """`df` plus `n` made-up flat sessions on the next market days: open = high = low = close = the last close, volume
    = the last volume. The "BRBR + 3" case (spec §5.1)."""
    last = df.index[-1].date()
    days = market_days(last + timedelta(days=1), last + timedelta(days=4 * n + 10))[:n]
    c = float(df["close"].iloc[-1])
    v = float(df["volume"].iloc[-1])
    idx = pd.DatetimeIndex([datetime.combine(d, time(5, 0)) for d in days], name="date")
    add = pd.DataFrame({"open": [c] * n, "high": [c] * n, "low": [c] * n, "close": [c] * n, "volume": [v] * n},
                       index=idx)
    return pd.concat([df, add])


def _on_days(closes, vols, pad) -> pd.DataFrame:
    days = market_days(date(2025, 1, 2), date(2027, 12, 31))[:len(closes)]
    df = synth(days, closes, high_pad=pad, low_pad=pad)
    df["volume"] = [float(v) for v in vols]
    return df


def synth_htf() -> pd.DataFrame:
    """A made-up frame the live High Tight Flag tab fires on: 200 flat sessions, a 30-session run 10 → 21 on 3×
    volume, a 20-session flag 12–18% under the peak on lighter volume. Only so the live-unchanged pin is not vacuous
    for `_detect_htf` (no frozen name has a live HTF on 2026-12-24)."""
    import numpy as np
    c = [10.0] * 200 + list(np.linspace(10.2, 21.0, 30)) + [21 * (0.82 + 0.06 * ((i % 4) / 3)) for i in range(20)]
    v = [1e6] * 200 + [3e6] * 30 + [0.8e6] * 20
    return _on_days(c, v, 0.01)


def synth_breakout() -> pd.DataFrame:
    """A made-up frame `scanner._is_buyable` reads True on (with RS 90): a 300-session advance 40 → 100, a 25-session
    pause, then a close at 101.5 on 5× volume. Only so the live-unchanged pin covers a True answer."""
    import numpy as np
    c = list(np.linspace(40, 100, 300)) + [100 * (0.97 + 0.02 * ((i % 3) / 2)) for i in range(25)] + [101.5]
    v = [2e6] * 300 + [1.2e6] * 25 + [5e6]
    return _on_days(c, v, 0.006)


SYNTHETIC = {"SYN_HTF": synth_htf, "SYN_BRK": synth_breakout}
SYNTHETIC_RS = 90


__all__ = ["FIXTURE_DIR", "AS_OF", "names", "doc", "frame", "meta", "scan_rows", "epoch_et", "market_days", "synth",
           "append_flat", "synth_htf", "synth_breakout", "SYNTHETIC", "SYNTHETIC_RS"]
