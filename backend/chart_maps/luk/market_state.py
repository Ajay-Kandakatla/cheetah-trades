"""🥇 Luk's market state — a WORD for QQQ and IWM, never a gate (BUILD SPEC luk-tab §3.5, HIS CALL #8 / #18).

He reads the Qs and IWM every day (VKNEJA5r8zw 3:47:45); "if the indices is uh trending down the 9 EMA is under the 21
favorable time for doing a long" (lS9zbnLi1Gg 1:57:45 — the caption drops the "not"). The 9 / 21 order and the distance
to the 9 EMA are served as facts; his "almost 2% above the 9 EMA" (297D7gVsLY4 1:02:42) was an example, not a
threshold — no number is applied here.

2026-12-22 (spec luk-shorts §3.3) — after today's rows, three more WORD rows when computable, same shape: QQQ against
its daily LC.LUK_INDEX_TREND_EMA EMA (-XRflzsd2H0 0:44:16 "stays under the 50 EMA", 0:50:26 "rejected at … the 50
EMA, which is a resistance level"), IWM under its 50 while QQQ holds above its own (2:05:33), and the tier counts on his
three screens (2:06:52 "more and more names are like downgraded from my like the leading"). Words only: nothing reads
these rows to gate, sort or ring.
"""
from __future__ import annotations

from typing import Optional

from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC

WORD_UNDER = "{sym}: 9 EMA under 21 — his not-favourable-for-longs read"
WORD_OVER = "{sym}: 9 EMA over 21"
WORD_NONE = "{sym}: daily bars not cached — no read"
DIST_TEXT = "{sym} {pct:+.1f}% vs its 9 EMA"
TREND_SYMBOL = "{sym}·{span}"
TREND_UNDER = "{sym} is under its {span} EMA — he calls that level resistance and expects chop (0:44:16, 0:50:26)"
TREND_OVER = "{sym} is above its {span} EMA"
TREND_DIST_TEXT = "{sym} {pct:+.1f}% vs its {span} EMA"
LAG_SYMBOL = "{lag}·{lead}"
LAG_TEXT = ("{lag} is under its {span} EMA while {lead} holds above its own — he reads {lag} lagging as a warning for "
            "longs (2:05:33)")
BREADTH_SYMBOL = "tiers"
BREADTH_TEXT = ("On his three screens now: Lead {lead} · Mediocre {mediocre} · Lag {lag}{pending} — he watches names "
                "slip from Lead toward Lag (2:06:52)")
BREADTH_PENDING = " · {n} not read yet"
TITLE = "🧭 Indices"
NOTE = ("A state word, never a gate (HIS CALL #8). He reads the Qs and IWM every day (VKNEJA5r8zw 3:47:45); 'almost 2% "
        "above the 9 EMA' (297D7gVsLY4 1:02:42) was an example, not a threshold — no number is applied here.")


def _num(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def word(sym: str, state) -> str:
    """WORD_UNDER when the 9 EMA is strictly under the 21, WORD_OVER otherwise (equal included); WORD_NONE when the
    state is None or an EMA is missing."""
    if not isinstance(state, dict):
        return WORD_NONE.format(sym=sym)
    e9, e21 = _num(state.get("ema9")), _num(state.get("ema21"))
    if e9 is None or e21 is None:
        return WORD_NONE.format(sym=sym)
    return (WORD_UNDER if e9 < e21 else WORD_OVER).format(sym=sym)


def dist_text(sym: str, state, *, pct_key: str = "dist_9_pct", ema_key: str = "ema9", text: str = DIST_TEXT,
              span=None) -> Optional[str]:
    """The close's distance to its 9 EMA as a fact ("QQQ +1.8% vs its 9 EMA"); None when it cannot be computed. The
    50 EMA row passes its own keys and words (TREND_DIST_TEXT)."""
    if not isinstance(state, dict):
        return None
    pct = _num(state.get(pct_key))
    if pct is None:
        close, e = _num(state.get("close")), _num(state.get(ema_key))
        if close is None or e is None or e == 0:
            return None
        pct = (close / e - 1.0) * 100.0
    return text.format(sym=sym, pct=pct, span=span)


def _close_vs_trend(state) -> Optional[tuple]:
    """(close, ema50) of an index state as `_D` decimals when both are numbers (ema50 > 0); else None."""
    if not isinstance(state, dict):
        return None
    c, e = _num(state.get("close")), _num(state.get("ema50"))
    if c is None or e is None or _D(e) <= 0:
        return None
    return _D(c), _D(e)


def trend_row(sym: str, state) -> Optional[dict]:
    """"{sym}·50": under (close strictly under its 50 EMA) → TREND_UNDER, else TREND_OVER (equal included — only
    "under" is his resistance read, as `word` treats the 9 / 21); None when not computable."""
    ce = _close_vs_trend(state)
    if ce is None:
        return None
    c, e = ce
    span = LC.LUK_INDEX_TREND_EMA
    return {"symbol": TREND_SYMBOL.format(sym=sym, span=span),
            "text": (TREND_UNDER if c < e else TREND_OVER).format(sym=sym, span=span),
            "dist_text": dist_text(sym, state, pct_key="dist_50_pct", ema_key="ema50", text=TREND_DIST_TEXT,
                                   span=span)}


def lag_row(lead_sym: str, lead_state, lag_sym: str, lag_state) -> Optional[dict]:
    """Only when `lag_sym`'s close is strictly under its 50 EMA AND `lead_sym`'s is strictly over its own; else None."""
    lead, lag = _close_vs_trend(lead_state), _close_vs_trend(lag_state)
    if lead is None or lag is None or not (lag[0] < lag[1]) or not (lead[0] > lead[1]):
        return None
    return {"symbol": LAG_SYMBOL.format(lag=lag_sym, lead=lead_sym),
            "text": LAG_TEXT.format(lag=lag_sym, lead=lead_sym, span=LC.LUK_INDEX_TREND_EMA), "dist_text": None}


def _count(breadth: dict, key: str) -> int:
    v = _num(breadth.get(key))
    return int(v) if v is not None and v > 0 else 0


def breadth_row(breadth) -> Optional[dict]:
    """The tier counts of the unique names on his three screens ({"lead", "mediocre", "lag", "pending"}); None when
    `breadth` is not a dict."""
    if not isinstance(breadth, dict):
        return None
    n = _count(breadth, "pending")
    return {"symbol": BREADTH_SYMBOL,
            "text": BREADTH_TEXT.format(lead=_count(breadth, "lead"), mediocre=_count(breadth, "mediocre"),
                                        lag=_count(breadth, "lag"),
                                        pending=BREADTH_PENDING.format(n=n) if n > 0 else ""),
            "dist_text": None}


def block(states: dict, breadth=None) -> dict:
    """{"title", "rows": [{"symbol", "text", "dist_text"}], "note"} — one row per LUK_INDEX_SYMBOLS, in that order (a
    symbol missing from `states` reads WORD_NONE); then, when computable, the QQQ 50 EMA row, the IWM-lagging row and
    (with `breadth`) the tier-count row. With 9 / 21-only states and no breadth the block is exactly the 2026-11 one."""
    states = states if isinstance(states, dict) else {}
    rows = []
    for sym in LC.LUK_INDEX_SYMBOLS:
        st = states.get(sym)
        rows.append({"symbol": sym, "text": word(sym, st), "dist_text": dist_text(sym, st)})
    lead_sym, lag_sym = LC.LUK_INDEX_SYMBOLS
    extra = [trend_row(lead_sym, states.get(lead_sym)),
             lag_row(lead_sym, states.get(lead_sym), lag_sym, states.get(lag_sym)),
             breadth_row(breadth)]
    rows += [r for r in extra if r is not None]
    return {"title": TITLE, "rows": rows, "note": NOTE}
