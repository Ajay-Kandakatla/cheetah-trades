"""🚩 gajjala_setup — the push gate, the claim, the wording and the send (BUILD_SPEC §3.8, 2026-10-13).

WHAT RINGS. An A+ only: every rule of a setup met AND the entry bar printed — the detector's `state == "aplus"` on
the latest CLOSED bar of the frame it was read on (5-minute; the ➖ Fade may be read on 15-minute). Each A+ is its own
push, once per (symbol, setup, ET trading day). A "long flag", a "near-kiss" or a "B — imperfect" VCP is never A+ and
never rings (Ajay round C), and is refused here too. K11 (2026-10-21, GG VR 0.4 — Ajay "keep what ever Gajjala says"):
today's volume under his 1M floor (or unknown) makes the read "broke — not A+" in detectors.k11_gate BEFORE this gate
sees it, so it is never a candidate here: no claim, no push, no 🏁 row, no 🚩 lane entry.

WHEN (DECISIONS). 09:45–16:00 and 16:00–20:00 ET; never 09:30–09:45 (GG S8 14:41 "I don't take trades for the first
15 minutes" — the 09:45 is derived from NO_TRADE_AFTER_OPEN_MIN, never typed); never pre-market (an entry bar that
STARTS before 09:30 is suppressed_premarket); silent on closed days (checked before any claim, and again at the
sender: market_hours.gate MARKET kind). NYSE half days close 13:00 with the extended session ending 17:00 (the house
table supply_demand.timeframes.HALF_DAYS).

SHADOW FIRST (DECISIONS round A). `GAJJALA_PUSH_MODE = "shadow"`: the identical gate runs, every would-push A+ is
CLAIMED under the "SHADOW:" prefix (the medical precedent, catalysts/medical/alerts.SHADOW_CLAIM_PREFIX, imported —
one definition), stored in `gajjala_alerts` with state "shadow" and the payload it WOULD have sent, counted on the
/alerts pass row as "shadow — not sent" — and the sender is NEVER called. "live" is Ajay's flip, after the WP6
250-session study reads. Any other value is treated as shadow (fail closed). A live claim also checks the shadow key,
so a flip mid-session never rings an A+ the shadow already recorded that day.

LIVE SINCE 2026-10-16 (Ajay: "you alert me when that happens" — DECISIONS10 D1). The shadow branch stays: a flip back is
one word. The A+ entry body leads with the trigger and the stop (AMENDMENTS10 F9 — numbers first on the lock screen), then
the setup's entry in the words of his rules (ENTRY_WORDS) and, when today's 🧠 potential of the same (symbol, setup) rang,
the time it rang (DECISIONS10 D2).

LEDGER (`gajjala_alerts`). `GG:{date}|{SYM}|{setup}` (live) / `SHADOW:GG:…` (shadow) = the once-a-day claim. An A+
that does not ring for a window, a late bar, a halt or exhaustion is recorded under `{key}#{state}` — it never
consumes the day's claim, so a fresh A+ later the same day still can.

UNMEASURED. Every body ends "UNMEASURED — his setup, not a buy signal". Nothing here trades, sizes or enters a lane.

THE 1-MINUTE PAGE (2026-10-27, BUILD_SPEC27 §3.5 — Ajay "do the same logic of Gajjalas but on 1 min candles"): the SAME
gate runs for a `variant.Variant` read off the store (`V.of(store)`): its claim prefix ("GG1:…" / "SHADOW:GG1:…"), its
push kind / sender / mode switch (GAJJALA_1M_PUSH_MODE — shadow 2026-10-27 … 2026-10-28: recorded, never sent; LIVE since
2026-10-29, Ajay: "Only give me Gajjalas chart notifications from both tabs"), its tab in the url, and its freshness
clock (one 1-minute cadence + BAR_SETTLE_SEC). GG5 (today's tab) keeps every byte. THE SHADOW-KEY GUARD STAYS on the live
path: a live claim refuses a key whose `SHADOW:GG1:` twin is already on file, so an A+ the shadow recorded earlier the
same day never rings after the flip (no double record, no late ring).

FACTS ON THE 1-MINUTE A+ (2026-11-11, proposal #3 ADDITIVE — Ajay: "Also apply your proposal too"): on the one-minute
page ONLY (V.GG1), `compose(..., last_px=...)` adds ONE clause right after the stop bit: where the last price sits vs the
trigger and how much of GG's +R target (constants.LEDGER_R_MULT, ledger.plan_of's R) is left — CHASE_TEXT, or
CHASE_PAST_TEXT once the last price is at or over the target. Facts only: no threshold, no verdict word, no gate. GG5
bytes never move and 🧪 GGA's shadow records never carry it (2026-11-11: the clause is built on GG1 alone); the 1-minute
push mode and its toggle are untouched.

🕯 BODY-CLOSE STAMPS (2026-12-01, Ajay: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it"):
every record run_pass writes for an A+ (the claim, the SHADOW: claim, each `#state` refusal) copies the read's own
`break_on` / `break_close` (break_rule.copy_stamp — the keys ONLY when the read carries them, so a wick read's record
keeps every byte). `compose` words the break by the READ's own stamp (break_rule.stamped): a stamped read with its
`break_close` says "closed C above the trigger T …" and its stop risk is measured from that close; anything else says
today's words, byte for byte. Which bar counts moved into the detectors; no gate, window, clock, count, refusal or
keep-set here reads a stamp. UNMEASURED.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, time as dtime, timedelta
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from catalysts.medical.alerts import SHADOW_CLAIM_PREFIX
from catalysts.medical.reaction import rth_close_time
from daytrading.data import ET_AFTERHOURS_CLOSE, ET_RTH_OPEN
from supply_demand.timeframes import HALF_DAYS

from . import constants as GC
from . import variant as V
from . import loud as LOUD                                 # 🔊 2026-11-30 — the send-time delivery hint (loud Mac alerts)
from . import break_rule as BR                           # 🕯 2026-12-01 — the body-close stamps and words (imports constants only)
from chart_maps.gajjala_watch import constants as WC     # 2026-11-17: the 👀 Watch tab the A+ push opens (WC imports only sys + GC — no cycle)

log = logging.getLogger("chart_maps.gajjala.alerts")

ET = ZoneInfo("America/New_York")
KIND = GC.PUSH_KIND
# NYSE half days (supply_demand/timeframes.py, the HALF_DAYS comment): the regular close is the house calendar's
# (catalysts.medical.reaction.rth_close_time — 16:00, 13:00 on a half day; imported, not retyped) and the extended
# session ends 17:00 ET — the one copy of that number. (The ⚡ burst module's 13:00 is the same number, but its
# source guard keeps it out of every gate.)
HALF_DAY_AH_CLOSE = dtime(17, 0)
# A+ older than this when the pass reads it is "late", never rung: one pass cadence + the settle time. The cron reads
# the bar that closed at :00/:05 at minute 1 (≈ 60–90 s old); the NEXT pass sees it ≈ 6 minutes old. resample drops
# empty buckets, so on a thin after-hours name the frame's own "latest" bar can be hours old — the clock, not the
# frame, decides "fresh".
MAX_ENTRY_AGE_SEC = GC.PASS_CADENCE_SEC + GC.BAR_SETTLE_SEC
FRAME_MINUTES = {"5m": 5, "15m": 15, "1m": 1}               # 2026-10-27: "1m" appended (the 1-minute page's frame)
SETUP_META = {k: (e, label) for k, e, label in GC.SUBS}
UNMEASURED_TAIL = "UNMEASURED — his setup, not a buy signal"
AH_TAG = "after-hrs · he uses limit orders and less size outside RTH (S8 1:16:35)"
SHADOW_NOTE = "shadow — not sent"
# 🎯 the setup's entry in GG's own words (Ajay 2026-10-16: "LIke for some he says we need to make sure EMA is kissed you
# alert me when that happens") — ONE clause per setup in the A+ entry body: what the detector checked before the A+
# and the level it broke, in verified_rules.json's words (rule ids on each line; status in docs/gajjala/entry_live_2026_10_16.md).
# {fast} / {slow} = orderflow.signals EMA_FAST / EMA_SLOW, filled at CALL time. Never typed elsewhere — the FE never composes them.
# AMENDMENTS10 F5: bull_flag drops "after the pole", horizontal_fade says "quiet sideways" (K6_TIGHT is Ajay's number, not GG's words).
ENTRY_WORDS = {
    "bull_flag": "Quiet shallow flag; entry = the top of the pullback bar",  # BF2 (S8 21:45–24:37 "very shallow pullback with less volume"), BF7 (S9 1:59:24 "entry at the top of the pullback bar")
    "kiss_fly": "Kissed and honored the {fast} EMA; entry = the kiss bar's high",  # KF1 (S8 31:33 "honors the 9 EMA whenever it pulls back"), KF2 (S8 31:33–32:41 entry = the high of the kiss bar); detectors.kiss + k5a_honor
    "horizontal_fade": "{fast} and {slow} EMA merged on a quiet sideways base; entry = the new highs",  # HF1 (S8 32:49–33:50 "when the 9 EMA and 21 EMA merge"), HF3 (S8 33:27 "takes the new highs … this would be my entry"); HF_TRIGGER base_high
    "intraday_vcp": "Each cycle tighter, holding the {slow} EMA; entry = the top of the previous cycle highs",  # VCP1 (S8 33:50–34:37 "honors the 21 EMA … the volatility contracts in each cycle"), VCP2 (S8 33:50–34:37 "top of the previous cycle highs")
    "reversal_squeeze": "Tennis-ball reversal after a failed try at the highs; entry = the highs after the quiet base",  # no first-hand entry rule on file: RS2 (2+ sources, S8 35:02 "tennis ball action"), RS4 (2+ sources, S8 34:43, no quote) — the detector criteria k8_tennis / k8_failed / k8_base_len in plain words
}
# 2026-11-11 proposal #3 (ADDITIVE): the 1-minute A+ body's chase facts — {px} the last price on the broker grid, {pct} the
# signed % vs the trigger, {r} the R left to the +{m}R target (m = GC.LEDGER_R_MULT). GG1 only (never GG5 / GGA); no threshold.
CHASE_TEXT = "last {px} · {pct} vs the trigger · {r}R left to +{m}R"
CHASE_PAST_TEXT = "last {px} · {pct} vs the trigger · already past +{m}R"
# 🎯 2026-11-17 — Ajay: "Push new Apluses immediately in to watch list and an alert for me please Missed AKAN and GP".
# The A+ entry title LEADS with 🎯 A+ (the lock screen's first glyphs; == gajjala_watch.payload.APLUS_TEXT, a test pins
# equality) and the tap opens the 👀 Watch tab on that name (WC.TAB — never WC.API_PATH). Body / items / tag / kind unchanged.
APLUS_TITLE_LEAD = "🎯 A+"
TITLE_TEXT = "{lead} · {sym} · {emoji} {label}"          # e.g. "🎯 A+ · AKAN · 🎾 Reversal Squeeze"
ENTRY_URL = "/chart-maps?tab={tab}&focus={sym}"           # the 👀 Watch (no sub); push/recent.ITEM_URL_BY_KIND carries the same string
POTENTIAL_RANG_TEXT = "🧠 potential rang {at} ET"      # DECISIONS10 D2 — only when today's 🧠 potential of the same key RANG
_HHMM = re.compile(r"\d\d:\d\d")
# A+ that never ring: the state each refusal is recorded (and counted) as.
WINDOW_STATES = ("suppressed_premarket", "suppressed_first15", "suppressed_window")
COUNT_KEYS = ("aplus", "pushed", "shadow", "shadow_mode", "shadow_session", "suppressed_premarket",
              "suppressed_first15", "suppressed_window", "suppressed_closed", "suppressed_halt",
              "suppressed_exhausted", "not_aplus_variant", "claimed_before", "late", "no_target", "failed", "dry",
              "awaiting_answer",
              "no_risk",           # 2026-10-20: an A+ whose trigger is not above its stop — ledger.plan_of ≠ ok — recorded "#no_risk", never rung
              "broker_flagged")   # 🚫 2026-10-17 (DECISIONS12 D4): names read this pass that are on his broker list (any state) — informational, never a gate


# ── mode ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def push_mode(variant=None) -> str:
    """"live" only when constants.py says exactly that; anything else is shadow (fail closed). Read at CALL time.
    `variant` (2026-10-27): GG5 reads GAJJALA_PUSH_MODE as always; another variant reads its own switch."""
    if not V.is_gg5(variant):
        return V.push_mode(variant)
    return "live" if GC.GAJJALA_PUSH_MODE == "live" else "shadow"


def max_entry_age_sec(variant=None) -> int:
    """The freshness window of an entry bar: GG5 = the module's MAX_ENTRY_AGE_SEC (read at call time); another variant
    = its own cadence + BAR_SETTLE_SEC (the 1-minute page: 60 + 30 = 90 s) — the same formula, its own clock."""
    if V.is_gg5(variant):
        return MAX_ENTRY_AGE_SEC
    return V.cadence_sec(variant) + GC.BAR_SETTLE_SEC


def claim_key(session, sym: str, setup: str, variant=None) -> str:
    """Once per (symbol, setup, ET trading day) — HIS CALL 11. "GG:…" on GG5, the variant's prefix otherwise ("GG1:…")."""
    d = session.isoformat() if isinstance(session, (date, datetime)) else str(session)
    return f"{V.of(variant).claim_prefix}:{d}|{(sym or '').upper()}|{setup}"


def shadow_key(session, sym: str, setup: str, variant=None) -> str:
    return SHADOW_CLAIM_PREFIX + claim_key(session, sym, setup, variant)


# ── the clock ─────────────────────────────────────────────────────────────────────────────────────────────────────
def bar_close_et(stamp) -> Optional[datetime]:
    """An ET bar stamp ("YYYY-MM-DD HH:MM" = the bar's CLOSE, bars.py) or a datetime → an aware ET datetime."""
    if isinstance(stamp, datetime):
        return stamp.replace(tzinfo=ET) if stamp.tzinfo is None else stamp.astimezone(ET)
    if isinstance(stamp, str) and len(stamp) >= 16:
        try:
            return datetime.strptime(stamp[:16], "%Y-%m-%d %H:%M").replace(tzinfo=ET)
        except ValueError:
            return None
    return None


def _session_iso(session) -> str:
    return session.isoformat() if isinstance(session, (date, datetime)) else str(session)


def _closes(session) -> tuple:
    """(regular close, extended close) of `session` as ET times — half days per the house table."""
    iso = _session_iso(session)[:10]
    rth = rth_close_time(date.fromisoformat(iso))
    return rth, (HALF_DAY_AH_CLOSE if iso in HALF_DAYS else ET_AFTERHOURS_CLOSE)


def window_reason(bar_t_et, session, frame: str) -> Optional[str]:
    """None when an entry bar closing at `bar_t_et` may ring, else why not. The bar is judged by its START (label −
    frame length): a bar that started before 09:30 is pre-market (HIS CALL 12); one that started before
    09:30 + NO_TRADE_AFTER_OPEN_MIN is in his first 15 minutes; one closing after the extended close is outside
    both windows."""
    label = bar_close_et(bar_t_et)
    if label is None:
        return "suppressed_window"
    d = label.date()
    rth_open = datetime.combine(d, ET_RTH_OPEN, tzinfo=ET)
    push_open = rth_open + timedelta(minutes=GC.NO_TRADE_AFTER_OPEN_MIN)
    _rth_close, ah_close_t = _closes(session)
    ah_close = datetime.combine(d, ah_close_t, tzinfo=ET)
    start = label - timedelta(minutes=FRAME_MINUTES.get(frame, FRAME_MINUTES["5m"]))
    if start < rth_open:
        return "suppressed_premarket"
    if start < push_open:
        return "suppressed_first15"
    if label > ah_close:
        return "suppressed_window"
    return None


def is_after_hours_bar(bar_t_et, session, frame: str) -> bool:
    """The entry bar started at or after the regular close (16:00; 13:00 on a half day)."""
    label = bar_close_et(bar_t_et)
    if label is None:
        return False
    rth_close_t, _ = _closes(session)
    start = label - timedelta(minutes=FRAME_MINUTES.get(frame, FRAME_MINUTES["5m"]))
    return start >= datetime.combine(label.date(), rth_close_t, tzinfo=ET)


# ── which A+ may ring ─────────────────────────────────────────────────────────────────────────────────────────────
def _as_of(frames, frame: str) -> Optional[str]:
    """The latest CLOSED bar of THAT frame (bars.Frames.as_of_bar_t, or a plain {"5m": t, "15m": t} map)."""
    m = getattr(frames, "as_of_bar_t", None)
    if m is None and isinstance(frames, dict):
        m = frames.get("as_of_bar_t", frames)
    return (m or {}).get(frame) if isinstance(m, dict) else None


def is_fresh(read: dict, now, variant=None) -> bool:
    """The entry bar closed no more than max_entry_age_sec(variant) before `now` (and not after it)."""
    close, at = bar_close_et((read or {}).get("entry_bar_t")), bar_close_et(now)
    if close is None or at is None:
        return False
    return 0 <= (at - close).total_seconds() <= max_entry_age_sec(variant)


def pushable(read: dict, frames, now=None, variant=None) -> bool:
    """A+ on the latest closed bar OF ITS OWN FRAME (a 15-minute Fade is judged against the 15-minute clock) AND, when
    `now` is given, that bar closed within MAX_ENTRY_AGE_SEC of the pass. An A+ found on an older bar (host sleep, a
    catch-up pass, a thin name whose latest bar is hours old, a 15-minute bar the previous pass already saw) is
    "late", never rung."""
    if not isinstance(read, dict) or read.get("state") != "aplus" or not read.get("entry_bar_t"):
        return False
    if read["entry_bar_t"] != _as_of(frames, read.get("frame") or V.of(variant).primary):
        return False
    return now is None or is_fresh(read, now, variant)


def _bars_after(resume_et, bar_t_et, frame: str) -> Optional[int]:
    """Closed bars of the frame from a halt's resumption through the entry bar (the entry bar counts as 1)."""
    label = bar_close_et(bar_t_et)
    res = None
    if isinstance(resume_et, str):                              # context.last_resume_et: an ET ISO stamp
        try:
            res = datetime.fromisoformat(resume_et)
        except ValueError:
            res = None
    res = bar_close_et(res) if res is not None else None
    if label is None or res is None:
        return None
    if label <= res:
        return 0
    step = 60 * FRAME_MINUTES.get(frame, FRAME_MINUTES["5m"])
    secs = (label - res).total_seconds()
    return int(-(-secs // step))                                 # ceil


def extra_suppression(read: dict, ctx: Optional[dict], session) -> Optional[str]:
    """The two OFF-by-default suppressions (STRATEGY_SPEC D-HALT / D-AH; constants.OFF_BY_DEFAULT). None = off.
    HALT_CALM_BARS = N → an A+ whose entry bar closes within N bars of the last halt's resumption.
    AH_EXHAUSTION_MAX_PCT = X → an after-hours A+ on a name whose regular session ran more than X%."""
    ctx = ctx or {}
    n = GC.HALT_CALM_BARS
    if n is not None and ctx.get("last_halt_resume_et"):
        k = _bars_after(ctx["last_halt_resume_et"], read.get("entry_bar_t"), read.get("frame") or "5m")
        if k is not None and k <= n:
            return "suppressed_halt"
    x = GC.AH_EXHAUSTION_MAX_PCT
    if x is not None and is_after_hours_bar(read.get("entry_bar_t"), session, read.get("frame") or "5m"):
        reg = ctx.get("reg_gain_pct")
        if isinstance(reg, (int, float)) and reg > x:
            return "suppressed_exhausted"
    return None


# ── wording ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _px(x) -> str:
    from .tab import _px as tab_px                              # one price formatter for the card and the push
    return tab_px(x)


def entry_words(setup: str) -> str:
    """DECISIONS10 D2 — the setup's entry in GG's words, the EMA lengths from the constants at CALL time; "" for an
    unknown setup (the clause is left out — never a guessed word)."""
    t = ENTRY_WORDS.get(setup) if isinstance(setup, str) else None
    return t.format(fast=GC.EMA_FAST, slow=GC.EMA_SLOW) if isinstance(t, str) else ""


def potential_rang_at(store, session, sym: str, setup: str) -> Optional[str]:
    """DECISIONS10 D2 — "HH:MM" when today's 🧠 potential of (sym, setup) RANG (`push.state` "pushed" and a "HH:MM"
    `push.at_et`), else None. Its own try: a read fault is no clause, never a skipped push. One find_one, only for an A+
    that passed every refusal and the dry gate."""
    if store is None:
        return None
    try:
        doc = store.get_potential(session, (sym or "").upper(), setup)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: potential read failed for %s %s: %s", sym, setup, type(exc).__name__)
        return None
    push = doc.get("push") if isinstance(doc, dict) else None
    if not isinstance(push, dict) or push.get("state") != "pushed":
        return None
    at = push.get("at_et")
    return at if isinstance(at, str) and _HHMM.fullmatch(at) else None


def chase_text(trigger, stop, last_px) -> str:
    """2026-11-11 proposal #3 — the chase facts of one A+ (CHASE_TEXT / CHASE_PAST_TEXT), or "" when `last_px` is not a
    finite number > 0 (None / NaN / inf / bool / 0 → no clause) or the plan is not ledger.plan_of "ok" (no_risk /
    no_plan → no clause). R = trigger − stop; R left = (trigger + LEDGER_R_MULT × R − last) / R in exact decimals;
    ≤ 0 → "already past". Pure; never raises."""
    from . import ledger as LG
    last = LG._num(last_px)
    if last is None or last <= 0:
        return ""
    plan, r = LG.plan_of(trigger, stop)
    if plan != LG.PLANS[0] or not r:
        return ""
    t, R, L = LG._D(trigger), LG._D(r), LG._D(last)
    left = (t + LG._D(GC.LEDGER_R_MULT) * R - L) / R
    pct = f"{(last / float(trigger) - 1) * 100:+.1f}%"
    m = f"{GC.LEDGER_R_MULT:g}"
    if left <= 0:
        return CHASE_PAST_TEXT.format(px=_px(last), pct=pct, m=m)
    return CHASE_TEXT.format(px=_px(last), pct=pct, r=f"{float(left):.2f}", m=m)


def compose(read: dict, sym: str, tile_ctx: Optional[dict] = None, *, session=None,
            potential_at_et: Optional[str] = None, broker_text: Optional[str] = None,
            trader_text: Optional[str] = None, promo_text: Optional[str] = None, variant=None,
            last_px: Optional[float] = None) -> dict:
    """The device payload of one A+ entry. Every number is the read's own (trigger / stop / risk_pct / entry bar).
    Body (AMENDMENTS10 F9 — numbers first): broke T on the bar · stop · the setup's entry words · 🧠 potential rang
    HH:MM ET (only with a well-formed `potential_at_et`) · float · after-hrs line · the 🚫 broker tag · UNMEASURED;
    empty bits dropped. 🚫 (2026-10-17, DECISIONS12 D4 / AMENDMENTS12 A1): `broker_text` (tab.broker_text_for — the
    served word) when a non-empty str → the clause right before UNMEASURED AND " · " + tab.BROKER_FLAG_ICON on the
    title; anything else → the body and title of before. A TAG only: the push still rings.
    📌 (2026-10-27, BUILD_SPEC26 §3.3): `trader_text` (trader_names.text_for — the tag and his handle) when a non-empty
    str → its clause between the after-hours tag and the broker clause; the title is UNCHANGED (HIS CALL #4).
    🎪 (2026-10-29): `promo_text` (promo_names.text_for) when a non-empty str → its clause right after the 📌 clause;
    the title is UNCHANGED.
    `variant` (2026-10-27): the kind, the url's tab and the tag prefix ("gg-" GG5 / "gg1-" the 1-minute page) and the
    frame a read without one is said on (its primary).
    `last_px` (2026-11-11, proposal #3): on the one-minute page ONLY (V.GG1), `chase_text(trigger, stop, last_px)`
    right after the stop bit when it is non-empty; GG5 and 🧪 GGA ignore it (byte-identical).
    🎯 (2026-11-17, Ajay: "Push new Apluses immediately in to watch list and an alert for me please Missed AKAN and GP"):
    the title LEADS with APLUS_TITLE_LEAD — TITLE_TEXT "🎯 A+ · {SYM} · {emoji} {label}" (the "A+ entry" tail dropped;
    the 🚫 suffix rule unchanged) — and the url is ENTRY_URL on the 👀 Watch tab (WC.TAB, focus = the name), the same
    for GG5, the 1-minute page and 🧪's shadow record (one tab, no sub). Body, items, tag, kind: byte-identical."""
    v = V.of(variant)
    ctx = tile_ctx or {}
    sym = (sym or "").upper()
    setup = read.get("setup") or ""
    emoji, label = SETUP_META.get(setup, ("🚩", setup))
    frame = read.get("frame") or v.primary
    close = bar_close_et(read.get("entry_bar_t"))
    hhmm = close.strftime("%H:%M") if close else "—"
    risk = read.get("risk_pct")
    stop_bit = f"stop {_px(read.get('stop'))}" + (f" (−{float(risk):.1f}%)" if isinstance(risk, (int, float)) else "")
    float_text = ctx.get("float_text") or ""
    tape_tag = AH_TAG if (session is not None and is_after_hours_bar(read.get("entry_bar_t"), session, frame)) else ""
    words = entry_words(setup)
    broke = f"broke {_px(read.get('trigger'))} on the {frame} bar closing {hhmm} ET"
    line_broke = f"broke {_px(read.get('trigger'))}"
    bclose = read.get(BR.CLOSE_KEY)
    if BR.stamped(read) and bclose is not None:                 # 🕯 2026-12-01 — THIS read's own stamp, never the live mode
        crisk = BR.close_risk_pct(bclose, read.get("stop"))
        stop_bit = f"stop {_px(read.get('stop'))}" + (BR.word("push_risk", risk=f"{crisk:.1f}%")
                                                       if crisk is not None else "")
        broke = BR.word("push_broke", close=_px(bclose), trigger=_px(read.get("trigger")), frame=frame, hhmm=hhmm)
        line_broke = BR.word("push_line", close=_px(bclose), trigger=_px(read.get("trigger")))
    pot = (POTENTIAL_RANG_TEXT.format(at=potential_at_et)
           if isinstance(potential_at_et, str) and _HHMM.fullmatch(potential_at_et) else "")
    bt = broker_text if isinstance(broker_text, str) and broker_text else ""
    tt = trader_text if isinstance(trader_text, str) and trader_text else ""
    pt = promo_text if isinstance(promo_text, str) and promo_text else ""
    chase = chase_text(read.get("trigger"), read.get("stop"), last_px) if v is V.GG1 else ""
    bits = [broke, stop_bit, chase, words, pot, float_text, tape_tag, tt, pt, bt, UNMEASURED_TAIL]
    body = " · ".join(b for b in bits if b)
    head = f"{sym} · {emoji} {label} A+ entry"
    line = " · ".join(b for b in (head, line_broke, stop_bit, words) if b)
    title = TITLE_TEXT.format(lead=APLUS_TITLE_LEAD, sym=sym, emoji=emoji, label=label)
    if bt:
        from .tab import BROKER_FLAG_ICON                       # AMENDMENTS12 A1: the lock screen always shows it
        title = f"{title} · {BROKER_FLAG_ICON}"
    return {"title": title, "body": body, "tag": f"{_tag_prefix(v)}-{setup}-{sym}",
            "url": ENTRY_URL.format(tab=WC.TAB, sym=sym), "kind": v.push_kind_setup, "ticker": sym,
            "items": [{"symbol": sym, "text": line}]}


def _tag_prefix(v) -> str:
    """"gg" on GG5 (byte-identical tags); "gg1" on the 1-minute page (its claim prefix, lower-cased)."""
    return "gg" if V.is_gg5(v) else V.of(v).claim_prefix.lower()


# ── send ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _default_send(owner: str, payload: dict, variant=None) -> dict:
    """push.hooks' sender of the variant (GG5 notify_gajjala_setup — the shipped line; the 1-minute page's is named
    by variant.GG1.send_setup — live since 2026-10-29, and never reached while its mode is shadow). 🧪 2026-11-01: a
    variant with NO sender (the audited tab, send_setup "") refuses — RuntimeError(audited_rules.NEVER_SENDS) — before
    push.hooks is even imported (fail closed: no sender is ever looked up by an empty name). ⏹ 2026-11-18: the retired
    1-minute page refuses first — RuntimeError(variant.RETIRED_NEVER_SENDS) — push.hooks never imported."""
    if V.of(variant) is V.GG1 and not V.enabled(V.GG1):
        raise RuntimeError(V.RETIRED_NEVER_SENDS)
    if not V.is_gg5(variant) and not V.of(variant).send_setup:
        from .audited_rules import NEVER_SENDS
        raise RuntimeError(NEVER_SENDS)
    from push import hooks
    if V.is_gg5(variant):
        return hooks.notify_gajjala_setup(owner=owner, payload=payload)
    return getattr(hooks, V.of(variant).send_setup)(owner=owner, payload=payload)


def _owner() -> str:
    from portfolio.alerts import _resolve_owner
    return _resolve_owner()


def _closed_reason(now) -> Optional[str]:
    from market_hours import gate as MG
    return MG.closed_reason(bar_close_et(now))


def _exists(coll, _id: str) -> bool:
    if coll is None:
        return False
    try:
        return coll.find_one({"_id": _id}) is not None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: ledger read failed: %s", exc)
        return False


def _record(coll, _id: str, doc: dict) -> None:
    """A non-claim ledger row (`{key}#{state}`): idempotent, never consumes the day's claim."""
    if coll is None:
        return
    try:
        coll.update_one({"_id": _id}, {"$setOnInsert": dict(doc, _id=_id)}, upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: ledger write failed for %s: %s", _id, exc)


def _settle(coll, _id: str, fields: dict) -> None:
    if coll is None:
        return
    try:
        coll.update_one({"_id": _id}, {"$set": fields})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: ledger settle failed for %s: %s", _id, exc)


def shadow_session_count(coll, session) -> int:
    """Shadow records of the session — what shadow mode held back TODAY (the per-pass count is gone one pass later)."""
    if coll is None:
        return 0
    q = {"date": _session_iso(session), "state": "shadow"}
    try:
        if hasattr(coll, "count_documents"):
            return int(coll.count_documents(q))
        return len(list(coll.find(q)))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: shadow count failed: %s", exc)
        return 0


def _candidates(reads: dict) -> list:
    """Every A+ of the pass, in order: entry bar, then SETUPS order, then symbol."""
    order = {s: i for i, s in enumerate(GC.SETUPS)}
    out = []
    for sym, by_setup in (reads or {}).items():
        for setup, r in (by_setup or {}).items():
            if isinstance(r, dict) and r.get("state") == "aplus":
                out.append((str(r.get("entry_bar_t") or ""), order.get(setup, len(order)), str(sym).upper(), setup,
                            dict(r, setup=r.get("setup") or setup)))
    out.sort(key=lambda x: x[:4])
    return out


def refusal(r: dict, sym: str, entry_t: str, frames, now, session, ctx: Optional[dict], v, coll, *,
            closed=None) -> Optional[str]:
    """Why run_pass would NOT claim this A+ read, or None (= it would claim it, subject only to the atomic `_claim`).

    🧪 2026-11-01 — ONE mechanical extraction of run_pass's per-candidate refusal chain (same order, same states):
    not_aplus_variant | no_risk | claimed_before / late | suppressed_closed | window_reason(...) |
    extra_suppression(...). run_pass calls it (its states are byte-identical); the audited overlay
    (audited_pass.run_step) calls it to judge ONLY the A+ bars the pass would ring. `r` carries its setup
    (`r["setup"]`, the candidate's); `frames` = THIS symbol's Frames (or None); `ctx` = THIS symbol's alert ctx; `v` =
    the variant (its claim prefix and clock); `coll` = the variant store's alerts collection; `closed` =
    `_closed_reason(now)` computed ONCE by the caller (None = open)."""
    from . import ledger as LG
    if r.get("variant") or r.get("grade"):
        return "not_aplus_variant"                              # long flag / near-kiss / B — never rings (round C)
    if LG.plan_of(r.get("trigger"), r.get("stop"))[0] != LG.PLANS[0]:
        return "no_risk"                                        # 2026-10-20: trigger = stop (or no stop under it) — the
        #                                                         detectors refuse it first; this gate is the second lock
    if not pushable(r, frames, now, v):
        # a 15-minute bar stays "latest" for three passes: the pass after the one that claimed it is a repeat,
        # not a late A+
        setup = r.get("setup")
        key = claim_key(session, sym, setup, v)
        claimed = _exists(coll, key) or _exists(coll, shadow_key(session, sym, setup, v))
        return "claimed_before" if claimed else "late"
    if closed:
        return "suppressed_closed"
    return window_reason(entry_t, session, r.get("frame") or v.primary) or extra_suppression(r, ctx, session)


def _rb_fields(frames, sym, entry_t, logged: Optional[dict] = None) -> dict:
    """📶 2026-11-15 (Ajay "There is a concept of 3 bases and climax run can you bake that in to the app please" · "I
    need that tracked in to Gajjala's") — {"run_base_n", "run_base_forming"} of `sym` AT its entry bar
    (run_bases.claim_fields over the pass's own frames), {} when unknown or on any fault (logged once per `logged`
    dict). Stamped on the claim / refusal / shadow / 🧪 held records only — never in ctx, never read by `compose`, never
    a gate. Information only; UNMEASURED."""
    try:
        from . import run_bases as RB
        return RB.claim_fields(frames.get(sym) if isinstance(frames, dict) else None, entry_t)
    except Exception as exc:                                    # noqa: BLE001
        if logged is None or not logged.get("done"):
            log.warning("gajjala alerts: base count stamp failed for %s: %s", sym, type(exc).__name__)
            if logged is not None:
                logged["done"] = True
        return {}


def _gl_fields(gg_like: Optional[dict], sym: str, setup: str, entry_t: str) -> dict:
    """🧘 2026-11-27 (Ajay "find calmer and better setups.. I want to make sure we are finding similar setups to
    Gajjala") — {"gg_like": block} of (sym, setup) from the pass's {SYM: {setup: block}} map ONLY when the block passes
    gg_like.from_stamp AND was judged at THIS entry bar; {} otherwise or on any fault. Frozen on the claim / refusal /
    shadow record like the 📶 stamp — never read by `compose`, `refusal` or a count; never a gate."""
    if not isinstance(gg_like, dict):
        return {}
    try:
        from chart_maps.gajjala import gg_like as GL
        by = gg_like.get(sym)
        blk = GL.from_stamp(by.get(setup)) if isinstance(by, dict) else None
        if isinstance(blk, dict) and isinstance(entry_t, str) and blk.get("entry_bar_t") == entry_t:
            return {"gg_like": blk}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala alerts: gg like stamp failed for %s: %s", sym, type(exc).__name__)
    return {}


def run_pass(reads: dict, frames: dict, now: datetime, session, *, store, send: Optional[Callable] = None,
             owner: Optional[str] = None, dry: bool = False, ctx: Optional[dict] = None,
             mode: Optional[str] = None, gg_like: Optional[dict] = None) -> dict:
    """Ring (or, in shadow, record) every claimed, pushable, in-window A+ of this pass — each its own push.

    `reads` = {SYM: {setup: Read}}; `frames` = {SYM: bars.Frames} (the per-frame latest bar); `ctx` = {SYM: {float_text,
    last_halt_resume_et, reg_gain_pct}}; `store` = the GajjalaStore (its `alerts_coll()`); `send(owner, payload)`
    defaults to push.hooks.notify_gajjala_setup. `dry` → nothing claimed, recorded or sent (counted "dry").
    -> counts (COUNT_KEYS). 2026-10-27: the variant is the store's (`V.of(store)` — GG5 for today's store): its claim
    prefix, kind, freshness clock, default mode (push_mode(v)) and default sender; the signature is unchanged.
    🧘 2026-11-27: `gg_like` = {SYM: {setup: gg_like block}} (GG5's run.py only, passed only when non-empty) — frozen
    on the record by `_gl_fields`; None (the 1-minute page, 🧪) → no key, every byte as before."""
    from . import store as ST
    from .tab import broker_text_for
    v = V.of(store)
    if not V.enabled(v):                    # ⏹ 2026-11-18 — the retired 1-minute page: nothing claimed, composed, recorded
        counts = {k: 0 for k in COUNT_KEYS}  # or sent; "off" = a key ONLY a retired variant's counts carry (GG5 / GGA:
        counts["off"] = 1                    # enabled() is always True — not one byte moves)
        return counts
    gg5 = V.is_gg5(v)
    mode = mode if mode in GC.PUSH_MODES else push_mode(v)
    if send is None:
        send = _default_send if gg5 else (lambda o, p: _default_send(o, p, v))
    ctx = ctx or {}
    coll = store.alerts_coll() if store is not None else None
    counts = {k: 0 for k in COUNT_KEYS}
    counts["shadow_mode"] = 1 if mode == "shadow" else 0
    # 🚫 DECISIONS12 D4 — his broker list, read ONCE per pass (a read fault → the seed); a TAG on the body, never a gate
    flags = frozenset(ST.broker_flags(store)[0])
    counts["broker_flagged"] = len({ST.broker_fold(str(s)) for s in (reads or {})}
                                   & {ST.broker_fold(f) for f in flags})
    session_iso = _session_iso(session)
    for by_setup in (reads or {}).values():
        for r in (by_setup or {}).values():
            if isinstance(r, dict) and r.get("state") == "none" and str(r.get("reason") or "").startswith("awaiting"):
                counts["awaiting_answer"] += 1
    closed = _closed_reason(now)
    rb_log: dict = {}                                           # 📶 a stamp fault is logged ONCE per pass
    for entry_t, _o, sym, setup, r in _candidates(reads):
        counts["aplus"] += 1
        key = claim_key(session, sym, setup, v)
        c = ctx.get(sym) or {}
        base = {"date": session_iso, "symbol": sym, "setup": setup, "mode": mode, "entry_bar_t": entry_t,
                "frame": r.get("frame"), "trigger": r.get("trigger"), "stop": r.get("stop"),
                "risk_pct": r.get("risk_pct"), "price": c.get("price"), "kind": v.push_kind_setup}
        base.update(BR.copy_stamp(r))                           # 🕯 2026-12-01 — the read's break_on / break_close (keys only when stamped)
        if c.get("trader"):                                     # 📌 2026-10-27 — the 🏁 ledger's tag (claim doc)
            base["trader"] = c["trader"]
        if c.get("promo") is True:                              # 🎪 2026-10-29 — the same: keys only when tagged
            base["promo"] = True
            if isinstance(c.get("promo_text"), str) and c["promo_text"]:
                base["promo_text"] = c["promo_text"]
        base.update(_rb_fields(frames, sym, entry_t, rb_log))   # 📶 2026-11-15 — the base count AT the entry bar (keys only when known)
        base.update(_gl_fields(gg_like, sym, setup, entry_t))   # 🧘 2026-11-27 — the check AT the entry bar (the key only when judged there)
        state = refusal(dict(r, setup=setup), sym, entry_t, frames.get(sym) if isinstance(frames, dict) else None,
                        now, session, ctx.get(sym), v, coll, closed=closed)
        if state == "claimed_before":
            counts[state] += 1
            continue
        if state:
            counts[state] += 1
            if not dry:
                _record(coll, f"{key}#{state}", dict(base, state=state, at=now.isoformat()))
            continue
        if dry:
            counts["dry"] += 1
            continue
        pot_at = potential_rang_at(store, session, sym, setup)  # DECISIONS10 D2: after every refusal and the dry gate
        payload = compose(r, sym, ctx.get(sym), session=session, potential_at_et=pot_at,
                          broker_text=broker_text_for(sym, flags), trader_text=c.get("trader_text"),
                          promo_text=c.get("promo_text"), variant=v, last_px=c.get("price"))
        from supply_demand.demand_alerts import claim_key as _claim
        if mode == "shadow":
            sk = shadow_key(session, sym, setup, v)
            # `at` = the PASS clock (claimed_at is the house helper's wall clock — a replayed or late pass must not
            # stamp a shadow row with the time it was replayed)
            if not _claim(coll, sk, dict(base, state="shadow", would_push=payload, note=SHADOW_NOTE,
                                        at=now.isoformat())):
                counts["claimed_before"] += 1
                continue
            counts["shadow"] += 1                               # the sender is NEVER called in shadow
            continue
        if _exists(coll, shadow_key(session, sym, setup, v)) or not _claim(coll, key, dict(base, state="claimed",
                                                                                      at=now.isoformat())):
            counts["claimed_before"] += 1
            continue
        try:
            # 🔊 2026-11-30 — delivery hint only; compose / claim / would_push untouched
            res = send(owner or _owner(), LOUD.sticky(payload, kind=v.push_kind_setup, setup=setup, variant=v)) or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("gajjala alerts: send failed for %s %s: %s", sym, setup, type(exc).__name__)
            counts["failed"] += 1
            _settle(coll, key, {"state": "failed", "result": {"error": type(exc).__name__}})
            continue
        sent, targets = int(res.get("sent") or 0), int(res.get("total_targets") or 0)
        st = "pushed" if sent > 0 else ("no_target" if targets == 0 else "failed")
        counts["pushed" if st == "pushed" else st] += 1
        _settle(coll, key, {"state": st, "result": {k: res.get(k) for k in ("sent", "failed", "total_targets",
                                                                            "skipped")}})
    counts["shadow_session"] = shadow_session_count(coll, session) if mode == "shadow" and not dry else 0
    return counts



# ── 🔀 the ➖ Fade 9 / 21 EMA cross push (2026-11-15) ────────────────────────────────────────────────────────────────
# Ajay, verbatim: "I like how you put the 9 EMA and 21 ema cross over for OMH can you add an alert in horizonal fade when
# that happens?" · "For any stocks that crossing over and add the same feedback in to that horizontal fade charts".
# ADDITIVE: no A+ gate, detector rule or threshold moves; the A+ run_pass above is untouched. Information, never an entry.
FADE_CROSS_PREFIX = "GGX"                                # the claim id's prefix — never "GG:" (the A+ claims the 🏁 reads)
FADE_CROSS_STATES = ("cross_claimed", "cross_pushed", "cross_no_target", "cross_failed")   # never a ledger.LEDGER_ALERT_STATES word
FADE_CROSS_TAIL = "UNMEASURED — information only, not an entry"
FADE_CROSS_BODY = "{fast} EMA crossed above {slow} EMA on the {frame} bar closing {hhmm} ET · close {px}"
FADE_CROSS_COUNT_KEYS = ("listed", "cross", "pushed", "dry", "off", "claimed_before", "late", "suppressed_closed",
                         "suppressed_premarket", "suppressed_first15", "suppressed_window", "under_floor",
                         "no_target", "failed")


def fade_cross_mode() -> str:
    """GC.FADE_CROSS_PUSH_MODE when it is one of FADE_CROSS_PUSH_MODES, else "off" (fail closed). Read at CALL time."""
    m = GC.FADE_CROSS_PUSH_MODE
    return m if isinstance(m, str) and m in GC.FADE_CROSS_PUSH_MODES else GC.FADE_CROSS_PUSH_MODES[0]


def fade_cross_key(session, sym: str, setup: str) -> str:
    """Once per (symbol, setup, ET session) — "GGX:{date}|{SYM}|{setup}"."""
    return f"{FADE_CROSS_PREFIX}:{_session_iso(session)[:10]}|{(sym or '').upper()}|{setup}"


def _fade_cross_send(owner: str, payload: dict) -> dict:
    """The sender of GC.FADE_CROSS_PUSH_KIND — fail closed: a kind without a sender raises before push.hooks is touched."""
    from push import hooks
    if GC.FADE_CROSS_PUSH_KIND == GC.POTENTIAL_PUSH_KIND:
        return hooks.notify_gajjala_potential(owner=owner, payload=payload)
    if GC.FADE_CROSS_PUSH_KIND == GC.PUSH_KIND:
        return hooks.notify_gajjala_setup(owner=owner, payload=payload)
    raise RuntimeError(f"no sender for the 🔀 kind {GC.FADE_CROSS_PUSH_KIND!r}")


def fade_cross_compose(sym: str, setup: str, cross: dict, frame: str) -> dict:
    """The device payload of one 🔀 cross: every number is the cross bar's own (its close); UNMEASURED tail."""
    sym = (sym or "").upper()
    emoji, label = SETUP_META.get(setup, ("🚩", setup))
    close = bar_close_et(cross.get("ts"))
    hhmm = close.strftime("%H:%M") if close else "—"
    body = " · ".join((FADE_CROSS_BODY.format(fast=GC.EMA_FAST, slow=GC.EMA_SLOW, frame=frame, hhmm=hhmm,
                                              px=_px(cross.get("close"))), FADE_CROSS_TAIL))
    title = f"🔀 {sym} · {emoji} {label} · {GC.EMA_FAST} EMA over {GC.EMA_SLOW} EMA"
    return {"title": title, "body": body, "tag": f"ggx-{setup}-{sym}",
            "url": f"/chart-maps?tab={V.GG5.tab}&sub={setup}&focus={sym}", "kind": GC.FADE_CROSS_PUSH_KIND,
            "ticker": sym, "items": [{"symbol": sym, "text": body}]}


def run_fade_cross(reads: dict, frames: dict, now: datetime, session, *, store, send: Optional[Callable] = None,
                   owner: Optional[str] = None, dry: bool = False, volume: Optional[dict] = None) -> dict:
    """🔀 Ring the first 9-over-21 EMA cross of a ➖ Fade name — once per (name, setup, ET session). GG5 only.

    Which names: a read of a GC.FADE_CROSS_SETUPS setup whose state is one of tab.TILE_STATES (it has a card on that
    sub). Which cross: ema_cross.latest_up_cross of the read's own frame (the card's default frame; the Fade reads
    15-minute first), TODAY, closed bars only (bars.Frames holds nothing else) — and only when that cross bar is the
    frame's latest closed bar and fresh (`pushable`'s clock: is_fresh / max_entry_age_sec). A down cross never rings
    (the card marks it). Refusals, in order: mode off · late · closed day · the A+ push window (window_reason) · GG's
    session-volume floor (GC.K11_MIN_SESSION_VOLUME — the same floor every Gajjala push keeps; `volume` = {SYM: the
    session volume K11 reads}, unknown → held) · dry · the insert-only claim (`fade_cross_key`, BEFORE the send) ·
    the send (owner-scoped, GC.FADE_CROSS_PUSH_KIND — the 🧠 kind, no new keep-set kind). Refusals are counted, never
    written (no ledger row). -> counts (FADE_CROSS_COUNT_KEYS)."""
    from . import ema_cross as EX
    from .tab import TILE_STATES
    from supply_demand.demand_alerts import claim_key as _claim
    counts = {k: 0 for k in FADE_CROSS_COUNT_KEYS}
    v = V.of(store)
    if not V.is_gg5(v):
        return counts
    send = send or _fade_cross_send
    vol = volume or {}
    coll = store.alerts_coll() if store is not None else None
    closed = None
    session_iso = _session_iso(session)[:10]
    order = {s: i for i, s in enumerate(GC.SETUPS)}
    for sym in sorted(str(s).upper() for s in (reads or {})):
        by_setup = (reads or {}).get(sym) or {}
        for setup in sorted(GC.FADE_CROSS_SETUPS, key=lambda x: order.get(x, len(order))):
            r = by_setup.get(setup)
            if not isinstance(r, dict) or r.get("state") not in TILE_STATES:
                continue
            counts["listed"] += 1
            fr = frames.get(sym) if isinstance(frames, dict) else None
            if fr is None:
                continue
            tf = r.get("frame") if r.get("frame") in getattr(fr, "by", {}) else v.slow
            F = fr.frame(tf)
            x = EX.latest_up_cross(EX.frame_crosses(F), session_iso)
            if x is None:
                continue
            counts["cross"] += 1
            if fade_cross_mode() == GC.FADE_CROSS_PUSH_MODES[0]:
                counts["off"] += 1
                continue
            if x["ts"] != (F.t[-1] if F.t else None) or not is_fresh({"entry_bar_t": x["ts"]}, now, v):
                counts["claimed_before" if _exists(coll, fade_cross_key(session, sym, setup)) else "late"] += 1
                continue
            if closed is None:
                closed = _closed_reason(now) or ""
            if closed:
                counts["suppressed_closed"] += 1
                continue
            w = window_reason(x["ts"], session, F.frame)
            if w:
                counts[w] += 1
                continue
            sv = EX.finite(vol.get(sym))                          # None / NaN / inf / bool → unknown → held
            if sv is None or sv < GC.K11_MIN_SESSION_VOLUME:
                counts["under_floor"] += 1
                continue
            if dry:
                counts["dry"] += 1
                continue
            key = fade_cross_key(session, sym, setup)
            payload = fade_cross_compose(sym, setup, x, F.frame)
            doc = {"date": session_iso, "symbol": sym, "setup": setup, "frame": F.frame, "bar_t": x["ts"],
                   "close": x["close"], "kind": GC.FADE_CROSS_PUSH_KIND, "state": FADE_CROSS_STATES[0],
                   "at": now.isoformat()}
            if not _claim(coll, key, doc):
                counts["claimed_before"] += 1
                continue
            try:
                res = send(owner or _owner(), payload) or {}
            except Exception as exc:                            # noqa: BLE001
                log.warning("gajjala 🔀: send failed for %s %s: %s", sym, setup, type(exc).__name__)
                counts["failed"] += 1
                _settle(coll, key, {"state": FADE_CROSS_STATES[3], "result": {"error": type(exc).__name__}})
                continue
            sent, targets = int(res.get("sent") or 0), int(res.get("total_targets") or 0)
            st = (FADE_CROSS_STATES[1] if sent > 0 else FADE_CROSS_STATES[2] if targets == 0
                  else FADE_CROSS_STATES[3])
            counts[{FADE_CROSS_STATES[1]: "pushed", FADE_CROSS_STATES[2]: "no_target"}.get(st, "failed")] += 1
            _settle(coll, key, {"state": st, "result": {k: res.get(k) for k in ("sent", "failed", "total_targets",
                                                                                "skipped")}})
    return counts


def fade_cross_rules_line() -> str:
    """The ℹ️ panel clause — every number from the constants at CALL time. Off (Ajay 2026-11-24 "ok remove EMA entry
    alerts and divergence alerts…"): the 🔕 sentence with his first sentence (GC.CLEAN_ALERTS_SHORT), no ISO date."""
    if fade_cross_mode() == GC.FADE_CROSS_PUSH_MODES[0]:
        return (f"🔀 ➖ Fade cards mark every {GC.EMA_FAST} EMA cross over / under the {GC.EMA_SLOW} EMA of the session "
                f"on closed bars. No cross rings your phone — off since your call of {GC.CLEAN_ALERTS_CALL} "
                f"(“{GC.CLEAN_ALERTS_SHORT}”). UNMEASURED — information, not an entry.")
    return (f"🔀 ➖ Fade cards mark every {GC.EMA_FAST} EMA cross over / under the {GC.EMA_SLOW} EMA of the session on "
            f"closed bars; the first cross ABOVE on the latest closed bar rings once per name per session (the 🧠 "
            f"alert kind), inside the A+ push hours, never the first {GC.NO_TRADE_AFTER_OPEN_MIN} minutes, never on a "
            f"closed day, held under GG's {GC.K11_MIN_SESSION_VOLUME:,}-share session floor; a cross under never rings; "
            f"mode {fade_cross_mode()}. UNMEASURED — information, not an entry.")

__all__ = ["KIND", "push_mode", "max_entry_age_sec", "claim_key", "shadow_key", "bar_close_et", "window_reason", "is_after_hours_bar",
           "pushable", "is_fresh", "MAX_ENTRY_AGE_SEC", "extra_suppression", "compose", "refusal", "run_pass", "shadow_session_count", "COUNT_KEYS",
           "SHADOW_NOTE", "ENTRY_WORDS", "entry_words", "potential_rang_at", "POTENTIAL_RANG_TEXT",
           "CHASE_TEXT", "CHASE_PAST_TEXT", "chase_text", "run_fade_cross", "fade_cross_compose", "fade_cross_key",
           "fade_cross_mode", "fade_cross_rules_line", "FADE_CROSS_STATES", "FADE_CROSS_COUNT_KEYS"]
