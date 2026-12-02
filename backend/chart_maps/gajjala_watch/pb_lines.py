"""📍 Pullback lines under "now" on 👀 Watch, ⤢ and 🚩 cards (2026-12-02, spec pblines rev 5 §3.1).

Ajay 2026-12-02 ~11:35 ET, verbatim: "Can you add a new logic to add good potential entry lines on these watch lists..
Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"

His picks, 2026-12-02 ~12:25 ET, verbatim: "FVG + AMD" lines, max 2 per card · AMD = "Swept low": the line at the
swept 04:00–08:00 low, the stop at the manipulation low · "On by default" · "Watch, ⤢ and 🚩 cards" · everything
else = "your pick".

🔴 Outside Gajjala's playbook. Display only — no alert, push, sort, gate, lane, ledger or paper trade reads it.
UNMEASURED as resting lines. Not proven better than GG's entry.

A display-only WRAPPER: it holds no ICT or AMD formula. It picks rows and calls the engines — the fair value gaps and
their state from `ict.structure`, the 3-candle swing highs from `ict.structure`, the intraday AMD read from
`daytrading.amd_sessions` (the line = the swept accumulation low, the stop = the manipulation low), the plan and the R
from `chart_maps.gajjala.ledger`, the broker-grid price words from `chart_maps.gajjala.tab._px`. No engine is edited.

Separate from 🎯 gg_entry: its own src, tone and key; never imports it.
Only gajjala_watch/build.py, gajjala_watch/payload.py, gajjala/run.py and gajjala/tab.py import this module.
`WATCH_DRAW_FRAMES` reaches the 👀 Watch only: a 🚩 card carries ONE `lines` list that the frontend copies to every
frame it draws, so the constant cannot filter there.
"""
from __future__ import annotations

import logging
import math
from typing import Optional

import pandas as pd

from chart_maps.gajjala import ledger
from chart_maps.gajjala_watch import constants as C
from daytrading import amd_sessions
from ict import structure

log = logging.getLogger("chart_maps.gajjala_watch.pb_lines")

ON = True                                   # MINE — kill switch (shipped ON) [his pick 2026-12-02]
TILE_KEY = "pb_lines"                       # TRANSPORT — Watch tile-doc key == 🚩 read-doc key == row key == card key
SRC = "pb"                                  # TRANSPORT — every served line's `src` (== FE GGW_PB_SRC; GG's is "gg")
TONE = "alt_entry"                          # TRANSPORT — == FE CmLineTone member + GGW_PB_TONE
BOARD_TEXT_KEY = "pb_text"                  # TRANSPORT — Watch `info` key == 🚩 board key (the ⓘ rule)
BOARD_TOGGLE_KEY = "pb_toggle"              # TRANSPORT — Watch `info` key == 🚩 board key (the ▾ checkbox words)
ENGINE_FRAME = "5m"                         # [his pick 2026-12-02] — must be a tf of C.FRAMES
WATCH_DRAW_FRAMES = ("1m", "5m", "15m")     # [his pick 2026-12-02] — ⊆ tfs of C.FRAMES; 👀 Watch ONLY (🚩 cannot filter by frame) [C10]
KINDS = ("fvg", "amd")                      # TRANSPORT — tie order
KINDS_ON = ("fvg", "amd")                   # [his pick 2026-12-02] "FVG + AMD", no swing-low
MAX_LINES = 2                               # [his pick 2026-12-02] — separate from GG's MAX_PAIRS
PULLBACK_RULES = ("swing_high", "under_ema9", "always")
PULLBACK_RULE = "swing_high"                # [his pick 2026-12-02]
FVG_STATUSES = ("active", "mitigated")      # [his pick 2026-12-02] — structure.fvg_state words
FVG_PICKS = ("nearest", "newest")
FVG_PICK = "nearest"                        # [his pick 2026-12-02]
FVG_SKIP_TIME_HOLES = True                  # [his pick 2026-12-02]
STORED_KEYS = ("frame", "as_of_bar_t", "ref", "ref_t", "ref_frame", "lines")
LINE_KEYS = ("kind", "price", "stop", "stop_kind", "gap_status", "dist_pct", "risk_pct", "now_r")   # gap_status: STORED only [C9]
STOP_KINDS = ("gap_bottom", "manipulation_low")
LINE_OUT_KEYS = ("price", "label", "tone", "text", "src", "kind", "ctx")   # GG's shape minus `setup`; `ctx` always True
SERVED_KEYS = ("lines", "rows", "title", "as_of")

_WARNED: set = set()                        # warn_once's memory: the keys that already logged their WARNING

# ── the words (served; every word about a stock or a price is built here) ─────────────────────────────────────────
WORD = {"fvg": "FVG", "amd": "AMD"}
LABEL_FMT = "{word} {px}"
STOP_WORDS = {"gap_bottom": "gap bottom", "manipulation_low": "manipulation low"}
ROW_FMT = ("{word} {px} · {dist:.1f}% under now ({ref}, {ref_t}) — fills only if price comes down to it · "
           "stop {stop} ({why}) · risk {risk:.1f}% · now is {r:.1f}R past it")
TITLE_FMT = ("📍 Pullback lines · 🔴 outside Gajjala's playbook · display only · UNMEASURED · "
             "not proven better than GG's entry · {frame} chart, {as_of}")
TOGGLE = {"label": "📍 Pullback lines",
          "title": "Dashed FVG / AMD lines under now after a pullback — display only, unmeasured — on by default, remembered in this browser"}
PULLBACK_WORDS = {"swing_high": "now is under the newest 3-candle swing high",
                  "under_ema9": "now is under the {fast} EMA", "always": "any time"}

# The measurements before this build (spec §1.5). `quote` is a byte-exact substring of the source; `path` is relative
# to /Users/ajay/clinet-test/ (or git:<ref>:<path>). `serve` = whether rules_line prints it. The two resting-liquidity
# rows are PROVISIONAL in their own report ("nothing ships from this study") → serve False; flipping one = HIS CALL.
PRIORS = (
    {"key": "fvg_1128", "kind": "fvg",
     "path": "eod-audits/research/2026-11-28_ict_choch_meanrev_runners/out/PLAIN.md",
     "quote": "955 trades on 32 days, 52% stopped, -2.31% a trade after costs; twin gap 0.95 pts [-0.97, 3.06]",
     "lead": "ICT gap re-entry on ≥20% runners, 5-min, RTH + AH entries (11-28):",
     "serve": True},
    {"key": "alt_1124", "kind": "any",
     "path": "eod-audits/research/2026-11-24_alt_entry_search/out/report.md",
     "quote": "None of these entries is proven better than GG's entry.",
     "lead": "Other entries vs GG's (11-24):",
     "serve": True},
    {"key": "raid_0924", "kind": "amd",
     "path": "git:origin/feat/amd-raid-low-study-2026-09-24:docs/supply_demand/amd_raid_low_study_2026_09_24.md",
     "quote": ("lift -0.01pp [-0.06, +0.03] · all raid fills +0.03% · vs RSP +0.10pp [-0.06, +0.26] · "
               "filled 57% vs 60% · stopped 95%"),
     "lead": "Daily-bar AMD raid-low limit, not this intraday read (09-24):",
     "serve": True},
    {"key": "reclaim_1124", "kind": "amd",
     "path": "eod-audits/research/2026-11-24_resting_liquidity/report.md",
     "quote": "-0.83 % vs -0.7 % net a trade, Δ -0.13 [-0.88, 0.61]",
     "lead": ("Provisional, one window — buying the first reclaim of a swept level, any level type, against a "
              "made-up level (11-24):"),
     "serve": False},
    {"key": "pm_low_1124", "kind": "amd",
     "path": "eod-audits/research/2026-11-24_resting_liquidity/report.md",
     "quote": "premarket lows +7.6 pp [5.57, 9.70]",
     "lead": ("Provisional, a different level and a how-often number, not a return — premarket lows swept and "
              "reclaimed against made-up levels (11-24):"),
     "serve": False},
)


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _px(x) -> str:
    """The tab's ONE broker-grid price formatter (lazy: tab imports the world)."""
    from chart_maps.gajjala import tab as _tab
    return _tab._px(x)


def _num(x) -> Optional[float]:
    """A finite float, never a bool; else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    v = float(x)
    return v if math.isfinite(v) else None


def _pos(x) -> Optional[float]:
    v = _num(x)
    return v if v is not None and v > 0 else None


def _step(tf: str) -> pd.Timedelta:
    return pd.Timedelta(dict(C.FRAMES)[tf])


def _clock(t) -> str:
    return t.strftime("%H:%M")


def warn_once(key: str, exc) -> None:
    """The FIRST fault per `key` per process → one WARNING; every later one → debug. Never raises."""
    try:
        name = type(exc).__name__
        if key in _WARNED:
            log.debug("gajjala_watch: pullback lines %s failed: %s", key, name)
            return
        _WARNED.add(key)
        log.warning("gajjala_watch: pullback lines %s failed: %s", key, name)
    except Exception:                                          # noqa: BLE001
        pass


# ── 1–8: the read over the engines ────────────────────────────────────────────────────────────────────────────────
def engine_df(F) -> Optional[pd.DataFrame]:
    """Today's OHLC of the engine frame as float; None when empty or any value is non-finite or ≤ 0. Never drops a
    row (the resampler already dropped empty buckets)."""
    df = F.df.iloc[F.today.start:F.today.stop][["open", "high", "low", "close"]].astype(float)
    if df.empty:
        return None
    vals = df.to_numpy().ravel()
    if not all(math.isfinite(x) and x > 0 for x in vals):
        return None
    return df


def start_indexed(df, tf) -> pd.DataFrame:
    """A copy keyed by each bar's START (the bars carry their CLOSE stamp): the 07:55–08:00 bar lands before 08:00."""
    out = df.copy()
    out.index = out.index - _step(tf)
    return out


def ref_of(fr) -> Optional[tuple]:
    """(now, its HH:MM, its frame): the last closed 1-min close on the 👀 Watch; the 5-min close on 🚩 GG5 (no 1-min
    frame) — never the 15-min. None on no today bar, or a non-finite or ≤ 0 value."""
    by = getattr(fr, "by", None)
    F = by[C.AXIS_FRAME] if isinstance(by, dict) and C.AXIS_FRAME in by else fr.frame(ENGINE_FRAME)
    if not len(F.today):
        return None
    i = F.today.stop - 1
    v = _pos(F.c[i])
    t = F.t[i]
    if v is None or not isinstance(t, str) or len(t) < 16:
        return None
    return v, t[11:16], F.frame


def floor_since(fr, F) -> Optional[float]:
    """[C2] The lowest today low on the 1-min frame AFTER the engine frame's last closed bar. None when there is no
    1-min frame (🚩 GG5) or no later bar; 0.0 when a low cannot be read (every stop then counts as traded)."""
    by = getattr(fr, "by", None)
    F1 = by.get(C.AXIS_FRAME) if isinstance(by, dict) else None
    if F1 is None or F1 is F or not len(F.today):
        return None
    last = F.t[F.today.stop - 1]
    lows = [F1.l[j] for j in F1.today if F1.t[j] > last]
    if not lows:
        return None
    if not all(_num(x) is not None for x in lows):
        return 0.0
    return float(min(lows))


def pulled_back(df, F, ref, rule=None) -> Optional[bool]:
    """Is now under the pullback mark of `rule` (default PULLBACK_RULE)? None when it cannot be read."""
    rule = PULLBACK_RULE if rule is None else rule
    if rule == "swing_high":
        highs = structure.swing_points_fractal(df)[1]
        if not highs:
            return None
        return bool(ref < highs[-1][1])
    if rule == "under_ema9":
        e = _num(F.ema9[F.today.stop - 1]) if len(F.today) else None
        if e is None:
            return None
        return bool(ref < e)
    if rule == "always":
        return True
    return None


def fvg_candidate(df, tf, ref, floor=None) -> Optional[dict]:
    """The picked bullish gap under now (its top = the line, its bottom = the stop), or None. Every filter runs before
    the pick: status, under now, no time hole, and (on 👀) the bottom not traded on the 1-min bars since — a low AT the
    bottom counts as traded, the engine's own `filled` test."""
    gaps = structure.fvg_state(structure.fair_value_gaps_raw(df), df)
    ok = []
    for g in gaps:
        if g.get("kind") != "bullish" or g.get("status") not in FVG_STATUSES or not g["hi"] < ref:
            continue
        if FVG_SKIP_TIME_HOLES and df.index[g["i"]] - df.index[g["i"] - 2] != 2 * _step(tf):
            continue
        if floor is not None and not floor > g["lo"]:
            continue
        ok.append(g)
    if not ok:
        return None
    if FVG_PICK == "newest":
        g = max(ok, key=lambda x: x["i"])
    else:
        g = max(ok, key=lambda x: (x["hi"], x["i"]))
    return {"kind": "fvg", "price": float(g["hi"]), "stop": float(g["lo"]), "stop_kind": "gap_bottom",
            "gap_status": g["status"]}


def amd_candidate(df, tf, ref, floor=None) -> Optional[dict]:
    """The swept accumulation low (the line) with the manipulation low (the stop), or None. None-guarded in order [C7];
    gone when the stop traded — a touch counts (low <= stop) — on a bar starting at or after the manipulation window's
    end, or (on 👀) on the 1-min bars since the last engine bar [C2]."""
    sdf = start_indexed(df, tf)
    cyc = amd_sessions.session_cycle(sdf, day=None)
    if not isinstance(cyc, dict):
        return None
    man = cyc.get("manipulation")
    acc = cyc.get("accumulation")
    if not (cyc.get("phase") == "distribution" and isinstance(man, dict) and man.get("side") == "low"
            and isinstance(acc, dict)):
        return None
    price, stop = acc.get("lo"), man.get("price")
    if price is None or stop is None:
        return None
    et = amd_sessions._et(sdf)
    if et is None:
        return None
    end = amd_sessions.MANIPULATION_WINDOW[1]
    for t, low in zip(et, sdf["low"].to_numpy()):
        if t.time() >= end and low <= stop:
            return None
    if floor is not None and floor <= stop:
        return None
    return {"kind": "amd", "price": float(price), "stop": float(stop), "stop_kind": "manipulation_low",
            "gap_status": None}


def measure(c, ref) -> Optional[dict]:
    """The candidate + dist_pct / risk_pct / now_r, or None (no ok plan, not under now, same broker print, non-finite)."""
    if not isinstance(c, dict):
        return None
    p, s, r = _pos(c.get("price")), _num(c.get("stop")), _pos(ref)
    if p is None or s is None or r is None:
        return None
    if ledger.plan_of(p, s)[0] != ledger.PLANS[0] or not p < r:
        return None
    if _px(p) == _px(s) or _px(p) == _px(r):
        return None
    out = dict(c, dist_pct=(r - p) / r * 100, risk_pct=(p - s) / p * 100, now_r=ledger.r_past(p, s, r))
    if any(_num(out[k]) is None for k in ("dist_pct", "risk_pct", "now_r")):
        return None
    return out


def _candidate(kind, df, tf, ref, floor) -> Optional[dict]:
    """[C7] One kind inside its own fence: a raise → warn_once(kind) → None for THAT kind only."""
    try:
        fn = {"fvg": fvg_candidate, "amd": amd_candidate}[kind]
        return fn(df, tf, ref, floor)
    except Exception as exc:                                   # noqa: BLE001
        warn_once(kind, exc)
        return None


def compute(fr) -> Optional[dict]:
    """The stored block of one name (STORED_KEYS; each line LINE_KEYS), or None when nothing is drawn."""
    F = fr.frame(ENGINE_FRAME)
    df = engine_df(F)
    ref = ref_of(fr)
    if df is None or ref is None:
        return None
    if pulled_back(df, F, ref[0]) is not True:
        return None
    floor = floor_since(fr, F)
    found = []
    for kind in KINDS:
        if kind not in KINDS_ON:
            continue
        m = measure(_candidate(kind, df, ENGINE_FRAME, ref[0], floor), ref[0])
        if m is not None:
            found.append(m)
    found.sort(key=lambda m: (-m["price"], KINDS.index(m["kind"])))
    found = found[:MAX_LINES]
    if not found:
        return None
    return {"frame": ENGINE_FRAME, "as_of_bar_t": F.t[F.today.stop - 1], "ref": ref[0], "ref_t": ref[1],
            "ref_frame": ref[2],
            "lines": [{k: (float(m[k]) if k in ("price", "stop", "dist_pct", "risk_pct", "now_r") else m[k])
                       for k in LINE_KEYS} for m in found]}


def tile_block(fr) -> Optional[dict]:
    """The ONE entry point of both crons: compute, fenced. Off / nothing / any fault → None (+ warn_once("block"))."""
    if not ON:
        return None
    try:
        return compute(fr)
    except Exception as exc:                                   # noqa: BLE001
        warn_once("block", exc)
        return None


# ── 10–15: serving ────────────────────────────────────────────────────────────────────────────────────────────────
def _line_ok(ln, ref) -> bool:
    if not isinstance(ln, dict) or ln.get("kind") not in KINDS or ln.get("stop_kind") not in STOP_KINDS:
        return False
    p, s = _pos(ln.get("price")), _pos(ln.get("stop"))
    if p is None or s is None or not s < p < ref:
        return False
    if any(_num(ln.get(k)) is None for k in ("dist_pct", "risk_pct", "now_r")):
        return False
    return _px(p) != _px(s) and _px(p) != _px(ref)


def served(doc, *, stale: bool) -> Optional[dict]:
    """The served block of a Watch tile doc or a 🚩 read doc: {lines, rows, title, as_of}, or None (off, stale, no
    block, a bad shape, no valid line). Every stored line is re-validated; `gap_status` is never read [C9]."""
    if not ON or stale or not isinstance(doc, dict):
        return None
    blk = doc.get(TILE_KEY)
    if not isinstance(blk, dict):
        return None
    as_of_t, ref_t, frame = blk.get("as_of_bar_t"), blk.get("ref_t"), blk.get("frame")
    if not (isinstance(as_of_t, str) and len(as_of_t) >= 16):
        return None
    if not (isinstance(ref_t, str) and ref_t):
        return None
    if not (isinstance(frame, str) and frame in C.FRAME_WORDS):
        return None
    ref = _pos(blk.get("ref"))
    stored = blk.get("lines")
    if ref is None or not isinstance(stored, list):
        return None
    good = [ln for ln in stored if _line_ok(ln, ref)][:MAX_LINES]
    if not good:
        return None
    as_of = as_of_t[11:16]
    lines, rows = [], []
    for ln in good:
        k, p, s = ln["kind"], float(ln["price"]), float(ln["stop"])
        lines.append({"price": p, "label": LABEL_FMT.format(word=WORD[k], px=_px(p)), "tone": TONE,
                      "text": _px(p), "src": SRC, "kind": k, "ctx": True})
        rows.append({"kind": k, "text": ROW_FMT.format(word=WORD[k], px=_px(p), dist=float(ln["dist_pct"]),
                                                       ref=_px(ref), ref_t=ref_t, stop=_px(s),
                                                       why=STOP_WORDS[ln["stop_kind"]], risk=float(ln["risk_pct"]),
                                                       r=float(ln["now_r"]))})
    return {"lines": lines, "rows": rows, "title": TITLE_FMT.format(frame=C.FRAME_WORDS[frame], as_of=as_of),
            "as_of": as_of}


def rules_line() -> Optional[str]:
    """The ⓘ sentence, built from the constants at call time. None when off."""
    if not ON:
        return None
    eng = C.FRAME_WORDS[ENGINE_FRAME]
    acc, man = amd_sessions.ACCUMULATION_WINDOW, amd_sessions.MANIPULATION_WINDOW
    kinds = " + ".join(WORD[k] for k in KINDS if k in KINDS_ON)
    pull = PULLBACK_WORDS[PULLBACK_RULE].format(fast=C.GC.EMA_FAST)
    parts = [f"📍 Pullback lines ({kinds}, {eng} chart): drawn only when {pull}; at most {MAX_LINES} lines a card."]
    if "fvg" in KINDS_ON:
        fvg = (f"FVG: the nearest untouched or partly touched gap under now; the line is the gap top, the stop is the "
               f"{STOP_WORDS['gap_bottom']}")
        if FVG_SKIP_TIME_HOLES:
            fvg += f"; a gap counts only when its three {eng} bars are back to back"
        parts.append(fvg + ".")
    if "amd" in KINDS_ON:
        parts.append(f"AMD: the line is the swept {_clock(acc[0])}–{_clock(acc[1])} low (swept between "
                     f"{_clock(man[0])} and {_clock(man[1])}, closed back above it); the stop is the "
                     f"{STOP_WORDS['manipulation_low']}; the read is final at {_clock(man[1])}.")
    parts.append("A line whose stop traded is gone; a line fills only if price comes down to it.")
    parts.append("R = the line's risk per share; now is xR past it.")
    parts.append(f"Now = the last closed {C.FRAME_WORDS[C.AXIS_FRAME]} bar on the 👀 Watch, the last closed {eng} bar "
                 f"on the 🚩 cards.")
    parts.append("Nothing is drawn on a stale board or on a past session's board.")
    parts.append("Display only — no alert, push, sort, lane or trade reads it.")
    priors = [f"{p['lead']} {p['quote']}" for p in PRIORS
              if p.get("serve") is True and (p.get("kind") == "any" or p.get("kind") in KINDS_ON)]
    if priors:
        parts.append("Not measured as resting lines; measured before: " + "; ".join(priors))
    else:
        parts.append("Not measured as resting lines.")
    return " ".join(parts)


def toggle_words() -> Optional[dict]:
    """The ▾ checkbox words, or None when off."""
    return dict(TOGGLE) if ON else None


def _word_ok(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def board_words() -> dict:
    """{BOARD_TEXT_KEY, BOARD_TOGGLE_KEY} when on, {} when off. On but unusable → ValueError [C6]. The ONE source of
    the board words for both surfaces; both callers build it FIRST, inside their fence."""
    if not ON:
        return {}
    text, tog = rules_line(), toggle_words()
    if not _word_ok(text) or not (isinstance(tog, dict) and _word_ok(tog.get("label")) and _word_ok(tog.get("title"))):
        raise ValueError("pullback board words unusable")
    return {BOARD_TEXT_KEY: text, BOARD_TOGGLE_KEY: tog}


def append_lines(tile: dict, lines: list) -> None:
    """tile["lines"] = its lines + copies of each dict line whose price is a finite number > 0 (never a bool)."""
    tile["lines"] = list(tile.get("lines") or []) + [dict(ln) for ln in (lines or [])
                                                     if isinstance(ln, dict) and _pos(ln.get("price")) is not None]


def tag_cards(out: dict, reads_by: dict, *, stale: bool) -> None:
    """tab.build's post-walk: each 🚩 setup card with bars gains the 📍 lines after its BUY / STOP + `pb_lines`
    {rows, title, as_of}; the board gains the words while ≥1 card got a block. The words are built FIRST (a raise
    leaves before anything is assigned) and everything is computed before anything is assigned."""
    if not ON:
        return
    words = board_words()
    if not words:
        return
    reads_by = reads_by if isinstance(reads_by, dict) else {}
    adds = []
    for t in out.get("tiles") or []:
        if not (isinstance(t, dict) and isinstance(t.get("gajjala"), dict) and t["gajjala"].get("setup")):
            continue
        sym = str(t.get("symbol") or "").upper()
        if not t.get("bars") or not sym:
            continue
        blk = served(reads_by.get(sym), stale=stale)
        if blk is None:
            continue
        staged = {"lines": t.get("lines")}
        append_lines(staged, blk["lines"])
        adds.append((t, staged["lines"], {k: blk[k] for k in ("rows", "title", "as_of")}))
    for t, lines, words_blk in adds:
        t["lines"] = lines
        t[TILE_KEY] = words_blk
    if adds:
        out.update(words)
