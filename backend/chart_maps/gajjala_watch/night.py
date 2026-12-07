"""🌙 Gajjala's Watch — the overnight strip (spec overnight_fix rev 2 §3.3 / §4.2, WP be-watch-night, 2026-12-06).

Ajay 2026-12-06, verbatim: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
too for us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".

DISPLAY ONLY. The overnight bars live in their OWN collection (`COLL_NIGHT`), are read by their OWN child (`--pass`,
spawned single-flight by the board's GET while the overnight session is open and the board is out of its window), and
meet the board only inside the served JSON (`apply`, called once by `payload._build`). The stored tile docs, the minute
loop, the session clock and every rule module are not touched and never import this module: these bars ring no alert,
seat nothing, and feed no rule, trigger, stop or entry mark.

The read (`read_one`) — every exit is a status, none raises [C2, C3]:
  1. no tile doc of the base session / no 1-minute bar → `no_anchor` (no fetch); 2. past the pass budget → `over_budget`
  (no fetch); 3. ONE Massive range call from the tile's last 1-minute bar's START to the session close
  (`daytrading.data._fetch_massive_minute`, epoch-ms, `adjusted=true` — never `load_intraday`, never the day cache);
  None with the provider failure flag → `failed`; None without it = zero rows; 4. night rows FIRST (START inside
  [opens_at, closes_at) and tagged "closed" by `_classify_session`), settled one-minute bars (`closed_only`);
  5. the scale word (`same` / `differs` / `unchecked`, exact at 4 decimals — HIS CALL #14); 6. no night rows →
  `no_prints` whatever the scale; rows + unchecked → `scale_unchecked`; + differs → `scale_mismatch`; + same → `ok`;
  7. `last` for every status with rows, `frames` for `ok` only; 8. `tried_at` every attempt, `at` = the last GOOD read;
  a failed / over-budget attempt over a doc of the same trade date `$set`s only {tried_at, status}.

Serve time (`apply`): switch off → {}; the board in its window (20:00–20:05 on a trade evening) → {} [C6]; the overnight
session closed → {"night_opens_sec": n} [C1]; open → chips + merged frame blocks on the served rows, then the board block
and the ⓘ line. The served tile session is the row's `from_session` or the board's session (the same doc `payload.row`
read — no second tile read). UNMEASURED.
"""
from __future__ import annotations

import argparse
import importlib
import json
import logging
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import constants as GC
from overnight import session as OS

from . import colls as CO
from . import constants as C

log = logging.getLogger("chart_maps.gajjala_watch.night")
ET = ZoneInfo("America/New_York")

# ── constants (MINE — the VP / PBL pattern; constants.py / colls.py key sets are pinned) ─────────────────────────────
NIGHT_ON = True                                   # kill switch: False → the payload is byte-identical to today
COLL_NIGHT = "gajjala_watch_night"
STATE_ID = "_state"
NIGHT_FLAG = "night"                              # a bar's `s` and the axis shade `kind`
NIGHT_REFRESH_SEC = GC.GG1M_CADENCE_SEC           # the board's normal cadence
NIGHT_REUSE_SLACK_SEC = C.RUNCHART_MEMO_SLACK_SEC
NIGHT_BUDGET_SEC = GC.GG1M_MINUTE_BUDGET_SEC
ARGV_PASS = (sys.executable, "-m", "chart_maps.gajjala_watch.night", "--pass")
PROC_NAME = "gajjala-watch-night"
STATUSES = ("ok", "no_prints", "scale_mismatch", "scale_unchecked", "no_anchor", "failed", "over_budget")
SCALES = ("same", "differs", "unchecked")         # the doc's `scale` word — decides the 🔀 chip [C2]
GOOD = STATUSES[:4]                               # the provider answered → `at` moves [C3]
BAD = STATUSES[5:]                                # failed / over_budget → only {tried_at, status} over a same-date doc
ROW_KEY = BOARD_KEY = "night"
INFO_KEY = "night_text"
OPENS_KEY = "night_opens_sec"                     # [C1]
ROW_STATES = ("ok", "scale", "stale")
BOARD_STATES = ("ok", "reading", "stale")
BUILD_MODULE = "chart_maps.gajjala_watch.build"   # the ONE axis engine — imported lazily

# ── words (exact; every number a {} field) ────────────────────────────────────────────────────────────────────────
NIGHT_CHIP_TEXT = "🌙 {px} {pct}"
NIGHT_CHIP_SCALE_TEXT = "🌙 {px} 🔀"
NIGHT_TITLE_TEXT = ("Overnight session {fr}–{to} ET (trade date {td}): last {px} at {at} ET, {pct} vs the last bar on "
                    "this chart ({base_t} ET, {base}) · high {hi} · low {lo} · {vol} shares overnight. Display only — "
                    "rings nothing, seats nothing.")
NIGHT_SCALE_TITLE_TEXT = ("Overnight session {fr}–{to} ET: last {px} at {at} ET. 🔀 The price scale changed since "
                          "{session} (a split or an adjustment): overnight bars are not drawn on this chart and no % is "
                          "shown.")
NIGHT_UNCHECKED_TITLE_TEXT = ("Overnight session {fr}–{to} ET: last {px} at {at} ET. 🔀 The price scale could not be "
                              "checked against this chart: overnight bars are not drawn and no % is shown.")
NIGHT_STALE_TAIL = " Last read {at} ET — the read is behind."
BOARD_OK_TEXT = "🌙 overnight · bars to {bar} ET"
BOARD_TITLE_TEXT = "{k} of {n} names traded overnight · read {at} ET"
BOARD_READING_TEXT = "🌙 reading the overnight session…"
BOARD_STALE_TEXT = "🌙 overnight · last read {at} ET"
BOARD_NO_READ_TEXT = "🌙 overnight · no read yet"
BOARD_NO_READ_TITLE = "The overnight read has not answered yet. Bars show when it does."
RULES_TEXT = ("🌙 Overnight: {fr}–{to} ET one-minute Massive bars, drawn in the tinted band right of the last session, "
              "stamped at the bar's END time. Read about every {sec} seconds while this board is open. A bar shows once "
              "it has closed on the frame you are viewing; the 🌙 chip is the last closed one-minute bar. The % is "
              "against the last bar on the chart. Display only — these drawn bars ring no alert, seat nothing, and feed "
              "no rule, trigger, stop or entry mark. They leave the chart at {to} when the new session starts. "
              "UNMEASURED.")


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def on() -> bool:
    return bool(NIGHT_ON) and CO.enabled()


def _et(now=None) -> datetime:
    return OS.et_now(now)


def _utc(now) -> datetime:
    return _et(now).astimezone(timezone.utc)


def _to_et(v) -> Optional[datetime]:
    """A stored stamp (datetime — naive = UTC, the Mongo read-back — or an ISO string) in ET; else None."""
    try:
        if isinstance(v, str) and v:
            v = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if isinstance(v, datetime):
            return (v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v).astimezone(ET)
    except Exception:                                          # noqa: BLE001
        return None
    return None


def _hhmm(v) -> Optional[str]:
    """"HH:MM" of a stored stamp or of a bar stamp ("YYYY-MM-DD HH:MM", ET); None when unreadable."""
    if isinstance(v, str) and len(v) >= 16 and v[10] == " ":
        return v[11:16]
    et = _to_et(v)
    return et.strftime("%H:%M") if et is not None else None


def _clock(t) -> str:
    """"HH:MM" of a datetime or a wall time (the session constants)."""
    return t.strftime("%H:%M") if hasattr(t, "strftime") else str(t)


def _num(x) -> Optional[float]:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


def _pos(x) -> Optional[float]:
    v = _num(x)
    return v if v is not None and v > 0 else None


def _px(x) -> str:
    """The tab's ONE broker-grid price formatter (lazy: tab imports the world)."""
    from chart_maps.gajjala import tab as _tab
    return _tab._px(x)


def _pct(p: float) -> str:
    return f"{p:+.1f}%"


def _bar_end(stamp) -> Optional[datetime]:
    """A served bar stamp ("YYYY-MM-DD HH:MM", ET, the bar's END — support._intraday_stamp) → aware ET; else None."""
    if not isinstance(stamp, str) or len(stamp) < 16:
        return None
    try:
        return datetime.strptime(stamp[:16], "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    except ValueError:
        return None


def _ms(t: datetime) -> int:
    return int(round(t.timestamp() * 1000))


def _night_minutes() -> int:
    """Wall-clock minutes of one overnight session, from the ONE clock's constants (20:00 → 04:00 = 480)."""
    o, c = OS.SESSION_OPEN_ET, OS.SESSION_CLOSE_ET
    return (24 * 60 - (o.hour * 60 + o.minute)) + (c.hour * 60 + c.minute)


def _axis_rule() -> str:
    return dict(C.FRAMES)[C.AXIS_FRAME]


def _rule_min(rule: str) -> int:
    import pandas as pd
    return max(1, int(pd.Timedelta(rule).total_seconds() // 60))


# ── the window ────────────────────────────────────────────────────────────────────────────────────────────────────
def window(now) -> Optional[dict]:
    """`overnight.session.session_for(now)` while the session is open → {trade_date, base_date, opens_at, closes_at};
    closed → None."""
    s = OS.session_for(_et(now))
    if not s.get("open"):
        return None
    return {k: s[k] for k in ("trade_date", "base_date", "opens_at", "closes_at")}


def opens_sec(now) -> Optional[int]:
    """[C1] The overnight session closed → seconds to its next open, rounded UP and never below 1 (a re-GET armed on it
    can never land before the open); open → None."""
    t = _et(now)
    s = OS.session_for(t)
    if s.get("open"):
        return None
    return max(1, int(math.ceil((s["next_open"] - t).total_seconds())))


def coll(db=None):
    """The `COLL_NIGHT` handle (the colls.runtrack_coll pattern), or None when there is no database / on a fault."""
    try:
        d = db if db is not None else CO._db()
        if d is None:
            return None
        return d[COLL_NIGHT]
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch night: collection unavailable: %s", type(exc).__name__)
        return None


# ── the read ──────────────────────────────────────────────────────────────────────────────────────────────────────
def anchor(tile_doc) -> Optional[dict]:
    """The tile's last 1-minute bar → {t, c, start}: `t` its stored END stamp, `c` its close, `start` = END − one
    minute (aware ET). None without a readable positive bar."""
    try:
        bars = tile_doc["frames"][C.AXIS_FRAME]["bars"]
        last = bars[-1]
        end = _bar_end(last.get("t"))
        c = _pos(last.get("c"))
        if end is None or c is None:
            return None
        return {"t": last["t"], "c": round(c, 4), "start": end - timedelta(minutes=_rule_min(_axis_rule()))}
    except Exception:                                          # noqa: BLE001
        return None


def fetch(sym: str, anc: dict, win: dict, *, fetch_fn=None, cb=None):
    """ONE Massive minute call: the tile's last 1-minute bar's START → the session close, epoch-ms, the Massive
    spelling. Never `load_intraday`, never the day cache."""
    from daytrading import data as DT
    from sepa.symbols import for_massive
    fn = fetch_fn if fetch_fn is not None else DT._fetch_massive_minute
    return fn(for_massive(sym), _ms(anc["start"]), _ms(win["closes_at"]), cb)


def _naive_utc(t: datetime):
    import pandas as pd
    return pd.Timestamp(t).tz_convert("UTC").tz_localize(None)


def _night_rows(df, win: dict):
    """The fetched rows whose START is inside [opens_at, closes_at) AND whose session is "closed" (data.py)."""
    from daytrading import data as DT
    if df is None or len(df) == 0:
        return df
    o, c = _naive_utc(win["opens_at"]), _naive_utc(win["closes_at"])
    out = df[(df.index >= o) & (df.index < c)]
    sess = (out["session"] if "session" in out.columns
            else [DT._classify_session(ts) for ts in out.index])
    keep = [s == "closed" for s in sess]
    return out[keep]


def frames_of(night_df, now) -> dict:
    """{tf: [bars]} for every C.FRAMES tf — resampled by its rule (right-labelled), settled (`closed_only`), served by
    `support._frame_bars`, every bar `s = NIGHT_FLAG`."""
    from chart_maps.gajjala.bars import closed_only
    from chart_maps.support import _frame_bars
    from supply_demand.timeframes import resample_ohlcv
    out: dict = {}
    for tf, rule in C.FRAMES:
        bars: list = []
        if night_df is not None and len(night_df):
            res = resample_ohlcv(night_df, rule)
            closed = closed_only(res, now) if res is not None else None
            if closed is not None and len(closed):
                bars = _frame_bars(closed)
        for b in bars:
            b["s"] = NIGHT_FLAG
        out[tf] = bars
    return out


def _scale(df, anc: dict) -> str:
    """same / differs / unchecked — the first FETCHED row against the stored anchor (same minute, exact at 4 dp)."""
    if df is None or len(df) == 0:
        return SCALES[2]
    if df.index[0] != _naive_utc(anc["start"]):
        return SCALES[2]
    try:
        c = round(float(df["close"].iloc[0]), 4)
    except Exception:                                          # noqa: BLE001
        return SCALES[2]
    return SCALES[0] if c == anc["c"] else SCALES[1]


def _last(m1: list) -> Optional[dict]:
    if not m1:
        return None
    return {"t": m1[-1]["t"], "price": float(m1[-1]["c"]), "high": max(float(b["h"]) for b in m1),
            "low": min(float(b["l"]) for b in m1), "volume": float(sum(float(b.get("v") or 0.0) for b in m1)),
            "n_bars": len(m1)}


def _doc(sym, win, now, status, *, anc=None, scale=None, frames=None, last=None) -> dict:
    t = _utc(now)
    return {"_id": sym, "symbol": sym, "trade_date": win["trade_date"].isoformat(),
            "session": win["base_date"].isoformat(), "at": t if status in GOOD else None, "tried_at": t,
            "status": status, "scale": scale, "anchor": ({"t": anc["t"], "c": anc["c"]} if anc else None),
            "frames": frames or {}, "last": last}


def read_one(sym, tile_doc, win, now, *, fetch_fn=None, cb=None, deadline=None) -> dict:
    """One night doc — every exit a status, never raises (see the module docstring)."""
    import pandas as pd
    from daytrading import data as DT
    now = _et(now)
    base = win["base_date"].isoformat()
    anc = anchor(tile_doc) if isinstance(tile_doc, dict) and tile_doc.get("session") == base else None
    if anc is None:
        return _doc(sym, win, now, "no_anchor")
    if deadline is not None and time.monotonic() > deadline:
        return _doc(sym, win, now, "over_budget", anc=anc)
    try:
        DT.clear_fetch_failed()
        raw = fetch(sym, anc, win, fetch_fn=fetch_fn, cb=cb)
        if raw is None and DT.last_fetch_failed():
            return _doc(sym, win, now, "failed", anc=anc)
        if raw is None:
            raw = pd.DataFrame(columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex([]))
        raw = raw.sort_index()
        scale = _scale(raw, anc)
        fr = frames_of(_night_rows(raw, win), now)
        m1 = fr.get(C.AXIS_FRAME) or []
    except Exception as exc:                                   # noqa: BLE001
        log.warning("gajjala_watch night: %s read failed: %s", sym, type(exc).__name__)
        return _doc(sym, win, now, "failed", anc=anc)
    if not m1:
        return _doc(sym, win, now, "no_prints", anc=anc, scale=scale)
    status = {SCALES[0]: "ok", SCALES[1]: "scale_mismatch"}.get(scale, "scale_unchecked")
    return _doc(sym, win, now, status, anc=anc, scale=scale, frames=(fr if status == "ok" else {}), last=_last(m1))


# ── the child's body ──────────────────────────────────────────────────────────────────────────────────────────────
def read(db, names, win) -> dict:
    """{SYM: night doc} of this trade date only (ONE find)."""
    c = coll(db)
    if c is None or not names:
        return {}
    td = win["trade_date"].isoformat()
    return {d.get("_id"): d for d in c.find({"_id": {"$in": list(names)}, "trade_date": td}) if isinstance(d, dict)}


def _tile_docs(db, symbols, base: str) -> list:
    cs = CO.colls(db)
    if cs is None:
        return []
    proj = {"session": 1, f"frames.{C.AXIS_FRAME}.bars": 1}
    q = {"_id": {"$in": [CO.house(s) for s in symbols]}} if symbols is not None else {"session": base}
    return [d for d in cs["tiles"].find(q, proj) if isinstance(d, dict) and isinstance(d.get("_id"), str)]


def _write(c, d: dict, prev: Optional[dict]) -> None:
    if d["status"] in BAD and isinstance(prev, dict) and prev.get("trade_date") == d["trade_date"]:
        c.update_one({"_id": d["_id"]}, {"$set": {"tried_at": d["tried_at"], "status": d["status"]}})
    else:
        c.replace_one({"_id": d["_id"]}, d, upsert=True)


def run_pass(now=None, *, db=None, symbols=None, dry=False, fetch_fn=None) -> dict:
    """The child: refuses (zero fetches, zero writes) when off or outside the overnight session. `_state` first
    (`started_at` + `trade_date`; a new trade date resets `at` / `ok_at`), then the docs, then {at, n, n_traded,
    n_failed} + `ok_at` ONLY when at least one name was read [C3]. `dry` → writes nothing, returns what it would store."""
    now = _et(now)
    out: dict = {"state": "refused", "reason": None, "trade_date": None, "n": 0, "n_traded": 0, "n_failed": 0,
                 "statuses": {}}
    if not on():
        out["reason"] = "off"
        return out
    win = window(now)
    if win is None:
        out["reason"] = "window closed"
        return out
    td, base = win["trade_date"].isoformat(), win["base_date"].isoformat()
    out["trade_date"] = td
    c = coll(db)
    if c is None:
        out.update(state="error", reason="no database")
        return out
    tiles = {d["_id"]: d for d in _tile_docs(db, symbols, base)}
    names = list(tiles)
    t = _utc(now)
    if not dry:
        st = c.find_one({"_id": STATE_ID}) or {}
        first = {"started_at": t, "trade_date": td}
        if st.get("trade_date") != td:
            first.update(at=None, ok_at=None)
        c.update_one({"_id": STATE_ID}, {"$set": first}, upsert=True)
    prev = read(db, names, win) if names else {}
    from chart_maps import board
    from daytrading import data as DT
    cb = DT.new_breaker()
    deadline = time.monotonic() + float(NIGHT_BUDGET_SEC)

    def one(sym):
        return read_one(sym, tiles[sym], win, now, fetch_fn=fetch_fn, cb=cb, deadline=deadline)

    docs: list = []
    if names:
        with ThreadPoolExecutor(max_workers=max(1, min(int(board.BAR_WORKERS), len(names)))) as ex:
            docs = list(ex.map(one, names))
    n_failed = sum(1 for d in docs if d["status"] in BAD)
    n_traded = sum(1 for d in docs if d.get("last") is not None)
    fin = {"at": t, "n": len(docs), "n_traded": n_traded, "n_failed": n_failed}
    if len(docs) - n_failed > 0:
        fin["ok_at"] = t
    out.update(state="done", n=len(docs), n_traded=n_traded, n_failed=n_failed,
               statuses={d["_id"]: d["status"] for d in docs})
    if dry:
        out["docs"] = docs
        out["state_doc"] = fin
        return out
    for d in docs:
        try:
            _write(c, d, prev.get(d["_id"]))
        except Exception as exc:                               # noqa: BLE001
            log.warning("gajjala_watch night: %s not written: %s", d["_id"], type(exc).__name__)
    c.update_one({"_id": STATE_ID}, {"$set": fin}, upsert=True)
    return out


def due(now, db=None) -> bool:
    """The window is open AND (no pass of this trade date started, or the last start is at least NIGHT_REFRESH_SEC −
    NIGHT_REUSE_SLACK_SEC old). No database → False (nothing to write into)."""
    win = window(now)
    if win is None:
        return False
    c = coll(db)
    if c is None:
        return False
    st = c.find_one({"_id": STATE_ID}) or {}
    started = _to_et(st.get("started_at"))
    if st.get("trade_date") != win["trade_date"].isoformat() or started is None:
        return True
    return (_et(now) - started).total_seconds() >= NIGHT_REFRESH_SEC - NIGHT_REUSE_SLACK_SEC


# ── serve time ────────────────────────────────────────────────────────────────────────────────────────────────────
def _same_session(doc, tile_doc, win) -> bool:
    base = win["base_date"].isoformat()
    return (isinstance(doc, dict) and doc.get("trade_date") == win["trade_date"].isoformat()
            and doc.get("session") == base and isinstance(tile_doc, dict) and tile_doc.get("session") == base)


def row_block(doc, tile_doc, win, now) -> Optional[dict]:
    """The row's 🌙 chip — None (key ABSENT) unless the doc is of this trade date + session AND carries `last` [C2]."""
    if win is None or not _same_session(doc, tile_doc, win):
        return None
    last = doc.get("last")
    price = _pos(last.get("price")) if isinstance(last, dict) else None
    if price is None:
        return None
    now = _et(now)
    anc = doc.get("anchor") if isinstance(doc.get("anchor"), dict) else {}
    c = _pos(anc.get("c"))
    scale = doc.get("scale")
    fr, to = _clock(OS.SESSION_OPEN_ET), _clock(OS.SESSION_CLOSE_ET)
    px, at = _px(price), _hhmm(last.get("t")) or "—"
    hi, lo, vol = _pos(last.get("high")), _pos(last.get("low")), _num(last.get("volume"))
    pct = round((price - c) / c * 100.0, 1) if (scale == SCALES[0] and c is not None) else None
    if pct is not None:
        text = NIGHT_CHIP_TEXT.format(px=px, pct=_pct(pct))
        title = NIGHT_TITLE_TEXT.format(fr=fr, to=to, td=win["trade_date"].isoformat(), px=px, at=at, pct=_pct(pct),
                                        base_t=_hhmm(anc.get("t")) or "—", base=doc["session"],
                                        hi=_px(hi if hi is not None else price), lo=_px(lo if lo is not None else price),
                                        vol=f"{int(round(vol or 0.0)):,}")
        state = ROW_STATES[0]
    else:
        text = NIGHT_CHIP_SCALE_TEXT.format(px=px)
        words = NIGHT_SCALE_TITLE_TEXT if scale == SCALES[1] else NIGHT_UNCHECKED_TITLE_TEXT
        title = words.format(fr=fr, to=to, px=px, at=at, session=doc["session"])
        state = ROW_STATES[1]
    good = _to_et(doc.get("at"))
    if good is None or (now - good).total_seconds() > GC.GG1M_STALE_AFTER_SEC:          # [C3] on `at`, never tried_at
        state = ROW_STATES[2]
        title += NIGHT_STALE_TAIL.format(at=_clock(good) if good is not None else "—")
    return {"state": state, "text": text, "title": title, "price": price, "pct": pct, "high": hi, "low": lo,
            "volume": vol, "as_of_et": _hhmm(last.get("t")), "base": doc["session"], "base_t": _hhmm(anc.get("t"))}


def _merge_frame(f, night, base: str, win: dict, BLD) -> Optional[dict]:
    """A NEW frame block with the night bars appended right of the day axis, or None (leave the frame as served)."""
    if not isinstance(f, dict) or not isinstance(night, list):
        return None
    tile = f.get("tile")
    bars = tile.get("bars") if isinstance(tile, dict) else None
    if not isinstance(bars, list) or not bars:
        return None
    try:
        fm = BLD._frame_min(f.get("tf"))
    except Exception:                                          # noqa: BLE001
        return None
    ax = BLD.axis(base, fm, bars, OS.SESSION_OPEN_ET)          # the day part always to the night open (20:00)
    S, xs = ax["slots"], ax["x"]
    if len(xs) != len(bars) or any(x is None for x in xs):
        return None
    mins = _night_minutes()
    n_slots = mins // fm
    opens = win["opens_at"]
    night_x = []
    for b in night:
        close = _bar_end(b.get("t") if isinstance(b, dict) else None)
        if close is None:
            return None
        slot = S + int(((close - timedelta(minutes=fm)) - opens).total_seconds() // 60) // fm
        if not S <= slot < S + n_slots:
            return None
        night_x.append(slot)
    k = len(night)
    curves = []
    for cv in tile.get("curves") or []:
        vals = cv.get("values") if isinstance(cv, dict) else None
        if not isinstance(vals, list) or len(vals) != len(bars):
            return None
        curves.append(dict(cv, values=list(vals) + [None] * k))
    va = tile.get("vol_avg")
    if isinstance(va, dict):
        vals = va.get("values")
        if not isinstance(vals, list) or len(vals) != len(bars):
            return None
        va = dict(va, values=list(vals) + [None] * k)
    elif va is not None:
        return None
    ticks = list(ax["ticks"]) + [{"slot": S + (h * 60) // fm, "label": (opens + timedelta(hours=h)).strftime("%H:%M")}
                                 for h in range(1, mins // 60 + 1)]
    axis = dict(ax, slots=S + n_slots, x=list(xs) + night_x, to_et=_clock(OS.SESSION_CLOSE_ET),
                shade=list(ax["shade"]) + [{"from_slot": S, "to_slot": S + n_slots, "kind": NIGHT_FLAG}], ticks=ticks)
    new_tile = dict(tile, bars=list(bars) + [dict(b) for b in night], curves=curves, vol_avg=va)
    return dict(f, axis=axis, tile=new_tile)


def _merged(row, doc, tile_doc, win, *, in_window: bool = False) -> Optional[list]:
    """The row's NEW frame list, or None (nothing merged). Every refusal of §3.3 leaves the row as served."""
    if not on() or win is None or in_window:
        return None
    if not isinstance(row, dict) or row.get("state") != "ok" or not _same_session(doc, tile_doc, win):
        return None
    if doc.get("scale") != SCALES[0]:
        return None
    nf = doc.get("frames")
    if not isinstance(nf, dict) or not any(isinstance(v, list) and v for v in nf.values()):
        return None
    BLD = importlib.import_module(BUILD_MODULE)
    base = win["base_date"].isoformat()
    new, hit = [], False
    for f in row.get("frames") or []:
        nb = _merge_frame(f, nf.get(f.get("tf")) if isinstance(f, dict) else None, base, win, BLD)
        new.append(f if nb is None else nb)
        hit = hit or nb is not None
    return new if hit else None


def merge_row(row, doc, tile_doc, win, *, in_window: bool = False) -> bool:
    """Mutates ONE served row's frame list (built first, assigned last); False = nothing merged."""
    new = _merged(row, doc, tile_doc, win, in_window=in_window)
    if new is None:
        return False
    row["frames"] = new
    return True


def board_block(state_doc, win, now, n, n_traded, *, bar_t=None) -> dict:
    """The board's 🌙 stamp [C3]: `reading` while no pass of this trade date has finished; `stale` when one finished
    and no name was read inside GC.GG1M_STALE_AFTER_SEC; else `ok`."""
    now = _et(now)
    st = state_doc if isinstance(state_doc, dict) else {}
    td = win["trade_date"].isoformat()
    ok_at = _to_et(st.get("ok_at"))
    out = {"state": BOARD_STATES[1], "trade_date": td, "from_et": _clock(OS.SESSION_OPEN_ET),
           "to_et": _clock(OS.SESSION_CLOSE_ET), "refresh_sec": NIGHT_REFRESH_SEC,
           "as_of_et": _clock(ok_at) if ok_at is not None else None, "text": BOARD_READING_TEXT, "title": None,
           "n": int(n), "n_traded": int(n_traded)}
    if st.get("trade_date") != td or st.get("at") is None:
        return out
    if ok_at is None:
        out.update(state=BOARD_STATES[2], text=BOARD_NO_READ_TEXT, title=BOARD_NO_READ_TITLE)
        return out
    at = _clock(ok_at)
    title = BOARD_TITLE_TEXT.format(k=int(n_traded), n=int(n), at=at)
    if (now - ok_at).total_seconds() > GC.GG1M_STALE_AFTER_SEC:
        out.update(state=BOARD_STATES[2], text=BOARD_STALE_TEXT.format(at=at), title=title)
        return out
    out.update(state=BOARD_STATES[0], text=BOARD_OK_TEXT.format(bar=_hhmm(bar_t) or at), title=title)
    return out


def rules_line() -> str:
    """The ⓘ line — built from the constants at CALL time [C4]; speaks only for the bars this build draws [C5]."""
    to = _clock(OS.SESSION_CLOSE_ET)
    return RULES_TEXT.format(fr=_clock(OS.SESSION_OPEN_ET), to=to, sec=NIGHT_REFRESH_SEC)


def apply(rows, db, now, session_iso, in_window) -> dict:
    """The ONE payload hook [C1, C6] → {} | {"night": block, "night_text": line} | {"night_opens_sec": n}. Everything is
    computed first and assigned last, so a raise leaves every row as served."""
    if not on() or in_window:
        return {}
    now = _et(now)
    win = window(now)
    if win is None:
        return {OPENS_KEY: opens_sec(now)}
    ok_rows = [r for r in rows or [] if isinstance(r, dict) and r.get("state") == "ok"
               and isinstance(r.get("symbol"), str)]
    if not ok_rows:
        return {}
    c = coll(db)
    if c is None:
        return {}
    docs = read(db, [r["symbol"] for r in ok_rows], win)
    state_doc = c.find_one({"_id": STATE_ID})
    plan, n_traded, bar_t = [], 0, None
    for r in ok_rows:
        d = docs.get(r["symbol"])
        tview = {"session": r.get("from_session") or session_iso}       # the tile doc's session, as payload.row read it
        blk = row_block(d, tview, win, now)
        if blk is not None:
            n_traded += 1
            t = d["last"].get("t")
            if isinstance(t, str) and (bar_t is None or t > bar_t):
                bar_t = t
        plan.append((r, blk, _merged(r, d, tview, win)))
    board = board_block(state_doc, win, now, len(ok_rows), n_traded, bar_t=bar_t)
    line = rules_line()
    for r, blk, frames in plan:
        if blk is not None:
            r[ROW_KEY] = blk
        if frames is not None:
            r["frames"] = frames
    return {BOARD_KEY: board, INFO_KEY: line}


# ── the CLI ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _parse_now(s: str) -> datetime:
    t = datetime.fromisoformat(s)
    return t.replace(tzinfo=ET) if t.tzinfo is None else t.astimezone(ET)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chart_maps.gajjala_watch.night", description="🌙 the Watch's overnight read")
    ap.add_argument("--pass", dest="run", action="store_true", help="read the served names' overnight bars once")
    ap.add_argument("--symbols", default=None, help="A,B — only these names (∩ the stored tile docs)")
    ap.add_argument("--dry-run", action="store_true", help="read only; write NOTHING; print what would be stored")
    ap.add_argument("--json", action="store_true", help="print the answer as JSON")
    ap.add_argument("--now", default=None, help="ISO instant (ET when naive) — --dry-run only")
    args = ap.parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if args.now and not args.dry_run:
        print("--now is honoured only with --dry-run", file=sys.stderr)
        return 2
    if not args.run:
        ap.print_help()
        return 2
    syms = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    now = _parse_now(args.now) if args.now else None
    res = run_pass(now, symbols=syms, dry=bool(args.dry_run))
    if args.json or args.dry_run:
        print(json.dumps(res, default=str, ensure_ascii=False))
    else:
        log.info("gajjala_watch night: %s %s n=%s traded=%s failed=%s", res.get("state"), res.get("reason") or "",
                 res.get("n"), res.get("n_traded"), res.get("n_failed"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
