"""🕯 The ONE rule of "the trigger broke" (2026-12-01) — the predicate, the mode, the stamps, the bucket helper, the words.

WHY. Ajay 2026-12-01, on a 5-minute chart where a single wick touched the trigger and the candle closed back under it:
"For triggers Ineed the candle body to go over not the wick" · scope "Everything" · "Sure lets do it". GG's default is
"right at the break" intrabar (verified_rules E1); "sometimes I wait for the bar to close and enter in the next bar"
(S8 1:40:56) is his latitude — the body-close rule is AJAY's (🟡). UNMEASURED: the one bar-close test on file (the
2026-11-24 alt-entry arm C3) was too small to tell.

WHAT. `GC.BREAK_ON` picks the mode, read at CALL time: "wick" = a bar whose HIGH trades over the level (every byte of
the old rule); "body_close" = a CLOSED bar whose body (`GC.BREAK_BODY`: the close, or max(open, close)) sits over the
level, strictly. The five break searches (detectors.py), `entry_event` and the 🏁 grader call `over` / `bar_over` —
nothing else decides it.

STAMPS. A read made in body-close mode carries `break_on: "body_close"` (`stamp()`); a read that broke also carries
`break_close` (`read_stamp()`, the confirming bar's close — a fact about the bar, never a fill). A ring record copies
both with `copy_stamp(src)`. A word or a grade about ONE object asks `stamped(obj)`; a word about THE RULE asks
`live_is_body()`. There is deliberately no helper that answers "the live mode" when handed a missing object.

PURE. Imports constants + the standard library only; no clock, no I/O, no numeric threshold of its own.
`using()` mutates a module global — scripts and tests only, never the api or the pass.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import timedelta

from chart_maps.gajjala import constants as GC

STAMP_KEY, CLOSE_KEY = "break_on", "break_close"
WICK, BODY = GC.BREAK_MODES


# ── the mode ──────────────────────────────────────────────────────────────────────────────────────────────────────
def mode(override=None) -> str:
    """`override` when it names a mode; None → `GC.BREAK_ON` read now; anything unknown → BODY (the stricter reading:
    fail closed)."""
    if override is not None:
        return override if override in GC.BREAK_MODES else BODY
    live = GC.BREAK_ON
    return live if live in GC.BREAK_MODES else BODY


_mode_of = mode          # `over` / `bar_over` take a keyword named `mode`; this is the function under another name


@contextmanager
def using(m):
    """Run a block under mode `m` (a study of record pins the wick by name); ALWAYS restores the prior value."""
    if m not in GC.BREAK_MODES:
        raise ValueError(f"break mode {m!r} not in {GC.BREAK_MODES}")
    prior = GC.BREAK_ON
    GC.BREAK_ON = m
    try:
        yield m
    finally:
        GC.BREAK_ON = prior


def live_is_body() -> bool:
    """THE RULE as it runs now (a word about the rule, never about one object)."""
    return mode() == BODY


def stamped(obj) -> bool:
    """One read / claim / row / grade was made under the body-close rule. None, a non-dict or an unstamped dict → False
    — whatever the live mode is."""
    return isinstance(obj, dict) and obj.get(STAMP_KEY) == BODY


# ── the predicate ─────────────────────────────────────────────────────────────────────────────────────────────────
def body_px(o, c):
    """The part of the candle that must clear the level: the close ("close"), or the top of the body ("body_top")."""
    return max(o, c) if GC.BREAK_BODY == "body_top" else c


def over(o, h, c, level, *, mode=None) -> bool:
    """THE predicate. wick: the high > level · body_close: body_px(o, c) > level. Strict in both."""
    if _mode_of(mode) == WICK:
        return h > level
    return body_px(o, c) > level


def bar_over(F, i: int, level, *, mode=None) -> bool:
    """`over` on bar i of a detector Frame."""
    return over(F.o[i], F.h[i], F.c[i], level, mode=mode)


def under_stop_kills() -> bool:
    """An entry bar that traded under the stop before it closed above the trigger is invalid (unknown value → True)."""
    return GC.BREAK_BAR_UNDER_STOP != "valid"


def entry_model() -> str:
    """How the 🏁 fills a stamped row: `GC.BREAK_ENTRY_PX` when it is a known model, else the first one."""
    return GC.BREAK_ENTRY_PX if GC.BREAK_ENTRY_PX in GC.BREAK_ENTRY_PXS else next(iter(GC.BREAK_ENTRY_PXS))


# ── stamps ────────────────────────────────────────────────────────────────────────────────────────────────────────
def stamp() -> dict:
    """{} in wick · {STAMP_KEY: BODY} in body_close (the key ONLY then — a wick read keeps every byte)."""
    return {STAMP_KEY: BODY} if live_is_body() else {}


def read_stamp(close) -> dict:
    """The confirming bar's close on a read that broke."""
    return {CLOSE_KEY: close}


def copy_stamp(src) -> dict:
    """A writer's copy of the stamps of `src` — both keys when present, only from a stamped object; else {}."""
    if not stamped(src):
        return {}
    return {k: src[k] for k in (STAMP_KEY, CLOSE_KEY) if src.get(k) is not None}


def close_risk_pct(close, stop):
    """(close − stop) / close × 100 — words only; None on junk or a close ≤ 0."""
    try:
        close, stop = float(close), float(stop)
    except (TypeError, ValueError):
        return None
    if not close > 0 or stop != stop:
        return None
    return (close - stop) / close * 100


# ── the grader's buckets (pinned EQUAL to supply_demand.timeframes.resample_ohlcv by a test) ──────────────────────
def buckets(bars_1m, n=None) -> list:
    """[(label_utc, o, h, l, c)] ascending. `bars_1m` = ledger rows [(t_utc minute START, o, h, l, c, …)]. Left-closed,
    right-labelled on the n-minute clock grid (n = GC.BREAK_FRAME_MIN): the minute starting 09:30 sits in the bar
    labelled 09:35. Empty buckets are absent."""
    step = timedelta(minutes=GC.BREAK_FRAME_MIN if n is None else n)
    out: dict = {}
    for t, o, h, lo, c, *_rest in sorted(bars_1m or [], key=lambda x: x[0]):
        midnight = t.replace(hour=0, minute=0, second=0, microsecond=0)
        label = t - (t - midnight) % step + step
        cur = out.get(label)
        if cur is None:
            out[label] = (label, o, h, lo, c)
        else:
            _lab, o0, h0, l0, _c0 = cur
            out[label] = (label, o0, max(h0, h), min(l0, lo), c)
    return [v for _k, v in sorted(out.items())]


# ── words (body-close; `{…}` filled by the caller; typed ONCE here) ───────────────────────────────────────────────
WORDS = {
    "state_aplus": "A+ — every rule met, the entry bar closed {close} above the trigger {trigger}",
    "state_ready": "forming — ready: the next bar that closes above {trigger}",
    "plan_head": "Entry on a close above",
    "buy_label": "BUY close > {tx}",
    "green_ready": "ready — the next bar that closes above the trigger is the entry",
    "green_armed": "🧠 {armed} — the next bar that closes above the trigger is the entry",
    "legend_aplus": ("every rule of the setup met and the name's latest closed bar at the pass CLOSED above the trigger "
                     "— the candle body, never a wick (your rule); it rings only when that bar is fresh and inside the "
                     "A+ window, once per name and setup a day"),
    "legend_forming": ("no rule has failed yet and no bar has closed above the trigger — “ready” means the next bar "
                       "that closes above the trigger would be the entry"),
    "aplus_note": ("A+ = every rule of the setup met and the entry bar CLOSED above the trigger — the candle body, "
                   "never a wick (your rule; GG enters at the break and only sometimes waits for the close)"),
    "banner_title": "🎯 A+ — the bar closed above the trigger (your rule) · {n} · {unmeasured}",
    "push_broke": "closed {close} above the trigger {trigger} on the {frame} bar closing {hhmm} ET",
    "push_line": "closed {close} above {trigger}",
    "push_risk": " (−{risk} from the close)",
    "loud_text": ("closed {close} above the trigger {trigger} on the {frame} bar closing {at_et} ET · stop {stop} · "
                  "UNMEASURED"),
    "loud_say": "{spelled}, A plus, {words}, closed above {trigger}",
    "pot_trigger": "trigger {trigger} · enter on a close above it",
    "stop_first_reason": ("stopped before the break — the entry bar traded under the stop before it closed above the "
                          "trigger"),
    "cell_no_entry": "no {n}-minute bar closed above the trigger {lo}–{hi} ET after the alert",
    "cell_stop_first": "the bar that closed above the trigger traded under the stop first",
    "cell_under_stop": "the minute after the close above the trigger opened at or under the stop",
    "hint_no_break": "no bar has closed above its trigger",
    "lane_entry": ("market after the entry bar closes above the trigger — the candle body, never a wick (your rule; GG: "
                   "'right at the break … sometimes I wait for the bar close'); under the trigger it waits for the "
                   "tape to trade it"),
    "track_next_open": ("it fills at the open of the first 1-minute bar that starts {settle} s or more after both that "
                        "close and the alert, {lo}–{hi} ET — GG's “wait for the bar to close and enter in the next "
                        "bar”; R = that fill − the stop; an open at or under the stop is no entry"),
    "track_trigger": ("after that close it fills by GG's trade math above — the first 1-minute bar that trades at or "
                      "above the trigger; R = trigger − stop"),
    # 2026-12-01 refix: no bare "None" (the served-text guard) and no plural noun after a count ("1 of the 1 alerts")
    "track_mix": ("Rang under that rule: {n} of the {m} listed here, the first on {date}; any other keeps GG's trade "
                  "math above."),
    "track_mix_none": "Rang under that rule: 0 of the {m} listed here so far; each keeps GG's trade math above.",
}

TRACK_LINE = ("Your rule (“{ask}”): a trigger is broken only when a closed {n}-minute bar closes above it. An alert "
              "that rang under that rule: {fill}; a bar that trades under the stop before it closes above the trigger "
              "is no entry. It is never filled before it rang. Alerts from before the rule keep the grade they were "
              "given. UNMEASURED — the one bar-close test on file was too small to tell.")
RULES_LINE = ("A break = a closed {n}-minute bar that closes above the trigger — the candle body, never a wick. Your "
              "rule, not GG's default: he enters at the break and only sometimes waits for the close. An entry bar "
              "that trades under the stop before it closes above the trigger is invalid. UNMEASURED — the one "
              "bar-close test on file was too small to tell.")


def word(key: str, **kw) -> str:
    return WORDS[key].format(**kw)


def _hhmm(t) -> str:
    return t.strftime("%H:%M")


def track_line() -> str:
    """The ⓘ fold sentence of the 🏁 (built from the constants; no date)."""
    if entry_model() == "next_open":
        fill = word("track_next_open", settle=GC.BAR_SETTLE_SEC, lo=_hhmm(GC.LEDGER_FILL_FROM_ET),
                    hi=_hhmm(GC.LEDGER_FILL_TO_ET))
    else:
        fill = word("track_trigger")
    return TRACK_LINE.format(ask=GC.BREAK_ASK, n=GC.BREAK_FRAME_MIN, fill=fill)


def rules_line() -> str:
    """The ℹ️ panel sentence (minutes from GC.BREAK_FRAME_MIN)."""
    return RULES_LINE.format(n=GC.BREAK_FRAME_MIN)
