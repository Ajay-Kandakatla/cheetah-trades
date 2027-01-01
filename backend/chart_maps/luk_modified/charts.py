"""The two daily charts of LUK-MODIFIED, from saved completed bars only: the live one and the study's, cut at its signal date."""
from __future__ import annotations

import logging
import math
from datetime import date

from . import formula as F
from . import scan as SC
from . import states as S
from . import store as ST

log = logging.getLogger("chart_maps.luk_modified")
SHOWN = F.MIN_BARS                                                    # his "1Y daily candles"
AFTER = 20                                                            # spec §1: "the next 20 bars (for Reveal)"
NOT_STORED = "bars not stored"
CURVES = (("ema9", "e9"), ("ema21", "e21"), ("ema50", "e50"))


def _bar(b: S.Bars, i: int) -> dict:
    v = b.v[i]
    return {"t": b.days[i].isoformat(), **{k: S.num(x[i]) for k, x in (("o", b.o), ("h", b.h), ("l", b.l), ("c", b.c))},
            "v": int(round(v)) if math.isfinite(v) else None}


def _curves(r: S.Read, a: int, lo: int, hi: int) -> dict:
    """The lines at bars lo … hi − 1 of the whole history; `a` = the bar where the run of `r` starts. None outside the run."""
    n = len(r.bars.days)
    return {name: [S.num(r.x[k][i - a]) if 0 <= i - a < n else None for i in range(lo, hi)] for name, k in CURVES}


def _bars_in(meta):
    """Every completed bar of one saved history, or None (nothing saved, or a history the house marks bad)."""
    return S.bars_of(ST.completed(meta)) if meta else None


def _history(symbol: str):
    return _bars_in(ST.saved_bars([symbol]).get(symbol))


def _reaches(b, signal: date) -> bool:
    """A study case can be drawn: the saved bars hold its signal date."""
    return b is not None and signal in b.days


def _draw(symbol: str, b: S.Bars, variant: str, tau) -> dict:
    """The chart that ends at the last bar of `b`. The caller cuts `b` first: a mark can be dated before the bar that made it, so
    a later bar must not be read at all."""
    a, z = S.clean_runs(b.days, b.c)[-1]
    r, lo = S.read_run(b.cut(a, z), tau), max(0, z - SHOWN)
    marks = [{"date": b.days[a + i].isoformat(), "kind": kind} for i, kind in S.marks(r, variant) if a + i >= lo]
    return {"symbol": symbol, "bars": [_bar(b, i) for i in range(lo, z)], "curves": _curves(r, a, lo, z), "markers": marks}


def chart(symbol: str, variant=None) -> dict:
    """A year of completed bars that ends where the served list stands: at the name's own row, else at the scan's newest bar.
    Bars saved since are not drawn. `stale` is judged against that newest bar; None (and no cut) before any scan."""
    b, newest = _history(symbol), SC.listed_run().get("as_of")
    if b is not None and newest:
        end = SC.row_bar(symbol) or newest
        b = b.cut(0, sum(d.isoformat() <= end for d in b.days))
    if b is None or not b.days:
        return {"unavailable": NOT_STORED}
    (tau, _), last = ST.tau(), b.days[-1].isoformat()
    return {**_draw(symbol, b, variant or S.default_variant(tau), tau), "as_of": last, "stale": last < newest if newest else None}


def study_chart(symbol: str, signal: date, variant=None) -> dict:
    """The chart as it stood at the signal date, with the next AFTER bars apart under `after` and their lines under
    `curves_after`. Saved bars that do not hold that date are not replaced by others."""
    b = _history(symbol)
    if not _reaches(b, signal):
        return {"unavailable": NOT_STORED}
    at, (tau, _) = b.days.index(signal), ST.tau()
    b = b.cut(0, at + 1 + AFTER)
    end, (a, z) = len(b.days), next(x for x in S.clean_runs(b.days, b.c) if x[0] <= at < x[1])
    r = S.read_run(b.cut(a, z), tau)                                  # the lines under `after` only
    return {**_draw(symbol, b.cut(0, at + 1), variant or S.default_variant(tau), tau), "as_of": signal.isoformat(), "stale": False,
            "after": [_bar(b, i) for i in range(at + 1, end)], "curves_after": _curves(r, a, at + 1, end)}


def study() -> dict:
    """The study's files, each case with `stored`: True when `study_chart` can draw it, None when the store cannot be read. One
    read for all the cases' names."""
    out = ST.study()
    wanted = {}
    for c in out["cases"]:
        wanted.setdefault(c["symbol"], set()).add(c["signal_date"])
    try:
        saved = ST.saved_bars(sorted(wanted)) if wanted else {}
    except ST.StoreDown as exc:
        log.warning("luk_modified: the cases' bars were not read: %s", exc)
        return {**out, "cases": [{**c, "stored": None} for c in out["cases"]]}
    held = set()
    for symbol, days in wanted.items():
        try:
            b = _bars_in(saved.pop(symbol, None))
            held |= {(symbol, d) for d in days if _reaches(b, date.fromisoformat(d))}
        except Exception as exc:                                      # noqa: BLE001 - one bad history never ends the list
            log.warning("luk_modified: case %s not read: %s", symbol, type(exc).__name__)
    return {**out, "cases": [{**c, "stored": (c["symbol"], c["signal_date"]) in held} for c in out["cases"]]}
