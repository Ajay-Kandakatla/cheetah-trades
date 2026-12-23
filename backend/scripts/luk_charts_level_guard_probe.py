"""🥇 Luk strategy charts — which rule levels the 5-minute face can draw (spec lukcharts rev 2 §4.4, 2026-12-23).

Ajay 2026-12-23: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the trend"
then: "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
correct moving averages on the charts"

A DRAWING COUNT, not a claim: no signal, gate, sort or count is measured here, so no CI or placebo applies. One
session per run; say the session and n beside every number it prints.

WHAT IT MIRRORS (re-check this file whenever either one changes):
  - `barDomain` — frontend/src/lib/chartMaps.ts (2026-12-23: :2939-2975). The candle series' height (high − low of
    the bars, `|| 1`) is fixed FIRST; then bands (a `ctx` band skipped), then lines IN SERVED ORDER (a `ctx` line
    skipped), then every curve value — each accepted only inside [lo − height, hi + height] of the window as widened
    so far, and an accepted value widens it; last a 6 % pad of the widened span. PatternChart then draws a line only
    when `domain.lo <= price <= domain.hi` (PatternChart.tsx :1059).
  - the 5-minute face of a 🥇 card with a `chart` block (spec §3.5 `lukEmbeddedFrame`): the card's own lines FIRST
    (`gajjala.tab._tile_lines(read)` long, `luk.short_cards.lines(read)` short), then the rule levels
    (`luk.charts.levels`), then `setup_lines` (ctx — never move the scale); bands = the inside-day range band;
    curves = the stored `curves5`.
  - `luk.charts.rule_mas` / `levels` (spec §3.1) on the 5-minute frame with no hourly reference (the board face has
    none): the averages each setup's rule reads, by constant name; a value only when it is finite and positive.
    ORDER: (a) nearest-first = sorted by |price − close of the last stored 5-min bar|, stable (what the build
    serves); (b) table order (rule_mas order, rev 1).
  The table comes from `luk.charts.rule_mas` itself whenever that module imports (2026-12-23 refix: the deployed
  container has it) — its hourly rows dropped, its frame tokens mapped to the facts' words. Only when it does not import
  (a container still on the old origin/main) is the copy below used, re-built from the SAME constants (`LC.*`,
  `LD.EMA_SPANS`) — never a typed period; tests/test_luk_charts_level_guard_probe_2026_12_23.py pins the copy equal
  to `luk.charts`. The run prints which table it used.

READ ONLY: Mongo finds on the 🥇 read docs (`luk_reads`, the short reads) for one session. No provider call, no
write, no push, no broker, no HTTP. Refuses to run on a weekday before 16:00 ET (heavy reads stay out of RTH).

RUN (main session, after 16:00 ET, one run):
  docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/luk_charts_level_guard_probe.py

PRINTS: per setup and rule level — cards with that value on file, inside the plot in nearest-first order, inside in
table order; per setup — the price-scale stretch (widened span before the pad ÷ candle height) median / p90 / max,
with the rule levels (nearest-first) and without them (today's face). Quantiles are nearest-rank
(`v[min(n − 1, int(p · n))]`, the critic's 12-23 probe method).
"""
from __future__ import annotations

import math
import sys
from datetime import datetime, time as dtime
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
PAD_PCT = 6                                   # barDomain's default `padPct` (chartMaps.ts) — mirrored, re-check there
RTH_DONE = dtime(16, 0)                       # the spec's "after 16:00 ET only"
DAILY, WEEKLY = "daily", "weekly"
MA_KEY = "ema{period}"                        # the facts' key spelling (luk/daily.py FACT_KEYS)
WEEKLY_KEY = "weekly_" + MA_KEY               # the fact `weekly_ema9`


def fin(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _charts():
    """`chart_maps.luk.charts` when it imports, else None (a container still on the old origin/main)."""
    try:
        from chart_maps.luk import charts as LCH
    except ImportError:
        return None
    return LCH


def rule_mas_copy(setup: str, LC) -> tuple:
    """The FALLBACK copy of spec §3.1 `rule_mas` (5-minute face: hourly rows left out — the board face has no hourly
    reference). Used only when `luk.charts` does not import; pinned equal to it by the dated test."""
    return {
        "pullback_reversal": ((DAILY, LC.LUK_PULLBACK_DAILY_EMA),),
        "opening_range_high": (),
        "inside_day_pdh": (),
        "pullback_short": ((DAILY, LC.LUK_SHORT_BREAK_EMA),) + tuple((DAILY, p) for p in LC.LUK_SHORT_PULLBACK_EMAS),
        "parabolic_short": ((WEEKLY, LC.LUK_WEEKLY_EMA),),
    }.get(setup, ())


def rule_mas(setup: str, LC, LCH=None) -> tuple:
    """((frame, period), …) per setup for the 5-minute face: `luk.charts.rule_mas` (hourly rows dropped, frame
    tokens → the facts' words) when `LCH` is given, else the copy."""
    if LCH is None:
        return rule_mas_copy(setup, LC)
    words = {LCH.DAILY_TF: DAILY, LCH.WEEKLY_TF: WEEKLY}
    return tuple((words[f], p) for f, p in LCH.rule_mas(setup) if f in words)


def ma_value(facts: dict, frame: str, period: int, LC, spans) -> Optional[float]:
    if frame == DAILY and period in spans:
        v = facts.get(MA_KEY.format(period=period))
    elif frame == WEEKLY and period == LC.LUK_WEEKLY_EMA:
        v = facts.get(WEEKLY_KEY.format(period=period))
    else:
        return None
    return float(v) if fin(v) else None


def level_key(frame: str, period: int) -> str:
    return f"{frame} {period} EMA"


def rule_levels(setup: str, facts: dict, LC, spans, ref_close=None, LCH=None) -> list:
    """[(key, price)] — table order, or nearest-first (stable) when `ref_close` is finite and positive."""
    out = []
    for frame, p in rule_mas(setup, LC, LCH):
        v = ma_value(facts, frame, p, LC, spans)
        if v is not None:
            out.append((level_key(frame, p), v))
    if fin(ref_close):
        out = sorted(out, key=lambda kv: abs(kv[1] - ref_close))
    return out


def domain(bars: list, bands: list, lines: list, curves: list, pad_pct: float = PAD_PCT):
    """barDomain, line for line. `lines` / `bands` = dicts with `price` / `lo`, `hi` and an optional `ctx`.
    Returns (lo, hi, height, span_before_pad) or None when no finite candle."""
    highs = [b.get("h") for b in bars if isinstance(b.get("h"), (int, float)) and math.isfinite(b.get("h"))]
    lows = [b.get("l") for b in bars if isinstance(b.get("l"), (int, float)) and math.isfinite(b.get("l"))]
    if not highs or not lows:
        return None
    lo, hi = min(lows), max(highs)
    height = (hi - lo) or 1
    win = [lo, hi]

    def stretch(v):
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            return
        if win[0] - height <= v <= win[1] + height:
            win[0], win[1] = min(win[0], v), max(win[1], v)

    for b in bands:
        if b.get("ctx"):
            continue
        stretch(b.get("lo"))
        stretch(b.get("hi"))
    for ln in lines:
        if ln.get("ctx"):
            continue
        stretch(ln.get("price"))
    for c in curves:
        for v in c.get("values") or []:
            stretch(v)
    span = win[1] - win[0]
    pad = (span or win[1] or 1) * (pad_pct / 100)
    return win[0] - pad, win[1] + pad, height, span


def inside_band(setup: str, facts: dict) -> list:
    """spec §3.1 `setup_bands` — the inside day's range band on a minute frame (it moves the scale: no `ctx`)."""
    lo, hi = facts.get("prev_low"), facts.get("prev_high")
    if setup == "inside_day_pdh" and fin(lo) and fin(hi) and lo < hi:
        return [{"lo": float(lo), "hi": float(hi)}]
    return []


def face(setup: str, read: dict, facts: dict, bars: list, curves: list, card_lines: list, LC, spans,
         LCH=None) -> dict:
    """One card's 5-minute face in both orders → {"levels": [key…], "near": {key: bool}, "table": {key: bool},
    "stretch_build", "stretch_today"}."""
    ref = bars[-1].get("c") if bars else None
    bands = inside_band(setup, facts)
    near = rule_levels(setup, facts, LC, spans, ref_close=ref, LCH=LCH)
    table = rule_levels(setup, facts, LC, spans, ref_close=None, LCH=LCH)
    out = {"levels": [k for k, _v in table], "near": {}, "table": {}}
    for name, lv in (("near", near), ("table", table)):
        d = domain(bars, bands, list(card_lines) + [{"price": v} for _k, v in lv], curves)
        if d is None:
            return {}
        lo, hi, height, span = d
        out[name] = {k: lo <= v <= hi for k, v in lv}
        if name == "near":
            out["stretch_build"] = span / height
    d0 = domain(bars, bands, list(card_lines), curves)
    out["stretch_today"] = d0[3] / d0[2] if d0 else None
    return out


def q(v: list, p: float) -> Optional[float]:
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    return v[min(len(v) - 1, int(p * len(v)))]


def main(now: Optional[datetime] = None) -> int:
    now = now or datetime.now(ET)
    if now.weekday() < 5 and now.time() < RTH_DONE:
        print(f"refused: {now:%Y-%m-%d %H:%M} ET — run after {RTH_DONE:%H:%M} ET only")
        return 2
    from chart_maps.gajjala import tab as GT
    from chart_maps.luk import constants as LC, daily as LD, short_cards as SCD, store as ST, tab as LT

    session, _is_today, _win = LT.session_for(now)
    st = ST.default()
    spans = tuple(LD.EMA_SPANS)
    LCH = _charts()
    docs = [(d, LC.SETUPS, GT._tile_lines) for d in st.reads(session) or []]
    docs += [(d, LC.LUK_SHORT_SETUPS, SCD.lines) for d in st.short_reads(session) or []]

    per: dict = {}          # (setup, level) → [with value, inside near, inside table]
    cards: dict = {}        # setup → n
    stretch: dict = {}      # setup → ([build], [today])
    for doc, setups, line_fn in docs:
        tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
        bars = list(tile.get("bars5") or [])
        curves = list(tile.get("curves5") or [])
        facts = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
        for setup in setups:
            read = ((doc.get("setups") or {}).get(setup))
            if not isinstance(read, dict) or read.get("state") not in LT.TILE_STATES or not bars:
                continue
            r = dict(read)
            r.setdefault("setup", setup)
            f = face(setup, r, facts, bars, curves, line_fn(r), LC, spans, LCH)
            if not f:
                continue
            cards[setup] = cards.get(setup, 0) + 1
            for k in f["levels"]:
                row = per.setdefault((setup, k), [0, 0, 0])
                row[0] += 1
                row[1] += 1 if f["near"].get(k) else 0
                row[2] += 1 if f["table"].get(k) else 0
            b, t = stretch.setdefault(setup, ([], []))
            b.append(f["stretch_build"])
            t.append(f["stretch_today"])

    print(f"session {session} · run {now:%Y-%m-%d %H:%M} ET · one session, no CI — a drawing count, not a claim")
    print("rule table: " + ("luk.charts.rule_mas (imported)" if LCH is not None else "the probe's copy (luk.charts did not import)"))
    print(f"carded cards with stored 5-min bars: {sum(cards.values())} " + str(dict(sorted(cards.items()))))
    print()
    print("| setup | rule level (5-min face) | cards with the value | inside, nearest-first (build) | inside, table order |")
    print("|---|---|---|---|---|")
    for (setup, k), (n, a, b) in sorted(per.items()):
        print(f"| {setup} | {k} | {n} | {a} / {n} | {b} / {n} |")
    print()
    print("| setup | n | stretch with levels: median / p90 / max | stretch today (no levels): median / p90 / max |")
    print("|---|---|---|---|")
    fmt = lambda v: "—" if v is None else f"{v:.2f}×"
    for setup, (b, t) in sorted(stretch.items()):
        print(f"| {setup} | {len(b)} | {fmt(q(b, .5))} / {fmt(q(b, .9))} / {fmt(max(b) if b else None)} "
              f"| {fmt(q(t, .5))} / {fmt(q(t, .9))} / {fmt(max((x for x in t if x is not None), default=None))} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
