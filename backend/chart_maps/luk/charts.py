"""🥇 Luk's cards chart like 🚩 Gajjala's, with each setup's own moving averages (SPEC lukcharts rev 2 §3.1, 2026-12-23).

Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
trend" — and to "which": "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that
too with the correct moving averages on the charts".

PURE — no I/O, never raises to a caller. The board serves ONE tile key `chart` (`board_block`) built only from what the
pass already stored (the doc's daily facts, the read, the stored 5-minute bars); the other frames come from
luk.card_frames. Every period is a constants name read at CALL time (a monkeypatched constant moves the drawing):

  ↩️ pullback_reversal   daily LC.LUK_PULLBACK_DAILY_EMA + hourly LC.LUK_HOURLY_EMAS (the hourly reference = LB.hourly_ref)
  🔔 opening_range_high  no average — the first LC.LUK_ORH_CANDLE_MIN-minute candle high, LC.LUK_ORH_SWITCH_MIN-minute after
  📦 inside_day_pdh      no average — yesterday's range (band) and the day before's high / low (context lines)
  ↘️ pullback_short      daily LC.LUK_SHORT_BREAK_EMA + daily LC.LUK_SHORT_PULLBACK_EMAS
  🎢 parabolic_short     weekly LC.LUK_WEEKLY_EMA (+ the anchored VWAP on LC.LUK_PARABOLIC_TRIGGER_FRAME, card_frames)
  tiers (every card)     daily LC.LUK_TIER_EMAS · context = the rest of LD.EMA_SPANS

Visual rule: colour = the period; a solid curve = this frame's own EMA; a level = a higher frame's EMA, its frame named
in the label — and a level only on a frame holding today's bars alone (LEVEL_FRAMES: a flat daily level across ten
sessions or 130 days would say "under the 50" on days it was not). Levels are served NEAREST the last drawn close first
(the house scale guard judges lines in served order). The distance words read the PRIOR close (`facts["close"]`, the
close the rule read). Display only: no detector, gate, state, count, alert or ledger reads any of this. UNMEASURED.
"""
from __future__ import annotations

import logging
import math
import urllib.parse
from datetime import date, datetime, timedelta
from typing import Optional

from chart_maps import ema_blink as EB
from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from chart_maps.gajjala_watch import constants as WC

from . import bars as LB
from . import constants as LC
from . import daily as LD
from .variant import LUK

log = logging.getLogger("chart_maps.luk.charts")

CHARTS_ON = True                      # MINE — kill switch: False → board_block returns None → today's card
DAILY_TF = EB.DAILY_FRAME             # "1d" — the house daily token
WEEKLY_TF = "1w"                      # legend key only — no weekly frame is drawn
FRAME_ORDER = (DAILY_TF, LB.HOURLY, LB.FIVE_MIN, LB.ONE_MIN)   # big → small (the 🚩 card order rule)
MINUTE_TFS = (LB.ONE_MIN, LB.FIVE_MIN, LB.HOURLY)               # derived — the frames LB.build makes from minutes
LEVEL_FRAMES = (LB.FIVE_MIN, LB.ONE_MIN)   # MINE [C7] — the frames holding TODAY's bars only (tile_payload cuts to today)
RANK = {LB.ONE_MIN: 0, LB.FIVE_MIN: 1, LB.HOURLY: 2, DAILY_TF: 3, WEEKLY_TF: 4}
MA_TONE = "ema{period}"               # the FE CmLineTone members AND the facts' key spelling
WEEKLY_KEY = "weekly_" + MA_TONE      # the weekly fact's key spelling [C12]
SRC = "luk_ma"                        # `src` of every level this module serves (display only); served as `level_src`
DAILY_LABEL = "Daily"
FRAME_WORDS = {DAILY_TF: "daily", WEEKLY_TF: "weekly", LB.HOURLY: "hourly"}   # minute frames: "{n}-min"
MENU_MIN_LABEL = "{n}-min"            # [C13] menu label of every intraday frame
LEVEL_LABEL = "{frame} {period} EMA {px}"
HOURLY_FLUSH_LABEL = "hourly {period} EMA at the flush {px}"     # [C8]
HOURLY_ASOF_LABEL = "hourly {period} EMA as of {hhmm} {px}"      # [C8]
CURVE_LABEL = "{frame} {period} EMA"
LEGEND_NONE_TEXT = "{frame} {period} EMA — no value on file"
LEGEND_ON_FRAME_TEXT = "{frame} {period} EMA — on the {label} frame"
DIST_TEXT = {"under": "prior close {pct:.1f}% under it", "over": "prior close {pct:.1f}% over it"}   # [C6]
AS_OF_TEXT = "daily and weekly EMAs as of the close of {as_of}"
OWN_FRAME_TITLE = "{label} — the frame this setup's trigger reads"   # [C2] the menu's hover on a card's own frame
VWAP_LABEL = "anchored VWAP"
VWAP_LEGEND_TEXT = "anchored VWAP — on the {label} frame"
ORH_MARK = "ORH"
ORH_LEGEND_TEXT = "first {n}-minute candle high {px} = the trigger · {m}-minute candles from {hhmm} ET"
PREV_RANGE_LABEL = "yesterday {lo}–{hi}"
PREV2_HIGH_LABEL = "day-before high {px}"
PREV2_LOW_LABEL = "day-before low {px}"
INSIDE_LEGEND_TEXT = "yesterday {lo}–{hi} inside the day before {lo2}–{hi2}"
FLUSH_MARK_KIND, RALLY_MARK_KIND, ORH_MARK_KIND = "touch_d", "touch_s", "orb_up"
ROLE_RULE, ROLE_TIER, ROLE_CONTEXT = "rule", "tier", "context"
PENDING_KEY = "pending"
NEUTRAL_TONE = "neutral"              # the FE's existing neutral line / band tone
CLOSE_KEY = "close"                   # LD.FACT_KEYS' prior-session close (the close the short rule reads)
AS_OF_KEY = "as_of"                   # LD.FACT_KEYS' daily as-of date
HHMM_FMT = "%H:%M"
OWN_KEY_VWAP = "{tf}_{tone}"          # MINE — the legend key of the 🎢 anchored-VWAP row ("1m_vwap")

PR, ORH, IDP = LC.SETUPS
PBS, PAS = LC.LUK_SHORT_SETUPS


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def frame_word(tf: str) -> str:
    """"daily" / "weekly" / "hourly", else "{n}-min" off the LUK variant's frame minutes."""
    return FRAME_WORDS.get(tf) or MENU_MIN_LABEL.format(n=GV.frame_minutes(tf, LUK))


def option_label(tf: str) -> str:
    """The ▾ menu label [C13]: "Daily" for the daily frame, else "{n}-min" ("60-min", "5-min", "1-min")."""
    return DAILY_LABEL if tf == DAILY_TF else MENU_MIN_LABEL.format(n=GV.frame_minutes(tf, LUK))


def options() -> list:
    """[{"tf", "label"}] in FRAME_ORDER."""
    return [{"tf": tf, "label": option_label(tf)} for tf in FRAME_ORDER]


def default_tf(setup: str) -> str:
    """The frame the setup's trigger reads: 🎢 LC.LUK_PARABOLIC_TRIGGER_FRAME, ↘️ LC.LUK_SHORT_TRIGGER_FRAME, else
    LUK.primary."""
    if setup == PAS:
        return LC.LUK_PARABOLIC_TRIGGER_FRAME
    if setup == PBS:
        return LC.LUK_SHORT_TRIGGER_FRAME
    return LUK.primary


# ── which averages each setup's rule reads (the ONE table) ─────────────────────────────────────────────────────────
def rule_mas(setup: str) -> tuple:
    """((frame_tf, period), …) the setup's own rule reads — read at CALL time."""
    table = {
        PR: ((DAILY_TF, LC.LUK_PULLBACK_DAILY_EMA),) + tuple((LB.HOURLY, p) for p in LC.LUK_HOURLY_EMAS),
        ORH: (),
        IDP: (),
        PBS: ((DAILY_TF, LC.LUK_SHORT_BREAK_EMA),) + tuple((DAILY_TF, p) for p in LC.LUK_SHORT_PULLBACK_EMAS),
        PAS: ((WEEKLY_TF, LC.LUK_WEEKLY_EMA),),
    }
    return tuple(table.get(setup, ()))


def tier_mas(setup: str) -> tuple:
    """The daily LC.LUK_TIER_EMAS minus the rule's own."""
    rule = set(rule_mas(setup))
    return tuple(m for m in ((DAILY_TF, p) for p in LC.LUK_TIER_EMAS) if m not in rule)


def context_mas(setup: str) -> tuple:
    """The rest of the daily spans the facts hold (LD.EMA_SPANS) — minus the rule's and the tier's."""
    taken = set(rule_mas(setup)) | set(tier_mas(setup))
    return tuple(m for m in ((DAILY_TF, p) for p in LD.EMA_SPANS) if m not in taken)


def _pos(x) -> Optional[float]:
    """A finite positive float, else None (bools are not prices)."""
    if isinstance(x, bool):
        return None
    v = GT._f(x)
    return v if v is not None and math.isfinite(v) and v > 0 else None


def ma_value(facts: dict, frame_tf: str, period: int, hourly: Optional[dict] = None) -> Optional[float]:
    """The STORED value of one average — never computed here. Daily: the fact of that span (only a span LD.EMA_SPANS
    holds); weekly: the weekly fact (only LC.LUK_WEEKLY_EMA); hourly: the `hourly` reference card_frames built. Anything
    else, a non-finite or a non-positive value → None."""
    facts = facts if isinstance(facts, dict) else {}
    try:
        p = int(period)
    except (TypeError, ValueError):
        return None
    if frame_tf == DAILY_TF:
        return _pos(facts.get(MA_TONE.format(period=p))) if p in LD.EMA_SPANS else None
    if frame_tf == WEEKLY_TF:
        return _pos(facts.get(WEEKLY_KEY.format(period=p))) if p == LC.LUK_WEEKLY_EMA else None
    if frame_tf == LB.HOURLY:
        return _pos(hourly.get(MA_TONE.format(period=p))) if isinstance(hourly, dict) else None
    return None


def level_label(frame_tf: str, period: int, v: float, hourly: Optional[dict] = None) -> str:
    """"daily 50 EMA 24.10"; hourly → "… at the flush …" or "… as of HH:MM …" (the reference's own bar) [C8]."""
    if frame_tf == LB.HOURLY and isinstance(hourly, dict):
        if hourly.get("at_flush"):
            return HOURLY_FLUSH_LABEL.format(period=period, px=GT._px(v))
        return HOURLY_ASOF_LABEL.format(period=period, hhmm=GT._hhmm(hourly.get("bar_t")) or "—", px=GT._px(v))
    return LEVEL_LABEL.format(frame=frame_word(frame_tf), period=period, px=GT._px(v))


# ── what a frame draws ─────────────────────────────────────────────────────────────────────────────────────────────
def levels(setup: str, facts: dict, *, tf: str, hourly: Optional[dict] = None,
           ref_close: Optional[float] = None) -> list:
    """The rule's higher-frame averages as flat levels on `tf` — only on LEVEL_FRAMES [C7], only a frame ranked above
    `tf`, only with a stored value. Tier and context averages are never levels. Served nearest `ref_close` first (the
    close of the frame's last drawn bar — a drawing input, never printed) [C4]; no usable `ref_close` → table order."""
    if tf not in LEVEL_FRAMES:
        return []
    out = []
    for frame_tf, p in rule_mas(setup):
        if RANK.get(frame_tf, -1) <= RANK.get(tf, -1):
            continue
        v = ma_value(facts, frame_tf, p, hourly)
        if v is None:
            continue
        out.append({"price": v, "label": level_label(frame_tf, p, v, hourly), "tone": MA_TONE.format(period=p),
                    "text": GT._px(v), "src": SRC})
    rc = _pos(ref_close)
    if rc is not None:
        out = sorted(out, key=lambda ln: abs(ln["price"] - rc))
    return out


def setup_lines(setup: str, facts: dict, *, tf: str) -> list:
    """📦 inside day on LEVEL_FRAMES: the day before's high / low as context lines (never move the scale)."""
    if setup != IDP or tf not in LEVEL_FRAMES:
        return []
    facts = facts if isinstance(facts, dict) else {}
    out = []
    for key, label in (("prev2_high", PREV2_HIGH_LABEL), ("prev2_low", PREV2_LOW_LABEL)):
        v = _pos(facts.get(key))
        if v is not None:
            out.append({"price": v, "label": label.format(px=GT._px(v)), "tone": NEUTRAL_TONE, "text": GT._px(v),
                        "ctx": True, "src": SRC})
    return out


def setup_bands(setup: str, facts: dict, *, tf: str) -> list:
    """📦 inside day on LEVEL_FRAMES: yesterday's range as one neutral band (both ends finite, low < high)."""
    if setup != IDP or tf not in LEVEL_FRAMES:
        return []
    facts = facts if isinstance(facts, dict) else {}
    lo, hi = _pos(facts.get("prev_low")), _pos(facts.get("prev_high"))
    if lo is None or hi is None or not lo < hi:
        return []
    return [{"kind": NEUTRAL_TONE, "lo": lo, "hi": hi, "label": PREV_RANGE_LABEL.format(lo=GT._px(lo), hi=GT._px(hi))}]


def _open_plus(d, minutes) -> datetime:
    """The regular open (daytrading.data.ET_RTH_OPEN, the house clock) of day `d` + `minutes`."""
    from daytrading.data import ET_RTH_OPEN
    return datetime.combine(d, ET_RTH_OPEN) + timedelta(minutes=float(minutes))


def _orh_stamp(session, minutes) -> Optional[str]:
    try:
        d = LB._as_date(session)
    except (TypeError, ValueError):
        return None
    return _open_plus(d, minutes).strftime(LB.STAMP_FMT)


def setup_marks(setup: str, read: dict, bars: list, *, tf: str, session) -> list:
    """↩️ ▲ on the flush candle, ↘️ ▼ on the rally candle (the read's `touch_bar_t`), 🔔 "ORH" on the first regular
    candle of the 1- / 5-minute frame. Each through GT._on_bars: a stamp that is not a served bar draws nothing."""
    read = read if isinstance(read, dict) else {}
    rf = read.get("facts") if isinstance(read.get("facts"), dict) else {}
    touch = rf.get("touch_bar_t")
    marks = []
    if setup == PR and touch:
        marks.append({"date": touch, "kind": FLUSH_MARK_KIND})
    elif setup == PBS and touch:
        marks.append({"date": touch, "kind": RALLY_MARK_KIND})
    elif setup == ORH:
        mins = {LB.ONE_MIN: LC.LUK_ORH_CANDLE_MIN, LB.FIVE_MIN: LC.LUK_ORH_SWITCH_MIN}.get(tf)
        stamp = _orh_stamp(session, mins) if mins is not None else None
        if stamp:
            marks.append({"date": stamp, "kind": ORH_MARK_KIND, "label": ORH_MARK})
    return GT._on_bars(marks, list(bars or []))


def curve_labels(tf: str) -> dict:
    """{tone: "5-min 9 EMA", …} for the frame's own 9 / 21 curves (GB.EMA_TONES)."""
    return {tone: CURVE_LABEL.format(frame=frame_word(tf), period=period) for tone, _l, period in GB.EMA_TONES}


def relabel(curves: list, tf: str) -> list:
    """Copies of `curves`, each 9 / 21 curve labelled with its frame; other tones untouched."""
    names = curve_labels(tf)
    out = []
    for c in curves or []:
        if not isinstance(c, dict):
            continue
        c2 = dict(c)
        if c2.get("tone") in names:
            c2["label"] = names[c2["tone"]]
        out.append(c2)
    return out


def _dist(facts: dict, v: float) -> Optional[str]:
    close = _pos(facts.get(CLOSE_KEY))
    if close is None:
        return None
    pct = abs(close / v - 1) * 100
    return DIST_TEXT["under" if close < v else "over"].format(pct=pct)


def _own_items(setup: str, facts: dict, read: Optional[dict]) -> list:
    """The setup's own line in the legend (after the averages)."""
    read = read if isinstance(read, dict) else {}
    if setup == ORH:
        trig = _pos(read.get("trigger"))
        if trig is None:
            return []
        hhmm = _open_plus(date.min, LC.LUK_ORH_SWITCH_MIN).strftime(HHMM_FMT)
        text = ORH_LEGEND_TEXT.format(n=LC.LUK_ORH_CANDLE_MIN, px=GT._px(trig), m=LC.LUK_ORH_SWITCH_MIN, hhmm=hhmm)
        return [{"key": ORH, "tone": None, "text": text, "dist_text": None, "role": ROLE_RULE}]
    if setup == IDP:
        vals = {k: _pos(facts.get(k)) for k in ("prev_low", "prev_high", "prev2_low", "prev2_high")}
        if any(v is None for v in vals.values()):
            return []
        text = INSIDE_LEGEND_TEXT.format(lo=GT._px(vals["prev_low"]), hi=GT._px(vals["prev_high"]),
                                         lo2=GT._px(vals["prev2_low"]), hi2=GT._px(vals["prev2_high"]))
        return [{"key": IDP, "tone": None, "text": text, "dist_text": None, "role": ROLE_RULE}]
    if setup == PAS:
        tf = LC.LUK_PARABOLIC_TRIGGER_FRAME
        return [{"key": OWN_KEY_VWAP.format(tf=tf, tone=WC.VWAP_TONE), "tone": WC.VWAP_TONE,
                 "text": VWAP_LEGEND_TEXT.format(label=option_label(tf)), "dist_text": None, "role": ROLE_RULE}]
    return []


def legend(setup: str, facts: dict, *, hourly: Optional[dict] = None, read: Optional[dict] = None) -> list:
    """Items {key, tone, text, dist_text, role}: the rule's averages, the tier's, the context's, then the setup's own
    line. A value → the same words its level carries (+ the prior close's distance for a daily / weekly one [C6]); an
    hourly average with no value → "on the 60-min frame"; a daily / weekly one with no value → "no value on file".
    Empty facts → the one pending row. `read` (the card's read) feeds the 🔔 trigger words only."""
    facts = facts if isinstance(facts, dict) else {}
    if not facts:
        return [{"key": PENDING_KEY, "tone": None, "text": LD.PENDING_TEXT, "dist_text": None, "role": None}]
    items = []
    for role, mas in ((ROLE_RULE, rule_mas), (ROLE_TIER, tier_mas), (ROLE_CONTEXT, context_mas)):
        for frame_tf, p in mas(setup):
            tone = MA_TONE.format(period=p)
            v = ma_value(facts, frame_tf, p, hourly)
            dist = None
            if v is not None:
                text = level_label(frame_tf, p, v, hourly)
                if frame_tf != LB.HOURLY:
                    dist = _dist(facts, v)
            elif frame_tf == LB.HOURLY:
                text = LEGEND_ON_FRAME_TEXT.format(frame=frame_word(frame_tf), period=p,
                                                   label=option_label(LB.HOURLY))
            else:
                text = LEGEND_NONE_TEXT.format(frame=frame_word(frame_tf), period=p)
            items.append({"key": f"{frame_tf}_{tone}", "tone": tone, "text": text, "dist_text": dist, "role": role})
    return items + _own_items(setup, facts, read)


def axis_of(session, tf: str, bars: list, end=None) -> Optional[dict]:
    """The 04:00 ET clock axis (gajjala_watch.build.axis) of a 1- / 5-minute frame with bars; the hourly and daily
    frames, no bars, or any fault → None (the index axis)."""
    if tf not in MINUTE_TFS or tf == LB.HOURLY or not bars:
        return None
    try:
        from chart_maps.gajjala_watch import build as WB
        return WB.axis(session, GV.frame_minutes(tf, LUK), bars, end or WB.axis_end(session, bars))
    except Exception as exc:                                   # noqa: BLE001 — the index axis then
        log.debug("luk charts: axis unavailable: %s", type(exc).__name__)
        return None


def frames_path(sym: str, setup: str) -> str:
    """The card's frames GET (luk.card_frames.API_PATH), symbol and setup percent-quoted [C18]."""
    return (f"{LUK.api_base}/frames/{urllib.parse.quote(str(sym), safe='')}"
            f"?setup={urllib.parse.quote(str(setup), safe='')}")


def _last_close(bars) -> Optional[float]:
    for b in reversed(list(bars or [])):
        v = _pos(b.get("c")) if isinstance(b, dict) else None
        if v is not None:
            return v
    return None


def board_block(doc: dict, setup: str, read: dict, bars: list) -> Optional[dict]:
    """The tile's `chart` key — off the stored doc only (no fetch). Holds no bars, curves or blinker: the tile's own
    keys are not touched and not duplicated. `CHARTS_ON` False or any fault → None (today's card)."""
    if not CHARTS_ON:
        return None
    try:
        doc = doc if isinstance(doc, dict) else {}
        facts = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
        sym = str(doc.get("symbol") or "").upper()
        session = doc.get("date")
        bars = list(bars or [])
        tf = LUK.primary
        dtf = default_tf(setup)
        as_of = facts.get(AS_OF_KEY)
        return {"tf": tf, "label": option_label(tf), "default_tf": dtf,
                "own_title": OWN_FRAME_TITLE.format(label=option_label(dtf)),
                "options": options(), "order": list(FRAME_ORDER), "live_tfs": list(MINUTE_TFS),
                "axis": axis_of(session, tf, bars),
                "curve_labels": curve_labels(tf), "level_src": SRC,
                "lines": (levels(setup, facts, tf=tf, ref_close=_last_close(bars))
                          + setup_lines(setup, facts, tf=tf)),
                "bands": setup_bands(setup, facts, tf=tf),
                "markers": setup_marks(setup, read, bars, tf=tf, session=session),
                "legend": legend(setup, facts, read=read),
                "as_of_text": AS_OF_TEXT.format(as_of=as_of) if as_of else None,
                "frames_path": frames_path(sym, setup)}
    except Exception as exc:                                   # noqa: BLE001 — today's card then
        log.debug("luk charts: board block unavailable: %s", type(exc).__name__)
        return None


__all__ = ["CHARTS_ON", "DAILY_TF", "WEEKLY_TF", "FRAME_ORDER", "MINUTE_TFS", "LEVEL_FRAMES", "RANK", "MA_TONE",
           "WEEKLY_KEY", "SRC", "frame_word", "option_label", "options", "default_tf", "rule_mas", "tier_mas",
           "context_mas", "ma_value", "level_label", "levels", "setup_lines", "setup_bands", "setup_marks",
           "curve_labels", "relabel", "legend", "axis_of", "frames_path", "board_block"]
