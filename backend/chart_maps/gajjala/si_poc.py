"""🎯 POC tracker — the profile, the facts, the night and the stats writer (2026-11-28, SPEC sipoc rev 2 §3.3, WP be-track).

Ajay 2026-11-28, verbatim: "Create a new tab for POC and track it please.. Just to check if POC is actually working
out... Track them on the SI tab stocks only.."

🔴 Outside Gajjala's playbook (he never uses POC). Display + measurement only: no push, no alert, no gate, no sort on any
other sub, no trade, no lane. UNMEASURED.

Who: every 🏁 ledger row (si_track) dated COHORT_START or later — a name the 🩳 sub listed on a session; each later
🏁 day joins on its own night, nothing manual. Facts are OBSERVATIONS of one name-day
(the regular-hours and the extended-hours volume profile, the regular 5-minute path, its open / high / low / close,
the split flags); every derived level, touch, hold and count lives in si_poc_math and is rebuilt from scratch nightly.

The ONE engine: orderflow.tape's volume profile, called once in `_engine`, fed prices in CENTS (PRICE_UNIT) so its
two-decimal print keeps the sub-dollar tick (HIS CALL 2). Its bucket count and value-area share are the engine's own.

Storage: gajjala_state only — `si_poc|YYYY-MM-DD` (the facts of one session, a LIST), `si_poc_stats`, `si_poc_cards`.
EVERY write goes through si_track._write_session (the fault-aware writer): a write that did not land is a
`write:<doc id>` fault, never counted, never reported as done (spec C4). Reads that decide a write are fault-aware
(si_track.state_read: None = a read fault). The 1-minute loader and the split check are the only outside calls, under
the night's own si_track.Budget. Not advice.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import si_follow as SF
from chart_maps.gajjala import si_track as SIT

log = logging.getLogger("chart_maps.gajjala.si_poc")

# ── constants (every number by name) ──────────────────────────────────────────────────────────────────────────────
STATE_FMT = "si_poc|{date}"            # TRANSPORT — one gajjala_state doc per session
STATS_ID = "si_poc_stats"              # TRANSPORT
CARDS_ID = "si_poc_cards"              # TRANSPORT
VERSION = 1                            # TRANSPORT
HORIZON = GC.LEDGER_SPAN_SESSIONS      # D+1 … D+H, by name
WINDOWS = ("rth", "ext")
PRIMARY_WINDOW = WINDOWS[0]            # MINE — the standard regular-hours profile (HIS CALL 1)
PRICE_UNIT = 100                       # MINE — the engine is fed CENTS so its 2-decimal print keeps the sub-dollar tick (HIS CALL 2)
PX_DP = 4                              # derived: 2 decimals of a cent
PRICE_SPLIT = 1.0                      # the house "$1 and over" line — a typed copy of trading.broker_alpaca.SUB_DOLLAR_LINE (a test pins it)
SHUFFLE_SHIFT = 1                      # MINE — the donor is the next name A–Z (HIS CALL 6)
CARD_DAYS = GC.LEDGER_SPAN_SESSIONS    # chart days kept in CARDS_ID
ROUND_MOVE_PCT = 0.5                   # MINE — the rounding check's "moved" line, % of price: a method of the check, never a rule [C9]
# [Ajay 11-28 cohort] verbatim, after asking for the tab: "actually run them on todays added stocks and keep them adding
# to this.." · "That you dynamically add everyday". Sat 11-28 was closed, so "today's" = the latest session, Fri 11-27:
# the first 🏁 listing day tracked. Every 🏁 day on or after it joins the cohort on its own night (the 20:15 ET record
# walks the index); a 🏁 row dated before it is never a tracked name, a fact, a unit, a card or a stats row.
COHORT_START = "2026-11-27"
FACT_STATES = ("ok", "no_bars", "no_trade", "split_unread")
FACT_RETRY = ("no_bars", "split_unread")
FACT_KEYS = ("symbol", "state", "retry", "load", "split_pair", "split_prior", "rth", "ext",
             "open", "high", "low", "close", "path")      # observations only — every derived level lives in si_poc_math
NIGHT_KEYS = ("session", "sessions", "facts", "pending", "no_trade", "loads", "split_calls", "deferred_cap",
              "cards", "stats", "faults")
# faults: "no_store" · "index_read" · "read:<iso>" · "session:<iso>:<Type>" · "write:<doc id>" · "cards:<Type>" ·
#         "stats:<Type>" · "night:<Type>"

_f, _pos, _d, _iso = SIT._f, SIT._pos, SIT._d, SIT._iso


def _minutes_of(t) -> int:
    return t.hour * 60 + t.minute


def _hhmm(t) -> str:
    return SIT._hhmm(t)


# ── the ONE engine ────────────────────────────────────────────────────────────────────────────────────────────────
def _engine(frame) -> Optional[dict]:
    """THE one call of the house volume-profile engine in the package (lazy import). Nothing else: its bucket count and
    value-area share are the engine's own."""
    from orderflow import tape as TP
    return TP.volume_profile(frame)


def _clean(frame):
    """The frame with only rows whose price column(s) and volume are finite numbers (a NaN minute never reaches the
    engine); None when nothing is left or a column is missing."""
    if frame is None or not len(frame):
        return None
    cols = list(getattr(frame, "columns", []))
    if "close" not in cols or "volume" not in cols:
        return None
    import numpy as np
    import pandas as pd
    df = frame.copy()
    use = ["close", "volume"] + (["vwap_bar"] if "vwap_bar" in cols else [])
    for c in use:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    ok = np.isfinite(df[use].to_numpy(dtype=float)).all(axis=1)
    df = df[ok]
    return df if len(df) else None


def _run(frame) -> Optional[dict]:
    if frame is None:
        return None
    try:
        ans = _engine(frame)
    except Exception as exc:                                    # noqa: BLE001 — a profile that cannot be built is None
        log.warning("si poc: profile failed: %s", type(exc).__name__)
        return None
    return ans if isinstance(ans, dict) else None


def profile_of(frame) -> Optional[dict]:
    """{"poc", "vah", "val"} — the engine on the frame with `close` and `vwap_bar` (when present) × PRICE_UNIT, its
    answer ÷ PRICE_UNIT rounded to PX_DP. None when the engine answers None or any of the three is not finite > 0."""
    df = _clean(frame)
    if df is None:
        return None
    df = df.copy()
    df["close"] = df["close"] * PRICE_UNIT
    if "vwap_bar" in df.columns:
        df["vwap_bar"] = df["vwap_bar"] * PRICE_UNIT
    ans = _run(df)
    if ans is None:
        return None
    out = {}
    for k, src in (("poc", "poc"), ("vah", "value_area_high"), ("val", "value_area_low")):
        v = _pos(ans.get(src))
        if v is None:
            return None
        out[k] = round(v / PRICE_UNIT, PX_DP)
    return out


def raw_profile(frame) -> Optional[dict]:
    """The engine on the frame AS IS (the Tape tab's own print): {"poc", "vah", "val", "low", "high"}. The rounding
    check only — never a fact, the stats or the tab."""
    ans = _run(_clean(frame))
    if ans is None:
        return None
    out = {"poc": _pos(ans.get("poc")), "vah": _pos(ans.get("value_area_high")),
           "val": _pos(ans.get("value_area_low")), "low": _pos(ans.get("session_low")),
           "high": _pos(ans.get("session_high"))}
    return out if all(out[k] is not None for k in ("poc", "vah", "val")) else None


# ── the windows and the regular path ──────────────────────────────────────────────────────────────────────────────
def windows_of(raw, day) -> dict:
    """{"rth": frame, "ext": frame} — the 1-minute rows of `day` (ET) with a clock in [ET_RTH_OPEN, the day's regular
    close) and in [ET_PREMARKET_OPEN, the day's extended close) — the house half-day table. None for a window when
    the frame is missing or holds no such minute."""
    out = {w: None for w in WINDOWS}
    d = _d(day)
    if raw is None or not len(raw) or d is None:
        return out
    import numpy as np
    import pandas as pd
    try:
        idx = pd.DatetimeIndex(raw.index)
    except (TypeError, ValueError):
        return out
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    et = idx.tz_convert(SIT.ET)
    on_day = (et.year == d.year) & (et.month == d.month) & (et.day == d.day)
    mins = np.asarray(et.hour * 60 + et.minute)
    reg_lo, reg_hi = _minutes_of(SIT.ET_RTH_OPEN), _minutes_of(SIT._reg_close(d))
    ext_lo, ext_hi = _minutes_of(SIT.ET_PREMARKET_OPEN), _minutes_of(SIT._closes(d)[1])
    for w, lo, hi in ((WINDOWS[0], reg_lo, reg_hi), (WINDOWS[1], ext_lo, ext_hi)):
        sel = np.asarray(on_day) & (mins >= lo) & (mins < hi)
        part = raw[sel]
        out[w] = part if len(part) else None
    return out


def path_of(bars5, day) -> dict:
    """{"path", "open", "high", "low", "close"} of the day's REGULAR 5-minute bars (`s` absent, START in
    [ET_RTH_OPEN, the day's regular close)): path rows [start, high, low, close]; open = the first regular bar's open,
    close = the last one's close. No regular bar → every value None."""
    out = {"path": None, "open": None, "high": None, "low": None, "close": None}
    d = _d(day)
    if d is None:
        return out
    lo, hi = _hhmm(SIT.ET_RTH_OPEN), _hhmm(SIT._reg_close(d))
    reg = []
    for b in SIT.day_bars({"tile": {"bars5": bars5 if isinstance(bars5, list) else []}}, d):
        if b.get("s") is not None:
            continue
        start = SIT.bar_start(b)
        if lo <= start < hi:
            reg.append([start, _f(b.get("h")), _f(b.get("l")), _f(b.get("c")), _f(b.get("o"))])
    if not reg:
        return out
    out["path"] = [r[:4] for r in reg]
    out["open"] = reg[0][4]
    out["close"] = reg[-1][3]
    highs = [r[1] for r in reg if r[1] is not None]
    lows = [r[2] for r in reg if r[2] is not None]
    out["high"] = max(highs) if highs else None
    out["low"] = min(lows) if lows else None
    return out


# ── who is followed ───────────────────────────────────────────────────────────────────────────────────────────────
def in_cohort(x) -> bool:
    """True when `x` (a date / ISO string) is COHORT_START or later [Ajay 11-28 cohort]. Not a date → False."""
    d = _d(x)
    return d is not None and d.isoformat() >= COHORT_START


def cohort_dates(dates) -> list:
    """The 🏁 index dates (ascending) that are in the cohort — the ONE cohort filter every ledger walk goes through."""
    return sorted({_iso(x) for x in dates or [] if in_cohort(x)})


def cohort_rows(st, dates=None) -> list:
    """The 🏁 rows of the cohort days only (fault-aware reads, one session doc a cohort day); a row whose own `date` is
    before COHORT_START is dropped too. RAISES si_track.ReadFault on an index / session read fault."""
    out = []
    for iso in cohort_dates(SIT.index_dates(st) if dates is None else dates):
        out.extend(r for r in SIT.session_doc(st, iso, strict=True).get("rows") or []
                   if isinstance(r, dict) and in_cohort(r.get("date")))
    return out


def _rows_by(rows) -> dict:
    return {str(r.get("symbol") or "").upper(): r for r in rows or [] if isinstance(r, dict) and r.get("symbol")}


def tracked(st, session, *, index=None, cache: Optional[dict] = None) -> list:
    """Symbols (A–Z) with a 🏁 row on `session` or on any of the HORIZON market sessions before it — cohort days only
    (a 🏁 day before COHORT_START is never read). `cache` = {iso: the 🏁 rows of that session} (filled here). RAISES
    si_track.ReadFault on an index / session read fault."""
    d = _d(session)
    have = set(cohort_dates(index if index is not None else SIT.index_dates(st)))
    syms = set()
    for x in SF._prev_n(d, HORIZON):
        iso = x.isoformat()
        if iso not in have:
            continue
        if cache is not None and iso in cache:
            got = cache[iso]
        else:
            got = SIT.session_doc(st, x, strict=True).get("rows") or []
            if cache is not None:
                cache[iso] = got
        for r in got:
            if isinstance(r, dict) and isinstance(r.get("symbol"), str) and r["symbol"]:
                syms.add(r["symbol"].upper())
    return sorted(syms)


def ledger_traded(rows_day, rows_prev, sym, iso) -> bool:
    """The 🏁 ledger's own proof that `sym` traded on `iso` [C6]: its row of that day is graded "ok", OR its row of the
    market day before has `next` dated `iso` with state "ok". No row → False."""
    r = (rows_day or {}).get(sym)
    if isinstance(r, dict) and r.get("outcome_state") == SIT.OUTCOME_STATES[0]:
        return True
    p = (rows_prev or {}).get(sym)
    nx = p.get("next") if isinstance(p, dict) and isinstance(p.get("next"), dict) else None
    return bool(nx is not None and nx.get("date") == _iso(iso) and nx.get("state") == SIT.NEXT_STATES[1])


# ── one fact ──────────────────────────────────────────────────────────────────────────────────────────────────────
def split_flags(ctx, sym, day, today, wide_lo) -> Optional[tuple]:
    """(pair, prior): a split in (prev(day), today] (the pair with the day before cannot be compared) / in
    (day, today] (this day cannot be the prior of the next). ONE wide lookup per name per run first (memoized on
    (sym, wide_lo, today)); False → (False, False); unread → None; otherwise the two narrow lookups, either unread →
    None."""
    d, t = _d(day), _d(today)
    w = ctx.split(sym, wide_lo, t)
    if w is False:
        return (False, False)
    if w is None:
        return None
    pair = ctx.split(sym, SIT._prev_day(d), t)
    if pair is None:
        return None
    prior = False
    if d < t:
        pr = ctx.split(sym, d, t)
        if pr is None:
            return None
        prior = pr is not False
    return (pair is not False, prior)


def _blank_fact(sym: str) -> dict:
    f = dict.fromkeys(FACT_KEYS)
    f["symbol"] = sym
    return f


def day_fact(ctx, sym, day, status, *, today, wide_lo, traded=False) -> tuple:
    """(fact, chart bars | None) of one name-day — observations only:
    1. the 1-minute day (ctx.load). None / empty → "no_trade" (terminal, kept, counted) ONLY when the provider answered
       with no bars, the stored read holds no bar of that day AND the 🏁 ledger does not say it traded (`traded`);
       otherwise "no_bars", retried.
    2. the split flags; unread → "split_unread", retried.
    3. the house resampler's stand-in read (no prior-day load); no 5-minute bar → "no_bars", retried.
    4. the two profiles and the regular path. Every number through si_track._f (never NaN)."""
    d = _d(day)
    iso = d.isoformat()
    f = _blank_fact(sym)
    raw = ctx.load(sym, d)
    got = status.get((sym, iso))
    if raw is None or not len(raw):
        stored = ctx.st.get_read(d, sym)
        had = bool(SIT.day_bars(stored, d)) if isinstance(stored, dict) else False
        if got == SF.LOADS[2] and not had and not traded:
            f.update(state=FACT_STATES[2], retry=False, load=SF.LOADS[2])
        else:
            f.update(state=FACT_STATES[1], retry=True, load=got if got in SF.LOADS else SF.LOADS[4])
        return f, None
    flags = split_flags(ctx, sym, d, today, wide_lo)
    if flags is None:
        f.update(state=FACT_STATES[3], retry=True, load=got if got in SF.LOADS else SF.LOADS[1])
        return f, None
    try:
        doc = SIT.standin_read(sym, d, None, raw, ctx.now)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("si poc: stand-in read %s %s failed: %s", sym, iso, type(exc).__name__)
        doc = None
    bars5 = SIT._tile(doc, "bars5")
    if not bars5:
        f.update(state=FACT_STATES[1], retry=True, load=got if got in SF.LOADS else SF.LOADS[1])
        return f, None
    win = windows_of(raw, d)
    p = path_of(bars5, d)
    f.update(state=FACT_STATES[0], retry=False, load=got if got in SF.LOADS else SF.LOADS[1],
             split_pair=bool(flags[0]), split_prior=bool(flags[1]),
             rth=profile_of(win[WINDOWS[0]]), ext=profile_of(win[WINDOWS[1]]),
             open=_f(p["open"]), high=_f(p["high"]), low=_f(p["low"]), close=_f(p["close"]),
             path=[[r[0], _f(r[1]), _f(r[2]), _f(r[3])] for r in p["path"]] if p["path"] else None)
    return f, bars5


def _terminal(f) -> bool:
    return isinstance(f, dict) and f.get("retry") is False and f.get("state") in FACT_STATES \
        and f.get("state") not in FACT_RETRY


def _facts_of(doc) -> dict:
    out = {}
    for f in (doc or {}).get("facts") or []:
        if isinstance(f, dict) and isinstance(f.get("symbol"), str) and f["symbol"]:
            out[f["symbol"].upper()] = f
    return out


def read_facts(st, isos, built=None) -> dict:
    """{iso: {SYM: fact}} — one fault-aware read per session, overlaid with `built` ({iso: {SYM: fact}}). RAISES
    si_track.ReadFault on a read fault."""
    out = {}
    for x in isos:
        iso = _iso(x)
        sid = STATE_FMT.format(date=iso)
        doc = SIT.state_read(st, sid)
        if doc is None:
            raise SIT.ReadFault(sid)
        out[iso] = _facts_of(doc)
        if isinstance(built, dict) and isinstance(built.get(iso), dict):
            out[iso].update(built[iso])
    return out


def fact_days(dates, now) -> list:
    """Every market session from the first cohort 🏁 day through HORIZON sessions after the last one, never past
    tonight. 🏁 days before COHORT_START are not walked."""
    ds = sorted({_d(x) for x in cohort_dates(dates)})
    if not ds:
        return []
    stop = min(SIT.tonight(now), SF._next_n(ds[-1], HORIZON)[-1])
    out, x = [], ds[0]
    while x <= stop:
        if SIT._is_market_day(x):
            out.append(x.isoformat())
        x = SIT._next_day(x)
    return out


def stale_days(days, now) -> set:
    """The days of `days` before the night's look-back (its first session): the night no longer walks them [C5]."""
    lo = SIT.lookback(SIT.tonight(now))[0].isoformat()
    return {_iso(x) for x in days or [] if _iso(x) < lo}


# ── the night ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _blank_night(now) -> dict:
    out = {"session": None, "sessions": [], "facts": 0, "pending": 0, "no_trade": 0, "loads": 0, "split_calls": 0,
           "deferred_cap": 0, "cards": 0, "stats": False, "faults": []}
    try:
        out["session"] = SIT.tonight(now).isoformat()
    except Exception:                                           # noqa: BLE001
        out["session"] = None
    return out


def _et_today(now) -> date:
    t = SIT._utc(now)
    return t.astimezone(SIT.ET).date() if t is not None else SIT.tonight(now)


def fill_night(st, now, *, load_1m=None, split_lookup=None, max_loads=None, write=True, sessions=None,
               force=False) -> dict:
    """The ended sessions of the look-back (or `sessions`), OLDEST first; in a session the tracked names with no
    terminal fact (every tracked name with `force`), A–Z; one fault-aware write per changed session. A write that
    does not land → `write:<doc id>`; that session is not counted, not in `_built` / `_charts`. Its OWN
    si_track.Budget. Returns NIGHT_KEYS + `_built` {iso: {SYM: fact}} and `_charts` {(iso, SYM): bars5} (only for a
    name with a 🏁 row on the market day before `iso`). Never raises."""
    out = _blank_night(now)
    out["_built"], out["_charts"] = {}, {}
    try:
        status: dict = {}
        ctx = SIT.Ctx(st, now, load_1m=SF.loader(load_1m or SIT.default_load_1m, status), split_lookup=split_lookup,
                      budget=SIT.Budget(SIT.MAX_LOADS if max_loads is None else max_loads))
        try:
            have = SIT.index_dates(st)
        except SIT.ReadFault:
            out["faults"].append("index_read")
            return out
        if sessions is None:
            days = [d for d in SIT.lookback(SIT.tonight(now)) if SIT._ended(d, now)]
        else:
            days = [_d(x) for x in sessions if _d(x) is not None]
        days = sorted(set(days))
        if not days:
            return out
        today = _et_today(now)
        wide_lo = SIT._prev_day(days[0])
        stamp = SIT._stamp(now)
        cache: dict = {}
        for d in days:
            iso = d.isoformat()
            sid = STATE_FMT.format(date=iso)
            try:
                cur = SIT.state_read(st, sid)
                if cur is None:                                 # never overwrite on a faulted read
                    out["faults"].append("read:" + iso)
                    continue
                facts = _facts_of(cur)
                syms = tracked(st, d, index=have, cache=cache)
                rows_day = _rows_by(cache.get(iso))
                rows_prev = _rows_by(cache.get(SIT._prev_day(d).isoformat()))
                built, charts = {}, {}
                for sym in syms:
                    if _terminal(facts.get(sym)) and not force:
                        continue
                    f, bars = day_fact(ctx, sym, d, status, today=today, wide_lo=wide_lo,
                                       traded=ledger_traded(rows_day, rows_prev, sym, iso))
                    facts[sym] = f
                    built[sym] = f
                    if bars and sym in rows_prev:
                        charts[(iso, sym)] = bars
                if not built:
                    continue
                if write:
                    try:
                        SIT._write_session(st, sid, {"date": iso, "facts": [facts[s] for s in sorted(facts)],
                                                     "version": VERSION, "updated_at": stamp})
                    except SIT.WriteFault:
                        out["faults"].append("write:" + sid)
                        continue
                out["sessions"].append(iso)
                out["facts"] += len(built)
                out["pending"] += sum(1 for f in built.values() if f.get("retry"))
                out["no_trade"] += sum(1 for f in built.values() if f.get("state") == FACT_STATES[2])
                out["_built"][iso] = built
                out["_charts"].update(charts)
            except Exception as exc:                            # noqa: BLE001 — the next session still runs
                log.warning("si poc: %s failed: %s", iso, type(exc).__name__)
                out["faults"].append("session:%s:%s" % (iso, type(exc).__name__))
        out.update(loads=ctx.budget.loads, split_calls=ctx.budget.split_calls, deferred_cap=ctx.budget.deferred)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("si poc: the night failed: %s", type(exc).__name__)
        out["faults"].append("night:%s" % type(exc).__name__)
    return out


# ── the cards and the stats ───────────────────────────────────────────────────────────────────────────────────────
def write_cards(st, charts, now, *, write=True) -> int:
    """Merge `charts` {(iso, SYM): bars5} into CARDS_ID ({"days": [{"date", "cards": [{"symbol", "bars"}]}], …} —
    lists only; a re-run replaces a card by symbol), keep the newest CARD_DAYS chart days, ONE fault-aware write.
    RAISES si_track.ReadFault on a faulted read (never overwritten) and si_track.WriteFault on a write that did not
    land. Returns the charts written."""
    charts = {k: v for k, v in (charts or {}).items() if isinstance(k, tuple) and len(k) == 2 and v}
    if not charts:
        return 0
    cur = SIT.state_read(st, CARDS_ID)
    if cur is None:
        raise SIT.ReadFault(CARDS_ID)
    days: dict = {}
    for dd in cur.get("days") or []:
        if not isinstance(dd, dict) or _d(dd.get("date")) is None:
            continue
        iso = _iso(dd["date"])
        days[iso] = {c["symbol"]: c for c in dd.get("cards") or []
                     if isinstance(c, dict) and isinstance(c.get("symbol"), str)}
    for (iso, sym), bars in charts.items():
        days.setdefault(_iso(iso), {})[sym] = {"symbol": sym, "bars": list(bars)}
    keep = sorted(days, reverse=True)[:CARD_DAYS]
    doc = {"days": [{"date": iso, "cards": [days[iso][s] for s in sorted(days[iso])]} for iso in keep],
           "version": VERSION, "updated_at": SIT._stamp(now)}
    n = sum(1 for (iso, _s) in charts if _iso(iso) in keep)
    if write:
        SIT._write_session(st, CARDS_ID, doc)
    return n


def _calendar(dates, days, now) -> tuple:
    """(after, ended): after = {listing iso: the HORIZON market sessions after it}; ended = the sessions that ended.
    Cohort listing days only."""
    dates = cohort_dates(dates)
    after = {_iso(x): [y.isoformat() for y in SF._next_n(_d(x), HORIZON)] for x in dates if _d(x) is not None}
    every = set(days) | {y for v in after.values() for y in v} | {_iso(x) for x in dates}
    ended = {x for x in every if _d(x) is not None and SIT._ended(_d(x), now)}
    return after, ended


def write_stats(st, now, *, write=True, built=None, window=PRIMARY_WINDOW, shift=SHUFFLE_SHIFT) -> dict:
    """Rebuild the stats from scratch: the cohort's 🏁 rows (COHORT_START on — dates AND rows), the facts on file
    (+ `built`), si_poc_math.units and .scoreboard (the house study handed in; no floor of its own). Stored — through
    the fault-aware writer — only with `write` AND the default window + shift. RAISES si_track.ReadFault on a read fault and si_track.WriteFault on a write that did
    not land."""
    from chart_maps.gajjala import divergence as DV
    from chart_maps.gajjala import si_poc_math as M
    dates = cohort_dates(SIT.index_dates(st))
    rows = cohort_rows(st, dates)
    days = fact_days(dates, now)
    facts = read_facts(st, days, built)
    after, ended = _calendar(dates, days, now)
    us = M.units(rows, facts, after, ended, stale_days(days, now), window=window, shift=shift, horizon=HORIZON,
                 dp=PX_DP, net_pct=DV.net_pct)
    sb = M.scoreboard(us, GS=SIT._study(), price_split=PRICE_SPLIT)
    keep = [u for u in us if isinstance(u, dict) and u.get("state") != "no_profile"]
    keep.sort(key=lambda u: str(u.get("symbol") or ""))
    keep.sort(key=lambda u: str(u.get("date") or ""), reverse=True)
    doc = {"scoreboard": sb, "units": keep[:SIT.ROWS_MAX], "n_units": len(us), "n_rows": len(keep),
           "through": dates[-1] if dates else None, "computed_at": SIT._stamp(now), "window": window,
           "shift": shift, "version": VERSION}
    if write and window == PRIMARY_WINDOW and shift == SHUFFLE_SHIFT:
        SIT._write_session(st, STATS_ID, doc)
    return doc


# ── the nightly entry ─────────────────────────────────────────────────────────────────────────────────────────────
def record_night(now, *, store=None, **seams) -> dict:
    """The 20:15 ET fenced step: no state collection → `no_store`; an index read fault → `index_read`; an EMPTY index
    → returns at once (no outside call); else fill_night → write_cards → write_stats, each in its own try. `stats`
    True ONLY when the stats doc landed. Never raises."""
    out = _blank_night(now)
    try:
        from chart_maps.gajjala import store as ST
        st = store if store is not None else ST.default()
        if st is None or st.coll(ST.STATE) is None:
            out["faults"].append("no_store")
            return out
        try:
            dates = SIT.index_dates(st)
        except SIT.ReadFault:
            out["faults"].append("index_read")
            return out
        if not dates:
            return out
        res = fill_night(st, now, load_1m=seams.get("load_1m"), split_lookup=seams.get("split_lookup"),
                         max_loads=seams.get("max_loads"))
        for k in ("sessions", "facts", "pending", "no_trade", "loads", "split_calls", "deferred_cap"):
            out[k] = res.get(k, out[k])
        out["faults"].extend(res.get("faults") or [])
        try:
            out["cards"] = write_cards(st, res.get("_charts") or {}, now)
        except SIT.WriteFault:
            out["faults"].append("write:" + CARDS_ID)
        except SIT.ReadFault:
            out["faults"].append("cards:ReadFault")
        except Exception as exc:                                # noqa: BLE001
            out["faults"].append("cards:%s" % type(exc).__name__)
        try:
            write_stats(st, now)
            out["stats"] = True
        except SIT.WriteFault:
            out["faults"].append("write:" + STATS_ID)
        except SIT.ReadFault:
            out["faults"].append("stats:ReadFault")
        except Exception as exc:                                # noqa: BLE001
            log.warning("si poc: stats failed: %s", type(exc).__name__)
            out["faults"].append("stats:%s" % type(exc).__name__)
        out["faults"] = list(dict.fromkeys(out["faults"]))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("si poc: the night failed: %s", type(exc).__name__)
        out["faults"].append("night:%s" % type(exc).__name__)
    return out


# ── the rounding check [C9] — Mongo reads only, no write, no budget, no provider ──────────────────────────────────
def cache_load_1m(sym, day):
    """The CACHED 1-minute day (daytrading.data's intraday cache read) or None — never a provider call."""
    from daytrading import data as dt_data
    from sepa.symbols import for_massive
    return dt_data._mongo_get_day(for_massive(sym), _d(day))


def rounding_row(frame, close) -> dict:
    """{"none": True} when either print is missing; else {"none": False, "moved": the cents print moved the POC by
    more than ROUND_MOVE_PCT of `close`, "collapsed_or_edge": the raw print's value area collapsed (VAL = VAH) or its
    POC sits at the range's low or high}."""
    raw, fed, c = raw_profile(frame), profile_of(frame), _pos(close)
    if raw is None or fed is None or c is None:
        return {"none": True}
    return {"none": False, "moved": abs(raw["poc"] - fed["poc"]) / c * 100.0 > ROUND_MOVE_PCT,
            "collapsed_or_edge": raw["val"] == raw["vah"] or raw["poc"] in (raw["low"], raw["high"])}


def _last_close(frame) -> Optional[float]:
    df = _clean(frame)
    if df is None:
        return None
    return _pos(df["close"].iloc[-1])


def rounding_check(st, *, lo=None, hi=None, load=None) -> dict:
    """Every cohort 🏁 row (COHORT_START on) with lo <= date <= hi: the PRIMARY_WINDOW frame of its cached day, raw print vs the cents print,
    tallied on each side of PRICE_SPLIT. A day with no cached minute (or no regular minute) → `no_cache`. RAISES
    si_track.ReadFault on a ledger read fault."""
    load = load or cache_load_1m
    side = {"n": 0, "moved": 0, "collapsed_or_edge": 0, "none": 0}
    out = {"under": dict(side), "ge": dict(side), "no_cache": 0, "move_pct": ROUND_MOVE_PCT,
           "price_split": PRICE_SPLIT, "window": PRIMARY_WINDOW, "rows": 0}
    for r in cohort_rows(st):
        iso, sym = r.get("date"), r.get("symbol")
        d = _d(iso)
        if d is None or not isinstance(sym, str) or not sym:
            continue
        if (lo and d.isoformat() < str(lo)) or (hi and d.isoformat() > str(hi)):
            continue
        out["rows"] += 1
        try:
            raw = load(sym, d)
        except Exception as exc:                                # noqa: BLE001
            log.warning("si poc: cached day %s %s failed: %s", sym, d, type(exc).__name__)
            raw = None
        frame = windows_of(raw, d)[PRIMARY_WINDOW] if raw is not None and len(raw) else None
        close = _last_close(frame)
        if close is None:
            out["no_cache"] += 1
            continue
        t = out["ge" if close >= PRICE_SPLIT else "under"]
        t["n"] += 1
        row = rounding_row(frame, close)
        if row["none"]:
            t["none"] += 1
            continue
        t["moved"] += 1 if row["moved"] else 0
        t["collapsed_or_edge"] += 1 if row["collapsed_or_edge"] else 0
    return out


__all__ = ["STATE_FMT", "STATS_ID", "CARDS_ID", "VERSION", "HORIZON", "WINDOWS", "PRIMARY_WINDOW", "PRICE_UNIT",
           "PX_DP", "PRICE_SPLIT", "SHUFFLE_SHIFT", "CARD_DAYS", "ROUND_MOVE_PCT", "COHORT_START", "FACT_STATES",
           "FACT_KEYS", "NIGHT_KEYS", "in_cohort", "cohort_dates", "cohort_rows", "profile_of", "raw_profile", "windows_of", "path_of", "tracked", "ledger_traded",
           "split_flags", "day_fact", "read_facts", "fact_days", "stale_days", "fill_night", "write_cards",
           "write_stats", "record_night", "cache_load_1m", "rounding_row", "rounding_check"]
