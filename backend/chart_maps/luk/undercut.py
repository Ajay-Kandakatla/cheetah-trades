"""🥇 Luk · undercut and reclaim — closed bars in, partial observations out (2026-12-30, spec luk-undercut §3.2, W1).

THE ASK (Ajay via Dot, 2026-12-30): "add undercut and reclaim alerts on the persistent Luk strong-stock watchlist … detect
daily 9/21/50 EMA/support and intraday VWAP/defined pivot undercut separately, report initial breach vs completed 1m
reclaim and 5m confirmation, reference level … structural invalidation and dedupe. Keep A+ criteria unchanged, no forced
trades, no extra data feed." Daily support is not built (his call, spec §7 Q10).

LEVELS, each from its own engine, never mixed and never merged, even at one price:
  ema9 / ema21 / ema50   yesterday's finished daily EMA (`chart_maps.ema_reads`), fixed all day
  vwap                   the Luk card's 09:30 VWAP (`shorts.rth_vwap`), the value AT the bar being judged
  pdl                    the prior-day low (`daily.facts_from_frame`), fixed all day
  orl                    the low of the first LC.LUK_ORH_CANDLE_MIN-minute candle (`bars.rth_low`), fixed all day

INTRADAY RULE. Today's closed regular-session bars, stamped at or before `close_et`; L = the level at that bar; a bar with
no level is skipped and is nobody's "bar before". Compares use `gajjala.ledger._D` (the exact printed decimal).
  breach           1m   the first close under L whose bar before closed at or above its L
  reclaim_1m       1m   the first later close above L
  confirm_5m       5m   the FIRST 5-minute bar that closes strictly later than the reclaim bar, closed above L
  unconfirmed_5m   5m   that same bar closed at or under L (judged once; no later bar is tried)
                        A 5-minute bar is judged only once its minutes are in: a closed 1-minute bar stamped at or after its
                        close is on file. A feed that is minutes behind gives no verdict yet, never one off part of the bar.
  invalidated      1m   the first bar after the reclaim whose low is at or under the low of day at the reclaim
A close exactly at the level is neither an undercut nor a reclaim. The first bar of the day has no bar before it: a name
that opens under a level has no breach until it closes at or above it once (`under_since_open`). One event per (session,
symbol, kind, stage).

DAILY RULE, a separate stage that never joins the chain above: `daily_close_under` = a NEW daily close under that day's own
EMA (under on D-1, at or above on D-2).

NOT BUILT: a tolerance, a minimum depth, a time limit to reclaim, a re-arm, a cooldown (the five None constants).

PURE. Never fetches, never writes, never reads a clock or a switch. Observation only: no A+ rule reads it and nothing here
trades or sizes. UNMEASURED.
"""
from __future__ import annotations

from datetime import time
from typing import Callable, NamedTuple, Optional

from chart_maps import ema_reads as ER
from chart_maps.gajjala.ledger import _D, _num
from chart_maps.luk import bars as LB
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as DT
from chart_maps.luk import shorts as SH

EMA_KINDS = tuple(f"ema{n}" for n in ER.EMA_READ_SPANS)
VWAP, PDL, ORL = "vwap", "pdl", "orl"
KINDS = EMA_KINDS + (VWAP, PDL, ORL)
FAMILY = {**{k: "daily_ema" for k in EMA_KINDS}, VWAP: "vwap", PDL: "pivot", ORL: "pivot"}
BREACH, RECLAIM, CONFIRM, UNCONFIRMED, INVALIDATED = STAGES = (
    "breach", "reclaim_1m", "confirm_5m", "unconfirmed_5m", "invalidated")
DAILY_STAGE = "daily_close_under"
DAILY_FRAME = "1d"
EMA_UNKNOWN, SPLIT_TODAY, NO_DAILY_FACTS, NO_FIRST_CANDLE, NO_VWAP = WHY = (
    "ema_unknown", "split_today", "no_daily_facts", "no_first_candle", "no_vwap")
LEVEL_SRC = {**{k: ER.__name__ for k in EMA_KINDS}, VWAP: SH.__name__, PDL: "chart_maps.luk.daily", ORL: LB.__name__}


class Row(NamedTuple):
    """One closed bar with the level that stood at it. `t` = the ET close stamp "%Y-%m-%d %H:%M"."""
    t: str
    close: float
    low: float
    level: float


def event_id(session_iso: str, sym: str, kind: str, stage: str) -> str:
    return f"UR:{session_iso}|{sym}|{kind}|{stage}"


# ── the levels ───────────────────────────────────────────────────────────────────────────────────────────────────
def _read_ok(read, day_iso: str) -> bool:
    """An `ema_reads` daily read that is readable and is of exactly that session."""
    return bool(read) and read.get("state") == "ok" and str(read.get("as_of") or "")[:10] == day_iso


def _by_span(read) -> dict:
    return {row["span"]: row for row in (read.get("emas") or [])}


def _level(kind: str, *, value=None, series=None, as_of=None, why=None) -> dict:
    return {"value": value, "series": series, "src": LEVEL_SRC[kind], "as_of": as_of, "why": why}


def levels_of(F, facts, ema_read, session_iso: str, prev_iso: str, *, split_today: bool = False) -> dict:
    """{kind: {"value", "series", "src", "as_of", "why"}}. A level that cannot be read is None with its `why`, never 0.
    `ema_read` = `ema_reads.reads_for(...)["reads"][SYM]["daily"]` as of `prev_iso`; `facts` = the pass's daily facts."""
    out = {}
    emas = _by_span(ema_read) if _read_ok(ema_read, prev_iso) else {}
    for n, kind in zip(ER.EMA_READ_SPANS, EMA_KINDS):
        v = _num((emas.get(n) or {}).get("value"))
        if split_today:
            out[kind] = _level(kind, why=SPLIT_TODAY)
        elif v is None:
            out[kind] = _level(kind, why=EMA_UNKNOWN)
        else:
            out[kind] = _level(kind, value=v, as_of=prev_iso)

    series = SH.rth_vwap(F)
    out[VWAP] = _level(VWAP, series=series) if series else _level(VWAP, why=NO_VWAP)

    low = _num(facts.get("prev_low")) if facts and str(facts.get("as_of") or "")[:10] == prev_iso else None
    if split_today:
        out[PDL] = _level(PDL, why=SPLIT_TODAY)
    elif low is None:
        out[PDL] = _level(PDL, why=NO_DAILY_FACTS)
    else:
        out[PDL] = _level(PDL, value=low, as_of=prev_iso)

    f1 = DT._frame(F, DT.ONE)
    first_t = f"{session_iso} {DT._open_plus(LC.LUK_ORH_CANDLE_MIN).strftime('%H:%M')}"
    low = LB.rth_low(F, first_t) if f1 is not None and first_t in f1.t else None
    out[ORL] = _level(ORL, why=NO_FIRST_CANDLE) if low is None else _level(ORL, value=low, as_of=first_t)
    return out


def rows_of(F, lvl: dict, close_et: time, *, frame: str = DT.ONE) -> list:
    """Today's closed regular-session bars of `frame`, stamped at or before `close_et`, each with its level. A moving
    level is the one at the bar's own stamp on 1m, and at the last minute at or before the stamp on 5m."""
    fr = DT._frame(F, frame)
    series = lvl.get("series")
    stamps = sorted(series) if series and frame != DT.ONE else []
    out = []
    for i in DT._today_rth(fr):
        t = fr.t[i]
        if DT._tod(t) > close_et:
            continue
        if series is None:
            level = lvl.get("value")
        elif frame == DT.ONE:
            level = series.get(t)
        else:
            level = series.get(max((s for s in stamps if s <= t), default=None))
        if level is not None:
            out.append(Row(t, fr.c[i], fr.l[i], level))
    return out


# ── the chain ────────────────────────────────────────────────────────────────────────────────────────────────────
def _first_breach(rows1: list) -> Optional[Row]:
    for before, r in zip(rows1, rows1[1:]):
        if _D(r.close) < _D(r.level) and _D(before.close) >= _D(before.level):
            return r
    return None


def walk(rows1: list, rows5: list, lod_at: Callable, *, stored: Optional[dict] = None,
         through: Optional[str] = None) -> list:
    """The stages of one (symbol, kind) that are NOT in `stored` ({stage: event doc}), in STAGES order; their `bar_t` need
    not be in that order. A stored breach or reclaim is taken as is, never recomputed. `lod_at(stamp)` = the regular
    session's low of day through that bar. `through` = the stamp of the newest closed 1-minute bar on file, any session (the
    last 5-minute bar of the day may be proven by an after-hours minute); None = the newest of `rows1`."""
    have = stored or {}
    through = through or (rows1[-1].t if rows1 else "")
    out = []

    def add(stage, frame, row, **extra):
        out.append({"stage": stage, "bar_frame": frame, "bar_t": row.t, "bar_close": row.close, "level": row.level,
                    "breach_t": breach_t, "reclaim_t": None, "inval_level": None, "inval_src": None, **extra})

    br, rc = have.get(BREACH), have.get(RECLAIM)
    if br:
        breach_t = br["bar_t"]
    else:
        hit = _first_breach(rows1)
        if rc:
            breach_t = rc["breach_t"]                           # the reclaim on file names its own breach
            hit = hit if hit is not None and hit.t == breach_t else None
        elif hit is None:
            return []
        else:
            breach_t = hit.t
        if hit is not None:
            add(BREACH, DT.ONE, hit)

    if rc:
        reclaim_t, inval = rc["bar_t"], rc.get("inval_level")
    else:
        hit = next((r for r in rows1 if r.t > breach_t and _D(r.close) > _D(r.level)), None)
        if hit is None:
            return out
        reclaim_t, inval = hit.t, lod_at(hit.t)
    after = {"reclaim_t": reclaim_t, "inval_level": inval, "inval_src": None if inval is None else DT.SRC_LOD}
    if not rc:
        add(RECLAIM, DT.ONE, hit, **after)

    if not have.get(CONFIRM) and not have.get(UNCONFIRMED):     # one bar, judged once
        five = next((r for r in rows5 if r.t > reclaim_t), None)
        if five is not None and five.t <= through:              # else its last minutes are not in: the next pass judges it
            add(CONFIRM if _D(five.close) > _D(five.level) else UNCONFIRMED, DT.FIVE, five, **after)

    if not have.get(INVALIDATED) and inval is not None:
        hit = next((r for r in rows1 if r.t > reclaim_t and _D(r.low) <= _D(inval)), None)
        if hit is not None:
            add(INVALIDATED, DT.ONE, hit, **after)
    return out


def under_since_open(rows1: list) -> bool:
    """At least one bar, and none of them ever closed at or above its level."""
    return bool(rows1) and all(_D(r.close) < _D(r.level) for r in rows1)


def _event(kind: str, ev: dict, *, src: str, as_of, moves: bool) -> dict:
    return {"kind": kind, "family": FAMILY[kind], "stage": ev["stage"], "bar_frame": ev["bar_frame"], "bar_t": ev["bar_t"],
            "bar_close": ev["bar_close"], "level": ev["level"], "level_src": src, "level_as_of": as_of,
            "level_moves": moves, "breach_t": ev["breach_t"], "reclaim_t": ev["reclaim_t"],
            "inval_level": ev["inval_level"], "inval_src": ev["inval_src"]}


def read_symbol(F, facts, ema_read, session_iso: str, prev_iso: str, close_et: time, *, split_today: bool = False,
                stored: Optional[dict] = None) -> dict:
    """{"events": [...], "kinds": {kind: {"read", "why", "under_since_open"}}} for one name. `stored` = {kind: {stage:
    doc}} of this session. A fixed level already on file wins over today's read of it, even when that read is unavailable:
    a re-adjusted daily bar must not move the level in the middle of a chain."""
    levels = levels_of(F, facts, ema_read, session_iso, prev_iso, split_today=split_today)
    events, kinds = [], {}
    f1 = DT._frame(F, DT.ONE)
    through = f1.t[-1] if f1 is not None and len(f1.t) else None
    for kind in KINDS:
        lvl, have = levels[kind], (stored or {}).get(kind) or {}
        on_file = next((have[s] for s in STAGES if have.get(s)), None)
        if on_file and kind != VWAP:
            lvl = {**lvl, "value": on_file["level"], "src": on_file["level_src"], "as_of": on_file["level_as_of"],
                   "why": None}
        rows1 = rows_of(F, lvl, close_et)
        rows5 = rows_of(F, lvl, close_et, frame=DT.FIVE)
        for ev in walk(rows1, rows5, lambda t: LB.rth_low(F, t), stored=have, through=through):
            events.append(_event(kind, ev, src=lvl["src"], as_of=ev["bar_t"] if kind == VWAP else lvl["as_of"],
                                 moves=kind == VWAP))
        kinds[kind] = {"read": lvl["why"] is None, "why": lvl["why"], "under_since_open": under_since_open(rows1)}
    return {"events": events, "kinds": kinds}


# ── the daily stage ──────────────────────────────────────────────────────────────────────────────────────────────
def daily_under(read_d1, read_d2, d1_iso: str, d2_iso: str, close_et: time) -> dict:
    """{"events", "sides", "why"}: a NEW daily close under an EMA. `read_d1` / `read_d2` = the `ema_reads` daily reads as of
    D-1 and D-2, `close_et` = D-1's own close. `sides` = where D-1 closed ({"9": "below", …}), None when D-1 is unread."""
    ok1, ok2 = _read_ok(read_d1, d1_iso), _read_ok(read_d2, d2_iso)
    now = _by_span(read_d1) if ok1 else {}
    sides = {str(n): (now.get(n) or {}).get("side", ER.UNKNOWN) for n in ER.EMA_READ_SPANS} if ok1 else None
    if not (ok1 and ok2):
        return {"events": [], "sides": sides, "why": EMA_UNKNOWN}
    before = _by_span(read_d2)
    bar_t = f"{d1_iso} {close_et.strftime('%H:%M')}"
    events = []
    for n, kind in zip(ER.EMA_READ_SPANS, EMA_KINDS):
        if sides[str(n)] == ER.BELOW and (before.get(n) or {}).get("side") in (ER.ABOVE, ER.AT):
            ev = {"stage": DAILY_STAGE, "bar_frame": DAILY_FRAME, "bar_t": bar_t, "bar_close": read_d1["close"],
                  "level": now[n]["value"], "breach_t": bar_t, "reclaim_t": None, "inval_level": None,
                  "inval_src": None}
            events.append(_event(kind, ev, src=LEVEL_SRC[kind], as_of=d1_iso, moves=False))
    return {"events": events, "sides": sides, "why": None}


__all__ = ["KINDS", "FAMILY", "STAGES", "DAILY_STAGE", "WHY", "Row", "event_id", "levels_of", "rows_of", "walk",
           "under_since_open", "read_symbol", "daily_under"]
