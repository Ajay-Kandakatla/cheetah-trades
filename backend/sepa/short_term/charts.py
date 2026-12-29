"""📐 SEPA Short Term — one rule's chart for one name, served lazily (P6, 2026-12-25).

Ajay 2026-12-25: "I am hoping our app charts can also show this detailed i love these came out in this research" ·
"Can you also update the charts in Minervini's too please?" · "I need each strategy only have the the required emas of
tha straegy" · "also please honor the time frames of the strategies.." · "Per strategy".

`chart(entry, rule, symbol)` reads the row the list was built from (the held `build` entry, BEFORE the switches, so a
name hidden by RS or the $20M floor can still be charted) and ONE `bars.load([symbol])`. It never builds the list,
never fetches, never writes. Nothing here is added to `GET /sepa/short-term`.

FRAME = the frame the rule reads (never a frame switch in v1):
  SST-5W           weekly candles — `contraction.read_5w` bins `bars.weeks`
  SST-MO           monthly candles — `contraction.read_mo` bins `bars.months`; 18 completed months
  SST-S5W          weekly candles, COMPLETED weeks only, as context (review answers 2026-12-25). The screen itself reads
                   daily closes, so its averages stay DAILY averages (50 sessions, never 10 or 50 weeks), read at each
                   week's last session
  every other rule daily candles — power play, cheats, the screens (`trend_template`) and Broken Trend read sessions
On 5W and MO the unfinished week or month is served `dev: true` (drawn hollow) and never carries a mark: a mark whose
day falls inside it is listed in `notes`, not drawn. On S5W it is not drawn at all, and `notes` says so.

LINES = his picks of 2026-12-25 ~01:30 ET, and nothing else (`LINES_BY_RULE`, a test pins each set):
  5W / MO / PP / cheats  the 20 and the 50 (Minervini's post-breakout warning lines, no gate) + the 200 the rule
                         reads; on a low cheat the 50 is labelled for its 8–10% allowance; on a power play the 200 is
                         labelled as the line the code holds rows at Watch under (SST-F4).
  S1M / S5M / S5W        50 / 150 / 200 (the template); S5W also the 8% and 10% under the 50 (SST-S5W params).
  BT                     35 (ours, not Minervini's), 50, 150, 200 (SST-BT ma_set_sessions).
No 9, 10 or 21-day line, no Keltner, Donchian or VWAP, and no EMA in `lines`: they stay his picks. EMA 9 / 21 / 50 of
this chart's OWN candles ride beside them on their own key, `ema_overlay` (2026-12-28, "visible by DEFAULT on ALL
charts"), display only, never an unfinished week or month; `ema_read` serves the last 9 and 21 as two numbers with the
count they stand on. Every length in `lines` is read from `rules.param` except the 20: no rule reads a 20-day, so it
lives here as `WARN_MA_SESSIONS`, cited, display only.

Every level, date and box is READ FROM THE ROW (pivot, stop, window, base high / low, run low / high, earlier breaks,
stop hit, reclaim dates, stage path, week / month ranges). The only numbers computed here are display series the row
does not serve: the simple averages of the close (`close.rolling(n).mean()`, the template's own math, so the last value
equals the row's `trend200.ma200` / `template.ma50`), the S5W distance lines (the screen's own `below_ma50_pct` math
turned round) and the average volume. A day is the stored stamp's date part (`bars._days`), never an ET conversion.
"""
from __future__ import annotations

import logging
import math
import re
from datetime import date
from typing import Callable, Dict, List, Optional, Tuple

from sepa.short_term import bars as B
from sepa.short_term import rules as R

log = logging.getLogger("sepa.short_term.charts")

CHART_VERSION = 1
STRATEGY = "sst"

# ── display spans (a display choice, not a rule; the ask said "~9 months") ──────────────────────────────────────
DAILY_SESSIONS = 189            # ~9 months of sessions; extended back to the base / run / earlier break when older
WEEKS_SHOWN = 39                # ~9 months of completed weeks
MONTHS_SHOWN = 18               # monthly needs more than 9 candles to read (app spec HIS CALL 4: 18 or 12)

# ── the 20-day (his pick, 2026-12-25 ~01:30 ET: "Always show 20 and 50") ────────────────────────────────────────
WARN_MA_SESSIONS = 20
WARN_MA_SOURCE = {
    "kind": "book", "label": "BOOK",
    "cites": ["TTLAC p.35-40", "TLSW p.230", "TLSW p.232",
              "TraderLion 2021-11-03 41:13 (his words: 'close below the 20 close below the 50')"],
    "supports": "soon after a breakout a close under the 20-day is a warning, a heavy close under the 50 worse; "
                "neither is an automatic sell",
    "note": "display only: no SEPA Short Term rule reads a 20-day; it changes no state, pivot or stop"}

FRAME_D, FRAME_W, FRAME_M = "D", "W", "M"
FRAME_OF = {"SST-5W": FRAME_W, "SST-MO": FRAME_M, "SST-S5W": FRAME_W}
FRAME_SOURCE = {"SST-5W": "contraction.read_5w reads bars.weeks", "SST-MO": "contraction.read_mo reads bars.months",
                "SST-S5W": "weekly context (bars.weeks); the screen itself reads daily closes"}
FRAME_SOURCE_DAILY = "the rule reads daily sessions"
COMPLETED_ONLY = ("SST-S5W",)   # the unfinished period is not drawn, not even hollow

_WARN_RULES = ("SST-5W", "SST-MO", "SST-PP", "SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE")
_TEMPLATE_RULES = ("SST-S1M", "SST-S5M", "SST-S5W")
_CHEATS = ("SST-CH-LOW", "SST-CH-MID", "SST-CH-HANDLE")
_POOLS = _TEMPLATE_RULES + ("SST-BT",)
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

NO_ROW = "no row for this rule and name in the list as built"
NO_BARS = "no price bars on file for this name"
BARS_CHANGED = "bars changed since this list was built"
CLOSE_TOL = 1e-9                # the bars' last close is the row's own close (float noise only, not a threshold)
LIST_WARMING = "the list is still building"
POOL_NOTE = "A pool: no pivot and no stop of its own (by design)."
DEV_NOTE = "unfinished {what}: drawn hollow, closed sessions only, never a signal"
DEV_SKIPPED_NOTE = "the unfinished {what} of {start} is not drawn: completed {what}s only"
SAMPLED_WORDS = "average of daily closes, read at each week's last session; not a weekly average"
CONTRACTION_NOTE = "contraction depths are served without dates: listed, not drawn"


# ── the lines each rule draws ──────────────────────────────────────────────────────────────────────────────────
def _st(name: str) -> int:
    return int(R.param("SST-STATE", name))


def _ma(n: int, label: str, short: str, role: str) -> dict:
    return {"id": f"ma{n}", "n": int(n), "kind": "sma", "label": label, "short": short, "role": role}


def lines_for(rule_id: str) -> List[dict]:
    """The averages this rule's chart draws, in drawing order. Lengths from `rules.param` (the 20: WARN_MA_SESSIONS).
    `role`: gate = the rule reads it · hold = the code holds rows at Watch under it · context = his warning line /
    allowance, no gate · template = the 8/8 template's line · ours = a house metric. Unknown rule → []."""
    n50, n150, n200 = _st("ma_short_sessions"), _st("ma_mid_sessions"), _st("ma_long_sessions")
    if rule_id in _WARN_RULES:
        warn = "Minervini's post-breakout warning line (context, no gate)"
        out = [_ma(WARN_MA_SESSIONS, f"{WARN_MA_SESSIONS}-day · {warn}", f"{WARN_MA_SESSIONS}d", "context")]
        if rule_id == "SST-CH-LOW":
            out.append(_ma(n50, f"{n50}-day · low cheat: he allows about "
                                f"{R.param('SST-S5W', 'below_ma50_tag_pct'):g}–"
                                f"{R.param('SST-S5W', 'below_ma50_max_pct'):g}% under it (context, no gate)",
                           f"{n50}d", "context"))
        else:
            out.append(_ma(n50, f"{n50}-day · {warn}", f"{n50}d", "context"))
        if rule_id == "SST-PP":
            out.append(_ma(n200, f"{n200}-day · the code holds a row at Watch under a falling {n200}-day (SST-F4); "
                                 f"not an entry gate", f"{n200}d", "hold"))
        else:
            out.append(_ma(n200, f"{n200}-day · the rule's trend gate reads it", f"{n200}d", "gate"))
        return out
    if rule_id in _TEMPLATE_RULES:
        words = f" · {SAMPLED_WORDS}" if frame_of(rule_id) == FRAME_W else ""
        return [_ma(n, f"{n}-day · the 8/8 template{words}", f"{n}d", "template") for n in (n50, n150, n200)]
    if rule_id == "SST-BT":
        fast = int(R.param("SST-BT", "ma_fast_sessions"))
        out = []
        for n in R.param("SST-BT", "ma_set_sessions"):
            n = int(n)
            if n == fast:
                out.append(_ma(n, f"{n}-day · ours, not Minervini's", f"{n}d (ours)", "ours"))
            elif n == int(R.param("SST-BT", "ma_slow_sessions")):
                out.append(_ma(n, f"{n}-day · the reclaim rule on it is ours", f"{n}d", "ours"))
            else:
                out.append(_ma(n, f"{n}-day · the stage read", f"{n}d", "template"))
        return out
    return []


def band_lines_for(rule_id: str) -> List[dict]:
    """SST-S5W only: the 8% and 10% under the 50-day (the screen's tag and limit)."""
    if rule_id != "SST-S5W":
        return []
    n50 = _st("ma_short_sessions")
    tag, lim = R.param("SST-S5W", "below_ma50_tag_pct"), R.param("SST-S5W", "below_ma50_max_pct")
    return [{"id": "under50_tag", "pct": float(tag), "kind": "under_ma50",
             "label": f"{tag:g}% under the {n50}-day · the screen tags a name past it", "short": f"-{tag:g}%",
             "role": "gate"},
            {"id": "under50_max", "pct": float(lim), "kind": "under_ma50",
             "label": f"{lim:g}% under the {n50}-day · the screen's limit", "short": f"-{lim:g}%", "role": "gate"}]


def vol_avg_sessions(rule_id: str) -> Optional[int]:
    """The average volume drawn in the volume pane: sections 1–3 the breakout-volume average (SST-STATE), Broken Trend
    its relative-volume base (SST-BT); the screens draw none."""
    if rule_id in _WARN_RULES:
        return _st("breakout_vol_avg_sessions")
    if rule_id == "SST-BT":
        return int(R.param("SST-BT", "rel_vol_sessions"))
    return None


def chart_rules() -> Tuple[str, ...]:
    """Every rule with a section of its own (1–5), i.e. the rules a list row can carry."""
    return tuple(rid for rid in R.SECTION_ORDER if str(R.RULES[rid].get("section")) in ("1", "2", "3", "4", "5"))


def known_rule(rule_id: str) -> bool:
    return str(rule_id or "").upper() in chart_rules()


def valid_symbol(symbol: str) -> bool:
    return bool(SYMBOL_RE.match(str(symbol or "").strip().upper()))


def frame_of(rule_id: str) -> str:
    return FRAME_OF.get(rule_id, FRAME_D)


# ── small helpers ──────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _d(x) -> Optional[str]:
    """An ISO day from a served date / stamp (its date part), else None."""
    if x is None:
        return None
    s = str(x)[:10]
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def _val(x):
    """A served `{value, reason}` cell → its value; anything else as is."""
    return x.get("value") if isinstance(x, dict) and "value" in x else x


def _px(v) -> str:
    v = _f(v)
    return "—" if v is None else f"{v:,.2f}"


def _pct(v, k: int = 1, sign: bool = False) -> str:
    v = _f(v)
    if v is None:
        return "—"
    return f"{v:+.{k}f}%" if sign else f"{v:.{k}f}%"


def _x(v) -> str:
    v = _f(v)
    return "—" if v is None else f"{v:.2f}×"


def find_row(entry: Optional[dict], rule_id: str, symbol: str) -> Optional[dict]:
    """The first row the build listed for (symbol, rule) — the pre-switch rows, so a hidden name is still found."""
    sym = str(symbol or "").strip().upper()
    for r in (entry or {}).get("rows") or []:
        if r.get("symbol") == sym and r.get("rule") == rule_id:
            return r
    return None


# ── bars of the frame ──────────────────────────────────────────────────────────────────────────────────────────
def _anchor_days(row: dict) -> List[str]:
    """Days the daily chart must reach back to: the base high, the run low, the window start, earlier breaks."""
    f = row.get("facts") or {}
    cr = row.get("cross") or {}
    out = [_d((f.get("base_high") or {}).get("date")), _d((f.get("low") or {}).get("date")),
           _d((cr.get("window") or {}).get("start")), _d(f.get("pause_start")), _d(f.get("flag_start"))]
    for pb in row.get("prior_breakouts") or []:
        out += [_d(pb.get("window_end")), _d(pb.get("first_cross"))]
    return [d for d in out if d]


def _series(df, n: int):
    return df["close"].astype(float).rolling(int(n)).mean()


def _daily_bars(df, row: dict) -> Tuple[List[dict], List[int]]:
    """([{t, t1, o, h, l, c, v}], the frame positions they come from): the last DAILY_SESSIONS closed sessions,
    reaching back to the oldest anchor day when it is older."""
    days = B._days(df)
    start = max(0, len(df) - DAILY_SESSIONS)
    anchors = [a for a in _anchor_days(row)]
    if anchors:
        first = min(anchors)
        k = next((i for i, d in enumerate(days) if d.isoformat() >= first), None)
        if k is not None:
            start = min(start, k)
    o, h, lo, cl, v = (df[k].tolist() for k in ("open", "high", "low", "close", "volume"))
    out, pos = [], []
    for i in range(start, len(df)):
        t = days[i].isoformat()
        out.append({"t": t, "t1": t, "o": _f(o[i]), "h": _f(h[i]), "l": _f(lo[i]), "c": _f(cl[i]), "v": _f(v[i])})
        pos.append(i)
    return out, pos


def _period_bars(c: dict, df, frame: str) -> Tuple[List[dict], List[Optional[int]], List[str]]:
    """([{t, t1, o, h, l, c, v, dev}], the frame position of each bar's last closed session, missing notes).
    The last WEEKS_SHOWN / MONTHS_SHOWN COMPLETE periods (fewer on a short history, never padded); a `data_gap` /
    `calendar_unknown` one between them is left out, named, and not counted. The developing period after them is added
    `dev: true` (hollow), its `t1` = its last closed session.
    Volume = the average per full session (`vol_per_full_session`); None when unknown."""
    allp = B.weeks(c) if frame == FRAME_W else B.months(c)
    n_show = WEEKS_SHOWN if frame == FRAME_W else MONTHS_SHOWN
    what = "week" if frame == FRAME_W else "month"
    dev = allp[-1] if allp and allp[-1]["kind"] == B.KIND_DEVELOPING else None
    done = [p for p in allp if p["kind"] != B.KIND_DEVELOPING]
    complete_at = [i for i, p in enumerate(done) if p["kind"] == B.KIND_COMPLETE]
    if len(complete_at) >= n_show:
        done = done[complete_at[-n_show]:]
    days = [d.isoformat() for d in B._days(df)]
    pos_of = {d: i for i, d in enumerate(days)}
    out, pos, missing = [], [], []
    for p in done + ([dev] if dev is not None else []):
        is_dev = p is dev
        if not is_dev and p["kind"] != B.KIND_COMPLETE:
            missing.append(f"{what} of {p['start']} not drawn: {p.get('reason') or p['kind']}")
            continue
        if p.get("o") is None:
            continue
        inside = [d for d in days if p["start"] <= d <= (p.get("end") or p["start"])]
        last = inside[-1] if inside else None
        out.append({"t": p["start"], "t1": (last if is_dev else p.get("end")) or p["start"], "o": _f(p["o"]),
                    "h": _f(p["h"]), "l": _f(p["l"]), "c": _f(p["c"]), "v": _f(p.get("vol_per_full_session")),
                    "dev": bool(is_dev)})
        pos.append(pos_of.get(last) if last else None)
    return out, pos, missing


def _index_of(bars: List[dict], day: Optional[str]) -> Optional[int]:
    """The bar that holds `day` (t ≤ day ≤ t1), else None."""
    if not day:
        return None
    for i, b in enumerate(bars):
        if b["t"] <= day <= b["t1"]:
            return i
    return None


# ── the EMAs of this chart's own candles: two numbers (`ema_read`) and three display curves (`ema_overlay`) ──────
EMA_FRAME_WORDS = {FRAME_D: ("Daily", "day"), FRAME_W: ("Weekly", "week"), FRAME_M: ("Monthly", "month")}
EMA_NEEDS = {FRAME_D: "closed daily bars", FRAME_W: "unbroken completed weeks", FRAME_M: "unbroken completed months"}
EMA_BAD_CLOSE = "a close is missing"


def _ema_run(c: dict, df, frame: str) -> Tuple[list, List[str]]:
    """(closes, the last day of each), oldest first: the candles every EMA of this chart reads. Daily = every closed
    session. Weekly and monthly = the unbroken run of complete periods that ends at the last complete one: the unfinished
    period is left out and a period with a gap ends the run."""
    if frame == FRAME_D:
        return df["close"].tolist(), [d.isoformat() for d in B._days(df)]
    run: List[dict] = []
    for p in reversed(B.weeks(c) if frame == FRAME_W else B.months(c)):
        if p["kind"] == B.KIND_COMPLETE:
            run.append(p)
        elif run:
            break
    run.reverse()
    return [p["c"] for p in run], [p["end"] for p in run]


def _ema_overlay(c: dict, df, frame: str, bars: List[dict], pos: List[Optional[int]]) -> Optional[List[dict]]:
    """[{tone, label, values, last}]: EMA 9 / 21 / 50 over the WHOLE `_ema_run`, one value per drawn bar. Null on the
    hollow unfinished bar and on a bar before the run. A tone that cannot be computed is left out ([] = tried, none).
    None = not tried or failed: the key stays absent and the chart is still served. Display only."""
    if not bars:
        return None
    try:
        from chart_maps import ema_overlay as EO
        closes, ends = _ema_run(c, df, frame)
        if frame == FRAME_D:
            at = pos
        else:
            where = {d: i for i, d in enumerate(ends)}
            at = [None if b.get("dev") else where.get(b["t1"]) for b in bars]
        out = []
        for tone, label, _period, _kind in EO.SPECS:
            for cur in EO.from_closes(closes, 0, len(closes), label=label, tones=(tone,)):
                vals = [cur["values"][i] if i is not None else None for i in at]
                if any(v is not None for v in vals):
                    out.append({**cur, "values": vals})
        return out
    except Exception as exc:                                    # noqa: BLE001 — named, the chart is still served
        log.warning("short term chart: ema_overlay not made: %s", type(exc).__name__)
        return None


def _ema_read(c: dict, df, frame: str) -> Optional[dict]:
    """`_ema_pair`, or None when it cannot be read: two extra numbers never sink the rule's chart."""
    try:
        return _ema_pair(c, df, frame)
    except Exception as exc:                                    # noqa: BLE001 — named, the chart is still served
        log.warning("short term chart: ema_read not made: %s", type(exc).__name__)
        return None


def _ema_pair(c: dict, df, frame: str) -> dict:
    """{frame, unit, ema9, ema21, n, as_of, why}: the last EMA 9 and 21 over EVERY candle of this frame on file
    (`_ema_run`), not only the ones drawn (a 21 that starts at the first drawn week is visibly off). `why` = why a value
    is None. No read of its own; display only."""
    from chart_maps.ema_last import last_pair
    from chart_maps.gajjala.bars import EMA_TONES
    closes, ends = _ema_run(c, df, frame)
    as_of = ends[-1] if ends else None
    n, pair = len(closes), last_pair(closes)
    need = [period for tone, _label, period in EMA_TONES if pair[tone] is None]
    short = [str(p) for p in need if n < p]
    why = None
    if need:
        why = (f"needs {' and '.join(short)} {EMA_NEEDS[frame]}, {n} on file" if len(short) == len(need)
               else EMA_BAD_CLOSE)
    word, unit = EMA_FRAME_WORDS[frame]
    return {"frame": word, "unit": unit, "ema9": pair["ema9"], "ema21": pair["ema21"], "n": n, "as_of": as_of,
            "why": why}


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────
def chart(entry: Optional[dict], rule_id: str, symbol: str, *, load_fn: Optional[Callable] = None) -> dict:
    """{chart, missing}. `chart` None with `missing` = a plain reason (no row, no bars, bars changed). Raises
    `bars.BarsUnavailable` when the store cannot be read (the route serves an error, never an empty chart)."""
    rid = str(rule_id or "").upper()
    sym = str(symbol or "").strip().upper()
    row = find_row(entry, rid, sym)
    if row is None:
        return {"chart": None, "missing": NO_ROW}
    metas = (load_fn or B.load)([sym]) or {}
    meta = metas.get(sym)
    if meta is None:
        return {"chart": None, "missing": NO_BARS}
    as_of = _d(row.get("close_date"))
    c = B.closed(meta, as_of=date.fromisoformat(as_of) if as_of else None)
    df = c.get("closed")
    if df is None or len(df) == 0:
        return {"chart": None, "missing": NO_BARS}
    last_day = c.get("as_of").isoformat() if c.get("as_of") else None
    last_close, row_close = _f(df["close"].iloc[-1]), _f(row.get("last_close"))
    if last_day != as_of or last_close is None or row_close is None or abs(last_close - row_close) > CLOSE_TOL:
        return {"chart": None, "missing": BARS_CHANGED}
    return {"chart": _draw(row, c, df, rid, sym), "missing": None}


def _draw(row: dict, c: dict, df, rid: str, sym: str) -> dict:
    frame = frame_of(rid)
    missing: List[str] = []
    notes: List[str] = []
    if frame == FRAME_D:
        bars, pos = _daily_bars(df, row)
    else:
        bars, pos, gaps = _period_bars(c, df, frame)
        missing += gaps
    what = {FRAME_W: "week", FRAME_M: "month"}.get(frame)
    if rid in COMPLETED_ONLY and bars and bars[-1].get("dev"):
        notes.append(DEV_SKIPPED_NOTE.format(what=what, start=bars[-1]["t"]))
        bars, pos = bars[:-1], pos[:-1]
    if any(b.get("dev") for b in bars):
        notes.append(DEV_NOTE.format(what=what))

    def sample(series) -> List[Optional[float]]:
        vals = series.tolist()
        return [(_f(vals[p]) if p is not None else None) for p in pos]

    lines = []
    ma50_series = None
    for spec in lines_for(rid):
        s = _series(df, spec["n"])
        if spec["n"] == _st("ma_short_sessions"):
            ma50_series = s
        vals = sample(s)
        if len(df) < spec["n"]:
            missing.append(f"{spec['n']}-day not drawn: fewer than {spec['n']} closed bars ({len(df)})")
        lines.append({**spec, "values": vals})
    for spec in band_lines_for(rid):
        base = ma50_series if ma50_series is not None else _series(df, _st("ma_short_sessions"))
        k = 1 - spec["pct"] / 100.0
        lines.append({**spec, "values": [(v * k if v is not None else None) for v in sample(base)]})
    va_n = vol_avg_sessions(rid)
    volume_avg = None
    if va_n:
        volume_avg = {"n": va_n, "label": f"{va_n}-day average volume" + (
            " (the daily average at each period's last session)" if frame != FRAME_D else ""),
            "values": sample(df["volume"].astype(float).rolling(va_n).mean())}

    ov = _overlays(row, bars, rid, notes, missing)
    emas = _ema_overlay(c, df, frame, bars, pos)
    title = R.rule(rid)["title"]
    return {"v": CHART_VERSION, "strategy": STRATEGY, "symbol": sym, "rule": rid, "rule_ref": row.get("rule_ref"),
            "title": title, "frame": frame, "frame_text": _frame_text(frame, bars, rid),
            "frame_source": FRAME_SOURCE.get(rid, FRAME_SOURCE_DAILY),
            "as_of": row.get("close_date"), "last_close": row.get("last_close"),
            "bars": bars, "lines": lines, "volume_avg": volume_avg, **ov,
            "facts": _facts(row, rid), "notes": notes, "missing": missing, "ema_read": _ema_read(c, df, frame),
            "sources": {"ma20": WARN_MA_SOURCE} if any(x["n"] == WARN_MA_SESSIONS for x in lines if "n" in x) else {},
            **({} if emas is None else {"ema_overlay": emas})}


def _frame_text(frame: str, bars: List[dict], rid: str) -> str:
    n = sum(1 for b in bars if not b.get("dev"))
    if frame == FRAME_W and rid in COMPLETED_ONLY:
        return (f"Weekly candles (context) · {n} weeks, completed weeks only · averages = the daily average "
                f"at each week's last session · volume = average per full session")
    if frame == FRAME_W:
        return (f"Weekly candles · {n} completed weeks; the unfinished week hollow · averages = the daily average at "
                f"each week's last session · volume = average per full session")
    if frame == FRAME_M:
        return (f"Monthly candles · {n} completed months; the unfinished month hollow · averages = the daily average "
                f"at each month's last session · volume = average per full session")
    return f"Daily candles · {n} closed sessions"


def _overlays(row: dict, bars: List[dict], rid: str, notes: List[str], missing: List[str]) -> dict:
    f = row.get("facts") or {}
    cr = row.get("cross") or {}
    win = cr.get("window") or {}
    boxes, levels, marks, labels = [], [], [], []
    first_t, last_t = (bars[0]["t"], bars[-1]["t1"]) if bars else (None, None)

    def box(bid, t0, t1, label, kind, lo=None, hi=None, tone=None):
        t0, t1 = _d(t0), _d(t1)
        if not bars or not t0 or not t1 or t1 < first_t or t0 > last_t:
            return
        t0, t1 = max(t0, first_t), min(t1, last_t)
        i0, i1 = _index_of(bars, t0), _index_of(bars, t1)
        if i0 is None or i1 is None:
            return
        boxes.append({"id": bid, "t0": bars[i0]["t"], "t1": bars[i1]["t"], "lo": _f(lo), "hi": _f(hi),
                      "label": label, "kind": kind, "tone": tone or kind})

    def mark(mid, day, shape, text, title, place="below"):
        day = _d(day)
        if not day:
            return
        i = _index_of(bars, day)
        if i is None:
            if bars and day > last_t:
                return
            notes.append(f"{title} ({'before this chart' if bars and day < first_t else 'inside a period not drawn'})")
            return
        if bars[i].get("dev"):
            notes.append(f"{title}: inside the unfinished period, listed, not marked")
            return
        marks.append({"id": mid, "t": bars[i]["t"], "on": day, "shape": shape, "text": text, "title": title,
                      "place": place})

    def level(lid, price, t0, label, t1=None):
        p = _f(price)
        if p is None or not bars:
            return
        t0 = _d(t0) or row.get("close_date")
        i0 = _index_of(bars, max(t0, first_t)) if t0 else None
        i1 = _index_of(bars, _d(t1)) if t1 else len(bars) - 1
        if i0 is None or i1 is None or i1 < i0:
            return
        levels.append({"id": lid, "price": p, "t0": bars[i0]["t"], "t1": bars[i1]["t"], "label": label})

    # rule boxes, read from the row
    if rid in _CHEATS:
        bh, bl = f.get("base_high") or {}, f.get("base_low") or {}
        if bh.get("date"):
            box("base", bh["date"], row.get("close_date"), f"base {_pct(f.get('base_depth_pct'))} deep, since the "
                f"high of {bh['date']}", "base", lo=bl.get("price"), hi=bh.get("price"))
        if win.get("start"):
            box("window", win["start"], win.get("end"), f"pause {_pct(f.get('pause_range_pct'))}", "window")
    elif rid == "SST-PP":
        lo_, hi_ = f.get("low") or {}, f.get("high") or {}
        if lo_.get("date") and hi_.get("date"):
            box("run", lo_["date"], hi_["date"], f"run +{_pct(f.get('gain_pct'), 0)} in {f.get('run_sessions')} "
                f"sessions", "base", lo=lo_.get("price"), hi=hi_.get("price"))
        if win.get("start"):
            box("window", win["start"], win.get("end"), f"flag {_pct(f.get('depth_pct'))}", "window")
    elif rid == "SST-5W":
        if win.get("start"):
            box("window", win["start"], win.get("end"), f"5 weeks · {_pct(f.get('total_range_pct'))}", "window")
        for wk, rg in zip(f.get("weeks") or [], f.get("ranges_pct") or []):
            i = _index_of(bars, _d(wk.get("start")))
            if i is not None and not bars[i].get("dev") and _f(rg) is not None:
                labels.append({"t": bars[i]["t"], "text": f"{float(rg):.1f}%"})
    elif rid == "SST-MO":
        if win.get("start"):
            box("window", win["start"], win.get("end"), win.get("label") or "window", "window")
        for mo, rg in zip(f.get("months") or [], f.get("ranges_pct") or []):
            i = _index_of(bars, _d(mo.get("start")))
            if i is not None and not bars[i].get("dev") and _f(rg) is not None:
                labels.append({"t": bars[i]["t"], "text": f"{float(rg):.0f}%"})
    elif rid == "SST-BT":
        for k, s in enumerate((f.get("stage") or {}).get("path") or []):
            st = s.get("stage")
            if st in (1, 2, 3, 4):
                box(f"stage{k}", s.get("from"), s.get("to"), f"Stage {st}", "strip", tone=f"stage{st}")
        rc = f.get("reclaim") or {}
        for key in sorted(rc, key=lambda x: int(x) if str(x).isdigit() else 0):
            r = rc[key] or {}
            d = _val(r.get("reclaim_date"))
            if d:
                mark(f"reclaim{key}", d, "text", f"R{key}",
                     f"close back above the {key}-day on {d}, held {_val(r.get('held'))} sessions", place="below")

    # pivot and stop (served on the row); pools draw none and say so
    if row.get("pivot") is not None:
        level("pivot", row["pivot"], win.get("start") or f.get("pivot_set_on"), f"pivot {_px(row['pivot'])}")
    if row.get("stop") is not None:
        level("stop", row["stop"], win.get("start"), f"stop {_px(row['stop'])}")
    if rid in _POOLS or (row.get("pivot") is None and row.get("stop") is None):
        notes.append(POOL_NOTE if rid in _POOLS else "No pivot or stop on this row yet (forming).")

    # earlier breaks, history only (never set the state)
    for k, pb in enumerate(row.get("prior_breakouts") or []):
        level(f"prior_pivot{k}", pb.get("pivot"), pb.get("window_end"), f"earlier pivot {_px(pb.get('pivot'))}",
              t1=pb.get("failed_on") or None)
        mark(f"prior_up{k}", pb.get("first_cross"), "up_old", "△",
             f"{pb.get('rule')} break of {_px(pb.get('pivot'))} on {pb.get('first_cross')}", place="below")
        mark(f"prior_x{k}", pb.get("failed_on"), "x", "✕",
             f"{pb.get('rule')} break of {_px(pb.get('pivot'))} failed on {pb.get('failed_on')} ({pb.get('outcome')})",
             place="above")
    # the current cross
    if cr.get("first_cross"):
        mark("first_cross", cr["first_cross"], "up", "▲", f"first close above {_px(row.get('pivot'))} on "
             f"{cr['first_cross']}", place="below")
    if cr.get("lost_since_on"):
        mark("lost", cr["lost_since_on"], "lost", "○", f"closed back under {_px(row.get('pivot'))} on "
             f"{cr['lost_since_on']}", place="above")
    if cr.get("stop_broken_on"):
        mark("stop_hit", cr["stop_broken_on"], "stop", "■", f"stop {_px(row.get('stop'))} hit on "
             f"{cr['stop_broken_on']}", place="below")
    # earnings (served context)
    e = ((row.get("context") or {}).get("earnings") or {})
    for k in ("last_report", "next"):
        v = _val(e.get(k))
        if isinstance(v, dict) and _d(v.get("date")):
            dd = _d(v["date"])
            if bars and dd > last_t:
                notes.append(f"next earnings {dd} {v.get('when') or ''}".strip() if k == "next" else
                             f"earnings {dd} {v.get('when') or ''}".strip() + ": after the last bar here, not drawn")
            else:
                mark(f"earn_{k}", dd, "text", "E", f"earnings {dd} {v.get('when') or ''}".strip(), place="above")
    con = f.get("contraction") if isinstance(f.get("contraction"), dict) else None
    if con and con.get("pullbacks"):
        missing.append(CONTRACTION_NOTE)
    if rid == "SST-5W" and f.get("pullbacks_pct"):
        missing.append(CONTRACTION_NOTE)
    if row.get("prior_breakouts"):
        missing.append("earlier breaks: window start, stop-hit day and breakout volume are not served")
    return {"boxes": boxes, "levels": levels, "marks": marks, "bar_labels": labels}


def _facts(row: dict, rid: str) -> List[dict]:
    """[{label, value}] — every value read from the row, formatted."""
    f = row.get("facts") or {}
    cr = row.get("cross") or {}
    tpl = row.get("template") or {}
    out: List[dict] = []

    def add(label, value):
        if value is not None and value != "—" and value != "":
            out.append({"label": label, "value": str(value)})

    if row.get("pivot") is not None:
        add("pivot", _px(row["pivot"]))
        add("stop", _px(row.get("stop")))
        # cross.stop_pct is measured from the entry: the pivot before a cross, the close after one (cross._shape)
        add("stop distance", f"{_pct(cr.get('stop_pct'))} from the {'close' if cr.get('first_cross') else 'pivot'}"
            if _f(cr.get("stop_pct")) is not None else None)
        add("close vs pivot", _pct(cr.get("dist_pct"), sign=True))
    add("close", f"{_px(row.get('last_close'))} ({row.get('close_date')})")
    add("RS", row.get("rs") if row.get("rs") is not None else "unknown")
    add("template", f"{tpl.get('passed')}/{tpl.get('of')}" if tpl.get("passed") is not None else "unknown")
    add("stage", row.get("stage") if row.get("stage") is not None else "unknown")
    if rid in _CHEATS:
        add("zone", f.get("zone_label"))
        add("base", f"{_pct(f.get('base_depth_pct'))} deep, {f.get('base_age_sessions')} sessions since the high")
        add("pause", f"{f.get('pause_sessions')} sessions, range {_pct(f.get('pause_range_pct'))}, volume "
                     f"{_x(f.get('pause_vol_mult'))} the rest of the base")
        add("prior advance", f"{_pct(f.get('prior_advance_pct'), 0)} from {f.get('prior_advance_from')}")
    elif rid == "SST-PP":
        add("run", f"+{_pct(f.get('gain_pct'), 0)} in {f.get('run_sessions')} sessions, volume "
                   f"{_x(f.get('run_vol_mult'))} the 50 sessions before the low")
        if f.get("flag_sessions") is not None:
            add("flag", f"{f.get('flag_sessions')} sessions from {f.get('flag_start')}, depth "
                        f"{_pct(f.get('depth_pct'))}, volume {_x(f.get('flag_vol_mult'))} the run")
    elif rid == "SST-5W":
        add("total range", _pct(f.get("total_range_pct")))
        add("pullbacks", " → ".join(_pct(x) for x in f.get("pullbacks_pct") or []) or None)
        add("higher lows", f"{f.get('higher_lows')}/{f.get('higher_lows_of')}")
        add("volume vs run-up", _x(f.get("vol_vs_run_up")))
        add("pivot set", f"{f.get('pivot_set_on')}, touched {f.get('times_touched')}×")
    elif rid == "SST-MO":
        add("last month", f"{_pct(f.get('last_range_pct'))} = {_x(f.get('last_vs_widest'))} the widest "
                          f"prior {_pct(f.get('widest_prior_range_pct'))}")
        add("volume vs run-up", _x(f.get("vol_vs_run_up")))
    elif rid in _TEMPLATE_RULES:
        t = f.get("template") or {}
        add("template read", t.get("text"))
        bm = _f(t.get("below_ma50_pct"))
        if bm is not None:
            add(f"vs the {_st('ma_short_sessions')}-day", f"{bm:.1f}% under" if bm >= 0 else f"{-bm:.1f}% over")
    elif rid == "SST-BT":
        add("read", row.get("title"))
        add("not a setup", row.get("not_a_setup"))
        st = f.get("stage") or {}
        add("stage now", _val(st.get("now")))
        add("stage before the reclaim", _val(st.get("before_reclaim")))
    con = f.get("contraction") if isinstance(f.get("contraction"), dict) else None
    if con:
        pbs = " → ".join(_pct(x) for x in con.get("pullbacks") or []) or "none"
        add("contraction", f"{con.get('answer')} · pullbacks, oldest first: {pbs}")
    return out


__all__ = ["chart", "lines_for", "band_lines_for", "vol_avg_sessions", "chart_rules", "known_rule", "valid_symbol",
           "frame_of", "find_row", "WARN_MA_SESSIONS", "WARN_MA_SOURCE", "DAILY_SESSIONS", "WEEKS_SHOWN",
           "MONTHS_SHOWN", "NO_ROW", "NO_BARS", "BARS_CHANGED", "LIST_WARMING", "FRAME_D", "FRAME_W", "FRAME_M"]
