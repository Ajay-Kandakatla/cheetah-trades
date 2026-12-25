"""🥇 Luk ↓ shorts — the served short cards (BUILD SPEC luk-shorts §3.7, package F, 2026-12-22).

Ajay 2026-12-22 (the video -XRflzsd2H0): "Luk has a new video now can you check if he has any new fórmulas or updates
and update our tab please i think he is also shorting stocks now not just bullish". His answer to "Build the short
section, display only?": "yes".

Every word of a short card is composed HERE (the FE composes none). A short tile carries the long tile's keys (luk.tab
tile_of) so LukCard / PatternChart need no new branch, plus `side` / `side_text` / `setup_label`. DISPLAY ONLY: a short
card serves no `live_level` and no `live_fold` (the live latch can never fold it off the long rule), its lines never say
BUY, and nothing here rings, sizes or trades — the short reads are recorded in shadow, never sent. UNMEASURED.

Reused by import (one engine per concept): luk.tab's formatters and helpers (`adr_text`, `_crit`, `not_reread`,
`_order_key`, `READ_AT_TEXT`, `NOT_REREAD_TEXT`, `FRAME_TEXT`, `TILE_STATES`), gajjala.tab's `_px` / `_f` / `_hhmm` /
`_et` / `_stamp_utc` / `_on_bars`, chart_maps.board `_href`, luk.tiers (`tier_text`, `px_vol_text`), luk.screens
`money`. Every number in a template is a constants name formatted at call time.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from chart_maps.gajjala import tab as GT

from . import charts as LCH            # 🥇 2026-12-23 — the card's strategy chart block (display only)
from . import constants as LC
from . import tab as LT
from . import tiers as TI
from .variant import LUK

SIDE = "short"
SIDE_TEXT = "↓ short"
TITLE = ("🥇 Luk ↓ shorts — his pullback short and parabolic short · display only, recorded in shadow, never sent · "
         "UNMEASURED")
STATE_LABEL = {"aplus": "A+ short — broke down on the latest candle", "triggered": "broke down earlier",
               "forming": "forming — waiting for the breakdown", "listed": "listed — not an A+",
               "stopped": "stopped — traded at the high-of-day stop"}
STATE_WORD = {"aplus": "A+ short", "triggered": "broke down earlier", "forming": "forming", "listed": "listed",
              "stopped": "stopped"}                                     # the counts_text words, one per state
LATE_KEY = "late"
LATE_WORD = "late facts"
LATE_TEXT = "a name whose daily facts arrive after its breakdown shows as broke down earlier, never A+"
ORDER_NOTE = "A+ first, then broke down earlier, forming, listed, stopped — the newest breakdown first within a state"
ENTRY_STATES = ("aplus", "triggered")                                   # the lines say SHORT < only on these
MARKER_STATES = ("aplus", "triggered", "stopped")
MARKER_KIND = "sell"                                                    # PatternChart's red tag above the bar
MARKER_LABEL = "short"

TRIGGER_LINE = "TRIGGER {tx}"
SHORT_LINE = "SHORT < {tx}"
STOP_LINE = "STOP {tx}"
TRIGGER_TEXT = "trigger {px}"
TRIGGER_BROKE_TEXT = "trigger {px} · broke down on the {frame_text} closing {hhmm} ET"
STOP_TEXT = "stop {stop} (+{pct:.1f}% above) · R ${r}"
ENDED_STOP_TEXT = "🏁 ended — a closed bar after the trigger traded at or over the stop {stop} (the high of day)"
ENDED_HEAD_TEXT = "ended {when} — stopped at the high of day (the short stop)"    # the long head says "closed below"

GAP_TEXT = "gap up {x:.1f}% — he prefers a gap up for shorts (1:27:54)"
EXT_TEXT = ("{m:.1f}× its daily range above the weekly {wema} EMA — the {mult:g}× mark is from ONE gold trade "
            "(0:09:18)")
FB9_TEXT = ("failed breakout {md}, now into the falling {ema} EMA — his Oct 5 short (2:00:58) · the breakout test is "
            "ours")
PARABOLIC_TEXT = ("after a parabolic run — a failed rally here is what he calls a fake-out / UTAD (0:27:46) · his eye, "
                  "not computed")
RALLY_TEXT = "rallied into the daily {ema} EMA at {hhmm} ET"
VEHICLE_TEXT = ("his vehicle: {v} — the inverse ETF he buys instead of shorting this chart (2:18:31, 2:21:05)")
INVERSE_TEXT = ("inverse ETF of {u} — he BUYS this to be short {u} (2:21:05); a short on THIS chart is a bet that {u} "
                "rises · carded by your answer of 2026-12-22")

COVER_TEXT = ("last pass: {read_n} read of {candidates_n} names passing a daily short test{cut} · {parabolic_n} at or "
              "over {mult:g}× the weekly {wema} EMA · daily facts on file for {facts_n} of {universe_n} names "
              "({per_pass} new a pass) — a name is judged only once its facts are in")
COVER_CUT_TEXT = " ({cut_n} over the {cap}-name cap not read)"
NOT_RUN_TEXT = "nothing read yet — no 🥇 pass has run the short step this session"
SKIPPED_TEXT = "the short step did not run on the last pass — {why}"
SKIPPED_WHY_NONE = "no reason on file"
# The pass's raw skip codes (luk.run SKIP_SHORTS_OFF / SKIP_SHORTS_SYMBOLS / SKIP_SHORTS_ERROR) in plain words.
# Keyed by the code's text, not imported: the api process never imports the pass (luk.on_demand); a repo test pins
# these keys equal to luk.run's three constants. An unknown code never reaches his surface raw.
SKIPPED_WHY = {"off (LUK_SHORTS_ON)": "the short step is switched off",
               "--symbols": "a hand-run pass on a few named symbols, which skips the short step",
               "error": "it hit an error (the long cards still ran)"}
SKIPPED_WHY_OTHER = "a reason this build does not know"
NO_CARD_TEXT = "no short card — "
COUNTS_TEXT = ("{aplus} A+ short · {triggered} broke down earlier · {forming} forming · {listed} listed · {stopped} "
               "stopped — recorded in shadow, never sent · ")
COVER_KEYS = ("read_n", "candidates_n", "cut_n", "parabolic_n", "facts_n", "universe_n")
# 2026-12-25 (Dot review): the ↓ shorts counts are the short setups' own; a count with no short number is None + a word
COUNTS_OWN = {"read": "read_n", "candidates": "candidates_n"}           # count key → the short step's own block key
COUNTS_NULL_WORDS = {"screened": "shared — the three screens are the long side's; the short step has its own pool",
                     "shortlist": "unknown — the shortlist is the long side's; see read and candidates"}
COUNTS_NOT_READ_WORD = "unknown — the short side was not read"


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def setup_label(setup: str) -> Optional[str]:
    """"↘️ Pullback short" / "🎢 Parabolic short" — LC.LUK_SHORT_LABELS (the one copy the 🏁 reads too)."""
    lab = LC.LUK_SHORT_LABELS.get(setup) if isinstance(setup, str) else None
    return f"{lab[0]} {lab[1]}" if lab else None


def state_label(read: dict) -> Optional[str]:
    return STATE_LABEL.get(read.get("state")) if isinstance(read, dict) else None


def lines(read: dict) -> list:
    """The PatternChart lines of a short read — never gajjala.tab._tile_lines (that one prints "BUY > x" on an entry
    read). Trigger: "SHORT < {tx}" on aplus / triggered, else "TRIGGER {tx}", tone "buy" (the line style and the card
    ladder's Entry row key on the tone); stop: "STOP {tx}", tone "stop". `text` = GT._px (the one price print)."""
    out = []
    if GT._f(read.get("trigger")) is not None:
        tx = GT._px(read["trigger"])
        tpl = SHORT_LINE if read.get("state") in ENTRY_STATES else TRIGGER_LINE
        out.append({"price": GT._f(read["trigger"]), "label": tpl.format(tx=tx), "tone": "buy", "text": tx})
    if GT._f(read.get("stop")) is not None:
        tx = GT._px(read["stop"])
        out.append({"price": GT._f(read["stop"]), "label": STOP_LINE.format(tx=tx), "tone": "stop", "text": tx})
    return out


def stop_text(read: dict) -> Optional[str]:
    stop, risk, r = GT._f(read.get("stop")), GT._f(read.get("risk_pct")), GT._f(read.get("r_usd"))
    if stop is None or risk is None or r is None:
        return None
    return STOP_TEXT.format(stop=GT._px(stop), pct=risk, r=f"{r:.2f}")


def trigger_text(read: dict) -> Optional[str]:
    if GT._f(read.get("trigger")) is None:
        return None
    px = GT._px(read["trigger"])
    hhmm = GT._hhmm(read.get("entry_bar_t"))
    if read.get("state") in ("aplus", "triggered", "stopped", "listed") and hhmm:
        return TRIGGER_BROKE_TEXT.format(px=px, frame_text=LT.FRAME_TEXT.get(read.get("frame"), LT.FRAME_TEXT["5m"]),
                                         hhmm=hhmm)
    return TRIGGER_TEXT.format(px=px)


def _md(iso) -> Optional[str]:
    """"mm-dd" of an ISO date string; None when it is not one."""
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%m-%d")
    except (TypeError, ValueError):
        return None


def _inverse_of(doc: dict, sym: str) -> Optional[str]:
    v = doc.get("inverse_of")
    if isinstance(v, str) and v:
        return v.upper()
    return next((u for u, inv in LC.LUK_SHORT_VEHICLES.items() if inv == sym), None)


def chips(doc: dict, read: dict, caps: dict) -> dict:
    """The short card's chips — every word here; a chip with no fact serves None. `caps` = {SYM: cap} from the
    session's screen rows (the cap text falls back to the screens' own money() print when the read doc has none)."""
    from . import screens as SC
    sym = str(doc.get("symbol") or "").upper()
    facts = doc.get("facts") if isinstance(doc.get("facts"), dict) else {}
    rf = read.get("facts") if isinstance(read.get("facts"), dict) else {}
    setup = read.get("setup")
    cap = GT._f((caps or {}).get(sym))
    gap = GT._f(rf.get("gap_pct"))
    ext = GT._f(rf.get("ext_w9_adr"))
    if ext is None:
        ext = GT._f(facts.get("ext_w9_adr"))
    fb_md = _md(facts.get("failed_breakout_date") or rf.get("failed_breakout_date"))
    touch_ema = rf.get("touch_ema")
    touch_t = GT._hhmm(rf.get("touch_bar_t"))
    ema9, ema21 = LC.LUK_SHORT_PULLBACK_EMAS
    vehicle = doc.get("vehicle") if isinstance(doc.get("vehicle"), str) and doc.get("vehicle") else None
    vehicle = vehicle or LC.LUK_SHORT_VEHICLES.get(sym)
    inverse = _inverse_of(doc, sym)
    return {
        "tier_text": TI.tier_text(doc.get("tier") or facts.get("tier")),
        "adr_text": LT.adr_text(facts.get("adr20_pct")),
        "cap_text": doc.get("cap_text") or (SC.money(cap) if cap is not None else None),
        "px_vol_text": TI.px_vol_text(facts.get("px_vol")),
        "window_text": rf.get("window_text"),
        "gap_text": GAP_TEXT.format(x=gap) if gap is not None and gap > 0 else None,
        "ext_text": (EXT_TEXT.format(m=ext, wema=LC.LUK_WEEKLY_EMA, mult=LC.LUK_PARABOLIC_ADR_MULT)
                     if setup == "parabolic_short" and ext is not None else None),
        "fb9_text": FB9_TEXT.format(md=fb_md, ema=ema9) if rf.get("fb9") is True and fb_md else None,
        "parabolic_text": PARABOLIC_TEXT if rf.get("was_parabolic") is True else None,
        "rally_text": (RALLY_TEXT.format(ema=ema21 if str(touch_ema) == str(ema21) else ema9, hhmm=touch_t)
                       if touch_t and touch_ema is not None else None),
        "vehicle_text": VEHICLE_TEXT.format(v=vehicle) if vehicle else None,
        "inverse_text": INVERSE_TEXT.format(u=inverse) if inverse else None,
    }


def _fold(read: dict) -> dict:
    """The long tile's FOLD_KEYS: ended only on a `stopped` read (the high-of-day stop); `live_fold` is ALWAYS None
    and `trade_text` None — the live latch (luk.ts) never folds a short card off the long rule."""
    from . import ledger as LG
    if read.get("state") == "stopped":
        return {"ended": True, "ended_why": LG.EXITS[0], "ended_text": ENDED_STOP_TEXT.format(stop=GT._px(read.get(
            "stop"))), "trade_text": None, "live_fold": None}
    return {"ended": False, "ended_why": None, "ended_text": None, "trade_text": None, "live_fold": None}


# ── one card ───────────────────────────────────────────────────────────────────────────────────────────────────────
def tile_of(doc: dict, setup: str, *, caps: dict, latest_at: Optional[datetime] = None,
            ctx: Optional[dict] = None) -> dict:
    """One short card in the long tile's shape (luk.tab.tile_of's keys) + side / side_text / setup_label. No BUY line,
    a `sell` marker labelled "short", no live level, no live fold, no 🔀 blinker, no not-rung words. `ctx` (2026-12-25)
    = build's {now, session, is_today, …} for the `watch` block and the served state (luk.tab's, shared)."""
    from chart_maps import board as board_mod
    read = LT._served_read(dict((doc.get("setups") or {}).get(setup) or {}), ctx)
    fold = _fold(read)
    read.setdefault("setup", setup)
    sym = str(doc.get("symbol") or "").upper()
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    bars = list(tile.get("bars5") or [])
    curves = list(tile.get("curves5") or [])
    vol_avg = tile.get("vol_avg5") if isinstance(tile.get("vol_avg5"), dict) else None
    st = read.get("state")
    markers = GT._on_bars([{"date": read.get("entry_bar_t"), "kind": MARKER_KIND, "label": MARKER_LABEL}]
                          if st in MARKER_STATES and read.get("entry_bar_t") else [], bars)
    at = GT._stamp_utc(doc.get("updated_at") or doc.get("at"))
    old = LT.not_reread(at, latest_at)
    return {"symbol": sym, "name": doc.get("name"), "href": board_mod._href(sym), "tf": LUK.primary,
            "bars": bars, "curves": curves, "vol_avg": vol_avg, "bands": [], "badges": [], "stats": [],
            "lines": lines(read), "markers": markers,
            "why": read.get("listed_why") or read.get("reason") or None,
            "setup": setup, "state": st, "state_label": state_label(read),
            "side": SIDE, "side_text": SIDE_TEXT, "setup_label": setup_label(setup),
            "frame_text": LT.FRAME_TEXT.get(read.get("frame")),
            "trigger": GT._f(read.get("trigger")), "stop": GT._f(read.get("stop")),
            "risk_pct": GT._f(read.get("risk_pct")), "r_usd": GT._f(read.get("r_usd")),
            "trigger_text": trigger_text(read), "stop_text": stop_text(read),
            "listed_why": read.get("listed_why"),
            "criteria": [LT._crit(c) for c in read.get("criteria") or [] if isinstance(c, dict)],
            "chips": chips(doc, read, caps),
            "bars5": bars, "curves5": curves, "vol_avg5": vol_avg,
            "as_of_bar_t5": doc.get("as_of_bar_t5"), "entry_bar_t": read.get("entry_bar_t"),
            "read_at_text": LT.READ_AT_TEXT.format(hhmm=GT._et(at).strftime("%H:%M")) if at else None,
            "not_reread": old,
            "not_reread_text": LT.NOT_REREAD_TEXT.format(hhmm=GT._et(at).strftime("%H:%M")) if old else None,
            "live_level": None, "not_rung_text": None,
            **fold,
            "watch": LT.watch_of(doc, setup, read, ctx, exited=fold["ended"]),  # 2026-12-25 watch ended ≠ trade exit
            "ema_blink": None,
            "chart": LCH.board_block(doc, setup, read, bars),                   # 2026-12-23 🥇 strategy charts (§3.2)
            "gajjala": {"setup": setup, "state": st}}


def tiles_for(reads: list, *, caps: dict, latest_at: Optional[datetime] = None, ctx: Optional[dict] = None) -> list:
    """Both short setups in ONE list: every read in a carded state (a `none` read is never carded), ordered by state
    rank, the newest breakdown first, then symbol (luk.tab._order_key — the long order's one engine)."""
    out = []
    for doc in reads or []:
        if not isinstance(doc, dict) or not doc.get("symbol"):
            continue
        setups = doc.get("setups") if isinstance(doc.get("setups"), dict) else {}
        for setup in LC.LUK_SHORT_SETUPS:
            r = setups.get(setup)
            if isinstance(r, dict) and r.get("state") in LT.TILE_STATES:
                out.append(tile_of(doc, setup, caps=caps, latest_at=latest_at, ctx=ctx))
    out.sort(key=LT._order_key)
    return out


# ── what was read, and the empty state ─────────────────────────────────────────────────────────────────────────────
def cover_text(shorts) -> Optional[str]:
    """The latest pass doc's `shorts` block → the coverage sentence; None when there is no block. Every number is the
    block's count or a constants name (LUK_PARABOLIC_ADR_MULT, LUK_WEEKLY_EMA, LUK_SHORT_SHORTLIST_MAX,
    LUK_DAILY_MAX_NEW_PER_PASS)."""
    if not isinstance(shorts, dict):
        return None
    n = {k: int(GT._f(shorts.get(k)) or 0) for k in COVER_KEYS}
    cut = COVER_CUT_TEXT.format(cut_n=n["cut_n"], cap=LC.LUK_SHORT_SHORTLIST_MAX) if n["cut_n"] > 0 else ""
    return COVER_TEXT.format(read_n=n["read_n"], candidates_n=n["candidates_n"], cut=cut,
                             parabolic_n=n["parabolic_n"], mult=LC.LUK_PARABOLIC_ADR_MULT, wema=LC.LUK_WEEKLY_EMA,
                             facts_n=n["facts_n"], universe_n=n["universe_n"],
                             per_pass=LC.LUK_DAILY_MAX_NEW_PER_PASS)


def counts_block(reads: list, shorts, session: date, *, read_ok: bool = True) -> tuple:
    """(counts, counts_scope) of the ↓ shorts sub: the states of the SHORT setups in the short reads, the short step's
    own read / candidates numbers, and None + a word where this side has no number (never the long side's). The reads
    could not be read, or none is on file and the step did not run → every count None."""
    ran = isinstance(shorts, dict) and not shorts.get("skipped")
    c = {k: 0 for k in LT.COUNT_STATES}
    words = dict(COUNTS_NULL_WORDS)
    for doc in reads or []:
        setups = doc.get("setups") if isinstance(doc.get("setups"), dict) else {}
        for setup in LC.LUK_SHORT_SETUPS:
            r = setups.get(setup)
            st = LT.served_state(r, session) if isinstance(r, dict) else None
            if st in c:
                c[st] += 1
    if not read_ok or not (reads or ran):
        c = {k: None for k in c}
    for k, src in COUNTS_OWN.items():
        n = GT._f(shorts.get(src)) if ran else None
        c[k] = int(n) if n is not None else None
    c.update(dict.fromkeys(COUNTS_NULL_WORDS))
    for k, v in c.items():
        if v is None:
            words.setdefault(k, COUNTS_NOT_READ_WORD)
    return c, LT.counts_scope(SIDE, LC.LUK_SHORT_SETUPS, words)


def counts_text(tiles: list, shorts) -> str:
    """The short sub's counts line, never "no shorts": no `shorts` block → NOT_RUN_TEXT; a skipped step → its reason
    in plain words (SKIPPED_WHY, never the raw code);
    no card → "no short card — " + the cover sentence; else the per-state counts + the cover sentence. `tiles` = every
    short card of the session (ended included)."""
    if not isinstance(shorts, dict):
        return NOT_RUN_TEXT
    sk = shorts.get("skipped")
    if sk:
        why = SKIPPED_WHY.get(sk, SKIPPED_WHY_OTHER) if isinstance(sk, str) else SKIPPED_WHY_NONE
        return SKIPPED_TEXT.format(why=why)
    cover = cover_text(shorts) or ""
    tiles = [t for t in tiles or [] if isinstance(t, dict)]
    if not tiles:
        return NO_CARD_TEXT + cover
    c = {s: 0 for s in LT.TILE_STATES}
    for t in tiles:
        if t.get("state") in c:
            c[t["state"]] += 1
    return COUNTS_TEXT.format(**c) + cover


def legend() -> list:
    """One row per carded state (STATE_LABEL) + the late-facts row — the long counts_legend's {key, word, text}."""
    rows = [{"key": s, "word": STATE_WORD[s], "text": STATE_LABEL[s]} for s in LT.TILE_STATES]
    return rows + [{"key": LATE_KEY, "word": LATE_WORD, "text": LATE_TEXT}]


def ended_block(ended: list, focus: str, limit: int, *, is_today: bool, session: date) -> dict:
    """luk.tab.ended_block (the one fold engine) with the short head words — a short card ends only at its stop."""
    out = LT.ended_block(ended, focus, limit, is_today=is_today, session=session)
    when = LT.ENDED_WHEN_TODAY if is_today else LT.ENDED_WHEN_DAY.format(md=f"{session:%m-%d}")
    out["head_text"] = ENDED_HEAD_TEXT.format(when=when)
    return out


__all__ = ["TITLE", "STATE_LABEL", "ORDER_NOTE", "NOT_RUN_TEXT", "SKIPPED_TEXT", "SKIPPED_WHY", "lines",
           "stop_text",
           "trigger_text", "chips", "tile_of", "tiles_for", "cover_text", "counts_text", "counts_block", "legend", "ended_block",
           "setup_label"]
